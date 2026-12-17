import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Archive, Crown, ScrollText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { apiGet, apiPost } from "@/lib/api";
import { errMsg, fmtDate } from "@/lib/format";
import type { AuditOut, CloseRequest, CloseTeamOut, TeamDetail, TransferRequest } from "@/lib/types";

export function TransferOwnership({ team, onDone }: { team: TeamDetail; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState("");
  const [confirm, setConfirm] = useState("");
  const admins = team.members.filter((m) => m.role === "admin");
  const m = useMutation({
    mutationFn: (b: TransferRequest) => apiPost<TeamDetail>(`/teams/${team.id}/transfer`, b),
    onSuccess: () => {
      toast.success("Ownership transferred — you are now an admin");
      setOpen(false);
      onDone();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" size="sm" data-testid="team-transfer-open-btn" />}>
        <Crown className="size-4 text-amber-300" /> Transfer ownership
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Transfer ownership of {team.name}</DialogTitle>
          <DialogDescription>Ownership can only go to an admin. You become an admin. This is recorded in the audit log.</DialogDescription>
        </DialogHeader>
        {admins.length === 0 ? (
          <p className="text-sm text-amber-300" data-testid="team-transfer-no-admins">Promote a member to admin first.</p>
        ) : (
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); m.mutate({ new_owner_id: to, confirm_name: confirm }); }}>
            <div className="space-y-1.5">
              <Label>New owner</Label>
              <Select value={to} onValueChange={(v) => setTo(v ?? "")}>
                <SelectTrigger className="w-full" data-testid="team-transfer-target-select">
                  <SelectValue>{(v) => admins.find((a) => a.user_id === v)?.display_name ?? "Choose an admin"}</SelectValue>
                </SelectTrigger>
                <SelectContent>{admins.map((a) => <SelectItem key={a.user_id} value={a.user_id}>{a.display_name}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="transfer-confirm">Type <span className="font-mono">{team.name}</span> to confirm</Label>
              <Input id="transfer-confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} data-testid="team-transfer-confirm-input" />
            </div>
            <DialogFooter>
              <Button type="submit" disabled={m.isPending || !to || confirm !== team.name} data-testid="team-transfer-submit-btn">
                {m.isPending ? "Transferring…" : "Transfer ownership"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function CloseTeam({ team, onDone }: { team: TeamDetail; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState("");
  const [result, setResult] = useState<CloseTeamOut | null>(null);
  const m = useMutation({
    mutationFn: (b: CloseRequest) => apiPost<CloseTeamOut>(`/teams/${team.id}/close`, b),
    onSuccess: (r) => {
      setResult(r);
      toast.success(`Team closed — ${r.documents_deleted} memory documents deleted`);
      onDone();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="destructive" size="sm" data-testid="team-close-open-btn" />}>
        <Archive className="size-4" /> Close team
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Close {team.name}</DialogTitle>
          <DialogDescription>
            Permanently deletes this team's shared Hindsight memory and freezes its incidents as a read-only archive.
            Personal memories and other teams are not affected. This cannot be undone.
          </DialogDescription>
        </DialogHeader>
        {result ? (
          <div className="text-sm space-y-1" data-testid="team-close-result">
            <p>Memory documents deleted: <b>{result.documents_deleted}</b> of {result.documents_found}</p>
            <p>Memory units still tagged to the team (checked in Hindsight): <b data-testid="team-close-remaining">{result.remaining_memory_units}</b></p>
            <p>Incidents kept as a read-only archive: <b>{result.incidents_archived}</b></p>
          </div>
        ) : (
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); m.mutate({ confirm_name: confirm }); }}>
            <Label htmlFor="close-confirm">Type <span className="font-mono">{team.name}</span> to confirm</Label>
            <Input id="close-confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} data-testid="team-close-confirm-input" />
            <DialogFooter>
              <Button type="submit" variant="destructive" disabled={m.isPending || confirm !== team.name} data-testid="team-close-submit-btn">
                {m.isPending ? "Deleting team memory…" : "Close team and delete its memory"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

const ACTION_LABEL: Record<string, string> = {
  "team.created": "created the team", "invite.created": "invited", "invite.revoked": "revoked an invite for",
  "invite.accepted": "joined via invite", "member.role_changed": "changed a role", "member.removed": "removed a member",
  "member.left": "left the team", "team.ownership_transferred": "transferred ownership", "team.closed": "closed the team",
  "team.close_failed": "tried to close the team (memory not fully removed)", "incident.handoff": "handed off",
};

export function AuditLog({ teamId }: { teamId: string }) {
  const q = useQuery({ queryKey: ["team-audit", teamId], queryFn: () => apiGet<AuditOut[]>(`/teams/${teamId}/audit`) });
  return (
    <div className="rounded-lg border border-border bg-card/80 p-4" data-testid="team-audit-log">
      <p className="text-sm font-semibold mb-2 flex items-center gap-2"><ScrollText className="size-4 text-amber-300" />Audit log</p>
      {q.isError && <p className="text-xs text-red-300">{errMsg(q.error)}</p>}
      <div className="max-h-72 overflow-y-auto divide-y divide-border text-xs">
        {(q.data ?? []).map((a) => (
          <div key={a.id} className="py-1.5 flex gap-3" data-testid={`team-audit-row-${a.id}`}>
            <span className="font-mono text-[10px] text-muted-foreground w-32 shrink-0">{fmtDate(a.created_at)}</span>
            <span className="flex-1">
              <b>{a.actor_name ?? a.actor_id}</b> {ACTION_LABEL[a.action] ?? a.action}
              {a.detail && Object.keys(a.detail).length > 0 && (
                <span className="text-muted-foreground"> · {Object.entries(a.detail).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.length : String(v)}`).join(", ")}</span>
              )}
            </span>
          </div>
        ))}
        {q.data?.length === 0 && <p className="text-muted-foreground py-2">No entries yet.</p>}
      </div>
    </div>
  );
}
