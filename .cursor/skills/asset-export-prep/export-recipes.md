# 导出检查与写入配方

**盘点时只读。** 两条画布通道都可用原生 Plugin API 读取指定节点的 `exportSettings`；查询动态 ID 用 `await figma.getNodeByIdAsync(id)`，读其他页面前先加载该页。逐画板遍历，遇重叠选择按 ID 去重；分页取回清单，不能用截断的返回值当全量。

## 如何解释导出预设

- 先看 `format`。PNG/JPG 的 `constraint` 缺省是 1×；`SCALE` 为倍率，`WIDTH`、`HEIGHT` 为目标像素，按宽高比估另一边。SVG 按矢量交付，不写位图倍率。PDF 等非目标预设记录并原样保留。
- 逻辑宽高乘倍率只是预计值。旋转、阴影、裁剪和 `useAbsoluteBounds` 会影响实际输出边界，空渲染边界不等于 0 px。几何差异只能提示可能存在透明边；无法看到像素时不报实测透明边宽。
- `contentsOnly: false` 允许邻近重叠内容进入导出；即使为 true，资源自己的背景仍会导出。SVG 的 `svgOutlineText`、`svgSimplifyStroke` 按项目需要核查，未显式配置时查当前 API 默认值，不当作关闭。
- 若边线有标注，把逻辑边距换算到输出像素：左/右按横向缩放，上/下按纵向缩放；检查非负且左右之和小于输出宽、上下之和小于输出高。保留圆角和描边，另标阴影是否算入。Unity 的像素边距不能直接作为 Unreal Brush 的归一化 Margin 填入。

## 如何查重名

对每个交付批次先确定输出根目录与保留子目录/扁平化策略。展开每个预设，使用图层名（注意 Figma 的斜杠分目录）、suffix 和格式扩展名构造当前路径，再按项目词表生成建议路径。分别按目标文件系统规范化路径、大小写与 Unicode 后分组，组内多条给出双方节点和冲突路径。对扁平化的管线再按 basename 检查；目录策略未知时标「若扁平化则碰撞」。

只在报告里标注空格、平台禁止字符、保留名和路径穿越段；不创建目录、不修改磁盘文件。建议名也要查重，不能用加序号掩盖两个资产是否应合并的问题。

## 确认后如何合并设置

1. 只读阶段保留每个节点的文件、范围、ID、原名和完整设置快照。变更行指定是「追加」还是「更新原数组第几条」，列明最终格式、倍率、后缀。已有等价设置不重复追加；相同格式可有多个倍率，不能按格式整组替换。
2. 确认后用同一个 fileKey 重新定位，复核节点仍在范围内、可写且未锁定，也没有锁定或实例祖先。若名字、目标范围或预设相对快照变动，跳过该节点、刷新差异；不要把过期数组写回。分批处理，记录已执行的 ID。
3. 下列纯函数只计算单条差异。对同一节点依次合并已获确认的行，再一次性赋回。输入 `op` 来自确认表：`index` 为原数组从 0 开始的下标，追加用 null；`preset` 只包含本次要补的字段。原有 SVG 与位图互转时不要丢失专用字段，改为预览一条追加方案再确认。

```js
function mergePreset(settings, { index, preset }) {
  const keys = Object.keys(preset);
  if (!keys.length || !keys.every(k => ['format', 'suffix', 'constraint'].includes(k)))
    throw Error('超出格式、倍率、后缀范围');
  if (index !== null && (!Number.isInteger(index) || index < 0 || index >= settings.length))
    throw Error('原预设不存在');
  const old = index === null ? {} : settings[index];
  const next = { ...old, ...preset };
  const raster = f => f === 'PNG' || f === 'JPG';
  if (![undefined, 'PNG', 'JPG', 'SVG'].includes(old.format) ||
      !['PNG', 'JPG', 'SVG'].includes(next.format) ||
      (old.format && raster(old.format) !== raster(next.format))) throw Error('需另列追加方案');
  if ('suffix' in preset && typeof preset.suffix !== 'string') throw Error('后缀须为字符串');
  if ('constraint' in preset && (!raster(next.format) || preset.constraint?.type !== 'SCALE' ||
      !Number.isFinite(preset.constraint.value) || preset.constraint.value <= 0))
    throw Error('只有位图可设置正倍率');
  const slot = s => JSON.stringify([s.format, s.suffix ?? '',
    raster(s.format) ? s.constraint?.type ?? 'SCALE' : null,
    raster(s.format) ? s.constraint?.value ?? 1 : null]);
  if (settings.some((s, i) => i !== index && slot(s) === slot(next)))
    throw Error('同格式、后缀和倍率的预设已存在，跳过并核对');
  return index === null ? [...settings, next] : settings.map((s, i) => i === index ? next : s);
}
```

4. 写前用最终数组再查一遍实际输出路径（不同倍率也可能因后缀为空而冲突），发现会引入覆盖的行不写。只在快照仍匹配且确有差异时设置 `node.exportSettings = merged`；禁止清空后重建、设置 `node.name` 或修改样式。重新读取并按字段比较，区分 API 补全的等价默认值与实际不符，逐项回报。

字段来源：[Figma ExportSettings](https://developers.figma.com/docs/plugins/api/ExportSettings/)。引擎口径参考：[Unity 九宫格](https://docs.unity3d.com/Manual/9SliceSprites.html)、[Unreal Slate Brush](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/SlateCore/Styling/FSlateBrush)。以本项目目标管线为准。
