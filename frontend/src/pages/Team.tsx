import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Crown, LogOut, Mail, Trash2, UserPlus, Users } from "lucide-react";
import { PageHeader } from "@/components/AppShell";
import { EmptyState } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { apiDelete, apiGet, apiPatch, apiPost } from "@/lib/api";
import { errMsg, fmtDate } from "@/lib/format";
import type { GrantableRole, InviteCreate, InviteOut, MemberOut, RoleUpdate, TeamCreate, TeamDetail, TeamRole, UserOut, WorkspaceTeam } from "@/lib/types";
import { switchWorkspace, useWorkspaceId, useWorkspaces } from "@/lib/workspace";
import { useNavigate } from "react-router-dom";
import { cn } from "@/lib/utils";
import { AuditLog, CloseTeam, TransferOwnership } from "@/components/TeamAdmin";

const RANK: Record<TeamRole, number> = { viewer: 0, engineer: 1, admin: 2, owner: 3 };
const ROLE_HELP: Record<TeamRole, string> = {
  owner: "Full control, manages admins",
  admin: "Invites and manages engineers & viewers",
  engineer: "Reports, investigates and confirms fixes",
  viewer: "Reads team incidents and memory only",
};
// Mirrors backend routers/teams.can_grant: only roles below your own.
const grantable = (me: TeamRole): GrantableRole[] => (["admin", "engineer", "viewer"] as GrantableRole[]).filter((r) => RANK[r] < RANK[me]);

export default function TeamPage() {
  const ws = useWorkspaceId();
  const list = useWorkspaces();
  const qc = useQueryClient();
  const nav = useNavigate();
  const teams = list.data?.teams ?? [];
  const [picked, setPicked] = useState<string | null>(null);
  const selected = picked ?? (ws !== "personal" ? ws : teams[0]?.id ?? null);
  const [name, setName] = useState("");
  const create = useMutation({
    mutationFn: (b: TeamCreate) => apiPost<WorkspaceTeam>("/teams", b),
    onSuccess: (t) => {
      toast.success(`Team “${t.name}” created — you are the owner`);
      setName("");
      setPicked(t.id);
      qc.invalidateQueries({ queryKey: ["workspaces"] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <div data-testid="team-page-root">
      <PageHeader kicker="Shared on-call memory" title="Teams" testId="team-title" />
      <p className="text-sm text-muted-foreground max-w-3xl -mt-3 mb-6" data-testid="team-explainer">
        A team shares its incidents and its Hindsight memory. Only engineer-confirmed outcomes — verified fixes and failed attempts —
        become team learning; unverified AI hypotheses never do. Your personal workspace stays private.
      </p>
      <div className="grid lg:grid-cols-[320px_1fr] gap-5">
        <div className="space-y-4">
          <div className="rounded-lg border border-border bg-card/80 p-4">
            <p className="text-sm font-semibold mb-3 flex items-center gap-2"><Users className="size-4 text-cyan-300" />Your teams</p>
            {list.isLoading && <p className="text-xs text-muted-foreground">Loading…</p>}
            {teams.length === 0 && !list.isLoading && <p className="text-xs text-muted-foreground" data-testid="team-list-empty">You are not in any team yet.</p>}
            <div className="space-y-1.5">
              {teams.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setPicked(t.id)}
                  className={cn(
                    "w-full text-left rounded-md border px-3 py-2 transition-colors duration-150",
                    selected === t.id ? "border-cyan-500/50 bg-cyan-500/10" : "border-border hover:bg-accent",
                  )}
                  data-testid={`team-list-item-${t.id}`}
                >
                  <span className="block text-sm font-medium truncate">{t.name}</span>
                  <span className="font-mono text-[10px] text-muted-foreground uppercase">{t.status === "closed" ? "archived · " : ""}{t.role} · {t.member_count} member{t.member_count === 1 ? "" : "s"}{ws === t.id ? " · active" : ""}</span>
                </button>
              ))}
            </div>
          </div>
          <form
            className="rounded-lg border border-border bg-card/80 p-4 space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              create.mutate({ name: name.trim() });
            }}
          >
            <Label htmlFor="team-name">Create a team</Label>
            <Input id="team-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Payments on-call" maxLength={120} data-testid="team-create-name-input" />
            <Button type="submit" size="sm" disabled={create.isPending || name.trim().length < 2} data-testid="team-create-btn">
              {create.isPending ? "Creating…" : "Create team"}
            </Button>
          </form>
        </div>
        {selected ? (
          <TeamPanel
            teamId={selected}
            active={ws === selected}
            onOpen={() => {
              switchWorkspace(selected);
              nav("/dashboard");
            }}
            onLeft={() => {
              setPicked(null);
              if (ws === selected) switchWorkspace("personal");
              qc.invalidateQueries({ queryKey: ["workspaces"] });
            }}
          />
        ) : (
          <EmptyState title="No team selected" hint="Create a team, or ask a team admin to invite your email address. Invites are accepted automatically the next time you sign in." testId="team-detail-empty" />
        )}
      </div>
    </div>
  );
}

function TeamPanel({ teamId, active, onOpen, onLeft }: { teamId: string; active: boolean; onOpen: () => void; onLeft: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["team", teamId], queryFn: () => apiGet<TeamDetail>(`/teams/${teamId}`) });
  const meQ = useQuery({ queryKey: ["me"], queryFn: () => apiGet<UserOut>("/me") });
  const selfId = meQ.data?.id;
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["team", teamId] });
    qc.invalidateQueries({ queryKey: ["workspaces"] });
    qc.invalidateQueries({ queryKey: ["team-audit", teamId] });
    qc.invalidateQueries({ queryKey: ["workspace-current"] });
  };
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<GrantableRole>("engineer");
  const invite = useMutation({
    mutationFn: (b: InviteCreate) => apiPost<InviteOut>(`/teams/${teamId}/invites`, b),
    onSuccess: (i) => {
      toast.success(`Invite for ${i.email} created — they join on their next sign-in`);
      setEmail("");
      refresh();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => apiDelete<void>(`/teams/${teamId}/invites/${id}`),
    onSuccess: () => { toast.success("Invite revoked"); refresh(); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const setMemberRole = useMutation({
    mutationFn: ({ uid, b }: { uid: string; b: RoleUpdate }) => apiPatch<MemberOut>(`/teams/${teamId}/members/${uid}`, b),
    onSuccess: (m) => { toast.success(`${m.display_name} is now ${m.role}`); refresh(); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const remove = useMutation({
    mutationFn: (uid: string) => apiDelete<void>(`/teams/${teamId}/members/${uid}`),
    onSuccess: (_r, uid) => {
      if (uid === selfId) {
        toast.success("You left the team");
        onLeft();
      } else {
        toast.success("Member removed — their access ends immediately");
        refresh();
      }
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const d = q.data;
  const myRole = d?.my_role;
  if (q.isError) return <EmptyState title="Team unavailable" hint={errMsg(q.error)} testId="team-detail-error" />;
  if (!d || !myRole) return <div className="rounded-lg border border-border bg-card/60 h-64 animate-pulse" />;
  const roles = d.status === "active" ? grantable(myRole) : [];
  const canManage = (m: MemberOut) => m.user_id !== selfId && roles.length > 0 && RANK[m.role] < RANK[myRole];
  return (
    <div className="space-y-4" data-testid="team-detail">
      <div className="rounded-lg border border-border bg-card/80 p-4 flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-48">
          <p className="text-lg font-semibold flex items-center gap-2" data-testid="team-detail-name">
            {d.name}
            {d.status === "closed" && <span className="rounded border border-slate-500/50 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-300" data-testid="team-closed-badge">closed · read-only archive</span>}
          </p>
          <p className="text-xs text-muted-foreground">You are <span className="font-mono uppercase text-cyan-300" data-testid="team-my-role">{myRole}</span> — {ROLE_HELP[myRole]}</p>
        </div>
        {myRole === "owner" && d.status === "active" && (
          <div className="flex gap-2">
            <TransferOwnership team={d} onDone={refresh} />
            <CloseTeam team={d} onDone={refresh} />
          </div>
        )}
        {active ? (
          <span className="text-xs font-mono text-emerald-300" data-testid="team-active-label">● active workspace</span>
        ) : (
          <Button size="sm" onClick={onOpen} data-testid="team-open-workspace-btn">Switch to this team</Button>
        )}
      </div>
      <div className="rounded-lg border border-border bg-card/80">
        <p className="text-sm font-semibold px-4 pt-4 pb-2">Members ({d.members.length})</p>
        <div className="divide-y divide-border">
          {d.members.map((m) => (
            <div key={m.user_id} className="flex flex-wrap items-center gap-3 px-4 py-2.5" data-testid={`team-member-${m.user_id}`}>
              <div className="flex-1 min-w-48">
                <p className="text-sm flex items-center gap-1.5">{m.role === "owner" && <Crown className="size-3.5 text-amber-300" />}{m.display_name}</p>
                <p className="text-[11px] text-muted-foreground font-mono">{m.email ?? "email not verified"} · joined {fmtDate(m.joined_at)}</p>
              </div>
              {canManage(m) ? (
                <>
                  <Select value={m.role} onValueChange={(v) => setMemberRole.mutate({ uid: m.user_id, b: { role: v as GrantableRole } })}>
                    <SelectTrigger className="h-8 w-32 text-xs" data-testid={`team-member-role-select-${m.user_id}`}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {roles.map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}
                    </SelectContent>
                  </Select>
                  <Button variant="ghost" size="sm" disabled={remove.isPending} onClick={() => remove.mutate(m.user_id)} data-testid={`team-member-remove-btn-${m.user_id}`}>
                    <Trash2 className="size-4 text-red-300" />
                  </Button>
                </>
              ) : (
                <span className="font-mono text-[11px] uppercase text-muted-foreground w-32 text-right" data-testid={`team-member-role-${m.user_id}`}>{m.role}</span>
              )}
            </div>
          ))}
        </div>
        {myRole !== "owner" && selfId && d.status === "active" && (
          <div className="px-4 py-3 border-t border-border">
            <Button variant="outline" size="sm" disabled={remove.isPending} onClick={() => remove.mutate(selfId)} data-testid="team-leave-btn">
              <LogOut className="size-4" /> Leave team
            </Button>
          </div>
        )}
      </div>
      {(myRole === "owner" || myRole === "admin") && <AuditLog teamId={d.id} />}
      {roles.length > 0 && (
        <div className="rounded-lg border border-border bg-card/80 p-4 space-y-3">
          <p className="text-sm font-semibold flex items-center gap-2"><UserPlus className="size-4 text-emerald-300" />Invite by email</p>
          <form
            className="flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              invite.mutate({ email: email.trim(), role });
            }}
          >
            <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="engineer@company.com" className="flex-1 min-w-56" data-testid="team-invite-email-input" />
            <Select value={role} onValueChange={(v) => setRole(v as GrantableRole)}>
              <SelectTrigger className="w-36" data-testid="team-invite-role-select"><SelectValue /></SelectTrigger>
              <SelectContent>{roles.map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}</SelectContent>
            </Select>
            <Button type="submit" disabled={invite.isPending || !email.includes("@")} data-testid="team-invite-submit-btn">{invite.isPending ? "Inviting…" : "Send invite"}</Button>
          </form>
          <p className="text-[11px] text-muted-foreground">The invite is stored in RECALLX; the person joins automatically when they next sign in with this verified email. No email is sent.</p>
          {d.invites.length > 0 && (
            <div className="divide-y divide-border rounded-md border border-border">
              {d.invites.map((i) => (
                <div key={i.id} className="flex items-center gap-3 px-3 py-2 text-sm" data-testid={`team-invite-${i.id}`}>
                  <Mail className="size-4 text-muted-foreground" />
                  <span className="flex-1 truncate">{i.email}</span>
                  <span className="font-mono text-[11px] uppercase text-muted-foreground">{i.role} · pending</span>
                  {RANK[i.role as TeamRole] < RANK[myRole] && (
                    <Button variant="ghost" size="sm" onClick={() => revoke.mutate(i.id)} disabled={revoke.isPending} data-testid={`team-invite-revoke-btn-${i.id}`}>Revoke</Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
