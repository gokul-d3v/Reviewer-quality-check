"use client";
import Link from "next/link";
import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useUser } from "@/components/shell";
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, Modal, PageHeader, Select, Spinner, Table } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import type { Reviewer } from "@/types";

const blank = { reviewer_code: "", full_name: "", email: "", department: "", designation: "", status: "active" };

export default function Reviewers() {
  const user = useUser();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const qs = new URLSearchParams({ ...(q && { q }), ...(status && { status }) }).toString();
  const { data, error, loading, reload } = useApi<Reviewer[]>(`/api/reviewers?${qs}`);
  const [edit, setEdit] = useState<(typeof blank & { id?: number }) | null>(null);
  const [busy, setBusy] = useState(false);
  const isAdmin = user.role === "admin";

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!edit) return;
    setBusy(true);
    try {
      const { id, ...body } = edit;
      await api(id ? `/api/reviewers/${id}` : "/api/reviewers", { method: id ? "PUT" : "POST", json: body });
      toast.success(id ? "Reviewer updated" : "Reviewer added");
      setEdit(null);
      reload();
    } catch (err: any) { toast.error(err.message); } finally { setBusy(false); }
  }
  async function deactivate(r: Reviewer) {
    if (!confirm(`Deactivate ${r.full_name}? Their interview history is kept.`)) return;
    try { await api(`/api/reviewers/${r.id}`, { method: "DELETE" }); toast.success("Reviewer deactivated"); reload(); }
    catch (err: any) { toast.error(err.message); }
  }
  const set = (k: string) => (e: React.ChangeEvent<any>) => setEdit({ ...edit!, [k]: e.target.value });

  return (
    <>
      <PageHeader title="Reviewers" subtitle="Interviewers whose interviewing practice is evaluated."
        action={isAdmin && <Button onClick={() => setEdit({ ...blank })}><Plus className="h-4 w-4" />Add reviewer</Button>} />
      <Card>
        <div className="flex flex-wrap gap-3 border-b p-4">
          <div className="relative min-w-60 flex-1"><Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input className="pl-9" placeholder="Search name, email or ID" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <Select className="w-40" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option></Select>
        </div>
        {loading ? <Spinner /> : error ? <ErrorState message={error} onRetry={reload} /> : !data?.length ?
          <EmptyState title="No reviewers found" hint={isAdmin ? "Add your first reviewer to begin." : undefined} /> :
          <Table head={["ID", "Name", "Email", "Department", "Designation", "Status", ""]}>
            {data.map((r) => (
              <tr key={r.id}>
                <td className="font-mono text-xs">{r.reviewer_code}</td>
                <td><Link className="font-medium text-primary hover:underline" href={`/reviewers/${r.id}`}>{r.full_name}</Link></td>
                <td>{r.email}</td><td>{r.department}</td><td>{r.designation}</td>
                <td><Badge kind={r.status === "active" ? "completed" : "neutral"}>{r.status}</Badge></td>
                <td className="space-x-1 text-right">{isAdmin && <>
                  <Button variant="ghost" onClick={() => setEdit({ ...r })}>Edit</Button>
                  {r.status === "active" && <Button variant="ghost" onClick={() => deactivate(r)}>Deactivate</Button>}</>}
                </td>
              </tr>))}
          </Table>}
      </Card>
      {edit && (
        <Modal title={edit.id ? "Edit reviewer" : "Add reviewer"} onClose={() => setEdit(null)}>
          <form onSubmit={save} className="grid gap-3">
            <div><Label>Reviewer ID</Label><Input required value={edit.reviewer_code} onChange={set("reviewer_code")} /></div>
            <div><Label>Full name</Label><Input required value={edit.full_name} onChange={set("full_name")} /></div>
            <div><Label>Email</Label><Input type="email" required value={edit.email} onChange={set("email")} /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Department</Label><Input value={edit.department} onChange={set("department")} /></div>
              <div><Label>Designation</Label><Input value={edit.designation} onChange={set("designation")} /></div>
            </div>
            <div><Label>Status</Label><Select value={edit.status} onChange={set("status")}><option value="active">Active</option><option value="inactive">Inactive</option></Select></div>
            <Button type="submit" loading={busy}>Save</Button>
          </form>
        </Modal>)}
    </>
  );
}
