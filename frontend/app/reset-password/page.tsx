"use client"

import { Suspense, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Loader2 } from '@/components/ui/icons'
import { AuthCard, Notice, PasswordInput, passwordProblems, primaryButtonClass } from '@/components/auth-card'
import { useLanguage } from '@/contexts/LanguageContext'
import { api } from '@/lib/api-client'

function ResetPasswordForm() {
  const { t } = useLanguage()
  const token = useSearchParams().get('token') ?? ''
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (!token) {
    return (
      <div className="space-y-5">
        <Notice kind="error">{t('missingToken', 'account')}</Notice>
        <Link href="/forgot-password" className={primaryButtonClass}>
          {t('requestNewLink', 'account')}
        </Link>
      </div>
    )
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    const problem = passwordProblems(password, t)
    if (problem) return setError(problem)
    if (password !== confirm) return setError(t('matchError', 'signup'))

    setIsSubmitting(true)
    try {
      await api.auth.resetPassword(token, password)
      setDone(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed.')
    } finally {
      setIsSubmitting(false)
    }
  }

  if (done) {
    return (
      <div className="space-y-5">
        <Notice kind="success">{t('resetDone', 'account')}</Notice>
        <Link href="/login" className={primaryButtonClass}>
          {t('signInButton', 'login')}
        </Link>
      </div>
    )
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {error && (
        <Notice kind="error">
          {error}{' '}
          {error.toLowerCase().includes('expired') && (
            <Link href="/forgot-password" className="underline">
              {t('requestNewLink', 'account')}
            </Link>
          )}
        </Notice>
      )}
      <PasswordInput label={t('newPassword', 'account')} value={password} onChange={setPassword} showRequirements autoComplete="new-password" />
      <PasswordInput label={t('confirmNewPassword', 'account')} value={confirm} onChange={setConfirm} autoComplete="new-password" />
      {confirm && password !== confirm && <span className="text-xs text-rose-700">{t('matchError', 'signup')}</span>}
      <button type="submit" disabled={isSubmitting} className={primaryButtonClass}>
        {isSubmitting && <Loader2 size={18} className="animate-spin" />}
        {t('savePassword', 'account')}
      </button>
    </form>
  )
}

export default function ResetPasswordPage() {
  const { t } = useLanguage()
  return (
    <AuthCard title={t('resetTitle', 'account')} subtitle={t('resetSubtitle', 'account')}>
      <Suspense fallback={<Loader2 size={24} className="mx-auto animate-spin text-cyan-400" />}>
        <ResetPasswordForm />
      </Suspense>
      <div className="mt-6 text-center text-sm">
        <Link href="/login" className="text-cyan-700 hover:underline">
          {t('backToLogin', 'account')}
        </Link>
      </div>
    </AuthCard>
  )
}
