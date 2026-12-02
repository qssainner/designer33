// 33 号设计师助手 · 画布桥（基于 MIT 开源 figma-local-bridge 0.3.0 扩展：新增 runScript = use_figma 等价能力）。
// Figma Local Bridge 插件主沙箱：通过 fetch 长轮询本地中继取命令，
// 执行 Figma 操作后 POST 结果回去。插件沙箱没有 WebSocket，但有 fetch，长轮询更稳。
// 端口与中继一致（默认 9741）；如需改端口，两处同步修改。

var SERVER = 'http://localhost:9741';
var PLUGIN_VERSION = '0.3.0-33.2';
var instanceId = Math.random().toString(36).slice(2, 8);
var sessionId = null;
var fileKey = (typeof figma.fileKey === 'string' && figma.fileKey) || ('name:' + figma.root.name);
var notifiedFailure = false;
var notifiedSuccess = false;
var lastBootId = null;

function sleep(ms) {
  return new Promise(function (resolve) {
    setTimeout(resolve, ms);
  });
}

// documentAccess: dynamic-page 下同步 getNodeById 会直接抛错，统一走异步版本（两种模式都可用）。
async function nodeById(id) {
  if (!id) return null;
  if (typeof figma.getNodeByIdAsync === 'function') return figma.getNodeByIdAsync(id);
  return figma.getNodeById(id);
}

async function hello() {
  var res = await fetch(
    SERVER + '/hello?fileKey=' + encodeURIComponent(fileKey) +
      '&fileName=' + encodeURIComponent(figma.root.name) +
      '&version=' + PLUGIN_VERSION +
      '&instanceId=' + instanceId,
  );
  var data = await res.json();
  if (!(data && data.sessionId)) throw new Error('握手未获 sessionId（中继版本过旧？）');
  sessionId = data.sessionId;
}

async function pollLoop() {
  for (;;) {
    try {
      if (!sessionId) await hello();
      var res = await fetch(SERVER + '/poll?sessionId=' + encodeURIComponent(sessionId));
      var data = await res.json();
      if (!notifiedSuccess) {
        notifiedSuccess = true;
        notifiedFailure = false;
        // 顶部常驻的「Running … + Cancel」是 Figma 对所有常驻插件的固定提示，不会消失。
        // 这条一闪而过的成功提示才是接通标志，停留久一点避免被漏看。
        figma.notify('33 号画布桥已连接：' + figma.root.name + ' 现在可以在 WorkBuddy 里改稿了', { timeout: 10000 });
      }
      if (data && data.sessionExpired) {
        sessionId = null; // 下一轮重新 hello
      } else {
        // 命令分支必须先于 bootId 重握手：poll 响应带 command 说明本会话已在当前
        // 中继实例注册，此时先执行命令并回传结果，再标记重握手，避免命令被静默丢弃
        if (data && data.command) {
          await runCommand(data.command);
        }
        if (data && data.relayBootId !== lastBootId) {
          sessionId = null; // 中继换实例：重新握手（命令已先执行，结果已回传）
          lastBootId = data.relayBootId;
        }
      }
    } catch (e) {
      if (!notifiedFailure) {
        notifiedFailure = true;
        figma.notify('未连上本地中继：请确认 WorkBuddy 已启用 figma-bridge 连接器（或双击 tools/figma-bridge/自检.command），持续重试中…', {
          error: true,
          timeout: 3000,
        });
      }
      notifiedSuccess = false;
      await sleep(2000);
    }
  }
}

async function runCommand(cmd) {
  var ok = true,
    result = null,
    error = null;
  try {
    result = await execute(cmd);
  } catch (e) {
    ok = false;
    error = String(e && e.message ? e.message : e);
  }
  try {
    await fetch(SERVER + '/result', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: cmd.id, sessionId: sessionId, ok: ok, result: result, error: error }),
    });
  } catch (e) {
    // 结果回传失败：中继可能重启过，下一轮 poll 会重建状态
  }
}

// ---------- 命令分发 ----------

function execute(command) {
  switch (command.action) {
    case 'ping':
      return Promise.resolve({
        pong: true,
        fileName: figma.root.name,
        pageName: figma.currentPage.name,
        pageId: figma.currentPage.id,
      });
    case 'listPages':
      return Promise.resolve(
        figma.root.children.map(function (p) {
          return { id: p.id, name: p.name };
        }),
      );
    case 'createPage':
      return createPage(command.params || {});
    case 'gotoPage':
      return gotoPage(command.params || {});
    case 'getStructure':
      return Promise.resolve(
        describeNode(figma.currentPage, (command.params && command.params.depth) || 2),
      );
    case 'inspectNode':
      return nodeById(command.params.nodeId).then(function (n) {
        return inspectNode(n, command.params.depth == null ? 3 : command.params.depth);
      });
    case 'capabilities':
      return Promise.resolve({
        createNodeFromSvgAsync: typeof figma.createNodeFromSvgAsync,
        createNodeFromSVG: typeof figma.createNodeFromSVG,
        createImageAsync: typeof figma.createImageAsync,
        createImage: typeof figma.createImage,
        createComponentFromNode: typeof figma.createComponentFromNode,
        apiVersion: figma.apiVersion,
        editorType: figma.editorType,
        mode: figma.mode,
      });
    case 'render':
      return renderTree(command.params || {});
    case 'exportNode':
      return exportNode(command.params || {});
    case 'remove':
      return removeNode(command.params || {});
    case 'update':
      return updateNode(command.params || {});
    case 'importSvg':
      return Promise.reject(
        new Error(
          '当前 Figma 版本无 SVG 导入 API；请直接用 CLI 的 importSvg（会自动栅格化为 PNG 走 placeImage）',
        ),
      );
    case 'placeImage':
      return placeImage(command.params || {});
    case 'makeComponent':
      return makeComponent(command.params || {});
    case 'setImageFill':
      return setImageFill(command.params || {});
    case 'link':
      return linkNodes(command.params || {});
    case 'runScript':
      return runScript(command.params || {});
    default:
      return Promise.reject(new Error('未知命令：' + command.action));
  }
}

// ---------- 【33 号设计师助手扩展】use_figma 等价能力 ----------
// 与 Figma 官方远程 MCP 的 use_figma 约定一致：code 是一段 async 函数体，可直接使用 figma 全局与 await，
// 用 return 带回结果。执行前打撤销点；脚本报错时尽力撤回本次改动（≈ 官方"整段回滚"），
// 成功后整段脚本合并为一步撤销，设计师在 Figma 里按一次 ⌘Z 即可回退 AI 的整段操作。

function fmtLogArgs(args) {
  var parts = [];
  for (var i = 0; i < args.length; i++) {
    var a = args[i];
    if (typeof a === 'string') parts.push(a);
    else {
      try { parts.push(JSON.stringify(toPlain(a, 0))); } catch (e) { parts.push(String(a)); }
    }
  }
  return parts.join(' ');
}

function isFigmaNode(v) {
  return v && typeof v === 'object' && typeof v.id === 'string' && typeof v.type === 'string' && 'removed' in v;
}

// 把脚本返回值转成可 JSON 序列化的纯数据：节点 → {id,name,type}，二进制 → 字节数，限深防环
function toPlain(v, depth) {
  if (v === undefined) return null;
  if (v === null || typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') return v;
  if (typeof v === 'bigint') return String(v);
  if (typeof v === 'function') return '[function]';
  if (typeof v === 'symbol') return String(v);
  if (depth > 24) return '[深度超限]';
  if (isFigmaNode(v)) {
    return v.removed ? { id: v.id, removed: true } : { id: v.id, name: v.name, type: v.type };
  }
  if (v instanceof Uint8Array) return { bytes: v.length };
  if (Array.isArray(v)) {
    var arr = [];
    var n = Math.min(v.length, 5000);
    for (var i = 0; i < n; i++) arr.push(toPlain(v[i], depth + 1));
    if (v.length > n) arr.push('[其余 ' + (v.length - n) + ' 项已省略]');
    return arr;
  }
  if (v instanceof Map) return toPlain(Array.from(v.entries()), depth);
  if (v instanceof Set) return toPlain(Array.from(v.values()), depth);
  if (v instanceof Error) return { error: v.message };
  var out = {};
  for (var k in v) {
    try { out[k] = toPlain(v[k], depth + 1); } catch (e) { out[k] = '[不可读]'; }
  }
  return out;
}

async function runScript(params) {
  var code = String(params.code || '');
  if (!code.trim()) throw new Error('use_figma 缺少 code');
  var logs = [];
  var push = function (level) {
    return function () {
      if (logs.length < 300) logs.push((level === 'log' ? '' : '[' + level + '] ') + fmtLogArgs(arguments));
    };
  };
  var scriptConsole = { log: push('log'), info: push('info'), warn: push('warn'), error: push('error'), debug: push('debug') };
  var changes = 0;
  var onChange = function (e) {
    changes += (e && e.documentChanges && e.documentChanges.length) || 1;
  };
  try { figma.on('documentchange', onChange); } catch (e) {}
  figma.commitUndo();
  var AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
  var rt = createFigRuntime();
  try {
    // 预取脚本里以字面量出现的节点 id（如 "12:34"、"I1:2;3:4"），让同步的 $fig.get(id) 在 dynamic-page 下也能用
    var idRe = /["'`](I?\d+:\d+(?:;\d+:\d+)*)["'`]/g, m, ids = {};
    while ((m = idRe.exec(code)) && Object.keys(ids).length < 500) ids[m[1]] = 1;
    await Promise.all(Object.keys(ids).map(function (id) {
      return nodeById(id).then(function (n) { rt.idCache[id] = n || null; }, function () { rt.idCache[id] = null; });
    }));
    var fn = new AsyncFunction('figma', 'console', '$fig', code);
    var value = await fn(figma, scriptConsole, rt.api);
    // 与官方一致：脚本结束时自动 flush 未落地的 $fig 计划
    if (rt.hasPending()) await rt.api.done();
    if (value === undefined && rt.touched()) value = rt.result();
    await sleep(30); // 让本轮 documentchange 事件派发完，统计才准确
    figma.commitUndo();
    return { value: toPlain(value, 0), logs: logs, changes: changes, screenshots: rt.screenshots };
  } catch (e) {
    await sleep(30);
    var rolledBack = false;
    if (changes > 0 && params.rollbackOnError !== false) {
      try { figma.triggerUndo(); rolledBack = true; } catch (_) {}
    }
    var msg = String(e && e.message ? e.message : e);
    if (rolledBack) msg += '（已自动撤回本次脚本造成的 ' + changes + ' 处改动）';
    else if (changes > 0) msg += '（注意：本次脚本已造成 ' + changes + ' 处改动且未撤回）';
    if (logs.length) msg += '\n—— 脚本日志（最后 20 条）——\n' + logs.slice(-20).join('\n');
    throw new Error(msg);
  } finally {
    try { figma.off('documentchange', onChange); } catch (e) {}
  }
}

// 修改已有节点：{ nodeId, name?, fills?, opacity?, cornerRadius?, topLeftRadius?, topRightRadius?,
//   bottomLeftRadius?, bottomRightRadius?, width?, height?, x?, y?,
//   text?: { characters?, fontSize?, fontWeight?, color? } }
async function updateNode(params) {
  var node = await nodeById(params.nodeId);
  if (!node) throw new Error('找不到节点：' + params.nodeId);
  if (params.name !== undefined) node.name = params.name;
  if (params.fills && 'fills' in node) node.fills = params.fills.map(hexToPaint);
  if (params.opacity !== undefined) node.opacity = params.opacity;
  if (params.cornerRadius !== undefined && 'cornerRadius' in node)
    node.cornerRadius = params.cornerRadius;
  applyCornerRadii(node, params);
  if ((params.width || params.height) && 'resize' in node) {
    node.resize(params.width || node.width, params.height || node.height);
  }
  if (params.x !== undefined) node.x = params.x;
  if (params.y !== undefined) node.y = params.y;
  if (params.text && node.type === 'TEXT') {
    await figma.loadFontAsync(node.fontName);
    var t = params.text;
    if (t.characters !== undefined) node.characters = String(t.characters);
    if (t.fontSize) node.fontSize = t.fontSize;
    if (t.fontWeight) {
      var style = FONT_WEIGHT_STYLE[t.fontWeight] || 'Regular';
      try {
        await figma.loadFontAsync({ family: node.fontName.family, style: style });
        node.fontName = { family: node.fontName.family, style: style };
      } catch (e) {
        /* 字体缺该字重则保持原样 */
      }
    }
    if (t.color) node.fills = [hexToPaint(t.color)];
  }
  return { nodeId: node.id, name: node.name };
}

// 放置图片节点（含栅格化后的图标）：{ imageBase64, width, height, name?, parentNodeId?, x?, y?, scaleMode? }
// 创建透明矩形 + IMAGE 填充；图片字节可为 PNG/JPEG。
async function placeImage(params) {
  if (!params.imageBase64) throw new Error('缺少 imageBase64 参数');
  var bytes = base64ToUint8(params.imageBase64);
  var image;
  try {
    image = await figma.createImageAsync(bytes);
  } catch (e) {
    image = figma.createImage(bytes); // 旧版同步 API 兜底
  }
  var node = figma.createRectangle();
  node.name = params.name || 'image';
  node.resize(params.width || 24, params.height || 24);
  node.fills = [{ type: 'IMAGE', imageHash: image.hash, scaleMode: params.scaleMode || 'FIT' }];
  var parent = figma.currentPage;
  if (params.parentNodeId) {
    var p = await nodeById(params.parentNodeId);
    if (!p || !('appendChild' in p)) throw new Error('父节点不可用：' + params.parentNodeId);
    parent = p;
  }
  parent.appendChild(node);
  if (!('layoutMode' in parent) || parent.layoutMode === 'NONE') {
    node.x = params.x || 0;
    node.y = params.y || 0;
  }
  cleanUnusedImages();
  return { nodeId: node.id, name: node.name, width: node.width, height: node.height };
}

// 把已有节点转成组件：{ nodeId }
async function makeComponent(params) {
  var node = await nodeById(params.nodeId);
  if (!node) throw new Error('找不到节点：' + params.nodeId);
  if (node.type === 'COMPONENT') return { nodeId: node.id, name: node.name, already: true };
  var comp = figma.createComponentFromNode(node);
  return { nodeId: comp.id, name: comp.name };
}

// 组件名 → 主组件（运行期内缓存；组件库重建/删除后缓存会失效，createInstance 失败时自动重建重试一次）
// 注意：dynamic-page 模式下必须先 loadAllPagesAsync，否则搜不到未加载页面上的组件
var componentCache = null;
async function getComponentMap() {
  if (figma.loadAllPagesAsync) await figma.loadAllPagesAsync();
  componentCache = {};
  figma.root
    .findAll(function (n) {
      return n.type === 'COMPONENT';
    })
    .forEach(function (c) {
      componentCache[c.name] = c;
    });
  return componentCache;
}
async function findComponentByName(name) {
  if (!componentCache) await getComponentMap();
  return componentCache[name] || null;
}

// INSTANCE：{ component: '按钮/主要/中', text?: '覆盖首个TEXT', width?, height?, x?, y?, name? }
async function createInstanceNode(spec, parent) {
  if (!spec.component) throw new Error('INSTANCE 缺少 component 名称');
  var comp = await findComponentByName(spec.component);
  if (!comp) throw new Error('找不到主组件：' + spec.component + '（请先生成组件库页）');
  var inst;
  try {
    inst = comp.createInstance();
  } catch (e) {
    await getComponentMap();
    comp = componentCache[spec.component];
    if (!comp) throw new Error('主组件已不存在：' + spec.component);
    inst = comp.createInstance();
  }
  inst.name = spec.name || spec.component;
  parent.appendChild(inst);
  if (spec.text !== undefined) {
    var txt = inst.findOne(function (n) {
      return n.type === 'TEXT';
    });
    if (txt) {
      await figma.loadFontAsync(txt.fontName);
      txt.characters = String(spec.text);
      if (spec.textColor) txt.fills = [hexToPaint(spec.textColor)];
    }
  }
  if (spec.width || spec.height) {
    try {
      inst.resize(spec.width || inst.width, spec.height || inst.height);
    } catch (e) {}
  }
  if (!('layoutMode' in parent) || parent.layoutMode === 'NONE') {
    inst.x = spec.x || 0;
    inst.y = spec.y || 0;
  }
  return inst;
}

// 图片填充：{ nodeId, imageBase64, scaleMode? }（base64 为 PNG/JPEG 原始字节）
async function setImageFill(params) {
  var node = await nodeById(params.nodeId);
  if (!node || !('fills' in node)) throw new Error('节点不可填充：' + params.nodeId);
  var bytes = base64ToUint8(params.imageBase64);
  var image;
  try {
    image = await figma.createImageAsync(bytes);
  } catch (e) {
    image = figma.createImage(bytes); // 旧版同步 API 兜底
  }
  node.fills = [{ type: 'IMAGE', imageHash: image.hash, scaleMode: params.scaleMode || 'FILL' }];
  cleanUnusedImages();
  return { nodeId: node.id, imageHash: image.hash };
}

// 清理文档中不再被任何节点引用的图片字节。只增不删会让 Figma 长时间运行后内存单调上涨；
// 刚创建的图片已被节点引用，不会被误删。
function cleanUnusedImages() {
  if (typeof figma.cleanAllImages !== 'function') return;
  Promise.resolve(figma.cleanAllImages()).catch(function (e) {
    /* 清理失败不影响命令结果 */
  });
}

// 原型连线：{ fromNodeId, toNodeId }（点击 from 跳转到 to）
async function linkNodes(params) {
  var from = await nodeById(params.fromNodeId);
  var to = await nodeById(params.toNodeId);
  if (!from || !('reactions' in from)) throw new Error('起点节点不支持连线：' + params.fromNodeId);
  if (!to) throw new Error('找不到终点节点：' + params.toNodeId);
  var reactions = [
    {
      trigger: { type: 'ON_CLICK' },
      actions: [{ type: 'NODE', destinationId: to.id, navigation: 'NAVIGATE', transition: null }],
    },
  ];
  if (from.setReactionsAsync) {
    await from.setReactionsAsync(reactions);
  } else {
    from.reactions = reactions;
  }
  return { from: from.id, to: to.id };
}

function base64ToUint8(base64) {
  var clean = String(base64).replace(/\s/g, '');
  var len = clean.length;
  var padding = (clean[len - 1] === '=' ? 1 : 0) + (clean[len - 2] === '=' ? 1 : 0);
  var exact = Math.floor((len * 3) / 4) - padding;
  var tmp = new Uint8Array(Math.floor((len * 3) / 4));
  var p = 0;
  for (var i = 0; i < len; i += 4) {
    var c0 = BASE64_CHARS.indexOf(clean[i]);
    var c1 = BASE64_CHARS.indexOf(clean[i + 1]);
    var c2 = clean[i + 2] === '=' ? 0 : BASE64_CHARS.indexOf(clean[i + 2]);
    var c3 = clean[i + 3] === '=' ? 0 : BASE64_CHARS.indexOf(clean[i + 3]);
    tmp[p++] = (c0 << 2) | (c1 >> 4);
    if (clean[i + 2] !== '=') tmp[p++] = ((c1 & 15) << 4) | (c2 >> 2);
    if (clean[i + 3] !== '=') tmp[p++] = ((c2 & 3) << 6) | c3;
  }
  // 返回精确长度的全新数组（subarray 视图在部分 API 的参数校验中会被拒）
  var out = new Uint8Array(exact);
  for (var j = 0; j < exact; j++) out[j] = tmp[j];
  return out;
}

// 新建页面：{ name } → 返回新页面 id
function createPage(params) {
  var page = figma.createPage();
  page.name = params.name || '未命名页面';
  return Promise.resolve({ pageId: page.id, pageName: page.name });
}

function gotoPage(params) {
  var page = figma.root.children.find(function (p) {
    return p.id === params.pageId || p.name === params.pageName;
  });
  if (!page) return Promise.reject(new Error('找不到页面：' + (params.pageId || params.pageName)));
  return figma.setCurrentPageAsync(page).then(function () {
    return { pageId: page.id, pageName: page.name };
  });
}

function describeNode(node, depth) {
  var info = { id: node.id, name: node.name, type: node.type };
  if ('width' in node) {
    info.width = Math.round(node.width);
    info.height = Math.round(node.height);
  }
  if (depth > 0 && 'children' in node) {
    info.children = node.children.map(function (c) {
      return describeNode(c, depth - 1);
    });
  } else if ('children' in node) {
    info.childCount = node.children.length;
  }
  return info;
}

// 读出节点完整视觉属性（颜色/圆角/字体/间距/阴影），供设计令牌提取与 1:1 还原核对。
// 与 describeNode 的区别：describeNode 只有几何信息，inspectNode 带全部样式。
function inspectNode(node, depth) {
  if (!node) throw new Error('inspectNode: 找不到节点');
  var info = describeNode(node, 0);
  var box = node.absoluteBoundingBox;
  if (box) info.abs = { x: Math.round(box.x), y: Math.round(box.y) };
  if ('opacity' in node && node.opacity !== 1) info.opacity = node.opacity;
  if ('visible' in node && node.visible === false) info.visible = false;
  if ('fills' in node && Array.isArray(node.fills)) info.fills = node.fills.map(paintToHex);
  if ('strokes' in node && node.strokes.length) {
    info.stroke = { color: paintToHex(node.strokes[0]), weight: node.strokeWeight };
  }
  if ('cornerRadius' in node) {
    if (node.cornerRadius === figma.mixed) {
      // 四角不一致：cornerRadius 读出为 figma.mixed（Symbol 无法 JSON 序列化，回传时静默丢失），逐角读出
      info.topLeftRadius = node.topLeftRadius;
      info.topRightRadius = node.topRightRadius;
      info.bottomLeftRadius = node.bottomLeftRadius;
      info.bottomRightRadius = node.bottomRightRadius;
    } else if (node.cornerRadius) {
      info.cornerRadius = node.cornerRadius;
    }
  }
  if ('effects' in node && node.effects.length) {
    info.effects = node.effects
      .filter(function (e) {
        return e.visible !== false; // 隐藏的 effect 不参与视觉还原，不输出
      })
      .map(function (e) {
        if (e.type.indexOf('SHADOW') < 0) return { type: e.type };
        return { type: e.type, color: paintToHex(e), offset: e.offset, radius: e.radius, spread: e.spread };
      });
  }
  if (node.type === 'TEXT') {
    info.text = {
      characters: node.characters,
      fontSize: node.fontSize,
      fontFamily: node.fontName && node.fontName.family,
      fontStyle: node.fontName && node.fontName.style,
      lineHeight: node.lineHeight,
      textAlign: node.textAlignHorizontal,
    };
  }
  if (node.layoutMode && node.layoutMode !== 'NONE') {
    info.layout = {
      mode: node.layoutMode,
      gap: node.itemSpacing,
      padding: [node.paddingTop, node.paddingRight, node.paddingBottom, node.paddingLeft],
      primaryAlign: node.primaryAxisAlignItems,
      counterAlign: node.counterAxisAlignItems,
    };
  }
  if (depth > 0 && 'children' in node) {
    info.children = node.children.map(function (c) {
      return inspectNode(c, depth - 1);
    });
  }
  return info;
}

function rgbToHex(c) {
  return '#' +
    [c.r, c.g, c.b]
      .map(function (v) {
        return ('0' + Math.round(v * 255).toString(16)).slice(-2).toUpperCase();
      })
      .join('');
}

function alphaHex(a) {
  return ('0' + Math.round(a * 255).toString(16)).slice(-2).toUpperCase();
}

function paintToHex(p) {
  if (!p) return null;
  if (p.type && p.type.indexOf('GRADIENT') === 0) {
    // 渐变 paint 没有 color 字段：数据在 gradientStops（RGBA，alpha 在 color.a）与 gradientTransform
    return {
      type: p.type,
      stops: (p.gradientStops || []).map(function (s) {
        var a = s.color && s.color.a != null ? s.color.a : 1;
        var hex = rgbToHex(s.color);
        return { position: s.position, color: a < 1 ? hex + alphaHex(a) : hex };
      }),
      transform: p.gradientTransform,
    };
  }
  if (!p.color) return p.type || null;
  var hex = rgbToHex(p.color);
  // alpha 来源分型：paint 在顶层 opacity；shadow effect 无 opacity，alpha 编码在 color.a（RGBA）
  var a = p.opacity != null ? p.opacity : p.color.a != null ? p.color.a : 1;
  return a < 1 ? hex + alphaHex(a) : hex;
}

async function removeNode(params) {
  var node = await nodeById(params.nodeId);
  if (!node) throw new Error('找不到节点：' + params.nodeId);
  var name = node.name;
  node.remove();
  return { removed: name };
}

async function exportNode(params) {
  var node = params.nodeId ? await nodeById(params.nodeId) : figma.currentPage;
  if (!node || !('exportAsync' in node)) throw new Error('节点不可导出：' + params.nodeId);
  var settings = {
    format: params.format === 'SVG' ? 'SVG' : 'PNG',
    constraint: { type: 'SCALE', value: params.scale || 2 },
  };
  if (settings.format === 'SVG') {
    delete settings.constraint;
  }
  return node.exportAsync(settings).then(function (bytes) {
    return { format: settings.format, base64: uint8ToBase64(bytes), byteLength: bytes.length };
  });
}

// ---------- 节点树渲染 ----------

// tree 规格示例：
// { type: 'FRAME', name, width, height, fills: ['#0B1F3A'], cornerRadius,
//   topLeftRadius?, topRightRadius?, bottomLeftRadius?, bottomRightRadius?,
//   layout: { mode: 'VERTICAL', gap: 16, padding: [24,24,24,24], primaryAlign: 'MIN', counterAlign: 'CENTER' },
//   children: [ { type: 'TEXT', text: { characters: '标题', fontSize: 24, fontWeight: 700, color: '#FFFFFF' } } ] }

async function renderTree(params) {
  var tree = params.tree;
  if (!tree) throw new Error('缺少 tree 参数');
  var parent = figma.currentPage;
  if (params.parentNodeId) {
    var p = await nodeById(params.parentNodeId);
    if (!p || !('appendChild' in p)) throw new Error('父节点不可用：' + params.parentNodeId);
    parent = p;
  }
  return createNode(tree, parent).then(function (root) {
    // 直接画在页面上的新稿自动向右排开，避免多稿叠在原点
    if (parent.type === 'PAGE' && params.x === undefined && params.y === undefined) {
      var maxRight = 0,
        minTop = 0,
        has = false;
      parent.children.forEach(function (c) {
        if (c === root) return;
        has = true;
        maxRight = Math.max(maxRight, c.x + c.width);
        minTop = Math.min(minTop, c.y);
      });
      if (has) {
        root.x = maxRight + 80;
        root.y = minTop;
      }
    }
    figma.currentPage.selection = [root];
    figma.viewport.scrollAndZoomIntoView([root]);
    return { rootId: root.id, rootName: root.name, pageName: figma.currentPage.name };
  });
}

function createNode(spec, parent) {
  var node;
  switch (spec.type) {
    case 'FRAME':
      node = figma.createFrame();
      break;
    case 'RECTANGLE':
      node = figma.createRectangle();
      break;
    case 'ELLIPSE':
      node = figma.createEllipse();
      break;
    case 'TEXT':
      return createText(spec, parent);
    case 'INSTANCE':
      return createInstanceNode(spec, parent);
    default:
      return Promise.reject(new Error('不支持的节点类型：' + spec.type));
  }
  node.name = spec.name || spec.type;
  parent.appendChild(node);

  if (spec.type === 'FRAME') {
    applyFrameLayout(node, spec);
    node.fills = spec.fills ? spec.fills.map(hexToPaint) : [];
    if (spec.clipsContent !== undefined) node.clipsContent = !!spec.clipsContent;
  } else {
    node.fills = spec.fills
      ? spec.fills.map(hexToPaint)
      : [{ type: 'SOLID', color: { r: 0.8, g: 0.8, b: 0.8 } }];
  }

  if (spec.cornerRadius !== undefined && 'cornerRadius' in node)
    node.cornerRadius = spec.cornerRadius;
  applyCornerRadii(node, spec);
  if (spec.opacity !== undefined) node.opacity = spec.opacity;
  if (spec.stroke && 'strokes' in node) {
    node.strokes = [hexToPaint(spec.stroke.color || '#000000')];
    node.strokeWeight = spec.stroke.weight || 1;
  }

  var w = spec.width || 100;
  var h = spec.height || 100;
  var autoLayout =
    spec.type === 'FRAME' && spec.layout && spec.layout.mode && spec.layout.mode !== 'NONE';
  if (!autoLayout) {
    // 非自动布局：直接定尺寸，子节点用绝对坐标摆放
    node.resize(w, h);
  }
  // 自动布局：先由内容与 sizing 决定尺寸，子节点创建完后再按需 resize（见下方 chain.then）

  if (!('layoutMode' in parent) || parent.layoutMode === 'NONE') {
    node.x = spec.x || 0;
    node.y = spec.y || 0;
  }

  var children = spec.children || [];
  var chain = Promise.resolve();
  children.forEach(function (child) {
    chain = chain.then(function () {
      return createNode(child, node);
    });
  });
  return chain.then(function () {
    if (autoLayout) {
      if (spec.width) {
        // 在自动布局下，宽/高通过调整 sizing 或 resize 实现
        try {
          node.resize(spec.width, node.height);
        } catch (e) {}
      }
      if (spec.height) {
        try {
          node.resize(node.width, spec.height);
        } catch (e) {}
      }
    }
    return node;
  });
}

function applyFrameLayout(node, spec) {
  var layout = spec.layout || {};
  var mode = layout.mode || 'NONE';
  node.layoutMode = mode === 'NONE' ? 'NONE' : mode;
  if (mode !== 'NONE') {
    node.itemSpacing = layout.gap !== undefined ? layout.gap : 0;
    var pad = layout.padding || [0, 0, 0, 0];
    node.paddingTop = pad[0];
    node.paddingRight = pad[1];
    node.paddingBottom = pad[2];
    node.paddingLeft = pad[3];
    node.primaryAxisAlignItems = layout.primaryAlign || 'MIN';
    node.counterAxisAlignItems = layout.counterAlign || 'MIN';
    // 缺省双轴都随内容（AUTO）；指定 width/height 时会在子节点创建后 resize，自动转为 FIXED
    node.primaryAxisSizingMode = layout.primarySizing || 'AUTO';
    node.counterAxisSizingMode = layout.counterSizing || 'AUTO';
  }
}

var FONT_WEIGHT_STYLE = {
  100: 'Thin',
  200: 'Extra Light',
  300: 'Light',
  400: 'Regular',
  500: 'Medium',
  600: 'Semi Bold',
  700: 'Bold',
  800: 'Extra Bold',
  900: 'Black',
};

function createText(spec, parent) {
  var t = spec.text || {};
  var family = t.fontFamily || 'Inter';
  var style = t.fontStyle || FONT_WEIGHT_STYLE[t.fontWeight || 400] || 'Regular';
  var node = figma.createText();
  return figma
    .loadFontAsync({ family: family, style: style })
    .catch(function () {
      family = 'Inter';
      style = 'Regular';
      return figma.loadFontAsync({ family: family, style: style });
    })
    .then(function () {
      node.fontName = { family: family, style: style };
      node.characters = String(t.characters !== undefined ? t.characters : '');
      node.name = spec.name || String(t.characters || 'TEXT').slice(0, 20);
      node.fontSize = t.fontSize || 14;
      if (t.lineHeightPercent) node.lineHeight = { unit: 'PERCENT', value: t.lineHeightPercent };
      if (t.letterSpacing) node.letterSpacing = { unit: 'PERCENT', value: t.letterSpacing };
      if (t.align) node.textAlignHorizontal = t.align; // 'LEFT'|'CENTER'|'RIGHT'
      node.fills = [hexToPaint(t.color || '#000000')];
      parent.appendChild(node);
      if (t.width) {
        // 定宽换行：高度随内容，宽度固定（长段落必须）
        node.textAutoResize = 'HEIGHT';
        node.resize(t.width, node.height);
      } else {
        node.textAutoResize = t.autoResize || 'WIDTH_AND_HEIGHT';
      }
      if (spec.opacity !== undefined) node.opacity = spec.opacity;
      if (!('layoutMode' in parent) || parent.layoutMode === 'NONE') {
        node.x = spec.x || 0;
        node.y = spec.y || 0;
      }
      return node;
    });
}

// ---------- 工具函数 ----------

// per-corner 圆角：{ topLeftRadius?, topRightRadius?, bottomLeftRadius?, bottomRightRadius? }
// cornerRadius 简写之外的逐角通道；仅当节点支持（CornerMixin）时逐角赋值
var CORNER_PROPS = ['topLeftRadius', 'topRightRadius', 'bottomLeftRadius', 'bottomRightRadius'];
function applyCornerRadii(node, spec) {
  CORNER_PROPS.forEach(function (k) {
    if (spec[k] !== undefined && k in node) node[k] = spec[k];
  });
}

function hexToPaint(hex) {
  var h = String(hex).replace('#', '');
  var a = 1;
  if (h.length === 8) {
    a = parseInt(h.slice(6, 8), 16) / 255;
    h = h.slice(0, 6);
  }
  return {
    type: 'SOLID',
    color: {
      r: parseInt(h.slice(0, 2), 16) / 255,
      g: parseInt(h.slice(2, 4), 16) / 255,
      b: parseInt(h.slice(4, 6), 16) / 255,
    },
    opacity: a,
  };
}

var BASE64_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
function uint8ToBase64(bytes) {
  var out = '';
  for (var i = 0; i < bytes.length; i += 3) {
    var b0 = bytes[i],
      b1 = i + 1 < bytes.length ? bytes[i + 1] : 0,
      b2 = i + 2 < bytes.length ? bytes[i + 2] : 0;
    out += BASE64_CHARS[b0 >> 2];
    out += BASE64_CHARS[((b0 & 3) << 4) | (b1 >> 4)];
    out += i + 1 < bytes.length ? BASE64_CHARS[((b1 & 15) << 2) | (b2 >> 6)] : '=';
    out += i + 2 < bytes.length ? BASE64_CHARS[b2 & 63] : '=';
  }
  return out;
}

// =====================================================================
// 【33 号设计师助手扩展】$fig 兼容层（官方 use_figma 运行时 $fig 的常用子集）
// 设计目标：让为官方远程 MCP 写的技能脚本在插件桥里原样运行。
// - 构建：frame / autoLayout / text / rectangle / ellipse / line / section / component / instance / group
//   与官方一致是"计划制"：先排队，done() 或脚本结束时一次性落地；自动加载字体、
//   先 layoutMode 后尺寸、挂父级后再设 layoutSizing*。
// - 查询：$fig.query(selector, scope?)，支持 TYPE / * / [attr=|*=|^=|$=|!=v] / 逗号 / 后代与 > 子级。
// - 修改：get / set / delete / move / append / add / addAt / clone；planNode.screenshot() 截图随结果回传。
// - 未实现（变量/样式句柄/布尔运算/SVG/变体集等）调用时直接报错并提示改用原生 Plugin API。
// 插件沙箱对新语法支持不确定，本段刻意只用保守语法（无 ?. / ?? / 对象展开）。
// =====================================================================

var FIG_UNSUPPORTED = [
  'polygon', 'star', 'vector', 'svg', 'svgComponent', 'slice', 'page', 'union', 'subtract', 'intersect',
  'exclude', 'variants', 'paintStyle', 'textStyle', 'effectStyle', 'gridStyle', 'getStyle', 'varCollection',
  'getVarCollection', 'getVar', 'gradient', 'image', 'replace', 'reorder', 'sticky', 'connector',
  'shapeWithText', 'codeBlock', 'table', 'slide', 'slideRow',
];
var FIG_CREATE_TYPES = {
  frame: 'FRAME', autoLayout: 'AUTO', text: 'TEXT', rectangle: 'RECTANGLE', ellipse: 'ELLIPSE',
  line: 'LINE', section: 'SECTION', component: 'COMPONENT', group: 'GROUP',
};
var FIG_POST_KEYS = { layoutSizingHorizontal: 1, layoutSizingVertical: 1, textAutoResize: 1, props: 1 };
var FIG_SKIP_KEYS = { children: 1, name: 1, layoutMode: 1, fontName: 1, characters: 1, width: 1, height: 1 };

function figUnsupported(name) {
  return function () {
    throw new Error('画布桥版 $fig 暂不支持 $fig.' + name + '，请改用原生 Plugin API（如 figma.variables / figma.createPaintStyle / figma.union），或在白名单客户端（Cursor/Codex）里执行这一步（速查 WB-11）');
  };
}

function figParseArgs(args) {
  var i = 0, opts = {}, children = null, name = null;
  if (typeof args[i] === 'string') name = args[i++];
  if (args[i] && typeof args[i] === 'object' && !Array.isArray(args[i]) && !(args[i] instanceof FigPlanNode)) opts = args[i++];
  if (Array.isArray(args[i])) children = args[i++];
  var o = Object.assign({}, opts);
  if (name != null && o.name == null) o.name = name;
  if (!children && Array.isArray(o.children)) children = o.children;
  return { opts: o, children: children };
}

function FigPlanNode(rt, kind, type, opts, existing) {
  this._rt = rt;
  this._kind = kind;            // 'new' | 'existing' | 'clone'
  this._type = type;
  this._opts = opts || {};
  this._children = [];
  this._parent = null;
  this._index = null;
  this._real = existing || null;
  this._built = !!existing;
  this._removed = false;
  this._planId = 'plan:' + (++rt.seq);
}
Object.defineProperty(FigPlanNode.prototype, 'node', {
  get: function () { return this._real && !this._real.removed ? this._real : null; },
});
Object.defineProperty(FigPlanNode.prototype, 'id', {
  get: function () { return this._real ? this._real.id : this._planId; },
});
Object.defineProperty(FigPlanNode.prototype, 'name', {
  get: function () { return this._real ? this._real.name : this._opts.name; },
});
Object.defineProperty(FigPlanNode.prototype, 'type', {
  get: function () { return this._real ? this._real.type : this._type; },
});
Object.defineProperty(FigPlanNode.prototype, 'children', {
  get: function () { return this._children.slice(); },
});
FigPlanNode.prototype._attach = function (child, index) {
  var rt = this._rt;
  var c = rt.wrap(child);
  if (c._kind !== 'existing' && !c._built) {
    if (c._parent && c._parent !== this) {
      var arr = c._parent._children;
      var k = arr.indexOf(c);
      if (k >= 0) arr.splice(k, 1);
    }
    c._parent = this;
    c._index = index == null ? null : index;
    if (this._children.indexOf(c) < 0) {
      if (index == null) this._children.push(c);
      else this._children.splice(index, 0, c);
    }
    return this;
  }
  var parent = this;
  rt.ops.push(function () {
    var pn = parent.node, cn = c.node;
    if (!pn || !cn) throw new Error('移动节点失败：父级或子级尚未生成/已删除');
    if (index == null) pn.appendChild(cn);
    else pn.insertChild(index, cn);
    rt.mark('updated', cn);
  });
  return this;
};
FigPlanNode.prototype.append = function () {
  for (var i = 0; i < arguments.length; i++) this._attach(arguments[i], null);
  return this;
};
FigPlanNode.prototype.add = FigPlanNode.prototype.append;
FigPlanNode.prototype.addAt = function (index, child) { return this._attach(child, index); };
FigPlanNode.prototype.moveTo = function (parent, index) { this._rt.wrap(parent)._attach(this, index); return this; };
FigPlanNode.prototype.set = function (props) {
  var self = this, rt = this._rt;
  if (typeof props === 'function') {
    rt.ops.push(function () { return props(self.node); });
    return this;
  }
  if (this._kind === 'new' && !this._built) {
    Object.assign(this._opts, props);
    return this;
  }
  rt.ops.push(async function () {
    var n = self.node;
    if (!n) throw new Error('set 失败：节点尚未生成或已删除（' + self.id + '）');
    await figApplyProps(rt, n, props);
    await figApplyPost(n, props);
    rt.mark('updated', n);
  });
  return this;
};
FigPlanNode.prototype.remove = function () {
  var self = this, rt = this._rt;
  if (this._kind === 'new' && !this._built) {
    this._removed = true;
    if (this._parent) {
      var arr = this._parent._children, k = arr.indexOf(this);
      if (k >= 0) arr.splice(k, 1);
      this._parent = null;
    }
    return this;
  }
  rt.ops.push(function () {
    var n = self.node;
    if (n) { rt.mark('deleted', n); n.remove(); }
  });
  return this;
};
FigPlanNode.prototype.clone = function (props) {
  var rt = this._rt;
  var p = new FigPlanNode(rt, 'clone', 'CLONE', props || {}, null);
  p._source = this;
  p._parent = this._kind === 'new' && !this._built ? this._parent : null;
  if (p._parent) p._parent._children.push(p);
  rt.plans.push(p);
  return p;
};
FigPlanNode.prototype.screenshot = function (opts) {
  this._rt.shots.push({ plan: this, opts: opts || {} });
  return this;
};
FigPlanNode.prototype.query = function (selector) {
  if (typeof selector === 'function') {
    return new FigQueryResult(this._rt, this._children.filter(function (c) { return selector(c); }));
  }
  if (!this.node) throw new Error('planNode.query 的字符串选择器只能在 await $fig.done() 之后使用');
  return this._rt.query(selector, this.node);
};
FigPlanNode.prototype.createInstance = function (opts) { return this._rt.api.instance(this, opts); };
FigPlanNode.prototype.instance = function (ref, opts) {
  var p = this._rt.api.instance(ref, opts);
  this._attach(p, null);
  return p;
};
FigPlanNode.prototype.textProp = figUnsupported('textProp（组件属性）');
FigPlanNode.prototype.booleanProp = figUnsupported('booleanProp（组件属性）');
FigPlanNode.prototype.instanceSwapProp = figUnsupported('instanceSwapProp（组件属性）');
FigPlanNode.prototype.reorderChildren = figUnsupported('reorderChildren');
FigPlanNode.prototype.gradient = figUnsupported('gradient');
FigPlanNode.prototype.image = figUnsupported('image');
FigPlanNode.prototype.replace = figUnsupported('replace');
Object.keys(FIG_CREATE_TYPES).forEach(function (m) {
  FigPlanNode.prototype[m] = function () {
    var p = this._rt.create(FIG_CREATE_TYPES[m], arguments);
    this._attach(p, null);
    return p;
  };
});

function FigQueryResult(rt, nodes) {
  this._rt = rt;
  this._nodes = nodes;
}
Object.defineProperty(FigQueryResult.prototype, 'length', { get: function () { return this._nodes.length; } });
FigQueryResult.prototype.toArray = function () { return this._nodes.slice(); };
FigQueryResult.prototype.first = function () { return this._nodes[0] || null; };
FigQueryResult.prototype.last = function () { return this._nodes[this._nodes.length - 1] || null; };
FigQueryResult.prototype.at = function (i) { return this._nodes[i < 0 ? this._nodes.length + i : i] || null; };
FigQueryResult.prototype.find = function (fn) { return this._nodes.find(fn) || null; };
FigQueryResult.prototype.filter = function (fn) { return new FigQueryResult(this._rt, this._nodes.filter(fn)); };
FigQueryResult.prototype.slice = function (a, b) { return new FigQueryResult(this._rt, this._nodes.slice(a, b)); };
FigQueryResult.prototype.map = function (fn) { return this._nodes.map(fn); };
FigQueryResult.prototype.each = function (fn) { this._nodes.forEach(fn); return this; };
FigQueryResult.prototype.forEach = FigQueryResult.prototype.each;
FigQueryResult.prototype.query = function (selector) {
  var rt = this._rt, seen = {}, out = [];
  this._nodes.forEach(function (n) {
    rt.query(selector, n)._nodes.forEach(function (m) {
      if (!seen[m.id]) { seen[m.id] = 1; out.push(m); }
    });
  });
  return new FigQueryResult(rt, out);
};
FigQueryResult.prototype.values = function (paths) {
  var list = Array.isArray(paths) ? paths : [paths];
  return this._nodes.map(function (n) {
    var o = {};
    list.forEach(function (p) {
      var v = n;
      String(p).split('.').forEach(function (seg) {
        try { v = v == null ? undefined : v[seg]; } catch (e) { v = undefined; }
      });
      o[p] = v === figma.mixed ? 'MIXED' : v;
    });
    return o;
  });
};
FigQueryResult.prototype.set = function (props) {
  var rt = this._rt;
  this._nodes.forEach(function (n) { rt.wrap(n).set(props); });
  return this;
};
FigQueryResult.prototype.remove = function () {
  var rt = this._rt;
  this._nodes.forEach(function (n) { rt.wrap(n).remove(); });
  return this;
};
FigQueryResult.prototype.moveTo = function (parent, index) {
  var rt = this._rt, p = rt.wrap(parent);
  this._nodes.forEach(function (n, i) { p._attach(rt.wrap(n), index == null ? null : index + i); });
  return this;
};
FigQueryResult.prototype.screenshot = function (opts) {
  var o = opts || {};
  var max = o.max == null ? 5 : o.max;
  if (this._nodes.length > max) {
    throw new Error('queryResult.screenshot() 匹配到 ' + this._nodes.length + ' 个节点，超过上限 ' + max + '：请先 filter / first()，或显式传 { max: N }');
  }
  var rt = this._rt;
  this._nodes.forEach(function (n) { rt.shots.push({ plan: rt.wrap(n), opts: o }); });
  return this;
};

// ---------- 选择器 ----------
function figSplitTop(str, sep) {
  var out = [], buf = '', depth = 0, quote = null;
  for (var i = 0; i < str.length; i++) {
    var ch = str[i];
    if (quote) { buf += ch; if (ch === quote) quote = null; continue; }
    if (ch === '"' || ch === "'") { quote = ch; buf += ch; continue; }
    if (ch === '[') depth++;
    if (ch === ']') depth--;
    if (depth === 0 && sep.test(ch)) { out.push(buf); buf = ''; continue; }
    buf += ch;
  }
  out.push(buf);
  return out;
}

function figParseCompound(src) {
  var s = src.trim();
  var m = /^([A-Za-z_*][A-Za-z0-9_]*)?/.exec(s);
  var type = m && m[1] && m[1] !== '*' ? m[1].toUpperCase() : null;
  var rest = s.slice(m ? m[0].length : 0);
  var attrs = [];
  var re = /^\[\s*([A-Za-z_][A-Za-z0-9_.]*)\s*(?:(\*=|\^=|\$=|!=|=)\s*("([^"]*)"|'([^']*)'|([^\]]*)))?\s*\]/;
  while (rest.length) {
    if (rest[0] === ':') throw new Error('画布桥版 $fig.query 暂不支持伪类选择器：' + src + '（速查 WB-11）');
    var a = re.exec(rest);
    if (!a) throw new Error('无法解析选择器片段：「' + src + '」');
    var val = a[4] != null ? a[4] : (a[5] != null ? a[5] : (a[6] != null ? a[6].trim() : null));
    attrs.push({ key: a[1], op: a[2] || null, val: val });
    rest = rest.slice(a[0].length);
  }
  return { type: type, attrs: attrs };
}

function figParseSelector(sel) {
  return figSplitTop(sel, /,/).map(function (part) {
    var tokens = [];
    var spaced = part.replace(/\s*>\s*/g, ' > ').trim();
    figSplitTop(spaced, /\s/).forEach(function (t) { if (t.trim()) tokens.push(t.trim()); });
    var steps = [], comb = ' ';
    tokens.forEach(function (t) {
      if (t === '>') { comb = '>'; return; }
      steps.push({ comb: comb, c: figParseCompound(t) });
      comb = ' ';
    });
    if (!steps.length) throw new Error('空选择器');
    return steps;
  });
}

function figReadAttr(node, key) {
  var v = node;
  var segs = key.split('.');
  for (var i = 0; i < segs.length; i++) {
    try { v = v == null ? undefined : v[segs[i]]; } catch (e) { return undefined; }
  }
  return v;
}

function figMatchCompound(node, c) {
  if (c.type && node.type !== c.type) return false;
  for (var i = 0; i < c.attrs.length; i++) {
    var a = c.attrs[i];
    var v = figReadAttr(node, a.key);
    if (!a.op) { if (v === undefined || v === null || v === false) return false; continue; }
    var s = v === undefined || v === null ? '' : String(v);
    if (a.op === '=' && s !== a.val) return false;
    if (a.op === '!=' && s === a.val) return false;
    if (a.op === '*=' && s.indexOf(a.val) < 0) return false;
    if (a.op === '^=' && s.indexOf(a.val) !== 0) return false;
    if (a.op === '$=' && (s.length < a.val.length || s.slice(s.length - a.val.length) !== a.val)) return false;
  }
  return true;
}

function figMatchSteps(node, steps, idx, scope) {
  if (!figMatchCompound(node, steps[idx].c)) return false;
  if (idx === 0) return true;
  var comb = steps[idx].comb;
  var p = node.parent;
  if (comb === '>') return !!p && figWithin(p, scope) && figMatchSteps(p, steps, idx - 1, scope);
  while (p && figWithin(p, scope)) {
    if (figMatchSteps(p, steps, idx - 1, scope)) return true;
    p = p.parent;
  }
  return false;
}

function figWithin(node, scope) {
  var p = node;
  while (p) { if (p === scope) return true; p = p.parent; }
  return false;
}

// ---------- 属性落地 ----------
function figToPaints(v) {
  if (typeof v === 'string') return [hexToPaint(v)];
  if (Array.isArray(v)) return v.map(function (p) { return typeof p === 'string' ? hexToPaint(p) : p; });
  return v;
}

async function figLoadFont(rt, f) {
  if (!f || f === figma.mixed) return;
  var key = f.family + '|' + f.style;
  if (rt.fonts[key]) return;
  await figma.loadFontAsync(f);
  rt.fonts[key] = 1;
}

async function figApplyProps(rt, node, props) {
  var keys = Object.keys(props || {});
  if (!keys.length) return;
  for (var i = 0; i < keys.length; i++) {
    var v = props[keys[i]];
    if (v instanceof FigPlanNode || (v && typeof v === 'object' && v._type && !Array.isArray(v))) {
      throw new Error('画布桥版 $fig 暂不支持把变量/样式句柄或计划节点赋给属性「' + keys[i] + '」，请改用原生 setBoundVariable / *StyleId（速查 WB-11）');
    }
  }
  if (props.name != null) node.name = String(props.name);
  if (props.layoutMode != null && 'layoutMode' in node) node.layoutMode = props.layoutMode;
  if (node.type === 'TEXT') {
    var touchesText = props.characters != null || props.fontName != null || keys.some(function (k) {
      return /^(fontSize|letterSpacing|lineHeight|textCase|textDecoration|paragraphSpacing|paragraphIndent|textAlign|textAutoResize|fills)$/.test(k);
    });
    if (touchesText) {
      if (props.fontName) await figLoadFont(rt, props.fontName);
      if (node.characters.length) {
        var used = node.getRangeAllFontNames(0, node.characters.length);
        for (var j = 0; j < used.length; j++) await figLoadFont(rt, used[j]);
      } else {
        await figLoadFont(rt, node.fontName);
      }
      if (props.fontName) node.fontName = props.fontName;
      if (props.characters != null) node.characters = String(props.characters);
    }
  }
  var hasW = props.width != null, hasH = props.height != null;
  if ((hasW || hasH) && typeof node.resize === 'function') {
    if ('layoutMode' in node && node.layoutMode && node.layoutMode !== 'NONE') {
      var horiz = node.layoutMode === 'HORIZONTAL';
      if (hasW) node[horiz ? 'primaryAxisSizingMode' : 'counterAxisSizingMode'] = 'FIXED';
      if (hasH) node[horiz ? 'counterAxisSizingMode' : 'primaryAxisSizingMode'] = 'FIXED';
    }
    var w = hasW ? Number(props.width) : node.width;
    var h = hasH ? Number(props.height) : node.height;
    node.resize(Math.max(w, 0.01), Math.max(h, 0.01));
  }
  for (var k = 0; k < keys.length; k++) {
    var key = keys[k];
    if (FIG_SKIP_KEYS[key] || FIG_POST_KEYS[key]) continue;
    var val = props[key];
    if (key === 'fills' || key === 'strokes') val = figToPaints(val);
    try {
      node[key] = val;
    } catch (e) {
      throw new Error('设置 ' + node.type + '「' + node.name + '」的 ' + key + ' 失败：' + (e && e.message ? e.message : e));
    }
  }
}

async function figApplyPost(node, props) {
  var p = props || {};
  ['layoutSizingHorizontal', 'layoutSizingVertical'].forEach(function (key) {
    if (p[key] == null) return;
    var pm = node.parent ? node.parent.layoutMode : null;
    if (p[key] === 'FILL' && !(pm === 'HORIZONTAL' || pm === 'VERTICAL' || pm === 'GRID')) {
      throw new Error('「' + node.name + '」的 ' + key + ' = FILL 需要放在自动布局父级里（顶层节点不能 FILL）');
    }
    try { node[key] = p[key]; } catch (e) {
      throw new Error('设置「' + node.name + '」的 ' + key + ' 失败：' + (e && e.message ? e.message : e));
    }
  });
  if (p.textAutoResize != null && node.type === 'TEXT') node.textAutoResize = p.textAutoResize;
  if (p.props && node.type === 'INSTANCE') {
    var defs = node.componentProperties || {};
    var mapped = {};
    Object.keys(p.props).forEach(function (name) {
      var hit = Object.keys(defs).find(function (k) { return k === name || k.split('#')[0] === name; });
      mapped[hit || name] = p.props[name];
    });
    node.setProperties(mapped);
  }
}

async function figResolveComponent(rt, ref) {
  if (ref instanceof FigPlanNode) {
    if (!ref._built) await rt.build(ref, ref._parent && ref._parent.node ? ref._parent.node : figma.currentPage, null);
    ref = ref.node;
  }
  if (typeof ref === 'string') {
    var n = await figma.getNodeByIdAsync(ref);
    if (!n) {
      try { n = await figma.importComponentByKeyAsync(ref); } catch (e) { n = null; }
    }
    if (!n) {
      try { n = await figma.importComponentSetByKeyAsync(ref); } catch (e) { n = null; }
    }
    ref = n;
  }
  if (ref && ref.type === 'COMPONENT_SET') ref = ref.defaultVariant;
  if (ref && ref.type === 'INSTANCE') ref = await ref.getMainComponentAsync();
  if (!ref || ref.type !== 'COMPONENT') throw new Error('$fig.instance：找不到组件（' + String(ref) + '）');
  return ref;
}

function createFigRuntime() {
  var rt = {
    seq: 0, plans: [], ops: [], shots: [], fonts: {}, screenshots: [],
    created: [], updated: [], deleted: [], _touched: false, idCache: {},
  };
  rt.mark = function (kind, n) {
    rt._touched = true;
    var list = rt[kind];
    if (list.length < 500 && !list.some(function (x) { return x.id === n.id; })) list.push({ id: n.id, name: n.name, type: n.type });
  };
  rt.touched = function () { return rt._touched; };
  rt.hasPending = function () {
    return rt.ops.length > 0 || rt.shots.length > 0 || rt.plans.some(function (p) { return p._kind !== 'existing' && !p._built && !p._removed; });
  };
  rt.result = function () { return { created: rt.created, updated: rt.updated, deleted: rt.deleted }; };
  rt.wrap = function (x) {
    if (x instanceof FigPlanNode) return x;
    if (isFigmaNode(x)) {
      var p = new FigPlanNode(rt, 'existing', x.type, {}, x);
      return p;
    }
    if (typeof x === 'string') {
      // dynamic-page 下同步取节点会抛错：脚本里写成字面量的节点 id 已在执行前异步预取进 idCache。
      var n = Object.prototype.hasOwnProperty.call(rt.idCache, x) ? rt.idCache[x] : undefined;
      if (n === undefined) {
        try { n = figma.getNodeById(x); } catch (e) {
          throw new Error('$fig.get：节点 id「' + x + '」不是脚本里的字面量，无法同步获取。请改写为 $fig.get(await figma.getNodeByIdAsync(id))（速查 WB-11）');
        }
      }
      if (!n) throw new Error('$fig.get：找不到节点 ' + x + '（库组件 key 请直接传给 $fig.instance）');
      return new FigPlanNode(rt, 'existing', n.type, {}, n);
    }
    throw new Error('无法识别的节点引用：' + String(x));
  };
  rt.create = function (type, args) {
    var parsed = figParseArgs(args);
    var p = new FigPlanNode(rt, 'new', type, parsed.opts, null);
    rt.plans.push(p);
    if (parsed.children) parsed.children.forEach(function (c) { if (c) p._attach(c, null); });
    return p;
  };
  rt.query = function (selector, scope) {
    var root = scope instanceof FigPlanNode ? scope.node : (scope || figma.currentPage);
    if (!root) throw new Error('$fig.query 的作用域节点尚未生成');
    if (typeof selector === 'function') {
      return new FigQueryResult(rt, 'findAll' in root ? root.findAll(selector) : []);
    }
    var lists = figParseSelector(String(selector));
    var seen = {}, out = [];
    var all = 'findAll' in root ? root.findAll(function () { return true; }) : [];
    for (var i = 0; i < all.length; i++) {
      var n = all[i];
      for (var j = 0; j < lists.length; j++) {
        var steps = lists[j];
        if (figMatchSteps(n, steps, steps.length - 1, root)) {
          if (!seen[n.id]) { seen[n.id] = 1; out.push(n); }
          break;
        }
      }
    }
    return new FigQueryResult(rt, out);
  };
  rt.build = async function (plan, parentNode, index) {
    if (plan._built || plan._removed) return plan._real;
    var o = plan._opts, t = plan._type, n;
    if (t === 'GROUP') {
      if (!plan._children.length) throw new Error('$fig.group 至少需要一个子节点');
      var kids = [];
      for (var i = 0; i < plan._children.length; i++) kids.push(await rt.build(plan._children[i], parentNode, null));
      n = figma.group(kids, parentNode);
      plan._real = n; plan._built = true;
      await figApplyProps(rt, n, o);
      rt.mark('created', n);
      return n;
    }
    if (t === 'FRAME' || t === 'AUTO') n = figma.createFrame();
    else if (t === 'TEXT') n = figma.createText();
    else if (t === 'RECTANGLE') n = figma.createRectangle();
    else if (t === 'ELLIPSE') n = figma.createEllipse();
    else if (t === 'LINE') n = figma.createLine();
    else if (t === 'SECTION') n = figma.createSection();
    else if (t === 'COMPONENT') n = figma.createComponent();
    else if (t === 'INSTANCE') n = (await figResolveComponent(rt, plan._compRef)).createInstance();
    else if (t === 'CLONE') {
      var src = plan._source;
      if (!src._built && src._kind !== 'existing') await rt.build(src, src._parent && src._parent.node ? src._parent.node : figma.currentPage, null);
      n = src.node.clone();
    } else throw new Error('未知节点类型：' + t);
    if (t !== 'CLONE') {
      if (index == null) parentNode.appendChild(n);
      else parentNode.insertChild(index, n);
    } else if (plan._parent && plan._parent.node && n.parent !== plan._parent.node) {
      plan._parent.node.appendChild(n);
    }
    if (t === 'AUTO') {
      n.layoutMode = o.layoutMode || 'HORIZONTAL';
      n.primaryAxisSizingMode = 'AUTO';
      n.counterAxisSizingMode = 'AUTO';
    }
    plan._real = n;
    plan._built = true;
    await figApplyProps(rt, n, o);
    await figApplyPost(n, o);
    rt.mark('created', n);
    for (var c = 0; c < plan._children.length; c++) await rt.build(plan._children[c], n, null);
    return n;
  };
  var api = {};
  Object.keys(FIG_CREATE_TYPES).forEach(function (m) {
    api[m] = function () { return rt.create(FIG_CREATE_TYPES[m], arguments); };
  });
  FIG_UNSUPPORTED.forEach(function (m) { api[m] = figUnsupported(m); });
  api.instance = function (ref, opts) {
    var o = Object.assign({}, opts || {});
    var p = new FigPlanNode(rt, 'new', 'INSTANCE', o, null);
    p._compRef = ref;
    rt.plans.push(p);
    return p;
  };
  api.get = function (idOrNode) { return rt.wrap(idOrNode); };
  api.query = function (selector, scope) { return rt.query(selector, scope); };
  api.set = function (target, props) {
    if (target instanceof FigQueryResult) return target.set(props);
    return rt.wrap(target).set(props);
  };
  api['delete'] = function () {
    for (var i = 0; i < arguments.length; i++) {
      var t = arguments[i];
      if (t instanceof FigQueryResult) t.remove();
      else rt.wrap(t).remove();
    }
  };
  api.remove = api['delete'];
  api.move = function (target, parent, index) { rt.wrap(parent)._attach(rt.wrap(target), index); return rt.wrap(target); };
  api.append = function (parent) {
    var p = rt.wrap(parent);
    for (var i = 1; i < arguments.length; i++) p._attach(arguments[i], null);
    return p;
  };
  api.add = api.append;
  api.addAt = function (parent, index, child) { return rt.wrap(parent)._attach(child, index); };
  api.clone = function (target, props) { return rt.wrap(target).clone(props); };
  api.done = async function () {
    // 1) 落地新建节点：根节点挂当前页，挂在已有节点下的挂到该节点
    for (var i = 0; i < rt.plans.length; i++) {
      var p = rt.plans[i];
      if (p._built || p._removed || p._kind === 'existing') continue;
      if (p._parent && !p._parent.node) continue; // 父级是本轮新建节点，由父级递归落地
      var parentNode = p._parent ? p._parent.node : figma.currentPage;
      await rt.build(p, parentNode, p._parent ? p._index : null);
    }
    // 2) 按调用顺序执行排队的修改
    var ops = rt.ops.splice(0);
    for (var j = 0; j < ops.length; j++) await ops[j]();
    // 3) 截图
    var shots = rt.shots.splice(0);
    for (var s = 0; s < shots.length; s++) {
      var node = shots[s].plan.node;
      if (!node || typeof node.exportAsync !== 'function') continue;
      if (rt.screenshots.length >= 8) break;
      var maxDim = Math.max(node.width || 1, node.height || 1);
      var scale = shots[s].opts.scale == null ? 0.5 : shots[s].opts.scale;
      scale = Math.min(scale, 1024 / maxDim);
      var bytes = await node.exportAsync({ format: 'PNG', constraint: { type: 'SCALE', value: scale }, contentsOnly: !!shots[s].opts.contentsOnly });
      rt.screenshots.push({
        caption: node.name + ' (' + Math.round(node.width) + 'x' + Math.round(node.height) + ' at ' + Math.round(node.x) + ',' + Math.round(node.y) + ').png',
        base64: uint8ToBase64(bytes),
      });
    }
    return rt.result();
  };
  rt.api = api;
  return rt;
}

// 一键重连：在文档节点上挂 relaunch 按钮，以后打开这个文件，点空白画布后右侧属性栏就有「重新连接画布桥」。
// 只写一次；按钮名来自 manifest 的 relaunchButtons，改名或删掉那一项，按钮会自动消失。
try {
  var RELAUNCH_DESC = '在 WorkBuddy 里改稿前点一下；顶部的 Running 提示条会常驻，属正常。';
  var rd = figma.root.getRelaunchData ? figma.root.getRelaunchData() : {};
  if (!rd || rd.reconnect !== RELAUNCH_DESC) figma.root.setRelaunchData({ reconnect: RELAUNCH_DESC });
} catch (e) {
  console.log('[FLB] 未能写入重连按钮：' + (e && e.message ? e.message : e));
}

console.log('[FLB] 主沙箱已启动，开始轮询中继…');
pollLoop();
