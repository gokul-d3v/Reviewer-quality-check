"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Bar, BarChart } from "recharts";
import { Badge, Card, CardHeader, EmptyState, ErrorState, PageHeader, Spinner, StatusBadge, Table } from "@/components/ui";
import { useApi } from "@/hooks/useApi";

export default function ReviewerProfile() {
  const { id } = useParams<{ id: string }>();
  const { data: p, error, loading, reload } = useApi<any>(`/api/analytics/reviewers/${id}`);
  if (loading) return <Spinner />;
  if (error || !p) return <ErrorState message={error || "Not found"} onRetry={reload} />;
  const stat = (l: string, v: any) => (
    <Card className="p-4"><p className="text-xs text-muted-foreground">{l}</p><p className="mt-1 text-2xl font-semibold">{v ?? "-"}</p></Card>);
  return (
    <>
      <PageHeader title={p.full_name} subtitle={`${p.reviewer_code} · ${p.department || "No department"}`} />
      {!p.sample_sufficient && (
        <div className="mb-4 rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm">
          Only {p.evaluated} evaluated interview(s). At least {p.min_sample} are needed before these figures are comparable with other reviewers.
        </div>)}
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stat("Total interviews", p.total_interviews)}{stat("Average score", p.average_score)}
        {stat("Highest score", p.highest_score)}{stat("Lowest score", p.lowest_score)}
      </div>
      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Performance trend" /><div className="h-64 p-4">
          {p.trend.length ? <ResponsiveContainer><LineChart data={p.trend}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" fontSize={12} /><YAxis domain={[0, 100]} fontSize={12} /><Tooltip /><Line dataKey="score" stroke="#3b5bdb" strokeWidth={2} /></LineChart></ResponsiveContainer> : <EmptyState title="No evaluated interviews yet" />}
        </div></Card>
        <Card><CardHeader title="Category averages (% of max)" /><div className="h-64 p-4">
          {p.category_averages.length ? <ResponsiveContainer><BarChart data={p.category_averages} layout="vertical"><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" domain={[0, 100]} fontSize={12} /><YAxis type="category" dataKey="name" width={160} fontSize={11} /><Tooltip /><Bar dataKey="avg_percent" fill="#2f9e77" radius={[0, 6, 6, 0]} /></BarChart></ResponsiveContainer> : <EmptyState title="No category data yet" />}
        </div></Card>
      </div>
      {!!p.improvement_areas.length && (
        <Card className="mb-6 p-4"><p className="mb-2 text-sm font-semibold">Improvement areas</p>
          <div className="flex flex-wrap gap-2">{p.improvement_areas.map((a: string) => <Badge key={a} kind="needs_human_review">{a}</Badge>)}</div></Card>)}
      <Card><CardHeader title="Interview history" />
        {!p.history.length ? <EmptyState title="No interviews yet" /> :
          <Table head={["Interview", "Role", "Candidate", "Date", "Status", "Score"]}>
            {p.history.map((h: any) => (
              <tr key={h.interview_id}>
                <td>{h.recording_id ? <Link className="text-primary hover:underline" href={`/recordings/${h.recording_id}`}>{h.interview_code}</Link> : h.interview_code}</td>
                <td>{h.job_role}</td><td>{h.candidate_ref}</td><td>{h.date}</td>
                <td>{h.status ? <StatusBadge status={h.status} /> : "-"}</td><td>{h.score ?? "-"}</td>
              </tr>))}
          </Table>}
      </Card>
    </>
  );
}
