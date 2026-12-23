import { describe, expect, it, vi } from 'vitest'
import { DEFAULT_LOCALE, MESSAGES, getLocale, localeParityGaps, normalizeLocale, setLocale, t, translate } from './i18n'

describe('i18n', () => {
  it('keeps zh-CN and en-US dictionaries in parity', () => {
    expect(localeParityGaps()).toEqual([])
    expect(Object.keys(MESSAGES['zh-CN']).length).toBeGreaterThan(10)
  })

  it('defaults to zh-CN and normalizes locales', () => {
    expect(DEFAULT_LOCALE).toBe('zh-CN')
    expect(normalizeLocale('en-GB')).toBe('en-US')
    expect(normalizeLocale('zh-CN')).toBe('zh-CN')
    expect(normalizeLocale('')).toBe('zh-CN')
    expect(normalizeLocale(undefined)).toBe('zh-CN')
  })

  it('translates with fallback and interpolation', () => {
    expect(translate('en-US', 'common.send', '发送')).toBe('Send')
    expect(translate('zh-CN', 'common.send', '发送')).toBe('发送')
    expect(translate('en-US', 'missing.key', '兜底 {n}', { n: 2 })).toBe('兜底 2')
    expect(translate('zh-CN', 'missing.key', '兜底')).toBe('兜底')
    expect(translate('en-US', 'missing.only')).toBe('missing.only')
  })

  it('switches locale and persists it', () => {
    const store: Record<string, string> = {}
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => store[key] ?? null,
      setItem: (key: string, value: string) => { store[key] = value },
    })
    setLocale('en-US')
    expect(getLocale()).toBe('en-US')
    expect(store['fish.locale']).toBe('en-US')
    expect(t('common.send')).toBe('Send')
    setLocale('zh-CN')
    expect(t('common.send')).toBe('发送')
    expect(store['fish.locale']).toBe('zh-CN')
  })
})
