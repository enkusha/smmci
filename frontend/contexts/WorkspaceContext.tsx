"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { api, Workspace } from "@/lib/api-client";
import { useAuth } from "@/contexts/AuthContext";

interface WorkspaceContextValue {
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  isLoading: boolean;
  error: Error | null;
  setActiveWorkspace: (workspace: Workspace) => void;
  refreshWorkspaces: () => Promise<void>;
  createWorkspace: (name: string, description?: string) => Promise<Workspace>;
  updateWorkspace: (id: string, data: Partial<{ name: string; description: string }>) => Promise<Workspace>;
  deleteWorkspace: (id: string) => Promise<void>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(
  undefined,
);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspace, setActiveWorkspaceState] = useState<Workspace | null>(
    null,
  );
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const refreshWorkspaces = useCallback(
    async (preferredWorkspaceId?: string) => {
      setIsLoading(true);
      setError(null);
      try {
        const data = await api.workspaces.list();
        setWorkspaces(data);

        const savedId =
          preferredWorkspaceId ??
          (typeof window !== "undefined"
            ? localStorage.getItem("activeWorkspaceId")
            : null);
        const preferredWorkspace =
          data.find((ws) => ws.id === savedId) ?? data[0];
        if (
          preferredWorkspace &&
          (!activeWorkspace || activeWorkspace.id !== preferredWorkspace.id)
        ) {
          setActiveWorkspaceState(preferredWorkspace);
        }
      } catch (err) {
        setError(
          err instanceof Error ? err : new Error("Failed to load workspaces"),
        );
        setWorkspaces([]);
      } finally {
        setIsLoading(false);
      }
    },
    [activeWorkspace],
  );

  // Load workspaces and restore selected workspace on mount
  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) {
      setWorkspaces([]);
      setActiveWorkspaceState(null);
      setError(null);
      setIsLoading(false);
      return;
    }

    refreshWorkspaces();
  }, [authLoading, isAuthenticated, refreshWorkspaces]); // eslint-disable-line react-hooks/exhaustive-deps

  const setActiveWorkspace = useCallback((workspace: Workspace) => {
    setActiveWorkspaceState(workspace);
    // Persist selection to localStorage
    if (typeof window !== "undefined") {
      localStorage.setItem("activeWorkspaceId", workspace.id);
    }
  }, []);

  const createWorkspace = useCallback(
    async (name: string, description?: string): Promise<Workspace> => {
      const newWorkspace = await api.workspaces.create({ name, description });
      setWorkspaces((current) => [...current, newWorkspace]);
      if (!activeWorkspace) {
        setActiveWorkspaceState(newWorkspace);
        if (typeof window !== "undefined") {
          localStorage.setItem("activeWorkspaceId", newWorkspace.id);
        }
      }
      return newWorkspace;
    },
    [activeWorkspace],
  );

  const updateWorkspace = useCallback(
    async (
      id: string,
      data: Partial<{ name: string; description: string }>,
    ): Promise<Workspace> => {
      const updatedWorkspace = await api.workspaces.update(id, data);
      setWorkspaces((current) =>
        current.map((workspace) =>
          workspace.id === id ? { ...workspace, ...updatedWorkspace } : workspace,
        ),
      );
      if (activeWorkspace?.id === id) {
        setActiveWorkspaceState(updatedWorkspace);
      }
      return updatedWorkspace;
    },
    [activeWorkspace],
  );

  const deleteWorkspace = useCallback(
    async (id: string): Promise<void> => {
      await api.workspaces.delete(id);
      setWorkspaces((current) => current.filter((ws) => ws.id !== id));
      if (activeWorkspace?.id === id) {
        setActiveWorkspaceState(null);
        if (typeof window !== "undefined") {
          localStorage.removeItem("activeWorkspaceId");
        }
      }
    },
    [activeWorkspace],
  );

  const value: WorkspaceContextValue = {
    workspaces,
    activeWorkspace,
    isLoading,
    error,
    setActiveWorkspace,
    refreshWorkspaces,
    createWorkspace,
    updateWorkspace,
    deleteWorkspace,
  };

  return (
    <WorkspaceContext.Provider value={value}>
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext);
  if (context === undefined) {
    throw new Error("useWorkspace must be used within a WorkspaceProvider");
  }
  return context;
}
