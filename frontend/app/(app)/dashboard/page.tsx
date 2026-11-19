"use client";

import { useChartColors } from '@/lib/chart-theme'
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bell,
  ChevronDown,
  ChevronUp,
  Database,
  Loader2,
  Megaphone,
  MessageSquareText,
  ShieldAlert,
  TrendingUp,
} from "@/components/ui/icons";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useLanguage } from "@/contexts/LanguageContext";
import {
  api,
  DashboardSnapshot,
  Source,
  Alert,
  aspectExamplesNeedFill,
  AspectSentimentExamples,
  AspectSummary,
  deriveAspectExamplesFromComments,
  mergeAspectExamples,
  SentimentItem,
  TopicShare,
  TrendPoint,
} from "@/lib/api-client";

interface DashboardData {
  dashboard: DashboardSnapshot;
  sources: Source[];
  alerts: Alert[];
  aspectExamples: AspectSentimentExamples[];
  aspectSummaries: AspectSummary[];
  sentimentBreakdown: SentimentItem[];
  topics: TopicShare[];
  volumeTrend: TrendPoint[];
}

const metricIcons = {
  mentions: MessageSquareText,
  sentiment: TrendingUp,
  alerts: ShieldAlert,
  sources: Database,
};

const metricIconTones = {
  mentions: "text-accent",
  sentiment: "text-emerald-500",
  alerts: "text-amber-500",
  sources: "text-primary",
};

const EXAMPLE_CONFIDENCE_THRESHOLD = 0.55;

/** Shows up to `maxLines` lines with a toggle to expand/collapse. */
function ExpandableText({
  text,
  maxLines = 2,
}: {
  text: string;
  maxLines?: number;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div>
      <p
        className={`text-sm leading-6 text-slate-200 ${!expanded ? `line-clamp-${maxLines}` : ""}`}
      >
        {text}
      </p>
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="mt-1 inline-flex items-center gap-1 text-xs text-cyan-400 hover:text-cyan-700"
      >
        {expanded ? (
          <><ChevronUp size={12} /> Show less</>
        ) : (
          <><ChevronDown size={12} /> Show more</>
        )}
      </button>
    </div>
  );
}

export default function DashboardPage() {
  const chart = useChartColors()
  const {
    activeWorkspace,
    isLoading: workspaceLoading,
    error: workspaceError,
  } = useWorkspace();
  const { t, language } = useLanguage();
  const [data, setData] = useState<DashboardData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboardData = useCallback(
    async (showSpinner = true) => {
      if (!activeWorkspace?.id) return;

      if (showSpinner) setIsLoading(true);
      setError(null);
      try {
        const [dashboard, sources, alerts, analytics] = await Promise.all([
          api.workspaces.getDashboard(activeWorkspace.id),
          api.workspaces.getSources(activeWorkspace.id),
          api.alerts.list(activeWorkspace.id),
          api.workspaces.getAnalytics(activeWorkspace.id),
        ]);
        const [summariesResult, examplesResult] = await Promise.allSettled([
          api.workspaces.getAspectSummaries(activeWorkspace.id),
          api.workspaces.getAspectExamples(activeWorkspace.id),
        ]);
        const aspectSummaries =
          summariesResult.status === "fulfilled" ? summariesResult.value : [];
        let aspectExamples =
          examplesResult.status === "fulfilled" ? examplesResult.value : [];

        const aspectIds = [
          ...new Set(aspectSummaries.map((item) => item.aspect_id)),
        ];
        if (aspectExamplesNeedFill(aspectIds, aspectExamples)) {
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
          aspectExamples = mergeAspectExamples(
            aspectExamples,
            deriveAspectExamplesFromComments(
              commentPages.flatMap((page) => page.data),
            ),
          );
        }

        setData({
          dashboard,
          sources,
          alerts,
          aspectExamples,
          aspectSummaries,
          sentimentBreakdown: analytics.sentiment_breakdown,
          topics: analytics.topics.slice(0, 5),
          volumeTrend: analytics.trend,
        });
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load dashboard data",
        );
      } finally {
        if (showSpinner) setIsLoading(false);
      }
    },
    [activeWorkspace?.id],
  );

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  if (workspaceLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingWorkspace", "dashboard")}</span>
        </div>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingDashboard", "dashboard")}</span>
        </div>
      </div>
    );
  }

  if (workspaceError) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="rounded-3xl border border-rose-400/30 bg-rose-400/10 px-6 py-4 text-rose-700">
          {workspaceError.message || t("failedLoadWorkspace", "dashboard")}
        </div>
      </div>
    );
  }

  if (!activeWorkspace) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="rounded-3xl border border-cyan-400/30 bg-cyan-400/10 px-6 py-4 text-cyan-700">
          {t("noWorkspaceSelected", "dashboard")}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="rounded-3xl border border-rose-400/30 bg-rose-400/10 px-6 py-4 text-rose-700">
          {error || t("failedLoadDashboard", "dashboard")}
        </div>
      </div>
    );
  }

  const {
    dashboard,
    sources,
    alerts,
    aspectExamples,
    aspectSummaries,
    sentimentBreakdown,
    volumeTrend,
  } = data;
  const examplesByAspect = Object.fromEntries(
    aspectExamples.map((item) => [item.aspect_id, item]),
  );
  const activeAlerts = alerts.filter((alert) => alert.status !== "resolved");
  const activeSourceCount = sources.filter((source) => source.status === "active").length;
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
        };
      const mentions = summary.total_mentions ?? 0;
      current.total += mentions;
      current.positive += summary.positive_count ?? 0;
      current.neutral += summary.neutral_count ?? 0;
      current.negative += summary.negative_count ?? 0;
      current.weightedScore += (summary.avg_score ?? 0) * mentions;
      acc[summary.aspect_id] = current;
      return acc;
    }, {}),
  )
    .map((aspect) => ({
      ...aspect,
      examples: examplesByAspect[aspect.aspectId],
      avgScore: aspect.total > 0 ? aspect.weightedScore / aspect.total : 0,
      negativePct:
        aspect.total > 0 ? Math.round((aspect.negative / aspect.total) * 1000) / 10 : 0,
      positivePct:
        aspect.total > 0 ? Math.round((aspect.positive / aspect.total) * 1000) / 10 : 0,
    }))
    .sort((a, b) => b.total - a.total)
    .slice(0, 5);
  const hasVolumeData = volumeTrend.some((point) => point.value > 0);
  const volumeChartData = volumeTrend.map((point) => ({
    day: point.label,
    comments: point.value,
  }));
  const sentimentByLabel = Object.fromEntries(
    sentimentBreakdown.map((item) => [item.label.toLowerCase(), item.value]),
  );
  const positivePct = sentimentByLabel.positive ?? 0;
  const neutralPct = sentimentByLabel.neutral ?? 0;
  const negativePct = sentimentByLabel.negative ?? 0;

  const metrics = [
    {
      key: "mentions" as const,
      label: t("totalComments", "dashboard"),
      value: dashboard.mentions.toLocaleString(),
      helper: t("commentsIngested", "dashboard"),
    },
    {
      key: "sentiment" as const,
      label: t("sentimentMix", "dashboard"),
      value: `${positivePct}% / ${neutralPct}% / ${negativePct}%`,
      helper: t("sentimentHelper", "dashboard"),
    },
    {
      key: "alerts" as const,
      label: t("activeAlerts", "dashboard"),
      value: String(dashboard.alerts),
      helper:
        dashboard.alerts > 0
          ? t("alertsHelperNeedReview", "dashboard")
          : t("alertsHelperNoRisks", "dashboard"),
    },
    {
      key: "sources" as const,
      label: t("activeSourcesLabel", "dashboard"),
      value: `${activeSourceCount}/${sources.length}`,
      helper: t("sourcesHelperReady", "dashboard"),
    },
  ];

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      <section className="dashboard-panel relative overflow-hidden p-6 sm:p-8">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_right,_rgba(249,115,22,0.1),_transparent_30%),radial-gradient(circle_at_bottom_left,_rgba(128,140,68,0.1),_transparent_28%)]" />
        <div className="relative">
          <div className="space-y-5">
            <span className="section-label">{t("overview", "dashboard")}</span>
            <div className="space-y-3">
              <h2 className="max-w-3xl text-3xl font-medium tracking-tight text-white sm:text-4xl">
                {activeWorkspace.name} {t("audienceOverview", "dashboard")}
              </h2>
              <p className="max-w-2xl text-sm leading-7 text-slate-300 sm:text-base">
                {t("trackSentiment", "dashboard")}
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              {[
                { label: t("Manage Sources", "dashboard"), href: "/sources", icon: Database },
                { label: t("Inspect Comments", "dashboard"), href: "/comments", icon: MessageSquareText },
                { label: t("Review Alerts", "dashboard"), href: "/alerts", icon: Bell },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.label}
                    href={item.href}
                    className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/6 px-4 py-2 text-sm text-slate-200 transition-colors hover:border-cyan-300/40 hover:bg-cyan-400/10 hover:text-white"
                  >
                    <Icon size={14} className="text-cyan-700" />
                    {item.label}
                  </Link>
                );
              })}
            </div>

            <div className="flex flex-wrap gap-3 text-sm text-slate-400">
              <span>
                {activeSourceCount} / {sources.length} {t("activeSources", "dashboard")}
              </span>
              <span className="hidden text-slate-600 sm:inline">/</span>
              <span>
                {activeAlerts.length === 0
                  ? t("noActiveAlerts", "dashboard")
                  : `${activeAlerts.length} ${t("activeAlertsCount", "dashboard")}`}
              </span>
            </div>
          </div>
        </div>
      </section>

      <section className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => {
          const Icon = metricIcons[metric.key];
          const iconTone = metricIconTones[metric.key];

          return (
            <div key={metric.label} className="dashboard-panel-soft min-w-0 p-5">
              <div className="flex items-center justify-between gap-3">
                <span className="min-w-0 truncate text-sm text-slate-400">
                  {metric.label}
                </span>
                <Icon size={24} className={`shrink-0 ${iconTone}`} strokeWidth={1.75} />
              </div>
              <div className="mt-4 break-words text-2xl font-medium text-foreground">
                {metric.value}
              </div>
              <p className="mt-2 text-xs leading-5 text-slate-500">
                {metric.helper}
              </p>
            </div>
          );
        })}
      </section>

      <section className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
        <div className="dashboard-panel min-w-0 p-6">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="section-label">{t("commentVolume", "dashboard")}</p>
              <h3 className="mt-2 text-xl font-medium text-white">
                {t("ingestedLast7Days", "dashboard")}
              </h3>
              <p className="mt-2 text-sm text-slate-400">
                {t("dailyCountDesc", "dashboard")}
              </p>
            </div>
          </div>
          {hasVolumeData ? (
            <div className="mt-8 h-72 w-full min-w-0 overflow-hidden">
              <ResponsiveContainer width="100%" height={288}>
                <BarChart
                  data={volumeChartData}
                  margin={{ top: 18, right: 12, bottom: 8, left: 0 }}
                >
                  <CartesianGrid
                    stroke={chart.grid}
                    vertical={false}
                  />
                  <XAxis
                    dataKey="day"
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
                    cursor={{ fill: "rgba(249, 115, 22, 0.10)" }}
                    contentStyle={{
                      background: chart.tooltipBg,
                      border: `1px solid ${chart.tooltipBorder}`,
                      borderRadius: 12,
                      color: chart.text,
                    }}
                    formatter={(value) => [
                      Number(value).toLocaleString(),
                      language === "am" ? "አስተያየቶች" : "Comments",
                    ]}
                    labelStyle={{ color: "#e97316" }}
                  />
                  <Bar
                    dataKey="comments"
                    fill="#e97316"
                    radius={[8, 8, 0, 0]}
                    maxBarSize={54}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="mt-8 flex h-64 items-center justify-center rounded-3xl border border-white/10 bg-white/5 text-center">
              <div>
                <p className="font-medium text-white">{t("noRecentVolume", "dashboard")}</p>
                <p className="mt-2 text-sm text-slate-400">
                  {t("runIngestToPopulate", "dashboard")}
                </p>
              </div>
            </div>
          )}
        </div>

        <div className="dashboard-panel min-w-0 p-6">
          <p className="section-label">{t("sourcesTitle", "dashboard")}</p>
          <h3 className="mt-2 text-xl font-medium text-white">
            {t("ingestedChannels", "dashboard")}
          </h3>
          <div className="mt-6 space-y-4">
            {sources.length === 0 ? (
              <p className="text-sm text-slate-400">
                {t("noSourcesConfigured", "dashboard")}
              </p>
            ) : (
              sources.map((source) => (
                <div
                  key={source.id}
                  className="rounded-2xl border border-white/10 bg-white/5 p-4"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <p className="break-words font-medium text-white">
                        {source.channel_name || source.channel_url}
                      </p>
                      <p className="mt-1 text-sm text-slate-400">
                        {source.platform} - {t("every", "dashboard")} {source.ingest_interval_hours} {source.ingest_interval_hours === 1 ? t("hour", "dashboard") : t("hours", "dashboard")}
                      </p>
                    </div>
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-semibold ${
                        source.status === "active"
                          ? "bg-emerald-400/10 text-emerald-700"
                          : "bg-amber-400/10 text-amber-700"
                      }`}
                    >
                      {source.status}
                    </span>
                  </div>
                  <div className="mt-4 flex flex-col gap-2 text-sm text-slate-400 sm:flex-row sm:items-center sm:justify-between">
                    <span>
                      {(source.comment_count ?? 0).toLocaleString()} {t("comments", "dashboard")} /
                      {" "}
                      {(source.post_count ?? 0).toLocaleString()} {t("posts", "dashboard")}
                    </span>
                    <span>
                      {source.last_ingested_at
                        ? `${t("lastIngest", "dashboard")} ${new Date(source.last_ingested_at).toLocaleDateString()}`
                        : t("notIngestedYet", "dashboard")}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </section>

      <section className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]">
        <div className="dashboard-panel min-w-0 p-6">
          <p className="section-label">{t("aspectSentiment", "dashboard")}</p>
          <h3 className="mt-2 text-xl font-medium text-white">
            {t("brandDimensions", "dashboard")}
          </h3>
          <div className="mt-6 space-y-4">
            {aspectRollups.length === 0 ? (
              <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <p className="font-medium text-white">{t("noAspectScoresYet", "dashboard")}</p>
                <p className="mt-2 text-sm leading-6 text-slate-400">
                  {t("addActiveAspectsSettings", "dashboard")}
                </p>
              </div>
            ) : (
              aspectRollups.map((aspect) => {
                const positiveExample =
                  (aspect.examples?.positive?.confidence ?? 0) >=
                  EXAMPLE_CONFIDENCE_THRESHOLD
                    ? aspect.examples?.positive
                    : null;
                const negativeExample =
                  (aspect.examples?.negative?.confidence ?? 0) >=
                  EXAMPLE_CONFIDENCE_THRESHOLD
                    ? aspect.examples?.negative
                    : null;

                return (
                  <div
                    key={aspect.aspectId}
                    className="min-w-0 rounded-2xl border border-white/10 bg-white/5 p-4"
                  >
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <p className="break-words font-medium capitalize text-white">{aspect.name}</p>
                      <p className="mt-1 text-sm text-slate-400">
                        {aspect.total.toLocaleString()} {t("scoredComments", "dashboard")}
                      </p>
                    </div>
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
                  <div className="mt-4 grid gap-2 text-xs text-slate-400 sm:grid-cols-3">
                    <span>{aspect.positivePct}% {t("positive", "dashboard")}</span>
                    <span>{aspect.neutral.toLocaleString()} {t("neutral", "dashboard")}</span>
                    <span>{aspect.negativePct}% {t("negative", "dashboard")}</span>
                  </div>
                  <div className="mt-3 h-10 min-w-0 overflow-hidden">
                    <ResponsiveContainer width="100%" height={40}>
                      <BarChart
                        data={[
                          {
                            name: "sentiment",
                            positive: aspect.positive,
                            neutral: aspect.neutral,
                            negative: aspect.negative,
                          },
                        ]}
                        layout="vertical"
                        stackOffset="expand"
                        margin={{ top: 8, right: 0, bottom: 8, left: 0 }}
                      >
                        <XAxis hide type="number" />
                        <YAxis hide type="category" dataKey="name" />
                        <Tooltip
                          cursor={{ fill: chart.cursor }}
                          contentStyle={{
                            background: chart.tooltipBg,
                            border: `1px solid ${chart.tooltipBorder}`,
                            borderRadius: 12,
                            color: chart.text,
                          }}
                        />
                        <Bar dataKey="positive" stackId="sentiment" fill={chart.positive} radius={[6, 0, 0, 6]} />
                        <Bar dataKey="neutral" stackId="sentiment" fill={chart.neutral} />
                        <Bar dataKey="negative" stackId="sentiment" fill="#dc2626" radius={[0, 6, 6, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mt-4 grid gap-3 border-t border-white/10 pt-4">
                      {positiveExample ? (
                        <div className="rounded-xl bg-emerald-400/10 p-3">
                          <div className="flex items-center justify-between gap-3 text-xs">
                            <span className="font-semibold uppercase tracking-[0.16em] text-emerald-700">
                              {t("mostConfidentPositive", "dashboard")}
                            </span>
                            <span className="text-emerald-700">
                              {Math.round(positiveExample.confidence * 100)}%
                            </span>
                          </div>
                          <div className="mt-2">
                            <ExpandableText text={positiveExample.text} maxLines={2} />
                          </div>
                        </div>
                      ) : (
                        <div className="rounded-xl border border-emerald-400/10 bg-slate-950/40 p-3">
                          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-700/70">
                            {t("mostConfidentPositive", "dashboard")}
                          </p>
                          <p className="mt-2 text-sm leading-6 text-slate-400">
                            {t("noPositiveExampleCutoff", "dashboard")}
                          </p>
                        </div>
                      )}
                      {negativeExample ? (
                        <div className="rounded-xl bg-rose-400/10 p-3">
                          <div className="flex items-center justify-between gap-3 text-xs">
                            <span className="font-semibold uppercase tracking-[0.16em] text-rose-700">
                              {t("mostConfidentNegative", "dashboard")}
                            </span>
                            <span className="text-rose-700">
                              {Math.round(negativeExample.confidence * 100)}%
                            </span>
                          </div>
                          <div className="mt-2">
                            <ExpandableText text={negativeExample.text} maxLines={2} />
                          </div>
                        </div>
                      ) : (
                        <div className="rounded-xl border border-rose-400/10 bg-slate-950/40 p-3">
                          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-rose-700/70">
                            {t("mostConfidentNegative", "dashboard")}
                          </p>
                          <p className="mt-2 text-sm leading-6 text-slate-400">
                            {t("noNegativeExampleCutoff", "dashboard")}
                          </p>
                        </div>
                      )}
                  </div>
                </div>
                );
              })
            )}
          </div>
        </div>

        <div className="dashboard-panel min-w-0 p-6">
          <div className="flex items-center justify-between">
            <div>
              <p className="section-label">{t("recentAlerts", "dashboard")}</p>
              <h3 className="mt-2 text-xl font-medium text-white">
                {t("operationalWatchlist", "dashboard")}
              </h3>
            </div>
            <Megaphone size={18} className="shrink-0 text-cyan-700" />
          </div>
          <div className="mt-6 space-y-3">
            {activeAlerts.length === 0 ? (
              <div className="rounded-2xl border border-emerald-400/20 bg-emerald-400/10 p-4">
                <p className="font-medium text-emerald-700">
                  {t("noActiveRisksDetected", "dashboard")}
                </p>
                <p className="mt-1 text-sm text-emerald-700/70">
                  {t("newAlertsAppearHere", "dashboard")}
                </p>
              </div>
            ) : (
              activeAlerts.slice(0, 4).map((alert) => (
                <div
                  key={alert.id}
                  className="rounded-2xl border border-white/10 bg-white/5 p-4"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <p className="font-medium text-white">{alert.title}</p>
                      <p className="mt-1 text-sm leading-6 text-slate-400">
                        {alert.message}
                      </p>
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
                      {alert.status}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </div>
  );
}

