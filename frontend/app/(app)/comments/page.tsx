"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Filter, Loader2, RefreshCw, Search, Sparkles, X } from "@/components/ui/icons";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useLanguage } from "@/contexts/LanguageContext";
import { api, Comment, Source } from "@/lib/api-client";

const sentimentOptions = ["all", "positive", "neutral", "negative"];
const spamOptions = ["all", "clean", "spam"];
const pageSize = 20;

/** Shows up to `maxLines` lines with a toggle to expand/collapse. */
function ExpandableText({
  text,
  maxLines = 4,
}: {
  text: string;
  maxLines?: number;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div>
      <p
        className={`text-sm leading-6 text-slate-300 ${!expanded ? `line-clamp-${maxLines}` : ""}`}
      >
        {text}
      </p>
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="mt-1 inline-flex items-center gap-1 text-xs text-cyan-400 hover:text-cyan-700"
      >
        {expanded ? (
          <>
            <ChevronUp size={12} /> Show less
          </>
        ) : (
          <>
            <ChevronDown size={12} /> Show more
          </>
        )}
      </button>
    </div>
  );
}

export default function CommentsPage() {
  const {
    activeWorkspace,
    isLoading: workspaceLoading,
    error: workspaceError,
  } = useWorkspace();
  const { t } = useLanguage();
  const [comments, setComments] = useState<Comment[]>([]);
  const [positiveHighlights, setPositiveHighlights] = useState<Comment[]>([]);
  const [negativeHighlights, setNegativeHighlights] = useState<Comment[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  // Totals across ALL comments matching the filters (not just the current page).
  const [sentimentTotals, setSentimentTotals] = useState({ positive: 0, neutral: 0, negative: 0 });
  const [totalPages, setTotalPages] = useState(1);
  const [page, setPage] = useState(1);
  const [sentiment, setSentiment] = useState("all");
  const [spam, setSpam] = useState("all");
  const [keyword, setKeyword] = useState("");
  const [debouncedKeyword, setDebouncedKeyword] = useState("");
  const [sourceId, setSourceId] = useState("all");
  const [sources, setSources] = useState<Source[]>([]);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      setDebouncedKeyword(keyword.trim());
    }, 350);

    return () => window.clearTimeout(timeout);
  }, [keyword]);

  const fetchComments = useCallback(
    async (showInitialLoader = false) => {
      if (!activeWorkspace?.id) return;

      if (showInitialLoader) {
        setIsLoading(true);
      } else {
        setIsRefreshing(true);
      }
      setError(null);
      try {
        const baseParams = {
          spam,
          keyword: debouncedKeyword || undefined,
          source_id: sourceId === "all" ? undefined : sourceId,
        };
        const countFor = (value: string) =>
          api.comments.list(activeWorkspace.id, { page: 1, limit: 1, sentiment: value, ...baseParams });
        const [response, positiveResponse, negativeResponse, sourceRows, posCount, neuCount, negCount] = await Promise.all([
          api.comments.list(activeWorkspace.id, {
            page,
            limit: pageSize,
            sentiment,
            ...baseParams,
          }),
          api.comments.list(activeWorkspace.id, {
            page: 1,
            limit: 3,
            sentiment: "positive",
            sort: "confidence",
            ...baseParams,
          }),
          api.comments.list(activeWorkspace.id, {
            page: 1,
            limit: 3,
            sentiment: "negative",
            sort: "confidence",
            ...baseParams,
          }),
          api.workspaces.getSources(activeWorkspace.id),
          countFor("positive"),
          countFor("neutral"),
          countFor("negative"),
        ]);
        setSentimentTotals({
          positive: posCount.total,
          neutral: neuCount.total,
          negative: negCount.total,
        });
        setComments(response.data);
        setPositiveHighlights(positiveResponse.data);
        setNegativeHighlights(negativeResponse.data);
        setTotal(response.total);
        setTotalPages(response.total_pages);
        setPage(response.page);
        setSources(sourceRows);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : t("noCommentsFound", "comments"),
        );
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [activeWorkspace?.id, debouncedKeyword, page, sentiment, sourceId, spam],
  );

  useEffect(() => {
    fetchComments(comments.length === 0);
  }, [fetchComments]);

  const updateSentiment = (value: string) => {
    setPage(1);
    setSentiment(value);
  };

  const updateSpam = (value: string) => {
    setPage(1);
    setSpam(value);
  };

  const updateKeyword = (value: string) => {
    setPage(1);
    setKeyword(value);
  };

  const updateSource = (value: string) => {
    setPage(1);
    setSourceId(value);
  };

  const clearFilters = () => {
    setPage(1);
    setSentiment("all");
    setSpam("all");
    setKeyword("");
    setDebouncedKeyword("");
    setSourceId("all");
  };

  const filtersActive =
    sentiment !== "all" || spam !== "all" || keyword.trim() || sourceId !== "all";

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

  const sentimentPillClass = (value: string) => {
    if (value === "positive") return "bg-emerald-400/10 text-emerald-700";
    if (value === "negative") return "bg-rose-400/10 text-rose-700";
    return "bg-amber-400/10 text-amber-700";
  };

  const renderHighlight = (comment: Comment) => (
    <article
      key={comment.id}
      className="rounded-2xl border border-white/10 bg-slate-950/35 p-4"
    >
      <div className="flex items-center justify-between gap-3">
        <span
          className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold capitalize ${sentimentPillClass(comment.sentiment)}`}
        >
          {Math.round((comment.sentiment_confidence ?? 0) * 100)}%
        </span>
      </div>
      <div className="mt-3">
        <ExpandableText text={comment.text} maxLines={4} />
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-500">
        <span>{formatDate(comment.created_at)}</span>
        <span>-</span>
        <span>{comment.like_count ?? 0} {t("likes", "comments")}</span>
        {(comment.topics?.length ?? 0) > 0 && (
          <>
            <span>-</span>
            {comment.topics.slice(0, 2).map((topic) => (
              <span
                key={topic}
                className="rounded-full border border-white/10 px-2 py-0.5 text-slate-300"
              >
                {topic}
              </span>
            ))}
          </>
        )}
      </div>
    </article>
  );

  if (workspaceLoading) {
    return (
      <div className="dashboard-panel flex min-h-[40vh] items-center justify-center p-6 text-slate-100">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">{t("loadingWorkspace", "dashboard")}</span>
        </div>
      </div>
    );
  }

  if (workspaceError) {
    return (
      <div className="dashboard-panel p-6 text-center text-rose-700">
        {workspaceError.message || t("failedLoadWorkspace", "dashboard")}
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
        <div className="max-w-3xl space-y-3">
          <span className="section-label">{t("comments", "nav")}</span>
          <h2 className="text-3xl font-medium text-white">
            {t("scanAudience", "comments")}
          </h2>
          <p className="text-sm leading-7 text-slate-300">
            {t("filterArchive", "comments")}
          </p>
        </div>
      </section>

      <section className="dashboard-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4 text-sm text-slate-300">
          <div className="flex items-center gap-3">
            <Filter size={16} className="text-cyan-700" />
            <span className="font-medium text-white">{t("filtersLabel", "comments")}</span>
            {isRefreshing && (
              <span className="inline-flex items-center gap-2 text-cyan-700">
                <Loader2 size={14} className="animate-spin" />
                {t("updating", "comments")}
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => fetchComments(false)}
              disabled={isRefreshing}
              className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-200 hover:bg-white/10 disabled:opacity-50"
            >
              <RefreshCw size={14} className={isRefreshing ? "animate-spin" : ""} />
              {t("refresh", "nav")}
            </button>
            {filtersActive && (
              <button
                type="button"
                onClick={clearFilters}
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-200 hover:bg-white/10"
              >
                <X size={14} />
                {t("clear", "comments")}
              </button>
            )}
          </div>
        </div>

        <div className="mt-5 grid min-w-0 gap-4 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,0.8fr)_minmax(0,1fr)_minmax(0,1.4fr)]">
          <label className="space-y-2 text-sm text-slate-300">
            <span>{t("sentiment", "comments")}</span>
            <select
              value={sentiment}
              onChange={(event) => updateSentiment(event.target.value)}
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
            >
              {sentimentOptions.map((option) => (
                <option key={option} value={option} className="bg-slate-900">
                  {option === "all" ? "All sentiments" : option}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-2 text-sm text-slate-300">
            <span>{t("spamStatus", "comments")}</span>
            <select
              value={spam}
              onChange={(event) => updateSpam(event.target.value)}
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
            >
              {spamOptions.map((option) => (
                <option key={option} value={option} className="bg-slate-900">
                  {option === "all"
                    ? "All comments"
                    : option === "clean"
                      ? "Clean only"
                      : "Spam only"}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-2 text-sm text-slate-300">
            <span>{t("source", "comments")}</span>
            <select
              value={sourceId}
              onChange={(event) => updateSource(event.target.value)}
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white outline-none"
            >
              <option value="all" className="bg-slate-900">
                All sources
              </option>
              {sources.map((source) => (
                <option key={source.id} value={source.id} className="bg-slate-900">
                  {(source.channel_name || source.channel_url).slice(0, 96)}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-2 text-sm text-slate-300">
            <span>{t("keywordSearch", "comments")}</span>
            <div className="flex items-center rounded-2xl border border-white/10 bg-white/5 px-4 py-3">
              <Search size={16} className="mr-3 text-slate-400" />
              <input
                value={keyword}
                onChange={(event) => updateKeyword(event.target.value)}
                placeholder={t("searchCommentText", "comments")}
                className="w-full bg-transparent text-white outline-none placeholder:text-slate-500"
              />
            </div>
            <p className="text-xs text-slate-500">
              {t("searchExplanation", "comments")}
            </p>
          </label>
        </div>
      </section>

      {isLoading ? (
        <div className="dashboard-panel flex min-h-[40vh] items-center justify-center p-6">
          <div className="flex flex-col items-center gap-4">
            <Loader2 size={32} className="animate-spin text-cyan-400" />
            <span className="text-sm text-slate-400">{t("updating", "comments")}...</span>
          </div>
        </div>
      ) : error ? (
        <div className="dashboard-panel p-6">
          <div className="rounded-2xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        </div>
      ) : (
        <section className="space-y-4">
          <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <div className="dashboard-panel min-w-0 p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="section-label">{t("aiSummary", "comments")}</p>
                <h3 className="mt-2 text-xl font-medium text-white">
                  {t("conversationSnapshot", "comments")}
                </h3>
              </div>
              <Sparkles size={18} className="shrink-0 text-cyan-700" />
            </div>
            <p className="mt-5 text-base leading-7 text-slate-300">
              {total > 0
                ? `${comments.length} / ${total} ${t("showingMatching", "comments")}`
                : t("noCommentsFound", "comments")}
            </p>
            <div className="mt-5 grid gap-3 text-sm sm:grid-cols-3">
              {(() => {
                const all = sentimentTotals.positive + sentimentTotals.neutral + sentimentTotals.negative;
                return [
                  { label: t("positive", "dashboard"), value: sentimentTotals.positive },
                  { label: t("neutral", "dashboard"), value: sentimentTotals.neutral },
                  { label: t("negative", "dashboard"), value: sentimentTotals.negative },
                ].map((item) => (
                  <div key={item.label} className="rounded-2xl border border-white/10 bg-white/5 p-3">
                    <p className="text-slate-400">{item.label}</p>
                    <p className="mt-1 text-xl font-medium text-white">
                      {item.value}
                      <span className="ml-2 text-sm text-slate-400">
                        {all > 0 ? `${Math.round((item.value / all) * 100)}%` : "0%"}
                      </span>
                    </p>
                  </div>
                ));
              })()}
            </div>
          </div>

          <div className="dashboard-panel min-w-0 p-6">
            <div className="flex items-center justify-between border-b border-white/10 pb-4">
              <div>
                <p className="section-label">{t("highConfidenceExamples", "comments")}</p>
                <h3 className="mt-2 text-xl font-medium text-white">
                  {t("strongestSignals", "comments")}
                </h3>
              </div>
              <Sparkles size={18} className="shrink-0 text-cyan-700" />
            </div>

            <div className="mt-5 grid min-w-0 gap-4 xl:grid-cols-2">
              <div>
                <div className="mb-3 flex items-center justify-between">
                  <p className="text-sm font-semibold text-emerald-700">
                    {t("mostConfidentPositive", "dashboard")}
                  </p>
                  <span className="text-xs text-slate-500">
                    {positiveHighlights.length} shown
                  </span>
                </div>
                <div className="space-y-3">
                  {positiveHighlights.length > 0 ? (
                    positiveHighlights.map(renderHighlight)
                  ) : (
                    <p className="rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-slate-400">
                      {t("noPositiveExampleCutoff", "dashboard")}
                    </p>
                  )}
                </div>
              </div>

              <div>
                <div className="mb-3 flex items-center justify-between">
                  <p className="text-sm font-semibold text-rose-700">
                    {t("mostConfidentNegative", "dashboard")}
                  </p>
                  <span className="text-xs text-slate-500">
                    {negativeHighlights.length} shown
                  </span>
                </div>
                <div className="space-y-3">
                  {negativeHighlights.length > 0 ? (
                    negativeHighlights.map(renderHighlight)
                  ) : (
                    <p className="rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-slate-400">
                      {t("noNegativeExampleCutoff", "dashboard")}
                    </p>
                  )}
                </div>
              </div>
            </div>
          </div>

          </div>

          <div className="dashboard-panel min-w-0 p-6">
            <div className="flex items-center justify-between border-b border-white/10 pb-4">
              <h3 className="text-xl font-medium text-white">
                {t("filteredComments", "comments")}
              </h3>
              <span className="text-sm text-slate-400">
                {total} {t("results", "comments")}
              </span>
            </div>

            <div className="mt-4 space-y-4">
              {comments.length === 0 ? (
                <p className="text-center text-sm text-slate-400 py-8">
                  {t("noCommentsFound", "comments")}
                </p>
              ) : (
                comments.map((comment) => (
                  <article
                    key={comment.id}
                    className="min-w-0 rounded-3xl border border-white/10 bg-white/5 p-4"
                  >
                    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="rounded-full bg-white/8 px-2 py-0.5 text-xs text-slate-300 capitalize">
                            {comment.platform}
                          </span>
                        </div>
                        <p className="mt-3 break-words text-sm leading-6 text-slate-300">
                          {comment.text}
                        </p>
                      </div>
                      <span className={`w-fit rounded-full px-3 py-1 text-xs font-semibold ${sentimentPillClass(comment.sentiment)}`}>
                        {comment.sentiment}
                      </span>
                    </div>

                    <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>
                        {t("confidence", "comments")}: {Math.round((comment.sentiment_confidence ?? 0) * 100)}%
                      </span>
                      <span>-</span>
                      <span>
                        {t("spamScore", "comments")}: {(comment.spam_score * 100).toFixed(0)}%
                      </span>
                      <span>-</span>
                      <span>{comment.detected_language || "unknown"}</span>
                      <span>-</span>
                      <span>{comment.like_count ?? 0} {t("likes", "comments")}</span>
                      <span>-</span>
                      <span>{comment.reply_count ?? 0} {t("replies", "comments")}</span>
                      <span>-</span>
                      <span>{formatDate(comment.created_at)}</span>
                      {comment.topics.length > 0 && (
                        <>
                          <span>-</span>
                          {comment.topics.map((topic) => (
                            <span
                              key={topic}
                              className="rounded-full border border-white/10 bg-white/5 px-2 py-1 text-slate-300"
                            >
                              {topic}
                            </span>
                          ))}
                        </>
                      )}
                    </div>

                    {(comment.aspect_scores?.length ?? 0) > 0 ? (
                      <div className="mt-4 rounded-2xl border border-cyan-400/15 bg-cyan-400/5 p-3">
                        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-cyan-700">
                          {t("aspectSentimentHeader", "comments")}
                        </p>
                        <div className="mt-3 flex flex-wrap gap-2">
                          {comment.aspect_scores?.map((aspect) => (
                            <span
                              key={aspect.aspect_id}
                            className="inline-flex max-w-full items-center gap-2 rounded-full border border-white/10 bg-slate-950/40 px-3 py-2 text-xs text-slate-200"
                          >
                              <span className="min-w-0 break-words font-medium text-white">{aspect.aspect_name}</span>
                              <span className={`rounded-full px-2 py-0.5 capitalize ${sentimentPillClass(aspect.sentiment)}`}>
                                {aspect.sentiment}
                              </span>
                              {aspect.confidence !== null && (
                                <span className="text-slate-400">
                                  {Math.round(aspect.confidence * 100)}%
                                </span>
                              )}
                            </span>
                          ))}
                        </div>
                      </div>
                    ) : (
                      <p className="mt-4 rounded-2xl border border-white/10 bg-white/5 p-3 text-xs text-slate-500">
                        {t("noAspectSentimentYet", "comments")}
                      </p>
                    )}
                  </article>
                ))
              )}
            </div>

            {totalPages > 1 && (
              <div className="mt-6 flex items-center justify-center gap-4">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="rounded-2xl border border-white/10 bg-white/5 px-4 py-2 text-sm text-slate-300 hover:bg-white/10 disabled:opacity-50"
                >
                  Previous
                </button>
                <span className="text-sm text-slate-400">
                  Page {page} of {totalPages}
                </span>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={page >= totalPages}
                  className="rounded-2xl border border-white/10 bg-white/5 px-4 py-2 text-sm text-slate-300 hover:bg-white/10 disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
