"use client"

import { useState } from 'react'
import { Check, Eye, EyeOff, Globe2, Sparkles } from '@/components/ui/icons'
import { useLanguage } from '@/contexts/LanguageContext'

export const inputClass =
  'w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder:text-slate-500 outline-none transition-colors focus:border-cyan-400/50 focus:bg-white/8'

export const primaryButtonClass =
  'inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 transition-all hover:bg-cyan-300 hover:shadow-cyan-400/30 disabled:opacity-50 disabled:cursor-not-allowed'

/** Same layout as the login/signup pages: language switch, logo, centred card. */
export function AuthCard({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  const { language, setLanguage } = useLanguage()

  return (
    <div className="flex min-h-[70vh] items-center justify-center px-4 relative">
      <header className="absolute top-0 left-0 right-0 z-50 flex justify-end p-6 max-w-7xl mx-auto">
        <button
          type="button"
          onClick={() => setLanguage(language === 'en' ? 'am' : 'en')}
          className="inline-flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-2.5 text-xs font-semibold text-slate-200 transition-all hover:bg-white/10 hover:text-white"
          title={language === 'en' ? 'Switch to Amharic' : 'ወደ እንግሊዝኛ ቀይር'}
        >
          <Globe2 size={16} className="text-cyan-700" />
          <span>{language === 'en' ? 'EN' : 'አማ'}</span>
        </button>
      </header>

      <div className="w-full max-w-md mt-16">
        <div className="mb-8 flex items-center justify-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-emerald-400">
            <Sparkles size={24} className="text-[#fff]" />
          </div>
          <span className="text-2xl font-semibold text-white">Social Media Monitoring</span>
        </div>

        <div className="dashboard-panel p-8">
          <div className="text-center">
            <h1 className="text-2xl font-medium text-white">{title}</h1>
            {subtitle && <p className="mt-2 text-sm text-slate-400">{subtitle}</p>}
          </div>
          <div className="mt-8">{children}</div>
        </div>
      </div>
    </div>
  )
}

export function Notice({ kind, children }: { kind: 'error' | 'success'; children: React.ReactNode }) {
  const cls =
    kind === 'error'
      ? 'border-rose-400/30 bg-rose-400/10 text-rose-700'
      : 'border-emerald-400/30 bg-emerald-400/10 text-emerald-700'
  return <div className={`rounded-2xl border px-4 py-3 text-sm ${cls}`}>{children}</div>
}

/** Mirrors the backend password rules in app/models/auth_schemas.py. */
export function passwordProblems(password: string, t: (k: string, s?: string) => string): string | null {
  if (password.length < 8) return t('minChars', 'signup')
  if (!/[A-Z]/.test(password)) return t('uppercase', 'signup')
  if (!/\d/.test(password)) return t('number', 'signup')
  return null
}

export function PasswordInput({
  label,
  value,
  onChange,
  showRequirements = false,
  autoComplete,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  showRequirements?: boolean
  autoComplete?: string
}) {
  const [show, setShow] = useState(false)
  const { t } = useLanguage()

  const requirements = [
    { label: t('minChars', 'signup'), met: value.length >= 8 },
    { label: t('uppercase', 'signup'), met: /[A-Z]/.test(value) },
    { label: t('number', 'signup'), met: /\d/.test(value) },
  ]

  return (
    <label className="block space-y-2">
      <span className="text-sm text-slate-300">{label}</span>
      <div className="relative">
        <input
          type={show ? 'text' : 'password'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={label}
          autoComplete={autoComplete}
          required
          className={`${inputClass} pr-12`}
        />
        <button
          type="button"
          onClick={() => setShow(!show)}
          className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-300"
          aria-label={show ? t('hidePassword', 'login') : t('showPassword', 'login')}
        >
          {show ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {showRequirements && value.length > 0 && (
        <div className="mt-2 space-y-1">
          {requirements.map((req) => (
            <div key={req.label} className="flex items-center gap-2 text-xs">
              <Check size={12} className={req.met ? 'text-emerald-400' : 'text-slate-500'} />
              <span className={req.met ? 'text-emerald-700' : 'text-slate-500'}>{req.label}</span>
            </div>
          ))}
        </div>
      )}
    </label>
  )
}
