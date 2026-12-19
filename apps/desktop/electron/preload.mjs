import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('fishDesktop', {
  getConfig: () => ipcRenderer.invoke('fish:config'),
  selectDirectory: (options) => ipcRenderer.invoke('fish:select-directory', options || {}),
  selectFiles: (options) => ipcRenderer.invoke('fish:select-files', options || {}),
  openExternal: (url) => ipcRenderer.invoke('fish:open-external', url),
  confirm: (message, options) => ipcRenderer.invoke('fish:confirm', message, options || {}),
  onMenu: (callback) => {
    ipcRenderer.on('fish:menu', (_event, action) => callback(action))
  },
  offMenu: () => ipcRenderer.removeAllListeners('fish:menu'),
  platform: process.platform,
  isElectron: true,
})
