import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowRightLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiGet, apiPost } from "@/lib/api";
import { errMsg } from "@/lib/format";
import type { HandoffCreate, HandoffOut, IncidentOut, TeamDetail } from "@/lib/types";
import { getSessionUser, useCan } from "@/lib/workspace";

const RECEIVERS = new Set(["owner", "admin", "engineer"]); // mirrors backend HANDOFF_RECEIVER_ROLES

export default function HandoffDialog({ inc }: { inc: IncidentOut }) {
  const { can } = useCan();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState("");
  const [note, setNote] = useState("");
  const isOpen = inc.status === "new" || inc.status === "investigating";
  const team = useQuery({
    queryKey: ["team", inc.team_id],
    queryFn: () => apiGet<TeamDetail>(`/teams/${inc.team_id}`),
    enabled: open && !!inc.team_id,
  });
  const send = useMutation({
    mutationFn: (b: HandoffCreate) => apiPost<HandoffOut>(`/incidents/${inc.id}/handoffs`, b),
    onSuccess: (h) => {
      toast.success(`Handed off to ${h.to_name}`);
      setOpen(false);
      setNote("");
      setTo("");
      qc.invalidateQueries({ queryKey: ["incident", inc.id] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  if (!inc.team_id || !isOpen || !can("incident:write")) return null;
  const me = getSessionUser();
  const people = (team.data?.members ?? []).filter((m) => RECEIVERS.has(m.role) && m.user_id !== me);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" size="sm" data-testid="handoff-open-btn" />}>
        <ArrowRightLeft className="size-4" /> Hand off
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Hand off this incident</DialogTitle>
          <DialogDescription>The teammate becomes the assignee. Your note is saved in the incident timeline. Viewers can't receive assignments.</DialogDescription>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            send.mutate({ to_user_id: to, note: note.trim() });
          }}
        >
          <div className="space-y-1.5">
            <Label>Hand off to</Label>
            <Select value={to} onValueChange={(v) => setTo(v ?? "")}>
              <SelectTrigger className="w-full" data-testid="handoff-recipient-select">
                <SelectValue>{(v) => people.find((p) => p.user_id === v)?.display_name ?? (team.isLoading ? "Loading teammates…" : "Choose a teammate")}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {people.map((p) => (
                  <SelectItem key={p.user_id} value={p.user_id} data-testid={`handoff-recipient-${p.user_id}`}>{p.display_name} · {p.role}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            {team.data && people.length === 0 && <p className="text-[11px] text-amber-300" data-testid="handoff-no-recipients">No teammate with an engineer, admin or owner role.</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="handoff-note">Handoff note</Label>
            <Textarea id="handoff-note" value={note} onChange={(e) => setNote(e.target.value)} rows={4} maxLength={2000}
              placeholder="What you tried, what you ruled out, where to look next" data-testid="handoff-note-input" />
          </div>
          <DialogFooter>
            <Button type="submit" disabled={send.isPending || !to || note.trim().length < 3} data-testid="handoff-submit-btn">
              {send.isPending ? "Handing off…" : "Hand off"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
