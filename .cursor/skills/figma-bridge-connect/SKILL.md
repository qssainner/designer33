---
name: figma-bridge-connect
description: 在 WorkBuddy 等不在 Figma 客户端名单里的客户端中，接通本包体自带的「33号画布桥」，获得读写 Figma 画布的 use_figma 能力，并负责首次须知与画布桥问题速查。当当前客户端是 WorkBuddy 且对话里没有 figma-bridge 工具、用户说「接通 Figma」「WorkBuddy 连 Figma」「画布桥连不上」「为什么一直显示 Running」「评论怎么读不到」「再讲一遍须知」，或画布桥工具报错（含「速查 WB-xx」「插件未连接」「中继离线」「版本不一致」「命令超时」）时使用。不用于：Cursor、Codex 等白名单客户端（改用 figma-connect），以及接通后正常的读稿、找文件或改稿任务。
---

# 接通画布桥（WorkBuddy）

WorkBuddy 不在 Figma 官方远程 MCP 的客户端名单里，连 `https://mcp.figma.com/mcp` 在授权时会被拒绝。这和用什么模型无关。本包体改走 Figma 官方开放的 Plugin API：

```
WorkBuddy ⇄ figma-bridge 连接器（本机）⇄ 中继 127.0.0.1:9741 ⇄ Figma 桌面端「33号画布桥」插件
```

画布桥提供和官方同名的 `use_figma`（含 `$fig` 兼容层），技能里的脚本基本能原样跑。工具对照和边界见 `../_figma-channel/通道对照.md`。

同目录附件 **`WorkBuddy须知与速查.md`**：第 1 节是讲给设计师的首次须知，第 2 节是按编号 `WB-xx` 定位问题的速查表。

## 判断（按顺序，命中即停）

0. 用户在问画布桥相关的疑问，或报错里带 `速查 WB-xx`：读附件第 2 节，按编号或关键词定位后直接处理，不要从头走接通流程。
1. 对话里有 `mcp__figma-bridge__use_figma`：调 `list_files`。
   - 有 `alive: true` 的会话，且 `pluginVersion` 和 `serverVersion` 一致：再调一次 `ping` 确认文件名。已接通：
     - 项目卡「客户端」缺 WorkBuddy 就追加。**状态已是「就绪」时不要改动**（`AGENTS.md` 规定就绪项目换客户端只接通通道、不改状态）。只有状态还停在「未开始」或「已建档」时，才按引导流程推进。
     - `project/.assistant-prefs.json` 里 `workbuddyGuideShown` 不是 `true` 时：按附件第 1 节把首次须知讲给用户，讲完写成 `true`。
     - 刷新看板，返回 `AGENTS.md`。
   - 有会话但版本不一致：见速查 WB-04。
   - 没有会话：从第 4 步开始，请用户在目标文件里运行插件。
2. 对话里只有 `figma-bridge` 的其他工具、没有 `use_figma`：连接器还指向旧路径或旧版本。从第 1 步开始。
3. 完全没有 `figma-bridge` 工具：从第 1 步开始。

## 步骤

开始前先在预览面板打开或刷新项目看板 `http://127.0.0.1:8733/?client=workbuddy`，看板第 2 步会显示 WorkBuddy 版图文步骤。一次只给一步，用户回复后再给下一步。

1. 请用户双击工程根目录的 **`接通 WorkBuddy`**（Mac 是 `.command`，Windows 是 `.cmd`，按项目卡「电脑系统」只说一个）。第一次双击被系统拦下按 `designer-onboarding` 第 5 节处理。脚本会自动做这些事：
   - 找到 Node（优先用 WorkBuddy 自带的）。
   - 停掉占着 9741 端口的旧中继。
   - 把 `figma-bridge` 写进 `~/.workbuddy/mcp.json`（Windows 是 `%USERPROFILE%\.workbuddy\mcp.json`）：只改这一项，写之前自动备份。
   - 本机没有 Python 时，窗口里会先问要不要装便携版（约 20 MB，装在用户目录），答 `y` 即可。
   - 打开插件目录，并把插件清单路径复制到剪贴板。

   当前会话能执行命令时，也可以由助手代跑，再把输出结果转述给用户：Mac `bash tools/runtime/py.sh tools/scripts/connect_workbuddy.py --no-open`，Windows `tools\runtime\py.cmd tools\scripts\connect_workbuddy.py --no-open`。退出码 3 表示没有 Python，按 `AGENTS.md`「运行环境与脚本入口」征得同意后再装（速查 RT-01）。
2. 请用户在 WorkBuddy 里点「信任」：左下角「+」→ **Connectors** → 右下角 **Manage connectors** → 面板右上角 **Custom connectors** → `figma-bridge` → **信任 / Trust**。然后**完全退出并重开 WorkBuddy**。新的连接器配置要重启客户端才会读取，只新开会话不够。
3. 安装插件（每台电脑只需一次），先问用户公司是否已经发布了组织版插件：
   - **已发布组织版**：在 Figma 桌面端按 `⇧I` / `Shift+I` 打开 **Resources → Plugins → 搜索「33号画布桥」**，在组织（Organization）分类里找到后直接运行，不需要导入。发布方法见 `tools/figma-bridge/组织版插件发布.md`。
   - **没有组织版**：**Plugins → Development → Import plugin from manifest…**，在文件框粘贴路径（已在剪贴板；Mac 先按 `⌘⇧G` 再粘贴，Windows 直接在文件名框 `Ctrl+V` 回车），选中 `tools/figma-bridge/plugin/manifest.json`。
4. 请用户打开要改的文件，按 **`⌘⌥P`** / **`Ctrl+Alt+P`**（或 `⌘/` / `Ctrl+/` 搜「33号画布桥」）运行插件。看到「33 号画布桥已连接：<文件名>」就成功了。
   - 以后打开同一个文件，直接点右侧属性栏的「重新连接画布桥」即可（先点一下空白画布才会显示）。
   - 认准「33号画布桥（无白名单agent改稿用）」，见速查 WB-06。
   - 顶部常驻的「Running … + Cancel」是正常现象，见速查 WB-05。
5. 请用户回到对话发「好了」，再按上方「判断」自检一遍。

## 排查

按附件第 2 节的编号定位。没有对应编号的新问题，按「中继 → 插件 → 文件 → 脚本」的顺序排查，解决后把它补进速查表。

## 安全边界

- 中继只监听本机 `127.0.0.1`，并拒绝来自浏览器网页的连接。不要改成对局域网开放。
- `use_figma` 能执行任意 Plugin API 脚本。动正式稿之前，按 `AGENTS.md`「所有改稿任务都要遵守」先列清单、经确认再写；写之前先 `ping` 核对文件名。
- 不向用户索要 Figma 个人访问令牌，也不把任何令牌写进文件。
