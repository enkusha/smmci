"use client";

import { AlertCircle, Loader2, PlayCircle, ShieldCheck } from "@/components/ui/icons";

import { api } from "@/lib/api-client";

type ConnectSocialFirstProps = {
  isLoading?: boolean;
  error?: string | null;
};

export function ConnectSocialFirst({
  isLoading = false,
  error = null,
}: ConnectSocialFirstProps) {
  const connectYoutube = async () => {
  window.location.href = await api.socialAccounts.connectYoutubeUrl()
}

  return (
    <div className="flex min-h-screen items-center justify-center bg-[radial-gradient(circle_at_top_left,_rgba(249,115,22,0.06),_transparent_40%),radial-gradient(circle_at_top_right,_rgba(128,140,68,0.07),_transparent_36%),linear-gradient(180deg,_var(--color-background),_var(--color-muted))] px-4 py-8 text-foreground">
      <div className="w-full max-w-lg">
        <div className="mb-8 text-center">
          <div className="mb-6 flex justify-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-[#fff] shadow-sm">
              <ShieldCheck size={26} />
            </div>
          </div>
          <h1 className="text-2xl font-semibold text-foreground">
            Connect your brand account
          </h1>
          <p className="mx-auto mt-2 max-w-md break-words text-sm text-slate-400">
            Workspaces, sources, and alerts tie to the social account being monitored.
          </p>
        </div>

        <div className="rounded-3xl border border-white/10 bg-gradient-to-b from-slate-900/40 to-slate-950/40 p-8 shadow-2xl shadow-black/40 backdrop-blur-2xl">
          {error && (
            <div className="mb-5 flex items-start gap-3 rounded-2xl border border-red-400/20 bg-red-400/10 p-3">
              <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-700" />
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}

          <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
            <div className="flex items-start gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-red-500/15 text-red-700">
                <PlayCircle size={24} />
              </div>
              <div className="min-w-0 flex-1">
                <h2 className="text-base font-semibold text-foreground">YouTube</h2>
                <p className="mt-1 break-words text-sm leading-6 text-slate-400">
                  Connect the account that represents the brand channel.
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={connectYoutube}
              disabled={isLoading}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-cyan-500 to-emerald-500 px-6 py-3 font-medium text-[#fff] transition-all duration-200 hover:from-cyan-400 hover:to-emerald-400 hover:shadow-lg hover:shadow-cyan-500/30 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isLoading ? (
                <>
                  <Loader2 size={18} className="animate-spin" />
                  Checking connection...
                </>
              ) : (
                <>
                  <PlayCircle size={18} />
                  Connect YouTube
                </>
              )}
            </button>
          </div>

        </div>
      </div>
    </div>
  );
}
