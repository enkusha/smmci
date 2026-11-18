"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  BadgeCheck,
  Database,
  Download,
  Globe2,
  Loader2,
  Pencil,
  Play,
  Plus,
  Trash2,
  X,
} from "@/components/ui/icons";

import { api, Source, SourceInput } from "@/lib/api-client";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useLanguage } from "@/contexts/LanguageContext";
import { ACTIVE_STAGES, SourceProgressBar, useSourcesProgress } from "@/components/source-progress";

type SourceStatus = "active" | "paused" | "error" | "pending_validation";

type SourceItem = {
  id: string;
  name: string;
  platform: string;
  channelUrl: string;
  frequency: string;
  status: SourceStatus;
  lastIngestion: string;
  nextIngestion: string;
  volume: string;
  isDue: boolean;
  statusReason: string | null;
  max_videos_per_run: number;
  max_comments_per_video: number;
  ingest_interval_hours: number;
  isVideo: boolean;
  channelName: string | null;
};

function sourceStatusLabel(source: SourceItem, t?: (key: string, section?: string) => string) {
  if (source.isDue) return t ? t("statusReadyToIngest", "sources") : "ready to ingest";
  if (source.status === "pending_validation") return t ? t("statusValidating", "sources") : "validating";
  const mapping: Record<string, string> = {
    active: t ? t("statusActive", "sources") : "active",
    paused: t ? t("statusPaused", "sources") : "paused",
    error: t ? t("statusError", "sources") : "error",
  };
  return mapping[source.status] || source.status.replace("_", " ");
}

function sourceStatusClass(source: SourceItem) {
  if (source.isDue) return "bg-cyan-400/10 text-cyan-700";
  if (source.status === "active") return "bg-emerald-400/10 text-emerald-700";
  if (source.status === "error") return "bg-rose-400/10 text-rose-700";
  return "bg-amber-400/10 text-amber-700";
}

const defaultForm = {
  platform: "youtube",
  channelUrl: "",
  ingestIntervalHours: 24,
};

function formatTimestamp(value: string | null, t?: (key: string, section?: string) => string) {
  if (!value) return t ? t("notScheduled", "sources") : "Not scheduled";
  try {
    return new Date(value).toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return value;
  }
}

function toSourceItem(source: Source, t?: (key: string, section?: string) => string): SourceItem {
  const comments = source.comment_count ?? 0;
  const everyStr = t ? t("every", "dashboard") : "Every";
  const hourStr = source.ingest_interval_hours === 1
    ? (t ? t("hour", "dashboard") : "hour")
    : (t ? t("hours", "dashboard") : "hours");
  const mentionStr = comments === 1
    ? (t ? t("mention", "sources") : "mention")
    : (t ? t("mentions", "sources") : "mentions");

  return {
    id: source.id,
    name: (source.source_type === "video" ? source.video_title : source.channel_name) || source.channel_url,
    platform: source.platform,
    channelUrl: source.channel_url,
    frequency: `${everyStr} ${source.ingest_interval_hours} ${hourStr}`,
    status: source.status as SourceStatus,
    lastIngestion: source.last_ingested_at
      ? formatTimestamp(source.last_ingested_at, t)
      : (t ? t("never", "sources") : "Never"),
    nextIngestion: source.next_ingest_at
      ? formatTimestamp(source.next_ingest_at, t)
      : source.status === "pending_validation"
        ? (t ? t("afterValidation", "sources") : "After validation")
        : (t ? t("notScheduled", "sources") : "Not scheduled"),
    volume: `${comments} ${mentionStr}`,
    isDue: Boolean(source.is_due),
    statusReason: source.status_reason,
    max_videos_per_run: source.max_videos_per_run ?? 5,
    max_comments_per_video: source.max_comments_per_video ?? 50,
    ingest_interval_hours: source.ingest_interval_hours ?? 24,
    isVideo: source.source_type === "video",
    channelName: source.channel_name,
  };
}

export default function SourcesPage() {
  const { activeWorkspace, isLoading: workspaceLoading } = useWorkspace();
  const { t } = useLanguage();
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [formState, setFormState] = useState(defaultForm);
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [runningSourceId, setRunningSourceId] = useState<string | null>(null);
  const [analyseBusy, setAnalyseBusy] = useState(false);
  const { progress, reload: reloadProgress, boost } = useSourcesProgress(activeWorkspace?.id);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Edit-limits modal state
  const [editingSource, setEditingSource] = useState<SourceItem | null>(null);
  const [editForm, setEditForm] = useState({ max_videos_per_run: 5, max_comments_per_video: 50, ingest_interval_hours: 24 });
  const [isEditSubmitting, setIsEditSubmitting] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  // Fetch sources when workspace changes
  const loadSources = useCallback(async () => {
    if (!activeWorkspace) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await api.workspaces.getSources(activeWorkspace.id);
      setSources(data.map((item) => toSourceItem(item, t)));
    } catch (err) {
      console.error("Failed to load sources:", err);
      setError(err instanceof Error ? err.message : "Failed to load sources.");
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace, t]);

  useEffect(() => {
    loadSources();
  }, [loadSources]);

  // While a link is being validated, refresh the list so the resolved
  // channel/video name appears without reloading the page.
  const hasValidating = sources.some((s) => s.status === "pending_validation");
  useEffect(() => {
    if (!hasValidating) return;
    boost();
    const id = setInterval(loadSources, 3000);
    return () => clearInterval(id);
  }, [hasValidating, loadSources, boost]);

  // When a source finishes running, refresh its counts and timestamps.
  const previouslyActive = useRef<Set<string>>(new Set());
  useEffect(() => {
    const nowActive = new Set(
      Object.values(progress)
        .filter((p) => ACTIVE_STAGES.includes(p.stage))
        .map((p) => p.source_id),
    );
    const finished = [...previouslyActive.current].some((id) => !nowActive.has(id));
    previouslyActive.current = nowActive;
    if (finished) {
      const id = setTimeout(loadSources, 0);
      return () => clearTimeout(id);
    }
  }, [progress, loadSources]);

  const analyseNow = async () => {
    if (!activeWorkspace) return;
    setAnalyseBusy(true);
    try {
      await api.workspaces.runAnalysis(activeWorkspace.id);
      boost();
      await reloadProgress();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start analysis.");
    } finally {
      setAnalyseBusy(false);
    }
  };

  const stats = useMemo(() => {
    const activeCount = sources.filter(
      (source) => source.status === "active",
    ).length;
    const dueCount = sources.filter((source) => source.isDue).length;
    return {
      activeCount,
      healthyCount: sources.filter((source) => source.status !== "error")
        .length,
      dueCount,
      coverage:
        sources.length === 0
          ? 0
          : Math.round((activeCount / sources.length) * 100),
    };
  }, [sources]);

  const openDialog = () => {
    setFormState(defaultForm);
    setFormError(null);
    setIsDialogOpen(true);
  };

  const closeDialog = () => setIsDialogOpen(false);

  const handleAddSource = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWorkspace) return;

    setIsSubmitting(true);
    setFormError(null);
    setNotice(null);
    try {
      const newSource = await api.workspaces.addSource(activeWorkspace.id, {
        platform: formState.platform,
        channel_url: formState.channelUrl.trim(),
        ingest_interval_hours: formState.ingestIntervalHours,
      } as SourceInput);

      setSources((current) => [toSourceItem(newSource, t), ...current]);
      boost();
      setNotice(
        newSource.source_type === "video"
          ? t("videoAddedNotice", "sources")
          : t("sourceAddedNotice", "sources"),
      );
      closeDialog();
    } catch (err) {
      console.error("Failed to add source:", err);
      setFormError(err instanceof Error ? err.message : "Failed to add source. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const removeSource = async (id: string) => {
    if (!activeWorkspace) return;

    setError(null);
    setNotice(null);
    try {
      await api.workspaces.removeSource(activeWorkspace.id, id);
      setSources((current) => current.filter((source) => source.id !== id));
      setNotice(t("sourceRemovedNotice", "sources"));
    } catch (err) {
      console.error("Failed to remove source:", err);
      setError(err instanceof Error ? err.message : "Failed to remove source. Please try again.");
    }
  };

  const runSourceNow = async (id: string) => {
    if (!activeWorkspace) return;

    setRunningSourceId(id);
    setError(null);
    setNotice(null);
    try {
      await api.workspaces.runSourceIngestion(activeWorkspace.id, id);
      boost();
      reloadProgress();
      setSources((current) =>
        current.map((source) =>
          source.id === id
            ? {
                ...source,
                isDue: false,
                nextIngestion: t("queuedNow", "sources"),
              }
            : source,
        ),
      );
      setNotice(t("sourceIngestionQueuedNotice", "sources"));
    } catch (err) {
      console.error("Failed to trigger ingestion:", err);
      setError(err instanceof Error ? err.message : "Failed to trigger ingestion. Please try again.");
    } finally {
      setRunningSourceId(null);
    }
  };

  const openEditDialog = (source: SourceItem) => {
    setEditingSource(source);
    setEditForm({
      max_videos_per_run: source.max_videos_per_run,
      max_comments_per_video: source.max_comments_per_video,
      ingest_interval_hours: source.ingest_interval_hours,
    });
    setEditError(null);
  };

  const handleSaveLimits = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWorkspace || !editingSource) return;
    setIsEditSubmitting(true);
    setEditError(null);
    try {
      const updated = await api.workspaces.updateSource(activeWorkspace.id, editingSource.id, {
        max_videos_per_run: editForm.max_videos_per_run,
        max_comments_per_video: editForm.max_comments_per_video,
        ingest_interval_hours: editForm.ingest_interval_hours,
      });
      setSources((current) =>
        current.map((s) => s.id === editingSource.id ? toSourceItem(updated, t) : s),
      );
      setNotice("Source limits updated.");
      setEditingSource(null);
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "Failed to update source.");
    } finally {
      setIsEditSubmitting(false);
    }
  };

  const exportSources = () => {
    const headers = [
      "name",
      "platform",
      "channel_url",
      "status",
      "last_ingestion",
      "next_ingestion",
      "volume",
    ];
    const rows = sources.map((source) => [
      source.name,
      source.platform,
      source.channelUrl,
      sourceStatusLabel(source),
      source.lastIngestion,
      source.nextIngestion,
      source.volume,
    ]);
    const csv = [headers, ...rows]
      .map((row) =>
        row
          .map((value) => `"${String(value).replaceAll('"', '""')}"`)
          .join(","),
      )
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${activeWorkspace?.name ?? "workspace"}-sources.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  if (workspaceLoading) {
    return (
      <div className="dashboard-panel flex min-h-[60vh] items-center justify-center p-6 text-slate-100">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingWorkspace", "sources")}</span>
        </div>
      </div>
    );
  }

  if (!activeWorkspace) {
    return (
      <div className="dashboard-panel p-6 text-center text-slate-200">
        <p className="text-lg font-semibold text-white">
          {t("noWorkspaceSelected", "sources")}
        </p>
        <p className="mt-2 text-sm text-slate-400">
          {t("selectOrCreateWorkspace", "sources")}
        </p>
      </div>
    );
  }

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      <section className="dashboard-panel p-6 sm:p-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("title", "sources")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("trackChannels", "sources")}
            </h2>
            <p className="text-sm leading-7 text-slate-300">
              {t("sourcesExplanation", "sources")}
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={openDialog}
              className="inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] shadow-lg shadow-cyan-500/20"
            >
              <Plus size={16} />
              {t("addSource", "sources")}
            </button>
            <button
              type="button"
              onClick={exportSources}
              disabled={sources.length === 0}
              className="inline-flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-slate-200 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Download size={16} />
              {t("exportList", "sources")}
            </button>
          </div>
        </div>
      </section>

      {(notice || error) && (
        <section
          className={`rounded-2xl border px-5 py-4 text-sm ${
            error
              ? "border-rose-400/30 bg-rose-500/10 text-rose-700"
              : "border-emerald-400/30 bg-emerald-500/10 text-emerald-700"
          }`}
        >
          {error ?? notice}
        </section>
      )}

      <section className="grid min-w-0 gap-4 md:grid-cols-3">
        {[
          {
            label: t("statusActive", "sources"),
            value: String(stats.activeCount),
            icon: Database,
          },
          {
            label: t("readyToIngest", "sources"),
            value: String(stats.dueCount),
            icon: BadgeCheck,
          },
          { label: t("coverage", "sources"), value: `${stats.coverage}%`, icon: Globe2 },
        ].map((stat) => {
          const Icon = stat.icon;

          return (
            <div key={stat.label} className="dashboard-panel-soft min-w-0 p-5">
              <div className="flex items-center justify-between gap-3">
                <p className="min-w-0 break-words text-sm text-slate-400">{stat.label}</p>
                <Icon size={18} className="text-cyan-700" />
              </div>
              <div className="mt-4 text-2xl font-medium text-white">
                {stat.value}
              </div>
            </div>
          );
        })}
      </section>

      <section className="dashboard-panel overflow-hidden">
        <div className="border-b border-white/10 px-6 py-4">
          <h3 className="text-lg font-medium text-white">{t("connectedSources", "sources")}</h3>
        </div>
        <div className="p-6">
          {isLoading && (
            <div className="flex items-center justify-center gap-3 py-12 text-slate-400">
              <Loader2 size={18} className="animate-spin text-cyan-700" />
              Loading sources...
            </div>
          )}

          {!isLoading && sources.length === 0 && (
            <div className="py-12 text-center">
              <p className="text-base font-medium text-white">No sources yet</p>
              <p className="mt-2 text-sm text-slate-400">
                Add a YouTube channel URL to start ingesting posts and comments.
              </p>
              <button
                type="button"
                onClick={openDialog}
                className="mt-5 inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff]"
              >
                <Plus size={16} />
                Add first source
              </button>
            </div>
          )}

          {!isLoading && sources.length > 0 && (
            <div className="grid min-w-0 gap-4 lg:grid-cols-2">
              {sources.map((source) => (
                <div
                  key={source.id}
                  className="min-w-0 rounded-2xl border border-white/10 bg-white/5 p-4 text-slate-200"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="break-words text-sm font-semibold text-white">
                        {source.name}
                      </p>
                      <p className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                        <span>{source.platform}</span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                            source.isVideo
                              ? "border-amber-400/30 bg-amber-400/10 text-amber-700"
                              : "border-cyan-400/30 bg-cyan-400/10 text-cyan-700"
                          }`}
                        >
                          {source.isVideo ? t("typeVideo", "sources") : t("typeChannel", "sources")}
                        </span>
                        {source.isVideo && source.channelName && <span>· {source.channelName}</span>}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${sourceStatusClass(source)}`}
                    >
                      {sourceStatusLabel(source)}
                    </span>
                  </div>

                  <div className="mt-4 grid gap-3 text-xs text-slate-400">
                    <div className="flex items-center justify-between gap-3">
                      <span>{source.isVideo ? t("videoLabel", "sources") : "Channel"}</span>
                      <span
                        className="min-w-0 max-w-[70%] break-words text-right text-slate-200"
                        title={source.channelUrl}
                      >
                        {source.channelUrl}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span>Cadence</span>
                      <span className="text-right text-slate-200">{source.frequency}</span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span>Last ingest</span>
                      <span className="text-right text-slate-200">{source.lastIngestion}</span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span>Next ingest</span>
                      <span className="text-right text-slate-200">{source.nextIngestion}</span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span>Volume</span>
                      <span className="text-right text-slate-200">{source.volume}</span>
                    </div>
                  </div>

                  {source.status !== "error" && (
                    <SourceProgressBar
                      progress={progress[source.id]}
                      validating={source.status === "pending_validation"}
                      onAnalyseNow={analyseNow}
                      analyseBusy={analyseBusy}
                    />
                  )}

                  {source.statusReason && (
                    <p className="mt-3 text-xs text-rose-700/80">
                      {source.statusReason}
                    </p>
                  )}

                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => runSourceNow(source.id)}
                      disabled={
                        source.status !== "active" ||
                        runningSourceId === source.id ||
                        progress[source.id]?.stage === "queued" ||
                        progress[source.id]?.stage === "collecting"
                      }
                      className="inline-flex items-center gap-2 rounded-full border border-cyan-300/20 bg-cyan-400/10 px-3 py-2 text-xs font-medium text-cyan-700 hover:bg-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {runningSourceId === source.id ? (
                        <Loader2 size={14} className="animate-spin" />
                      ) : (
                        <Play size={14} />
                      )}
                      {t("runNow", "sources")}
                    </button>
                    <button
                      type="button"
                      onClick={() => openEditDialog(source)}
                      className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-white/10"
                    >
                      <Pencil size={14} />
                      Edit limits
                    </button>
                    <button
                      type="button"
                      onClick={() => removeSource(source.id)}
                      className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-rose-400/10 hover:text-rose-700"
                    >
                      <Trash2 size={14} />
                      {t("remove", "sources")}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {isDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 px-4 backdrop-blur-sm">
          <div className="dashboard-panel max-h-[92vh] w-full max-w-2xl overflow-y-auto p-6">
            <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
              <div>
                <p className="section-label">{t("newSource", "sources")}</p>
                <h3 className="mt-2 text-2xl font-semibold text-white">
                  {t("addMonitoredChannel", "sources")}
                </h3>
              </div>
              <button
                type="button"
                onClick={closeDialog}
                className="rounded-full border border-white/10 bg-white/5 p-2 text-slate-200"
                aria-label="Close source form"
              >
                <X size={18} />
              </button>
            </div>

            <form
              className="mt-6 grid gap-4 md:grid-cols-2"
              onSubmit={handleAddSource}
            >
              <label className="space-y-2 text-sm text-slate-300">
                <span>{t("platformLabel", "sources")}</span>
                <select
                  value={formState.platform}
                  disabled
                  onChange={(event) =>
                    setFormState((current) => ({
                      ...current,
                      platform: event.target.value,
                    }))
                  }
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
                >
                  {[
                    { label: "YouTube", value: "youtube" },
                  ].map((platform) => (
                    <option
                      key={platform.value}
                      value={platform.value}
                      className="bg-slate-900"
                    >
                      {platform.label}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-slate-500">
                  {t("youtubeSupportedOnly", "sources")}
                </p>
              </label>

              <label className="space-y-2 text-sm text-slate-300 md:col-span-2">
                <span>{t("youtubeChannelUrl", "sources")}</span>
                <input
                  required
                  value={formState.channelUrl}
                  onChange={(event) =>
                    setFormState((current) => ({
                      ...current,
                      channelUrl: event.target.value,
                    }))
                  }
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
                  placeholder="https://www.youtube.com/@channel  or  https://youtu.be/VIDEO_ID"
                />
                <p className="text-xs text-slate-500">{t("urlHelp", "sources")}</p>
              </label>

              <label className="space-y-2 text-sm text-slate-300">
                <span>{t("pollingCadence", "sources")}</span>
                <input
                  type="number"
                  min={1}
                  value={formState.ingestIntervalHours}
                  onChange={(event) =>
                    setFormState((current) => ({
                      ...current,
                      ingestIntervalHours: Number(event.target.value),
                    }))
                  }
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
                  placeholder="24"
                />
              </label>

              {formError && (
                <p className="rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 md:col-span-2">
                  {formError}
                </p>
              )}

              <div className="flex gap-3 md:col-span-2 md:justify-end">
                <button
                  type="button"
                  onClick={closeDialog}
                  className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-slate-200"
                >
                  {t("cancel", "sources")}
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff]"
                >
                  {isSubmitting ? t("addingButton", "sources") : t("addSource", "sources")}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      {editingSource && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 px-4 backdrop-blur-sm">
          <div className="dashboard-panel max-h-[92vh] w-full max-w-md overflow-y-auto p-6">
            <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
              <div>
                <p className="section-label">Ingestion limits</p>
                <h3 className="mt-2 text-xl font-semibold text-white truncate max-w-xs">
                  {editingSource.name}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setEditingSource(null)}
                className="rounded-full border border-white/10 bg-white/5 p-2 text-slate-200"
                aria-label="Close"
              >
                <X size={18} />
              </button>
            </div>

            <form className="mt-6 space-y-4" onSubmit={handleSaveLimits}>
              <label className={`block space-y-2 text-sm text-slate-300 ${editingSource.isVideo ? "hidden" : ""}`}>
                <span>Videos per run</span>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={editForm.max_videos_per_run}
                  onChange={(e) => setEditForm((f) => ({ ...f, max_videos_per_run: Number(e.target.value) }))}
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
                />
                <p className="text-xs text-slate-500">How many videos to fetch per ingestion run.</p>
              </label>

              <label className="block space-y-2 text-sm text-slate-300">
                <span>Comments per video</span>
                <input
                  type="number"
                  min={1}
                  max={10000}
                  value={editForm.max_comments_per_video}
                  onChange={(e) => setEditForm((f) => ({ ...f, max_comments_per_video: Number(e.target.value) }))}
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
                />
                <p className="text-xs text-slate-500">Max comments fetched per video. Raise this to get more comments.</p>
              </label>

              <label className="block space-y-2 text-sm text-slate-300">
                <span>Polling cadence (hours)</span>
                <input
                  type="number"
                  min={1}
                  value={editForm.ingest_interval_hours}
                  onChange={(e) => setEditForm((f) => ({ ...f, ingest_interval_hours: Number(e.target.value) }))}
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
                />
              </label>

              {editError && (
                <p className="rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-700">
                  {editError}
                </p>
              )}

              <div className="flex gap-3 justify-end pt-2">
                <button
                  type="button"
                  onClick={() => setEditingSource(null)}
                  className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-slate-200"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isEditSubmitting}
                  className="inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-slate-950 disabled:opacity-60"
                >
                  {isEditSubmitting && <Loader2 size={14} className="animate-spin" />}
                  Save
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
