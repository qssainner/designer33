---
name: figma-connect
description: 在 Figma 客户端名单内的客户端（Cursor、Codex）中接通 Figma 官方远程 MCP，获得 use_figma 改画布能力。当当前客户端是 Cursor 或 Codex、对话中没有 use_figma 工具、用户说「接通 Figma」「连 Figma」「Figma 改不了画布」，或 Figma 工具报授权错误时使用。不用于：WorkBuddy 等不在名单内的客户端（改用 figma-bridge-connect），以及已经接通后的读稿、找文件或改稿任务。
---

# 接通 Figma（白名单客户端）

改画布需要 Figma 官方远程服务 `https://mcp.figma.com/mcp`，并且客户端要在 Figma 的客户端名单里。Cursor、Codex 在名单内。WorkBuddy 不在名单内，填同一地址也会在授权时被拒绝，WorkBuddy 改用 `figma-bridge-connect`（本地画布桥）。两条通道的工具对照见 `../_figma-channel/通道对照.md`。

## 判断

当前对话里能调用 `use_figma`，并且有 `get_screenshot`、`create_session` 等官方工具：已接通。把项目卡「客户端」写成当前客户端（已有值就追加），状态改成「已接通 Figma」，返回 `AGENTS.md`。

只能调用 `get_screenshot`、`get_design_context` 等读取工具，没有 `use_figma`：连的是 Figma 桌面端或个人令牌，只能看稿。按下方步骤改接官方远程服务。

完全没有 Figma 工具：按下方步骤安装。

当前客户端是 WorkBuddy：停止本技能，加载 `figma-bridge-connect`。

## 步骤 · Cursor

开始引导前，确保右侧预览栏已打开并刷新项目看板（`http://127.0.0.1:8733/?client=cursor`），看板里会同步高亮「接通 Figma」图文步骤和一键复制指令，配合对话一步步引导。

一次只给一步，用户回复后再给下一步。

1. 请用户在 Cursor 对话框输入 `/add-plugin figma` 并发送，在弹窗里点确认。官方插件自带连接配置和 Figma 的改稿技能。
   - 插件装不上时：本包体的 `.cursor/mcp.json` 已经写好官方地址，可以跳过这一步。
2. 请用户打开 Cursor Settings → Tools & MCP，在 Figma 旁边点 Connect，浏览器弹出后点 Allow access。登录必须本人完成，用要改的文件有编辑权限的账号。
3. 请用户回到这个对话，发送「好了」。

## 步骤 · Codex

看板地址用 `http://127.0.0.1:8733/?client=codex`。一次只给一步。

1. 请用户在终端运行 `codex mcp add figma --url https://mcp.figma.com/mcp`（也可以在 Codex 应用的插件列表里安装 Figma）。
2. 请用户运行 `codex mcp login figma`，浏览器弹出后点 Allow access，用对稿件有编辑权限的账号。
3. 请用户重开 Codex 会话，回到这个对话发送「好了」。

## 排查

用户说好了，但工具仍不可用时，依次排查：

- Cursor：Tools & MCP 里 Figma 的开关是否打开。Codex：`codex mcp list` 里是否有 figma。
- 是否同时存在桌面端服务 `127.0.0.1:3845`。存在时请用户关掉它，否则远程端独有的改画布工具可能不出现。
- Cursor：命令面板执行 Clear All MCP Tokens，再 Connect 一次。Codex：重新执行 `codex mcp login figma`。
- 重启客户端后在本对话发「继续」。

## 禁止

- 不向用户索要个人访问令牌，也不把令牌写进任何文件。
- 不修改用户级配置 `~/.cursor/mcp.json`、`~/.codex/config.toml`；只引导用户自己操作。
