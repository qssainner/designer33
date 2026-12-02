# 33号画布桥

让不在 Figma 官方远程 MCP 名单里的客户端（如 WorkBuddy）也能读写 Figma 画布。

```
WorkBuddy ⇄ relay/（本机 MCP + 中继 127.0.0.1:9741）⇄ plugin/（Figma 桌面端插件，Plugin API）
```

## 用法

设计师只需要双击工程根目录的 `接通 WorkBuddy`（Mac `.command` / Windows `.cmd`），按提示操作即可。排障时双击本目录的 `自检`。两个入口的逻辑都在 `tools/scripts/`（Python，双平台共用）。

## 目录

| 路径 | 内容 |
|---|---|
| `relay/` | 中继与 MCP 服务（Node ≥ 18，零安装；`node_modules/ws` 已内置） |
| `plugin/` | Figma 开发插件：`manifest.json` + `code.js` |
| `自检.command` / `自检.cmd` | 检查中继、在线文件和插件版本 |
| `_find-node.sh` | 查找可用的 Node：优先系统 Node，其次 WorkBuddy 自带的 |
| `start-mcp.sh` / `start-mcp.cmd` | WorkBuddy 连接器的启动入口（Mac / Windows）：每次启动时现找 Node，WorkBuddy 升级换了 Node 路径也不用重新接通 |
| `组织版插件发布.md` | 发布成 Figma 组织私有插件的步骤与待实测项 |
| `exports/` | `export_node` 导出的图片（运行后生成） |

## 相对上游的改动

基于 [figma-local-bridge](https://github.com/TheoWang/figma-local-bridge) 0.3.0（MIT，见 `LICENSE-figma-local-bridge.txt`），版本号记为 `0.3.0-33.1`：

1. **新增 `use_figma`**：与官方远程 MCP 同名同约定。在插件沙箱里执行一段 async 函数体，可以用 `figma`、`await`，用 `return` 返回结果，`console.log` 的内容随结果返回。执行前会打撤销点：报错时自动撤回本次改动；成功时整段脚本合成一步撤销。
2. **新增 `$fig` 兼容层**：实现官方 `$fig` 构建器的常用子集，包括查询、构建、修改、截图。未实现的方法调用时会直接报错，并提示改用原生 API。
3. **安全加固**：中继默认只监听 `127.0.0.1`；拒绝所有带 `Origin` 头的 WebSocket 握手，也就是浏览器网页发起的连接，防止网页借 localhost 向 Figma 下发脚本。
4. **插件清单**：改为独立 id `designer33-canvas-bridge`；开启 `enablePrivatePluginApi` 以拿到真实 fileKey（官方链接里的 fileKey 可直接路由）；声明 `teamlibrary` 权限以读取已启用库的变量集合。
5. 去掉可选依赖 `sharp`，因此 `import_svg` 不可用。需要放 SVG 时用 `use_figma` 里的原生 API。

工具对照与通道边界见 `.cursor/skills/_figma-channel/通道对照.md`。
