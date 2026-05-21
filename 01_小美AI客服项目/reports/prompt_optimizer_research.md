# Prompt Optimizer 方案调研（非 Docker）

调研时间：2026-05-17
环境：Windows 11，无 Docker

## 首选：linshenkx/prompt-optimizer

| 项目 | 说明 |
|------|------|
| 类型 | 桌面 GUI |
| 语言 | 简体中文 / English / 繁體中文 |
| 模型支持 | Anthropic, OpenAI, Gemini, DeepSeek, 智谱AI, SiliconFlow |
| Claude 集成 | **MCP 协议支持**，可直接对接 Claude Code |
| 部署 | 免安装 portable .zip 或 .exe |
| 安全性 | 100% 客户端，数据不经过中间服务器 |
| GitHub | https://github.com/linshenkx/prompt-optimizer |

**选用理由**：中文界面、MCP 集成、完全本地、已有 Dify API Key 可复用。

## 备选：Prompt-Kitcha

| 项目 | 说明 |
|------|------|
| 类型 | 桌面工具（全局快捷键） |
| 操作 | 选中文本 → Ctrl+Shift+Space → 自动优化 |
| 离线支持 | 支持 Ollama 本地模型 |
| GitHub | https://github.com/DINAKAR-S/Prompt-Kitcha |

## 备选：Prompt Refiner

| 项目 | 说明 |
|------|------|
| 安装 | `winget install --id=PranavPeshwe.PromptRefiner -e` |
| 特点 | 单文件 .exe，有 CLI 模式 |
| 依赖 | 需要 GitHub Copilot 订阅 |

## 当前建议

**暂不安装任何工具**，先用人工检查清单保证 Prompt 质量。
等你实际感觉需要自动优化时，首选 `linshenkx/prompt-optimizer`。

## 人工 Prompt 检查清单

1. 角色是否明确？（"你是XX客服"）
2. 边界是否清晰？（什么能回答、什么转人工）
3. 语气要求是否具体？（亲和、不承诺、不推诿）
4. 输出格式是否约束？（分步骤、加粗关键词）
5. 禁词是否列出？（"不知道"、"不归我管"）
6. 转人工触发条件是否明确？
