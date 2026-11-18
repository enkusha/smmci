"use client"

import { Suspense, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Loader2 } from '@/components/ui/icons'
import { AuthCard, Notice, primaryButtonClass } from '@/components/auth-card'
import { useAuth } from '@/contexts/AuthContext'
import { useLanguage } from '@/contexts/LanguageContext'
import { api } from '@/lib/api-client'

type Status = 'pending' | 'success' | 'error'

function VerifyEmailStatus() {
  const { t } = useLanguage()
  const { user, refreshUser } = useAuth()
  const params = useSearchParams()
  const started = useRef(false)

  // The email link goes to the backend (GET /auth/verify-email), which verifies
  // the token and redirects here with ?success=true or ?error=... .
  // A ?token=... link is also accepted and verified from this page.
  const token = params.get('token')
  const initial: Status = params.get('success') === 'true' ? 'success' : params.get('error') ? 'error' : token ? 'pending' : 'error'
  const [status, setStatus] = useState<Status>(initial)

  useEffect(() => {
    if (started.current) return
    started.current = true
    if (initial === 'success') {
      refreshUser()
      return
    }
    if (initial !== 'pending' || !token) return
    api.auth
      .verifyEmail(token)
      .then(() => {
        setStatus('success')
        refreshUser()
      })
      .catch(() => setStatus('error'))
  }, [initial, token, refreshUser])

  if (status === 'pending') {
    return (
      <div className="flex items-center justify-center gap-3 text-sm text-slate-300">
        <Loader2 size={18} className="animate-spin text-cyan-400" />
        {t('verifying', 'account')}
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <Notice kind={status === 'success' ? 'success' : 'error'}>
        {status === 'success' ? t('verifySuccess', 'account') : t('verifyFailed', 'account')}
      </Notice>
      <Link href={user ? '/dashboard' : '/login'} className={primaryButtonClass}>
        {user ? t('goToDashboard', 'account') : t('signInButton', 'login')}
      </Link>
    </div>
  )
}

export default function VerifyEmailPage() {
  const { t } = useLanguage()
  return (
    <AuthCard title={t('verifyTitle', 'account')}>
      <Suspense fallback={<Loader2 size={24} className="mx-auto animate-spin text-cyan-400" />}>
        <VerifyEmailStatus />
      </Suspense>
    </AuthCard>
  )
}
