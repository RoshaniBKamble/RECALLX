// Active workspace ("personal" or a team id). Every API request carries it as X-Workspace; the
// backend re-validates membership and role on each call, so this value is a selection, not a grant.
import { useSyncExternalStore } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "./api";
import { queryClient } from "./queryClient";
import type { CurrentWorkspace, WorkspacesOut } from "./types";

const KEY = "recallx.workspace";
const listeners = new Set<() => void>();
let current = localStorage.getItem(KEY) || "personal";
let sessionUser = "";

export function getWorkspace(): string {
  return current;
}

export function setSessionUser(id: string | null | undefined): void {
  sessionUser = id ?? "";
}

export function getSessionUser(): string {
  return sessionUser;
}

// Switching wipes every cached query; AppShell is keyed by the workspace id, so all screens remount
// and refetch — no data from the previous workspace can render in the next.
export function switchWorkspace(ws: string): void {
  if (ws === current) return;
  current = ws;
  localStorage.setItem(KEY, ws);
  queryClient.clear();
  listeners.forEach((l) => l());
}

export function useWorkspaceId(): string {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => current,
  );
}

export function useWorkspaces() {
  return useQuery({ queryKey: ["workspaces"], queryFn: () => apiGet<WorkspacesOut>("/workspaces"), staleTime: 30_000 });
}

export function useCurrentWorkspace() {
  return useQuery({ queryKey: ["workspace-current"], queryFn: () => apiGet<CurrentWorkspace>("/workspace"), staleTime: 15_000 });
}

// UI convenience only — the backend enforces every permission independently.
export function useCan() {
  const cur = useCurrentWorkspace();
  const perms = new Set(cur.data?.permissions ?? []);
  return { can: (p: string) => perms.has(p), role: cur.data?.role, ready: !!cur.data };
}
