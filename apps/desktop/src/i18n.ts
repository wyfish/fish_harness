/** Lightweight i18n: zh-CN is the default UI language; en-US ships for core surfaces. */
export type Locale = 'zh-CN' | 'en-US'

export const DEFAULT_LOCALE: Locale = 'zh-CN'
export const STORAGE_KEY = 'fish.locale'
type Dict = Record<string, string>

export const MESSAGES: Record<Locale, Dict> = {
  'zh-CN': {
    'common.send': '发送',
    'common.stop': '停止',
    'common.new': '新开',
    'common.close': '关闭',
    'common.copy': '复制',
    'common.loading': '加载中…',
    'side.title': '侧栏对话',
    'side.scope': '独立侧栏对话',
    'side.creating': '创建中…',
    'side.empty': '在侧栏开启一个不影响主对话上下文的独立会话。',
    'side.placeholder': '给侧栏 Fish 发消息…',
    'side.aria.input': '给侧栏 Fish 发消息',
    'side.you': '你',
    'side.fish': 'Fish',
    'side.system': '系统',
    'side.approval': '需要审批',
    'side.allow': '允许',
    'side.deny': '拒绝',
    'side.streaming': '正在生成…',
    'side.stopped': '已停止生成',
    'side.noJob': '未返回任务 ID',
    'side.newSession': '侧栏对话',
    'settings.language': '语言',
    'settings.language.hint': '界面语言（默认简体中文；英文覆盖导航与核心面板，其余文案逐步补齐）',
    'settings.language.zh': '简体中文',
    'settings.language.en': 'English',
  },
  'en-US': {
    'common.send': 'Send',
    'common.stop': 'Stop',
    'common.new': 'New',
    'common.close': 'Close',
    'common.copy': 'Copy',
    'common.loading': 'Loading…',
    'side.title': 'Side chat',
    'side.scope': 'Independent side chat',
    'side.creating': 'Creating…',
    'side.empty': 'Open an independent side conversation that does not touch the main context.',
    'side.placeholder': 'Message side Fish…',
    'side.aria.input': 'Message side Fish',
    'side.you': 'You',
    'side.fish': 'Fish',
    'side.system': 'System',
    'side.approval': 'Approval required',
    'side.allow': 'Allow',
    'side.deny': 'Deny',
    'side.streaming': 'Generating…',
    'side.stopped': 'Generation stopped',
    'side.noJob': 'No job id returned',
    'side.newSession': 'Side chat',
    'settings.language': 'Language',
    'settings.language.hint': 'Interface language (Simplified Chinese default; English covers navigation and core panels).',
    'settings.language.zh': '简体中文',
    'settings.language.en': 'English',
  },
}

let current: Locale | null = null
const listeners = new Set<(locale: Locale) => void>()

export function normalizeLocale(value: unknown): Locale {
  return String(value || '').toLowerCase().startsWith('en') ? 'en-US' : DEFAULT_LOCALE
}

export function getLocale(): Locale {
  if (current) return current
  try {
    const stored = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
    current = normalizeLocale(stored || (typeof navigator !== 'undefined' ? navigator.language : ''))
  } catch {
    current = DEFAULT_LOCALE
  }
  return current
}

export function setLocale(locale: string): Locale {
  const next = normalizeLocale(locale)
  current = next
  try {
    if (typeof localStorage !== 'undefined') localStorage.setItem(STORAGE_KEY, next)
  } catch { /* storage may be unavailable */ }
  try {
    if (typeof document !== 'undefined') document.documentElement.lang = next
  } catch { /* non-DOM environment */ }
  for (const listener of listeners) listener(next)
  return next
}

export function translate(locale: Locale, key: string, fallback?: string, vars?: Record<string, string | number>): string {
  let text = (MESSAGES[locale] && MESSAGES[locale][key]) || (MESSAGES[DEFAULT_LOCALE] && MESSAGES[DEFAULT_LOCALE][key]) || fallback || key
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.split(`{${name}}`).join(String(value))
    }
  }
  return text
}

export function t(key: string, fallback?: string, vars?: Record<string, string | number>): string {
  return translate(getLocale(), key, fallback, vars)
}

export function subscribeLocale(listener: (locale: Locale) => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Keys that exist in only one dictionary (used by parity tests). */
export function localeParityGaps(): string[] {
  const zh = new Set(Object.keys(MESSAGES['zh-CN']))
  const en = new Set(Object.keys(MESSAGES['en-US']))
  return [...[...zh].filter((key) => !en.has(key)), ...[...en].filter((key) => !zh.has(key))].sort()
}
