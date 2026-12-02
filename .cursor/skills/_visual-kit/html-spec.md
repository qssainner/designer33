# 设计可视化 HTML 交付规格

供 `requirement-brief` 及后续可视化报告类技能共用。页面骨架与交互标注层全部复用同目录的 `reader-kit.html`，不另起炉灶。

## 1. 骨架复用（整段复制，不改内部实现）

生成单文件 HTML 报告时，从 `reader-kit.html` 原样复制以下 4 段块：
- `DK HEAD`（防闪白明暗主题初始化）
- `DK PAGE CSS`（Claude 暖纸风版式、P0/P1/P2 分层、图文卡、灯箱、筛选表、勾选清单、步进器与标注层样式）
- `DK BODY TOP`（顶栏 ☰ / ◐ / ✎ / ⤓ + 目录栏 + `<main>`）
- `DK BODY BOTTOM`（`</main>` + `#dkLightbox` + `#design-notes` 数据块 + `DK JS`）

**硬约束**：
1. 正文写在 `<main>` 内，`h2`、`h3` 必须是 `<main>` 的直接子元素。
2. 加粗用 `<b>`，禁止在正文里残留 Markdown 的 `**` 或 `##`。
3. 填好 `#design-notes` 里的 `doc` 元数据：`{"title":"报告标题","source":"对照文档来源","made":"YYYY-MM-DD","skill":"技能名"}`，`marks`、`folds` 保持空数组，`checks` 保持空对象 `{}`。
4. 若有自定义脚本，一律放进 `DESIGN_KIT.ready(function(){ ... })`，不在 `ready` 之前改动 DOM。

## 2. 优先级分层与设计师 5 色标签

- **优先级徽章**：`<span class="pri pri-0">P0</span>`（阻塞开工红线）、`<span class="pri pri-1">P1</span>`（核心大改/新画模块，必配图）、`<span class="pri pri-2">P2</span>`（次要细节/沿用/废弃，默认折叠）。
- **5 色角色标签**：`<span class="tag tag-new">新增</span>`、`<span class="tag tag-change">改动</span>`、`<span class="tag tag-risk">待问策划</span>`、`<span class="tag tag-drop">已废弃</span>`、`<span class="tag tag-focus">表现顶点</span>`。

## 3. 核心视觉组件（防文字墙）

- **P1 图文重点卡**（`.dk-p1-card`）：含标题 + 标签 + Figma 跳转链接 + 一句话定性 + 截图区（`.dk-fig-pair` 新旧双图并排，或 `.dk-fig-single` 单图聚焦；图内所有 `.dk-fig img` 自动支持点击灯箱放大）+ 不超过 3 条核心要点（`.dk-p1-points`）。
  - 截图文件存放在 `project/reports/assets/<短标题>/<图名>.png`，HTML 内使用相对路径 `assets/<短标题>/<图名>.png`（避免 base64 塞爆文件）。
- **P2 默认折叠次要明细**（`<details class="dk-fold-box">`）：次要微调、沿用规则、已废弃旧方案一律默认收起，内含 `.dk-filter` 筛选条与 `<table class="t">`，查细节时再展开。
- **P0 待确认勾选清单**（`.dk-checklist`）：带勾选持久化与一键复制未确认项发策划按钮。
- **分步推演器**（`.dk-stepper`）：用于演示多步交互流程或状态流转。
- **按需触发 Agent 按钮**（`.dk-card-foot` + `<button class="dk-ask-btn" data-ask-agent="指令文本">生成提示词</button>`）：用于不在初稿里预生成的衍生能力（如按需生成生图提示词）。通过本地服务 `/api/send-to-cursor` 优先自动填入 Cursor 对话框，未授辅助功能权限或在 Windows 上时自动降级为已复制（用户手动粘贴）。

## 4. 右侧屏直接打开与批注自动写回（必做）

1. 报告文件写入 `project/reports/<短标题>-<类型>.html`。
2. 确认本机 `127.0.0.1:8733` 看板服务正在运行（未启动时按 `AGENTS.md`「运行环境与脚本入口」的启动看板命令以后台任务运行）。
3. 立刻调用 `cursor-ide-browser` 的 `browser_navigate`，参数固定为：
   - `url`: `http://127.0.0.1:8733/reports/<URL 编码后的文件名>`
   - `position`: `"side"`
   - `newTab`: `true`
4. 通过 `127.0.0.1:8733/reports/...` 打开时，页面内勾选、划线批注和点击 `⤓` 会自动通过 `POST /api/reports/save` **静默写回本地 HTML 文件**，无需弹出浏览器下载框。下次对话继续该需求时，先读取 `#design-notes` 里的最新批注与勾选状态。
