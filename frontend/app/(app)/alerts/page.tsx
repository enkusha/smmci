"use client";

import { FormEvent, useCallback, useMemo, useState, useEffect } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Info,
  Loader2,
  RefreshCw,
  Save,
  Settings2,
  ShieldAlert,
} from "@/components/ui/icons";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useLanguage } from "@/contexts/LanguageContext";
import { api, Alert } from "@/lib/api-client";

const defaultAlertSettings = {
  negative_sentiment_pct: 40,
  low_average_sentiment_score: -0.35,
  spam_pct: 25,
  min_comments: 10,
};

export default function AlertsPage() {
  const {
    activeWorkspace,
    isLoading: workspaceLoading,
    error: workspaceError,
  } = useWorkspace();
  const { t } = useLanguage();
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [acknowledgingId, setAcknowledgingId] = useState<string | null>(null);
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("active");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [alertSettings, setAlertSettings] = useState(defaultAlertSettings);
  const [isLoadingAlertSettings, setIsLoadingAlertSettings] = useState(false);
  const [isSavingAlertSettings, setIsSavingAlertSettings] = useState(false);
  const [alertSettingsMessage, setAlertSettingsMessage] = useState<string | null>(null);
  const [alertSettingsError, setAlertSettingsError] = useState<string | null>(null);

  const fetchAlerts = useCallback(async (showSpinner = true) => {
    if (!activeWorkspace?.id) return;

    if (showSpinner) {
      setIsLoading(true);
    }
    setError(null);
    try {
      const data = await api.alerts.list(activeWorkspace.id);
      setAlerts(data);
      if (data.length > 0 && !selectedId) {
        setSelectedId(data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load alerts");
    } finally {
      setIsLoading(false);
    }
  }, [activeWorkspace?.id, selectedId]);

  useEffect(() => {
    fetchAlerts();
  }, [fetchAlerts]);

  const loadAlertSettings = useCallback(async () => {
    if (!activeWorkspace?.id) {
      setAlertSettings(defaultAlertSettings);
      return;
    }

    setIsLoadingAlertSettings(true);
    setAlertSettingsError(null);
    try {
      const settings = await api.workspaces.getAlertSettings(activeWorkspace.id);
      setAlertSettings({
        negative_sentiment_pct: settings.negative_sentiment_pct,
        low_average_sentiment_score: settings.low_average_sentiment_score,
        spam_pct: settings.spam_pct,
        min_comments: settings.min_comments,
      });
    } catch (err) {
      setAlertSettingsError(
        err instanceof Error ? err.message : "Failed to load alert rules",
      );
    } finally {
      setIsLoadingAlertSettings(false);
    }
  }, [activeWorkspace?.id]);

  useEffect(() => {
    loadAlertSettings();
    setAlertSettingsMessage(null);
  }, [loadAlertSettings]);

  const handleAcknowledge = async (alertId: string) => {
    if (!activeWorkspace) return;
    setAcknowledgingId(alertId);
    try {
      const updated = await api.alerts.acknowledge(activeWorkspace.id, alertId);
      setAlerts((current) =>
        current.map((a) => (a.id === alertId ? updated : a)),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to acknowledge alert",
      );
    } finally {
      setAcknowledgingId(null);
    }
  };

  const handleResolve = async (alertId: string) => {
    if (!activeWorkspace) return;
    setResolvingId(alertId);
    setError(null);
    try {
      const updated = await api.alerts.resolve(activeWorkspace.id, alertId);
      setAlerts((current) =>
        current.map((a) => (a.id === alertId ? updated : a)),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve alert");
    } finally {
      setResolvingId(null);
    }
  };

  const handleSaveAlertSettings = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeWorkspace) return;

    setIsSavingAlertSettings(true);
    setAlertSettingsMessage(null);
    setAlertSettingsError(null);
    try {
      const saved = await api.workspaces.updateAlertSettings(
        activeWorkspace.id,
        alertSettings,
      );
      setAlertSettings({
        negative_sentiment_pct: saved.negative_sentiment_pct,
        low_average_sentiment_score: saved.low_average_sentiment_score,
        spam_pct: saved.spam_pct,
        min_comments: saved.min_comments,
      });
      await fetchAlerts(false);
      setAlertSettingsMessage("Alert rules updated.");
    } catch (err) {
      setAlertSettingsError(
        err instanceof Error ? err.message : "Failed to update alert rules",
      );
    } finally {
      setIsSavingAlertSettings(false);
    }
  };

  const filteredAlerts = useMemo(() => {
    return alerts.filter((alert) => {
      const statusMatches =
        statusFilter === "all" ||
        (statusFilter === "active" && alert.status !== "resolved") ||
        alert.status === statusFilter;
      const severityMatches =
        severityFilter === "all" || alert.severity === severityFilter;
      return statusMatches && severityMatches;
    });
  }, [alerts, severityFilter, statusFilter]);

  const selectedAlert = useMemo(() => {
    return filteredAlerts.find((alert) => alert.id === selectedId) ?? filteredAlerts[0];
  }, [filteredAlerts, selectedId]);

  const alertCounts = {
    new: alerts.filter((alert) => alert.status === "new").length,
    acknowledged: alerts.filter((alert) => alert.status === "acknowledged").length,
    resolved: alerts.filter((alert) => alert.status === "resolved").length,
  };

  const formatDate = (dateStr: string) => {
    try {
      return new Date(dateStr).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return dateStr;
    }
  };

  if (workspaceLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingWorkspace", "sources")}</span>
        </div>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingAlerts", "nav")}</span>
        </div>
      </div>
    );
  }

  if (workspaceError) {
    return (
      <div className="space-y-6">
        <section className="dashboard-panel p-6 sm:p-8">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("alerts", "nav")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("prioritizeSpikes", "alerts")}
            </h2>
          </div>
        </section>
        <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
          {workspaceError.message || "Failed to load workspace"}
        </div>
      </div>
    );
  }

  if (!activeWorkspace) {
    return (
      <div className="space-y-6">
        <section className="dashboard-panel p-6 sm:p-8">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("alerts", "nav")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("prioritizeSpikes", "alerts")}
            </h2>
          </div>
        </section>
        <div className="rounded-2xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-3 text-sm text-cyan-700">
          No workspace selected. Create or select a workspace to view alerts.
        </div>
      </div>
    );
  }

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      <section className="dashboard-panel p-6 sm:p-8">
        <div className="max-w-3xl space-y-3">
          <span className="section-label">{t("alerts", "nav")}</span>
          <h2 className="text-3xl font-medium text-white">
            {t("prioritizeSpikes", "alerts")}
          </h2>
          <p className="text-sm leading-7 text-slate-300">
            {t("monitorAlerts", "alerts")}
          </p>
        </div>
      </section>

      <section className="dashboard-panel p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="grid min-w-0 gap-3 text-sm sm:grid-cols-3">
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <p className="text-slate-400">{t("new", "alerts")}</p>
              <p className="mt-1 text-2xl font-medium text-white">{alertCounts.new}</p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <p className="text-slate-400">{t("acknowledged", "alerts")}</p>
              <p className="mt-1 text-2xl font-medium text-white">{alertCounts.acknowledged}</p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <p className="text-slate-400">{t("resolved", "alerts")}</p>
              <p className="mt-1 text-2xl font-medium text-white">{alertCounts.resolved}</p>
            </div>
          </div>
          <div className="flex w-full flex-wrap gap-3 lg:w-auto lg:justify-end">
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white outline-none"
            >
              <option value="active" className="bg-slate-900">{t("activeAlerts", "alerts")}</option>
              <option value="all" className="bg-slate-900">{t("allStatuses", "alerts")}</option>
              <option value="new" className="bg-slate-900">{t("new", "alerts")}</option>
              <option value="acknowledged" className="bg-slate-900">{t("acknowledged", "alerts")}</option>
              <option value="resolved" className="bg-slate-900">{t("resolved", "alerts")}</option>
            </select>
            <select
              value={severityFilter}
              onChange={(event) => setSeverityFilter(event.target.value)}
              className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white outline-none"
            >
              <option value="all" className="bg-slate-900">{t("allSeverities", "alerts")}</option>
              <option value="high" className="bg-slate-900">{t("high", "alerts")}</option>
              <option value="medium" className="bg-slate-900">{t("medium", "alerts")}</option>
              <option value="low" className="bg-slate-900">{t("low", "alerts")}</option>
            </select>
            <button
              type="button"
              onClick={() => fetchAlerts(false)}
              className="inline-flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-slate-200 hover:bg-white/10"
            >
              <RefreshCw size={16} />
              {t("refresh", "nav")}
            </button>
          </div>
        </div>
      </section>

      <form onSubmit={handleSaveAlertSettings} className="dashboard-panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <span className="section-label">{t("alertRules", "alerts")}</span>
            <h3 className="mt-3 text-xl font-medium text-white">
              {t("sentimentSpamThresholds", "alerts")}
            </h3>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">
              {t("rulesExplanation", "alerts")}
            </p>
          </div>
          <Settings2 className="text-cyan-700" size={20} />
        </div>

        <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t("negativeSentimentPct", "alerts")}</span>
            <input
              type="number"
              min={0}
              max={100}
              step={1}
              value={alertSettings.negative_sentiment_pct}
              disabled={isLoadingAlertSettings}
              onChange={(event) =>
                setAlertSettings((current) => ({
                  ...current,
                  negative_sentiment_pct: Number(event.target.value),
                }))
              }
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none focus:border-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            />
            <p className="text-xs text-slate-500">
              {t("negativePctExplanation", "alerts")}
            </p>
          </label>

          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t("avgSentimentScore", "alerts")}</span>
            <input
              type="number"
              min={-1}
              max={1}
              step={0.05}
              value={alertSettings.low_average_sentiment_score}
              disabled={isLoadingAlertSettings}
              onChange={(event) =>
                setAlertSettings((current) => ({
                  ...current,
                  low_average_sentiment_score: Number(event.target.value),
                }))
              }
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none focus:border-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            />
            <p className="text-xs text-slate-500">
              {t("avgScoreExplanation", "alerts")}
            </p>
          </label>

          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t("spamPctLabel", "alerts")}</span>
            <input
              type="number"
              min={0}
              max={100}
              step={1}
              value={alertSettings.spam_pct}
              disabled={isLoadingAlertSettings}
              onChange={(event) =>
                setAlertSettings((current) => ({
                  ...current,
                  spam_pct: Number(event.target.value),
                }))
              }
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none focus:border-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            />
            <p className="text-xs text-slate-500">
              {t("spamPctExplanation", "alerts")}
            </p>
          </label>

          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t("minCommentsLabel", "alerts")}</span>
            <input
              type="number"
              min={1}
              step={1}
              value={alertSettings.min_comments}
              disabled={isLoadingAlertSettings}
              onChange={(event) =>
                setAlertSettings((current) => ({
                  ...current,
                  min_comments: Number(event.target.value),
                }))
              }
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none focus:border-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            />
            <p className="text-xs text-slate-500">
              {t("minCommentsExplanation", "alerts")}
            </p>
          </label>
        </div>

        {alertSettingsMessage && (
          <p className="mt-4 text-sm text-emerald-700">{alertSettingsMessage}</p>
        )}
        {alertSettingsError && (
          <p className="mt-4 text-sm text-red-400">{alertSettingsError}</p>
        )}

        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="submit"
            disabled={isSavingAlertSettings || isLoadingAlertSettings}
            className="inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 transition-colors hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSavingAlertSettings ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Save size={16} />
            )}
            {isSavingAlertSettings ? t("saving", "alerts") : t("saveAlertRules", "alerts")}
          </button>
          <button
            type="button"
            onClick={() => setAlertSettings(defaultAlertSettings)}
            disabled={isSavingAlertSettings || isLoadingAlertSettings}
            className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-slate-200 hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {t("resetDefaults", "alerts")}
          </button>
        </div>
      </form>

      {error && (
        <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {alerts.length === 0 ? (
        <div className="dashboard-panel p-8 text-center">
          <ShieldAlert size={48} className="mx-auto mb-4 text-slate-500" />
          <h3 className="text-xl font-medium text-white">{t("noActiveAlertsTitle", "alerts")}</h3>
          <p className="mt-2 text-sm text-slate-400">
            {t("allCaughtUp", "alerts")}
          </p>
        </div>
      ) : filteredAlerts.length === 0 ? (
        <div className="dashboard-panel p-8 text-center">
          <ShieldAlert size={48} className="mx-auto mb-4 text-slate-500" />
          <h3 className="text-xl font-medium text-white">{t("noAlertsMatchFilters", "alerts")}</h3>
          <p className="mt-2 text-sm text-slate-400">
            {t("adjustFiltersAlerts", "alerts")}
          </p>
        </div>
      ) : (
        <section className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
          <div className="dashboard-panel min-w-0 p-6">
            <div className="flex items-center gap-3 border-b border-white/10 pb-4">
              <ShieldAlert className="text-cyan-700" size={18} />
              <h3 className="text-xl font-medium text-white">
                {t("activeQueue", "alerts")}
              </h3>
            </div>

            <div className="mt-5 space-y-4">
              {filteredAlerts.map((alert) => {
                const active = alert.id === selectedId;
                const isAcknowledged =
                  alert.status === "acknowledged" ||
                  alert.status === "resolved";

                return (
                  <button
                    key={alert.id}
                    type="button"
                    onClick={() => setSelectedId(alert.id)}
                    className={`w-full min-w-0 rounded-3xl border p-4 text-left transition-all ${active ? "border-cyan-400/30 bg-cyan-400/10" : "border-white/10 bg-white/5 hover:bg-white/8"}`}
                  >
                    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="flex min-w-0 gap-3">
                        <div className="mt-0.5">
                          {alert.severity === "high" ? (
                            <AlertTriangle
                              size={18}
                              className="text-rose-700"
                            />
                          ) : alert.severity === "medium" ? (
                            <AlertTriangle
                              size={18}
                              className="text-amber-700"
                            />
                          ) : (
                            <Info size={18} className="text-sky-700" />
                          )}
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <h4 className="min-w-0 break-words font-medium text-white">
                              {alert.title}
                            </h4>
                            <span
                              className={`rounded-full px-2.5 py-1 text-xs font-semibold ${isAcknowledged ? "bg-emerald-400/10 text-emerald-700" : "bg-white/8 text-slate-300"}`}
                            >
                              {alert.status}
                            </span>
                          </div>
                          <p className="mt-2 text-sm leading-6 text-slate-300">
                            {alert.message}
                          </p>
                          <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-400">
                            <span className="inline-flex items-center gap-1.5">
                              <Clock3 size={12} />
                              {formatDate(alert.created_at)}
                            </span>
                            {alert.source && (
                              <span>Source: {alert.source}</span>
                            )}
                          </div>
                        </div>
                      </div>
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-semibold ${
                          alert.severity === "high"
                            ? "bg-rose-400/10 text-rose-700"
                            : alert.severity === "medium"
                              ? "bg-amber-400/10 text-amber-700"
                              : "bg-sky-400/10 text-sky-700"
                        }`}
                      >
                        {alert.severity}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {selectedAlert && (
            <div className="dashboard-panel min-w-0 p-6">
              <div className="flex items-center gap-3 border-b border-white/10 pb-4">
                <CheckCircle2 className="text-cyan-700" size={18} />
                <h3 className="text-xl font-medium text-white">
                  {t("selectedAlert", "alerts")}
                </h3>
              </div>

              <div className="mt-5 space-y-4">
                <div className="rounded-3xl border border-white/10 bg-white/5 p-5">
                  <p className="text-sm text-slate-400">{t("alertSummary", "alerts")}</p>
                  <h4 className="mt-2 break-words text-xl font-semibold text-white">
                    {selectedAlert.title}
                  </h4>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs font-semibold uppercase tracking-[0.16em]">
                    <span className="rounded-full bg-white/8 px-3 py-1 text-slate-300">
                      {selectedAlert.status}
                    </span>
                    <span
                      className={`rounded-full px-3 py-1 ${
                        selectedAlert.severity === "high"
                          ? "bg-rose-400/10 text-rose-700"
                          : selectedAlert.severity === "medium"
                            ? "bg-amber-400/10 text-amber-700"
                            : "bg-sky-400/10 text-sky-700"
                      }`}
                    >
                      {selectedAlert.severity}
                    </span>
                    {selectedAlert.source && (
                      <span className="rounded-full bg-cyan-400/10 px-3 py-1 text-cyan-700">
                        {selectedAlert.source}
                      </span>
                    )}
                  </div>
                  <p className="mt-4 break-words text-sm leading-6 text-slate-300">
                    {selectedAlert.detail || selectedAlert.message}
                  </p>
                </div>


                {selectedAlert.status === "new" && (
                  <button
                    type="button"
                    onClick={() => handleAcknowledge(selectedAlert.id)}
                    disabled={acknowledgingId === selectedAlert.id}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 transition-all hover:bg-cyan-300 hover:shadow-cyan-400/30 disabled:opacity-50"
                  >
                    {acknowledgingId === selectedAlert.id ? (
                      <Loader2 size={16} className="animate-spin" />
                    ) : (
                      <CheckCircle2 size={16} />
                    )}
                    {t("markAcknowledged", "alerts")}
                  </button>
                )}
                {selectedAlert.status !== "resolved" && (
                  <button
                    type="button"
                    onClick={() => handleResolve(selectedAlert.id)}
                    disabled={resolvingId === selectedAlert.id}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-emerald-400/30 bg-emerald-400/10 px-4 py-3 font-semibold text-emerald-700 transition-all hover:bg-emerald-400/20 disabled:opacity-50"
                  >
                    {resolvingId === selectedAlert.id ? (
                      <Loader2 size={16} className="animate-spin" />
                    ) : (
                      <CheckCircle2 size={16} />
                    )}
                    {t("markResolved", "alerts")}
                  </button>
                )}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
