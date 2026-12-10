const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('api', {
  getTopics: () => ipcRenderer.invoke('topics:get'),
  scan: () => ipcRenderer.invoke('topics:scan'),
  onScanLog: (cb) => ipcRenderer.on('scan:log', (_e, s) => cb(s)),
  startStudio: () => ipcRenderer.invoke('studio:start'),
  ideas: {
    list: () => ipcRenderer.invoke('ideas:list'),
    save: (it) => ipcRenderer.invoke('ideas:save', it),
    remove: (id) => ipcRenderer.invoke('ideas:delete', id),
    exportCsv: () => ipcRenderer.invoke('ideas:export'),
  },
  openExternal: (u) => ipcRenderer.invoke('open:external', u),
  openFolder: (w) => ipcRenderer.invoke('open:folder', w),
  getNiches: () => ipcRenderer.invoke('ngach:get'),
  copy: (t) => ipcRenderer.invoke('clip:write', t),
  log: (m) => ipcRenderer.send('log:ui', String(m)),
});
