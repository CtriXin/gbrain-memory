# 实现细节

## 做了什么

GBrain 风格的用户画像记忆层，包含 4 个核心模块 + 3 个测试文件。

### 1. user-profile-store.ts — 持久化存储

**职责**: 读写 `~/.config/gbrain/user-profile.json`，管理画像条目的生命周期。

**输入**: `UserProfileEntry` 对象（dimension, summary, evidence, confidence...）
**输出**: 磁盘上的 JSON 文件

**核心逻辑**:
- `upsertUserProfile`: 合并或新建画像条目，基于 Jaccard 相似度去重
- `refreshProfileFreshness`: 根据 7 天半衰期计算衰减，标记 stale/active
- `saveUserProfile` / `loadUserProfile`: 原子读写

**关键常量**:
- `DECAY_HALF_LIFE_MS = 7 * 24 * 60 * 60 * 1000` (7 天)
- `MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000` (30 天)
- `MIN_CONFIDENCE = 0.35`

### 2. user-profile-extractor.ts — LLM 驱动提取

**职责**: 从 hive run 的 final_summary 中提取结构化用户偏好。

**输入**: `{ runId, goal, finalSummary, changedFiles?, executionMode? }`
**输出**: 写入 user-profile.json（副作用）

**核心逻辑**:
- 构建 prompt 模板，将 run 摘要发给廉价模型（`glm-5-turbo`）
- 解析模型输出的 JSON，验证维度/置信度/信号字段
- 调用 store 的 upsert 合并写入

**独立化改造**: 原版本硬依赖 hive 内部的 `sdk-query-safe.js` / `project-paths.js` / `provider-resolver.js`。
迁移后改为回调模式：
```ts
setExtractorQueryFn(async (prompt) => {
  // 使用任何 LLM SDK 调用
  return response;
}, 'glm-5-turbo');
```

### 3. user-profile-recall.ts — 规划时召回

**职责**: 在 hive 规划任务前，召回与当前目标最相关的 1-2 条用户画像。

**输入**: `goal: string`（规划目标）
**输出**: 格式化的画像文本（可注入 prompt）

**核心逻辑**:
- 加载并刷新画像（应用衰减/新鲜度）
- 对每个活跃条目，计算与 goal 的关键词重叠度 + 维度加分 + 新鲜度加分
- 取 topN（默认 2），格式化为 markdown bullets

### 4. gbrain_memory_hook.py — MMS 异步信号摄入

**职责**: 监听 MMS（multi-model-switch）事件流，通过正则模式匹配提取用户偏好。

**输入**: MMS event dict（type, model, run_id, task_id, note）
**输出**: 写入 `~/.config/gbrain/mms-signals.json` 和 `user-profile.json`

**核心逻辑**:
- 仅处理 `fallback` / `done` / `failed` 类型事件
- 预定义 9 个正则模式（terse/detailed/worktree/plan-first/rtk/TypeScript/Python/React/named exports）
- 异步 daemon thread，不阻塞 MMS 主流程
- 复用 TS store 的衰减/置信度/相似度算法（Python 版）

## 怎么做的

### 技术选型决策

| 决策 | 选择 | 理由 |
|------|------|------|
| 存储格式 | JSON 文件 | 零依赖，跨 repo，与 project-memory-store 一致 |
| 提取方式 | LLM prompt | 结构化提取比正则更灵活，可理解上下文 |
| 召回策略 | 关键词 + 维度加分 | 简单、可解释、无需 embedding |
| 模型选择 | glm-5-turbo | 廉价模型，降低提取成本 |
| Python/TS | 双实现 | hook.py 在 MMS 进程内运行，避免跨语言调用开销 |

### 集成方式

1. **hive**: 通过动态 import 异步调用，不阻塞主流程
2. **MMS**: 通过 daemon thread 异步摄入，不影响事件处理延迟
3. **存储路径**: `~/.config/gbrain/` — 全局共享，不依赖任何项目

### 测试策略

- `user-profile-store.test.ts`: 测试衰减过滤、upsert 合并、重复去重、低置信度拒绝
- `user-profile-recall.test.ts`: 测试空画像、topN 选择、stale 条目排除
- `user-profile-extractor.test.ts`: 测试非 JSON 输出、无效维度、置信度范围
