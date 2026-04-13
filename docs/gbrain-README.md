# gbrain

> GitHub: https://github.com/garrytan/gbrain
> Author: Garry Tan (YC CEO)
> Tagline: "Your AI agent is smart but it doesn't know anything about your life. GBrain fixes that."

## 一句话

GBrain 是一个为 AI Agent 提供**个人长期记忆（Personal Knowledge Base）**的基础设施，通过 MCP 协议向 Claude、Cursor 等客户端暴露 30+ tools，让 Agent 能读取和写入用户的生活数据。

## 核心技术栈

| 层级 | 技术 |
|------|------|
| 数据库 | PGLite（嵌入式 Postgres，无服务器）/ 可选 Supabase |
| 搜索 | 向量 + 关键词 + RRF 重排序 |
| 协议 | MCP (Model Context Protocol) |
| 部署 | Supabase Edge Functions（远程 MCP 服务端点） |

## 数据流闭环

```
信号到达 → 实体检测 → 读取大脑 → 生成回应 → 写入大脑 → 同步索引
```

## 关键目录（上游仓库）

- `docs/GBRAIN_SKILLPACK.md` — 代理行为手册
- `docs/GBRAIN_RECOMMENDED_SCHEMA.md` — 推荐目录结构
- `recipes/` — 数据集成配方（语音、邮件、Twitter、日历等）
- `skills/` — 独立技能指令集
- `src/` — 源码
- `supabase/functions/gbrain-mcp/` — 远程 MCP Server

## 本地克隆

```bash
git clone https://github.com/garrytan/gbrain.git
```
