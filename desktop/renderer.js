const $ = selector => document.querySelector(selector);
const ANSI = /\x1b\[[0-9;?]*[A-Za-z]/g;

const state = {
  source: null,
  currentDir: null,
  report: null,
  plan: null,
  samples: [],
  compileCommands: null,
  running: false
};

const STATUS = {
  needs_review: ['待评审', 'warn'],
  blocked: ['已阻塞', 'bad'],
  passed: ['通过', 'good'],
  failed: ['失败', 'bad'],
  not_run: ['未运行', 'muted'],
  generated: ['已生成', 'warn'],
  applied: ['已应用', 'good'],
  awaiting_approval: ['待确认', 'warn'],
  rejected: ['已拒绝', 'bad'],
  no_change: ['无改动', 'muted']
};

function statusInfo(value) {
  return STATUS[value] || [value || '—', 'muted'];
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function log(text) {
  const box = $('#log');
  if (box.textContent === '等待操作…') box.textContent = '';
  box.textContent += String(text).replace(ANSI, '');
  const lines = box.textContent.split('\n');
  if (lines.length > 600) box.textContent = lines.slice(-600).join('\n');
  box.scrollTop = box.scrollHeight;
}

function toast(message, kind = '') {
  const box = $('#toast');
  box.textContent = message;
  box.className = 'toast show ' + kind;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { box.className = 'toast'; }, 3200);
}

function refreshButtons() {
  const isRun = Boolean(state.currentDir && state.currentDir.includes('desktop-runs'));
  $('#repairBtn').disabled = state.running || !isRun;
  $('#rollbackBtn').disabled = state.running || !isRun;
  $('#exportBtn').disabled = state.running || !state.currentDir;
  $('#openOutputBtn').disabled = !state.currentDir;
  $('#analyzeBtn').disabled = state.running || !state.source;
  $('#convertBtn').disabled = state.running || !state.source;
  $('#pickBtn').disabled = state.running;
  $('#pickCompileBtn').disabled = state.running;
  $('#genCompileBtn').disabled = state.running || !state.source;
  $('#frontendSelect').disabled = state.running;
  $('#modePill').textContent = state.running
    ? '运行中…'
    : (isRun ? `真实运行 · ${$('#frontendSelect').value}` : '演示缓存');
}

function setRunning(flag) {
  state.running = flag;
  refreshButtons();
}

function card(label, value, kind, sub) {
  const node = el('div', 'card' + (kind ? ' ' + kind : ''));
  node.appendChild(el('div', 'label', label));
  node.appendChild(el('div', 'value', String(value)));
  if (sub) node.appendChild(el('div', 'sub', sub));
  return node;
}

function renderReport(payload) {
  const report = payload.report || null;
  const plan = payload.plan || null;
  state.report = report;
  state.plan = plan;
  state.currentDir = payload.dir || null;
  $('#currentDir').textContent = state.currentDir || '未加载';
  $('#raw').textContent = JSON.stringify({ report, plan }, null, 2);

  const compile = report && report.compile;
  const tests = report && report.tests;
  const repairs = (report && report.repairs) || [];
  const chunks = (plan && plan.chunks) || [];

  const cards = $('#summaryCards');
  clear(cards);
  const status = statusInfo(report && report.status);
  cards.appendChild(card('状态', status[0], status[1], report && report.formal_acceptance ? '正式验收' : '非正式验收'));
  const front = report && report.frontend;
  const frontName = front ? `${front.name || '—'}${front.backend ? '/' + front.backend : ''}` : '—';
  cards.appendChild(card('前端', frontName, front && front.name === 'clang' && !front.fallback ? 'good' : 'warn', front && front.fallback ? '已回退 heuristic' : ''));
  cards.appendChild(card('编译', statusInfo(compile && compile.status)[0], statusInfo(compile && compile.status)[1]));
  cards.appendChild(card('测试', statusInfo(tests && tests.status)[0], statusInfo(tests && tests.status)[1]));
  cards.appendChild(card('分块', chunks.length || (report && report.chunk_count) || '—', '', plan ? '顶层声明边界' : ''));
  cards.appendChild(card('生成行数', (report && report.target_lines) ?? '—'));
  cards.appendChild(card('错误行占比', (report && report.compile_error_line_ratio) ?? '—'));
  cards.appendChild(card('修复轮次', repairs.length));

  renderDiagnostics(report, compile);
  renderRepairs(repairs);
  renderChunks(chunks);
  renderLimitations(report);
  refreshButtons();
}

function renderDiagnostics(report, compile) {
  const box = $('#diagnostics');
  clear(box);
  const info = statusInfo(compile && compile.status);
  $('#compileBadge').textContent = info[0];
  $('#compileBadge').className = 'badge ' + info[1];

  const summary = (report && report.diagnostics) || {};
  const remaining = (report && report.remaining_diagnostics) || [];
  const metrics = el('div', 'metrics');
  const categoryText = Object.entries(summary.by_category || {}).map(([key, value]) => `${key}: ${value}`).join(' · ') || '—';
  [
    ['返回码', compile && compile.returncode !== undefined ? compile.returncode : '—'],
    ['错误', summary.errors ?? 0],
    ['警告', summary.warnings ?? 0],
    ['类别', categoryText]
  ].forEach(([label, value]) => {
    const node = el('div', 'metric', label);
    node.appendChild(el('strong', '', String(value)));
    metrics.appendChild(node);
  });
  box.appendChild(metrics);

  if (remaining.length) {
    const list = el('div', 'diag-list');
    remaining.slice(0, 30).forEach(item => {
      const row = el('div', 'diag');
      row.appendChild(el('div', 'cat', item.category || 'error'));
      const body = el('div');
      body.appendChild(el('div', 'msg', item.message || ''));
      body.appendChild(el('div', 'loc', `${item.file || '?'}:${item.line || '?'}:${item.column || '?'} · ${item.severity || 'error'}`));
      row.appendChild(body);
      list.appendChild(row);
    });
    box.appendChild(list);
  } else {
    box.appendChild(el('div', 'empty', compile && compile.status === 'passed' ? '编译通过，无未解决诊断。' : '没有可显示的结构化诊断。'));
  }
}

function renderRepairs(repairs) {
  const box = $('#repairs');
  clear(box);
  $('#repairBadge').textContent = repairs.length ? `${repairs.length} 轮` : '—';
  $('#repairBadge').className = 'badge ' + (repairs.length ? 'good' : 'muted');
  if (!repairs.length) {
    box.appendChild(el('div', 'empty', '暂无修复记录。'));
    return;
  }

  const table = el('table');
  const head = el('tr');
  ['轮次', '状态', '文件', '重大修改', '错误数', '编译'].forEach(text => head.appendChild(el('th', '', text)));
  table.appendChild(head);

  repairs.forEach(item => {
    const row = el('tr');
    row.appendChild(el('td', '', item.round ?? '—'));
    const status = statusInfo(item.status);
    const statusCell = el('td');
    statusCell.appendChild(el('span', 'badge ' + status[1], status[0]));
    row.appendChild(statusCell);
    row.appendChild(el('td', 'mono', (item.files || []).map(file => file.path).join(', ') || '—'));
    row.appendChild(el('td', '', item.major ? '是' : '否'));
    row.appendChild(el('td', '', `${item.error_count_before ?? '—'} → ${item.error_count_after ?? '—'}`));
    row.appendChild(el('td', '', item.compile_status || '—'));
    table.appendChild(row);
  });
  box.appendChild(table);
}

function renderChunks(chunks) {
  const box = $('#chunks');
  clear(box);
  $('#chunkBadge').textContent = chunks.length ? `${chunks.length} 段` : '—';
  $('#chunkBadge').className = 'badge ' + (chunks.length ? 'good' : 'muted');
  if (!chunks.length) {
    box.appendChild(el('div', 'empty', '暂无分块信息。'));
    return;
  }

  const table = el('table');
  const head = el('tr');
  ['片段', '行范围', '入口', '顶层声明', '超预算'].forEach(text => head.appendChild(el('th', '', text)));
  table.appendChild(head);

  chunks.forEach(chunk => {
    const row = el('tr');
    row.appendChild(el('td', '', chunk.id));
    row.appendChild(el('td', 'mono', `${chunk.start}–${chunk.end}`));
    row.appendChild(el('td', '', chunk.entry ? 'main' : '—'));
    row.appendChild(el('td', 'mono', (chunk.units || []).map(unit => unit.name).join(', ') || '—'));
    row.appendChild(el('td', '', chunk.oversize ? '是' : '否'));
    table.appendChild(row);
  });
  box.appendChild(table);
}

function renderLimitations(report) {
  const list = $('#limitations');
  clear(list);
  const items = (report && report.limitations) || ['演示版不宣称正式验收通过。'];
  items.forEach(text => list.appendChild(el('li', '', text)));
}

async function loadSample(id) {
  setRunning(true);
  log(`\n加载样例 ${id}…\n`);
  try {
    const payload = await window.demo.loadSample(id);
    state.source = payload.source;
    state.compileCommands = null;
    $('#sourceInput').value = payload.source;
    $('#compileInput').value = '';
    renderReport(payload);
    toast('已加载 ' + id + ' 的已验证报告', 'good');
  } catch (error) {
    toast(String(error.message || error), 'bad');
    log(String(error));
  } finally {
    setRunning(false);
  }
}

async function loadSamples() {
  const samples = await window.demo.listSamples();
  state.samples = samples;
  const box = $('#sampleList');
  clear(box);
  samples.forEach(sample => {
    const button = el('button', 'sample');
    button.type = 'button';
    button.disabled = !sample.exists;
    button.appendChild(el('strong', '', sample.title));
    button.appendChild(el('span', '', sample.exists ? '点击加载已验证报告' : '缺少报告文件'));
    button.onclick = () => loadSample(sample.id);
    box.appendChild(button);
  });
  const first = samples.find(sample => sample.exists);
  if (first) await loadSample(first.id);
}

async function runEngine(mode) {
  if (!state.source) {
    toast('请先选择源码目录', 'bad');
    return;
  }
  const runName = 'run-' + new Date().toISOString().replace(/[:.]/g, '-');
  const frontend = $('#frontendSelect').value;
  setRunning(true);
  log(`\n=== ${mode} · ${state.source} ===\n`);
  const databaseLabel = state.compileCommands
    ? ' · ' + state.compileCommands
    : (frontend === 'clang' ? ' · 自动生成数据库' : ' · 不使用数据库');
  log(`前端：${frontend}${databaseLabel}\n`);
  try {
    const result = await window.demo.runEngine({
      mode, source: state.source, runName, frontend,
      compileCommands: state.compileCommands
    });
    if (result.compileCommands) {
      state.compileCommands = result.compileCommands;
      $('#compileInput').value = result.compileCommands;
      log(`compile_commands：${result.compileCommands}\n`);
    }
    if (result.report || result.plan) {
      renderReport({ report: result.report, plan: result.plan, dir: result.output });
    }
    log(`\n退出码：${result.code}\n`);
    toast(result.code === 0 ? '运行完成，已加载报告' : '运行结束，查看日志与诊断', result.code === 0 ? 'good' : 'bad');
  } catch (error) {
    toast(String(error.message || error), 'bad');
    log(String(error));
  } finally {
    setRunning(false);
  }
}

async function repairCurrent() {
  if (!state.currentDir || !state.currentDir.includes('desktop-runs')) {
    toast('只能在 desktop-runs 的运行结果上修复', 'bad');
    return;
  }
  setRunning(true);
  log(`\n=== repair · ${state.currentDir} ===\n`);
  try {
    const result = await window.demo.runEngine({ mode: 'repair', output: state.currentDir });
    if (result.report) renderReport({ report: result.report, plan: state.plan, dir: result.output });
    log(`\n退出码：${result.code}\n`);
    toast(result.code === 0 ? '修复完成' : '修复结束，查看诊断', result.code === 0 ? 'good' : 'bad');
  } catch (error) {
    toast(String(error.message || error), 'bad');
    log(String(error));
  } finally {
    setRunning(false);
  }
}

async function rollback() {
  if (!state.currentDir || !state.currentDir.includes('desktop-runs')) {
    toast('只能在 desktop-runs 的运行结果上回滚', 'bad');
    return;
  }
  setRunning(true);
  log(`\n=== rollback S0 · ${state.currentDir} ===\n`);
  try {
    const result = await window.demo.runEngine({ mode: 'rollback', output: state.currentDir, snapshot: 'S0' });
    if (result.report) renderReport({ report: result.report, plan: state.plan, dir: result.output });
    log(`\n回滚完成：${JSON.stringify(result.stdout || '')}\n`);
    toast('已回滚到 S0', 'good');
  } catch (error) {
    toast(String(error.message || error), 'bad');
    log(String(error));
  } finally {
    setRunning(false);
  }
}

async function exportZip() {
  if (!state.currentDir) return;
  try {
    const target = await window.demo.exportZip(state.currentDir);
    log(`\n导出：${target}\n`);
    toast('已导出 ZIP', 'good');
  } catch (error) {
    toast(String(error.message || error), 'bad');
    log(String(error));
  }
}

async function pickCompileDatabase() {
  const file = await window.demo.pickFile();
  if (!file) return;
  state.compileCommands = file;
  $('#compileInput').value = file;
  log(`\ncompile_commands：${file}\n`);
}

async function generateCompileDatabase() {
  if (!state.source) {
    toast('请先选择源码目录', 'bad');
    return;
  }
  setRunning(true);
  log(`\n=== 生成 compile_commands.json · ${state.source} ===\n`);
  try {
    const result = await window.demo.generateCompileCommands({
      source: state.source,
      runName: 'db-' + new Date().toISOString().replace(/[:.]/g, '-')
    });
    state.compileCommands = result.path;
    $('#compileInput').value = result.path;
    log(`数据库：${result.existing ? '复用项目已有 compile_commands.json' : '自动生成'}\n`);
    if (result.compiler) log(`编译器：${result.compiler}\n源码：${result.sources}\n`);
    log(`输出：${result.path}\n`);
    toast(result.existing ? '已复用项目数据库' : `已生成 ${result.sources} 个翻译单元`, 'good');
  } catch (error) {
    toast(String(error.message || error), 'bad');
    log(String(error));
  } finally {
    setRunning(false);
  }
}

async function initEnvironment() {
  const status = await window.demo.getStatus();
  const parts = [];
  if (status.sdk) parts.push('SDK 1.0.6');
  else parts.push('SDK 未找到');
  if (status.clang) parts.push('Clang');
  else parts.push('Clang 未找到');
  parts.push(status.key ? '密钥已配置' : '密钥未配置');
  $('#envPill').textContent = parts.join(' · ');
  $('#envPill').className = 'pill ' + (status.sdk && status.key && status.clang ? 'ok' : 'warn');
}

$('#pickBtn').onclick = async () => {
  const dir = await window.demo.pickDirectory();
  if (dir) {
    state.source = dir;
    state.compileCommands = null;
    $('#sourceInput').value = dir;
    $('#compileInput').value = '';
    refreshButtons();
  }
};
$('#pickCompileBtn').onclick = pickCompileDatabase;
$('#genCompileBtn').onclick = generateCompileDatabase;
$('#frontendSelect').onchange = () => refreshButtons();
$('#analyzeBtn').onclick = () => runEngine('analyze');
$('#convertBtn').onclick = () => runEngine('convert');
$('#repairBtn').onclick = repairCurrent;
$('#rollbackBtn').onclick = rollback;
$('#exportBtn').onclick = exportZip;
$('#openOutputBtn').onclick = () => { if (state.currentDir) window.demo.openOutput(state.currentDir); };
$('#clearLogBtn').onclick = () => { $('#log').textContent = ''; };

window.demo.onLog(log);
refreshButtons();
initEnvironment().catch(error => log(String(error)));
loadSamples().catch(error => { toast(String(error.message || error), 'bad'); log(String(error)); });
window.demo.ready();
