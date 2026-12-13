// 网页版渲染验证：用最小 DOM stub 真实驱动 app.js，
// 遍历全部样本 × 全部标签页，检查渲染结果、分块行数与测试口径。
// 用法：node web-demo/tools/render_check.js   （在会话根目录执行）
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');

global.window = {};
const store = {};
let clickHandler = null;
global.document = {
  getElementById(id) { if (!store[id]) store[id] = { innerHTML: '', textContent: '' }; return store[id]; },
  addEventListener(type, fn) { if (type === 'click') clickHandler = fn; },
  body: { innerHTML: '' }
};

require(path.join(ROOT, 'web-demo', 'data', 'data.js'));
require(path.join(ROOT, 'web-demo', 'app.js'));
const D = window.XDTRAN_C_DATA;

function click(attrs) {
  const el = {
    hasAttribute: (k) => Object.prototype.hasOwnProperty.call(attrs, k),
    getAttribute: (k) => attrs[k]
  };
  clickHandler({ target: { closest: () => el } });
}
function html(id) { const e = store[id]; return e ? (e.innerHTML || '') : ''; }
function text(id) { const e = store[id]; return e ? (e.textContent || '') : ''; }

const fails = [];
const TABS = ['compare', 'chunks', 'contract', 'repair', 'logs', 'boundaries'];

for (const s of D.samples) {
  click({ 'data-sample': s.id });
  ['sampleBar', 'metricBar', 'tabBar', 'pane'].forEach((id) => {
    if (!html(id)) fails.push(s.id + ':' + id + ' empty');
  });
  console.log('sample ' + s.id + ' pane=' + html('pane').length + ' notes=' + html('sampleNotes').length +
    ' top="' + text('topbarNote').slice(0, 48) + '"');

  for (const t of TABS) {
    click({ 'data-tab': t });
    const pane = html('pane');
    if (!pane) fails.push(s.id + ':tab ' + t + ' empty');
    if (t === 'chunks') {
      const rows = (pane.match(/<tr data-chunk=/g) || []).length;
      if (rows !== s.chunks.length) fails.push(s.id + ':chunks rows ' + rows + ' != ' + s.chunks.length);
      else console.log('   chunks rows=' + rows + ' OK');
    }
    if (t === 'compare') {
      console.log('   compare bytes=' + pane.length + (pane.indexOf('TODO 占位') >= 0 ? ' (含 TODO 占位提示)' : ''));
    }
    if (t === 'contract' && pane.indexOf('跨块引用') < 0) {
      fails.push(s.id + ':contract 缺少跨块引用区');
    }
    if (t === 'boundaries' && pane.indexOf('formal_acceptance') < 0) {
      fails.push(s.id + ':boundaries 缺声明');
    }
  }
}

// 口径重点：旧报告字段与校正后显示必须不同
const inv = D.samples.find((s) => s.id === 'inventory-contract2');
if (inv.metrics.test_display !== 'no_tests_executed') fails.push('inventory 测试口径未校正为未运行');
const car3 = D.samples.find((s) => s.id === 'cart-split-demo3');
if (car3.metrics.test_display !== 'passed' || car3.metrics.test_total !== 15) fails.push('cart-split-demo3 测试应为 15/15 通过');
const tx = D.samples.find((s) => s.id === 'tinyxml2-fill3-20261212');
if (tx.metrics.compile_status !== 'failed') fails.push('tinyxml2 编译应为 failed');
if (!tx.chunks.some((c) => c.has_todo_placeholder)) fails.push('tinyxml2 应含 TODO 占位块');

const rp = D.samples.find((s) => s.id === 'inventory-repair-demo');
if (!rp) fails.push('缺少修复闭环样本');
else {
  if (rp.metrics.test_display !== 'no_tests_executed') fails.push('修复闭环样本测试口径应为未运行（stdout TOTAL: 0）');
  if (!rp.repair) fails.push('修复闭环样本缺少 repair 数据');
  else {
    if (!rp.repair.files.length) fails.push('修复闭环缺少 before/after 文件');
    if ((rp.repair.patch.diagnostics_before || []).length !== 2) fails.push('修复闭环应消除 2 条错误');
  }
  click({ 'data-sample': 'inventory-repair-demo' });
  click({ 'data-tab': 'repair' });
  const repairPane = html('pane');
  if (repairPane.indexOf('补丁摘要') < 0) fails.push('修复闭环页缺少补丁摘要');
  if (repairPane.indexOf('repair-1/before') < 0 || repairPane.indexOf('repair-1/after') < 0) fails.push('修复闭环页缺少前后对照');
  console.log('repair pane bytes=' + repairPane.length);
}

console.log('FAILS: ' + (fails.length ? fails.join(' | ') : 'none'));
if (fails.length) process.exitCode = 1;
