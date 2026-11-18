"use client"

import { useState } from 'react'
import Link from 'next/link'
import { Loader2 } from '@/components/ui/icons'
import { AuthCard, Notice, inputClass, primaryButtonClass } from '@/components/auth-card'
import { useLanguage } from '@/contexts/LanguageContext'
import { api } from '@/lib/api-client'

export default function ForgotPasswordPage() {
  const { t } = useLanguage()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setIsSubmitting(true)
    try {
      await api.auth.forgotPassword(email)
      setSent(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthCard title={t('forgotTitle', 'account')} subtitle={t('forgotSubtitle', 'account')}>
      {sent ? (
        <div className="space-y-5">
          <Notice kind="success">{t('resetSent', 'account')}</Notice>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5">
          {error && <Notice kind="error">{error}</Notice>}
          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t('email', 'login')}</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              required
              className={inputClass}
            />
          </label>
          <button type="submit" disabled={isSubmitting} className={primaryButtonClass}>
            {isSubmitting && <Loader2 size={18} className="animate-spin" />}
            {t('sendResetLink', 'account')}
          </button>
        </form>
      )}
      <div className="mt-6 text-center text-sm">
        <Link href="/login" className="text-cyan-700 hover:underline">
          {t('backToLogin', 'account')}
        </Link>
      </div>
    </AuthCard>
  )
}
