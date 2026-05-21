# Claude Flow / Letta / DeerFlow 调研笔记

调研时间：2026-05-17
原则：只读调研，不安装，不修改配置

---

## 1. Claude Flow (现已更名为 Ruflo)

| 项目 | 说明 |
|------|------|
| 本质 | 第三方开源多智能体编排框架，构建于 Claude Code 之上 |
| 创建者 | Reuven Cohen (rUv), Agentics Foundation |
| 许可 | MIT |
| 核心能力 | Swarm 协作、持久化向量记忆、自学习(SONA)、5+ LLM 供应商 |
| 安装 | `npm install -g claude-flow@latest` |
| GitHub | ruvnet/ruflo (31k+ stars) |

**与本项目关系**：过于复杂，当前无实际需求。以后若要实验，在独立测试目录中尝试：
```bash
mkdir ~/claude-flow-experiment && cd ~/claude-flow-experiment
npm install -g claude-flow@latest
npx ruflo@latest init --wizard
```

**风险提示**：
- 需要 API key（多个 LLM 供应商）
- Swarm 模式会发送大量 token
- 非 Anthropic 官方产品，兼容性可能随 Claude Code 版本变化

---

## 2. Letta（前身 MemGPT）

| 项目 | 说明 |
|------|------|
| 本质 | 有状态 AI Agent 平台，核心卖点是持久化长期记忆 |
| 特点 | 模型无关(OpenAI/Anthropic/Google)、Git 版控记忆系统 |
| 安装 | `npm install -g @letta-ai/letta-code` 后运行 `letta` |
| GitHub | letta-ai/letta (12k+ stars) |

**与本项目关系**：如果以后需要"记住所有客户对话历史"的 Agent，可以看 Letta。当前小美是用 Dify 知识库做 RAG，已经覆盖了基础记忆需求。

---

## 3. DeerFlow（字节跳动开源）

| 项目 | 说明 |
|------|------|
| 本质 | 多智能体协作框架，定位为"超级智能体编排引擎" |
| 特点 | 200+ 预置技能、DAG 编排、三层记忆系统 |
| 部署 | **需要 Docker**（`docker run deerflow/server:2.0.3`） |
| GitHub | 字节跳动/deerflow (49k+ stars) |

**与本项目关系**：需要 Docker，当前不可用。且项目体量较大，对小美客服场景过于复杂。暂不推荐。

---

## 结论

| 工具 | 当前动作 | 未来触发条件 |
|------|---------|-------------|
| Claude Flow | 不装 | 需要多 Agent 协作时再评估 |
| Letta | 不装 | 需要跨会话长期记忆时再评估 |
| DeerFlow | 不装 | Docker 就绪 + 需要深度研究工作流时再评估 |

当前阶段继续用 Dify + Claude Code 单 Agent 模式，稳定可靠。
