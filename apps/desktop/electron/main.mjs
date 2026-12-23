import { app, BrowserWindow, dialog, ipcMain, Menu, nativeTheme, shell } from 'electron'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolvePython, startBackend as spawnBackend } from './backend.mjs'

app.setName('Fish Harness')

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

function windowStatePath() {
  return path.join(app.getPath('userData'), 'window-state.json')
}

function loadWindowState() {
  if (IS_SMOKE) return {}
  try {
    const raw = JSON.parse(fs.readFileSync(windowStatePath(), 'utf8'))
    const state = {}
    if (Number.isFinite(raw.width) && raw.width >= WINDOW_MIN_WIDTH) state.width = Math.round(raw.width)
    if (Number.isFinite(raw.height) && raw.height >= WINDOW_MIN_HEIGHT) state.height = Math.round(raw.height)
    if (Number.isFinite(raw.x)) state.x = Math.round(raw.x)
    if (Number.isFinite(raw.y)) state.y = Math.round(raw.y)
    if (raw.maximized === true) state.maximized = true
    return state
  } catch {
    return {}
  }
}

function saveWindowState() {
  if (IS_SMOKE || !mainWindow || mainWindow.isDestroyed()) return
  try {
    const bounds = mainWindow.getBounds()
    fs.mkdirSync(path.dirname(windowStatePath()), { recursive: true })
    fs.writeFileSync(windowStatePath(), JSON.stringify({ ...bounds, maximized: mainWindow.isMaximized() }))
  } catch {
    // Window geometry persistence is best-effort.
  }
}

function registerDialogHandlers() {
  ipcMain.removeHandler('fish:select-directory')
  ipcMain.handle('fish:select-directory', async (_event, options = {}) => {
    const result = await dialog.showOpenDialog(mainWindow || undefined, {
      title: options.title || '选择目录',
      defaultPath: options.defaultPath || undefined,
      properties: ['openDirectory', 'createDirectory'],
    })
    return result.canceled ? null : (result.filePaths[0] || null)
  })
  ipcMain.removeHandler('fish:select-files')
  ipcMain.handle('fish:select-files', async (_event, options = {}) => {
    const result = await dialog.showOpenDialog(mainWindow || undefined, {
      title: options.title || '选择文件',
      properties: options.multiple === false ? ['openFile'] : ['openFile', 'multiSelections'],
      filters: Array.isArray(options.filters) ? options.filters : undefined,
    })
    return result.canceled ? [] : result.filePaths
  })
  ipcMain.removeHandler('fish:confirm')
  ipcMain.handle('fish:confirm', async (_event, message, options = {}) => {
    const confirmLabel = typeof options?.confirmLabel === 'string' && options.confirmLabel.trim() ? options.confirmLabel.trim() : '确定'
    const detail = typeof options?.detail === 'string' ? options.detail : undefined
    const result = await dialog.showMessageBox(mainWindow || undefined, {
      type: 'warning',
      buttons: ['取消', confirmLabel],
      defaultId: 0,
      cancelId: 0,
      noLink: true,
      message: String(message || ''),
      detail,
    })
    return result.response === 1
  })
  ipcMain.removeHandler('fish:open-external')
  ipcMain.handle('fish:open-external', async (_event, url) => {
    if (typeof url !== 'string' || !/^https?:\/\//i.test(url)) return false
    await shell.openExternal(url)
    return true
  })
}

function sendMenu(action) {
  if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('fish:menu', action)
}

function buildMenu() {
  const isMac = process.platform === 'darwin'
  const template = [
    ...(isMac ? [{
      label: app.name,
      submenu: [
        { role: 'about' },
        { type: 'separator' },
        { label: '设置…', accelerator: 'CmdOrCtrl+,', click: () => sendMenu('settings') },
        { type: 'separator' },
        { role: 'services' },
        { type: 'separator' },
        { role: 'hide' },
        { role: 'hideOthers' },
        { role: 'unhide' },
        { type: 'separator' },
        { role: 'quit' },
      ],
    }] : []),
    {
      label: '文件',
      submenu: [
        { label: '新建对话', accelerator: 'CmdOrCtrl+N', click: () => sendMenu('new-chat') },
        { label: '新建窗口', accelerator: 'CmdOrCtrl+Shift+N', click: () => createWindow() },
        { type: 'separator' },
        isMac ? { role: 'close' } : { role: 'quit' },
      ],
    },
    { role: 'editMenu' },
    {
      label: '视图',
      submenu: [
        { label: '显示/隐藏侧栏', accelerator: 'CmdOrCtrl+B', click: () => sendMenu('toggle-sidebar') },
        { type: 'separator' },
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
    {
      role: 'help',
      submenu: [
        { label: '关于 Fish Harness', click: () => app.showAboutPanel() },
        { label: '诊断与设置…', click: () => sendMenu('settings') },
      ],
    },
  ]
  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

function createWindow(initialPage = '') {
  const state = loadWindowState()
  mainWindow = new BrowserWindow({
    width: state.width || 1400,
    height: state.height || 900,
    ...(Number.isFinite(state.x) ? { x: state.x } : {}),
    ...(Number.isFinite(state.y) ? { y: state.y } : {}),
    minWidth: WINDOW_MIN_WIDTH,
    minHeight: WINDOW_MIN_HEIGHT,
    title: 'Fish Harness',
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#151517' : '#f9fafb',
    show: !IS_SMOKE,
    ...(process.platform === 'darwin' ? { titleBarStyle: 'hiddenInset', trafficLightPosition: { x: 16, y: 16 } } : {}),
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
    },
  })
  if (state.maximized) mainWindow.maximize()
  mainWindow.on('resize', saveWindowState)
  mainWindow.on('move', saveWindowState)
  mainWindow.on('close', saveWindowState)
  const devServer = process.env.FISH_DESKTOP_DEV_SERVER
  if (devServer) {
    mainWindow.loadURL(devServer)
  } else {
    const target = pathToFileURL(path.join(APP_ROOT, 'dist', 'index.html')).href + (initialPage ? `?page=${initialPage}` : '')
    mainWindow.loadURL(target)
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


async function a11yAudit(win) {
  return win.webContents.executeJavaScript(`(() => {
    const visible = (el) => {
      const style = getComputedStyle(el)
      const rect = el.getBoundingClientRect()
      return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0
    }
    const accessibleName = (el) => {
      if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim()
      const labelledby = el.getAttribute('aria-labelledby')
      if (labelledby) {
        const text = labelledby.split(/\\s+/).map((id) => document.getElementById(id)?.textContent || '').join(' ').trim()
        if (text) return text
      }
      if (el.labels && el.labels.length) {
        const text = Array.from(el.labels).map((label) => label.textContent || '').join(' ').trim()
        if (text) return text
      }
      if (el.getAttribute('title')) return el.getAttribute('title').trim()
      const text = (el.innerText || el.textContent || '').trim()
      if (text) return text
      const imageAlt = el.querySelector('img[alt]')?.getAttribute('alt')?.trim()
      return imageAlt || ''
    }
    const buttons = Array.from(document.querySelectorAll('button, [role="button"], a[href]')).filter(visible)
    const unnamedButtons = buttons.filter((el) => !accessibleName(el)).map((el) => el.outerHTML.slice(0, 140))
    const fields = Array.from(document.querySelectorAll('input:not([type="hidden"]), select, textarea')).filter(visible)
    const unlabeledInputs = fields.filter((el) => !accessibleName(el)).map((el) => el.outerHTML.slice(0, 140))
    const tabs = Array.from(document.querySelectorAll('[role="tab"]')).filter(visible)
    const tabWithoutState = tabs.filter((el) => !el.hasAttribute('aria-selected')).map((el) => el.outerHTML.slice(0, 140))
    const dialogs = Array.from(document.querySelectorAll('[role="dialog"]')).filter(visible)
    const dialogWithoutModal = dialogs.filter((el) => el.getAttribute('aria-modal') !== 'true').map((el) => el.outerHTML.slice(0, 140))
    const images = Array.from(document.querySelectorAll('img')).filter(visible)
    const imagesWithoutAlt = images.filter((el) => !el.hasAttribute('alt')).map((el) => el.outerHTML.slice(0, 140))
    const positiveTabindex = Array.from(document.querySelectorAll('[tabindex]')).filter((el) => Number(el.getAttribute('tabindex')) > 0).length
    const issueCount = unnamedButtons.length + unlabeledInputs.length + tabWithoutState.length + dialogWithoutModal.length + imagesWithoutAlt.length + positiveTabindex
    return { buttons: buttons.length, fields: fields.length, tabs: tabs.length, dialogs: dialogs.length, images: images.length,
      unnamedButtons, unlabeledInputs, tabWithoutState, dialogWithoutModal, imagesWithoutAlt, positiveTabindex, issueCount }
  })()`)
}


async function seedSmokeData(info, headers, smokeWork) {
  const post = async (route, body) => {
    const response = await fetch(`${info.baseUrl}${route}`, {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!response.ok) throw new Error(`seed ${route} HTTP ${response.status}`)
    return response.json()
  }
  const workspace = await post('/workspaces', { name: 'Smoke Workspace', path: smokeWork, description: 'smoke fixture' })
  await post('/sessions', { title: 'Smoke Session One', workspace_id: workspace.id })
  await post('/sessions', { title: 'Smoke Session Two', workspace_id: workspace.id })
  const icon = path.join(APP_ROOT, 'build', 'icon.png')
  if (fs.existsSync(icon)) fs.copyFileSync(icon, path.join(smokeWork, 'smoke.png'))
  return workspace
}

async function checkSidebarLayout(win) {
  const layout = await win.webContents.executeJavaScript(`(() => {
    const rect = (selector) => {
      const node = document.querySelector(selector)
      if (!node) return null
      const r = node.getBoundingClientRect()
      const st = getComputedStyle(node)
      return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height,
        visible: st.display !== 'none' && st.visibility !== 'hidden' && r.width > 0 && r.height > 0 }
    }
    const foot = rect('.sidebar-foot')
    const list = rect('.workspace-list')
    const browser = rect('.workspace-browser')
    const footerOverlap = Boolean(foot && list && list.bottom > foot.top + 1)
    const footerVisible = Boolean(foot && foot.visible && foot.bottom <= window.innerHeight + 1)
    return { foot, list, browser, footerOverlap, footerVisible }
  })()`)
  if (!layout.footerVisible || layout.footerOverlap) {
    throw new Error('sidebar footer overlap: ' + JSON.stringify(layout))
  }
  return layout
}

async function checkWorkspaceMenu(win) {
  await win.webContents.executeJavaScript(`(() => {
    const row = document.querySelector('.workspace-row')
    if (row) {
      row.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }))
      row.dispatchEvent(new MouseEvent('mouseenter', { bubbles: false }))
    }
  })()`)
  await new Promise((resolve) => setTimeout(resolve, 750))
  const hoverText = await win.webContents.executeJavaScript(`(() => {
    const card = document.querySelector('.sidebar-hovercard')
    return card ? (card.textContent || '').trim() : ''
  })()`)
  await win.webContents.executeJavaScript(`(() => {
    const row = document.querySelector('.workspace-row')
    if (row) row.dispatchEvent(new MouseEvent('mouseout', { bubbles: true }))
  })()`)
  if (!hoverText) throw new Error('workspace hover card missing')
  await win.webContents.executeJavaScript(`(() => {
    const button = document.querySelector('.workspace-session-menu')
    if (button) button.click()
  })()`)
  await new Promise((resolve) => setTimeout(resolve, 150))
  const items = await win.webContents.executeJavaScript(`(() => {
    const pop = document.querySelector('.sidebar-popover')
    return pop ? Array.from(pop.querySelectorAll('[role="menuitem"]')).map((node) => (node.textContent || '').trim()) : []
  })()`)
  await win.webContents.executeJavaScript(`(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })()`)
  await new Promise((resolve) => setTimeout(resolve, 120))
  const popoverClosed = await win.webContents.executeJavaScript(`!document.querySelector('.sidebar-popover')`)
  if (!items.includes('删除会话')) throw new Error('sidebar session menu missing delete: ' + JSON.stringify(items))
  if (!popoverClosed) throw new Error('sidebar popover did not close on Escape')
  return { items, popoverClosed, hoverText }
}

async function checkLibraryLayout(win) {
  for (let attempt = 0; attempt < 10; attempt += 1) {
    const loaded = await win.webContents.executeJavaScript(`document.querySelectorAll('.library-item.image-card .library-thumb img').length`)
    if (loaded > 0) break
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
  const result = await win.webContents.executeJavaScript(`(() => {
    const cards = Array.from(document.querySelectorAll('.library-item.image-card'))
    const issues = []
    const rects = []
    for (const card of cards) {
      const cr = card.getBoundingClientRect()
      rects.push(cr)
      const thumb = card.querySelector('.library-thumb')
      const name = card.querySelector('.library-name')
      const meta = card.querySelector('.library-meta')
      if (!thumb || !name || !meta) { issues.push('missing card parts'); continue }
      const tr = thumb.getBoundingClientRect()
      const nr = name.getBoundingClientRect()
      const mr = meta.getBoundingClientRect()
      if (tr.bottom > nr.top + 0.5) issues.push('thumbnail overlaps name: ' + name.textContent)
      if (nr.bottom > mr.top + 0.5) issues.push('name overlaps meta: ' + name.textContent)
      if (mr.bottom > cr.bottom + 0.5 || mr.right > cr.right + 0.5) issues.push('meta outside card: ' + name.textContent)
      if (cr.height < tr.height + 4) issues.push('card collapsed: ' + name.textContent)
    }
    for (let i = 0; i < rects.length; i += 1) {
      for (let j = i + 1; j < rects.length; j += 1) {
        const a = rects[i]
        const b = rects[j]
        if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) issues.push('cards overlap')
      }
    }
    const thumbsLoaded = cards.filter((card) => card.querySelector('.library-thumb img')).length
    return { cards: cards.length, thumbsLoaded, issues }
  })()`)
  if (!result.cards) throw new Error('library card overlap: no cards rendered')
  if (result.issues.length) throw new Error('library card overlap: ' + JSON.stringify(result))
  return result
}

async function checkSettingsContext(win) {
  await win.webContents.executeJavaScript(`(() => {
    const tab = document.querySelector('#settings-tab-context')
    if (tab) tab.click()
  })()`)
  let state = null
  for (let attempt = 0; attempt < 16; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 250))
    state = await win.webContents.executeJavaScript(`(() => {
      const tab = document.querySelector('#settings-tab-context')
      const panel = document.querySelector('#settings-tabpanel')
      const text = panel ? (panel.textContent || '') : ''
      const select = document.querySelector('#context-session')
      const alertNode = panel ? panel.querySelector('[role="alert"]') : null
      return {
        tabActive: tab ? tab.getAttribute('aria-selected') : null,
        hasSessionSelect: Boolean(select),
        sessionValue: select ? select.value : '',
        hasMetrics: text.includes('上下文指标'),
        hasTimeline: text.includes('压缩时间线'),
        hasCheckpoints: text.includes('检查点与恢复'),
        hasReport: text.includes('上下文报告'),
        alert: alertNode ? (alertNode.textContent || '').trim() : '',
      }
    })()`)
    if (state.tabActive === 'true' && state.hasSessionSelect && state.hasMetrics
        && state.hasTimeline && state.hasCheckpoints && !state.alert) break
  }
  if (!state || state.tabActive !== 'true' || !state.hasSessionSelect || !state.hasMetrics
      || !state.hasTimeline || !state.hasCheckpoints || !state.hasReport || state.alert) {
    throw new Error('settings context tab check failed: ' + JSON.stringify(state))
  }
  const audit = await a11yAudit(win)
  if (audit.issueCount > 0) {
    throw new Error('settings context tab a11y issues: ' + JSON.stringify(audit))
  }
  return { ...state, a11y_issues: audit.issueCount }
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
    registerDialogHandlers()
    const headers = { 'X-Fish-Token': info.token }
    const overviewResp = await fetch(`${info.baseUrl}/overview`, { headers })
    if (!overviewResp.ok) throw new Error(`overview HTTP ${overviewResp.status}`)
    const overview = await overviewResp.json()
    await seedSmokeData(info, headers, smokeWork)
    const win = createWindow('chat')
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
    win.setSize(1400, 900)
    await new Promise((resolve) => setTimeout(resolve, 500))
    if (process.env.FISH_ELECTRON_SCREENSHOT) {
      const image = await win.webContents.capturePage()
      fs.writeFileSync(process.env.FISH_ELECTRON_SCREENSHOT, image.toPNG())
    }
    await win.webContents.executeJavaScript(`(() => {
      const button = Array.from(document.querySelectorAll('button')).find((node) => (node.textContent || '').includes('显示右侧栏'))
      if (button) button.click()
    })()`)
    await new Promise((resolve) => setTimeout(resolve, 350))
    const parity = await win.webContents.executeJavaScript(`(() => {
      const texts = (selector) => Array.from(document.querySelectorAll(selector)).map((node) => (node.textContent || '').trim())
      const nav = texts('.primary-nav .nav-item')
      const rightTabs = texts('.right-tabs .tab')
      const sidebar = document.querySelector('.sidebar')
      const workspaceBrowser = document.querySelector('.workspace-browser')
      const navNode = document.querySelector('.primary-nav')
      const navBottom = navNode ? navNode.getBoundingClientRect().bottom : 0
      const workspaceTop = workspaceBrowser ? workspaceBrowser.getBoundingClientRect().top : 0
      const workspaceGap = Math.round(workspaceTop - navBottom)
      const plus = document.querySelector('.plus-button')
      return {
        width: window.innerWidth,
        nav,
        rightTabs,
        sidebarVisible: Boolean(sidebar && getComputedStyle(sidebar).visibility !== 'hidden'),
        workspaceBrowser: Boolean(workspaceBrowser),
        navBottom: Math.round(navBottom),
        workspaceTop: Math.round(workspaceTop),
        workspaceGap,
        plusButton: Boolean(plus),
        hasTrajectory: rightTabs.some((item) => item.includes('轨迹')),
        hasInbox: nav.some((item) => item.includes('收件箱')),
        hasReviews: nav.some((item) => item.includes('审阅')),
      }
    })()`)
    const requiredNav = ['对话', '智能体', '连接', '技能与插件', '资源库', '例行任务']
    const requiredRight = ['概览', '文件', '变更', '终端', '浏览器', '侧栏对话']
    // workspaceTop >= navBottom: workspace browser must sit directly under the primary nav.
    if (!parity.sidebarVisible || !parity.workspaceBrowser || !parity.plusButton || parity.hasTrajectory || parity.hasInbox || parity.hasReviews
        || requiredNav.some((label) => !parity.nav.some((item) => item.includes(label)))
        || requiredRight.some((label) => !parity.rightTabs.some((item) => item.includes(label)))
        || !(parity.workspaceTop >= parity.navBottom) || parity.workspaceGap > 24) {
      throw new Error('parity layout check failed: ' + JSON.stringify(parity))
    }
    const sidebarLayout = await checkSidebarLayout(win)
    const sidebarMenu = await checkWorkspaceMenu(win)
    const a11y = await a11yAudit(win)
    if (a11y.issueCount > 0) throw new Error('a11y issues: ' + JSON.stringify(a11y))
    const pageResults = []
    let pageA11yIssues = 0
    let libraryAudit = null
    let settingsAudit = null
    for (const page of ['overview', 'sessions', 'agents', 'connections', 'market', 'library', 'cron', 'workspaces', 'mcp', 'gateway', 'models', 'config', 'settings', 'chat']) {
      const target = pathToFileURL(path.join(APP_ROOT, 'dist', 'index.html')).href + `?page=${page}`
      await win.loadURL(target)
      await new Promise((resolve) => setTimeout(resolve, 650))
      const state = await win.webContents.executeJavaScript(`(() => {
        const main = document.querySelector('.main')
        const root = document.querySelector('.page')
        return { page: main ? main.dataset.page : '', text: root ? root.textContent.trim().length : 0 }
      })()`)
      pageResults.push({ page, ...state })
      if (state.page !== page || state.text < 10) throw new Error('page render failed: ' + JSON.stringify({ page, state }))
      const pageAudit = await a11yAudit(win)
      pageA11yIssues += pageAudit.issueCount
      if (pageAudit.issueCount > 0) throw new Error('a11y issues on ' + page + ': ' + JSON.stringify(pageAudit))
      if (page === 'library') {
        await new Promise((resolve) => setTimeout(resolve, 500))
        libraryAudit = await checkLibraryLayout(win)
      }
      if (page === 'settings') {
        settingsAudit = await checkSettingsContext(win)
        pageA11yIssues += settingsAudit.a11y_issues || 0
      }
    }
    const schemaResp = await fetch(`${info.baseUrl}/config/schema`, { headers })
    const schema = await schemaResp.json()
    const showReasoning = (schema.groups || []).flatMap((group) => group.fields || []).find((field) => field.key === 'show_reasoning')
    if (!showReasoning || showReasoning.type !== 'bool' || showReasoning.default !== false) {
      throw new Error('show_reasoning config schema missing')
    }
    const chatResp = await fetch(`${info.baseUrl}/chat`, {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: 'Electron smoke', provider: 'echo', model: 'echo' }),
    })
    if (!chatResp.ok) throw new Error(`chat HTTP ${chatResp.status}`)
    const chat = await chatResp.json()
    const streamSession = chat.session_id || ''
    const streamStart = await fetch(`${info.baseUrl}/sessions/${streamSession}/chat/stream`, {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: 'Electron stream smoke', provider: 'echo', model: 'echo' }),
    })
    if (!streamStart.ok) throw new Error(`stream start HTTP ${streamStart.status}`)
    const started = await streamStart.json()
    const streamResp = await fetch(`${info.baseUrl}/runs/${started.job_id}/stream?since=0`, { headers })
    if (!streamResp.ok || !streamResp.body) throw new Error(`stream HTTP ${streamResp.status}`)
    const reader = streamResp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    let updateFrames = 0
    let doneFrame = ''
    const streamDeadline = Date.now() + 20000
    while (Date.now() < streamDeadline && !doneFrame) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const raw = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        if (raw.startsWith('event: update')) updateFrames += 1
        if (raw.startsWith('event: done')) doneFrame = raw
        boundary = buffer.indexOf('\n\n')
      }
    }
    try { await reader.cancel() } catch (_) { /* already closed */ }
    let doneData = {}
    const doneDataLine = doneFrame.split('\n').find((line) => line.startsWith('data:'))
    try { doneData = JSON.parse((doneDataLine || '').slice(5).trim() || '{}') } catch (_) { doneData = {} }
    const stream = {
      job_id: started.job_id,
      updates: updateFrames,
      done: Boolean(doneFrame),
      status: doneData.status || '',
      reply: doneData.reply || '',
      trace_id: doneData.trace_id || '',
    }
    if (!stream.done || stream.status !== 'completed' || !stream.reply) {
      throw new Error('streaming smoke failed: ' + JSON.stringify(stream))
    }
    const result = {
      ok: Boolean(loaded && overview && chat.reply && settingsAudit && settingsAudit.hasMetrics && stream.done),
      renderer_ready: loaded,
      version: overview.version,
      provider: overview.provider,
      chat: chat.reply,
      stream,
      platform: process.platform,
      baseUrl: info.baseUrl,
      narrow,
      parity,
      sidebar_layout: sidebarLayout,
      sidebar_menu: sidebarMenu,
      library: libraryAudit,
      settings_context: settingsAudit,
      a11y,
      a11y_issues: a11y.issueCount + pageA11yIssues,
      pages_checked: pageResults.length,
      show_reasoning_default: showReasoning.default,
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
      registerDialogHandlers()
      if (process.platform === 'darwin' && app.dock && fs.existsSync(path.join(APP_ROOT, 'build', 'icon.png'))) {
        app.dock.setIcon(path.join(APP_ROOT, 'build', 'icon.png'))
      }
      app.setAboutPanelOptions({
        applicationName: 'Fish Harness',
        applicationVersion: app.getVersion(),
        version: app.getVersion(),
        copyright: 'Fish Harness',
      })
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
