# 手柄焦点流与多端操作体检参考与只读脚本

本文件为 `gamepad-nav-check` 同目录附件，提供键位口径映射、6 维判定细则、纯只读 `$fig` 坐标提取与四向寻路模拟脚本，以及交付规则表模板。

---

## 1. 手柄键位口径映射表

按用户记忆中的口径严格统一写法，不在同一份报告里混写：

| 功能语义 | 仅 Xbox 口径 | Xbox + PlayStation 双口径 | 三端对照（含 Switch） |
|---|---|---|---|
| 确认 / 主操作 | `A` | `A / ✕` | `A / ✕ / Switch-A(东)` |
| 返回 / 取消 | `B` | `B / ○` | `B / ○ / Switch-B(南)` |
| 次级操作（详情/卸载） | `X` | `X / □` | `X / □ / Y` |
| 辅助操作（筛选/排序） | `Y` | `Y / △` | `Y / △ / X` |
| 一级页签切换 | `LB / RB` | `LB·RB / L1·R1` | `LB·RB / L1·R1 / L·R` |
| 二级切页 / 翻页 / 缩放 | `LT / RT` | `LT·RT / L2·R2` | `LT·RT / L2·R2 / ZL·ZR` |
| 菜单 / 暂停 | `Menu` | `Menu / Options` | `Menu / Options / +` |
| 视图 / 地图 / 快捷栏 | `View` | `View / Touchpad` | `View / Touchpad / -` |
| 焦点移动 / 列表滚动 | `左摇杆 / 十字键` + `右摇杆(滚详情)` | 同左 | 同左 |

> 提示：涉及 Switch 跨平台发行时，在待确认项中主动提醒确认「港日版与欧美版东/南确认键随系统还是统一」。

---

## 2. 六维体检严重度分级标准

| 级别 | 定义 | 典型命中项 |
|---|---|---|
| **P0 操纵阻断** | 手柄玩家无法完成主流程或被困在页面中 | 按钮成为不可达孤岛；弹窗无 `B/○` 退路或焦点漏到背景层；关键操作仅靠 Hover/拖拽触发且无替代键；进屏无明确初始焦点 |
| **P1 体验降级** | 能操作但极其别扭、易误触或路径过长 | 多页签未配 `LB/RB` 只能一路按上回顶栏；不规则交错布局导致方向键跳飞；缺少明显聚焦态视觉（只靠微弱色差）；模态关闭后焦点掉回顶部而非原按钮；底部缺少有效键位提示栏 |
| **P2 顺手优化** | 细节可更贴合主机习惯 | 滑块缺少长按加速或左右步进说明；主内容与右侧详情区未明确「右摇杆滚详情」；次要提示文案偏小或紧贴 5% 安全区边缘 |

---

## 3. 纯只读 `$fig` 节点提取与 D-Pad 寻路模拟脚本

> 严格遵守本机 `use_figma` 约束：只使用 `$fig.query` 只读遍历当前目标画板，**不调用 `loadAllPagesAsync`、`setPluginData` 或任何写入 API**。

```js
// 参数：targetFrameId 为待检画板 nodeId（如 "123:456"）
const target = await figma.getNodeByIdAsync(targetFrameId);
if (!target || !("absoluteBoundingBox" in target)) {
  return { error: "目标画板不存在或无包围盒" };
}

const rootBox = target.absoluteBoundingBox;
const SKIP_NAME_RE = /^(标注\/|_排版\/|背景|bg$|bg_|decor|特效|fx_|安全区|safearea)/i;
const INTERACTIVE_RE = /(按钮|btn|button|tab|页签|卡片|card|item|条目|列表项|开关|switch|toggle|滑块|slider|输入|input|关闭|close|下拉|select|dropdown|筛选|filter|槽位|slot)/i;

function isSkippedAncestor(node) {
  let p = node;
  while (p && p.id !== target.id) {
    if (p.visible === false || p.locked === true) return true;
    if (SKIP_NAME_RE.test(p.name || "")) return true;
    p = p.parent;
  }
  return false;
}

// 1. 提取候选可聚焦控件（在组件实例或命名明确的交互节点边界收敛，不拆碎内部图标）
const rawCandidates = [];
const walk = (node) => {
  if (!node || node.visible === false || node.locked === true) return;
  if (node.id !== target.id && SKIP_NAME_RE.test(node.name || "")) return;

  const isCompInst = node.type === "INSTANCE";
  const nameHit = INTERACTIVE_RE.test(node.name || "");
  const box = node.absoluteBoundingBox;

  if (node.id !== target.id && box && box.width >= 16 && box.height >= 16 && (isCompInst || nameHit)) {
    const relX = +(box.x - rootBox.x).toFixed(1);
    const relY = +(box.y - rootBox.y).toFixed(1);
    const w = +box.width.toFixed(1);
    const h = +box.height.toFixed(1);
    // 排除整屏大容器误判
    const areaRatio = (w * h) / (rootBox.width * rootBox.height);
    if (areaRatio < 0.65) {
      let hasFocusVariant = false;
      let variantProps = null;
      if (isCompInst && node.componentProperties) {
        variantProps = Object.keys(node.componentProperties);
        hasFocusVariant = variantProps.some((k) => /focus|hover|select|state|状态|聚焦|选中/i.test(k));
      }
      rawCandidates.push({
        id: node.id,
        name: node.name,
        type: node.type,
        x: relX,
        y: relY,
        w,
        h,
        cx: +(relX + w / 2).toFixed(1),
        cy: +(relY + h / 2).toFixed(1),
        hasFocusVariant,
        variantProps,
        edgeMargin: {
          left: relX,
          top: relY,
          right: +(rootBox.width - (relX + w)).toFixed(1),
          bottom: +(rootBox.height - (relY + h)).toFixed(1),
        },
      });
      // 实例内部不再拆分
      if (isCompInst) return;
    }
  }

  if ("children" in node && Array.isArray(node.children)) {
    for (const child of node.children) walk(child);
  }
};
walk(target);

// 2. 四向锥形投影寻路模拟（与 UE CommonUI / 空间焦点路由口径对齐）
function findNeighbor(src, list, dir) {
  let best = null;
  let bestScore = Infinity;
  for (const dst of list) {
    if (dst.id === src.id) continue;
    const dx = dst.cx - src.cx;
    const dy = dst.cy - src.cy;
    let primary = 0;
    let secondary = 0;
    let overlap = false;

    if (dir === "RIGHT") {
      if (dx <= 4) continue;
      primary = dx;
      secondary = Math.abs(dy);
      overlap = !(dst.y + dst.h < src.y || dst.y > src.y + src.h);
    } else if (dir === "LEFT") {
      if (dx >= -4) continue;
      primary = -dx;
      secondary = Math.abs(dy);
      overlap = !(dst.y + dst.h < src.y || dst.y > src.y + src.h);
    } else if (dir === "DOWN") {
      if (dy <= 4) continue;
      primary = dy;
      secondary = Math.abs(dx);
      overlap = !(dst.x + dst.w < src.x || dst.x > src.x + src.w);
    } else if (dir === "UP") {
      if (dy >= -4) continue;
      primary = -dy;
      secondary = Math.abs(dx);
      overlap = !(dst.x + dst.w < src.x || dst.x > src.x + src.w);
    }

    // 主轴投影在 60° 锥形之外且无正交重叠时丢弃，避免离谱斜跳
    if (!overlap && secondary > primary * 1.45) continue;
    // 有正交投影重叠的邻居显著优先
    const score = primary + secondary * (overlap ? 0.6 : 2.2);
    if (score < bestScore) {
      bestScore = score;
      best = dst.id;
    }
  }
  return best;
}

const graph = {};
const inDegree = {};
for (const c of rawCandidates) inDegree[c.id] = 0;

for (const c of rawCandidates) {
  const edges = {
    UP: findNeighbor(c, rawCandidates, "UP"),
    DOWN: findNeighbor(c, rawCandidates, "DOWN"),
    LEFT: findNeighbor(c, rawCandidates, "LEFT"),
    RIGHT: findNeighbor(c, rawCandidates, "RIGHT"),
  };
  graph[c.id] = edges;
  for (const nxt of Object.values(edges)) {
    if (nxt) inDegree[nxt] = (inDegree[nxt] || 0) + 1;
  }
}

// 3. 检测孤岛（从左上主控件出发 BFS 不可达）与非对称跳飞（A->B 但 B 反方向不回 A）
const reachable = new Set();
if (rawCandidates.length > 0) {
  const start = [...rawCandidates].sort((a, b) => (a.y - b.y) || (a.x - b.x))[0];
  const q = [start.id];
  reachable.add(start.id);
  while (q.length) {
    const cur = q.shift();
    for (const nxt of Object.values(graph[cur] || {})) {
      if (nxt && !reachable.has(nxt)) {
        reachable.add(nxt);
        q.push(nxt);
      }
    }
  }
}

const unreachable = rawCandidates.filter((c) => !reachable.has(c.id)).map((c) => ({ id: c.id, name: c.name }));
const asymmetric = [];
const OPP = { UP: "DOWN", DOWN: "UP", LEFT: "RIGHT", RIGHT: "LEFT" };
for (const c of rawCandidates) {
  for (const dir of ["UP", "DOWN", "LEFT", "RIGHT"]) {
    const nxt = graph[c.id][dir];
    if (nxt && graph[nxt] && graph[nxt][OPP[dir]] !== c.id) {
      asymmetric.push({ from: c.name, fromId: c.id, dir, toId: nxt, backId: graph[nxt][OPP[dir]] });
    }
  }
}

// 4. 5% 电视安全区初筛（仅提示紧贴边缘的交互控件）
const safeX = rootBox.width * 0.05;
const safeY = rootBox.height * 0.05;
const outsideSafeArea = rawCandidates
  .filter((c) => c.edgeMargin.left < safeX || c.edgeMargin.right < safeX || c.edgeMargin.top < safeY || c.edgeMargin.bottom < safeY)
  .map((c) => ({ id: c.id, name: c.name, edgeMargin: c.edgeMargin }));

return {
  frame: { id: target.id, name: target.name, w: rootBox.width, h: rootBox.height },
  candidateCount: rawCandidates.length,
  candidates: rawCandidates.slice(0, 80),
  unreachable,
  asymmetricCount: asymmetric.length,
  asymmetricSample: asymmetric.slice(0, 15),
  outsideSafeArea,
};
```

> 使用注意：脚本结果必须结合 `get_screenshot` 做视觉二次核验——如果页面存在“普通 Frame 拼出来的按钮（未实例化也没叫按钮）”或“纯图标触发区”，由助手肉眼补入候选清单并在报告里说明。

---

## 4. 给研发的焦点导航规则表模板

体检完成后，除问题清单外，附以下可直接移交给程序的焦点契约表（按键名自动替换为用户记忆口径）：

### A. 进屏与焦点恢复规则
| 画面 / 模态 | 初始焦点落点 | 聚焦态视觉要求 | 返回键（`B / ○`）行为 | 模态关闭后焦点恢复 |
|---|---|---|---|---|
| 例：背包主界面 | 列表第 1 格（空背包时落左侧第 1 分类） | 2px 高亮外框 + 微放大 1.04x | 退出背包返回主场景 | — |
| 例：分解二次确认弹窗 | **「取消」按钮**（防误删） | 主高亮框 | 等同点「取消」并关弹窗 | 恢复至触发分解的物品格；若物品已耗尽则落下一格 |

### B. 分区导航与快捷键契约
| 区域 / 功能 | 方向键 / 摇杆规则 | 快捷肩键 / 功能键 | 边界行为（Wrap / Stop / 跨区） |
|---|---|---|---|
| 顶部页签栏 | 可不入方向键主链，直接用肩键切 | `LB·RB / L1·R1` 循环切换 | 首尾循环（Wrap） |
| 主物品网格 | 左摇杆 / 十字键四向移动 | `A / ✕` 选中 · `X / □` 快速装备 | 最右列按右 → 停在边缘（Stop）；最左列按左 → 跨入左侧分类栏 |
| 右侧详情滚动区 | **右摇杆上下滚动**（不抢主焦点） | — | 滚到底部停止 |
| 底部键位提示栏 | 不可聚焦（纯提示） | 随当前聚焦项动态刷新有效键 | — |
