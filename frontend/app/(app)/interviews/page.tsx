"use client";
import Link from "next/link";
import { useState } from "react";
import { Search, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useUser } from "@/components/shell";
import { Button, Card, EmptyState, ErrorState, Input, Modal, Label, PageHeader, Select, Spinner, StatusBadge, Table, Textarea } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import type { Interview } from "@/types";

export default function Interviews() {
  const user = useUser();
  const [q, setQ] = useState("");
  const [archived, setArchived] = useState(false);
  const qs = new URLSearchParams({ ...(q && { q }), archived: String(archived) }).toString();
  const { data, error, loading, reload } = useApi<Interview[]>(`/api/interviews?${qs}`);
  const [edit, setEdit] = useState<Interview | null>(null);
  const [busy, setBusy] = useState(false);
  const isAdmin = user.role === "admin";

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!edit) return;
    setBusy(true);
    try {
      const { candidate_ref, job_role, interview_date, language, notes, recording_url } = edit;
      await api(`/api/interviews/${edit.id}`, { method: "PUT", json: { candidate_ref, job_role, interview_date, language, notes, recording_url } });
      toast.success("Interview updated"); setEdit(null); reload();
    } catch (err: any) { toast.error(err.message); } finally { setBusy(false); }
  }
  async function toggleArchive(i: Interview) {
    try { await api(`/api/interviews/${i.id}`, { method: "PUT", json: { archived: !i.archived } }); toast.success(i.archived ? "Restored" : "Archived"); reload(); }
    catch (err: any) { toast.error(err.message); }
  }
  async function remove(i: Interview) {
    if (!confirm(`Delete interview ${i.interview_code} and all its recording/evaluation data?`)) return;
    try { await api(`/api/interviews/${i.id}`, { method: "DELETE" }); toast.success("Interview deleted"); reload(); }
    catch (err: any) { toast.error(err.message); }
  }
  const set = (k: string) => (e: React.ChangeEvent<any>) => setEdit({ ...edit!, [k]: e.target.value || null } as Interview);

  return (
    <>
      <PageHeader title="Interviews" subtitle="Interview records are created when a recording is submitted."
        action={isAdmin && <Link href="/recordings/new"><Button>Submit recording</Button></Link>} />
      <Card>
        <div className="flex flex-wrap gap-3 border-b p-4">
          <div className="relative min-w-60 flex-1"><Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input className="pl-9" placeholder="Search interview ID, candidate, role" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <Select className="w-40" value={String(archived)} onChange={(e) => setArchived(e.target.value === "true")}>
            <option value="false">Active</option><option value="true">Archived</option></Select>
        </div>
        {loading ? <Spinner /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.length ?
          <EmptyState title="No interviews yet" hint="Submit a recording to create the first interview." /> :
          <Table head={["Interview ID", "Reviewer", "Candidate", "Role", "Date", "Language", "Status", "Score", ""]}>
            {data.map((i) => (
              <tr key={i.id}>
                <td className="font-mono text-xs">{i.recording ? <Link className="text-primary hover:underline" href={`/recordings/${i.recording.id}`}>{i.interview_code}</Link> : i.interview_code}</td>
                <td>{i.reviewer_name}</td><td>{i.candidate_ref}</td><td>{i.job_role}</td><td>{i.interview_date || "-"}</td>
                <td className="capitalize">{i.language}</td>
                <td>{i.recording ? <StatusBadge status={i.recording.status} /> : "-"}</td><td>{i.score ?? "-"}</td>
                <td className="text-right">
                  {isAdmin && (
                    <div className="flex items-center justify-end gap-1 whitespace-nowrap">
                      <Button variant="ghost" onClick={() => setEdit(i)}>Edit</Button>
                      <Button variant="ghost" onClick={() => toggleArchive(i)}>{i.archived ? "Restore" : "Archive"}</Button>
                      <Button variant="ghost" className="text-danger" onClick={() => remove(i)} title="Delete interview">
                        <Trash2 className="h-4 w-4" />Delete
                      </Button>
                    </div>
                  )}
                </td>
              </tr>))}
          </Table>}
      </Card>
      {edit && (
        <Modal title={`Edit ${edit.interview_code}`} onClose={() => setEdit(null)}>
          <form onSubmit={save} className="grid gap-3">
            <div><Label>Candidate reference</Label><Input required value={edit.candidate_ref} onChange={set("candidate_ref")} /></div>
            <div><Label>Job role</Label><Input required value={edit.job_role} onChange={set("job_role")} /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Interview date</Label><Input type="date" value={edit.interview_date || ""} onChange={set("interview_date")} /></div>
              <div><Label>Language</Label><Select value={edit.language} onChange={set("language")}><option value="english">English</option><option value="malayalam">Malayalam</option><option value="auto">Auto-detect</option></Select></div>
            </div>
            <div><Label>Notes</Label><Textarea rows={3} value={edit.notes} onChange={set("notes")} /></div>
            <Button type="submit" loading={busy}>Save</Button>
          </form>
        </Modal>)}
    </>
  );
}
