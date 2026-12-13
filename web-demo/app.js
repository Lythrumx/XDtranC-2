(function () {
  'use strict';

  var DATA = window.XDTRAN_C_DATA;
  if (!DATA || !DATA.samples || !DATA.samples.length) {
    document.body.innerHTML = '<p class="empty-hint">未加载数据：请确认 data/data.js 存在（先运行 python web-demo/tools/build_data.py）。</p>';
    return;
  }

  var TABS = [
    { id: 'compare', label: '双栏对照' },
    { id: 'chunks', label: '分块表' },
    { id: 'contract', label: '契约视图' },
    { id: 'repair', label: '修复闭环' },
    { id: 'logs', label: '编译 / 测试日志' },
    { id: 'boundaries', label: '边界与标注' }
  ];

  var state = { sampleId: DATA.samples[0].id, chunkId: null, tab: 'compare' };

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
  function sample() {
    for (var i = 0; i < DATA.samples.length; i++) {
      if (DATA.samples[i].id === state.sampleId) return DATA.samples[i];
    }
    return DATA.samples[0];
  }
  function currentChunk(s) {
    for (var i = 0; i < s.chunks.length; i++) {
      if (s.chunks[i].id === state.chunkId) return s.chunks[i];
    }
    return s.chunks[0];
  }

  function compileChip(status) {
    if (status === 'passed') return { text: '编译通过', cls: 'v-ok', tag: 'tag-ok' };
    if (status === 'failed') return { text: '编译失败', cls: 'v-bad', tag: 'tag-bad' };
    return { text: status || '未运行', cls: 'v-warn', tag: 'tag-warn' };
  }
  function testChip(s) {
    var d = s.metrics.test_display;
    if (d === 'passed') return { text: '通过 ' + (s.metrics.test_total != null ? '(' + s.metrics.test_total + ')' : ''), cls: 'v-ok', tag: 'tag-ok' };
    if (d === 'failed') return { text: '失败', cls: 'v-bad', tag: 'tag-bad' };
    if (d === 'no_tests_executed') return { text: '未运行', cls: 'v-warn', tag: 'tag-warn' };
    return { text: '未运行', cls: 'v-warn', tag: 'tag-warn' };
  }
  function rateText(v) { return (v == null) ? '未计算' : String(v); }

  function metricCard(label, valueHtml, hint, cls) {
    return '<div class="metric"><div class="m-label">' + esc(label) + '</div>' +
      '<div class="m-value ' + (cls || '') + '">' + valueHtml + '</div>' +
      (hint ? '<div class="m-hint">' + esc(hint) + '</div>' : '') + '</div>';
  }

  function codeBlock(text, emptyHint) {
    if (!text) return '<p class="empty-hint">' + esc(emptyHint || '（无内容）') + '</p>';
    var lines = String(text).replace(/\r\n/g, '\n').split('\n');
    var html = lines.map(function (l, i) {
      return '<div class="code-line"><span class="ln">' + (i + 1) + '</span><span class="code-text">' + esc(l) + '</span></div>';
    }).join('');
    return '<div class="code-scroll"><div class="code-body">' + html + '</div></div>';
  }

  function renderTopbar() {
    var s = sample();
    var parts = [];
    if (s.tests && s.tests.shipped && s.tests.shipped !== s.tests.display) {
      parts.push('口径校正：报告字段 tests.status=' + s.tests.shipped + '，按 stdout 判定为 ' + s.tests.display + '（' + s.tests.reason + '）');
    }
    if (s.formal_acceptance === false) parts.push('formal_acceptance=false：本轮不做五库正式验收');
    $('topbarNote').textContent = parts.join('；') || '只读回放：数据来自已有产物目录，不触发模型与编译。';
  }

  function renderSamples() {
    $('sampleBar').innerHTML = DATA.samples.map(function (s) {
      var c = compileChip(s.metrics.compile_status);
      var t = testChip(s);
      var active = s.id === state.sampleId ? ' active' : '';
      return '<button class="sample-btn' + active + '" data-sample="' + esc(s.id) + '">' +
        '<span class="s-kind">' + esc(s.kind) + '</span>' +
        '<span class="s-title">' + esc(s.title) + '</span>' +
        '<span class="s-state"><span class="tag ' + c.tag + '">' + esc(c.text) + '</span> ' +
        '<span class="tag ' + t.tag + '">' + esc(t.text) + '</span></span>' +
        '</button>';
    }).join('');
    $('sampleBlurb').textContent = sample().blurb;
  }

  function renderMetrics() {
    var s = sample(), m = s.metrics;
    var c = compileChip(m.compile_status);
    var t = testChip(s);
    var cards = [
      metricCard('分块数', String(m.chunk_count == null ? '—' : m.chunk_count), 'plan.chunks'),
      metricCard('C++ 行数', String(m.source_lines == null ? '—' : m.source_lines), esc(s.source.path || '')),
      metricCard('仓颉行数', String(m.target_lines == null ? '—' : m.target_lines), 'target/src 合计'),
      metricCard('编译', esc(c.text), 'returncode=' + (m.compile_returncode == null ? '—' : m.compile_returncode), c.cls),
      metricCard('测试', esc(t.text), s.tests && s.tests.reason ? s.tests.reason : '', t.cls),
      metricCard('unsupported', String(m.unsupported_n), '主动标注的语义/ABI 边界', m.unsupported_n ? 'v-warn' : ''),
      metricCard('逐用例失败率', esc(rateText(m.test_failure_rate)), 'failed/(passed+failed)', ''),
      metricCard('编译错误行比', esc(rateText(m.compile_error_line_ratio)), 'compile_error_line_ratio', '')
    ];
    $('metricBar').innerHTML = cards.join('');
    $('sampleNotes').innerHTML = (s.notes || []).map(function (n) {
      return '<div class="note">' + esc(n) + '</div>';
    }).join('');
  }

  function renderTabs() {
    $('tabBar').innerHTML = TABS.map(function (t) {
      return '<button class="tab' + (t.id === state.tab ? ' active' : '') + '" data-tab="' + t.id + '">' + esc(t.label) + '</button>';
    }).join('');
  }

  function renderCompare() {
    var s = sample();
    var ch = currentChunk(s);
    var picker = s.chunks.map(function (c) {
      return '<button class="chunk-btn' + (c.id === ch.id ? ' active' : '') + '" data-chunk="' + c.id + '">#' + c.id + '</button>';
    }).join('');
    var cjLines = ch.cangjie_lines ? ch.cangjie_lines + ' 行' : '无文件';
    var html = '' +
      '<div class="split-head"><div class="chunk-picker">' + picker + '</div></div>' +
      '<div class="split">' +
      '<div class="code-panel"><div class="code-panel-head"><span>C++ 源 · ' + esc(ch.path) + ' 行 ' + ch.start + '–' + ch.end + '</span><span>plan.chunk #' + ch.id + '</span></div>' +
      codeBlock(ch.cpp_text, '该块无源码文本') + '</div>' +
      '<div class="code-panel"><div class="code-panel-head"><span>仓颉目标 · ' + esc(ch.cangjie_name) + '</span><span>' + esc(cjLines) + (ch.has_todo_placeholder ? ' · 含 TODO 占位' : '') + '</span></div>' +
      codeBlock(ch.cangjie_text, '该块未生成仓颉文件') + '</div>' +
      '</div>';
    $('pane').innerHTML = html;
  }

  function renderChunks() {
    var s = sample();
    var rows = s.chunks.map(function (c) {
      var ct = c.contract || {};
      return '<tr data-chunk="' + c.id + '">' +
        '<td class="mono-sm">#' + c.id + '</td>' +
        '<td class="mono-sm">' + esc(c.path) + '</td>' +
        '<td class="mono-sm">' + c.start + '–' + c.end + '</td>' +
        '<td>' + (ct.defines_total == null ? '—' : ct.defines_total) + '</td>' +
        '<td>' + (ct.externals_total == null ? '—' : ct.externals_total) + '</td>' +
        '<td>' + ((c.units || []).length) + '</td>' +
        '<td>' + (c.cangjie_lines || 0) + '</td>' +
        '<td>' + (c.has_todo_placeholder ? '<span class="tag tag-warn">占位</span>' : '<span class="tag tag-ok">已生成</span>') + '</td>' +
        '</tr>';
    }).join('');
    $('pane').innerHTML = '<table class="grid"><thead><tr>' +
      '<th>ID</th><th>源文件</th><th>行范围</th><th>本块定义</th><th>跨块引用</th><th>单位</th><th>仓颉行</th><th>状态</th>' +
      '</tr></thead><tbody>' + rows + '</tbody></table>' +
      '<p class="sample-blurb">说明：跨块引用按采样展示（每块最多 12 条），表内为该块引用总数。点击任意行可切到“双栏对照”。</p>';
  }

  function symTable(list, cols, totalLabel, total) {
    if (!list || !list.length) return '<p class="empty-hint">（无）</p>';
    var head = '<tr>' + cols.map(function (c) { return '<th>' + esc(c[0]) + '</th>'; }).join('') + '</tr>';
    var rows = list.map(function (it) {
      return '<tr>' + cols.map(function (c) {
        var v = it[c[1]];
        return '<td class="mono-sm">' + esc(v == null ? '—' : v) + '</td>';
      }).join('') + '</tr>';
    }).join('');
    var note = (total != null && total > list.length)
      ? '<p class="sample-blurb">共 ' + total + ' 条，此处展示前 ' + list.length + ' 条。</p>' : '';
    return '<table class="grid"><thead>' + head + '</thead><tbody>' + rows + '</tbody></table>' + note;
  }

  function renderContract() {
    var s = sample();
    var ch = currentChunk(s);
    var ct = ch.contract || {};
    var picker = s.chunks.map(function (c) {
      return '<button class="chunk-btn' + (c.id === ch.id ? ' active' : '') + '" data-chunk="' + c.id + '">#' + c.id + '</button>';
    }).join('');
    $('pane').innerHTML = '' +
      '<div class="split-head"><div class="chunk-picker">' + picker + '</div></div>' +
      '<h4>本块定义（defines，' + (ct.defines_total || 0) + '）</h4>' +
      symTable(ct.defines, [['qualified', 'qualified'], ['kind', 'kind'], ['signature', 'signature']], null, null) +
      '<h4 style="margin-top:18px">跨块引用（externals）</h4>' +
      symTable(ct.externals, [['qualified', 'qualified'], ['kind', 'kind'], ['chunk', 'chunk'], ['signature', 'signature']], 'externals', ct.externals_total) +
      '<h4 style="margin-top:18px">语法单位（units，' + (ch.units || []).length + '）</h4>' +
      symTable(ch.units, [['name', 'name'], ['kind', 'kind'], ['signature', 'signature'], ['start', 'start'], ['end', 'end']], null, null);
  }

  function repairIdx(rep) {
    var n = (rep.files || []).length;
    var i = state.repairFile || 0;
    return (i >= 0 && i < n) ? i : 0;
  }

  function renderRepair() {
    var s = sample();
    var rep = s.repair;
    if (!rep) {
      $('pane').innerHTML = '<p class="empty-hint">该样本没有 repair-1 记录（修复闭环仅存在于带补丁的产物目录）。</p>';
      return;
    }
    var p = rep.patch || {};
    var pct = function (v) { return (v == null) ? '—' : (Number(v) * 100).toFixed(2) + '%'; };
    var fileRows = (p.files || []).map(function (f) {
      return '<tr><td class="mono-sm">' + esc(f.path) + '</td><td>' + pct(f.changed_ratio) + '</td>' +
        '<td>' + (f.major ? '<span class="tag tag-warn">重大</span>' : '<span class="tag tag-ok">非重大</span>') + '</td>' +
        '<td class="mono-sm">' + esc((f.before_sha || '').slice(0, 8)) + ' → ' + esc((f.after_sha || '').slice(0, 8)) + '</td></tr>';
    }).join('');
    var before = (p.diagnostics_before || []).map(function (dg) {
      return '<li>[' + esc(dg.severity) + ' · ' + esc(dg.category) + '] <span class="mono-sm">' +
        esc(dg.file) + ':' + dg.line + ':' + dg.column + '</span> — ' + esc(dg.message) + '</li>';
    }).join('');
    var afterN = (rep.diagnostics_after || []).length;
    var afterList = (rep.diagnostics_after || []).slice(0, 6).map(function (dg) {
      return '<li>[' + esc(dg.severity) + '] ' + esc(dg.file) + ':' + dg.line + ' — ' + esc(dg.message) + '</li>';
    }).join('');

    var picker = (rep.files || []).map(function (f, i) {
      return '<button class="chunk-btn' + (i === repairIdx(rep) ? ' active' : '') + '" data-repair-file="' + i + '">' + esc(f.name) + '</button>';
    }).join('');
    var f0 = (rep.files || [])[repairIdx(rep)] || { name: '', before: '', after: '' };

    $('pane').innerHTML = '' +
      '<div class="list-card"><h4>补丁摘要</h4><ul>' +
      '<li>轮次 round = ' + esc(String(p.round)) + '，status = ' + esc(String(p.status)) + '，approved_by = ' + esc(String(p.approved_by)) + '</li>' +
      '<li>自动应用：' + (p.major ? '否（重大改动需人工批准）' : '是（非重大改动）') + '</li>' +
      '<li>消除的编译错误：' + ((p.diagnostics_before || []).length) + ' 条；修复后剩余诊断 ' + afterN + ' 条（均为 warning）</li>' +
      '</ul></div>' +
      '<h4>改动文件</h4><table class="grid"><thead><tr><th>文件</th><th>改动比例</th><th>级别</th><th>SHA</th></tr></thead><tbody>' + fileRows + '</tbody></table>' +
      '<h4 style="margin-top:18px">被消除的错误（diagnostics_before）</h4><div class="list-card unsupported-item"><ul>' + before + '</ul></div>' +
      '<h4>修复后剩余诊断（diagnostics-after，前 6 条）</h4><div class="list-card"><ul>' + (afterList || '<li>无</li>') + '</ul></div>' +
      '<h4 style="margin-top:18px">修复前后对照</h4>' +
      '<div class="split-head"><div class="chunk-picker">' + picker + '</div></div>' +
      '<div class="split">' +
      '<div class="code-panel"><div class="code-panel-head"><span>修复前 · ' + esc(f0.name) + '</span><span>repair-1/before</span></div>' + codeBlock(f0.before, '无 before 文件') + '</div>' +
      '<div class="code-panel"><div class="code-panel-head"><span>修复后 · ' + esc(f0.name) + '</span><span>repair-1/after</span></div>' + codeBlock(f0.after, '无 after 文件') + '</div>' +
      '</div>' +
      '<p class="sample-blurb">注：修复后仍为 warning，且该样本 <code>TOTAL: 0</code>（测试未运行）。修复闭环证明的是“诊断 → 补丁 → 编译通过”，不等于测试通过。</p>';
  }

  function logBox(title, text, emptyText) {
    if (!text) return '<div class="log-box"><h4>' + esc(title) + '</h4><p class="log-empty">' + esc(emptyText || '无输出') + '</p></div>';
    return '<div class="log-box"><h4>' + esc(title) + '</h4><pre class="log-pre">' + esc(text) + '</pre></div>';
  }

  function renderLogs() {
    var s = sample();
    var cl = s.compile_log || {};
    $('pane').innerHTML = '' +
      logBox('编译 stdout（cjpm build）', cl.stdout, '无 stdout') +
      logBox('编译 stderr', cl.stderr, '无 stderr（无错误）') +
      logBox('测试 stdout', (s.tests || {}).stdout, '该样本未运行测试') +
      '<p class="sample-blurb">日志为原始输出，ANSI 控制符已清洗；换行与顺序保持与产物一致。</p>';
  }

  function renderBoundaries() {
    var s = sample();
    var lim = (s.limitations || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('');
    var uns = (s.unsupported || []).length
      ? s.unsupported.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('')
      : '<li>无</li>';
    var notes = (s.notes || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('');
    $('pane').innerHTML = '' +
      '<div class="list-card"><h4>已知局限（limitations）</h4><ul>' + lim + '</ul></div>' +
      '<div class="list-card unsupported-item"><h4>unsupported 主动标注（' + (s.unsupported || []).length + '）</h4><ul>' + uns + '</ul></div>' +
      '<div class="list-card"><h4>口径提示</h4><ul>' + notes + '</ul></div>' +
      '<div class="list-card"><h4>声明</h4><ul>' +
      '<li>formal_acceptance = ' + esc(String(s.formal_acceptance)) + '</li>' +
      '<li>本页只读回放：不调用模型、不编译、不提交任务。</li>' +
      '<li>未运行不等于通过；本页对 TOTAL: 0 一律显示为“未运行”。</li>' +
      '</ul></div>';
  }

  function renderPane() {
    if (state.tab === 'compare') return renderCompare();
    if (state.tab === 'chunks') return renderChunks();
    if (state.tab === 'contract') return renderContract();
    if (state.tab === 'repair') return renderRepair();
    if (state.tab === 'logs') return renderLogs();
    return renderBoundaries();
  }

  function render() {
    renderTopbar();
    renderSamples();
    renderMetrics();
    renderTabs();
    renderPane();
    $('dataMeta').innerHTML = '生成时间 ' + esc(DATA.generated_at) + '<br>生成器 ' + esc(DATA.generator) +
      '<br>样本 ' + DATA.samples.length + ' 个 · 分块 ' + DATA.samples.reduce(function (a, s) { return a + s.chunks.length; }, 0) + ' 个';
  }

  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-sample],[data-tab],[data-chunk],[data-repair-file]');
    if (!el) return;
    if (el.hasAttribute('data-sample')) {
      state.sampleId = el.getAttribute('data-sample');
      state.chunkId = null;
      state.repairFile = 0;
      render();
      return;
    }
    if (el.hasAttribute('data-repair-file')) {
      state.repairFile = parseInt(el.getAttribute('data-repair-file'), 10) || 0;
      render();
      return;
    }
    if (el.hasAttribute('data-tab')) {
      state.tab = el.getAttribute('data-tab');
      render();
      return;
    }
    var cid = parseInt(el.getAttribute('data-chunk'), 10);
    if (!isNaN(cid)) {
      state.chunkId = cid;
      if (state.tab === 'chunks') state.tab = 'compare';
      render();
    }
  });

  render();
})();
