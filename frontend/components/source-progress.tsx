"use client"

import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, Loader2 } from '@/components/ui/icons'
import { useLanguage } from '@/contexts/LanguageContext'
import { api, SourceProgress, SourceStage } from '@/lib/api-client'

/** Stages that change on their own, so the page should keep polling. */
export const ACTIVE_STAGES: SourceStage[] = ['queued', 'collecting', 'analysing']

/**
 * Poll /sources-progress: every `fastMs` while something is running,
 * every `slowMs` otherwise. `boost()` switches to fast polling right away
 * (call it after pressing "Run now").
 */
export function useSourcesProgress(workspaceId: string | undefined, fastMs = 3000, slowMs = 30000) {
  const [progress, setProgress] = useState<Record<string, SourceProgress>>({})
  const [boostUntil, setBoostUntil] = useState(0)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const load = useCallback(async () => {
    if (!workspaceId) return [] as SourceProgress[]
    try {
      const rows = await api.workspaces.getSourcesProgress(workspaceId)
      setProgress(Object.fromEntries(rows.map((r) => [r.source_id, r])))
      return rows
    } catch {
      return [] as SourceProgress[]
    }
  }, [workspaceId])

  useEffect(() => {
    let cancelled = false
    const tick = async () => {
      const rows = await load()
      if (cancelled) return
      const active = rows.some((r) => ACTIVE_STAGES.includes(r.stage)) || Date.now() < boostUntil
      timer.current = setTimeout(tick, active ? fastMs : slowMs)
    }
    timer.current = setTimeout(tick, 0)
    return () => {
      cancelled = true
      if (timer.current) clearTimeout(timer.current)
    }
  }, [load, boostUntil, fastMs, slowMs])

  // Poll fast for the next 20 s even before the backend reports a state.
  const boost = useCallback(() => setBoostUntil(Date.now() + 20000), [])

  return { progress, reload: load, boost }
}

function Step({ label, state }: { label: string; state: 'todo' | 'active' | 'done' | 'failed' }) {
  const dot =
    state === 'done'
      ? 'bg-emerald-400 text-[#fff]'
      : state === 'active'
        ? 'bg-cyan-400 text-[#fff]'
        : state === 'failed'
          ? 'bg-rose-400 text-[#fff]'
          : 'border border-white/20 text-slate-500'
  return (
    <span className="flex items-center gap-1.5">
      <span className={`flex h-4 w-4 items-center justify-center rounded-full text-[9px] ${dot}`}>
        {state === 'done' ? <Check size={10} /> : state === 'active' ? <Loader2 size={10} className="animate-spin" /> : state === 'failed' ? '!' : ''}
      </span>
      <span className={state === 'todo' ? 'text-slate-500' : 'text-slate-300'}>{label}</span>
    </span>
  )
}

/** Progress block for one source card. */
export function SourceProgressBar({
  progress,
  validating,
  onAnalyseNow,
  analyseBusy,
}: {
  progress?: SourceProgress
  validating?: boolean
  onAnalyseNow?: () => void
  analyseBusy?: boolean
}) {
  const { t } = useLanguage()
  const stage: SourceStage | 'validating' = validating ? 'validating' : progress?.stage ?? 'empty'
  const total = progress?.comments_total ?? 0
  const analysed = progress?.comments_analysed ?? 0
  const pct = progress?.percent ?? 0

  const collectState =
    stage === 'validating' || stage === 'queued' || stage === 'collecting'
      ? 'active'
      : stage === 'failed'
        ? 'failed'
        : total > 0
          ? 'done'
          : 'todo'
  const analyseState =
    stage === 'analysing' || stage === 'waiting' ? 'active' : stage === 'done' ? 'done' : 'todo'

  const indeterminate = stage === 'validating' || stage === 'queued' || stage === 'collecting'
  const barColor =
    stage === 'failed' ? 'bg-rose-400' : stage === 'done' ? 'bg-emerald-400' : stage === 'waiting' ? 'bg-amber-400' : 'bg-cyan-400'

  let message: React.ReactNode
  switch (stage) {
    case 'validating':
      message = t('validating', 'progress')
      break
    case 'queued':
      message = t('queued', 'progress')
      break
    case 'collecting':
      message = (
        <>
          {t('collecting', 'progress')}{' '}
          {total > 0 && <span className="text-slate-300">{total.toLocaleString()} {t('comments', 'progress')} {t('collected', 'progress')}</span>}
        </>
      )
      break
    case 'analysing':
      message = `${t('analysing', 'progress')}: ${analysed.toLocaleString()} / ${total.toLocaleString()} (${pct}%)`
      break
    case 'waiting':
      message = `${t('waiting', 'progress')}: ${analysed.toLocaleString()} / ${total.toLocaleString()} (${pct}%)`
      break
    case 'done':
      message = `${t('done', 'progress')} (${total.toLocaleString()} ${t('comments', 'progress')})`
      break
    case 'failed':
      message = `${t('failed', 'progress')}${progress?.run_error ? `: ${progress.run_error}` : ''}`
      break
    default:
      message = t('empty', 'progress')
  }

  return (
    <div className="mt-4 rounded-2xl border border-white/10 bg-white/5 p-3" aria-live="polite">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px]">
        <Step label={t('stepCollect', 'progress')} state={collectState} />
        <span className="text-slate-600">→</span>
        <Step label={t('stepAnalyse', 'progress')} state={analyseState} />
        <span className="text-slate-600">→</span>
        <Step label={t('stepDone', 'progress')} state={stage === 'done' ? 'done' : 'todo'} />
      </div>

      <div
        className="mt-3 h-2 overflow-hidden rounded-full bg-white/10"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={indeterminate ? undefined : stage === 'failed' ? 0 : pct}
      >
        {indeterminate ? (
          <div className={`progress-indeterminate h-full w-2/5 rounded-full ${barColor}`} />
        ) : (
          <div
            className={`h-full rounded-full transition-[width] duration-500 ${barColor}`}
            style={{ width: `${stage === 'failed' || stage === 'empty' ? 0 : stage === 'done' ? 100 : pct}%` }}
          />
        )}
      </div>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className={`flex items-start gap-1.5 ${stage === 'failed' ? 'text-rose-700' : 'text-slate-400'}`}>
          {stage === 'failed' && <AlertTriangle size={13} className="mt-0.5 shrink-0" />}
          <span className="break-words">{message}</span>
        </span>
        {stage === 'waiting' && onAnalyseNow && (
          <button
            type="button"
            onClick={onAnalyseNow}
            disabled={analyseBusy}
            className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/40 px-3 py-1 text-xs font-medium text-amber-700 hover:bg-amber-400/10 disabled:opacity-50"
          >
            {analyseBusy && <Loader2 size={12} className="animate-spin" />}
            {t('analyseNow', 'progress')}
          </button>
        )}
      </div>
      {stage === 'done' && progress?.run_error && (
        <p className="mt-1 text-xs text-amber-700">{progress.run_error}</p>
      )}
    </div>
  )
}
