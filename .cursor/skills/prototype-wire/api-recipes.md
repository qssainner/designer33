# Prototype API 实操脚本配方与避坑清单

供 `prototype-wire/SKILL.md` 阶段 4 与阶段 6 调用，所有字段均对照官方 Figma Plugin API 校验。调用 `use_figma` 前先加载 `figma-use`。

## 1. 硬避坑清单（写错会导致整段回滚）

1. **禁止写 `action`（单数，已废弃）**：一律使用 `actions: [...]`（非空数组），且每条 `Reaction` 必须同时有合法的 `trigger` 和非空 `actions`。
2. **禁止赋值只读 Overlay 属性**：以下三个属性在 `FrameNode` 上为 `readonly`，**绝对不要写进脚本**（一旦抛出 `TypeError`，整次 `use_figma` 调用之前写入的连线也会全部回滚）：
   - `overlayPositionType`
   - `overlayBackground`
   - `overlayBackgroundInteraction`
3. **克隆再修改**：`node.reactions` 是只读数组，增量合并时必须用 `JSON.parse(JSON.stringify(node.reactions || []))` 深拷贝后再 `await node.setReactionsAsync(next)`。
4. **键盘触发类型名**：官方枚举是 **`ON_KEY_DOWN`**（不是 `KEY_DOWN`），需同时提供 `device` 与 `keyCodes`（`Esc` 的键码为 `27`）。
5. **方向性过渡必填 `matchLayers`**：使用 `MOVE_IN` / `MOVE_OUT` / `PUSH` / `SLIDE_IN` / `SLIDE_OUT` 时，必须带 `direction`（`'LEFT'|'RIGHT'|'TOP'|'BOTTOM'`）和 `matchLayers: false`（或 `true`）。

## 2. 增量合并连线工具函数（保留设计师已有交互）

```javascript
function cloneReactions(node) {
  return JSON.parse(JSON.stringify(node.reactions || []));
}

function triggerKey(t) {
  if (!t) return "NULL";
  if (t.type === "ON_KEY_DOWN") return `ON_KEY_DOWN:${t.device}:${(t.keyCodes || []).join(",")}`;
  return t.type;
}

// 增量写入：保留其他触发器的已有连线；若同一触发器已有连线，默认跳过（overwrite=false）避免覆盖手拉线
async function mergeReaction(node, newReaction, overwrite = false) {
  const list = cloneReactions(node);
  const key = triggerKey(newReaction.trigger);
  const idx = list.findIndex((r) => triggerKey(r.trigger) === key);
  if (idx >= 0) {
    if (!overwrite) return { status: "kept_existing", nodeId: node.id };
    list[idx] = newReaction;
    await node.setReactionsAsync(list);
    return { status: "updated", nodeId: node.id };
  }
  list.push(newReaction);
  await node.setReactionsAsync(list);
  return { status: "added", nodeId: node.id };
}
```

## 3. 常用 Reaction 模板

```javascript
// 1) 点击跳转页面（NAVIGATE + DISSOLVE / SMART_ANIMATE）
const clickNavigate = (destId, transitionType = "DISSOLVE", duration = 0.25) => ({
  trigger: { type: "ON_CLICK" },
  actions: [{
    type: "NODE",
    destinationId: destId,
    navigation: "NAVIGATE",
    transition: transitionType ? { type: transitionType, easing: { type: "EASE_OUT" }, duration } : null,
    preserveScrollPosition: false,
  }],
});

// 2) 点击打开原生浮层（OVERLAY；严禁在目标帧上写 overlayPositionType）
const clickOverlay = (overlayFrameId, duration = 0.2) => ({
  trigger: { type: "ON_CLICK" },
  actions: [{
    type: "NODE",
    destinationId: overlayFrameId,
    navigation: "OVERLAY",
    transition: { type: "DISSOLVE", easing: { type: "EASE_OUT" }, duration },
    preserveScrollPosition: false,
  }],
});

// 3) 点击返回上一页 / 关闭当前浮层
const clickBack = () => ({ trigger: { type: "ON_CLICK" }, actions: [{ type: "BACK" }] });
const clickClose = () => ({ trigger: { type: "ON_CLICK" }, actions: [{ type: "CLOSE" }] });

// 4) PC / 主机弹窗自动补挂 Esc 键关闭（挂在弹窗顶层 Frame 上）
const escClose = (useCloseAction = true) => ({
  trigger: { type: "ON_KEY_DOWN", device: "KEYBOARD", keyCodes: [27] },
  actions: [{ type: useCloseAction ? "CLOSE" : "BACK" }],
});

// 5) 加载页延时自动跳转（timeout 单位：秒）
const afterTimeoutNavigate = (destId, seconds = 1.5) => ({
  trigger: { type: "AFTER_TIMEOUT", timeout: seconds },
  actions: [{
    type: "NODE",
    destinationId: destId,
    navigation: "NAVIGATE",
    transition: { type: "DISSOLVE", easing: { type: "EASE_OUT" }, duration: 0.25 },
    preserveScrollPosition: false,
  }],
});
```

## 4. 设置滚动方向与流程起点

```javascript
// 为超长画板或内部列表容器开启竖向滚动（可选：'NONE' | 'HORIZONTAL' | 'VERTICAL' | 'BOTH'）
scrollFrame.overflowDirection = "VERTICAL";

// 若当前页还没有 flowStartingPoints，或目标入口不在其中，增量追加起点
const existing = [...(figma.currentPage.flowStartingPoints || [])];
if (!existing.some((p) => p.nodeId === startFrame.id)) {
  existing.push({ nodeId: startFrame.id, name: flowName || startFrame.name });
  figma.currentPage.flowStartingPoints = existing;
}
```

## 5. 阶段 6 拓扑体检只读脚本模板

传入本次参与原型的顶层画板 ID 数组 `frameIds`，一次性查出「死胡同、孤岛、Smart Animate 同名覆盖率、原生 Overlay 手补清单」：

```javascript
const frameSet = new Set(frameIds);
const incoming = new Map(frameIds.map((id) => [id, 0]));
const hasExit = new Map(frameIds.map((id) => [id, false]));
const overlayTargets = new Set();
const smartPairs = [];

function collectReactions(node, rootId) {
  for (const r of node.reactions || []) {
    for (const a of r.actions || []) {
      if (a.type === "BACK" || a.type === "CLOSE") hasExit.set(rootId, true);
      if (a.type === "NODE" && a.destinationId) {
        if (a.destinationId !== rootId) hasExit.set(rootId, true);
        if (frameSet.has(a.destinationId)) {
          incoming.set(a.destinationId, (incoming.get(a.destinationId) || 0) + 1);
        }
        if (a.navigation === "OVERLAY") overlayTargets.add(a.destinationId);
        if (a.transition && a.transition.type === "SMART_ANIMATE") {
          smartPairs.push([rootId, a.destinationId]);
        }
      }
    }
  }
  if ("children" in node) {
    for (const c of node.children) collectReactions(c, rootId);
  }
}

for (const id of frameIds) {
  const f = await figma.getNodeByIdAsync(id);
  if (f) collectReactions(f, id);
}

const startIds = new Set((figma.currentPage.flowStartingPoints || []).map((p) => p.nodeId));
const deadEnds = frameIds.filter((id) => !hasExit.get(id));
const orphans = frameIds.filter((id) => !startIds.has(id) && (incoming.get(id) || 0) === 0);

// 检查 Smart Animate 起止帧直接子层同名交集，偏低时提前预警
const smartAudit = [];
for (const [srcId, dstId] of smartPairs) {
  const src = await figma.getNodeByIdAsync(srcId);
  const dst = await figma.getNodeByIdAsync(dstId);
  if (!src || !dst || !("children" in src) || !("children" in dst)) continue;
  const srcNames = new Set(src.children.map((c) => c.name));
  const shared = dst.children.filter((c) => srcNames.has(c.name)).map((c) => c.name);
  smartAudit.push({ from: src.name, to: dst.name, sharedCount: shared.length, totalTargetChildren: dst.children.length });
}

return { deadEnds, orphans, overlayManualChecklist: [...overlayTargets], smartAudit };
```
