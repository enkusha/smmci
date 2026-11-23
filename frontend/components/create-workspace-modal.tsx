"use client";

import { FormEvent, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, Loader2, Sparkles, X } from "@/components/ui/icons";
import { useRouter } from "next/navigation";

import { useWorkspace } from "@/contexts/WorkspaceContext";
import { api, SocialAccount } from "@/lib/api-client";

type CreateWorkspaceModalProps = {
  open: boolean;
  onClose?: () => void;
  required?: boolean;
  /** First-run only: let the user skip the form; a default workspace is created. */
  allowSkip?: boolean;
};

// Seed names have keyword lists in English, Amharic and Romanized Amharic
// (ASPECT_LEXICON in app/services/analysis_pipeline/aspect_text.py). They suit
// YouTube content; "general opinion" collects comments that mention no other
// aspect. Other names also work: their own words are used as keywords.
// Edit in Settings later.
const DEFAULT_ASPECTS = [
  "general opinion",
  "content topic",
  "presenter host",
  "voice",
  "song music",
  "video quality",
  "price value",
  "brand reputation",
].join("\n");

export function CreateWorkspaceModal({
  open,
  onClose,
  required = false,
  allowSkip = false,
}: CreateWorkspaceModalProps) {
  const router = useRouter();
  const { createWorkspace, setActiveWorkspace } = useWorkspace();
  const [mounted, setMounted] = useState(false);
  const [workspaceName, setWorkspaceName] = useState("");
  const [description, setDescription] = useState("");
  const [socialAccounts, setSocialAccounts] = useState<SocialAccount[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null);
  const [aliases, setAliases] = useState("");
  const [aspects, setAspects] = useState(DEFAULT_ASPECTS);
  const [isLoadingAccounts, setIsLoadingAccounts] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    let isMounted = true;

    if (!open) return;

    setIsLoadingAccounts(true);
    setError(null);
    api.socialAccounts
      .list()
      .then((accounts) => {
        if (!isMounted) return;
        const youtubeAccounts = accounts.filter(
          (account) => account.is_active && account.platform === "youtube",
        );
        setSocialAccounts(youtubeAccounts);
        setSelectedAccountId((current) => current ?? youtubeAccounts[0]?.id ?? null);
      })
      .catch((err) => {
        if (!isMounted) return;
        setError(
          err instanceof Error
            ? err.message
            : "Could not load connected brand accounts.",
        );
      })
      .finally(() => {
        if (isMounted) {
          setIsLoadingAccounts(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [open]);

  if (!open || !mounted) return null;

  const parseList = (value: string) =>
    Array.from(
      new Set(
        value
          .split(/[\n,]/)
          .map((item) => item.trim())
          .filter(Boolean),
      ),
    );

  const close = () => {
    if (required || isLoading) return;
    setWorkspaceName("");
    setDescription("");
    setAliases("");
    setAspects(DEFAULT_ASPECTS);
    setError(null);
    onClose?.();
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (!workspaceName.trim()) {
      setError("Workspace name is required.");
      return;
    }
    setIsLoading(true);
    try {
      const workspace = await createWorkspace(
        workspaceName.trim(),
        description.trim() || undefined,
      );
      setActiveWorkspace(workspace);

      if (selectedAccountId) {
        await api.workspaces.updateBrandProfile(workspace.id, {
          primary_social_account_id: selectedAccountId,
        });
      }

      const aliasList = parseList(aliases);
      for (const alias of aliasList) {
        await api.workspaces.addBrandAlias(workspace.id, alias);
      }

      const aspectList = parseList(aspects);
      for (const aspect of aspectList) {
        await api.workspaces.addAspect(workspace.id, { name: aspect });
      }

      setWorkspaceName("");
      setDescription("");
      setAliases("");
      setAspects(DEFAULT_ASPECTS);
      onClose?.();
      router.push("/dashboard");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to create workspace. Please try again.",
      );
    } finally {
      setIsLoading(false);
    }
  };

  // "Skip for now": a default workspace with the standard aspects, so every page
  // works at once; the user goes to Sources to paste a video or channel link.
  const skip = async () => {
    setError(null);
    setIsLoading(true);
    try {
      const workspace = await createWorkspace("My workspace", "Created automatically; rename it in Settings.");
      setActiveWorkspace(workspace);
      for (const aspect of parseList(DEFAULT_ASPECTS)) {
        await api.workspaces.addAspect(workspace.id, { name: aspect });
      }
      onClose?.();
      router.push("/sources");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the workspace. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 px-4 py-8 backdrop-blur-sm">
      <div className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-3xl border border-white/10 bg-slate-950/95 p-6 text-slate-100 shadow-2xl shadow-black/50 sm:p-8">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-[#fff] shadow-lg shadow-cyan-500/20">
              <Sparkles size={22} />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.25em] text-cyan-700/70">
                Workspace setup
              </p>
              <h2 className="mt-2 text-2xl font-semibold text-white">
                Create a brand workspace
              </h2>
              <p className="mt-2 text-sm leading-6 text-slate-400">
                A workspace holds your sources, comments, analysis and alerts.
                Linking a brand YouTube channel is optional — you can monitor any
                public video or channel link.
              </p>
            </div>
          </div>
          {(!required || allowSkip) && (
            <button
              type="button"
              onClick={required ? skip : close}
              disabled={isLoading}
              className="rounded-full border border-white/10 bg-white/5 p-2 text-slate-300 hover:bg-white/10 hover:text-white disabled:opacity-50"
              aria-label="Close workspace setup"
            >
              <X size={18} />
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mt-6 space-y-5">
          <div className="grid gap-4 md:grid-cols-2">
            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">
                Workspace name
              </span>
              <input
                type="text"
                placeholder="e.g., Brand Monitoring Lab"
                value={workspaceName}
                onChange={(event) => setWorkspaceName(event.target.value)}
                disabled={isLoading}
                autoFocus
                className="w-full rounded-2xl border border-white/10 bg-white/8 px-4 py-3 text-white placeholder-slate-500 outline-none transition-all focus:border-cyan-400/50 focus:bg-white/12 focus:ring-2 focus:ring-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-50"
              />
            </label>

            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">
                Brand channel
              </span>
              <select
                value={selectedAccountId ?? ""}
                onChange={(event) => setSelectedAccountId(event.target.value || null)}
                disabled={isLoading || isLoadingAccounts}
                className="w-full rounded-2xl border border-white/10 bg-white/8 px-4 py-3 text-white outline-none transition-all focus:border-cyan-400/50 focus:bg-white/12 focus:ring-2 focus:ring-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isLoadingAccounts ? (
                  <option value="" className="bg-slate-900">
                    Loading accounts...
                  </option>
                ) : (
                  <>
                    <option value="" className="bg-slate-900">
                      None — monitor any public video or channel link
                    </option>
                    {socialAccounts.map((account) => (
                      <option key={account.id} value={account.id} className="bg-slate-900">
                        {account.platform_username || account.platform_user_id}
                      </option>
                    ))}
                  </>
                )}
              </select>
              <span className="block text-xs text-slate-500">
                Optional. Connect a YouTube account later in Settings to link your own channel.
              </span>
            </label>
          </div>

          <label className="block space-y-2">
            <span className="text-sm font-medium text-slate-200">
              Description (optional)
            </span>
            <textarea
              placeholder="e.g., Monitor brand mentions across YouTube"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              disabled={isLoading}
              rows={2}
              className="w-full resize-none rounded-2xl border border-white/10 bg-white/8 px-4 py-3 text-white placeholder-slate-500 outline-none transition-all focus:border-cyan-400/50 focus:bg-white/12 focus:ring-2 focus:ring-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-50"
            />
          </label>

          <div className="grid gap-4 md:grid-cols-2">
            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">
                Brand aliases
              </span>
              <textarea
                placeholder={"@brand\nproduct name\nabbreviation"}
                value={aliases}
                onChange={(event) => setAliases(event.target.value)}
                disabled={isLoading}
                rows={4}
                className="w-full resize-none rounded-2xl border border-white/10 bg-white/8 px-4 py-3 text-white placeholder-slate-500 outline-none transition-all focus:border-cyan-400/50 focus:bg-white/12 focus:ring-2 focus:ring-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-50"
              />
              <p className="text-xs text-slate-500">
                One per line or comma-separated. These help identify brand mentions.
              </p>
            </label>

            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">
                Initial sentiment aspects
              </span>
              <textarea
                value={aspects}
                onChange={(event) => setAspects(event.target.value)}
                disabled={isLoading}
                rows={4}
                className="w-full resize-none rounded-2xl border border-white/10 bg-white/8 px-4 py-3 text-white placeholder-slate-500 outline-none transition-all focus:border-cyan-400/50 focus:bg-white/12 focus:ring-2 focus:ring-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-50"
              />
              <p className="text-xs text-slate-500">
                One per line. These pre-fill from the ABSA model&apos;s category set so
                per-aspect scores are captured out of the box. Edit in Settings later.
              </p>
            </label>
          </div>

          {error && (
            <div className="flex items-start gap-3 rounded-2xl border border-red-400/20 bg-red-400/10 p-3">
              <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-700" />
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading || isLoadingAccounts || !workspaceName.trim()}
            className="flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-cyan-500 to-emerald-500 px-6 py-3 font-medium text-[#fff] transition-all hover:from-cyan-400 hover:to-emerald-400 hover:shadow-lg hover:shadow-cyan-500/30 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isLoading ? (
              <>
                <Loader2 size={18} className="animate-spin" />
                Creating workspace...
              </>
            ) : (
              <>
                <Sparkles size={18} />
                Create workspace
              </>
            )}
          </button>
          {allowSkip && (
            <button
              type="button"
              onClick={skip}
              disabled={isLoading}
              className="w-full text-center text-sm font-medium text-slate-400 hover:text-white disabled:opacity-50"
            >
              Skip for now — create &ldquo;My workspace&rdquo; and add a video link
            </button>
          )}
        </form>
      </div>
    </div>,
    document.body,
  );
}
