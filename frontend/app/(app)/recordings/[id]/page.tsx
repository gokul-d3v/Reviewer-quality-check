"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, EyeOff, ShieldAlert, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { useRouter } from "next/navigation";
import { api, download } from "@/lib/api";
import { useUser } from "@/components/shell";
import { Badge, Button, Card, CardHeader, ErrorState, Input, Select, Spinner, StatusBadge, Textarea } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { ACTIVE_STATUSES, cn, fmtTs, PIPELINE_STEPS, STATUS_LABEL } from "@/lib/utils";
import type { Category, RecordingDetail, Speaker } from "@/types";

function Tracker({ status }: { status: string }) {
  const idx = PIPELINE_STEPS.indexOf(status);
  const terminal = ["failed", "needs_upload", "needs_human_review"].includes(status);
  return (
    <div className="flex flex-wrap gap-2">
      {PIPELINE_STEPS.map((s, i) => (
        <span key={s} className={cn("rounded-full px-3 py-1 text-xs font-medium",
          s === status ? "bg-primary text-primary-foreground" : !terminal && i < idx ? "bg-success/15 text-success" : "bg-muted text-muted-foreground")}>
          {STATUS_LABEL[s]}</span>))}
      {terminal && <StatusBadge status={status} />}
    </div>
  );
}

function SpeakerConfirm({ rec, reload }: { rec: RecordingDetail; reload: () => void }) {
  const [map, setMap] = useState<Record<string, string>>(() => {
    const init = Object.fromEntries(rec.speakers.map((s) => [s.label, s.suggested_role && s.suggested_role !== "unknown" ? s.suggested_role : "candidate"]));
    if (!Object.values(init).includes("reviewer") && rec.speakers.length > 0) init[rec.speakers[0].label] = "reviewer";
    return init;
  });
  const [busy, setBusy] = useState(false);
  const preview = (label: string) => rec.segments.filter((s) => s.speaker === label).slice(0, 3);
  async function confirm() {
    setBusy(true);
    try { await api(`/api/recordings/${rec.id}/identify-speakers`, { method: "POST", json: { mapping: map } }); toast.success("Speakers confirmed. Evaluation started"); reload(); }
    catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  }
  return (
    <Card className="mb-6 border-warning/50">
      <CardHeader title="Confirm speakers before evaluation" />
      <div className="space-y-4 p-5">
        <p className="text-sm text-muted-foreground">The AI could not identify the roles with enough certainty. Choose who is the reviewer (interviewer) and who is the candidate.</p>
        {rec.speakers.map((s: Speaker) => (
          <div key={s.label} className="rounded-xl border p-3">
            <div className="mb-2 flex items-center justify-between gap-3">
              <div><p className="font-medium">{s.label}</p>
                <p className="text-xs text-muted-foreground">AI guess: {s.suggested_role} ({Math.round((s.confidence || 0) * 100)}%){s.reason ? ` · ${s.reason}` : ""}</p></div>
              <Select className="w-40" value={map[s.label]} onChange={(e) => setMap({ ...map, [s.label]: e.target.value })}>
                <option value="reviewer">Reviewer</option><option value="candidate">Candidate</option><option value="other">Other</option></Select>
            </div>
            {preview(s.label).map((seg, i) => <p key={i} className="truncate text-xs text-muted-foreground">[{fmtTs(seg.start)}] {seg.text}</p>)}
          </div>))}
        <Button onClick={confirm} loading={busy}>Confirm and evaluate</Button>
      </div>
    </Card>
  );
}

function CategoryCard({ c, jump }: { c: Category; jump: (t: number) => void }) {
  const eff = c.human_score ?? c.score;
  return (
    <div className="rounded-xl border p-4">
      <div className="flex items-start justify-between gap-3">
        <div><p className="font-medium">{c.name}</p>
          <p className="text-xs text-muted-foreground">Confidence: {c.confidence}{c.human_score !== null && " · human override"}</p></div>
        <div className="text-right">
          {eff === null ? <Badge kind="needs_human_review">Not Assessable</Badge> :
            <p className="text-lg font-semibold">{((eff / 5) * c.max_score).toFixed(1)}<span className="text-sm font-normal text-muted-foreground"> / {c.max_score}</span></p>}
          {eff !== null && <p className="text-xs text-muted-foreground">{eff}/5</p>}
        </div>
      </div>
      {eff !== null && <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full bg-primary" style={{ width: `${(eff / 5) * 100}%` }} /></div>}
      <p className="mt-3 text-sm">{c.explanation}</p>
      {c.override_reason && <p className="mt-1 text-xs text-muted-foreground">Override reason: {c.override_reason}</p>}
      {!!c.evidence.length && <div className="mt-3 space-y-1.5">
        {c.evidence.map((e, i) => (
          <button key={i} onClick={() => jump(e.timestamp_sec)} className="block w-full rounded-lg bg-muted/60 px-3 py-2 text-left text-xs hover:bg-muted">
            <span className="mr-2 font-mono font-semibold text-primary">{fmtTs(e.timestamp_sec)}</span>“{e.quote}”<span className="block text-muted-foreground">{e.note}</span></button>))}
      </div>}
      {(!!c.strengths.length || !!c.improvements.length) && (
        <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
          {!!c.strengths.length && <div><p className="font-medium text-success">Strengths</p><ul className="list-disc pl-4">{c.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul></div>}
          {!!c.improvements.length && <div><p className="font-medium text-warning">Improve</p><ul className="list-disc pl-4">{c.improvements.map((s, i) => <li key={i}>{s}</li>)}</ul></div>}
        </div>)}
    </div>
  );
}

function HumanReview({ rec, reload }: { rec: RecordingDetail; reload: () => void }) {
  const ev = rec.evaluation!;
  const [ov, setOv] = useState<Record<string, { score: string; reason: string }>>(
    Object.fromEntries(ev.categories.map((c) => [c.key, { score: c.human_score?.toString() ?? "", reason: c.override_reason ?? "" }])));
  const [notes, setNotes] = useState(ev.human_notes);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      const overrides = ev.categories.map((c) => ({ key: c.key, human_score: ov[c.key].score === "" ? null : Number(ov[c.key].score), override_reason: ov[c.key].reason }));
      await api(`/api/recordings/${rec.id}/review`, { method: "PUT", json: { overrides, human_notes: notes, mark_reviewed: true } });
      toast.success("Review saved"); reload();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  }
  return (
    <Card className="mt-6">
      <CardHeader title="Human review and correction" />
      <div className="space-y-3 p-5">
        <p className="text-xs text-muted-foreground">Optionally override a category score (0-5). A reason is required. The AI score is always kept for audit.</p>
        {ev.categories.map((c) => (
          <div key={c.key} className="grid items-center gap-2 sm:grid-cols-[1fr_90px_1.4fr]">
            <span className="text-sm">{c.name} <span className="text-xs text-muted-foreground">(AI: {c.score ?? "N/A"})</span></span>
            <Input type="number" min={0} max={5} step={0.5} placeholder="-" value={ov[c.key].score} onChange={(e) => setOv({ ...ov, [c.key]: { ...ov[c.key], score: e.target.value } })} />
            <Input placeholder="Reason for override" value={ov[c.key].reason} onChange={(e) => setOv({ ...ov, [c.key]: { ...ov[c.key], reason: e.target.value } })} />
          </div>))}
        <Textarea rows={3} placeholder="Management notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
        <Button onClick={save} loading={busy}><CheckCircle2 className="h-4 w-4" />Save and mark reviewed</Button>
      </div>
    </Card>
  );
}

export default function RecordingPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const user = useUser();
  const { data: rec, error, loading, reload } = useApi<RecordingDetail>(`/api/recordings/${id}`, { poll: (d) => ACTIVE_STATUSES.includes(d.status) });
  const [hl, setHl] = useState<number | null>(null);
  const refs = useRef<Record<number, HTMLDivElement | null>>({});

  if (loading) return <Spinner />;
  if (error || !rec) return <ErrorState message={error || "Not found"} onRetry={reload} />;
  const roleOf = (label: string) => rec.speakers.find((s) => s.label === label && s.confirmed)?.role;
  const nameOf = (label: string) => ({ reviewer: "Reviewer", candidate: "Candidate", other: "Other" } as any)[roleOf(label) || ""] || label;
  const jump = (t: number) => {
    const seg = [...rec.segments].reverse().find((s) => s.start <= t + 1) || rec.segments[0];
    if (!seg) return;
    setHl(seg.start);
    refs.current[seg.start]?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const ev = rec.evaluation;
  const canManage = user.role === "admin" || user.role === "management";
  const needsSpeakers = rec.status === "needs_human_review" && !ev && rec.speakers.length > 0;
  const base = `/api/reports/${rec.id}`;
  async function remove() {
    if (!confirm("Delete the transcript, scores and evidence for this recording?")) return;
    try { await api(`/api/recordings/${rec!.id}`, { method: "DELETE" }); toast.success("Data deleted"); router.push("/recordings"); }
    catch (e: any) { toast.error(e.message); }
  }

  return (
    <>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{rec.interview?.interview_code}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{rec.reviewer_name} · {rec.job_role} · Candidate {rec.interview?.candidate_ref}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {ev && <>
            <Button variant="outline" onClick={() => download(`${base}/pdf`, `report-${rec.interview_code}.pdf`).catch((e) => toast.error(e.message))}><Download className="h-4 w-4" />PDF</Button>
            <Button variant="outline" onClick={() => download(`${base}/excel`, `report-${rec.interview_code}.xlsx`).catch((e) => toast.error(e.message))}><Download className="h-4 w-4" />Excel</Button></>}
          {user.role === "admin" && <Button variant="ghost" onClick={remove}><Trash2 className="h-4 w-4" />Delete data</Button>}
        </div>
      </div>
      <Card className="mb-6 p-4"><Tracker status={rec.status} />
        {rec.status_message && <p className={cn("mt-3 text-sm", rec.status === "failed" ? "text-danger" : "text-muted-foreground")}>{rec.status_message}</p>}
        {ACTIVE_STATUSES.includes(rec.status) && <p className="mt-2 text-xs text-muted-foreground">Processing in the background. This page refreshes automatically.</p>}
        {["failed", "needs_upload"].includes(rec.status) && user.role === "admin" && (
          <div className="mt-3 flex flex-wrap gap-3">
            {rec.status === "failed" && rec.segments.length > 0 && rec.speakers.some((s) => s.confirmed && s.role === "reviewer") && (
              <Button variant="outline" onClick={() => api(`/api/recordings/${rec.id}/evaluate`, { method: "POST" }).then(() => { toast.success("Evaluation restarted"); reload(); }).catch((e) => toast.error(e.message))}>Retry evaluation</Button>
            )}
            <Link href="/recordings/new" className="inline-flex items-center text-sm text-primary hover:underline">Upload the video again</Link>
          </div>
        )}
      </Card>

      {needsSpeakers && user.role === "admin" && <SpeakerConfirm rec={rec} reload={reload} />}

      {ev && (
        <div className="grid gap-6 xl:grid-cols-2">
          <div className="space-y-6">
            <Card className="p-5">
              <div className="flex flex-wrap items-center gap-6">
                <div><p className="text-xs text-muted-foreground">Overall score</p>
                  <p className="text-5xl font-semibold">{ev.final_normalized_score ?? "-"}<span className="text-lg font-normal text-muted-foreground"> / 100</span></p></div>
                <div className="space-y-1 text-xs text-muted-foreground">
                  <p>Rubric coverage: {Math.round(ev.coverage * 100)}%{ev.coverage < 1 && " (normalized over assessable categories)"}</p>
                  {ev.ai_normalized_score !== ev.final_normalized_score && <p>AI score: {ev.ai_normalized_score}</p>}
                  <p>Model: {ev.model}</p></div>
                <div className="ml-auto">{ev.review_status === "reviewed" ? <Badge kind="completed">Human reviewed</Badge> : ev.needs_human_review ? <Badge kind="needs_human_review">Needs human review</Badge> : <Badge>AI only</Badge>}</div>
              </div>
              {ev.needs_human_review && ev.review_status !== "reviewed" && (
                <div className="mt-4 flex gap-2 rounded-xl bg-warning/10 p-3 text-xs"><ShieldAlert className="h-4 w-4 shrink-0 text-warning" /><ul className="list-disc pl-3">{ev.review_reasons.map((r, i) => <li key={i}>{r}</li>)}</ul></div>)}
              <p className="mt-4 text-sm">{ev.summary}</p>
              <div className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
                <div><p className="mb-1 font-medium text-success">Strengths</p><ul className="list-disc pl-4">{ev.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul></div>
                <div><p className="mb-1 font-medium text-warning">Improvement opportunities</p><ul className="list-disc pl-4">{ev.improvements.map((s, i) => <li key={i}>{s}</li>)}</ul></div>
              </div>
            </Card>
            <div className="space-y-3">{ev.categories.map((c) => <CategoryCard key={c.id} c={c} jump={jump} />)}</div>
          </div>
          <TranscriptPane rec={rec} nameOf={nameOf} roleOf={roleOf} hl={hl} refs={refs} />
        </div>)}

      {!ev && rec.segments.length > 0 && <TranscriptPane rec={rec} nameOf={nameOf} roleOf={roleOf} hl={hl} refs={refs} />}
      {ev && canManage && <HumanReview rec={rec} reload={reload} />}
    </>
  );
}

function TranscriptPane({ rec, nameOf, roleOf, hl, refs }: any) {
  return (
    <Card className="h-fit xl:sticky xl:top-6">
      <CardHeader title="Transcript" />
      <div className="flex items-center gap-2 border-b bg-muted/40 px-5 py-2 text-xs text-muted-foreground">
        <EyeOff className="h-3.5 w-3.5" />The video is deleted after analysis. Click an evidence timestamp to jump to that moment in the transcript.
      </div>
      <div className="max-h-[75vh] space-y-1 overflow-auto p-3">
        {rec.segments.map((s: any, i: number) => (
          <div key={i} ref={(el) => { refs.current[s.start] = el; }}
            className={cn("rounded-lg px-3 py-2 text-sm transition", hl === s.start && "bg-primary/10 ring-1 ring-primary/40")}>
            <span className="mr-2 font-mono text-xs text-primary">{fmtTs(s.start)}</span>
            <span className={cn("mr-1 text-xs font-semibold", roleOf(s.speaker) === "reviewer" ? "text-primary" : "text-muted-foreground")}>{nameOf(s.speaker)}:</span>
            {s.text}
          </div>))}
      </div>
    </Card>
  );
}
