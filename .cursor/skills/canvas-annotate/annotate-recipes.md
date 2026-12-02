# 画布交互标注寻源、通用上墙与失效巡检脚本

供 `canvas-annotate/SKILL.md` 调用。严格遵守 `figma-use` 环境约束：**所有节点创建统一用 `$fig`，严禁调用 `figma.create*`、`setPluginData`、`loadAllPagesAsync` 或 `primaryAxisSizingMode`**。

## 1. 二级样式寻源：扫描同文件已有标注参考（只读）

```javascript
// 用 $fig.query 跨页查找命名含「标注 / 交互说明 / Annotat / Redline」的顶层参考容器
const hits = $fig
  .query('FRAME[name*=标注], FRAME[name*=交互说明], FRAME[name*=Annotat], GROUP[name*=标注]')
  .values(['id', 'name', 'type', 'width', 'height']);
return hits.slice(0, 15);
```

找到候选参考后，对最贴切的 1–2 个参考节点用 `get_screenshot` 查看真实样式，读取其填充色、描边、圆角、字号与内边距，1:1 复刻其视觉语言。

## 2. 通用兜底方案：`$fig` 构建编号圆点 + 右侧 Auto Layout 标注卡

当项目无规范且用户同意采用通用兜底方案时，使用本模板。传入：
- `targetFrameId`: 被标注的业务画板 ID
- `items`: 已由设计师签字确认的条目数组：
  `[{ index, targetNodeId, category: "交互"|"数据"|"动效"|"待定", title, trigger, rule, exception, status: "confirmed"|"pending" }]`

```javascript
// 先发现本机可用字体，避免字体名缺失抛错
const available = await figma.listAvailableFontsAsync();
const hasFont = (fam, sty) => available.some((f) => f.fontName.family === fam && f.fontName.style === sty);
const regular = hasFont("PingFang SC", "Regular") ? { family: "PingFang SC", style: "Regular" }
  : hasFont("Noto Sans SC", "Regular") ? { family: "Noto Sans SC", style: "Regular" }
  : { family: "Inter", style: "Regular" };
const bold = hasFont("PingFang SC", "Semibold") ? { family: "PingFang SC", style: "Semibold" }
  : hasFont("Noto Sans SC", "Bold") ? { family: "Noto Sans SC", style: "Bold" }
  : { family: "Inter", style: "Bold" };

const frame = await figma.getNodeByIdAsync(targetFrameId);
if (!frame || !frame.absoluteBoundingBox) throw new Error("未找到目标画板");
const fBox = frame.absoluteBoundingBox;

function getTextPreview(node) {
  if (!node) return "";
  if (node.type === "TEXT") return String(node.characters || "").trim().slice(0, 24);
  const ts = $fig.query("TEXT", node).values(["characters", "visible"]);
  return ts.filter((t) => t.visible !== false).map((t) => String(t.characters || "").trim()).filter(Boolean).join("/").slice(0, 24);
}

// 预先收集所有目标控件的绝对坐标与文案指纹（只读阶段）
const resolved = [];
for (const it of items) {
  const target = it.targetNodeId ? await figma.getNodeByIdAsync(it.targetNodeId) : null;
  const tBox = target && target.absoluteBoundingBox ? target.absoluteBoundingBox : null;
  const relX = tBox ? Math.round(tBox.x - fBox.x) : -1;
  const relY = tBox ? Math.round(tBox.y - fBox.y) : -1;
  const preview = getTextPreview(target).replace(/[|\[\]]/g, "");
  resolved.push({ ...it, relX, relY, preview });
}

const PALETTE = {
  confirmed: { bg: "#FAF9F5", stroke: "#D9D7D0", badge: "#262624", ink: "#1C1C1A", sub: "#52524E" },
  pending:   { bg: "#FCECE8", stroke: "#D64F3B", badge: "#D64F3B", ink: "#8F261C", sub: "#6B332B" },
};

// 1) 构建编号圆点与右侧卡片
const pinNodes = [];
const cardNodes = [];

for (const it of resolved) {
  const p = it.status === "pending" ? PALETTE.pending : PALETTE.confirmed;
  if (it.relX >= 0) {
    pinNodes.push(
      $fig.autoLayout(
        {
          name: `标注/角标-${it.index}`,
          x: it.relX - 10,
          y: it.relY - 10,
          width: 24,
          height: 24,
          layoutSizingHorizontal: "FIXED",
          layoutSizingVertical: "FIXED",
          primaryAxisAlignItems: "CENTER",
          counterAxisAlignItems: "CENTER",
          cornerRadius: 12,
          fills: [figma.util.solidPaint(p.badge)],
        },
        [$fig.text({ characters: String(it.index), fontName: bold, fontSize: 12, fills: [figma.util.solidPaint("#FFFFFF")] })]
      )
    );
  }

  const lines = [];
  if (it.trigger) lines.push(`触发：${it.trigger}`);
  if (it.rule) lines.push(`规则：${it.rule}`);
  if (it.exception) lines.push(`异常/边界：${it.exception}`);

  const tag = it.status === "pending" ? "【待定·勿直接写死】" : `[${it.category || "交互"}] `;
  const refTag = it.targetNodeId ? ` [ref:${it.targetNodeId}|${it.status}|${it.relX},${it.relY}|${it.preview}]` : "";

  cardNodes.push(
    $fig.autoLayout(
      {
        name: `标注/说明卡-${it.index}-${it.title}${refTag}`,
        layoutMode: "VERTICAL",
        layoutSizingHorizontal: "FILL",
        layoutSizingVertical: "HUG",
        paddingTop: 12,
        paddingBottom: 12,
        paddingLeft: 14,
        paddingRight: 14,
        itemSpacing: 6,
        cornerRadius: 8,
        fills: [figma.util.solidPaint(p.bg)],
        strokes: [figma.util.solidPaint(p.stroke)],
        strokeWeight: it.status === "pending" ? 1.5 : 1,
      },
      [
        $fig.text({
          characters: `${tag}#${it.index} ${it.title}`,
          fontName: bold,
          fontSize: 14,
          layoutSizingHorizontal: "FILL",
          textAutoResize: "HEIGHT",
          fills: [figma.util.solidPaint(p.ink)],
        }),
        $fig.text({
          characters: lines.join("\n"),
          fontName: regular,
          fontSize: 12.5,
          lineHeight: { value: 19, unit: "PIXELS" },
          layoutSizingHorizontal: "FILL",
          textAutoResize: "HEIGHT",
          fills: [figma.util.solidPaint(p.sub)],
        }),
      ]
    )
  );
}

// 2) 组装外部独立标注总容器（不放进业务画板内部）
const listPanel = $fig.autoLayout(
  {
    name: "标注/右侧说明卡列表",
    layoutMode: "VERTICAL",
    width: 400,
    layoutSizingHorizontal: "FIXED",
    layoutSizingVertical: "HUG",
    itemSpacing: 12,
    x: fBox.width + 80,
    y: 0,
    fills: [],
  },
  cardNodes
);

const root = $fig.frame(
  {
    name: `标注/${frame.name}-交互说明 [frame:${frame.id}]`,
    x: fBox.x,
    y: fBox.y,
    width: fBox.width + 520,
    height: Math.max(fBox.height, 400),
    fills: [],
    clipsContent: false,
  },
  [...pinNodes, listPanel]
);

await $fig.done();

// 3) 坐标几何回验（确认右侧卡片栏未与主画板重叠）
const listBox = listPanel.node.absoluteBoundingBox;
const overlapMain = listBox ? listBox.x < fBox.x + fBox.width + 20 : false;
root.screenshot();

return {
  rootId: root.node.id,
  createdCardIds: cardNodes.map((c) => c.node.id),
  createdPinIds: pinNodes.map((p) => p.node.id),
  overlapMain,
};
```

## 3. 模式 B：改稿后失效标注巡检脚本（只读）

解析当前页中所有名称带 `[ref:...]` 指纹的标注卡，零插件依赖检查「指空 / 文案漂移 / 坐标错位」：

```javascript
const REF_RE = /\[ref:([^|]+)\|([^|]+)\|(-?\d+),(-?\d+)\|([^\]]*)\]/;
const FRAME_RE = /\[frame:([^\]]+)\]/;

const cards = $fig.query('FRAME[name*="[ref:"]').toArray();
const stale = [];

for (const card of cards) {
  const m = card.name.match(REF_RE);
  if (!m) continue;
  const [, targetNodeId, status, relXStr, relYStr, oldText] = m;
  const oldRelX = Number(relXStr);
  const oldRelY = Number(relYStr);

  const target = await figma.getNodeByIdAsync(targetNodeId);
  if (!target) {
    stale.push({ cardId: card.id, cardName: card.name, issue: "指空失效（目标控件已删除）" });
    continue;
  }

  const issues = [];
  const nowTexts = target.type === "TEXT"
    ? [target.characters]
    : $fig.query("TEXT", target).values(["characters", "visible"]).filter((t) => t.visible !== false).map((t) => t.characters);
  const nowPreview = nowTexts.map((s) => String(s || "").trim()).filter(Boolean).join("/").slice(0, 24).replace(/[|\[\]]/g, "");

  if (oldText && nowPreview && oldText !== nowPreview) {
    issues.push(`文案漂移（「${oldText}」→「${nowPreview}」）`);
  }

  // 向上找标注总容器绑定的业务画板 ID 做相对位移核对
  let cur = card.parent;
  let frameId = "";
  while (cur && cur.type !== "PAGE") {
    const fm = cur.name.match(FRAME_RE);
    if (fm) { frameId = fm[1]; break; }
    cur = cur.parent;
  }
  const frame = frameId ? await figma.getNodeByIdAsync(frameId) : null;
  if (frame && frame.absoluteBoundingBox && target.absoluteBoundingBox && oldRelX >= 0) {
    const dx = Math.round(target.absoluteBoundingBox.x - frame.absoluteBoundingBox.x) - oldRelX;
    const dy = Math.round(target.absoluteBoundingBox.y - frame.absoluteBoundingBox.y) - oldRelY;
    if (Math.abs(dx) > 40 || Math.abs(dy) > 40) {
      issues.push(`控件大幅位移（Δx=${dx}, Δy=${dy}），编号角标需同步`);
    }
  }

  if (issues.length) {
    stale.push({ cardId: card.id, cardName: card.name, targetNodeId, status, issues });
  }
}

return { checkedCards: cards.length, staleCount: stale.length, stale };
```
