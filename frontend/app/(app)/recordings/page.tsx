"use client";
import Link from "next/link";
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, PageHeader, Select, Spinner, StatusBadge, Table, Button } from "@/components/ui";
import { useUser } from "@/components/shell";
import { useApi } from "@/hooks/useApi";
import { ACTIVE_STATUSES, STATUS_LABEL } from "@/lib/utils";
import type { RecordingRow } from "@/types";

export default function Recordings() {
  const user = useUser();
  const [status, setStatus] = useState("");
  const { data, error, loading, reload } = useApi<RecordingRow[]>(`/api/recordings${status ? `?status=${status}` : ""}`,
    { poll: (d) => d.some((r) => ACTIVE_STATUSES.includes(r.status)) });
  const isAdmin = user.role === "admin";
  async function remove(r: RecordingRow) {
    if (!confirm(`Delete recording ${r.interview_code || r.id} and its transcript/scores?`)) return;
    try { await api(`/api/recordings/${r.id}`, { method: "DELETE" }); toast.success("Recording deleted"); reload(); }
    catch (err: any) { toast.error(err.message); }
  }
  return (
    <>
      <PageHeader title="Recordings" subtitle="Submitted interview recordings and their processing status."
        action={user.role === "admin" && <Link href="/recordings/new"><Button><Plus className="h-4 w-4" />Submit recording</Button></Link>} />
      <Card>
        <div className="border-b p-4">
          <Select className="w-56" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        </div>
        {loading ? <Spinner /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.length ?
          <EmptyState title="No recordings yet" hint="Submit a recording link or upload a video to start the analysis." /> :
          <Table head={["Interview", "Reviewer", "Role", "Source", "Status", "Score", "Submitted", ""]}>
            {data.map((r) => (
              <tr key={r.id}>
                <td><Link className="font-medium text-primary hover:underline" href={`/recordings/${r.id}`}>{r.interview_code}</Link></td>
                <td>{r.reviewer_name}</td><td>{r.job_role}</td><td className="capitalize">{r.source}</td>
                <td><StatusBadge status={r.status} /></td><td>{r.score ?? "-"}</td>
                <td className="text-muted-foreground">{new Date(r.created_at).toLocaleString()}</td>
                <td className="text-right">{isAdmin && <Button variant="ghost" className="text-danger" onClick={() => remove(r)} aria-label="Delete recording"><Trash2 className="h-4 w-4" /></Button>}</td>
              </tr>))}
          </Table>}
      </Card>
    </>
  );
}
