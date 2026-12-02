# 页面适配与调字号 · 脚本模板

以下 `use_figma` 脚本模板供 `layout-adapt` 在改前盘点与几何快照、无约束改尺寸、特殊矢量修复、以及改后三重硬门禁时按需取用。执行前务必加载 `figma-use`，并按当前文件的 `pageId`、目标画板 `nodeId` 与 `project/design-guide/layout.md` 规范值替换占位符。

## 1. 改前全量盘点与几何快照（只读）

写画布前运行一次：同时采集文本清单、零宽高矢量、周边坐标，以及用于改后对比的**几何快照**（按 `indexPath` 记录每个可见顶层节点与 `GROUP` 内子节点的视觉外框、宽高比、归一化中心、约束与风险编组标记）。

> 若采用「源画板不动、克隆到旁改尺寸」模式，副本的 `node.id` 会全部重生成；改后门禁通过 `indexPath`（如 `"2.1"`）与原画板快照精确配对。

```javascript
const page = await figma.getNodeByIdAsync('PAGE_ID');
await figma.setCurrentPageAsync(page);

const targetIds = ['FRAME_ID_1'];
const textRows = [];
const specialVectors = [];
const frameBounds = [];
const snapshots = {};

function relBox(node, frameBox) {
  const b = node.absoluteBoundingBox;
  if (!b || !frameBox) return null;
  const rx = b.x - frameBox.x;
  const ry = b.y - frameBox.y;
  const cx = rx + b.width / 2;
  const cy = ry + b.height / 2;
  return {
    rx: +rx.toFixed(2),
    ry: +ry.toFixed(2),
    w: +b.width.toFixed(2),
    h: +b.height.toFixed(2),
    cx: +cx.toFixed(2),
    cy: +cy.toFixed(2),
    aspect: b.height > 0 ? +(b.width / b.height).toFixed(4) : null,
    normCx: +(cx / frameBox.width).toFixed(4),
    normCy: +(cy / frameBox.height).toFixed(4),
  };
}

function scanGeometry(frame) {
  const fBox = frame.absoluteBoundingBox;
  const nodes = [];
  const riskGroups = [];
  const centeredCandidates = [];

  function walk(parent, prefix, parentGroupPath) {
    if (!('children' in parent)) return;
    parent.children.forEach((child, idx) => {
      if (!child.visible) return;
      const indexPath = prefix ? `${prefix}.${idx}` : `${idx}`;
      const box = relBox(child, fBox);
      const hasConstraints = 'constraints' in child;
      const constraints = hasConstraints ? child.constraints : null;

      nodes.push({
        indexPath,
        id: child.id,
        name: child.name,
        type: child.type,
        parentGroupPath,
        hasConstraints,
        constraints,
        rotation: 'rotation' in child ? Math.round(child.rotation * 10) / 10 : 0,
        box,
      });

      // 识别顶层近似居中的前景片区候选（非整屏底图），附带文字、边距与纵向意图提示供主动判定
      if (!prefix && box && box.w < fBox.width * 0.92 && box.h < fBox.height * 0.92) {
        if (Math.abs(box.normCx - 0.5) <= 0.04) {
          const hasText = child.type === 'TEXT' || ('findOne' in child && Boolean(child.findOne(n => n.visible && n.type === 'TEXT')));
          const vHint =
            Math.abs(box.normCy - 0.5) <= 0.06 ? 'near-center' :
            box.normCy < 0.35 ? 'top-band' :
            box.normCy > 0.65 ? 'bottom-band' : 'offset';
          centeredCandidates.push({
            indexPath, id: child.id, name: child.name, type: child.type,
            hasText,
            normCx: box.normCx, normCy: box.normCy,
            vHint,
            offsetFromCenterPx: Math.round(box.cy - fBox.height / 2),
            w: box.w, h: box.h,
            marginRatio: {
              top: +(box.ry / fBox.height).toFixed(3),
              bottom: +((fBox.height - (box.ry + box.h)) / fBox.height).toFixed(3),
              left: +(box.rx / fBox.width).toFixed(3),
              right: +((fBox.width - (box.rx + box.w)) / fBox.width).toFixed(3),
            },
          });
        }
      }

      // GROUP 无 constraints，展开扫描其内部后代以防双重缩放或组内撕裂
      if (child.type === 'GROUP') {
        const innerConstraints = new Set();
        const descendants = child.findAll(n => n.visible && 'constraints' in n);
        for (const d of descendants) {
          innerConstraints.add(`${d.constraints.horizontal}/${d.constraints.vertical}`);
        }
        const hasScale = [...innerConstraints].some(c => c.includes('SCALE'));
        if (hasScale || innerConstraints.size > 1) {
          riskGroups.push({
            indexPath, id: child.id, name: child.name,
            innerConstraints: [...innerConstraints],
            reason: hasScale ? '含 SCALE 子层，普通 resize() 会触发二次缩放' : '组内混合约束，普通 resize() 会撕裂编组',
          });
        }
        walk(child, indexPath, indexPath);
      }
    });
  }

  walk(frame, '', null);
  return {
    frameBox: fBox,
    nodes,
    riskGroups,
    centeredCandidates,
    needsAnchorDeclaration: centeredCandidates.length > 0,
  };
}

for (const id of targetIds) {
  const frame = await figma.getNodeByIdAsync(id);
  if (!frame) continue;
  frameBounds.push({
    id: frame.id, name: frame.name,
    x: Math.round(frame.x), y: Math.round(frame.y),
    w: Math.round(frame.width), h: Math.round(frame.height),
  });
  snapshots[frame.id] = scanGeometry(frame);

  for (const t of frame.findAllWithCriteria({ types: ['TEXT'] })) {
    if (!t.visible) continue;
    let p = t.parent;
    let inInstance = false;
    while (p && p.id !== frame.id) {
      if (p.type === 'INSTANCE') { inInstance = true; break; }
      p = p.parent;
    }
    textRows.push({
      frame: frame.name,
      id: t.id,
      chars: String(t.characters).slice(0, 20),
      fontSize: t.fontSize === figma.mixed ? 'mixed' : t.fontSize,
      auto: t.textAutoResize,
      alignH: t.textAlignHorizontal,
      alignV: t.textAlignVertical,
      opacity: Math.round(t.opacity * 100) / 100,
      inInstance,
      w: Math.round(t.width),
      h: Math.round(t.height),
    });
  }

  for (const v of frame.findAllWithCriteria({ types: ['VECTOR', 'LINE'] })) {
    if (v.visible && (v.width === 0 || v.height === 0)) {
      specialVectors.push({ id: v.id, name: v.name, w: v.width, h: v.height });
    }
  }
}

const bySize = {};
for (const r of textRows) {
  const k = String(r.fontSize);
  bySize[k] = (bySize[k] || 0) + 1;
}

return { frameBounds, totalTexts: textRows.length, bySize, textRows, specialVectors, snapshots };
```

## 2. 安全改画板尺寸与特殊矢量缩放

改画板尺寸一律用 `resizeWithoutConstraints`，切断 Figma 引擎对子层与 `GROUP` 后代的隐式约束联动；对旋转节点按 `absoluteBoundingBox` 中心平移校准，不裸改旋转前的局部 `x/y`。

```javascript
// 1) 无约束改画板尺寸（严禁先调用普通 frame.resize() 再脚本缩放）
function resizeCanvasSafely(frame, targetW, targetH) {
  frame.resizeWithoutConstraints(targetW, targetH);
}

// 2) 按视觉中心对齐节点（兼容旋转节点与编组）
function moveVisualCenterTo(node, frameBox, targetCx, targetCy) {
  const b = node.absoluteBoundingBox;
  if (!b || !frameBox) return;
  const curCx = (b.x - frameBox.x) + b.width / 2;
  const curCy = (b.y - frameBox.y) + b.height / 2;
  node.x += targetCx - curCx;
  node.y += targetCy - curCy;
}

// 3) 零宽 / 零高矢量顶点缩放（rescale() 对零尺寸线段可能失效）
function scaleZeroDimVector(node, scale) {
  const vn = node.vectorNetwork;
  node.vectorNetwork = {
    vertices: vn.vertices.map(v => ({
      x: v.x * scale,
      y: v.y * scale,
      strokeCap: v.strokeCap,
      strokeJoin: v.strokeJoin,
      cornerRadius: v.cornerRadius,
      handleMirroring: v.handleMirroring,
    })),
    segments: vn.segments,
    regions: vn.regions,
  };
  if (typeof node.strokeWeight === 'number') {
    node.strokeWeight = node.strokeWeight * scale;
  }
}
```

## 3. 改后三重硬门禁自检（只读）

将占位符替换为 `project/design-guide/layout.md` 的目标端规则，并传入改前盘点拿到的基准节点或直接指向未动的源画板 `SOURCE_FRAME_ID`。只有当 `pass === true` 时，才进入并排截图视觉复核。

```javascript
const page = await figma.getNodeByIdAsync('PAGE_ID');
await figma.setCurrentPageAsync(page);

// ===== 从 layout.md 与本次任务填入配置 =====
const SOURCE_FRAME_ID = 'SOURCE_FRAME_ID'; // 原位修改时传入改前快照 JSON；保留源画板时直接填源画板 ID
const TARGET_FRAME_ID = 'TARGET_FRAME_ID';
const SIBLING_FRAME_ID = null; // 分支 B 同高多宽适配时（如长屏对照短屏）填基准屏 ID；分支 A 同端清洗或单屏填 null
const TARGET_W = 0;
const TARGET_H = 0;
const SAFE = { left: 0, right: 0, top: 0, bottom: 0 }; // 从 layout.md 填入安全区边距
const ALLOWED_SIZES = new Set([/* 从 layout.md 填入允许字号档 */]);
const EXCEPTION_TEXT_IDS = new Set([/* 已登记原因的例外文本 ID */]);
const HUD_PATHS = new Set([/* 贴边 HUD 的顶层 indexPath，如 '3', '4' */]);
const STRETCH_ALLOWED_PATHS = new Set([/* 允许非等比裁切/拉伸的底图或分割线 indexPath */]);
const ANCHOR_PATH = '0'; // 主场景参照物 indexPath（如主玩法主体或底图）
// 第 4 节主动判定后显式声明的前景片区（分支 A 同端清洗留空 []）：
// 独立主体：{ path: '2', anchorMode: 'frame' | 'safe', vAlign: 'center' | 'ratio' }
// 附着装饰：{ path: '1', anchorMode: 'frame' | 'safe', follow: '2' }
// 场景实物：{ path: '1', anchorMode: 'scene' }
const FOREGROUND_SPECS = [/* 按盘点结果填入 */];

// 门禁默认容差（可按需要微调）
const ASPECT_TOL = 0.02;       // 宽高比形变上限 2%
const SCALE_TOL = 0.05;        // 同组倍率离群上限 5%
const DRIFT_TOL = 0.02;        // 相对锚点 / 比例位置归一化位移上限 2%
const TEAR_TOL = 0.05;         // GROUP 内部子节点倍率极差上限 5%
const CENTER_TOL_PX = 2;       // frame/safe 居中与附着偏移偏差上限（px）
const SIBLING_SIZE_TOL = 0.03; // 同端短/长屏前景尺寸一致性容差 3%
const SIBLING_Y_TOL = 0.02;    // 同端短/长屏前景纵向重心偏差上限 2%

function getRelBox(node, fBox) {
  const b = node.absoluteBoundingBox;
  if (!b || !fBox) return null;
  const rx = b.x - fBox.x;
  const ry = b.y - fBox.y;
  return {
    rx, ry, w: b.width, h: b.height,
    r: rx + b.width, b: ry + b.height,
    cx: rx + b.width / 2, cy: ry + b.height / 2,
    aspect: b.height > 0 ? b.width / b.height : null,
  };
}

function collectByPath(frame) {
  const fBox = frame.absoluteBoundingBox;
  const map = new Map();
  function walk(parent, prefix, parentGroupPath) {
    if (!('children' in parent)) return;
    parent.children.forEach((child, idx) => {
      if (!child.visible) return;
      const p = prefix ? `${prefix}.${idx}` : `${idx}`;
      map.set(p, {
        indexPath: p,
        id: child.id,
        name: child.name,
        type: child.type,
        parentGroupPath,
        box: getRelBox(child, fBox),
      });
      if (child.type === 'GROUP') walk(child, p, p);
    });
  }
  walk(frame, '', null);
  return { fBox, map };
}

const srcFrame = await figma.getNodeByIdAsync(SOURCE_FRAME_ID);
const dstFrame = await figma.getNodeByIdAsync(TARGET_FRAME_ID);

// ---- 门禁 1：画布尺寸、字号白名单、固定框与 Auto Layout 溢出 ----
const wrongCanvas = [];
const offSpec = [];
const fractional = [];
const fixedBoxRisk = [];
const autoLayoutOverflow = [];

if (Math.round(dstFrame.width) !== TARGET_W || Math.round(dstFrame.height) !== TARGET_H) {
  wrongCanvas.push({ id: dstFrame.id, name: dstFrame.name, w: dstFrame.width, h: dstFrame.height });
}

for (const t of dstFrame.findAllWithCriteria({ types: ['TEXT'] })) {
  if (!t.visible) continue;
  if (!EXCEPTION_TEXT_IDS.has(t.id)) {
    const fs = t.fontSize;
    if (typeof fs !== 'number') {
      offSpec.push({ id: t.id, chars: String(t.characters).slice(0, 16), fontSize: 'mixed' });
    } else {
      if (!Number.isInteger(fs)) fractional.push({ id: t.id, chars: String(t.characters).slice(0, 16), fontSize: fs });
      if (!ALLOWED_SIZES.has(fs)) offSpec.push({ id: t.id, chars: String(t.characters).slice(0, 16), fontSize: fs });
    }
  }
  if (t.textAutoResize === 'NONE' && (t.textAlignHorizontal === 'LEFT' || t.textAlignVertical === 'TOP')) {
    fixedBoxRisk.push({ id: t.id, chars: String(t.characters).slice(0, 16), alignH: t.textAlignHorizontal, alignV: t.textAlignVertical });
  }
  // 检查 FIXED 宽 Auto Layout 容器内文字是否视觉溢出父框
  const p = t.parent;
  if (p && 'layoutMode' in p && p.layoutMode !== 'NONE' && p.absoluteBoundingBox && t.absoluteBoundingBox) {
    const pb = p.absoluteBoundingBox;
    const tb = t.absoluteBoundingBox;
    if (tb.x < pb.x - 1 || tb.x + tb.width > pb.x + pb.width + 1 || tb.y < pb.y - 1 || tb.y + tb.height > pb.y + pb.height + 1) {
      autoLayoutOverflow.push({ id: t.id, parent: p.name, chars: String(t.characters).slice(0, 16) });
    }
  }
}

// ---- 门禁 2：几何还原对比（形变、倍率离群、相对锚点漂移、GROUP 撕裂）----
const src = collectByPath(srcFrame);
const dst = collectByPath(dstFrame);

const aspectDistortions = [];
const scaleOutliers = [];
const anchorDrifts = [];
const groupTears = [];
const safeAreaViolations = [];
const centerReport = [];

const scenePairs = [];
const groupChildRatios = new Map();

const srcAnchor = src.map.get(ANCHOR_PATH);
const dstAnchor = dst.map.get(ANCHOR_PATH);

for (const [p, d] of dst.map.entries()) {
  const s = src.map.get(p);
  if (!s || !s.box || !d.box) continue;
  const topPath = p.split('.')[0];
  const isHud = HUD_PATHS.has(topPath);

  // 真实视觉边界安全区校验（针对贴边 HUD）
  if (isHud && !p.includes('.')) {
    const viol = [];
    if (d.box.rx < SAFE.left - 1) viol.push(`left=${Math.round(d.box.rx)}<${SAFE.left}`);
    if (d.box.r > TARGET_W - SAFE.right + 1) viol.push(`right=${Math.round(d.box.r)}>${TARGET_W - SAFE.right}`);
    if (d.box.ry < SAFE.top - 1) viol.push(`top=${Math.round(d.box.ry)}<${SAFE.top}`);
    if (d.box.b > TARGET_H - SAFE.bottom + 1) viol.push(`bottom=${Math.round(d.box.b)}>${TARGET_H - SAFE.bottom}`);
    if (viol.length) safeAreaViolations.push({ indexPath: p, id: d.id, name: d.name, viol });
  }

  // 1) 宽高比形变门禁
  if (!STRETCH_ALLOWED_PATHS.has(topPath) && s.box.aspect && d.box.aspect) {
    const diff = Math.abs(d.box.aspect - s.box.aspect) / s.box.aspect;
    if (diff > ASPECT_TOL) {
      aspectDistortions.push({
        indexPath: p, id: d.id, name: d.name,
        srcAspect: +s.box.aspect.toFixed(3), dstAspect: +d.box.aspect.toFixed(3),
        diffPct: +(diff * 100).toFixed(1),
      });
    }
  }

  const ratioW = s.box.w > 0 ? d.box.w / s.box.w : null;
  const ratioH = s.box.h > 0 ? d.box.h / s.box.h : null;
  const ratio = ratioW && ratioH ? (ratioW + ratioH) / 2 : (ratioW || ratioH);

  // 收集非 HUD 场景件用于倍率离群与锚点漂移检测
  if (!isHud && !STRETCH_ALLOWED_PATHS.has(topPath) && ratio) {
    scenePairs.push({ p, s, d, ratio });
  }

  // 收集 GROUP 内部子层倍率用于撕裂检测
  if (d.parentGroupPath && ratio) {
    if (!groupChildRatios.has(d.parentGroupPath)) groupChildRatios.set(d.parentGroupPath, []);
    groupChildRatios.get(d.parentGroupPath).push({ indexPath: p, name: d.name, ratio });
  }
}

// 2) 同角色组倍率离群门禁（与中位数对比）
if (scenePairs.length >= 3) {
  const sorted = scenePairs.map(x => x.ratio).sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)];
  for (const item of scenePairs) {
    const dev = Math.abs(item.ratio - median) / median;
    if (dev > SCALE_TOL) {
      scaleOutliers.push({
        indexPath: item.p, id: item.d.id, name: item.d.name,
        ratio: +item.ratio.toFixed(3), median: +median.toFixed(3),
        devPct: +(dev * 100).toFixed(1),
      });
    }
  }

  // 3) 相对锚点漂移门禁（仅校验 scene 角色；已声明 frame/safe 的前景片区移交门禁 3 校验）
  const frameAnchoredPaths = new Set(
    FOREGROUND_SPECS.filter(s => s.anchorMode !== 'scene').map(s => s.path)
  );
  if (srcAnchor?.box && dstAnchor?.box) {
    for (const item of scenePairs) {
      const topPath = item.p.split('.')[0];
      if (frameAnchoredPaths.has(topPath)) continue;
      const expDx = (item.s.box.cx - srcAnchor.box.cx) * median;
      const expDy = (item.s.box.cy - srcAnchor.box.cy) * median;
      const actDx = item.d.box.cx - dstAnchor.box.cx;
      const actDy = item.d.box.cy - dstAnchor.box.cy;
      const errX = Math.abs(actDx - expDx) / TARGET_W;
      const errY = Math.abs(actDy - expDy) / TARGET_H;
      if (errX > DRIFT_TOL || errY > DRIFT_TOL) {
        anchorDrifts.push({
          indexPath: item.p, id: item.d.id, name: item.d.name,
          dxErrPx: Math.round(actDx - expDx),
          dyErrPx: Math.round(actDy - expDy),
        });
      }
    }
  }
}

// 4) GROUP 内部撕裂门禁
for (const [gp, list] of groupChildRatios.entries()) {
  if (list.length < 2) continue;
  const ratios = list.map(x => x.ratio);
  const minR = Math.min(...ratios);
  const maxR = Math.max(...ratios);
  if (maxR > 0 && (maxR - minR) / maxR > TEAR_TOL) {
    const gNode = dst.map.get(gp);
    groupTears.push({
      groupPath: gp, name: gNode?.name,
      minRatio: +minR.toFixed(3), maxRatio: +maxR.toFixed(3),
      children: list.map(x => ({ name: x.name, ratio: +x.ratio.toFixed(3) })),
    });
  }
}

// ---- 门禁 3：前景锚定声明校验 + 同端短/长屏一致性联合门禁 ----
const sibFrame = SIBLING_FRAME_ID ? await figma.getNodeByIdAsync(SIBLING_FRAME_ID) : null;
const sib = sibFrame ? collectByPath(sibFrame) : null;
const safeCx = SAFE.left + (TARGET_W - SAFE.left - SAFE.right) / 2;
const safeCy = SAFE.top + (TARGET_H - SAFE.top - SAFE.bottom) / 2;
const bgSrc = src.map.get(ANCHOR_PATH);
const bgDst = dst.map.get(ANCHOR_PATH);
const bgRatio = bgSrc?.box && bgDst?.box && bgSrc.box.w > 0 ? bgDst.box.w / bgSrc.box.w : null;

const anchorAlignmentViolations = [];
const crossScreenViolations = [];

for (const spec of FOREGROUND_SPECS) {
  const d = dst.map.get(spec.path);
  const s = src.map.get(spec.path);
  if (!d?.box) continue;

  const vsFrameCenter = { dx: Math.round(d.box.cx - TARGET_W / 2), dy: Math.round(d.box.cy - TARGET_H / 2) };
  const vsSafeCenter = { dx: Math.round(d.box.cx - safeCx), dy: Math.round(d.box.cy - safeCy) };
  const vsBgCenter = bgDst?.box ? { dx: Math.round(d.box.cx - bgDst.box.cx), dy: Math.round(d.box.cy - bgDst.box.cy) } : null;
  centerReport.push({
    indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
    vAlign: spec.vAlign || null, follow: spec.follow || null,
    vsFrameCenter, vsSafeCenter, vsBgCenter,
  });

  if (spec.anchorMode === 'frame' || spec.anchorMode === 'safe') {
    const ref = spec.anchorMode === 'frame' ? vsFrameCenter : vsSafeCenter;
    const refLabel = spec.anchorMode === 'frame' ? '画板' : '安全区';

    if (spec.follow) {
      // 附着层：校验相对主体的中心向量 ≈ 原稿相对向量 × 主体缩放倍率
      const hostDst = dst.map.get(spec.follow);
      const hostSrc = src.map.get(spec.follow);
      if (hostDst?.box && hostSrc?.box && s?.box && hostSrc.box.h > 0) {
        const k = hostDst.box.h / hostSrc.box.h;
        const expDx = (s.box.cx - hostSrc.box.cx) * k;
        const expDy = (s.box.cy - hostSrc.box.cy) * k;
        const errX = Math.round((d.box.cx - hostDst.box.cx) - expDx);
        const errY = Math.round((d.box.cy - hostDst.box.cy) - expDy);
        if (Math.abs(errX) > CENTER_TOL_PX || Math.abs(errY) > CENTER_TOL_PX) {
          anchorAlignmentViolations.push({
            indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
            reason: `附着层相对主体(${spec.follow})偏移异常 (errX=${errX}px, errY=${errY}px)`,
          });
        }
      }
    } else {
      // 独立前景主体：水平必查，纵向按 vAlign 分流
      if (Math.abs(ref.dx) > CENTER_TOL_PX) {
        anchorAlignmentViolations.push({
          indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
          reason: `水平偏离${refLabel}中心 ${ref.dx}px`,
        });
      }
      if (!spec.vAlign) {
        anchorAlignmentViolations.push({
          indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
          reason: '未声明 vAlign（center/ratio）或 follow，无法校验纵向定位',
        });
      } else if (spec.vAlign === 'center' && Math.abs(ref.dy) > CENTER_TOL_PX) {
        anchorAlignmentViolations.push({
          indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
          reason: `纵向偏离${refLabel}中心 ${ref.dy}px`,
        });
      } else if (spec.vAlign === 'ratio' && s?.box) {
        const expCy = spec.anchorMode === 'safe'
          ? SAFE.top + s.box.normCy * (TARGET_H - SAFE.top - SAFE.bottom)
          : s.box.normCy * TARGET_H;
        const errY = Math.round(d.box.cy - expCy);
        if (Math.abs(errY) / TARGET_H > DRIFT_TOL) {
          anchorAlignmentViolations.push({
            indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
            reason: `纵向偏离${refLabel}比例位置 ${errY}px`,
          });
        }
      }
    }
    // 同端基准屏（如短屏 vs 长屏）前景尺寸与纵向重心一致性校验（叠加在各自达标之上）
    const sb = sib?.map.get(spec.path);
    if (sb?.box && sb.box.w > 0 && sb.box.h > 0) {
      const wDiff = Math.abs(d.box.w - sb.box.w) / sb.box.w;
      const hDiff = Math.abs(d.box.h - sb.box.h) / sb.box.h;
      const yDiff = Math.abs(d.box.cy - sb.box.cy) / TARGET_H;
      if (wDiff > SIBLING_SIZE_TOL || hDiff > SIBLING_SIZE_TOL || yDiff > SIBLING_Y_TOL) {
        crossScreenViolations.push({
          indexPath: spec.path, name: d.name, anchorMode: spec.anchorMode,
          dstSize: `${Math.round(d.box.w)}x${Math.round(d.box.h)}`,
          sibSize: `${Math.round(sb.box.w)}x${Math.round(sb.box.h)}`,
          dyVsSiblingPx: Math.round(d.box.cy - sb.box.cy),
          reason: '与同端基准屏的前景尺寸或纵向重心不一致（疑似误吃背景裁切倍率/偏移）',
        });
      }
    }
  } else if (spec.anchorMode === 'scene') {
    if (d.box.rx < -1 || d.box.r > TARGET_W + 1 || d.box.ry < -1 || d.box.b > TARGET_H + 1) {
      anchorAlignmentViolations.push({
        indexPath: spec.path, name: d.name, anchorMode: 'scene',
        reason: '按场景裁切后主体越出画板边界，应改判为 frame/safe',
      });
    }
    if (bgRatio && s?.box && s.box.w > 0) {
      const itemRatio = d.box.w / s.box.w;
      if (Math.abs(itemRatio - bgRatio) / bgRatio > SCALE_TOL) {
        anchorAlignmentViolations.push({
          indexPath: spec.path, name: d.name, anchorMode: 'scene',
          reason: `声明为 scene 但缩放倍率(${itemRatio.toFixed(3)})与背景(${bgRatio.toFixed(3)})不一致`,
        });
      }
    }
  }
}

const pass =
  wrongCanvas.length === 0 &&
  offSpec.length === 0 &&
  fractional.length === 0 &&
  autoLayoutOverflow.length === 0 &&
  aspectDistortions.length === 0 &&
  scaleOutliers.length === 0 &&
  anchorDrifts.length === 0 &&
  groupTears.length === 0 &&
  anchorAlignmentViolations.length === 0 &&
  crossScreenViolations.length === 0;

return {
  pass,
  wrongCanvas,
  offSpec,
  fractional,
  fixedBoxRisk,
  autoLayoutOverflow,
  aspectDistortions,
  scaleOutliers,
  anchorDrifts,
  groupTears,
  safeAreaViolations,
  anchorAlignmentViolations,
  crossScreenViolations,
  centerReport,
};
```
