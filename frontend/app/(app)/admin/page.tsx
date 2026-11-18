"use client"

import { useCallback, useEffect, useState } from 'react'
import {
  Activity, AlertTriangle, BriefcaseBusiness, Database, Loader2, MessageSquareText,
  RefreshCw, Search, ShieldCheck, Users, Zap,
} from '@/components/ui/icons'
import { Notice } from '@/components/auth-card'
import { useAuth } from '@/contexts/AuthContext'
import { useLanguage } from '@/contexts/LanguageContext'
import { api, AdminAuditEntry, AdminOverview, AdminUser, AdminUserAction, AdminUserStatus } from '@/lib/api-client'

const PAGE_SIZE = 25

type PendingAction =
  | { kind: 'action'; user: AdminUser; action: AdminUserAction; message: string }
  | { kind: 'delete'; user: AdminUser }

function formatDate(value: string, lang: string) {
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(lang === 'am' ? 'am-ET' : 'en-US', { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function Badge({ tone, children }: { tone: 'cyan' | 'emerald' | 'amber' | 'rose' | 'slate'; children: React.ReactNode }) {
  const tones = {
    cyan: 'border-cyan-400/30 bg-cyan-400/10 text-cyan-700',
    emerald: 'border-emerald-400/30 bg-emerald-400/10 text-emerald-700',
    amber: 'border-amber-400/30 bg-amber-400/10 text-amber-700',
    rose: 'border-rose-400/30 bg-rose-400/10 text-rose-700',
    slate: 'border-white/10 bg-white/5 text-slate-400',
  }
  return <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>
}

function StatCard({ icon: Icon, label, value, sub }: { icon: typeof Users; label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="dashboard-panel-soft min-w-0 p-5">
      <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
        <span className="min-w-0 break-words">{label}</span>
        <Icon size={17} className="text-cyan-700" />
      </div>
      <div className="mt-3 text-2xl font-medium text-white">{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
    </div>
  )
}

const actionButton =
  'rounded-xl border border-white/10 px-2.5 py-1 text-xs font-medium text-slate-300 transition-colors hover:border-cyan-400/40 hover:text-cyan-700 disabled:opacity-40'

export default function AdminPage() {
  const { user } = useAuth()
  const { t, language } = useLanguage()

  const [overview, setOverview] = useState<AdminOverview | null>(null)
  const [users, setUsers] = useState<AdminUser[]>([])
  const [total, setTotal] = useState(0)
  const [audit, setAudit] = useState<AdminAuditEntry[]>([])
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<AdminUserStatus>('all')
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [pending, setPending] = useState<PendingAction | null>(null)
  const [confirmText, setConfirmText] = useState('')
  const [busy, setBusy] = useState(false)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [ov, us, au] = await Promise.all([
        api.admin.overview(),
        api.admin.users({ search: query || undefined, status: statusFilter, limit: PAGE_SIZE, offset }),
        api.admin.auditLog(30),
      ])
      setOverview(ov)
      setUsers(us.data)
      setTotal(us.total)
      setAudit(au.data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load admin data.')
    } finally {
      setLoading(false)
    }
  }, [query, statusFilter, offset])

  useEffect(() => {
    if (!user?.is_admin) return
    const id = setTimeout(loadAll, 0)
    return () => clearTimeout(id)
  }, [user?.is_admin, loadAll])

  // Debounce the search box.
  useEffect(() => {
    const id = setTimeout(() => {
      setOffset(0)
      setQuery(search.trim())
    }, 350)
    return () => clearTimeout(id)
  }, [search])

  if (!user?.is_admin) {
    return (
      <div className="dashboard-panel flex items-center gap-3 p-6 text-slate-300">
        <ShieldCheck size={20} className="text-cyan-700" />
        {t('noAccess', 'admin')}
      </div>
    )
  }

  const runPending = async () => {
    if (!pending) return
    setBusy(true)
    setError('')
    try {
      const res =
        pending.kind === 'delete'
          ? await api.admin.deleteUser(pending.user.id)
          : await api.admin.action(pending.user.id, pending.action)
      setNotice(res.message)
      setPending(null)
      setConfirmText('')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed.')
      setPending(null)
    } finally {
      setBusy(false)
    }
  }

  // Low-risk actions run immediately; risky ones ask for confirmation first.
  const act = (u: AdminUser, action: AdminUserAction) => {
    const confirmMessages: Partial<Record<AdminUserAction, string>> = {
      deactivate: t('confirmDeactivate', 'admin'),
      'make-admin': t('confirmMakeAdmin', 'admin'),
      'remove-admin': t('confirmRemoveAdmin', 'admin'),
    }
    const message = confirmMessages[action]
    if (message) {
      setPending({ kind: 'action', user: u, action, message })
      return
    }
    setPending(null)
    setBusy(true)
    setError('')
    api.admin
      .action(u.id, action)
      .then(async (res) => {
        setNotice(res.message)
        await loadAll()
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Action failed.'))
      .finally(() => setBusy(false))
  }

  const filters: { value: AdminUserStatus; label: string }[] = [
    { value: 'all', label: t('filterAll', 'admin') },
    { value: 'active', label: t('filterActive', 'admin') },
    { value: 'deactivated', label: t('filterDeactivated', 'admin') },
    { value: 'unverified', label: t('filterUnverified', 'admin') },
    { value: 'admins', label: t('filterAdmins', 'admin') },
  ]

  const quotaPct = overview ? Math.min(100, Math.round((overview.ingestion.quota_today / overview.ingestion.quota_limit) * 100)) : 0

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      {/* Header */}
      <section className="dashboard-panel p-6 sm:p-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <span className="section-label">{t('label', 'admin')}</span>
            <h2 className="mt-2 text-3xl font-medium text-white">{t('title', 'admin')}</h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">{t('subtitle', 'admin')}</p>
          </div>
          <button
            type="button"
            onClick={loadAll}
            disabled={loading}
            className="inline-flex shrink-0 items-center gap-2 rounded-2xl border border-white/10 px-4 py-2 text-sm text-slate-300 hover:border-cyan-400/40 hover:text-cyan-700 disabled:opacity-50"
          >
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
            {t('refresh', 'admin')}
          </button>
        </div>
      </section>

      {error && <Notice kind="error">{error}</Notice>}
      {notice && <Notice kind="success">{notice}</Notice>}

      {/* Overview */}
      {overview && (
        <section className="grid min-w-0 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            icon={Users}
            label={t('users', 'admin')}
            value={overview.users.total}
            sub={`${overview.users.active} ${t('activeUsers', 'admin')} · ${overview.users.verified} ${t('verified', 'admin')} · ${overview.users.new_7d} ${t('new7d', 'admin')}`}
          />
          <StatCard
            icon={ShieldCheck}
            label={t('admins', 'admin')}
            value={overview.users.admins}
            sub={`${overview.users.deactivated} ${t('deactivated', 'admin').toLowerCase()}`}
          />
          <StatCard
            icon={BriefcaseBusiness}
            label={t('workspaces', 'admin')}
            value={overview.content.workspaces}
            sub={`${overview.content.sources} ${t('sources', 'admin').toLowerCase()} · ${overview.content.sources_error} ${t('sourcesError', 'admin')}`}
          />
          <StatCard
            icon={MessageSquareText}
            label={t('comments', 'admin')}
            value={overview.content.comments.toLocaleString()}
            sub={`${overview.content.comments_24h} ${t('last24h', 'admin')}`}
          />
          <div className="dashboard-panel-soft min-w-0 p-5 sm:col-span-2">
            <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
              <span>{t('quota', 'admin')}</span>
              <Zap size={17} className="text-cyan-700" />
            </div>
            <div className="mt-3 text-2xl font-medium text-white">
              {overview.ingestion.quota_today.toLocaleString()}{' '}
              <span className="text-sm text-slate-400">/ {overview.ingestion.quota_limit.toLocaleString()}</span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10">
              <div
                className={`h-full rounded-full ${quotaPct > 80 ? 'bg-rose-400' : quotaPct > 50 ? 'bg-amber-400' : 'bg-emerald-400'}`}
                style={{ width: `${quotaPct}%` }}
              />
            </div>
            <div className="mt-2 text-xs text-slate-400">
              {quotaPct}% · {t('quotaReset', 'admin')} · {overview.ingestion.jobs_24h} {t('jobs24h', 'admin')} ({overview.ingestion.failed_24h} {t('failed', 'admin')})
            </div>
          </div>
          <StatCard
            icon={Activity}
            label={t('worker', 'admin')}
            value={
              overview.analysis.worker_running ? (
                <Badge tone="emerald">{t('running', 'admin')}</Badge>
              ) : (
                <Badge tone="rose">{t('stopped', 'admin')}</Badge>
              )
            }
            sub={`${overview.analysis.runs_24h} ${t('runs24h', 'admin')} · ${overview.analysis.failed_24h} ${t('failed', 'admin')}`}
          />
          <div className="dashboard-panel-soft min-w-0 p-5">
            <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
              <span>{t('recentFailures', 'admin')}</span>
              <AlertTriangle size={17} className="text-cyan-700" />
            </div>
            {overview.recent_failures.length === 0 ? (
              <p className="mt-3 text-sm text-slate-400">{t('noFailures', 'admin')}</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {overview.recent_failures.map((f, i) => (
                  <li key={i} className="text-xs text-slate-300">
                    <Badge tone="rose">{f.kind}</Badge>{' '}
                    <span className="break-words">{(f.code ? `${f.code}: ` : '') + (f.message || '—').slice(0, 90)}</span>
                    <div className="text-[11px] text-slate-500">{formatDate(f.created_at, language)}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      )}

      {/* Users */}
      <section className="dashboard-panel min-w-0 p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <h3 className="flex items-center gap-2 text-xl font-medium text-white">
            <Users size={20} className="text-cyan-700" />
            {t('accounts', 'admin')}
          </h3>
          <div className="flex min-w-0 flex-col gap-3 sm:flex-row">
            <div className="relative min-w-0 sm:w-72">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('searchPlaceholder', 'admin')}
                className="w-full rounded-2xl border border-white/10 bg-white/5 py-2 pl-9 pr-3 text-sm text-white placeholder:text-slate-500 outline-none focus:border-cyan-400/50"
              />
            </div>
            <div className="flex flex-wrap gap-1">
              {filters.map((f) => (
                <button
                  key={f.value}
                  type="button"
                  onClick={() => {
                    setOffset(0)
                    setStatusFilter(f.value)
                  }}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-medium ${
                    statusFilter === f.value
                      ? 'border-cyan-400/40 bg-cyan-400/12 text-cyan-700'
                      : 'border-white/10 text-slate-400 hover:text-white'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr className="border-b border-white/10">
                <th className="py-2 pr-4 font-medium">{t('colUser', 'admin')}</th>
                <th className="py-2 pr-4 font-medium">{t('colStatus', 'admin')}</th>
                <th className="py-2 pr-4 font-medium">{t('colWorkspaces', 'admin')}</th>
                <th className="py-2 pr-4 font-medium">{t('colJoined', 'admin')}</th>
                <th className="py-2 font-medium">{t('colActions', 'admin')}</th>
              </tr>
            </thead>
            <tbody>
              {users.length === 0 && !loading && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-400">{t('noUsers', 'admin')}</td>
                </tr>
              )}
              {users.map((u) => {
                const isSelf = u.id === user.id
                return (
                  <tr key={u.id} className="border-b border-white/5 align-top">
                    <td className="py-3 pr-4">
                      <div className="font-medium text-white">
                        {u.display_name || u.email.split('@')[0]}
                        {isSelf && <span className="ml-2 text-xs text-slate-400">({t('you', 'admin')})</span>}
                      </div>
                      <div className="break-all text-xs text-slate-400">{u.email}</div>
                    </td>
                    <td className="py-3 pr-4">
                      <div className="flex flex-wrap gap-1">
                        {u.is_admin && <Badge tone="cyan">{t('badgeAdmin', 'admin')}</Badge>}
                        {u.is_active ? <Badge tone="emerald">{t('badgeActive', 'admin')}</Badge> : <Badge tone="rose">{t('badgeDeactivated', 'admin')}</Badge>}
                        {u.is_verified ? <Badge tone="slate">{t('badgeVerified', 'admin')}</Badge> : <Badge tone="amber">{t('badgeUnverified', 'admin')}</Badge>}
                      </div>
                    </td>
                    <td className="py-3 pr-4 text-slate-300">
                      {u.workspace_count}
                      {u.owned_workspace_count > 0 && (
                        <span className="text-xs text-slate-500"> ({t('owns', 'admin')} {u.owned_workspace_count})</span>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-xs text-slate-400">{formatDate(u.created_at, language)}</td>
                    <td className="py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {!u.is_verified && (
                          <button type="button" disabled={busy} onClick={() => act(u, 'verify')} className={actionButton}>
                            {t('markVerified', 'admin')}
                          </button>
                        )}
                        {u.is_active && (
                          <button type="button" disabled={busy} onClick={() => act(u, 'send-password-reset')} className={actionButton}>
                            {t('sendReset', 'admin')}
                          </button>
                        )}
                        {!isSelf && u.is_active && !u.is_admin && (
                          <button type="button" disabled={busy} onClick={() => act(u, 'make-admin')} className={actionButton}>
                            {t('makeAdmin', 'admin')}
                          </button>
                        )}
                        {!isSelf && u.is_admin && (
                          <button type="button" disabled={busy} onClick={() => act(u, 'remove-admin')} className={actionButton}>
                            {t('removeAdmin', 'admin')}
                          </button>
                        )}
                        {!isSelf && (u.is_active ? (
                          <button type="button" disabled={busy} onClick={() => act(u, 'deactivate')} className={actionButton}>
                            {t('deactivate', 'admin')}
                          </button>
                        ) : (
                          <button type="button" disabled={busy} onClick={() => act(u, 'reactivate')} className={actionButton}>
                            {t('reactivate', 'admin')}
                          </button>
                        ))}
                        {!isSelf && !u.is_admin && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => {
                              setConfirmText('')
                              setPending({ kind: 'delete', user: u })
                            }}
                            className={`${actionButton} hover:border-rose-400/40 hover:text-rose-700`}
                          >
                            {t('delete', 'admin')}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
          <span>
            {t('showing', 'admin')} {total === 0 ? 0 : offset + 1}–{Math.min(offset + PAGE_SIZE, total)} {t('of', 'admin')} {total}
          </span>
          <div className="flex gap-2">
            <button type="button" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))} className={actionButton}>
              {t('previous', 'admin')}
            </button>
            <button type="button" disabled={offset + PAGE_SIZE >= total || loading} onClick={() => setOffset(offset + PAGE_SIZE)} className={actionButton}>
              {t('next', 'admin')}
            </button>
          </div>
        </div>
      </section>

      {/* Audit log */}
      <section className="dashboard-panel min-w-0 p-6">
        <h3 className="flex items-center gap-2 text-xl font-medium text-white">
          <Database size={20} className="text-cyan-700" />
          {t('auditLog', 'admin')}
        </h3>
        <p className="mt-1 text-sm text-slate-400">{t('auditSubtitle', 'admin')}</p>
        {audit.length === 0 ? (
          <p className="mt-4 text-sm text-slate-400">{t('noAudit', 'admin')}</p>
        ) : (
          <ul className="mt-4 divide-y divide-white/5">
            {audit.map((a) => (
              <li key={a.id} className="flex flex-col gap-1 py-2.5 text-sm sm:flex-row sm:items-center sm:justify-between">
                <span className="min-w-0 break-words text-slate-300">
                  <Badge tone="cyan">{a.action.replace(/_/g, ' ')}</Badge>{' '}
                  <span className="text-white">{a.target_email || '—'}</span>{' '}
                  <span className="text-xs text-slate-500">
                    {t('by', 'admin')} {a.admin_email}
                  </span>
                </span>
                <span className="shrink-0 text-xs text-slate-500">{formatDate(a.created_at, language)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Confirmation dialog */}
      {pending && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 px-4" role="dialog" aria-modal="true">
          <div className="dashboard-panel w-full max-w-md space-y-4 p-6">
            <h4 className="text-lg font-medium text-white">{t('confirmTitle', 'admin')}</h4>
            <p className="text-sm text-slate-300">
              <span className="font-medium text-white">{pending.user.email}</span>
            </p>
            <p className="text-sm leading-6 text-slate-400">
              {pending.kind === 'delete' ? t('confirmDelete', 'admin') : pending.message}
            </p>
            {pending.kind === 'delete' && (
              <label className="block space-y-2">
                <span className="text-xs text-slate-400">{t('typeEmail', 'admin')}</span>
                <input
                  value={confirmText}
                  onChange={(e) => setConfirmText(e.target.value)}
                  placeholder={pending.user.email}
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-white outline-none focus:border-rose-400/50"
                />
              </label>
            )}
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setPending(null)} disabled={busy} className={actionButton}>
                {t('cancel', 'admin')}
              </button>
              <button
                type="button"
                onClick={runPending}
                disabled={busy || (pending.kind === 'delete' && confirmText.trim().toLowerCase() !== pending.user.email.toLowerCase())}
                className={`inline-flex items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-semibold text-[#fff] disabled:opacity-40 ${
                  pending.kind === 'delete' || (pending.kind === 'action' && pending.action === 'deactivate') ? 'bg-rose-500 hover:bg-rose-400' : 'bg-cyan-400 hover:bg-cyan-300'
                }`}
              >
                {busy && <Loader2 size={14} className="animate-spin" />}
                {pending.kind === 'delete' ? t('delete', 'admin') : t('confirm', 'admin')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
