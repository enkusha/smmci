"use client"

import { useCallback, useEffect, useState } from 'react'
import { Globe2, LogOut, Loader2, Mail, ShieldCheck, X } from '@/components/ui/icons'
import { Notice, PasswordInput, passwordProblems } from '@/components/auth-card'
import { useAuth } from '@/contexts/AuthContext'
import { useLanguage } from '@/contexts/LanguageContext'
import { api, type ActiveSession } from '@/lib/api-client'

function useResendVerification() {
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle')
  const [message, setMessage] = useState('')
  const resend = async () => {
    setState('sending')
    try {
      await api.auth.resendVerification()
      setState('sent')
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Could not send the email.')
      setState('error')
    }
  }
  return { state, message, resend }
}

/** Slim banner shown inside the app while the user's email is unverified. */
export function VerifyEmailBanner() {
  const { user } = useAuth()
  const { t } = useLanguage()
  const [dismissed, setDismissed] = useState(false)
  const { state, message, resend } = useResendVerification()

  if (!user || user.is_verified || dismissed) return null

  return (
    <div className="mb-6 flex flex-col gap-3 rounded-2xl border border-amber-400/30 bg-amber-400/10 px-4 py-3 text-sm text-amber-700 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-2">
        <Mail size={18} className="mt-0.5 shrink-0" />
        <span>
          {state === 'sent' ? t('resent', 'account') : state === 'error' ? message : t('bannerText', 'account')}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {state !== 'sent' && (
          <button
            type="button"
            onClick={resend}
            disabled={state === 'sending'}
            className="inline-flex items-center gap-2 rounded-xl border border-amber-400/40 px-3 py-1.5 font-medium hover:bg-amber-400/10 disabled:opacity-50"
          >
            {state === 'sending' && <Loader2 size={14} className="animate-spin" />}
            {t('resend', 'account')}
          </button>
        )}
        <button
          type="button"
          onClick={() => setDismissed(true)}
          className="rounded-lg p-1 hover:bg-amber-400/10"
          aria-label={t('dismiss', 'account')}
        >
          <X size={16} />
        </button>
      </div>
    </div>
  )
}

/** Profile-page section: verification status + change password. */
export function AccountSecurity() {
  const { user } = useAuth()
  const { t } = useLanguage()
  const { state, message, resend } = useResendVerification()

  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const passwordContext = { email: user?.email, name: user?.display_name }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    const problem = passwordProblems(next, t, passwordContext)
    if (problem) return setError(problem)
    if (next === current) return setError(t('sameAsCurrent', 'signup'))
    if (next !== confirm) return setError(t('matchError', 'signup'))

    setIsSubmitting(true)
    try {
      await api.auth.changePassword(current, next)
      setSuccess(t('passwordChanged', 'account'))
      setCurrent('')
      setNext('')
      setConfirm('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change the password.')
    } finally {
      setIsSubmitting(false)
    }
  }

  if (!user) return null

  return (
    <section className="grid min-w-0 gap-4 lg:grid-cols-2">
      <div className="dashboard-panel p-6">
        <div className="flex items-start gap-3">
          <Mail size={20} className="mt-1 text-cyan-700" />
          <div className="min-w-0 space-y-3">
            <h3 className="text-xl font-medium text-white">{t('verificationTitle', 'account')}</h3>
            <p className="text-sm leading-6 text-slate-400">
              {user.is_verified ? t('verifiedText', 'account') : t('notVerifiedText', 'account')}
            </p>
            {!user.is_verified && (
              <>
                {state === 'sent' && <Notice kind="success">{t('resent', 'account')}</Notice>}
                {state === 'error' && <Notice kind="error">{message}</Notice>}
                {state !== 'sent' && (
                  <button
                    type="button"
                    onClick={resend}
                    disabled={state === 'sending'}
                    className="inline-flex items-center gap-2 rounded-2xl border border-cyan-400/40 px-4 py-2 text-sm font-medium text-cyan-700 hover:bg-cyan-400/10 disabled:opacity-50"
                  >
                    {state === 'sending' && <Loader2 size={16} className="animate-spin" />}
                    {t('resend', 'account')}
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      <div className="dashboard-panel p-6">
        <div className="flex items-start gap-3">
          <ShieldCheck size={20} className="mt-1 text-cyan-700" />
          <div className="min-w-0 flex-1">
            <h3 className="text-xl font-medium text-white">{t('securityTitle', 'account')}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">{t('securitySubtitle', 'account')}</p>
            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              {error && <Notice kind="error">{error}</Notice>}
              {success && <Notice kind="success">{success}</Notice>}
              <PasswordInput label={t('currentPassword', 'account')} value={current} onChange={setCurrent} autoComplete="current-password" />
              <PasswordInput label={t('newPassword', 'account')} value={next} onChange={setNext} showRequirements context={passwordContext} autoComplete="new-password" />
              {next && next === current && <span className="text-xs text-rose-700">{t('sameAsCurrent', 'signup')}</span>}
              <PasswordInput label={t('confirmNewPassword', 'account')} value={confirm} onChange={setConfirm} autoComplete="new-password" />
              {confirm && next !== confirm && <span className="text-xs text-rose-700">{t('matchError', 'signup')}</span>}
              <button
                type="submit"
                disabled={isSubmitting}
                className="inline-flex items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-5 py-2.5 font-semibold text-[#fff] transition-all hover:bg-cyan-300 disabled:opacity-50"
              >
                {isSubmitting && <Loader2 size={16} className="animate-spin" />}
                {t('changePassword', 'account')}
              </button>
            </form>
          </div>
        </div>
      </div>
    </section>
  )
}


/** "Chrome on macOS" from a user-agent string (good enough for a device list). */
function describeDevice(ua: string | null): string {
  if (!ua) return 'Unknown device'
  const browser = /Edg\//.test(ua) ? 'Edge' : /OPR\/|Opera/.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox'
    : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : /curl|python|httpx/i.test(ua) ? 'API client' : 'Browser'
  const os = /iPhone|iPad/.test(ua) ? 'iOS' : /Android/.test(ua) ? 'Android' : /Mac OS X|Macintosh/.test(ua) ? 'macOS'
    : /Windows/.test(ua) ? 'Windows' : /Linux/.test(ua) ? 'Linux' : ''
  return os ? `${browser} on ${os}` : browser
}

function when(iso: string): string {
  const d = new Date(iso)
  const mins = Math.round((Date.now() - d.getTime()) / 60000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  return d.toLocaleString()
}

/** Profile section: the user's signed-in devices, with sign-out controls. */
export function ActiveSessions() {
  const { t } = useLanguage()
  const [sessions, setSessions] = useState<ActiveSession[]>([])
  const [idle, setIdle] = useState(120)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    try {
      const data = await api.auth.sessions()
      setSessions(data.sessions)
      setIdle(data.idle_timeout_minutes)
      setError('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load sessions.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const signOut = async (s: ActiveSession) => {
    setBusy(s.id)
    setNotice('')
    try {
      await api.auth.revokeSession(s.id)
      if (s.current) {
        window.location.href = '/login'
        return
      }
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign out the session.')
    } finally {
      setBusy(null)
    }
  }

  const signOutOthers = async () => {
    setBusy('others')
    try {
      const res = await api.auth.revokeOtherSessions()
      setNotice(res.message)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign out other sessions.')
    } finally {
      setBusy(null)
    }
  }

  const others = sessions.filter((s) => !s.current).length

  return (
    <section className="dashboard-panel min-w-0 p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <Globe2 size={20} className="mt-1 text-cyan-700" />
          <div className="min-w-0">
            <h3 className="text-xl font-medium text-white">{t('sessionsTitle', 'account')}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {t('sessionsSubtitle', 'account').replace('{minutes}', String(idle))}
            </p>
          </div>
        </div>
        {others > 0 && (
          <button
            type="button"
            onClick={signOutOthers}
            disabled={busy !== null}
            className="inline-flex shrink-0 items-center gap-2 rounded-2xl border border-rose-400/40 px-4 py-2 text-sm font-medium text-rose-600 hover:bg-rose-400/10 disabled:opacity-50"
          >
            {busy === 'others' ? <Loader2 size={16} className="animate-spin" /> : <LogOut size={16} />}
            {t('signOutOthers', 'account')}
          </button>
        )}
      </div>

      <div className="mt-5 space-y-3">
        {error && <Notice kind="error">{error}</Notice>}
        {notice && <Notice kind="success">{notice}</Notice>}
        {loading ? (
          <div className="flex items-center gap-2 text-sm text-slate-400"><Loader2 size={16} className="animate-spin" /> Loading…</div>
        ) : (
          sessions.map((s) => (
            <div key={s.id} className="flex flex-col gap-3 rounded-2xl border border-white/10 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-white">{describeDevice(s.user_agent)}</span>
                  {s.current && (
                    <span className="rounded-full bg-emerald-400/15 px-2 py-0.5 text-xs font-medium text-emerald-600">{t('thisDevice', 'account')}</span>
                  )}
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {s.ip_address ?? '—'} · {t('lastActive', 'account')}: {when(s.last_seen_at)} · {t('signedInAt', 'account')}: {new Date(s.created_at).toLocaleString()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => signOut(s)}
                disabled={busy !== null}
                className="inline-flex shrink-0 items-center gap-2 self-start rounded-xl border border-white/15 px-3 py-1.5 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-50 sm:self-auto"
              >
                {busy === s.id ? <Loader2 size={14} className="animate-spin" /> : <LogOut size={14} />}
                {t('signOut', 'account')}
              </button>
            </div>
          ))
        )}
        {!loading && others === 0 && <p className="text-sm text-slate-400">{t('noOtherSessions', 'account')}</p>}
      </div>
    </section>
  )
}
