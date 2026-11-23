"use client";

import { Sparkles } from "@/components/ui/icons";

import { CreateWorkspaceModal } from "@/components/create-workspace-modal";

export function CreateFirstWorkspace() {
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[radial-gradient(circle_at_top_left,_rgba(249,115,22,0.06),_transparent_40%),radial-gradient(circle_at_top_right,_rgba(128,140,68,0.07),_transparent_36%),linear-gradient(180deg,_var(--color-background),_var(--color-muted))] px-4 py-8 text-foreground">
      <div className="max-w-xl text-center opacity-70">
        <div className="mb-6 flex justify-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-[#fff] shadow-sm">
            <Sparkles size={26} />
          </div>
        </div>
        <h1 className="text-2xl font-semibold text-foreground">
          Create your first workspace
        </h1>
        <p className="mx-auto mt-2 max-w-md break-words text-sm text-slate-400">
          Workspaces hold your sources, sentiment results, alerts, and aspect insights.
        </p>
      </div>

      <CreateWorkspaceModal open required allowSkip />
    </div>
  );
}
