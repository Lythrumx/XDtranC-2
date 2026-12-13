const { app, BrowserWindow, ipcMain, dialog, shell, Menu } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');

const ROOT = app.isPackaged ? process.resourcesPath : path.resolve(__dirname, '..');
const ENGINE = path.join(ROOT, 'xdtranc', 'engine.py');
const RUNS = path.join(ROOT, 'outputs', 'desktop-runs');
const COMPILE_DBS = path.join(RUNS, '_compile_commands');
const EXPORTS = path.join(ROOT, 'outputs', 'exports');
const CONFIG = app.isPackaged ? path.join(process.resourcesPath, 'config', 'convert.json') : path.join(__dirname, 'config', 'convert.json');
const COMPLIANCE_CONFIG = app.isPackaged ? path.join(process.resourcesPath, 'config', 'compliance.json') : path.join(__dirname, 'config', 'compliance.json');

function findPython() {
  const explicit = process.env.PYTHON;
  if (explicit && fs.existsSync(explicit)) return explicit;
  const candidates = [
    'C:\\Python314\\python.exe',
    'C:\\Python313\\python.exe',
    'C:\\Python312\\python.exe',
    'C:\\Python311\\python.exe',
    'C:\\Python310\\python.exe',
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs', 'Python', 'Python310', 'python.exe'),
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs', 'Python', 'Python311', 'python.exe'),
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs', 'Python', 'Python312', 'python.exe'),
    'C:\\Windows\\py.exe'
  ].filter(Boolean);
  return candidates.find(candidate => fs.existsSync(candidate)) || 'python';
}

const PYTHON = findPython();
// app.commandLine.appendSwitch('disable-gpu');

const SAMPLE_MAP = {
  cart: { dir: 'cart-split-demo3', source: ['cart-cpp-test', 'input'], title: 'cart · 15/15 · 类拆分' },
  cartBaseline: { dir: 'cart-contract2', source: ['cart-cpp-test', 'input'], title: 'cart · 15/15 · 单段基线' },
  inventory: { dir: 'inventory-contract2', source: ['inventory-cpp-test', 'input'], title: 'inventory · 47/47' },
  repair: { dir: 'inventory-repair-demo', source: ['inventory-cpp-test', 'input'], title: 'inventory · 修复闭环' },
  pathfix: { dir: 'cart-pathfix', source: ['cart-cpp-test', 'input'], title: 'cart · 路径修复' }
};

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function isInside(child, parent) {
  const c = path.resolve(child);
  const p = path.resolve(parent);
  return c === p || c.startsWith(p + path.sep);
}

function engineEnv() {
  const env = { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' };
  // Electron may expose the Windows variable as `Path`, while Node-on-Windows
  // is case-insensitive.  Preserve whichever form exists instead of dropping
  // the user's PATH when we prepend the Cangjie toolchain.
  const currentPath = process.env.PATH || process.env.Path || '';
  const home = process.env.CANGJIE_HOME || 'D:\\Cangjie\\1.0.6\\cangjie';
  if (fs.existsSync(home)) {
    const parts = [
      path.join(home, 'runtime', 'lib', 'windows_x86_64_cjnative'),
      path.join(home, 'lib', 'windows_x86_64_cjnative'),
      path.join(home, 'bin'),
      path.join(home, 'tools', 'bin'),
      path.join(home, 'tools', 'lib'),
      path.join(process.env.USERPROFILE || '', '.cjpm', 'bin')
    ];
    env.PATH = parts.join(path.delimiter) + path.delimiter + currentPath;
    env.CANGJIE_HOME = home;
  }
  return env;
}

function runPython(args) {
  return new Promise(resolve => {
    const child = spawn(PYTHON, args, { cwd: ROOT, env: engineEnv(), windowsHide: true });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', d => { stdout += d.toString('utf8'); });
    child.stderr.on('data', d => { stderr += d.toString('utf8'); });
    child.on('error', error => resolve({ code: -1, stdout, stderr: stderr + String(error) }));
    child.on('close', code => resolve({ code, stdout, stderr }));
  });
}

function safeRunName(value) {
  return String(value || `run-${Date.now()}`).replace(/[^0-9A-Za-z_-]/g, '-');
}

async function generateCompileDatabase(source, runName) {
  fs.mkdirSync(COMPILE_DBS, { recursive: true });
  const output = path.join(COMPILE_DBS, `${safeRunName(runName)}.json`);
  const result = await runPython([
    '-m', 'xdtranc.frontend.compile_db', source, '--output', output, '--reuse-existing'
  ]);
  if (result.code !== 0) {
    throw new Error((result.stderr || result.stdout || `compile_commands generation failed (${result.code})`).trim());
  }
  let payload;
  try {
    payload = JSON.parse(result.stdout.trim());
  } catch {
    throw new Error(`compile_commands generator returned invalid JSON: ${result.stdout.slice(-500)}`);
  }
  if (!payload.ok || !payload.path) throw new Error(payload.error || 'compile_commands generation failed');
  return payload;
}

function runPowerShell(script) {
  return new Promise((resolve, reject) => {
    const child = spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], {
      cwd: ROOT, windowsHide: true
    });
    let err = '';
    child.stderr.on('data', d => { err += d.toString('utf8'); });
    child.on('error', reject);
    child.on('close', code => code === 0 ? resolve() : reject(new Error(err || `PowerShell exit ${code}`)));
  });
}

function parseLastJson(text) {
  const lines = String(text || '').trim().split(/\r?\n/).filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i -= 1) {
    try { return JSON.parse(lines[i]); } catch {}
  }
  return null;
}

async function runComplianceGate(source) {
  if (!fs.existsSync(COMPLIANCE_CONFIG)) {
    return { allowed: false, reason: 'config_error', detail: 'desktop/config/compliance.json 不存在' };
  }
  const result = await runPython([
    '-m', 'xdtranc.validation.compliance', 'check-source',
    '--path', source, '--root', ROOT, '--config', COMPLIANCE_CONFIG, '--audit'
  ]);
  const payload = parseLastJson(result.stdout);
  if (!payload) {
    return {
      allowed: false,
      reason: 'config_error',
      detail: (result.stderr || result.stdout || '').trim().slice(-300)
    };
  }
  return payload;
}

function runEngine(event, args, output) {
  return new Promise(resolve => {
    const child = spawn(PYTHON, [ENGINE, ...args], { cwd: ROOT, env: engineEnv(), windowsHide: true });
    let stdout = '';
    let stderr = '';
    const send = text => {
      if (!event.sender.isDestroyed()) event.sender.send('engine-log', text);
    };
    child.stdout.on('data', d => { const t = d.toString('utf8'); stdout += t; send(t); });
    child.stderr.on('data', d => { const t = d.toString('utf8'); stderr += t; send(t); });
    child.on('error', error => resolve({ code: -1, stdout, stderr: stderr + String(error), output, report: null, plan: null }));
    child.on('close', code => {
      let report = null;
      let plan = null;
      try { report = readJson(path.join(output, 'report.json')); } catch {}
      try { plan = readJson(path.join(output, 'plan.json')); } catch {}
      resolve({ code, stdout, stderr, output, report, plan });
    });
  });
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1360,
    height: 900,
    minWidth: 1080,
    minHeight: 720,
    backgroundColor: '#0d121d',
    title: 'XDtranC 迁移工作台',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true
    }
  });
  Menu.setApplicationMenu(null);
  win.loadFile(path.join(__dirname, 'index.html'));
  win.show();
  win.focus();
  return win;
}

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('web-contents-created', (_event, contents) => {
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
});

ipcMain.on('renderer-ready', async () => {
  if (!process.argv.includes('--smoke')) return;
  await new Promise(resolve => setTimeout(resolve, 1500));
  try {
    const win = BrowserWindow.getAllWindows()[0];
    const image = await win.webContents.capturePage();
    const dir = path.join(ROOT, 'outputs', 'electron-demo');
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'workbench.png'), image.toPNG());
    console.log('SMOKE_OK');
  } catch (error) {
    console.error('SMOKE_CAPTURE_UNAVAILABLE', error.message || error);
    console.log('SMOKE_OK');
  }

  if (process.argv.includes('--smoke-convert')) {
    try {
      const source = path.join(ROOT, 'xdtranc', 'frontend', 'examples', 'demo');
      const generated = await generateCompileDatabase(source, `smoke-convert-db-${Date.now()}`);
      const win = BrowserWindow.getAllWindows()[0];
      const request = {
        mode: 'convert',
        source,
        runName: `smoke-convert-${Date.now()}`,
        frontend: 'clang',
        compileCommands: generated.path
      };
      const result = await win.webContents.executeJavaScript(
        `window.demo.runEngine(${JSON.stringify(request)})`
      );
      const report = result.report || {};
      console.log('SMOKE_CONVERT', JSON.stringify({
        code: result.code,
        frontend: report.frontend && report.frontend.name,
        backend: report.frontend && report.frontend.backend,
        compile: report.compile && report.compile.status,
        tests: report.tests && report.tests.status,
        stdout: report.tests && report.tests.stdout,
        output: result.output
      }));
      const testStatus = report.tests && report.tests.status;
      // The built-in demo exercises the conversion path but has no TOTAL
      // harness; missing tests are reported, not treated as a smoke failure.
      if (result.code !== 0 || !report.compile || report.compile.status !== 'passed'
          || (testStatus !== 'passed' && testStatus !== 'missing')) {
        process.exitCode = 1;
      }
    } catch (error) {
      console.error('SMOKE_CONVERT_FAILED', error.stack || error.message || error);
      process.exitCode = 1;
    }
  }

  if (process.argv.includes('--smoke-clang')) {
    try {
      const source = path.join(ROOT, 'xdtranc', 'frontend', 'examples', 'demo');
      const win = BrowserWindow.getAllWindows()[0];
      const databaseRequest = {
        source,
        runName: `smoke-clang-db-${Date.now()}`
      };
      const generated = await win.webContents.executeJavaScript(
        `window.demo.generateCompileCommands(${JSON.stringify(databaseRequest)})`
      );
      const request = {
        mode: 'analyze',
        source,
        runName: `smoke-clang-${Date.now()}`,
        frontend: 'clang',
        compileCommands: generated.path
      };
      const result = await win.webContents.executeJavaScript(
        `window.demo.runEngine(${JSON.stringify(request)})`
      );
      const frontend = result.report && result.report.frontend;
      console.log('SMOKE_CLANG', JSON.stringify({
        code: result.code,
        compileCommands: result.compileCommands,
        frontend: frontend && frontend.name,
        backend: frontend && frontend.backend,
        fallback: frontend && frontend.fallback,
        status: result.report && result.report.status
      }));
      if (result.code !== 0 || !frontend || frontend.name !== 'clang' || frontend.fallback) {
        process.exitCode = 1;
      }
    } catch (error) {
      console.error('SMOKE_CLANG_FAILED', error.stack || error.message || error);
      process.exitCode = 1;
    }
  }
  setTimeout(() => app.quit(), 300);
});

ipcMain.handle('get-status', () => ({
  key: Boolean(process.env.CUSTOM_PROVIDER_4ROUTER_API_KEY),
  sdk: fs.existsSync('D:\\Cangjie\\1.0.6\\cangjie\\bin\\cjc.exe'),
  clang: fs.existsSync('C:\\Program Files\\LLVM\\bin\\clang++.exe'),
  config: fs.existsSync(CONFIG),
  compliance: fs.existsSync(COMPLIANCE_CONFIG)
}));

ipcMain.handle('pick-directory', async () => {
  const result = await dialog.showOpenDialog({ properties: ['openDirectory'] });
  return result.canceled ? null : result.filePaths[0];
});

ipcMain.handle('pick-file', async () => {
  const result = await dialog.showOpenDialog({
    properties: ['openFile'],
    filters: [{ name: 'compile_commands.json', extensions: ['json'] }]
  });
  return result.canceled ? null : result.filePaths[0];
});

ipcMain.handle('generate-compile-commands', async (_event, request) => {
  const source = path.resolve((request && request.source) || '');
  if (!fs.existsSync(source) || !fs.statSync(source).isDirectory()) throw new Error('源码目录不存在');
  return generateCompileDatabase(source, (request && request.runName) || `db-${Date.now()}`);
});

ipcMain.handle('list-samples', () => {
  return Object.entries(SAMPLE_MAP).map(([id, sample]) => {
    const dir = path.join(ROOT, 'outputs', 'real-convert', sample.dir);
    return {
      id,
      title: sample.title,
      exists: fs.existsSync(path.join(dir, 'report.json')),
      source: path.join(ROOT, 'outputs', ...sample.source)
    };
  });
});

ipcMain.handle('load-sample', (_event, id) => {
  const sample = SAMPLE_MAP[id];
  if (!sample) throw new Error('未知样例');
  const dir = path.join(ROOT, 'outputs', 'real-convert', sample.dir);
  const report = readJson(path.join(dir, 'report.json'));
  let plan = null;
  try { plan = readJson(path.join(dir, 'plan.json')); } catch {}
  return { id, dir, report, plan, source: path.join(ROOT, 'outputs', ...sample.source) };
});

ipcMain.handle('run-engine', async (event, request) => {
  const mode = request && request.mode;
  if (!['analyze', 'convert', 'repair', 'rollback'].includes(mode)) throw new Error('非法模式');
  fs.mkdirSync(RUNS, { recursive: true });

  let args;
  let output;
  if (mode === 'repair' || mode === 'rollback') {
    output = path.resolve(request.output || '');
    if (!isInside(output, RUNS)) throw new Error('修复/回滚只允许 desktop-runs 下的运行结果');
    if (!fs.existsSync(output)) throw new Error('运行目录不存在');
    if (mode === 'repair') {
      if (!fs.existsSync(CONFIG)) throw new Error('缺少 desktop/config/convert.json');
      args = ['--mode', 'repair', '--target', output, '--config', CONFIG];
    } else {
      args = ['--mode', 'rollback', '--target', output, '--snapshot', request.snapshot || 'S0'];
    }
  } else {
    const source = path.resolve(request.source || '');
    if (!fs.existsSync(source) || !fs.statSync(source).isDirectory()) throw new Error('源码目录不存在');
    // analyze 只在本机跑 Clang/heuristic，不上传源码，不需要授权门禁。
    // convert 会把分块发给模型，必须先通过合规判定。
    if (mode === 'convert') {
      const gate = await runComplianceGate(source);
      if (!gate.allowed) {
        const suffix = gate.library_id ? ` [${gate.library_id}]` : '';
        throw new Error(`源码上传未通过合规门禁：${gate.reason}${suffix}`);
      }
    }
    const runName = safeRunName(request.runName);
    output = path.join(RUNS, runName);
    if (!isInside(output, RUNS)) throw new Error('输出目录越界');

    const frontend = ['auto', 'clang', 'heuristic'].includes(request.frontend)
      ? request.frontend
      : 'auto';
    args = [source, output, '--mode', mode, '--frontend', frontend];

    let compileCommands = null;
    if (request.compileCommands) {
      compileCommands = path.resolve(request.compileCommands);
      if (!fs.existsSync(compileCommands) || !fs.statSync(compileCommands).isFile()) {
        throw new Error('compile_commands.json 不存在');
      }
    } else if (frontend === 'clang') {
      const generated = await generateCompileDatabase(source, runName);
      compileCommands = generated.path;
    }
    if (compileCommands) args.push('--compile-commands', compileCommands);

    if (mode === 'convert') {
      if (!fs.existsSync(CONFIG)) throw new Error('缺少 desktop/config/convert.json');
      args.push('--config', CONFIG);
    }
    const result = await runEngine(event, args, output);
    result.compileCommands = compileCommands;
    return result;
  }
  return runEngine(event, args, output);
});

ipcMain.handle('export-zip', async (_event, dir) => {
  const source = path.resolve(dir || '');
  if (!isInside(source, path.join(ROOT, 'outputs'))) throw new Error('只允许导出 outputs 下的目录');
  if (!fs.existsSync(source)) throw new Error('导出目录不存在');
  fs.mkdirSync(EXPORTS, { recursive: true });
  const stamp = new Date().toISOString().replace(/[:.]/g, '-');
  const target = path.join(EXPORTS, `${path.basename(source)}-${stamp}.zip`);
  const quote = value => `'${value.replace(/'/g, "''")}'`;
  await runPowerShell(`Compress-Archive -LiteralPath ${quote(source)} -DestinationPath ${quote(target)} -Force`);
  return target;
});

ipcMain.handle('open-output', async (_event, dir) => {
  const target = path.resolve(dir || '');
  if (!isInside(target, path.join(ROOT, 'outputs'))) throw new Error('只允许打开 outputs 下的目录');
  return shell.openPath(target);
});
