"use client";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardHeader, EmptyState, ErrorState, PageHeader, Spinner } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { STATUS_LABEL } from "@/lib/utils";

const COLORS = ["#3b5bdb", "#2f9e77", "#e8a317", "#d6455d", "#7048e8", "#1098ad", "#868e96", "#f76707", "#5c7cfa", "#20c997"];

type Overview = {
  kpis: Record<string, number | null>;
  reviewer_performance: { reviewer: string; average_score: number; evaluated: number }[];
  monthly_trends: { month: string; interviews: number }[];
  category_performance: { category: string; avg_percent: number }[];
  score_distribution: { range: string; count: number }[];
  processing_status: { status: string; count: number }[];
  min_sample: number;
};

const KPI: [string, string][] = [
  ["total_interviews", "Total interviews"], ["total_reviewers", "Total reviewers"],
  ["interviews_processed", "Interviews processed"], ["pending_evaluations", "Pending evaluations"],
  ["average_score", "Average reviewer score"], ["requiring_human_review", "Requiring human review"],
];

function ChartCard({ title, empty, children }: { title: string; empty: boolean; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} />
      <div className="h-72 p-4">
        {empty ? <EmptyState title="No data yet" hint="Charts fill in once interviews are processed." /> :
          <ResponsiveContainer width="100%" height="100%">{children as any}</ResponsiveContainer>}
      </div>
    </Card>
  );
}

export default function Dashboard() {
  const { data, error, loading, reload } = useApi<Overview>("/api/analytics/overview");
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorState message={error || "Failed to load"} onRetry={reload} />;
  const scored = data.reviewer_performance.filter((r) => r.average_score != null);
  return (
    <>
      <PageHeader title="Management Dashboard" subtitle="Live figures from processed interviews. Only the interviewer is evaluated." />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        {KPI.map(([k, label]) => (
          <Card key={k} className="p-4">
            <p className="text-xs text-muted-foreground">{label}</p>
            <p className="mt-1 text-2xl font-semibold">{data.kpis[k] ?? "-"}</p>
          </Card>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Reviewer performance comparison" empty={!scored.length}>
          <BarChart data={scored}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="reviewer" fontSize={12} /><YAxis domain={[0, 100]} fontSize={12} /><Tooltip />
            <Bar dataKey="average_score" name="Avg score" fill="#3b5bdb" radius={[6, 6, 0, 0]} /></BarChart>
        </ChartCard>
        <ChartCard title="Monthly interview trends" empty={!data.monthly_trends.length}>
          <LineChart data={data.monthly_trends}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip />
            <Line type="monotone" dataKey="interviews" stroke="#3b5bdb" strokeWidth={2} /></LineChart>
        </ChartCard>
        <ChartCard title="Category-wise performance (% of max)" empty={!data.category_performance.length}>
          <BarChart data={data.category_performance} layout="vertical"><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" domain={[0, 100]} fontSize={12} /><YAxis type="category" dataKey="category" width={170} fontSize={11} /><Tooltip />
            <Bar dataKey="avg_percent" name="Avg %" fill="#2f9e77" radius={[0, 6, 6, 0]} /></BarChart>
        </ChartCard>
        <ChartCard title="Reviewer score distribution" empty={!data.score_distribution.some((d) => d.count)}>
          <BarChart data={data.score_distribution}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="range" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip />
            <Bar dataKey="count" name="Interviews" fill="#7048e8" radius={[6, 6, 0, 0]} /></BarChart>
        </ChartCard>
        <ChartCard title="Interview processing status" empty={!data.processing_status.length}>
          <PieChart><Pie data={data.processing_status.map((s) => ({ ...s, name: STATUS_LABEL[s.status] || s.status }))} dataKey="count" nameKey="name" innerRadius={50} outerRadius={90}>
            {data.processing_status.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip /><Legend /></PieChart>
        </ChartCard>
      </div>
      <p className="mt-4 text-xs text-muted-foreground">Reviewers need at least {data.min_sample} evaluated interviews before comparisons are treated as meaningful.</p>
    </>
  );
}
