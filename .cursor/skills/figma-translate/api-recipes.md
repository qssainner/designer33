# Figma 一键翻译 API 实操配方与爆框体检脚本

供 `figma-translate/SKILL.md` 阶段 4–6 调用。调用 `use_figma` 前先加载 `figma-use`。

## 1. 硬避坑清单

1. **混合字体文本框必用 `getRangeAllFontNames`**：直接写 `figma.loadFontAsync(node.fontName)` 在遇到 `figma.mixed` 时必抛错；必须对非空文本调用 `node.getRangeAllFontNames(0, node.characters.length)` 逐一加载。
2. **穿透组件实例安全覆写**：Figma 允许直接修改组件实例内部 `TEXT` 节点的 `characters`（以及字体/字号覆写），**不要**像 `naming-check` 那样在 `INSTANCE` 边界停下，也绝不能 `detachInstance()`。
3. **跨语种缺字回退**：英文稿常见 `Inter` / `SF Pro` / `Roboto` 等无中文字形的字体，翻中文前必须先加载并切换为可用中文字体（按优先级尝试 `PingFang SC` → `Noto Sans SC` → `Source Han Sans SC` → `Hiragino Sans GB`）；反之中文翻西文时，如规范指定西文字体优先切换。
4. **先克隆副本再改动**：始终在克隆出的副本画板内按相对路径或克隆后重新遍历写入，绝不误改原画板节点 ID。

## 2. 扫描画板文本与记录译前基线（只读）

```javascript
// 传入 targetFrameIds，递归扫描所有可见 TEXT 节点（穿透实例），记录译前几何基线
const PLACEHOLDER_RE = /^[\d\s.,:%+\-×xLv·/#()[\]{}<>!?]+$/;

function getClipAncestor(node, stopId) {
  let cur = node.parent;
  while (cur && cur.id !== stopId) {
    if ("clipsContent" in cur && cur.clipsContent && cur.absoluteBoundingBox) return cur;
    cur = cur.parent;
  }
  return null;
}

const results = [];
for (const fid of targetFrameIds) {
  const frame = await figma.getNodeByIdAsync(fid);
  if (!frame) continue;
  function walk(node, path) {
    if ("visible" in node && !node.visible) return;
    if (node.type === "TEXT" && node.characters.trim()) {
      const text = node.characters;
      const box = node.absoluteBoundingBox;
      const clip = getClipAncestor(node, fid);
      const clipBox = clip ? clip.absoluteBoundingBox : null;
      const fontSize = node.fontSize === figma.mixed ? "mixed" : node.fontSize;
      results.push({
        frameId: fid,
        nodeId: node.id,
        path,
        text,
        skipSuggest: PLACEHOLDER_RE.test(text.trim()),
        fontSize,
        width: box ? Math.round(box.width) : 0,
        height: box ? Math.round(box.height) : 0,
        autoResize: node.textAutoResize,
        clipWidth: clipBox ? Math.round(clipBox.width) : null,
        clipHeight: clipBox ? Math.round(clipBox.height) : null,
      });
      return;
    }
    if ("children" in node) {
      node.children.forEach((c, idx) => walk(c, `${path}/${idx}`));
    }
  }
  walk(frame, "root");
}
return results;
```

## 3. 右侧并排克隆副本画板

```javascript
// 在原画板右侧留 120px 克隆副本，并按节点路径建立原节点 → 副本节点映射
const clonedFrames = [];
for (const fid of targetFrameIds) {
  const orig = await figma.getNodeByIdAsync(fid);
  if (!orig || !orig.parent) continue;
  const copy = orig.clone();
  copy.name = `${orig.name} [${langCode}]`;
  copy.x = orig.x + orig.width + 120;
  copy.y = orig.y;
  orig.parent.appendChild(copy);
  clonedFrames.push({ origId: orig.id, copyId: copy.id, name: copy.name });
}
return clonedFrames;
```

## 4. 安全加载字体、应用映射与写入译文

```javascript
async function pickAvailableFont(candidates) {
  for (const font of candidates) {
    try {
      await figma.loadFontAsync(font);
      return font;
    } catch (_) {}
  }
  return null;
}

// 传入副本画板 ID 与 { path, translated, targetFont?, targetFontSize?, targetLineHeight? } 列表
function resolveByPath(root, path) {
  const parts = path.split("/").slice(1).map(Number);
  let cur = root;
  for (const idx of parts) {
    if (!cur || !("children" in cur) || !cur.children[idx]) return null;
    cur = cur.children[idx];
  }
  return cur;
}

async function applyTranslation(textNode, item, fallbackFont) {
  if (textNode.characters.length > 0) {
    const usedFonts = textNode.getRangeAllFontNames(0, textNode.characters.length);
    for (const f of usedFonts) await figma.loadFontAsync(f);
  } else if (textNode.fontName !== figma.mixed) {
    await figma.loadFontAsync(textNode.fontName);
  }

  const targetFont = item.targetFont || fallbackFont;
  if (targetFont) {
    await figma.loadFontAsync(targetFont);
    textNode.fontName = targetFont;
  }
  if (typeof item.targetFontSize === "number") {
    textNode.fontSize = item.targetFontSize;
  }
  if (item.targetLineHeight) {
    textNode.lineHeight = item.targetLineHeight;
  }
  textNode.characters = item.translated;
}
```

## 5. 伪本地化生成器（可选压测模式）

```javascript
// 按常见目标语种真实长度膨胀率生成带 [ ... ] 防截断标记的伪本地化字符串
const EXPANSION = { de: 0.35, ru: 0.35, fr: 0.25, es: 0.25, en: 0.3, default: 0.3 };
function pseudoLocalize(text, lang = "de") {
  const ratio = EXPANSION[lang] ?? EXPANSION.default;
  const padLen = Math.max(2, Math.ceil(text.length * ratio));
  return `[${text}${"·".repeat(padLen)}]`;
}
```

## 6. 译后精确像素溢出与 HUG 撑宽体检脚本

对比译前基线 `baselineByPath` 与副本画板译后几何尺寸，同时捕捉「固定框裁剪 `+N px`」「单行变多行」和「Auto Layout HUG 撑宽位移」：

```javascript
const risks = [];
for (const [path, base] of Object.entries(baselineByPath)) {
  const node = resolveByPath(copyFrame, path);
  if (!node || !node.absoluteBoundingBox) continue;
  const box = node.absoluteBoundingBox;
  const clip = getClipAncestor(node, copyFrame.id);
  const clipBox = clip ? clip.absoluteBoundingBox : null;

  const issues = [];
  // 1) 超出裁剪父容器边界（精确到 +N px）
  if (clipBox) {
    const overX = Math.round((box.x + box.width) - (clipBox.x + clipBox.width));
    const overY = Math.round((box.y + box.height) - (clipBox.y + clipBox.height));
    if (overX > 1) issues.push(`横向裁剪溢出 +${overX}px`);
    if (overY > 1) issues.push(`纵向裁剪溢出 +${overY}px`);
  }
  // 2) 单行变多行（译前高度近似单行，译后高度增长 >= 1.55 倍）
  const baseFs = typeof base.fontSize === "number" ? base.fontSize : 16;
  if (base.height <= baseFs * 1.7 && box.height >= base.height * 1.55) {
    issues.push(`单行折成多行（高 ${base.height} → ${Math.round(box.height)}px）`);
  }
  // 3) Auto Layout HUG 父容器被撑宽（Layout Shift 风险，即使未被裁剪也可能挤歪兄弟控件）
  const parent = node.parent;
  const parentHugs = parent && "layoutMode" in parent && parent.layoutMode !== "NONE" && parent.layoutSizingHorizontal === "HUG";
  const growW = Math.round(box.width - base.width);
  if (base.width > 0 && growW > Math.max(24, base.width * 0.35)) {
    issues.push(parentHugs ? `HUG 容器撑宽位移 +${growW}px（请检查是否挤歪相邻元素）` : `宽度膨胀 +${growW}px`);
  }

  if (issues.length) {
    risks.push({ nodeId: node.id, text: node.characters, issues });
  }
}
return risks;
```
