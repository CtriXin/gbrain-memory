# 架构设计

## 问题

所有 AI Client（Claude、Cursor、Codex 等）每次对话都是一张白纸，不知道用户的历史偏好、项目上下文、沟通风格。

## 方案选型

### 为什么用 JSON 文件而不是 SQLite/PGLite？

1. **零依赖**：不需要安装数据库，没有进程管理
2. **跨 repo 共享**：`~/.config/gbrain/` 目录对任何项目可见
3. **与 project-memory-store.ts 平行**：hive 已有 JSON 文件方案，保持一致
4. **轻量场景够用**：用户画像条目少（几十条级别），JSON 读写性能足够

### 数据流

```
┌─────────────┐     ┌──────────────────┐     ┌──────────────────────┐
│  hive run   │────▶│  extractor.ts     │────▶│  user-profile-store  │
│  (完成)      │     │  (LLM 提炼)       │     │  (~/.config/gbrain/) │
└─────────────┘     └──────────────────┘     └──────────┬───────────┘
                                                        │
┌─────────────┐     ┌──────────────────┐               │
│  planner    │◀────│  recall.ts        │◀──────────────┘
│  (规划前)    │     │  (关键词匹配)      │
└─────────────┘     └──────────────────┘

┌─────────────┐     ┌──────────────────┐     ┌──────────────────────┐
│  MMS event  │────▶│  hook.py          │────▶│  同一 store (异步)    │
│  (fallback) │     │  (正则模式匹配)    │     │                      │
└─────────────┘     └──────────────────┘     └──────────────────────┘
```

## 集成点

### hive driver.ts (run 结束时触发)

```ts
// driver.ts 中异步调用，不阻塞主流程
void import('./user-profile-extractor.js')
  .then(({ extractAndSaveUserProfile }) =>
    extractAndSaveUserProfile({
      runId,
      goal,
      finalSummary,
      changedFiles,
      executionMode,
    }),
  );
```

### hive planner-runner.ts (规划前注入)

```ts
// planner-runner.ts 中同步调用，结果拼入 prompt
const { recallUserProfile, formatUserProfileRecall } = await import('./user-profile-recall.js');
const userRecall = recallUserProfile(goal, { topN: 2 });
const userProfileContext = formatUserProfileRecall(userRecall);
// userProfileContext 被注入到 planner prompt 中
```

### MMS gbrain_memory_hook.py (异步 signal)

```python
# mms_events.py emit_event() 中调用
from gbrain_memory_hook import ingest_mms_event
ingest_mms_event(event)
```

## 核心算法

### 衰减权重 (Decay)

7 天半衰期，30 天最大寿命：

```
weight = 0.5 ^ (age_ms / 7_days_ms)
```

### 新鲜度 (Recency)

```
recency = avg(decay_weight(evidence.observed_at))
stale = recency < 0.1 || age > 30 天
```

### 置信度 (Confidence)

```
count_score = min(evidence_count / 3, 1.0)    # 3 条饱和
diversity_score = min(unique_runs / 2, 1.0)   # 2 个 run 饱和
confidence = count_score * 0.4 + diversity_score * 0.3 + avg_weight * 0.3
```

### 相似度 (Similarity)

Jaccard 系数（词级别）：

```
similarity = |A ∩ B| / |A ∪ B|
```

阈值 > 0.7 判定为同一条目，合并而非新建。

## 维度设计

| 维度 | 说明 | 规划器权重 |
|------|------|-----------|
| `communication_style` | 沟通偏好（简洁/详细） | +0.1 |
| `tech_stack` | 技术栈偏好 | +0.15 |
| `focus_project` | 当前关注项目 | +0.1 |
| `recent_blocker` | 近期阻塞/踩坑 | +0.05 |
| `special_habit` | 特殊习惯（worktree/rtk 等） | +0.05 |
