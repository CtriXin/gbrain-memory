# 已知问题与优化方向

## 高优先级

### 1. extractor 模型硬编码

**问题**: `EXTRACTOR_MODEL = 'glm-5-turbo'` 写死在代码中。
**影响**: 无法切换模型或适配不同 API key 配置。
**方案**: 改为环境变量 `GBRAIN_EXTRACTOR_MODEL` 或通过 `setExtractorQueryFn` 的 model 参数指定。

### 2. 冷启动为空

**问题**: 首次 hive run 时 `user-profile.json` 不存在，没有任何画像可召回。
**影响**: 前几次 run 的画像注入是空操作，用户体验断裂。
**方案**: 内置默认 seed（如 `communication_style: prefers concise responses`），或提供手动初始化的 CLI。

### 3. 相似度基于简单 Jaccard

**问题**: `similarityScore` 只做词级别 Jaccard，无法识别语义等价。
**影响**: "prefers short answers" 和 "prefers terse responses" 可能被判为不同条目。
**方案**: 升级为 embedding 语义匹配（如 all-MiniLM）或至少用 TF-IDF + cosine。

## 中优先级

### 4. Python/TS 双实现重复

**问题**: `hook.py` 和 `user-profile-store.ts` 各自实现了 decay/confidence/similarity 算法。
**影响**: 逻辑 drift 风险（修了一个忘了另一个）。
**方案**: 统一为一种语言，或让 Python hook 通过子进程/HTTP 调用 TS 模块。

### 5. 无端到端集成测试

**问题**: 只有单元测试，缺少 "hive run → extract → save → recall" 的完整链路测试。
**影响**: 集成点（driver.ts, planner-runner.ts）的变更可能无声失败。
**方案**: 用 mock LLM response 跑一次完整流程，验证 JSON 文件内容 + recall 输出。

### 6. mms_events.py 集成状态未确认

**问题**: `gbrain_memory_hook.py` 已写好，但 `mms_events.py` 是否已挂上 hook 需要验证。
**影响**: Python 侧的 signal 摄入可能从未实际运行。
**方案**: 检查 `mms_events.py` 中是否有 `from gbrain_memory_hook import ingest_mms_event` 调用。

## 低优先级

### 7. 无 profile 变更审计

**问题**: 每次 upsert 只更新 `updated_at`，不记录 diff。
**影响**: 无法追溯画像演变历史（如 confidence 从 0.5 升到 0.9 的过程）。
**方案**: 追加写 `~/.config/gbrain/user-profile.log.jsonl`，每次 upsert 一条 diff 记录。

### 8. MAX_AGE_MS 一刀切

**问题**: 所有维度统一 30 天最大寿命。
**影响**: `communication_style` 应该比 `recent_blocker` 更持久（沟通习惯不会 30 天就变）。
**方案**: 按维度配置不同老化周期：
- `communication_style`: 90 天
- `tech_stack`: 60 天
- `focus_project`: 30 天
- `recent_blocker`: 14 天
- `special_habit`: 90 天
