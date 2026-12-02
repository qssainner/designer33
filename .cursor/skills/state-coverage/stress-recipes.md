# 状态覆盖清单、动态压测预设与基线差分脚本

供 `state-coverage/SKILL.md` 调用。严格遵循 `figma-use` 环境约束（创建与编辑节点优先使用 `$fig`，不使用 `figma.create*` 或 `setPluginData`）。

## 1. 三源状态审计参考矩阵

### 1.1 通用 UI Stack 五态（来源：Scott Hurff《The UI Stack》）
- **空态（3 种不可混为一谈）**：
  1. `首次使用空态`：说明这里以后会有什么 + 明确的第一步引导按钮；
  2. `用户主动清空态`（如已领完/已清光）：正向完成反馈，不冒出新手引导；
  3. `筛选/搜索无结果态`：标明当前筛选条件 + 一键「重置筛选」入口。
- **加载态**：骨架屏或局部加载指示，优先匹配真实布局轮廓，避免整屏白板转圈。
- **部分加载态**：多数据源页面中某区块失败/缺失时，其余区块正常显示 + 局部温和重试提示。
- **错误态**：必须保留用户已输入/已选内容 + 人话原因 + 明确重试/返回动作，禁止冰冷错误码。

### 1.2 游戏高频边界态
- **资源/货币不足**：数值标红或置灰 + 明确指向获取途径或禁用提示；
- **冷却中（CD）**：倒计时/扇形遮罩 + 禁用点击态；
- **未解锁 / 权限受限**：锁形图标 + 清晰解锁条件（如“通关第 3 章解锁”）；
- **满级 / 数量上限**：按钮切换为「已满级/已达上限」不可点态，避免无效点击。

### 1.3 项目组件库专有状态发现脚本（只读）
扫描当前文件（及按需查关联库）中所有 `COMPONENT_SET`，汇总本项目独有的状态变体值（如 `大招就绪`、`危急`、`装备中`）：

```javascript
const sets = $fig.query("COMPONENT_SET").toArray();
const stateMap = {};
for (const s of sets) {
  const defs = s.componentPropertyDefinitions || {};
  for (const [propName, def] of Object.entries(defs)) {
    if (def.type === "VARIANT" && /(state|status|状态|阶段|模式|condition)/i.test(propName)) {
      stateMap[s.name] = stateMap[s.name] || {};
      stateMap[s.name][propName] = def.variantOptions || [];
    }
  }
}
return stateMap;
```

## 2. 动态数据压测预设库（按字段角色精准灌数）

跳过固定导航标题、固定按钮标签，仅对识别出的动态槽按角色灌入极限值：

| 字段角色（按图层名/原文形态识别） | 压测灌入样例 | 重点验证 |
|---|---|---|
| **玩家昵称 / 角色名** | `独孤求败天下第一绝世无双大侠客`（16–20 中文字） | 头像旁截断（`...`）与不挤歪等级/标签 |
| **标题 / 道具名 / 技能名** | `传说级太古混沌破晓之神圣炽天使圣剑·改` | 卡片标题单行/双行上限与折行撑高 |
| **长段描述 / 规则文案** | 原文长度 ×2.5 倍中文长段 | 容器是否支持纵向滚动、底部按钮是否被顶出屏 |
| **大数值 / 货币 / 战力 / 伤害** | `999,999,999`、`9999.9万`、`0`、`-99.9%` | 顶栏资源条、角标红点、价格按钮是否溢出 |
| **日期 / 倒计时** | `99天 23:59:59`、`2026/12/31 23:59` | 倒计时胶囊宽度是否撑爆 |
| **列表 / 网格容器** | 将含 ≥3 个重复项的列表克隆扩充为 ×3 倍条数 | 滚动裁切（`clipsContent`）与底部遮罩是否正常 |

## 3. 基线差分压测脚本（克隆 → 灌数 → 差分体检 → 自动清理）

传入：
- `sourceFrameId`: 原主画板 ID
- `mutations`: 压测改动列表 `[{ path, value }]`（`path` 为相对原画板的子索引路径如 `"root/1/0/2"`）
- `keepCopy`: `boolean`（默认 `false`：跑完报告即自动清理临时压测副本）

```javascript
function getClipAncestor(node, stopId) {
  let cur = node.parent;
  while (cur && cur.id !== stopId) {
    if ("clipsContent" in cur && cur.clipsContent && cur.absoluteBoundingBox) return cur;
    cur = cur.parent;
  }
  return null;
}

function auditFrame(rootFrame) {
  const map = {};
  function walk(node, path) {
    if ("visible" in node && !node.visible) return;
    if (node.type === "TEXT" && node.characters.trim() && node.absoluteBoundingBox) {
      const box = node.absoluteBoundingBox;
      const clip = getClipAncestor(node, rootFrame.id);
      const cb = clip ? clip.absoluteBoundingBox : null;
      const overX = cb ? Math.round((box.x + box.width) - (cb.x + cb.width)) : 0;
      const overY = cb ? Math.round((box.y + box.height) - (cb.y + cb.height)) : 0;
      const parent = node.parent;
      const parentHugs = !!(parent && "layoutMode" in parent && parent.layoutMode !== "NONE" && parent.layoutSizingHorizontal === "HUG");
      map[path] = {
        id: node.id,
        name: node.name,
        w: Math.round(box.width),
        h: Math.round(box.height),
        fs: typeof node.fontSize === "number" ? node.fontSize : 16,
        overX: overX > 1 ? overX : 0,
        overY: overY > 1 ? overY : 0,
        parentHugs,
      };
      return;
    }
    if ("children" in node) node.children.forEach((c, i) => walk(c, `${path}/${i}`));
  }
  walk(rootFrame, "root");
  return map;
}

function resolveByPath(root, path) {
  let cur = root;
  for (const idx of path.split("/").slice(1).map(Number)) {
    if (!cur || !("children" in cur) || !cur.children[idx]) return null;
    cur = cur.children[idx];
  }
  return cur;
}

const orig = await figma.getNodeByIdAsync(sourceFrameId);
if (!orig || !orig.parent) throw new Error("未找到目标主画板");

// 1) 记录原画板基线
const baseMap = auditFrame(orig);

// 2) 克隆临时压测副本
const copy = orig.clone();
copy.name = `[临时压测] ${orig.name}`;
copy.x = orig.x + orig.width + 160;
copy.y = orig.y;
orig.parent.appendChild(copy);

// 3) 灌入压测数据（先加载混合字体）
for (const m of mutations) {
  const n = resolveByPath(copy, m.path);
  if (!n || n.type !== "TEXT") continue;
  if (n.characters.length > 0) {
    for (const f of n.getRangeAllFontNames(0, n.characters.length)) await figma.loadFontAsync(f);
  } else if (n.fontName !== figma.mixed) {
    await figma.loadFontAsync(n.fontName);
  }
  n.characters = m.value;
}

// 4) 跑副本几何扫描并只提取「相对基线新引入」的破版项
const afterMap = auditFrame(copy);
const newlyBroken = [];
for (const [path, after] of Object.entries(afterMap)) {
  const before = baseMap[path];
  if (!before) continue;
  const issues = [];
  if (after.overX > before.overX + 1) issues.push(`新增横向裁剪溢出 +${after.overX}px`);
  if (after.overY > before.overY + 1) issues.push(`新增纵向裁剪溢出 +${after.overY}px`);
  if (before.h <= before.fs * 1.7 && after.h >= before.h * 1.55) {
    issues.push(`单行被迫折成多行（高 ${before.h} → ${after.h}px）`);
  }
  const growW = after.w - before.w;
  if (after.parentHugs && growW > Math.max(24, before.w * 0.35)) {
    issues.push(`HUG 容器撑宽位移 +${growW}px`);
  }
  if (issues.length) {
    newlyBroken.push({ origNodeId: before.id, name: before.name, path, issues });
  }
}

// 5) 默认清理临时压测副本，保持画布整洁
let keptCopyId = null;
if (keepCopy) {
  keptCopyId = copy.id;
} else {
  copy.remove();
}

return { testedCount: mutations.length, newlyBrokenCount: newlyBroken.length, newlyBroken, keptCopyId };
```
