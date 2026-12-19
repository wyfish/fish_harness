import { app, BrowserWindow, ipcMain, Menu, shell } from 'electron'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolvePython, startBackend as spawnBackend } from './backend.mjs'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const APP_ROOT = path.resolve(__dirname, '..')
const REPO_ROOT = path.resolve(APP_ROOT, '..', '..')
const IS_SMOKE = process.argv.includes('--smoke')
const WINDOW_MIN_WIDTH = 400
const WINDOW_MIN_HEIGHT = 620
// Backend protocol: main generates/forwards FISH_CONSOLE_TOKEN and parses
// FISH_CONSOLE_PORT=<port> from stdout (see backend.mjs).
let backend = null
let mainWindow = null

function fishHome() {
  return process.env.FISH_HARNESS_HOME || path.join(os.homedir(), '.fish_harness')
}

function backendCwd() {
  return process.env.FISH_DESKTOP_CWD || (fs.existsSync(path.join(REPO_ROOT, 'src')) ? REPO_ROOT : APP_ROOT)
}

async function startBackend(overrides = {}) {
  if (backend && !overrides.force) return backend
  backend = await spawnBackend({
    resourcesPath: app.isPackaged ? process.resourcesPath : '',
    repoRoot: REPO_ROOT,
    home: fishHome(),
    cwd: backendCwd(),
    env: process.env,
    platform: process.platform,
    python: resolvePython({
      resourcesPath: app.isPackaged ? process.resourcesPath : '',
      env: process.env,
      platform: process.platform,
    }),
    ...overrides,
  })
  return backend
}

function registerConfigHandler(info) {
  ipcMain.removeHandler('fish:config')
  ipcMain.handle('fish:config', () => ({
    baseUrl: info.baseUrl,
    token: info.token,
    platform: process.platform,
    version: app.getVersion(),
    home: info.home,
    python: info.python,
  }))
}

function buildMenu() {
  const template = [
    ...(process.platform === 'darwin' ? [{ role: 'appMenu' }] : []),
    { role: 'fileMenu' },
    { role: 'editMenu' },
    {
      label: '视图',
      submenu: [
        { role: 'reload' },
        { role: 'forceReload' },
        { role: 'toggleDevTools' },
        { type: 'separator' },
        { role: 'resetZoom' },
        { role: 'zoomIn' },
        { role: 'zoomOut' },
        { type: 'separator' },
        { role: 'togglefullscreen' },
      ],
    },
    { role: 'windowMenu' },
  ]
  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: WINDOW_MIN_WIDTH,
    minHeight: WINDOW_MIN_HEIGHT,
    title: 'Fish Harness',
    backgroundColor: '#0f172a',
    show: !IS_SMOKE,
    webPreferences: {
      preload: path.join(__dirname, 'preload.mjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      webSecurity: true,
    },
  })
  const devServer = process.env.FISH_DESKTOP_DEV_SERVER
  if (devServer) {
    mainWindow.loadURL(devServer)
  } else {
    mainWindow.loadURL(pathToFileURL(path.join(APP_ROOT, 'dist', 'index.html')).href)
  }
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://') || url.startsWith('http://')) shell.openExternal(url)
    return { action: 'deny' }
  })
  mainWindow.webContents.on('will-navigate', (event, url) => {
    const allowed = devServer ? url.startsWith(devServer) : url.startsWith('file:')
    if (!allowed) {
      event.preventDefault()
      if (url.startsWith('https://') || url.startsWith('http://')) shell.openExternal(url)
    }
  })
  return mainWindow
}

async function waitForRenderer(win, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    try {
      const ready = await win.webContents.executeJavaScript('window.__FISH_READY__ === true')
      if (ready) return true
    } catch {
      // renderer still loading
    }
    await new Promise((resolve) => setTimeout(resolve, 250))
  }
  return false
}

async function runSmoke() {
  let code = 1
  try {
    const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'fish-electron-smoke-'))
    const smokeHome = path.join(tempRoot, 'home')
    const smokeWork = path.join(tempRoot, 'work')
    fs.mkdirSync(smokeHome, { recursive: true })
    fs.mkdirSync(smokeWork, { recursive: true })
    const info = await startBackend({
      home: smokeHome,
      cwd: smokeWork,
      env: { ...process.env, FISH_HARNESS_HOME: smokeHome },
      provider: 'echo',
    })
    registerConfigHandler(info)
    const headers = { 'X-Fish-Token': info.token }
    const overviewResp = await fetch(`${info.baseUrl}/overview`, { headers })
    if (!overviewResp.ok) throw new Error(`overview HTTP ${overviewResp.status}`)
    const overview = await overviewResp.json()
    const win = createWindow()
    const loaded = await waitForRenderer(win)
    win.setSize(400, 620)
    await new Promise((resolve) => setTimeout(resolve, 700))
    const narrow = await win.webContents.executeJavaScript(`(() => {
      const el = (s) => document.querySelector(s)
      const style = (node) => node ? getComputedStyle(node) : null
      const sidebar = el('.sidebar')
      const sessions = el('.chat-sessions')
      const chatPage = el('.chat-page')
      const chatMain = el('.chat-main')
      const composer = el('.composer')
      const reveal = el('.sidebar-reveal')
      return {
        width: window.innerWidth,
        height: window.innerHeight,
        sidebarHidden: !sidebar || style(sidebar).visibility === 'hidden',
        chatSessionsHidden: !sessions || style(sessions).display === 'none',
        chatPageVisible: Boolean(chatPage && style(chatPage).display !== 'none'),
        composerVisible: Boolean(composer && composer.getBoundingClientRect().width > 200),
        revealVisible: Boolean(reveal && style(reveal).display !== 'none'),
        chatMinWidth: chatMain ? Math.round(chatMain.getBoundingClientRect().width) : 0,
      }
    })()`)
    if (!narrow.sidebarHidden || !narrow.chatSessionsHidden || !narrow.chatPageVisible
        || !narrow.composerVisible || narrow.chatMinWidth < 300) {
      throw new Error('narrow layout check failed: ' + JSON.stringify(narrow))
    }
    const chatResp = await fetch(`${info.baseUrl}/chat`, {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: 'Electron smoke', provider: 'echo', model: 'echo' }),
    })
    if (!chatResp.ok) throw new Error(`chat HTTP ${chatResp.status}`)
    const chat = await chatResp.json()
    const result = {
      ok: Boolean(loaded && overview && chat.reply),
      renderer_ready: loaded,
      version: overview.version,
      provider: overview.provider,
      chat: chat.reply,
      platform: process.platform,
      baseUrl: info.baseUrl,
      narrow,
    }
    if (result.ok) {
      console.log('ELECTRON_SMOKE_OK ' + JSON.stringify(result))
      code = 0
    } else {
      console.error('ELECTRON_SMOKE_FAIL ' + JSON.stringify(result))
    }
  } catch (error) {
    console.error('ELECTRON_SMOKE_FAIL ' + String(error && error.stack || error))
  } finally {
    if (backend) {
      try { backend.stop() } catch { /* ignore */ }
    }
    app.exit(code)
  }
  return code
}

const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      mainWindow.show()
      mainWindow.focus()
    }
  })
  app.whenReady().then(async () => {
    if (IS_SMOKE) {
      await runSmoke()
      return
    }
    try {
      const info = await startBackend()
      registerConfigHandler(info)
      buildMenu()
      createWindow()
    } catch (error) {
      const win = new BrowserWindow({ width: 900, height: 600, webPreferences: { contextIsolation: true } })
      win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(
        `<html><body style="font-family:system-ui;padding:32px;background:#0f172a;color:#e2e8f0">
        <h2>Fish Harness 后端启动失败</h2><pre>${String(error && error.message || error)}</pre>
        <p>请检查 Python 3.11 是否可用，或设置 FISH_PYTHON。</p></body></html>`))
    }
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow()
    })
  })
  app.on('window-all-closed', () => {
    if (backend) {
      try { backend.stop() } catch { /* ignore */ }
    }
    if (process.platform !== 'darwin') app.quit()
  })
  app.on('before-quit', () => {
    if (backend) {
      try { backend.stop() } catch { /* ignore */ }
    }
  })
}
