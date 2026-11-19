"use client"

import { createContext, useCallback, useContext, useEffect, useState } from 'react'

import { THEME_STORAGE_KEY, type Theme } from '@/lib/theme'

export type { Theme }

interface ThemeContextValue {
  theme: Theme
  setTheme: (theme: Theme) => void
  toggleTheme: () => void
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined)

function readSavedTheme(): Theme | null {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY)
    return saved === 'light' || saved === 'dark' ? saved : null
  } catch {
    return null
  }
}

function currentDocumentTheme(): Theme {
  if (typeof document === 'undefined') return 'light'
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  // The init script has already set data-theme, so start from it (no mismatch flash).
  const [theme, setThemeState] = useState<Theme>(currentDocumentTheme)

  const apply = useCallback((next: Theme) => {
    document.documentElement.dataset.theme = next
    setThemeState(next)
  }, [])

  const setTheme = useCallback(
    (next: Theme) => {
      apply(next)
      try {
        window.localStorage.setItem(THEME_STORAGE_KEY, next)
      } catch {
        // storage blocked (private mode): the choice lasts for this visit only
      }
    },
    [apply],
  )

  const toggleTheme = useCallback(() => setTheme(theme === 'dark' ? 'light' : 'dark'), [setTheme, theme])

  // Follow the operating-system setting until the user picks a theme themselves.
  useEffect(() => {
    if (readSavedTheme()) return
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = (e: MediaQueryListEvent) => {
      if (!readSavedTheme()) apply(e.matches ? 'dark' : 'light')
    }
    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [apply])

  return <ThemeContext.Provider value={{ theme, setTheme, toggleTheme }}>{children}</ThemeContext.Provider>
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used inside ThemeProvider')
  return ctx
}
