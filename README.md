# gbrain-memory

> GBrain 风格的用户画像记忆层 — 持久化、跨会话、可注入。

## 一句话

从 AI Agent 会话中自动提取、存储、召回用户偏好，让每次对话不再是白纸。

## 架构

```
hive run 完成 → extractor 提炼偏好 → JSON 文件存储
     ↓
下次 hive 规划 → recall 召回相关画像 → 注入 planner prompt
     ↓
MMS 事件发生 → hook.py 正则匹配 → 补充信号到同一 store
```

## 核心模块

| 模块 | 语言 | 职责 |
|------|------|------|
| `src/user-profile-store.ts` | TypeScript | JSON 文件持久化、衰减计算、upsert 合并 |
| `src/user-profile-extractor.ts` | TypeScript | LLM 驱动的用户偏好提取 |
| `src/user-profile-recall.ts` | TypeScript | 规划时基于关键词召回相关画像 |
| `hooks/gbrain_memory_hook.py` | Python | MMS 事件 → 用户画像的异步 signal 摄入 |

## 与现有项目的集成

- **hive**: `driver.ts` 在 run 结束时调用 `extractAndSaveUserProfile`；`planner-runner.ts` 在规划前调用 `recallUserProfile`
- **MMS (multi-model-switch)**: `gbrain_memory_hook.py` 挂入 `mms_events.py` 的事件流，异步提取通信风格、技术栈偏好等

## 存储位置

`~/.config/gbrain/user-profile.json` — 全局文件，跨所有 repo 共享。

## 快速开始

```ts
// 1. 提取并保存（在 hive run 结束时调用）
import { extractAndSaveUserProfile } from './user-profile-extractor.js';
await extractAndSaveUserProfile({
  runId: 'run-123',
  goal: 'Fix authentication bug',
  finalSummary: '...',
  changedFiles: ['src/auth.ts'],
});

// 2. 召回并注入（在 planner 启动时调用）
import { recallUserProfile, formatUserProfileRecall } from './user-profile-recall.js';
const recall = recallUserProfile(goal, { topN: 2 });
const injected = formatUserProfileRecall(recall);
// 将 injected 文本拼入 planner prompt
```

## 数据来源

本项目的 TS 模块最初从 `CtriXin-repo/hive` 迁移而来，Python hook 从 `CtriXin-repo/multi-model-switch` 迁移而来。
原始 gbrain 灵感来自 [garrytan/gbrain](https://github.com/garrytan/gbrain)。
