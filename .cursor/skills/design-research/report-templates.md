# 前期调研深度裁剪与 HTML 版式模板

供 `design-research/SKILL.md` 调用。所有 HTML 报告严格复用 `../_visual-kit/reader-kit.html` 的 4 段骨架（`DK HEAD` / `DK PAGE CSS` / `DK BODY TOP` / `DK BODY BOTTOM`）与 `html-spec.md` 硬约束，仅在 `DK PAGE CSS END` 后追加本文件提供的轻量扩展样式。

## 1. 摸底深度裁剪细则（对标 PaperXRay 思路）

### 1.1 四档熟悉度的内容与语言规则

| 档位 | 开头怎么写 | 术语处理 | 删掉什么 |
|---|---|---|---|
| **完全没接触过** | 新增 `h2`「0. 品类人话速通」：先用一句话电梯口吻说清这类产品怎么玩，再解释 2–3 个最核心的“承重机制” | **零裸术语**：每个行业词（如时间轴 JUMP、延迟因果、QTE）必须先给日常类比场景，最后才贴名词标签，禁用括号糊弄 | 不堆砌小众圈内梗和过度微观的参数 |
| **听说过大概** | 简短 `info` 卡补全各对标品的核心循环与行业站位，随后直接进入拆维对标 | 保留常见设计/游戏术语，仅对特定对标品的专有机制用一句话交代上下文 | 删掉品类起源与基础定义 |
| **亲自体验过** | 跳过所有玩法科普，首屏直接上「拆维对标（承重 vs 装饰）」与「核心设计冲突预警」 | 直接使用交互/状态机/HUD/多端操作术语 | 删掉品类定义、剧情梗概、基础玩法说明 |
| **非常熟 / 有经验** | 首屏直接切入「隐蔽反模式、细节取舍与多端底线」，用极高密度表格和冲突推演 | 直奔边界情况、失败重试成本、信息密度与操作映射 | 删掉所有常识性优缺点（如“美术精美”“操作简单”） |

### 1.2 「承重设计 vs 装饰皮囊」判断法
拆解任何对标亮点时，必须回答一句：**“如果把这项设计拿掉，它的核心体验会不会塌？”**
- **会塌 = 承重设计**（必须深挖机制原理与边界条件，例如《428》的时间轴 JUMP 与 Bad End 线索提示）。
- **不会塌 = 装饰皮囊**（只记为视觉/包装参考，不占用核心交互骨架预算）。

### 1.3 焦点模块 70% 加权规则
- 用户选择「全局立项摸底」：各主链路模块均匀展开。
- 用户勾选了 1–2 个明确开工模块（如「故事线/时间轴」「抉择选项页」）：
  - 主体分析、冲突拆解、模式 B 的对比阶段与模式 A 的采图清单，**约 70% 篇幅聚焦点名模块**；
  - 其余非焦点模块统一收进 `<details class="dk-fold-box">` 默认折叠，避免稀释阅读重心。

## 2. 证据边界标签约定

正文中每项核心结论通过轻量标签区分可信度来源（禁止把二手口碑或推演写成已实机验证的事实）：
- `<span class="tag tag-new">实机画面</span>`：基于已看到的截图、Figma 画板或亲测网页得出。
- `<span class="tag tag-change">玩家口碑</span>`：基于联网检索的 Steam / TapTap / 评测一手反馈汇总。
- `<span class="tag tag-focus">设计推演</span>`：基于多端操作规律、认知负荷与竞品拼装逻辑推演出的风险与建议。

## 3. 模式 B：横向对比板扩展 CSS 与 HTML 结构

模式 B（2–4 家实机截图横向精拆）需突破 `96ch` 常规文本栏宽，在 `/* ===== DK PAGE CSS END ===== */` 之后追加以下样式：

```css
/* ===== DR COMPARE BOARD ===== */
.dr-verdict-bar{background:var(--ink);color:var(--bg);border-radius:10px;padding:13px 18px;font-size:14px;line-height:1.65;margin:14px 0 22px}
.dr-verdict-bar b{color:#f5c18a}
.dr-legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12.5px;color:var(--ink-tertiary);margin:0 0 12px}
.dr-legend span{display:inline-flex;align-items:center;gap:5px}
.dr-dot{display:inline-block;width:7px;height:7px;border-radius:50%;flex:none}
.dr-dot.pro{background:var(--role-new)}
.dr-dot.con{background:var(--role-risk)}
.dr-dot.neu{background:var(--ink-tertiary)}

.dr-board{display:flex;flex-direction:column;gap:14px;margin:14px 0 28px}
.dr-cols-2{--dr-cols:180px repeat(2,minmax(0,1fr))}
.dr-cols-3{--dr-cols:172px repeat(3,minmax(0,1fr))}
.dr-cols-4{--dr-cols:156px repeat(4,minmax(0,1fr))}

.dr-head-row,.dr-stage-row{display:grid;grid-template-columns:var(--dr-cols);gap:12px;align-items:stretch}
.dr-prod-head{background:var(--surface-raised);border:1px solid var(--line);border-top:3px solid var(--p-color,var(--accent));border-radius:10px;padding:12px 14px}
.dr-prod-head h4{margin:0 0 4px;font-size:16px;font-weight:700;color:var(--ink)}
.dr-prod-head .dr-sub{font-size:12.5px;color:var(--ink-tertiary);margin:0 0 6px}
.dr-prod-head .dr-pill{display:inline-block;font-size:11.5px;font-weight:600;padding:1px 8px;border-radius:999px;background:var(--surface);color:var(--p-color,var(--accent));border:1px solid var(--line)}

.dr-stage-meta{background:var(--ink);color:var(--bg);border-radius:10px;padding:14px;display:flex;flex-direction:column;justify-content:space-between;gap:12px}
.dr-stage-num{font:700 20px/1 var(--mono);opacity:.45}
.dr-stage-name{font-size:15px;font-weight:700;margin:6px 0 6px}
.dr-stage-q{font-size:12.5px;opacity:.78;line-height:1.55;margin:0}
.dr-stage-win{border-top:1px solid rgba(255,255,255,.16);padding-top:10px;font-size:12.5px;line-height:1.5}
.dr-stage-win b{display:block;color:#f5c18a;margin-bottom:2px}

.dr-cell{background:var(--surface-raised);border:1px solid var(--line);border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:9px}
/* 非破坏性截图圈注容器：图片本体无损，点击 img 直接触发 reader-kit 灯箱看原图 */
.dr-shot{position:relative;border-radius:7px;overflow:hidden;border:1px solid var(--line);background:var(--surface);margin:0}
.dr-shot img{width:100%;display:block;aspect-ratio:16/10;object-fit:cover;cursor:zoom-in}
.dr-callout{position:absolute;border:2px solid var(--p-color,var(--accent));border-radius:5px;pointer-events:none;box-shadow:0 0 0 1px rgba(0,0,0,.35)}
.dr-pin{position:absolute;top:-9px;left:-9px;width:18px;height:18px;border-radius:50%;background:var(--p-color,var(--accent));color:#fff;font:700 11px/18px var(--sans);text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.4)}

.dr-cell-verdict{display:flex;align-items:center;gap:6px;font-size:13.5px;font-weight:700;color:var(--ink)}
.dr-points{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px;font-size:13px;line-height:1.55;color:var(--ink-secondary)}
.dr-points li{display:flex;align-items:flex-start;gap:7px}
.dr-points .dr-dot{margin-top:7px}
.dr-ref{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:var(--p-color,var(--accent));color:#fff;font:700 10.5px/1 var(--sans);flex:none;margin:2px 3px 0 0}

/* 底部双收口：综合评估矩阵 + 设计启示 */
.dr-bottom-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;margin:16px 0 24px}
.dr-panel{background:var(--surface-raised);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.dr-panel h3{margin:0 0 10px;font-size:16px}
.dr-score{display:inline-flex;gap:3px;vertical-align:middle;margin-right:6px}
.dr-score i{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--line)}
.dr-score i.on{background:var(--p-color,var(--accent))}
.dr-takeaway-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.dr-takeaway{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:11px 12px;font-size:13px;line-height:1.55}
.dr-takeaway h4{margin:0 0 4px;font-size:13.5px;display:flex;align-items:center;gap:6px}
.dr-takeaway .dr-src{margin-top:6px;font-size:12px;color:var(--ink-tertiary)}

@media(max-width:980px){
  .dr-head-row,.dr-stage-row,.dr-bottom-grid,.dr-takeaway-grid{grid-template-columns:1fr}
}
```

### 3.1 竞品主题色推荐（最多 4 家，克制高辨识）
- 竞品 1：`--p-color:#d97757`（暖橙）
- 竞品 2：`--p-color:#2f6fd6`（深蓝）
- 竞品 3：`--p-color:#2b8a5b`（松绿）
- 竞品 4：`--p-color:#7a56c2`（靛紫）

### 3.2 非破坏性编号圈注写法示例
圈注框用百分比定位（`left / top / width / height`）叠在 `.dr-shot` 内，且设置 `pointer-events:none`：
- 浏览报告时：一眼看清 ①②③ 框出的控件区域与下方点评一一对应；
- 点击截图时：直接穿透触发 `reader-kit.html` 自带的 `#dkLightbox`，看到**无任何红框遮挡的完整原图**。

```html
<figure class="dr-shot" style="--p-color:#2f6fd6">
  <img src="assets/demo/01-libtv-home.png" alt="LibTV 首页入口">
  <div class="dr-callout" style="left:18%;top:22%;width:32%;height:26%"><span class="dr-pin">1</span></div>
</figure>
```

### 3.3 采图与定位精度约束
- 圈注框必须对照刚读取过的真实截图位置估算百分比，避免框偏；若截图过小或元素分散无法精准框选，改用「局部裁切聚焦图 + 纯文字定位描述」，宁可不画框也不乱画框。
- 截图文件统一存放 `project/reports/assets/<短标题>/`，HTML 内一律使用相对路径 `assets/<短标题>/<文件名>.png`。
