const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('demo', {
  ready: () => ipcRenderer.send('renderer-ready'),
  getStatus: () => ipcRenderer.invoke('get-status'),
  pickDirectory: () => ipcRenderer.invoke('pick-directory'),
  pickFile: () => ipcRenderer.invoke('pick-file'),
  generateCompileCommands: (request) => ipcRenderer.invoke('generate-compile-commands', request),
  listSamples: () => ipcRenderer.invoke('list-samples'),
  loadSample: (id) => ipcRenderer.invoke('load-sample', id),
  runEngine: (request) => ipcRenderer.invoke('run-engine', request),
  exportZip: (dir) => ipcRenderer.invoke('export-zip', dir),
  openOutput: (dir) => ipcRenderer.invoke('open-output', dir),
  onLog: (callback) => {
    ipcRenderer.on('engine-log', (_event, text) => callback(text));
  }
});
