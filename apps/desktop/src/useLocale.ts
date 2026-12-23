import { useEffect, useState } from 'react'
import { getLocale, setLocale, subscribeLocale, type Locale } from './i18n'

/** Reactive locale hook: re-renders when the language switches. */
export function useLocale(): [Locale, (locale: string) => Locale] {
  const [locale, setState] = useState<Locale>(getLocale())
  useEffect(() => subscribeLocale(setState), [])
  return [locale, setLocale]
}
