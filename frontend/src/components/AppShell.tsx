import { useState } from "react";
import { Link, NavLink, Navigate, Outlet } from "react-router-dom";
import { Show, UserButton } from "@clerk/react";
import { AlertOctagon, BarChart3, BrainCircuit, LayoutDashboard, Menu, Settings, Sparkles, UserRound } from "lucide-react";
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

export default function AppShell() {
  const [open, setOpen] = useState(false);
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
                <div className="ml-auto flex items-center gap-3">
                  <Link
                    to="/incidents/new"
                    data-testid="header-create-incident-btn"
                    className="rounded-md bg-red-600 hover:bg-red-500 px-3.5 py-1.5 text-xs font-medium text-white shadow-md transition-colors"
                  >
                    Report Incident
                  </Link>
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
