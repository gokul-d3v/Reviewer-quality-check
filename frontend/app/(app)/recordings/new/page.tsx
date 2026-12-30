"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Link2, Upload, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { api, uploadForm } from "@/lib/api";
import { Button, Card, Input, Label, PageHeader } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { cn } from "@/lib/utils";
import type { Reviewer } from "@/types";

export default function NewRecording() {
  const router = useRouter();
  const reviewers = useApi<Reviewer[]>("/api/reviewers?status=active");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState<"link" | "upload">("link");
  const [busy, setBusy] = useState(false);
  const [pct, setPct] = useState<number | null>(null);
  const [fallback, setFallback] = useState<string | null>(null);
  const [code, setCode] = useState<string | null>(null); // keeps the same interview when falling back to upload

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === "link") {
        const r = await api("/api/recordings/import-link", { method: "POST", json: { reviewer_name: name.trim(), url } });
        if (r.needs_upload) { setFallback(r.status_message); setCode(r.interview_code); setMode("upload"); toast.warning("Automatic retrieval unavailable. Please upload the video."); }
        else { toast.success("Submitted for processing"); router.push(`/recordings/${r.id}`); }
      } else {
        if (!file) throw new Error("Choose a video file");
        const fd = new FormData();
        fd.append("reviewer_name", name.trim());
        if (code) fd.append("interview_code", code);
        fd.append("file", file);
        const r = await uploadForm("/api/recordings/upload", fd, setPct);
        toast.success("Uploaded. Analysis started");
        router.push(`/recordings/${r.id}`);
      }
    } catch (err: any) { toast.error(err.message); } finally { setBusy(false); setPct(null); }
  }

  return (
    <>
      <PageHeader title="Submit recording" subtitle="Videos are processed temporarily and deleted. Only the transcript and evaluation are saved." />
      <Card className="max-w-2xl p-6">
        {fallback && (
          <div className="mb-5 flex gap-3 rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" /><p>{fallback}</p>
          </div>)}
        <form onSubmit={submit} className="grid gap-4">
          <div><Label>Reviewer name</Label>
            <Input required list="reviewer-names" value={name} onChange={(e) => setName(e.target.value)} placeholder="Type or pick the interviewer's name" />
            <datalist id="reviewer-names">{reviewers.data?.map((r) => <option key={r.id} value={r.full_name} />)}</datalist>
            <p className="mt-1 text-xs text-muted-foreground">A new name creates a reviewer automatically. You can complete their details later.</p></div>

          <div className="flex gap-2 rounded-xl bg-muted p-1">
            {([["link", "Recording link", Link2], ["upload", "Upload video", Upload]] as const).map(([m, label, Icon]) => (
              <button type="button" key={m} onClick={() => setMode(m)}
                className={cn("flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium", mode === m ? "bg-card shadow-card" : "text-muted-foreground")}>
                <Icon className="h-4 w-4" />{label}</button>))}
          </div>
          {mode === "link" ? (
            <div><Label hint="connect.brototype.com">Brototype Connect URL</Label>
              <Input required type="url" placeholder="https://connect.brototype.com/v1/share/.../play" value={url} onChange={(e) => setUrl(e.target.value)} />
              <p className="mt-1 text-xs text-muted-foreground">Protected links cannot be fetched automatically; you will be asked to upload the file.</p></div>
          ) : (
            <div><Label hint="MP4, MOV, WEBM, MKV, AVI, M4V">Video file</Label>
              <input type="file" required accept=".mp4,.mov,.webm,.mkv,.avi,.m4v,video/*" onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="block w-full rounded-xl border bg-card p-2 text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-muted file:px-3 file:py-1.5 file:text-sm" />
              {pct !== null && <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted"><div className="h-full bg-primary transition-all" style={{ width: `${pct}%` }} /></div>}</div>)}
          <Button type="submit" loading={busy}>{mode === "link" ? "Submit for processing" : pct !== null ? `Uploading ${pct}%` : "Upload and analyse"}</Button>
        </form>
      </Card>
    </>
  );
}
