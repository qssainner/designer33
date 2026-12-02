# 交付前规范体检只读扫描与低风险代修脚本

供 `design-lint/SKILL.md` 阶段 4 与 5.2 调用。调用 `use_figma` 前先加载 `figma-use`。

## 1. 全量只读体检脚本模板

传入：
- `targetFrameIds`: 待体检顶层画板 ID 数组
- `allowedFontSizes`: 来自 `layout.md` / `foundations.md` 的合法字号数组（若未建规范传 `null`）
- `allowedHexSet`: 来自 `foundations.md` 的合法十六进制色板数组（如 `["#FFFFFF", "#141413"]`，未建规范传 `null`）
- `safeInset`: 来自 `layout.md` 的安全区边距 `{ top, bottom, left, right }`（未建规范传 `null`）
- `checkMobileTouchTarget`: `boolean`（项目卡含手机端时为 `true`，阈值 `44px`）

```javascript
const DEFAULT_NAME_RE = /^(Frame|Group|Rectangle|Ellipse|Vector|Line|Polygon|Star|Text|Component|Instance)\s+\d+$/i;
const EXEMPT_PREFIX_RE = /^(标注\/|_排版\/|规范\/)/;
const INTERACTIVE_HINT_RE = /(按钮|图标|页签|返回|关闭|确认|取消|Tab|Btn|Button|Icon|Close|Back)/i;

const toHex = (c) =>
  "#" + [c.r, c.g, c.b].map((v) => Math.round(v * 255).toString(16).padStart(2, "0")).join("").toUpperCase();

const isSubpixel = (v) => typeof v === "number" && Math.abs(v - Math.round(v)) > 0.01;

const report = {
  summary: { scanned: 0, exempt: 0, lockedExempt: 0, defaultNamed: 0, hidden: 0, emptyFrames: 0 },
  p0: [],
  p1: [],
  p2: [],
  groupedWildColors: {},
  exemptList: [],
  autoFixCandidates: { subpixel: [], emptyFrames: [], hiddenLayers: [] },
};

const allowedFs = allowedFontSizes ? new Set(allowedFontSizes) : null;
const allowedHex = allowedHexSet ? new Set(allowedHexSet.map((h) => h.toUpperCase())) : null;

function getClipAncestor(node, stopId) {
  let cur = node.parent;
  while (cur && cur.id !== stopId) {
    if ("clipsContent" in cur && cur.clipsContent && cur.absoluteBoundingBox) return cur;
    cur = cur.parent;
  }
  return null;
}

for (const fid of targetFrameIds) {
  const frame = await figma.getNodeByIdAsync(fid);
  if (!frame || !frame.absoluteBoundingBox) continue;
  const fBox = frame.absoluteBoundingBox;

  function walk(node, inInstance) {
    report.summary.scanned++;

    // 1) 豁免判断（锁定图层 / 标注 / 规范板）
    if (node.locked) {
      report.summary.exempt++;
      report.summary.lockedExempt++;
      report.exemptList.push({ id: node.id, name: node.name, reason: "锁定图层自动豁免" });
      return;
    }
    if (EXEMPT_PREFIX_RE.test(node.name)) {
      report.summary.exempt++;
      if (!node.name.startsWith("_排版/")) {
        report.exemptList.push({ id: node.id, name: node.name, reason: "标注/规范层豁免" });
        return;
      }
    }

    // 2) 隐藏废弃层
    if ("visible" in node && !node.visible) {
      report.summary.hidden++;
      if (!inInstance) {
        report.p2.push({ id: node.id, name: node.name, type: "隐藏层", detail: "节点处于隐藏状态，确认是否废弃" });
        report.autoFixCandidates.hiddenLayers.push({ id: node.id, name: node.name });
      }
      return;
    }

    // 3) 默认命名快筛（仅统计实例外节点）
    if (!inInstance && DEFAULT_NAME_RE.test(node.name)) {
      report.summary.defaultNamed++;
      report.p2.push({ id: node.id, name: node.name, type: "默认命名", detail: "建议交接 naming-check 语义化命名" });
    }

    // 4) 空容器检测
    if (!inInstance && (node.type === "FRAME" || node.type === "GROUP") && node.children.length === 0) {
      const hasFill = "fills" in node && Array.isArray(node.fills) && node.fills.some((f) => f.visible !== false);
      const hasStroke = "strokes" in node && Array.isArray(node.strokes) && node.strokes.some((s) => s.visible !== false);
      if (!hasFill && !hasStroke) {
        report.summary.emptyFrames++;
        report.p2.push({ id: node.id, name: node.name, type: "空容器", detail: "无填充无描边且无子级" });
        report.autoFixCandidates.emptyFrames.push({ id: node.id, name: node.name });
      }
    }

    // 5) 亚像素检查（实例外）
    if (!inInstance && node.id !== fid && (isSubpixel(node.x) || isSubpixel(node.y) || isSubpixel(node.width) || isSubpixel(node.height))) {
      report.p1.push({
        id: node.id,
        name: node.name,
        type: "亚像素",
        detail: `x=${node.x.toFixed(2)}, y=${node.y.toFixed(2)}, w=${node.width.toFixed(2)}, h=${node.height.toFixed(2)}`,
      });
      report.autoFixCandidates.subpixel.push({ id: node.id, name: node.name });
    }

    // 6) 颜色规范检查（跳过图片填充与纯矢量插画）
    if ("fills" in node && Array.isArray(node.fills)) {
      const hasImage = node.fills.some((f) => f.type === "IMAGE" && f.visible !== false);
      if (hasImage) {
        report.summary.exempt++;
      } else {
        const boundFills = node.boundVariables && node.boundVariables.fills && node.boundVariables.fills.length > 0;
        const hasFillStyle = "fillStyleId" in node && node.fillStyleId && node.fillStyleId !== "";
        if (!boundFills && !hasFillStyle && allowedHex) {
          for (const f of node.fills) {
            if (f.type === "SOLID" && f.visible !== false) {
              const hex = toHex(f.color);
              if (!allowedHex.has(hex)) {
                report.groupedWildColors[hex] = report.groupedWildColors[hex] || [];
                report.groupedWildColors[hex].push({ id: node.id, name: node.name });
              }
            }
          }
        }
      }
    }

    // 7) 文本字号、混合文本样式与裁剪溢出检查
    if (node.type === "TEXT" && node.characters.trim()) {
      if (node.fontSize === figma.mixed || node.fontName === figma.mixed) {
        report.p1.push({ id: node.id, name: node.name, type: "混合文本样式", detail: "单文本框内混用多种字号或字体，请核对是否有意" });
      } else if (allowedFs && typeof node.fontSize === "number" && !allowedFs.has(node.fontSize)) {
        report.p1.push({ id: node.id, name: node.name, type: "野生字号", detail: `${node.fontSize}px 不在规范档位内` });
      }
      const box = node.absoluteBoundingBox;
      const clip = getClipAncestor(node, fid);
      if (box && clip && clip.absoluteBoundingBox) {
        const cb = clip.absoluteBoundingBox;
        if (box.x + box.width > cb.x + cb.width + 1 || box.y + box.height > cb.y + cb.height + 1) {
          report.p0.push({ id: node.id, name: node.name, type: "文本溢出裁剪", detail: `文本「${node.characters.slice(0, 16)}」超出裁剪容器 ${clip.name}` });
        }
      }
    }

    // 8) 安全区与移动端热区检查
    if (node.id !== fid && node.absoluteBoundingBox && INTERACTIVE_HINT_RE.test(node.name)) {
      const b = node.absoluteBoundingBox;
      if (checkMobileTouchTarget && (b.width < 44 || b.height < 44)) {
        report.p0.push({ id: node.id, name: node.name, type: "移动端热区偏小", detail: `${Math.round(b.width)}×${Math.round(b.height)}px（建议 ≥ 44×44px）` });
      }
      if (safeInset) {
        const out =
          b.x < fBox.x + safeInset.left - 1 ||
          b.y < fBox.y + safeInset.top - 1 ||
          b.x + b.width > fBox.x + fBox.width - safeInset.right + 1 ||
          b.y + b.height > fBox.y + fBox.height - safeInset.bottom + 1;
        if (out) {
          report.p0.push({ id: node.id, name: node.name, type: "安全区越界", detail: "疑似主交互控件落出规范安全区" });
        }
      }
    }

    if ("children" in node) {
      const childInInst = inInstance || node.type === "INSTANCE";
      for (const c of node.children) walk(c, childInInst);
    }
  }

  walk(frame, false);
}

return report;
```

## 2. 低风险项确认后一键代修脚本（仅用户点头后执行）

```javascript
// 1) 亚像素取整（不改组件实例内部与零宽/零高线条）
let fixedSubpixel = 0;
for (const id of confirmedSubpixelIds) {
  const n = await figma.getNodeByIdAsync(id);
  if (!n || n.id.startsWith("I")) continue;
  n.x = Math.round(n.x);
  n.y = Math.round(n.y);
  if ("resize" in n && n.width >= 1 && n.height >= 1) {
    n.resize(Math.round(n.width), Math.round(n.height));
  }
  fixedSubpixel++;
}

// 2) 删除用户核对确认废弃的空容器 / 隐藏层
let removedCount = 0;
for (const id of confirmedRemoveIds) {
  const n = await figma.getNodeByIdAsync(id);
  if (!n || n.id.startsWith("I")) continue;
  n.remove();
  removedCount++;
}

// 3) 完全同值纯色补绑已有颜色变量（遵循 gotchas.md：必须接住 setBoundVariableForPaint 返回的新 paint）
let boundCount = 0;
for (const { nodeId, variableId } of confirmedColorBinds || []) {
  const n = await figma.getNodeByIdAsync(nodeId);
  const v = await figma.variables.getVariableByIdAsync(variableId);
  if (!n || !v || !("fills" in n) || !Array.isArray(n.fills) || n.fills.length === 0) continue;
  const nextFills = n.fills.map((p) =>
    p.type === "SOLID" && p.visible !== false
      ? figma.variables.setBoundVariableForPaint(p, "color", v)
      : p
  );
  n.fills = nextFills;
  boundCount++;
}

return { fixedSubpixel, removedCount, boundCount };
```
