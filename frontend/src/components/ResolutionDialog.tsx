import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { apiPost } from "@/lib/api";
import { errMsg } from "@/lib/format";
import type { ResolutionCreate, ResolutionResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useCan } from "@/lib/workspace";

const OUTCOMES: { v: ResolutionCreate["outcome"]; label: string; hint: string }[] = [
  { v: "verified_success", label: "Verified — it fixed the incident", hint: "Retained in Hindsight as confirmed knowledge" },
  { v: "failed", label: "Tried — it did not work", hint: "Retained in Hindsight as a failed attempt" },
  { v: "approved", label: "Approved for testing", hint: "Recorded only; not yet retained" },
];

export default function ResolutionDialog({ incidentId, suggested, investigationId, triggerLabel = "Record resolution outcome" }: {
  incidentId: string; suggested?: string; investigationId?: string | null; triggerLabel?: string;
}) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const { can, ready } = useCan();
  const [form, setForm] = useState<ResolutionCreate>({ action: suggested ?? "", outcome: "verified_success", root_cause: "", notes: "", investigation_id: investigationId ?? null });
  const m = useMutation({
    mutationFn: (b: ResolutionCreate) => apiPost<ResolutionResponse>(`/incidents/${incidentId}/resolutions`, b),
    onSuccess: (r) => {
      if (r.retain_error) toast.error(`Saved, but Hindsight retain failed: ${r.retain_error}`);
      else if (r.resolution.retained) toast.success("Outcome retained in Hindsight memory");
      else toast.success("Resolution recorded");
      qc.invalidateQueries({ queryKey: ["incident", incidentId] });
      qc.invalidateQueries({ queryKey: ["incidents"] });
      qc.invalidateQueries({ queryKey: ["demo-state"] });
      qc.invalidateQueries({ queryKey: ["memory-events"] });
      setOpen(false);
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const needsCause = form.outcome === "verified_success";
  if (ready && !can("resolution:record"))
    return <p className="text-[11px] text-muted-foreground" data-testid="resolution-viewer-note">Viewers cannot record resolution outcomes.</p>;
  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) setForm((f) => ({ ...f, action: f.action || suggested || "", investigation_id: investigationId ?? null })); }}>
      <DialogTrigger render={<Button className="bg-emerald-600 hover:bg-emerald-500 text-white" data-testid="confirm-resolution-modal-btn" />}>
        {triggerLabel}
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Record resolution outcome</DialogTitle>
          <DialogDescription>Only verified outcomes become confirmed knowledge. Failed attempts are remembered too, so they are not repeated.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="grid gap-2">
            {OUTCOMES.map((o) => (
              <button key={o.v} type="button" onClick={() => setForm((f) => ({ ...f, outcome: o.v }))} data-testid={`resolution-outcome-${o.v}`}
                className={cn("text-left rounded-md border p-2.5 transition-colors", form.outcome === o.v ? "border-violet-500/60 bg-violet-500/10" : "border-border hover:border-slate-600")}>
                <p className="text-sm">{o.label}</p>
                <p className="text-[11px] text-muted-foreground">{o.hint}</p>
              </button>
            ))}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="res-action">Action taken</Label>
            <Textarea id="res-action" rows={3} value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })} data-testid="resolution-action-input" />
          </div>
          {needsCause && (
            <div className="space-y-1.5">
              <Label htmlFor="res-cause">Verified root cause</Label>
              <Textarea id="res-cause" rows={2} value={form.root_cause} onChange={(e) => setForm({ ...form, root_cause: e.target.value })} data-testid="resolution-root-cause-input" />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="res-notes">Lessons learned / notes</Label>
            <Textarea id="res-notes" rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} data-testid="resolution-notes-input" />
          </div>
        </div>
        <DialogFooter>
          <Button disabled={m.isPending || form.action.trim().length < 3 || (needsCause && form.root_cause.trim().length < 3)} onClick={() => m.mutate(form)} data-testid="confirm-resolution-save-btn">
            {m.isPending ? "Saving & retaining…" : "Save outcome"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
