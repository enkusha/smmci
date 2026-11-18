"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Database,
  Play,
  RefreshCw,
  Server,
  Zap,
} from "@/components/ui/icons";

import { useLanguage } from "@/contexts/LanguageContext";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import {
  AnalysisStatus,
  AnalysisWorkerRun,
  api,
  Source,
  SystemStatus,
  Workspace,
} from "@/lib/api-client";

function formatTime(value: string | null | undefined) {
  if (!value) return "Not scheduled";
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

function statusClass(status: string) {
  if (status === "completed" || status === "active" || status === "ok") {
    return "border-emerald-400/25 bg-emerald-400/10 text-emerald-700";
  }
  if (status === "running" || status === "queued" || status === "pending_validation") {
    return "border-cyan-400/25 bg-cyan-400/10 text-cyan-700";
  }
  if (status === "failed" || status === "error" || status === "degraded") {
    return "border-rose-400/25 bg-rose-400/10 text-rose-700";
  }
  return "border-white/10 bg-white/5 text-slate-200";
}

function MiniStat({
  label,
  value,
  detail,
  icon: Icon,
}: {
  label: string;
  value: string | number;
  detail: string;
  icon: typeof Activity;
}) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-slate-400">{label}</p>
        <Icon size={17} className="text-cyan-700" />
      </div>
      <p className="mt-3 text-2xl font-semibold text-white">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

function ProgressBar({
  label,
  value,
  detail,
}: {
  label: string;
  value: number;
  detail: string;
}) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div>
      <div className="flex items-center justify-between gap-3 text-xs">
        <span className="font-medium text-slate-300">{label}</span>
        <span className="text-cyan-700">{clamped.toFixed(1)}%</span>
      </div>
      <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-800">
        <div
          className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400 transition-all duration-500"
          style={{ width: `${clamped}%` }}
        />
      </div>
      <p className="mt-2 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

export default function DemoMonitorPage() {
  const { t } = useLanguage();
  const { activeWorkspace, workspaces } = useWorkspace();
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState<string>("all");
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [analysisStatus, setAnalysisStatus] = useState<AnalysisStatus | null>(
    null,
  );
  const [workspaceStatuses, setWorkspaceStatuses] = useState<AnalysisStatus[]>(
    [],
  );
  const [sources, setSources] = useState<Source[]>([]);
  const [runs, setRuns] = useState<AnalysisWorkerRun[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [busySourceId, setBusySourceId] = useState<string | null>(null);
  const [isRunningAnalysis, setIsRunningAnalysis] = useState(false);
  const [isResettingAnalysis, setIsResettingAnalysis] = useState(false);

  const refresh = useCallback(async () => {
    if (!activeWorkspace && workspaces.length === 0) return;

    try {
      setError(null);
      const selectedWorkspace =
        selectedWorkspaceId === "all"
          ? null
          : workspaces.find((workspace) => workspace.id === selectedWorkspaceId) ??
            activeWorkspace;

      const systemStatusPromise = api.status();
      const workspaceStatusPromises = workspaces.map((workspace) =>
        api.workspaces.getAnalysisStatus(workspace.id),
      );

      const systemStatus = await systemStatusPromise;
      const allWorkspaceStatuses = await Promise.all(workspaceStatusPromises);

      let workspaceSources: Source[] = [];
      let analysisRuns: AnalysisWorkerRun[] = [];
      let workspaceAnalysisStatus: AnalysisStatus | null = null;

      if (selectedWorkspace) {
        [workspaceAnalysisStatus, workspaceSources, analysisRuns] =
          await Promise.all([
            api.workspaces.getAnalysisStatus(selectedWorkspace.id),
            api.workspaces.getSources(selectedWorkspace.id),
            api.workspaces.getAnalysisRuns(selectedWorkspace.id, 10),
          ]);
      } else {
        const [allSources, runsByWorkspace] = await Promise.all([
          api.sources.list(),
          Promise.all(
            workspaces.map((workspace) =>
              api.workspaces.getAnalysisRuns(workspace.id, 5),
            ),
          ),
        ]);
        workspaceSources = allSources;
        analysisRuns = runsByWorkspace
          .flat()
          .sort(
            (a, b) =>
              new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
          )
          .slice(0, 12);
      }

      setStatus(systemStatus);
      setAnalysisStatus(workspaceAnalysisStatus);
      setWorkspaceStatuses(allWorkspaceStatuses);
      setSources(workspaceSources);
      setRuns(analysisRuns);
      setLastRefresh(new Date());
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not load demo monitor status.",
      );
    }
  }, [activeWorkspace, selectedWorkspaceId, workspaces]);

  useEffect(() => {
    if (
      selectedWorkspaceId !== "all" &&
      workspaces.length > 0 &&
      !workspaces.some((workspace) => workspace.id === selectedWorkspaceId)
    ) {
      setSelectedWorkspaceId("all");
    }
  }, [selectedWorkspaceId, workspaces]);

  useEffect(() => {
    refresh();
    const id = window.setInterval(refresh, 3000);
    return () => window.clearInterval(id);
  }, [refresh]);

  const selectedWorkspace = useMemo<Workspace | null>(
    () =>
      selectedWorkspaceId === "all"
        ? null
        : workspaces.find((workspace) => workspace.id === selectedWorkspaceId) ??
          activeWorkspace,
    [activeWorkspace, selectedWorkspaceId, workspaces],
  );

  const aggregateAnalysisStatus = useMemo(
    () => ({
      total_comments:
        selectedWorkspaceId === "all"
          ? (status?.analysis.processed_comments ?? 0) +
            (status?.analysis.pending_comments ?? 0)
          : analysisStatus?.total_comments ?? 0,
      processed_comments:
        selectedWorkspaceId === "all"
          ? status?.analysis.processed_comments ?? 0
          : analysisStatus?.processed_comments ?? 0,
      pending_comments:
        selectedWorkspaceId === "all"
          ? status?.analysis.pending_comments ?? 0
          : analysisStatus?.pending_comments ?? 0,
    }),
    [analysisStatus, selectedWorkspaceId, status],
  );

  const activeRun = useMemo(() => {
    const workspaceActive = analysisStatus?.active_run;
    if (workspaceActive) return workspaceActive;
    return runs.find((run) => run.status === "running" || run.status === "queued");
  }, [analysisStatus, runs]);

  const overallAnalysisPct = aggregateAnalysisStatus.total_comments
    ? (aggregateAnalysisStatus.processed_comments /
        aggregateAnalysisStatus.total_comments) *
      100
    : 0;
  const activeRunTotal = activeRun
    ? activeRun.processed_count + aggregateAnalysisStatus.pending_comments
    : 0;
  const activeRunPct =
    activeRun && activeRunTotal > 0
      ? (activeRun.processed_count / activeRunTotal) * 100
      : 0;

  const runSourceIngestion = async (sourceId: string) => {
    const source = sources.find((item) => item.id === sourceId);
    const workspaceId = source?.workspace_id ?? selectedWorkspace?.id;
    if (!workspaceId) return;

    setBusySourceId(sourceId);
    try {
      await api.workspaces.runSourceIngestion(workspaceId, sourceId);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start ingestion.");
    } finally {
      setBusySourceId(null);
    }
  };

  const runAnalysis = async () => {
    if (!selectedWorkspace) return;

    setIsRunningAnalysis(true);
    try {
      await api.workspaces.runAnalysis(selectedWorkspace.id);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start analysis.");
    } finally {
      setIsRunningAnalysis(false);
    }
  };

  const resetAndRunAnalysis = async () => {
    if (!selectedWorkspace) return;

    const confirmed = window.confirm(
      `Clear all existing AI analysis for "${selectedWorkspace.name}" and queue a fresh reanalysis? Raw comments and sources will be kept.`,
    );
    if (!confirmed) return;

    setIsResettingAnalysis(true);
    try {
      await api.workspaces.reanalyzeWorkspace(selectedWorkspace.id);
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not reset and queue workspace analysis.",
      );
    } finally {
      setIsResettingAnalysis(false);
    }
  };

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8">
      <section className="rounded-3xl border border-white/10 bg-slate-950/45 p-5 shadow-2xl shadow-cyan-950/10">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.28em] text-cyan-700/70">
              {t("operations", "demoMonitor")}
            </p>
            <h2 className="mt-2 text-2xl font-semibold text-white">
              {t("ingestionMonitor", "demoMonitor")}
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
              {t("monitorDescription", "demoMonitor")}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={selectedWorkspaceId}
              onChange={(event) => setSelectedWorkspaceId(event.target.value)}
              className="rounded-2xl border border-white/10 bg-slate-950/70 px-4 py-2 text-sm font-medium text-slate-100 outline-none focus:border-cyan-300/50"
            >
              <option value="all">{t("allWorkspaces", "demoMonitor")}</option>
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
            {/* <span
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-2 text-sm ${statusClass(
                status?.status ?? "loading",
              )}`}
            > */}
             
            {/* <button
              type="button"
              onClick={refresh}
              className="inline-flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-2 text-sm font-medium text-slate-100 hover:bg-white/10"
            >
              <RefreshCw size={16} />
              Refresh
            </button> */}
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}
      </section>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MiniStat
          label={t("scheduler", "demoMonitor")}
          value={status?.scheduler.running ? "Running" : "Stopped"}
          detail={status?.scheduler.enabled ? "Enabled in backend config" : "Disabled in backend config"}
          icon={Server}
        />
        <MiniStat
          label={t("commentsIngested", "demoMonitor")}
          value={status?.ingestion.comments ?? 0}
          detail={`${status?.ingestion.comments_last_24h ?? 0} in the last 24h`}
          icon={Database}
        />
        <MiniStat
          label={selectedWorkspaceId === "all" ? t("pendingAnalysis", "demoMonitor") : t("workspacePending", "demoMonitor")}
          value={aggregateAnalysisStatus.pending_comments}
          detail={`${aggregateAnalysisStatus.processed_comments} already analyzed${selectedWorkspaceId === "all" ? " globally" : " here"}`}
          icon={Clock3}
        />
        <MiniStat
          label={t("activeWorker", "demoMonitor")}
          value={activeRun ? activeRun.status : "Idle"}
          detail={activeRun ? `${activeRun.processed_count} processed so far` : "No queued or running run"}
          icon={Zap}
        />
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-3xl border border-white/10 bg-white/[0.04] p-5">
          <ProgressBar
            label={
              selectedWorkspaceId === "all"
                ? t("globalCompletion", "demoMonitor")
                : t("workspaceCompletion", "demoMonitor")
            }
            value={overallAnalysisPct}
            detail={`${aggregateAnalysisStatus.processed_comments} of ${aggregateAnalysisStatus.total_comments} comments analyzed`}
          />
        </div>
        <div className="rounded-3xl border border-white/10 bg-white/[0.04] p-5">
          <ProgressBar
            label={t("backlogProgress", "demoMonitor")}
            value={activeRunPct}
            detail={
              activeRun
                ? `${activeRun.processed_count} processed in this run, ${aggregateAnalysisStatus.pending_comments} still pending`
                : "No active run right now"
            }
          />
        </div>
      </section>

      {selectedWorkspaceId === "all" && (
        <section className="rounded-3xl border border-white/10 bg-white/[0.04] p-5">
          <p className="text-xs font-semibold uppercase tracking-[0.24em] text-cyan-700/70">
            {t("workspaces", "demoMonitor")}
          </p>
          <h3 className="mt-2 text-xl font-semibold text-white">
            {t("backlogByWorkspace", "demoMonitor")}
          </h3>
          <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {workspaces.map((workspace) => {
              const item = workspaceStatuses.find(
                (entry) => entry.workspace_id === workspace.id,
              );
              const total = item?.total_comments ?? 0;
              const processed = item?.processed_comments ?? 0;
              const pending = item?.pending_comments ?? 0;
              const pct = total ? (processed / total) * 100 : 0;
              const active = item?.active_run;

              return (
                <button
                  key={workspace.id}
                  type="button"
                  onClick={() => setSelectedWorkspaceId(workspace.id)}
                  className="rounded-2xl border border-white/10 bg-slate-950/40 p-4 text-left transition hover:border-cyan-300/40 hover:bg-cyan-400/5"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold text-white">
                        {workspace.name}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {processed} analyzed · {pending} pending
                      </p>
                    </div>
                    {active && (
                      <span className={`rounded-full border px-2.5 py-1 text-xs ${statusClass(active.status)}`}>
                        {active.status}
                      </span>
                    )}
                  </div>
                  <div className="mt-4">
                    <ProgressBar
                      label="Completion"
                      value={pct}
                      detail={`${total} total comments`}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      )}

      <section className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        <div className="rounded-3xl border border-white/10 bg-white/[0.04] p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.24em] text-cyan-700/70">
                {t("sources", "demoMonitor")}
              </p>
              <h3 className="mt-2 text-xl font-semibold text-white">
                {selectedWorkspaceId === "all"
                  ? t("ingestionControlsAcross", "demoMonitor")
                  : t("ingestionControls", "demoMonitor")}
              </h3>
            </div>
            <p className="text-xs text-slate-500">
              Last refreshed {lastRefresh ? formatTime(lastRefresh.toISOString()) : "never"}
            </p>
          </div>

          <div className="mt-5 space-y-3">
            {sources.map((source) => {
              const sourceWorkspace = workspaces.find(
                (workspace) => workspace.id === source.workspace_id,
              );
              return (
              <div
                key={source.id}
                className="rounded-2xl border border-white/10 bg-slate-950/40 p-4"
              >
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="truncate text-sm font-semibold text-white">
                        {source.channel_name ?? source.channel_url}
                      </h4>
                      {selectedWorkspaceId === "all" && sourceWorkspace && (
                        <span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-xs text-slate-300">
                          {sourceWorkspace.name}
                        </span>
                      )}
                      <span className={`rounded-full border px-2.5 py-1 text-xs ${statusClass(source.status)}`}>
                        {source.status.replace("_", " ")}
                      </span>
                      {source.is_due && (
                        <span className="rounded-full border border-amber-400/20 bg-amber-400/10 px-2.5 py-1 text-xs text-amber-700">
                          due now
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-xs text-slate-500">
                      Posts {source.post_count ?? 0} · Comments {source.comment_count ?? 0} · Next ingest {formatTime(source.next_ingest_at)}
                    </p>
                    {source.status_reason && (
                      <p className="mt-2 flex items-center gap-2 text-xs text-rose-700">
                        <AlertTriangle size={14} />
                        {source.status_reason}
                      </p>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={source.status !== "active" || busySourceId === source.id}
                    onClick={() => runSourceIngestion(source.id)}
                    className="inline-flex items-center justify-center gap-2 rounded-2xl border border-cyan-400/20 bg-cyan-400/10 px-4 py-2 text-sm font-semibold text-cyan-700 hover:bg-cyan-400/15 disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    <Play size={15} />
                    {busySourceId === source.id ? "Starting..." : t("runIngest", "demoMonitor")}
                  </button>
                </div>
              </div>
            )})}

            {sources.length === 0 && (
              <div className="rounded-2xl border border-dashed border-white/10 p-6 text-sm text-slate-400">
                No sources in this workspace yet.
              </div>
            )}
          </div>
        </div>

        <div className="rounded-3xl border border-white/10 bg-white/[0.04] p-5">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.24em] text-cyan-700/70">
                Analysis
              </p>
              <h3 className="mt-2 text-xl font-semibold text-white">
                {t("workerRuns", "demoMonitor")}
              </h3>
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <button
                type="button"
                disabled={
                  isResettingAnalysis ||
                  isRunningAnalysis ||
                  selectedWorkspaceId === "all"
                }
                onClick={resetAndRunAnalysis}
                className="inline-flex items-center gap-2 rounded-2xl border border-amber-400/20 bg-amber-400/10 px-4 py-2 text-sm font-semibold text-amber-700 hover:bg-amber-400/15 disabled:cursor-not-allowed disabled:opacity-45"
                title={
                  selectedWorkspaceId === "all"
                    ? "Select one workspace before resetting analysis"
                    : "Clear old model outputs and queue this workspace again"
                }
              >
                <RefreshCw size={15} />
                {selectedWorkspaceId === "all"
                  ? "Select workspace"
                  : isResettingAnalysis
                    ? "Resetting..."
                    : t("resetReanalyze", "demoMonitor")}
              </button>
              <button
                type="button"
                disabled={
                  isRunningAnalysis ||
                  isResettingAnalysis ||
                  selectedWorkspaceId === "all"
                }
                onClick={runAnalysis}
                className="inline-flex items-center gap-2 rounded-2xl border border-emerald-400/20 bg-emerald-400/10 px-4 py-2 text-sm font-semibold text-emerald-700 hover:bg-emerald-400/15 disabled:cursor-not-allowed disabled:opacity-45"
              >
                <Activity size={15} />
                {selectedWorkspaceId === "all"
                  ? "Select workspace"
                  : isRunningAnalysis
                    ? "Queueing..."
                    : t("runAnalysis", "demoMonitor")}
              </button>
            </div>
          </div>

          <div className="mt-5 space-y-3">
            {runs.map((run) => {
              const runWorkspace = workspaces.find(
                (workspace) => workspace.id === run.workspace_id,
              );
              return (
              <div
                key={run.id}
                className="rounded-2xl border border-white/10 bg-slate-950/40 p-4"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full border px-2.5 py-1 text-xs ${statusClass(run.status)}`}>
                      {run.status}
                    </span>
                    {selectedWorkspaceId === "all" && (
                      <span className="text-xs text-slate-500">
                        {runWorkspace?.name ?? run.workspace_name ?? "Unknown workspace"}
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-500">
                    {formatTime(run.created_at)}
                  </span>
                </div>
                <p className="mt-3 text-sm text-slate-300">
                  Processed {run.processed_count} comments
                </p>
                {(run.status === "running" || run.status === "queued") && (
                  <div className="mt-3">
                    <ProgressBar
                      label="Live run progress"
                      value={
                        run.processed_count + aggregateAnalysisStatus.pending_comments > 0
                          ? (run.processed_count /
                              (run.processed_count +
                                aggregateAnalysisStatus.pending_comments)) *
                            100
                          : 0
                      }
                      detail={`${aggregateAnalysisStatus.pending_comments} comments still pending${selectedWorkspaceId === "all" ? " globally" : " in this workspace"}`}
                    />
                  </div>
                )}
                {run.error_message ? (
                  <p className="mt-2 text-xs text-rose-700">{run.error_message}</p>
                ) : (
                  <p className="mt-2 flex items-center gap-2 text-xs text-slate-500">
                    <CheckCircle2 size={14} />
                    {run.completed_at
                      ? `Completed at ${formatTime(run.completed_at)}`
                      : run.started_at
                        ? `Started at ${formatTime(run.started_at)}`
                        : "Waiting for worker claim"}
                  </p>
                )}
              </div>
            )})}

            {runs.length === 0 && (
              <div className="rounded-2xl border border-dashed border-white/10 p-6 text-sm text-slate-400">
                No analysis worker runs yet. Ingest comments or press Run analysis.
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="rounded-3xl border border-white/10 bg-white/[0.04] p-5">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-cyan-700/70">
          {t("schedulerJobs", "demoMonitor")}
        </p>
        <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {(status?.scheduler.jobs ?? []).map((job) => (
            <div key={job.id} className="rounded-2xl border border-white/10 bg-slate-950/40 p-4">
              <p className="text-sm font-semibold text-white">{job.name}</p>
              <p className="mt-2 text-xs text-slate-500">
                Next run {formatTime(job.next_run_time)}
              </p>
            </div>
          ))}
          {status?.scheduler.jobs.length === 0 && (
            <div className="rounded-2xl border border-dashed border-white/10 p-5 text-sm text-slate-400">
              No scheduler jobs reported.
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
