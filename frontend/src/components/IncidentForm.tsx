import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ENVIRONMENTS, SEVERITIES } from "@/lib/format";
import type { Environment, IncidentCreate, IncidentOut, Severity } from "@/lib/types";

function toLocalInput(iso: string | null): string {
  const d = iso ? new Date(iso) : new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export default function IncidentForm({
  initial, submitLabel, pending, onSubmit,
}: { initial?: IncidentOut; submitLabel: string; pending: boolean; onSubmit: (v: IncidentCreate) => void }) {
  const [v, setV] = useState<IncidentCreate>({
    title: initial?.title ?? "",
    description: initial?.description ?? "",
    error_message: initial?.error_message ?? "",
    logs: initial?.logs ?? "",
    service: initial?.service ?? "",
    environment: initial?.environment ?? "production",
    severity: initial?.severity ?? "high",
    occurred_at: initial?.occurred_at ?? null,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = <K extends keyof IncidentCreate>(k: K, val: IncidentCreate[K]) => setV((p) => ({ ...p, [k]: val }));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const er: Record<string, string> = {};
    if (v.title.trim().length < 3) er.title = "Title needs at least 3 characters";
    if (!v.description.trim()) er.description = "Describe what is happening";
    if (!v.service.trim()) er.service = "Affected service is required";
    setErrors(er);
    if (Object.keys(er).length) return;
    onSubmit({ ...v, title: v.title.trim(), service: v.service.trim() });
  };

  return (
    <form onSubmit={submit} className="space-y-5" data-testid="incident-form">
      <div className="space-y-1.5">
        <Label htmlFor="title">Incident title</Label>
        <Input id="title" value={v.title} onChange={(e) => set("title", e.target.value)} placeholder="Checkout API returning 503s" data-testid="incident-title-input" />
        {errors.title && <p className="text-xs text-red-400" data-testid="incident-title-error">{errors.title}</p>}
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="space-y-1.5 lg:col-span-2">
          <Label htmlFor="service">Affected service</Label>
          <Input id="service" value={v.service} onChange={(e) => set("service", e.target.value)} placeholder="checkout-api" className="font-mono" data-testid="incident-service-input" />
          {errors.service && <p className="text-xs text-red-400">{errors.service}</p>}
        </div>
        <div className="space-y-1.5">
          <Label>Environment</Label>
          <Select value={v.environment} onValueChange={(x: string) => set("environment", x as Environment)}>
            <SelectTrigger className="w-full" data-testid="incident-environment-select"><SelectValue /></SelectTrigger>
            <SelectContent>{ENVIRONMENTS.map((e) => <SelectItem key={e} value={e} data-testid={`environment-option-${e}`}>{e}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label>Severity</Label>
          <Select value={v.severity} onValueChange={(x: string) => set("severity", x as Severity)}>
            <SelectTrigger className="w-full" data-testid="incident-severity-select"><SelectValue /></SelectTrigger>
            <SelectContent>{SEVERITIES.map((s) => <SelectItem key={s} value={s} data-testid={`severity-option-${s}`}>{s}</SelectItem>)}</SelectContent>
          </Select>
        </div>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="occurred">Incident timestamp</Label>
        <Input id="occurred" type="datetime-local" value={toLocalInput(v.occurred_at)} onChange={(e) => set("occurred_at", e.target.value ? new Date(e.target.value).toISOString() : null)} className="w-full sm:w-64 font-mono" data-testid="incident-occurred-input" />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="description">Description</Label>
        <Textarea id="description" rows={4} value={v.description} onChange={(e) => set("description", e.target.value)} placeholder="What users see, when it started, what changed…" data-testid="incident-description-input" />
        {errors.description && <p className="text-xs text-red-400">{errors.description}</p>}
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="error">Error message</Label>
        <Textarea id="error" rows={2} value={v.error_message} onChange={(e) => set("error_message", e.target.value)} className="font-mono text-xs" placeholder="TimeoutError: QueuePool limit…" data-testid="incident-error-input" />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="logs">Application logs</Label>
        <Textarea id="logs" rows={8} value={v.logs} onChange={(e) => set("logs", e.target.value)} className="font-mono text-xs bg-[#050810]" placeholder="Paste relevant log lines" data-testid="incident-logs-input" />
      </div>
      <Button type="submit" disabled={pending} className="bg-violet-600 hover:bg-violet-500" data-testid="incident-submit-button">
        {pending ? "Saving…" : submitLabel}
      </Button>
    </form>
  );
}
