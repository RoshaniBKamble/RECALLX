// Instant dashboards: the last successful response for a (user, workspace, path) is kept in
// localStorage and rendered immediately, then refreshed from the API in the background. Entries
// are wiped on sign-out (lib/session) and never shared across users or workspaces.
import { apiGet } from "./api";
import { getSessionUser, getWorkspace } from "./workspace";

const PREFIX = "recallx.cache.v1:";

function key(path: string): string | null {
  const user = getSessionUser();
  return user ? `${PREFIX}${user}:${getWorkspace()}:${path}` : null;
}

function load<T>(path: string): { data: T; at: number } | undefined {
  const k = key(path);
  if (!k) return undefined;
  try {
    const raw = localStorage.getItem(k);
    return raw ? (JSON.parse(raw) as { data: T; at: number }) : undefined;
  } catch {
    return undefined;
  }
}

export function persistedQuery<T>(queryKey: unknown[], path: string) {
  const saved = load<T>(path);
  return {
    queryKey,
    queryFn: async () => {
      const data = await apiGet<T>(path);
      const k = key(path);
      if (k) {
        try {
          localStorage.setItem(k, JSON.stringify({ data, at: Date.now() }));
        } catch {
          /* storage full — the live response still renders */
        }
      }
      return data;
    },
    initialData: saved?.data,
    initialDataUpdatedAt: saved?.at,
    staleTime: 0, // always refresh in the background
  };
}

export function clearPersisted(): void {
  for (let i = localStorage.length - 1; i >= 0; i--) {
    const k = localStorage.key(i);
    if (k?.startsWith(PREFIX)) localStorage.removeItem(k);
  }
}
