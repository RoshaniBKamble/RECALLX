import { useEffect, useLayoutEffect, useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { ClerkProvider, useAuth } from "@clerk/react";
import { dark } from "@clerk/ui/themes";
import { beginSession, configureAuthSession } from "@/lib/session";
import { setSessionUser } from "@/lib/workspace";

const appearance = {
  theme: dark,
  variables: {
    colorPrimary: "#8B5CF6",
    colorBackground: "#0E1424",
    colorInput: "#111A2E",
    fontFamily: "'Geist Variable', sans-serif",
    borderRadius: "0.6rem",
  },
  captcha: { theme: "dark" as const },
};

interface ClerkConfig {
  enabled: boolean;
  publishable_key: string;
  proxy_url: string;
}

function AuthBridge({ children }: { children: React.ReactNode }) {
  const { isLoaded, sessionId, userId, getToken, signOut } = useAuth();
  setSessionUser(userId);
  const [readySession, setReadySession] = useState<typeof sessionId>();
  useLayoutEffect(() => {
    if (!isLoaded) return;
    configureAuthSession({ getToken, signOut: (redirectUrl) => signOut({ redirectUrl }) });
    if (readySession === sessionId) return;
    if (readySession !== undefined) beginSession();
    setReadySession(sessionId);
  }, [isLoaded, sessionId, readySession, getToken, signOut]);
  return isLoaded && sessionId !== undefined && readySession === sessionId ? children : <FullPageLoader />;
}

export function FullPageLoader({ label = "Connecting to RECALLX…" }: { label?: string }) {
  return (
    <div className="min-h-screen grid place-items-center bg-background grid-bg" data-testid="auth-loading">
      <div className="flex items-center gap-3 text-sm text-muted-foreground font-mono">
        <span className="size-2.5 rounded-full bg-cyan-400 animate-pulse-ring" />
        {label}
      </div>
    </div>
  );
}

// Starts Clerk from the backend's runtime config (keys never live in the bundle) and wraps the
// authenticated part of the app. Rendered as a layout route inside the single BrowserRouter.
export default function ClerkAuthLayout() {
  const navigate = useNavigate();
  const [config, setConfig] = useState<ClerkConfig | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async (attempt = 0) => {
      try {
        const cfg = (await (await fetch("/api/clerk/config")).json()) as ClerkConfig;
        if (cfg.enabled) {
          if (!cancelled) setConfig(cfg);
          return;
        }
      } catch {
        /* backend restarting — retry */
      }
      if (cancelled) return;
      if (attempt >= 20) return setUnavailable(true);
      setTimeout(() => load(attempt + 1), 1500);
    };
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  if (unavailable)
    return <FullPageLoader label="Sign-in is unavailable right now. Refresh the page to try again." />;
  if (!config) return <FullPageLoader />;
  return (
    <ClerkProvider
      publishableKey={config.publishable_key}
      proxyUrl={config.proxy_url || undefined}
      appearance={appearance}
      routerPush={(to) => navigate(to)}
      routerReplace={(to) => navigate(to, { replace: true })}
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/dashboard"
      signUpFallbackRedirectUrl="/dashboard"
      afterSignOutUrl="/"
    >
      <AuthBridge>
        <Outlet />
      </AuthBridge>
    </ClerkProvider>
  );
}
