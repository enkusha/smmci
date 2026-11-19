"use client";

import { useChartColors } from '@/lib/chart-theme'
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Globe2,
  Layers3,
  Loader2,
  MessageSquareText,
  RefreshCw,
  ShieldAlert,
  Users,
} from "@/components/ui/icons";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useLanguage } from "@/contexts/LanguageContext";
import {
  api,
  AbsaSummary,
  Alert,
  AnalyticsData,
  aspectExamplesNeedFill,
  AspectSentimentExamples,
  AspectSummary,
  deriveAspectExamplesFromComments,
  mergeAspectExamples,
} from "@/lib/api-client";

const dateRangeOptions = ["24h", "7d", "30d", "90d"];
const platformOptions = ["all", "youtube"];

export default function AnalyticsPage() {
  const chart = useChartColors()
  const {
    activeWorkspace,
    isLoading: workspaceLoading,
    error: workspaceError,
  } = useWorkspace();
  const { t, language } = useLanguage();
  const [dateRange, setDateRange] = useState("7d");
  const [platform, setPlatform] = useState("all");
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [aspectExamples, setAspectExamples] = useState<AspectSentimentExamples[]>([]);
  const [aspectSummaries, setAspectSummaries] = useState<AspectSummary[]>([]);
  const [absaSummaries, setAbsaSummaries] = useState<Record<string, AbsaSummary>>({});
  const [summaryLoading, setSummaryLoading] = useState<Record<string, boolean>>({});
  const [summaryErrors, setSummaryErrors] = useState<Record<string, string>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchAnalytics = useCallback(
    async (showInitialLoader = false) => {
      if (!activeWorkspace?.id) return;

      if (showInitialLoader) {
        setIsLoading(true);
      } else {
        setIsRefreshing(true);
      }
      setError(null);
      try {
        const [data, alertData] = await Promise.all([
          api.workspaces.getAnalytics(activeWorkspace.id, {
            window: dateRange,
            platform,
          }),
          api.alerts.list(activeWorkspace.id),
        ]);
        const [summariesResult, examplesResult] = await Promise.allSettled([
          api.workspaces.getAspectSummaries(activeWorkspace.id),
          api.workspaces.getAspectExamples(activeWorkspace.id),
        ]);
        const summaries =
          summariesResult.status === "fulfilled" ? summariesResult.value : [];
        let examples =
          examplesResult.status === "fulfilled" ? examplesResult.value : [];

        const aspectIds = [...new Set(summaries.map((item) => item.aspect_id))];
        if (aspectExamplesNeedFill(aspectIds, examples)) {
          const commentPages = await Promise.all([
            api.comments.list(activeWorkspace.id, {
              page: 1,
              limit: 100,
              sort: "confidence",
            }),
            api.comments.list(activeWorkspace.id, {
              page: 1,
              limit: 100,
              sort: "recent",
            }),
            api.comments.list(activeWorkspace.id, {
              page: 1,
              limit: 100,
              sentiment: "negative",
              sort: "confidence",
            }),
          ]);
          examples = mergeAspectExamples(
            examples,
            deriveAspectExamplesFromComments(
              commentPages.flatMap((page) => page.data),
            ),
          );
        }

        setAnalytics(data);
        setAlerts(alertData);
        setAspectSummaries(summaries);
        setAspectExamples(examples);

        // Fetch existing ABSA summaries for each source (ignore 404s silently)
        const sourceIds = data.sources.map((s) => s.source_id);
        if (sourceIds.length > 0) {
          const absa = await Promise.allSettled(
            sourceIds.map((sid) =>
              api.workspaces.getAbsaSummary(activeWorkspace.id, sid),
            ),
          );
          const newAbsa: Record<string, AbsaSummary> = {};
          absa.forEach((result, i) => {
            if (result.status === "fulfilled") {
              newAbsa[sourceIds[i]] = result.value;
            }
          });
          setAbsaSummaries(newAbsa);
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load analytics",
        );
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [activeWorkspace?.id, dateRange, platform],
  );

  useEffect(() => {
    fetchAnalytics(analytics === null);
  }, [fetchAnalytics]);

  const handleGenerateSummary = async (sourceId: string) => {
    if (!activeWorkspace?.id) return;
    setSummaryLoading((prev) => ({ ...prev, [sourceId]: true }));
    setSummaryErrors((prev) => ({ ...prev, [sourceId]: "" }));
    try {
      const summary = await api.workspaces.generateAbsaSummary(
        activeWorkspace.id,
        sourceId,
      );
      setAbsaSummaries((prev) => ({ ...prev, [sourceId]: summary }));
    } catch (err) {
      setSummaryErrors((prev) => ({
        ...prev,
        [sourceId]: err instanceof Error ? err.message : "Could not generate the summary.",
      }));
    } finally {
      setSummaryLoading((prev) => ({ ...prev, [sourceId]: false }));
    }
  };

  if (workspaceLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingWorkspace", "analytics")}</span>
        </div>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingAnalytics", "analytics")}</span>
        </div>
      </div>
    );
  }

  if (workspaceError) {
    return (
      <div className="space-y-6">
        <section className="dashboard-panel p-6 sm:p-8">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("analytics", "nav")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("sentimentShifts", "analytics")}
            </h2>
          </div>
        </section>
        <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
          {workspaceError.message || t("failedLoadWorkspace", "analytics")}
        </div>
      </div>
    );
  }

  if (!activeWorkspace) {
    return (
      <div className="space-y-6">
        <section className="dashboard-panel p-6 sm:p-8">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("analytics", "nav")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("sentimentShifts", "analytics")}
            </h2>
          </div>
        </section>
        <div className="rounded-2xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-3 text-sm text-cyan-700">
          {t("noWorkspaceSelected", "analytics")}
        </div>
      </div>
    );
  }

  if (error || !analytics) {
    return (
      <div className="space-y-6">
        <section className="dashboard-panel p-6 sm:p-8">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("analytics", "nav")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("sentimentShifts", "analytics")}
            </h2>
          </div>
        </section>
        <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
          {error || t("failedLoadAnalytics", "analytics")}
        </div>
      </div>
    );
  }

  const examplesByAspect = Object.fromEntries(
    aspectExamples.map((item) => [item.aspect_id, item]),
  );
  const aspectRollups = Object.values(
    aspectSummaries.reduce<
      Record<
        string,
        {
          aspectId: string;
          name: string;
          total: number;
          positive: number;
          neutral: number;
          negative: number;
          weightedScore: number;
          sources: Array<{
            name: string;
            total: number;
            positive: number;
            neutral: number;
            negative: number;
            avgScore: number;
          }>;
        }
      >
    >((acc, summary) => {
      const current =
        acc[summary.aspect_id] ??
        {
          aspectId: summary.aspect_id,
          name: summary.aspect_name,
          total: 0,
          positive: 0,
          neutral: 0,
          negative: 0,
          weightedScore: 0,
          sources: [],
        };
      const mentions = summary.total_mentions ?? 0;
      current.total += mentions;
      current.positive += summary.positive_count ?? 0;
      current.neutral += summary.neutral_count ?? 0;
      current.negative += summary.negative_count ?? 0;
      current.weightedScore += (summary.avg_score ?? 0) * mentions;
      current.sources.push({
        name: summary.channel_name ?? "Unknown source",
        total: mentions,
        positive: summary.positive_count ?? 0,
        neutral: summary.neutral_count ?? 0,
        negative: summary.negative_count ?? 0,
        avgScore: summary.avg_score ?? 0,
      });
      acc[summary.aspect_id] = current;
      return acc;
    }, {}),
  )
    .map((aspect) => ({
      ...aspect,
      examples: examplesByAspect[aspect.aspectId],
      avgScore: aspect.total > 0 ? aspect.weightedScore / aspect.total : 0,
      positivePct:
        aspect.total > 0 ? Math.round((aspect.positive / aspect.total) * 1000) / 10 : 0,
      negativePct:
        aspect.total > 0 ? Math.round((aspect.negative / aspect.total) * 1000) / 10 : 0,
    }))
    .sort((a, b) => b.total - a.total);
  const overview = analytics.overview;
  const sentimentByLabel = Object.fromEntries(
    analytics.sentiment_breakdown.map((item) => [
      item.label.toLowerCase(),
      item.value,
    ]),
  );
  const activeAlertCount = overview.active_alerts;
  const topAspect = aspectRollups[0];

  const stats = [
    {
      label: t("totalComments", "analytics"),
      value: overview.total_comments.toLocaleString(),
      helper: `${overview.analyzed_comments.toLocaleString()} ${t("analyzed", "analytics")}`,
      icon: MessageSquareText,
    },
    {
      label: t("analysisCoverage", "analytics"),
      value: `${overview.analysis_coverage_pct}%`,
      helper: `${overview.pending_comments.toLocaleString()} ${t("pending", "analytics")}`,
      icon: Activity,
    },
    {
      label: t("negativeShare", "analytics"),
      value: `${sentimentByLabel.negative ?? 0}%`,
      helper: `${overview.negative_count.toLocaleString()} ${t("analyzed", "analytics")} ${t("comments", "analytics").toLowerCase()}`,
      icon: ShieldAlert,
    },
    {
      label: t("activeAlerts", "dashboard"),
      value: activeAlertCount.toLocaleString(),
      helper: t("unresolvedAlertTriage", "analytics"),
      icon: BarChart3,
    },
    {
      label: t("avgSentiment", "analytics"),
      value: `${overview.average_sentiment_score > 0 ? "+" : ""}${overview.average_sentiment_score}`,
      helper: t("avgSentimentScale", "analytics"),
      icon: Globe2,
    },
    {
      label: t("spamQuality", "analytics"),
      value: `${overview.spam_pct}%`,
      helper: `${overview.spam_count.toLocaleString()} ${t("flaggedComments", "analytics")}`,
      icon: ShieldAlert,
    },
    {
      label: t("uniqueCommenters", "analytics"),
      value: overview.unique_commenters.toLocaleString(),
      helper: t("uniqueWritersIdentity", "analytics"),
      icon: Users,
    },
    {
      label: topAspect ? t("topAspect", "analytics") : t("aspectsScored", "analytics"),
      value: topAspect ? topAspect.name : String(overview.aspects_scored),
      helper: topAspect ? `${topAspect.total.toLocaleString()} ${t("scoredMentions", "analytics")}` : t("brandDimensionsWithData", "analytics"),
      icon: Layers3,
    },
  ];

  const trendValues = analytics.trend.map((point) => point.value);
  const maxTrendValue = Math.max(...trendValues, 1);
  const hasTrendData = trendValues.some((value) => value > 0);
  const trendChartData = analytics.trend.map((point) => ({
    label: point.label,
    comments: point.value,
  }));
  const sentimentChartData = analytics.sentiment_breakdown.map((segment) => ({
    label: segment.label,
    value: segment.value,
  }));
  const topicChartData = analytics.topics.map((topic) => ({
    topic: topic.name,
    share: topic.share,
    mentions: topic.mentions,
  }));
  const topicChartHeight = Math.max(320, topicChartData.length * 42);
  const sourceChartData = analytics.sources.map((source) => ({
    source: source.channel_name ?? "Unknown source",
    comments: source.total_comments,
    analyzed: source.analyzed_comments,
    negative: source.negative_count,
    avg: source.average_sentiment_score,
  }));
  const aspectChartData = analytics.aspects.map((aspect) => ({
    aspect: aspect.aspect_name,
    positive: aspect.positive_pct,
    negative: aspect.negative_pct,
    mentions: aspect.total_mentions,
    score: aspect.avg_score,
  }));

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      <section className="dashboard-panel p-6 sm:p-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-3xl space-y-3">
            <span className="section-label">{t("analytics", "nav")}</span>
            <h2 className="text-3xl font-medium text-white">
              {t("sentimentShifts", "analytics")}
            </h2>
            <p className="text-sm leading-7 text-slate-300">
              {t("realtimeAnalytics", "analytics")}
            </p>
          </div>
          <div className="rounded-3xl border border-white/10 bg-white/5 p-4 text-sm text-slate-300">
            <div className="flex items-center gap-3">
              <span>
                {t("showing", "analytics")}{" "}
                <span className="font-semibold text-white">
                  {dateRange.replace("d", ` ${language === "am" ? "ቀን" : "d"}`).replace("h", ` ${language === "am" ? "ሰዓት" : "h"}`)}
                </span>{" "}
                {t("across", "analytics")}{" "}
                <span className="font-semibold text-white capitalize">
                  {platform === "all"
                    ? t("allPlatformsOption", "analytics")
                    : platform === "youtube"
                      ? t("youtubeOption", "analytics")
                      : platform}
                </span>
                .
              </span>
              <button
                type="button"
                onClick={() => fetchAnalytics(false)}
                disabled={isRefreshing}
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10 disabled:opacity-50"
              >
                <RefreshCw size={13} className={isRefreshing ? "animate-spin" : ""} />
                {t("refresh", "analytics")}
              </button>
            </div>
          </div>
        </div>
      </section>

      {isRefreshing && (
        <div className="rounded-2xl border border-cyan-400/20 bg-cyan-400/10 px-4 py-3 text-sm text-cyan-700">
          {t("updatingFilters", "analytics")}
        </div>
      )}

      <section className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => {
          const Icon = stat.icon;

          return (
            <div key={stat.label} className="dashboard-panel-soft min-w-0 p-5">
              <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
                <span className="min-w-0 break-words">{stat.label}</span>
                <Icon size={18} className="text-cyan-700" />
              </div>
              <div className="mt-4 break-words text-2xl font-medium text-white">
                {stat.value}
              </div>
              <p className="mt-2 break-words text-xs text-slate-500">{stat.helper}</p>
            </div>
          );
        })}
      </section>

      <section className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="dashboard-panel min-w-0 p-6">
          <p className="section-label">{t("modelCoverage", "analytics")}</p>
          <h3 className="mt-2 text-xl font-medium text-white">
            {t("analysisReadiness", "analytics")}
          </h3>
          <div className="mt-6 space-y-4">
            {[
              {
                label: t("analyzed", "analytics"),
                value: overview.analyzed_comments,
                pct: overview.analysis_coverage_pct,
                className: "from-cyan-400 to-emerald-400",
              },
              {
                label: t("pending", "analytics"),
                value: overview.pending_comments,
                pct:
                  overview.total_comments > 0
                    ? Math.round((overview.pending_comments / overview.total_comments) * 1000) / 10
                    : 0,
                className: "from-amber-300 to-amber-500",
              },
              {
                label: t("spamQuality", "analytics"),
                value: overview.spam_count,
                pct: overview.spam_pct,
                className: "from-rose-300 to-rose-500",
              },
            ].map((item) => (
              <div key={item.label}>
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-slate-300">{item.label}</span>
                  <span className="text-slate-400">
                    {item.value.toLocaleString()} · {item.pct}%
                  </span>
                </div>
                <div className="mt-2 h-2 rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full bg-gradient-to-r ${item.className}`}
                    style={{ width: `${Math.max(0, Math.min(100, item.pct))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="dashboard-panel min-w-0 p-6">
          <p className="section-label">{t("title", "sources")}</p>
          <h3 className="mt-2 text-xl font-medium text-white">
            {t("sourceContribution", "analytics")}
          </h3>
          <div className="mt-5 h-72 min-w-0 overflow-hidden">
            {sourceChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                {t("noSourceAnalytics", "analytics")}
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={288}>
                <BarChart
                  data={sourceChartData}
                  margin={{ top: 16, right: 18, bottom: 8, left: 0 }}
                >
                  <CartesianGrid stroke={chart.grid} vertical={false} />
                  <XAxis
                    dataKey="source"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: chart.axis, fontSize: 12 }}
                  />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: chart.axis, fontSize: 12 }}
                    allowDecimals={false}
                  />
                  <Tooltip
                    cursor={{ fill: "rgba(249, 115, 22, 0.10)" }}
                    contentStyle={{
                      background: chart.tooltipBg,
                      border: `1px solid ${chart.tooltipBorder}`,
                      borderRadius: 12,
                      color: chart.text,
                    }}
                    formatter={(value, name) => [
                      Number(value).toLocaleString(),
                      name === "comments"
                        ? t("totalComments", "analytics")
                        : name === "analyzed"
                          ? t("analyzed", "analytics")
                          : t("negative", "analytics"),
                    ]}
                    labelStyle={{ color: "#e97316" }}
                  />
                  <Bar dataKey="comments" fill="#e97316" radius={[8, 8, 0, 0]} />
                  <Bar dataKey="analyzed" fill={chart.olive} radius={[8, 8, 0, 0]} />
                  <Bar dataKey="negative" fill="#dc2626" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="mt-4 grid min-w-0 gap-3 md:grid-cols-2">
            {analytics.sources.map((source) => (
              <div
                key={source.source_id}
                className="min-w-0 rounded-2xl border border-white/10 bg-slate-950/35 p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="break-words font-medium text-white">
                      {source.channel_name ?? "Unknown source"}
                    </p>
                    <p className="mt-1 text-xs uppercase tracking-[0.16em] text-slate-500">
                      {source.platform}
                    </p>
                  </div>
                  <span className="rounded-full bg-white/8 px-2.5 py-1 text-xs text-slate-300">
                    {source.average_sentiment_score > 0 ? "+" : ""}
                    {source.average_sentiment_score}
                  </span>
                </div>
                <div className="mt-4 grid gap-2 text-xs text-slate-400 sm:grid-cols-3">
                  <span>{source.total_comments.toLocaleString()} {t("total", "analytics")}</span>
                  <span>{source.analyzed_comments.toLocaleString()} {t("analyzed", "analytics")}</span>
                  <span>{source.negative_count.toLocaleString()} {t("negative", "analytics")}</span>
                </div>
                {/* ABSA narrative summary */}
                {(() => {
                  const summary = absaSummaries[source.source_id];
                  const isLoadingThis = summaryLoading[source.source_id] ?? false;
                  const userRole = (activeWorkspace as any).role as string | undefined;
                  const canGenerate = userRole === "editor" || userRole === "owner";
                  return (
                    <div className="mt-4 border-t border-white/10 pt-4">
                      {summaryErrors[source.source_id] && (
                        <p className="mb-2 text-xs text-rose-700">{summaryErrors[source.source_id]}</p>
                      )}
                      {summary ? (
                        <div className="space-y-2">
                          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-cyan-400">
                            Summary
                          </p>
                          <p className="text-sm leading-6 text-slate-300">
                            {summary.summary}
                          </p>
                          <p className="text-xs text-slate-500">
                            Generated {new Date(summary.generated_at).toLocaleString()}
                            {summary.llm_model ? ` · ${summary.llm_model}` : ""}
                          </p>
                          {canGenerate && (
                            <button
                              type="button"
                              onClick={() => handleGenerateSummary(source.source_id)}
                              disabled={isLoadingThis}
                              className="mt-1 inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-slate-300 hover:bg-white/10 disabled:opacity-50"
                            >
                              {isLoadingThis && (
                                <Loader2 size={12} className="animate-spin" />
                              )}
                              Regenerate
                            </button>
                          )}
                        </div>
                      ) : canGenerate ? (
                        <button
                          type="button"
                          onClick={() => handleGenerateSummary(source.source_id)}
                          disabled={isLoadingThis}
                          className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-400/10 px-3 py-1.5 text-xs text-cyan-700 hover:bg-cyan-400/20 disabled:opacity-50"
                        >
                          {isLoadingThis && (
                            <Loader2 size={12} className="animate-spin" />
                          )}
                          Generate Summary
                        </button>
                      ) : null}
                    </div>
                  );
                })()}
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
        <div className="dashboard-panel min-w-0 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="section-label">{t("filtersTitle", "analytics")}</p>
              <h3 className="mt-2 text-xl font-medium text-white">
                {t("adjustWindow", "analytics")}
              </h3>
            </div>
            <div className="flex flex-wrap gap-3">
              <select
                value={dateRange}
                onChange={(event) => setDateRange(event.target.value)}
                className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white outline-none"
              >
                {dateRangeOptions.map((option) => (
                  <option key={option} value={option} className="bg-slate-900">
                    {t("lastOption", "analytics")} {option.replace("d", ` ${language === "am" ? "ቀን" : "d"}`).replace("h", ` ${language === "am" ? "ሰዓት" : "h"}`)}
                  </option>
                ))}
              </select>
              <select
                value={platform}
                onChange={(event) => setPlatform(event.target.value)}
                className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white outline-none capitalize"
              >
                {platformOptions.map((option) => (
                  <option
                    key={option}
                    value={option}
                    className="bg-slate-900 capitalize"
                  >
                    {option === "all" ? t("allPlatformsOption", "analytics") : option === "youtube" ? t("youtubeOption", "analytics") : option}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <p className="mt-4 text-xs text-slate-500">
            {t("youtubeImplementedExplanation", "analytics")}
          </p>

          <div className="mt-8 space-y-6">
            <div className="min-w-0 rounded-3xl border border-white/10 bg-white/5 p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h4 className="text-base font-medium text-white">
                    {t("sentimentOverTime", "analytics")}
                  </h4>
                  <p className="mt-1 text-xs text-slate-400">
                    {t("dailyVolumeWindow", "analytics")}
                  </p>
                </div>
                <span className="rounded-full border border-white/10 bg-slate-950/60 px-3 py-1 text-xs text-slate-300">
                  {t("peak", "analytics")} {maxTrendValue.toLocaleString()}
                </span>
              </div>

              <div className="mt-5 h-72 w-full min-w-0 overflow-hidden">
                {!hasTrendData ? (
                  <div className="flex h-full w-full items-center justify-center text-sm text-slate-400">
                    {t("noTrendData", "analytics")}
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height={288}>
                    <LineChart
                      data={trendChartData}
                      margin={{ top: 18, right: 18, bottom: 8, left: 0 }}
                    >
                      <CartesianGrid
                        stroke={chart.grid}
                        vertical={false}
                      />
                      <XAxis
                        dataKey="label"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: chart.axis, fontSize: 12 }}
                      />
                      <YAxis
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: chart.axis, fontSize: 12 }}
                        width={52}
                        allowDecimals={false}
                      />
                      <Tooltip
                        cursor={{ stroke: "rgba(249, 115, 22, 0.22)" }}
                        contentStyle={{
                          background: chart.tooltipBg,
                          border: `1px solid ${chart.tooltipBorder}`,
                          borderRadius: 12,
                          color: chart.text,
                        }}
                        formatter={(value) => [
                          Number(value).toLocaleString(),
                          t("comments", "analytics"),
                        ]}
                        labelStyle={{ color: "#e97316" }}
                      />
                      <Line
                        type="monotone"
                        dataKey="comments"
                        stroke="#e97316"
                        strokeWidth={3}
                        dot={{ r: 4, fill: chart.tooltipBg, stroke: "#e97316", strokeWidth: 2 }}
                        activeDot={{ r: 6, fill: "#e97316" }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            <div className="min-w-0 rounded-3xl border border-white/10 bg-white/5 p-5">
              <h4 className="text-base font-medium text-white">
                {t("sentimentBreakdown", "analytics")}
              </h4>
              <div className="mt-6 space-y-4">
                {analytics.sentiment_breakdown.length === 0 ? (
                  <p className="text-sm text-slate-400">
                    {t("noSentimentData", "analytics")}
                  </p>
                ) : (
                  <div className="h-64 min-w-0 overflow-hidden">
                    <ResponsiveContainer width="100%" height={256}>
                      <BarChart
                        data={sentimentChartData}
                        layout="vertical"
                        margin={{ top: 8, right: 24, bottom: 8, left: 12 }}
                      >
                        <CartesianGrid
                          stroke={chart.grid}
                          horizontal={false}
                        />
                        <XAxis
                          type="number"
                          domain={[0, 100]}
                          axisLine={false}
                          tickLine={false}
                          tick={{ fill: chart.axis, fontSize: 12 }}
                          tickFormatter={(value) => `${value}%`}
                        />
                        <YAxis
                          type="category"
                          dataKey="label"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fill: chart.axisStrong, fontSize: 12 }}
                          width={78}
                        />
                        <Tooltip
                          cursor={{ fill: "rgba(249, 115, 22, 0.10)" }}
                          contentStyle={{
                            background: chart.tooltipBg,
                            border: `1px solid ${chart.tooltipBorder}`,
                            borderRadius: 12,
                            color: chart.text,
                          }}
                          formatter={(value) => [`${value}%`, t("share", "analytics")]}
                          labelStyle={{ color: "#e97316" }}
                        />
                        <Bar
                          dataKey="value"
                          fill="#e97316"
                          radius={[0, 8, 8, 0]}
                          maxBarSize={28}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        <div className="min-w-0 space-y-6">
          <div className="dashboard-panel min-w-0 p-6">
            <p className="section-label">{t("aspectSentiment", "analytics")}</p>
            <h3 className="mt-2 text-xl font-medium text-white">
              {t("brandDimensions", "analytics")}
            </h3>
            {aspectChartData.length > 0 && (
              <div className="mt-5 h-72 min-w-0 overflow-hidden">
                <ResponsiveContainer width="100%" height={288}>
                  <BarChart
                    data={aspectChartData}
                    layout="vertical"
                    margin={{ top: 8, right: 20, bottom: 8, left: 12 }}
                  >
                    <CartesianGrid
                      stroke={chart.grid}
                      horizontal={false}
                    />
                    <XAxis
                      type="number"
                      domain={[0, 100]}
                      axisLine={false}
                      tickLine={false}
                      tick={{ fill: chart.axis, fontSize: 12 }}
                      tickFormatter={(value) => `${value}%`}
                    />
                    <YAxis
                      type="category"
                      dataKey="aspect"
                      interval={0}
                      axisLine={false}
                      tickLine={false}
                      tick={{ fill: chart.axisStrong, fontSize: 12 }}
                      width={96}
                    />
                    <Tooltip
                      cursor={{ fill: "rgba(249, 115, 22, 0.10)" }}
                      contentStyle={{
                        background: chart.tooltipBg,
                        border: `1px solid ${chart.tooltipBorder}`,
                        borderRadius: 12,
                        color: chart.text,
                      }}
                      formatter={(value, name) => [
                        `${value}%`,
                        name === "positive" ? t("positive", "analytics") : t("negative", "analytics"),
                      ]}
                      labelStyle={{ color: "#e97316" }}
                    />
                    <Bar
                      dataKey="positive"
                      fill={chart.olive}
                      radius={[0, 8, 8, 0]}
                      maxBarSize={22}
                    />
                    <Bar
                      dataKey="negative"
                      fill="#dc2626"
                      radius={[0, 8, 8, 0]}
                      maxBarSize={22}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
            <div className="mt-6 space-y-4">
              {aspectRollups.length === 0 ? (
                <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                  <p className="text-sm text-slate-300">{t("noAspectScoresFound", "analytics")}</p>
                  <p className="mt-2 text-sm leading-6 text-slate-500">
                    {t("addAspectsExplanation", "analytics")}
                  </p>
                </div>
              ) : (
                aspectRollups.map((aspect) => (
                  <div
                    key={aspect.aspectId}
                    className="min-w-0 rounded-2xl border border-white/10 bg-white/5 p-4"
                  >
                    <div className="flex items-center justify-between gap-4">
                      <span className="min-w-0 break-words font-medium capitalize text-white">
                        {aspect.name}
                      </span>
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-semibold ${
                          aspect.avgScore < -0.1
                            ? "bg-rose-400/10 text-rose-700"
                            : aspect.avgScore > 0.1
                              ? "bg-emerald-400/10 text-emerald-700"
                              : "bg-slate-400/10 text-slate-300"
                        }`}
                      >
                        {aspect.avgScore > 0 ? "+" : ""}
                        {aspect.avgScore.toFixed(2)}
                      </span>
                    </div>
                    <div className="mt-3 grid gap-2 text-xs text-slate-400 sm:grid-cols-3">
                      <span>{aspect.positivePct}% {t("positive", "analytics")}</span>
                      <span>{aspect.neutral.toLocaleString()} {t("neutral", "analytics")}</span>
                      <span>{aspect.negativePct}% {t("negative", "analytics")}</span>
                    </div>
                    <div className="mt-3 text-xs text-slate-500">
                      {aspect.total.toLocaleString()} {t("scoredComments", "analytics")}
                    </div>
                    {(aspect.examples?.positive || aspect.examples?.negative) && (
                      <div className="mt-4 grid gap-3 border-t border-white/10 pt-4">
                        {aspect.examples?.positive && (
                          <div className="rounded-xl bg-emerald-400/10 p-3">
                            <div className="flex items-center justify-between gap-3 text-xs">
                              <span className="font-semibold uppercase tracking-[0.16em] text-emerald-700">
                                {t("mostConfidentPositive", "analytics")}
                              </span>
                              <span className="text-emerald-700">
                                {Math.round(aspect.examples.positive.confidence * 100)}%
                              </span>
                            </div>
                            <p className="mt-2 line-clamp-3 text-sm leading-6 text-slate-200">
                              {aspect.examples.positive.text}
                            </p>
                            <p className="mt-2 text-xs text-slate-400">
                              {aspect.examples.positive.author}
                              {aspect.examples.positive.source
                                ? ` / ${aspect.examples.positive.source}`
                                : ""}
                            </p>
                          </div>
                        )}
                        {aspect.examples?.negative && (
                          <div className="rounded-xl bg-rose-400/10 p-3">
                            <div className="flex items-center justify-between gap-3 text-xs">
                              <span className="font-semibold uppercase tracking-[0.16em] text-rose-700">
                                {t("mostConfidentNegative", "analytics")}
                              </span>
                              <span className="text-rose-700">
                                {Math.round(aspect.examples.negative.confidence * 100)}%
                              </span>
                            </div>
                            <p className="mt-2 line-clamp-3 text-sm leading-6 text-slate-200">
                              {aspect.examples.negative.text}
                            </p>
                            <p className="mt-2 text-xs text-slate-400">
                              {aspect.examples.negative.author}
                              {aspect.examples.negative.source
                                ? ` / ${aspect.examples.negative.source}`
                                : ""}
                            </p>
                          </div>
                        )}
                      </div>
                    )}
                    <div className="mt-4 space-y-2 border-t border-white/10 pt-3">
                      {aspect.sources.map((source) => (
                        <div
                          key={`${aspect.aspectId}-${source.name}`}
                          className="min-w-0 rounded-xl bg-slate-950/40 p-3 text-xs text-slate-400"
                        >
                          <div className="flex items-center justify-between gap-3">
                            <span className="min-w-0 break-words font-medium text-slate-200">
                              {source.name}
                            </span>
                            <span>
                              {source.avgScore > 0 ? "+" : ""}
                              {source.avgScore.toFixed(2)}
                            </span>
                          </div>
                          <div className="mt-2 grid gap-2 sm:grid-cols-4">
                            <span>{source.total.toLocaleString()} {t("scored", "analytics")}</span>
                            <span>{source.positive.toLocaleString()} {t("pos", "analytics")}</span>
                            <span>{source.neutral.toLocaleString()} {t("neu", "analytics")}</span>
                            <span>{source.negative.toLocaleString()} {t("neg", "analytics")}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="dashboard-panel min-w-0 p-6">
            <p className="section-label">{t("topics", "analytics")}</p>
            <h3 className="mt-2 text-xl font-medium text-white">
              {t("supportingDiscussionDrivers", "analytics")}
            </h3>
            <div className="mt-6">
              {analytics.topics.length === 0 ? (
                <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                  <p className="text-sm text-slate-300">{t("noTopicDriversFound", "analytics")}</p>
                  <p className="mt-2 text-sm leading-6 text-slate-500">
                    {t("topicsExplanation", "analytics")}
                  </p>
                </div>
              ) : (
                <div className="min-w-0 overflow-hidden" style={{ height: topicChartHeight }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={topicChartData}
                      layout="vertical"
                      margin={{ top: 8, right: 20, bottom: 8, left: 18 }}
                    >
                      <CartesianGrid
                        stroke={chart.grid}
                        horizontal={false}
                      />
                      <XAxis
                        type="number"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: chart.axis, fontSize: 12 }}
                        tickFormatter={(value) => `${value}%`}
                      />
                      <YAxis
                        type="category"
                        dataKey="topic"
                        interval={0}
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: chart.axisStrong, fontSize: 12 }}
                        width={130}
                      />
                      <Tooltip
                        cursor={{ fill: "rgba(128, 140, 68, 0.12)" }}
                        contentStyle={{
                          background: chart.tooltipBg,
                          border: `1px solid ${chart.tooltipBorder}`,
                          borderRadius: 12,
                          color: chart.text,
                        }}
                        formatter={(value, name) => [
                          name === "share"
                            ? `${value}%`
                            : Number(value).toLocaleString(),
                          name === "share" ? t("share", "analytics") : t("mentions", "analytics"),
                        ]}
                        labelStyle={{ color: "#e97316" }}
                      />
                      <Bar
                        dataKey="share"
                        fill="#e97316"
                        radius={[0, 8, 8, 0]}
                        maxBarSize={24}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
