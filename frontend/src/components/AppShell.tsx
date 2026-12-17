import { useEffect, useState } from "react";
import { Link, NavLink, Navigate, Outlet, useNavigate } from "react-router-dom";
import { Show, UserButton } from "@clerk/react";
import { toast } from "sonner";
import { AlertOctagon, BarChart3, CalendarCheck, BrainCircuit, LayoutDashboard, Menu, Settings, Sparkles, TrendingUp, UserRound, Users } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { switchWorkspace, useCan, useCurrentWorkspace, useWorkspaceId, useWorkspaces } from "@/lib/workspace";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Toaster } from "@/components/ui/sonner";
import { cn } from "@/lib/utils";

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5 group" data-testid="nav-brand-logo">
      <img src="/favicon.svg" alt="RECALLX" className="size-8 rounded-lg transition-transform duration-300 group-hover:rotate-6" />
      {!compact && (
        <span className="flex flex-col leading-none">
          <span className="font-heading text-lg font-bold tracking-tight">RECALL<span className="text-cyan-400">X</span></span>
          <span className="font-mono text-[9px] tracking-[0.25em] text-muted-foreground">INCIDENT INTELLIGENCE</span>
        </span>
      )}
    </Link>
  );
}

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, id: "nav-dashboard-link" },
  { to: "/incidents", label: "Incidents", icon: AlertOctagon, id: "nav-incidents-link" },
  { to: "/memory", label: "Memory Explorer", icon: BrainCircuit, id: "nav-memory-link" },
  { to: "/analytics", label: "Analytics", icon: BarChart3, id: "nav-analytics-link" },
  { to: "/learning", label: "Learning Timeline", icon: TrendingUp, id: "nav-learning-link" },
  { to: "/reviews", label: "Weekly Review", icon: CalendarCheck, id: "nav-reviews-link" },
  { to: "/team", label: "Teams", icon: Users, id: "nav-team-link" },
  { to: "/demo", label: "Guided Demo", icon: Sparkles, id: "nav-demo-link" },
  { to: "/settings", label: "Settings", icon: Settings, id: "nav-settings-link" },
  { to: "/profile", label: "Profile", icon: UserRound, id: "nav-profile-link" },
];

function NavItems({ onNavigate, prefix = "" }: { onNavigate?: () => void; prefix?: string }) {
  return (
    <>
      {NAV.map((n) => (
        <NavLink
          key={n.to}
          to={n.to}
          onClick={onNavigate}
          data-testid={prefix + n.id}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors duration-150",
              isActive ? "bg-violet-500/15 text-violet-200 border border-violet-500/30" : "text-muted-foreground hover:text-foreground hover:bg-accent border border-transparent",
            )
          }
        >
          <n.icon className="size-4" />
          {n.label}
        </NavLink>
      ))}
    </>
  );
}

const ROLE_STYLE: Record<string, string> = {
  owner: "text-amber-300 border-amber-500/40",
  admin: "text-violet-300 border-violet-500/40",
  engineer: "text-cyan-300 border-cyan-500/40",
  viewer: "text-slate-300 border-slate-500/40",
};

export function WorkspaceSwitcher() {
  const ws = useWorkspaceId();
  const list = useWorkspaces();
  const { role } = useCan();
  const cur = useCurrentWorkspace();
  const nav = useNavigate();
  const teams = list.data?.teams ?? [];
  useEffect(() => {
    if (!list.data) return;
    list.data.joined.forEach((n) => toast.success(`You joined the team “${n}”`));
    // a removed membership (or stale selection) falls back to the private workspace
    if (ws !== "personal" && !list.data.teams.some((t) => t.id === ws)) switchWorkspace("personal");
  }, [list.data, ws]);
  return (
    <div className="flex items-center gap-2">
      <Select
        value={ws}
        onValueChange={(v) => {
          switchWorkspace(v);
          nav("/dashboard");
        }}
      >
        <SelectTrigger className="h-8 min-w-40 max-w-56 text-xs" data-testid="workspace-switcher">
          <SelectValue>{(v) => (v === "personal" ? "Personal workspace" : (teams.find((t) => t.id === v)?.name ?? "Team"))}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="personal" data-testid="workspace-option-personal">Personal workspace</SelectItem>
          {teams.map((t) => (
            <SelectItem key={t.id} value={t.id} data-testid={`workspace-option-${t.id}`}>
              {t.name} · {t.status === "closed" ? "archived" : t.role}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {role && (
        <span className={cn("hidden sm:inline rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider", ROLE_STYLE[role])} data-testid="workspace-role-badge">
          {ws === "personal" ? "private" : cur.data?.closed ? "archived" : role}
        </span>
      )}
    </div>
  );
}

// Keyed by workspace: switching remounts the whole shell, so every query is re-created and refetched
// with the new X-Workspace header and nothing from the previous workspace can stay on screen.
export default function AppShell() {
  const ws = useWorkspaceId();
  return <ShellInner key={ws} />;
}

function ShellInner() {
  const [open, setOpen] = useState(false);
  const { can } = useCan();
  return (
    <>
      <Show when="signed-out">
        <Navigate to="/sign-in" replace />
      </Show>
      <Show when="signed-in">
        <div className="min-h-screen flex bg-background">
          <aside className="hidden lg:flex w-60 shrink-0 flex-col gap-6 border-r border-border bg-sidebar px-4 py-5 sticky top-0 h-screen">
            <Logo />
            <nav className="flex flex-col gap-1">
              <NavItems />
            </nav>
            <div className="mt-auto rounded-lg border border-border bg-card/60 p-3 text-xs text-muted-foreground">
              <p className="font-mono text-[10px] tracking-[0.2em] text-cyan-400 mb-1">MEMORY ENGINE</p>
              Hindsight retain · recall · reflect
            </div>
          </aside>
          <div className="flex-1 min-w-0 flex flex-col">
            <header className="sticky top-0 z-40 glass border-b border-border">
              <div className="flex items-center gap-3 px-4 sm:px-6 h-14">
                <Sheet open={open} onOpenChange={setOpen}>
                  <SheetTrigger
                    className="lg:hidden inline-flex size-9 items-center justify-center rounded-md border border-border"
                    data-testid="mobile-nav-trigger"
                  >
                    <Menu className="size-4" />
                  </SheetTrigger>
                  <SheetContent side="left" className="w-64 bg-sidebar p-4">
                    <SheetTitle className="sr-only">Navigation</SheetTitle>
                    <div className="mb-6">
                      <Logo />
                    </div>
                    <nav className="flex flex-col gap-1">
                      <NavItems onNavigate={() => setOpen(false)} prefix="mobile-" />
                    </nav>
                  </SheetContent>
                </Sheet>
                <div className="lg:hidden">
                  <Logo compact />
                </div>
                <WorkspaceSwitcher />
                <div className="ml-auto flex items-center gap-3">
                  {can("incident:write") && <Link
                    to="/incidents/new"
                    data-testid="header-create-incident-btn"
                    className="rounded-md bg-red-600 hover:bg-red-500 px-3.5 py-1.5 text-xs font-medium text-white shadow-md transition-colors"
                  >
                    Report Incident
                  </Link>}
                  <div data-testid="user-menu">
                    <UserButton />
                  </div>
                </div>
              </div>
            </header>
            <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 grid-bg">
              <Outlet />
            </main>
          </div>
        </div>
      </Show>
      <Toaster richColors />
    </>
  );
}

export function PageHeader({ kicker, title, children, testId }: { kicker: string; title: string; children?: React.ReactNode; testId?: string }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
      <div>
        <p className="font-mono text-[11px] tracking-[0.25em] text-cyan-400 uppercase">{kicker}</p>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight mt-1" data-testid={testId}>
          {title}
        </h1>
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}
