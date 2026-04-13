# 感悟与分析 —— gbrain

## 1. 它不是什么

GBrain **不是**
- 一个统管所有 Agent 的中央智能体 / Soul / Consciousness
- 让不同模型共享同一个推理过程的"通用大脑"
- Agent 之间的意识统一层

它是一个**记忆与检索基础设施**，本质是"外接硬盘 + 个人日记本"。

## 2. 它解决什么问题

当前所有 AI Client（Claude、Cursor、Codex 等）的共同痛点：

> **每次对话都是一张白纸。**

无论这个 AI 多聪明，它都不知道：
- 你昨天开了什么会
- 你和谁讨论过什么
- 你上周的结论是什么
- 你的偏好、习惯、日程

GBrain 把这个问题从"模型侧"转移到"基础设施侧"——通过持久化存储 + 统一检索协议（MCP），让任何 Agent 都能"想起来"。

## 3. 与 CtriXin-repo 现有项目的关系

| 能力 | 我们的项目 | GBrain | 互补性 |
|------|-----------|--------|--------|
| 多模型编排 | `hive` / `hive-discuss` | 无 | 强 —— GBrain 给我们提供统一的 memory layer |
| Agent 通信 | `agent-im` | 无 | 中 —— agent-im 管实时消息，GBrain 管长期记忆 |
| 模型路由 | `MMS` | 无 | 低 |
| 跨设备桥接 | `cc-mcp-bridge` | MCP Server | 强 —— 两者都走 MCP，可以融合 |
| 个人知识库 | 暂无 | 核心 | 高 —— 正好补缺口 |

## 4. 值得我们借鉴的点

### 4.1 架构设计
- **PGLite 优先**：无服务器、嵌入式 Postgres，极大降低了本地部署门槛。
- **MCP 暴露一切**：不绑死某个 client，通过标准 protocol 让任何 Agent 都能接入。
- **混合搜索**：向量 + 关键词 + RRF，兼顾语义相关性和精确召回。

### 4.2 方法论
- **Skillpack 设计**：把行为手册和数据结构规范写成文档（`GBRAIN_SKILLPACK.md`），让 Agent 按规矩读写。
- **Recipe 驱动**：每一个外部数据源（Gmail、Calendar、Twitter）都有单独的 integration recipe，易于扩展。
- **Write-after-Read 闭环**：每次交互都必须把新信息写回，而不是只读状态。

### 4.3 与我们对接的可能性
- `hive` 做 task orchestration，`gbrain-memory` 做 state / context / profile 持久化。
- `agent-im` 收到的实时消息可以直接 ingest 到 GBrain 类的知识库里。
- `cc-mcp-bridge` 已经在做跨设备的 MCP 实验，可以将 personal knowledge base 作为 baseline 服务暴露。

## 5. 明天开发的建议方向

基于当前 repo 已有的技术栈，可以考虑：

1. **MCP Memory Bridge**：一个轻量 MCP Server，把 `hive` 的执行历史、`agent-im` 的消息流写入 SQLite/PGLite，并暴露 query tools。
2. **Context Resume 增强版**：比现有的 MindKeeper 更结构化——不只是"上一次聊到哪"，而是"用户所有项目的全局状态、偏好、决策记录"。
3. **Personal Agent Profile**：长期维护一个用户画像文件（role、偏好、常用命令、项目列表），每次 `hive` 规划任务前自动注入。

## 6. 核心金句摘录

> "Most tools help you find things. GBrain makes you smarter over time."
