import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('fishDesktop', {
  getConfig: () => ipcRenderer.invoke('fish:config'),
  platform: process.platform,
  isElectron: true,
})
