"use client"

import { useSyncExternalStore } from 'react'
import { Moon, Sun } from '@/components/ui/icons'
import { useLanguage } from '@/contexts/LanguageContext'
import { useTheme } from '@/contexts/ThemeContext'

/** Sun/moon button that switches between the light and dark theme. */
export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, toggleTheme } = useTheme()
  const { t } = useLanguage()
  // The server does not know the theme; show the theme icon only in the browser.
  const mounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  )

  const isDark = mounted && theme === 'dark'
  const label = isDark ? t('lightMode', 'theme') : t('darkMode', 'theme')
  const size = compact ? 14 : 16

  return (
    <button
      type="button"
      onClick={toggleTheme}
      title={label}
      aria-label={label}
      className={
        compact
          ? 'inline-flex items-center justify-center rounded-xl border border-white/10 bg-white/5 px-2.5 py-1.5 text-slate-200 transition-all hover:bg-white/10 hover:text-foreground'
          : 'inline-flex items-center justify-center rounded-2xl border border-white/10 bg-white/5 px-3 py-2.5 text-slate-200 transition-all hover:bg-white/10 hover:text-white'
      }
    >
      {isDark ? <Sun size={size} className="text-cyan-700" /> : <Moon size={size} className="text-cyan-700" />}
    </button>
  )
}
