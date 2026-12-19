import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('fishDesktop', {
  getConfig: () => ipcRenderer.invoke('fish:config'),
  selectDirectory: (options) => ipcRenderer.invoke('fish:select-directory', options || {}),
  selectFiles: (options) => ipcRenderer.invoke('fish:select-files', options || {}),
  openExternal: (url) => ipcRenderer.invoke('fish:open-external', url),
  platform: process.platform,
  isElectron: true,
})
