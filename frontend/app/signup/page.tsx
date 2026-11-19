"use client"

import { ThemeToggle } from '@/components/theme-toggle'
import { useState, useEffect } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Eye, EyeOff, Loader2, Sparkles, Globe2 } from '@/components/ui/icons'
import { PasswordStrength, passwordProblems } from '@/components/password-strength'
import { useAuth } from '@/contexts/AuthContext'
import { useLanguage } from '@/contexts/LanguageContext'

export default function SignupPage() {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [acceptTerms, setAcceptTerms] = useState(false)
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const { register, user, isLoading } = useAuth()
  const { language, setLanguage, t } = useLanguage()
  const router = useRouter()

  // Redirect if already logged in
  useEffect(() => {
    if (!isLoading && user) {
      router.push('/dashboard')
    }
  }, [user, isLoading, router])

  const passwordContext = { email, name }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')

    // Validate passwords match
    if (password !== confirmPassword) {
      setError(t('matchError', 'signup'))
      return
    }

    if (!acceptTerms) {
      setError(t('mustAgree', 'legal'))
      return
    }

    // Validate password strength (same rules as the server)
    const problem = passwordProblems(password, t, passwordContext)
    if (problem) {
      setError(problem)
      return
    }

    setIsSubmitting(true)

    try {
      await register(email, password, name, acceptTerms)
      router.push('/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed. Please try again.')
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
    <div className="flex min-h-[80vh] items-center justify-center px-4 py-12 relative">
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
            <h1 className="text-2xl font-medium text-white">{t('title', 'signup')}</h1>
            <p className="mt-2 text-sm text-slate-400">{t('subtitle', 'signup')}</p>
          </div>

          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            {error && (
              <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
                {error}
              </div>
            )}

            <label className="block space-y-2">
              <span className="text-sm text-slate-300">{t('fullName', 'signup')}</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Alex Johnson"
                required
                className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder:text-slate-500 outline-none transition-colors focus:border-cyan-400/50 focus:bg-white/8"
              />
            </label>

            <label className="block space-y-2">
              <span className="text-sm text-slate-300">{t('email', 'signup')}</span>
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
              <span className="text-sm text-slate-300">{t('password', 'signup')}</span>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t('createPassword', 'signup')}
                  autoComplete="new-password"
                  required
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 pr-12 text-white placeholder:text-slate-500 outline-none transition-colors focus:border-cyan-400/50 focus:bg-white/8"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-300"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {/* Strength meter + rule checklist */}
              <PasswordStrength password={password} context={passwordContext} />
            </label>

            <label className="block space-y-2">
              <span className="text-sm text-slate-300">{t('confirmPassword', 'signup')}</span>
              <input
                type={showPassword ? 'text' : 'password'}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder={t('confirmPassword', 'signup')}
                required
                className={`w-full rounded-2xl border ${
                  confirmPassword && password !== confirmPassword
                    ? 'border-rose-400/50'
                    : 'border-white/10'
                } bg-white/5 px-4 py-3 text-white placeholder:text-slate-500 outline-none transition-colors focus:border-cyan-400/50 focus:bg-white/8`}
              />
              {confirmPassword && password !== confirmPassword && (
                <span className="text-xs text-rose-700">{t('matchError', 'signup')}</span>
              )}
            </label>

            <label className="flex items-start gap-3 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={acceptTerms}
                onChange={(e) => setAcceptTerms(e.target.checked)}
                required
                className="mt-0.5 h-4 w-4 shrink-0 accent-cyan-500"
              />
              <span>
                {t('agreePrefix', 'legal')}{' '}
                <Link href="/terms" target="_blank" className="text-cyan-700 underline hover:text-cyan-500">
                  {t('termsOfService', 'legal')}
                </Link>{' '}
                {t('agreeAnd', 'legal')}{' '}
                <Link href="/privacy" target="_blank" className="text-cyan-700 underline hover:text-cyan-500">
                  {t('privacyPolicy', 'legal')}
                </Link>
                .
              </span>
            </label>

            <button
              type="submit"
              disabled={isSubmitting || !acceptTerms}
              className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 transition-all hover:bg-cyan-300 hover:shadow-cyan-400/30 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSubmitting && <Loader2 size={18} className="animate-spin" />}
              {t('createAccountButton', 'signup')}
            </button>
          </form>

          <div className="mt-6 text-center text-sm text-slate-400">
            {t('alreadyHaveAccount', 'signup')}
            <Link href="/login" className="text-cyan-400 hover:text-cyan-700 hover:underline">
              {t('signInLink', 'signup')}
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

