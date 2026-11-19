"use client"

import { ThemeToggle } from '@/components/theme-toggle'
import { useState, useEffect } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Eye, EyeOff, Loader2, Sparkles, Globe2 } from '@/components/ui/icons'
import { useAuth } from '@/contexts/AuthContext'
import { useLanguage } from '@/contexts/LanguageContext'

export default function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const { login, user, isLoading } = useAuth()
  const { language, setLanguage, t } = useLanguage()
  const router = useRouter()

  // Redirect if already logged in
  useEffect(() => {
    if (!isLoading && user) {
      router.push('/dashboard')
    }
  }, [user, isLoading, router])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setIsSubmitting(true)

    try {
      await login(email, password)
      router.push('/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed. Please check your credentials.')
    } finally {
      setIsSubmitting(false)
    }
  }

  // Show nothing while checking auth
  if (isLoading && !user) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" />
      </div>
    )
  }

  return (
    <div className="flex min-h-[70vh] items-center justify-center px-4 relative">
      {/* Top Floating Header with Language Switcher */}
      <header className="absolute top-0 left-0 right-0 z-50 flex justify-end gap-2 p-6 max-w-7xl mx-auto">
        <ThemeToggle />
        <button
          type="button"
          onClick={() => setLanguage(language === "en" ? "am" : "en")}
          className="inline-flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-2.5 text-xs font-semibold text-slate-200 transition-all hover:bg-white/10 hover:text-white"
          title={language === "en" ? "Switch to Amharic" : "ወደ እንግሊዝኛ ቀይር"}
        >
          <Globe2 size={16} className="text-cyan-700" />
          <span>{language === "en" ? "EN" : "አማ"}</span>
        </button>
      </header>

      <div className="w-full max-w-md mt-16">
        {/* Logo */}
        <div className="mb-8 flex items-center justify-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-emerald-400">
            <Sparkles size={24} className="text-[#fff]" />
          </div>
          <span className="text-2xl font-semibold text-white">Social Media Monitoring</span>
        </div>

        {/* Card */}
        <div className="dashboard-panel p-8">
          <div className="text-center">
            <h1 className="text-2xl font-medium text-white">{t('welcome', 'login')}</h1>
            <p className="mt-2 text-sm text-slate-400">{t('subtitle', 'login')}</p>
          </div>

          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            {error && (
              <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
                {error}
              </div>
            )}

            <label className="block space-y-2">
              <span className="text-sm text-slate-300">{t('email', 'login')}</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
                className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder:text-slate-500 outline-none transition-colors focus:border-cyan-400/50 focus:bg-white/8"
              />
            </label>

            <label className="block space-y-2">
              <span className="flex items-center justify-between text-sm text-slate-300">
                {t('password', 'login')}
                <Link href="/forgot-password" className="text-xs text-cyan-700 hover:underline">
                  {t('forgotPassword', 'login')}
                </Link>
              </span>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t('enterPassword', 'login')}
                  required
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 pr-12 text-white placeholder:text-slate-500 outline-none transition-colors focus:border-cyan-400/50 focus:bg-white/8"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-300"
                  aria-label={showPassword ? t('hidePassword', 'login') : t('showPassword', 'login')}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </label>

            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 transition-all hover:bg-cyan-300 hover:shadow-cyan-400/30 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSubmitting && <Loader2 size={18} className="animate-spin" />}
              {t('signInButton', 'login')}
            </button>
          </form>

          <div className="mt-6 text-center text-sm text-slate-400">
            {t('noAccount', 'login')}
            <Link href="/signup" className="text-cyan-400 hover:text-cyan-700 hover:underline">
              {t('createOne', 'login')}
            </Link>
          </div>
          <p className="mt-4 text-center text-xs text-slate-500">
            <Link href="/privacy" className="hover:underline">{t('privacyPolicy', 'legal')}</Link>
            {' · '}
            <Link href="/terms" className="hover:underline">{t('termsOfService', 'legal')}</Link>
          </p>
        </div>
      </div>
    </div>
  )
}