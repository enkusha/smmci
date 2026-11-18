"use client";

import { ChevronDown, Layers3, Plus, Zap } from "@/components/ui/icons";
import { useState } from "react";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { CreateWorkspaceModal } from "@/components/create-workspace-modal";

export function WorkspaceSelector() {
  const {
    workspaces,
    activeWorkspace,
    isLoading,
    setActiveWorkspace,
  } = useWorkspace();
  const [isOpen, setIsOpen] = useState(false);
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

  const hasNoWorkspaces = !isLoading && workspaces.length === 0;
  const displayName = isLoading
    ? "Loading..."
    : hasNoWorkspaces
      ? "No workspace"
      : (activeWorkspace?.name ?? "Select workspace");

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className={`flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-1.5 text-left transition-colors ${
          hasNoWorkspaces
            ? "border-amber-500/30 bg-amber-500/10 hover:bg-amber-500/15"
            : "border-white/10 bg-white/5 hover:bg-white/10"
        }`}
        aria-expanded={isOpen}
        aria-haspopup="listbox"
        title={displayName}
      >
        <div className="min-w-0 flex-1">
          <p
            className={`truncate text-xs font-semibold ${
              hasNoWorkspaces ? "text-amber-700" : "text-foreground"
            }`}
          >
            {displayName}
          </p>
          {hasNoWorkspaces && (
            <p className="truncate text-[11px] text-amber-700/70">
              Create one to get started
            </p>
          )}
        </div>
        <ChevronDown
          size={16}
          className={`ml-2 shrink-0 ${hasNoWorkspaces ? "text-amber-400" : "text-slate-400"} transition-transform ${isOpen ? "rotate-180" : ""}`}
        />
      </button>

      {isOpen && (
        <>
          {/* Backdrop */}
          <div
            className="fixed inset-0 z-40"
            onClick={() => setIsOpen(false)}
            aria-hidden="true"
          />

          {/* Dropdown */}
          <div className="absolute left-0 top-full z-50 mt-2 rounded-2xl border border-white/10 bg-slate-900 shadow-xl shadow-black/40 w-64 sm:w-80">
            {hasNoWorkspaces ? (
              // Empty state
              <div className="p-6 text-center">
                <div className="mb-4 flex justify-center">
                  <div className="rounded-full bg-amber-500/20 p-3">
                    <Zap size={24} className="text-amber-400" />
                  </div>
                </div>
                <h3 className="text-sm font-semibold text-white">
                  No workspace yet
                </h3>
                <p className="mt-2 text-xs text-slate-400">
                  Create your first workspace to start monitoring social media
                  and get real-time insights.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setIsOpen(false);
                    setIsCreateModalOpen(true);
                  }}
                  className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-cyan-400 px-3 py-2.5 text-sm font-semibold text-[#fff] transition-colors hover:bg-cyan-300"
                >
                  <Plus size={16} />
                  Create workspace
                </button>
              </div>
            ) : (
              <>
                <div className="p-2">
                  <p className="px-3 py-1 text-xs font-medium uppercase tracking-[0.25em] text-slate-500">
                    Select workspace
                  </p>

                  <div
                    className="space-y-1"
                    role="listbox"
                    aria-label="Workspaces"
                  >
                    {workspaces.map((workspace) => (
                      <button
                        key={workspace.id}
                        type="button"
                        onClick={() => {
                          setActiveWorkspace(workspace);
                          setIsOpen(false);
                        }}
                        className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left transition-colors ${
                          activeWorkspace?.id === workspace.id
                            ? "bg-cyan-400/15 text-cyan-700"
                            : "text-slate-300 hover:bg-white/5"
                        }`}
                        role="option"
                        aria-selected={activeWorkspace?.id === workspace.id}
                      >
                        <Layers3
                          size={16}
                          className={
                            activeWorkspace?.id === workspace.id
                              ? "text-cyan-700"
                              : "text-slate-500"
                          }
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-medium">
                            {workspace.name}
                          </p>
                          {workspace.source_count !== undefined && (
                            <p className="text-[11px] text-slate-500">
                              {workspace.source_count} sources
                            </p>
                          )}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="border-t border-white/10 p-2">
                  <button
                    type="button"
                    onClick={() => {
                      setIsOpen(false);
                      setIsCreateModalOpen(true);
                    }}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-slate-400 transition-colors hover:bg-white/5 hover:text-white"
                  >
                    <Plus size={16} />
                    Create new workspace
                  </button>
                </div>
              </>
            )}
          </div>
        </>
      )}

      <CreateWorkspaceModal
        open={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
      />
    </div>
  );
}
