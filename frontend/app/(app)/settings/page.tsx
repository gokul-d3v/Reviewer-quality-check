"use client";
import { Card, ErrorState, PageHeader, Spinner, Badge } from "@/components/ui";
import { useApi } from "@/hooks/useApi";

export default function SettingsPage() {
  const { data, error, loading, reload } = useApi<{ status: string; ai: string }>("/api/health");
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorState message={error || "Backend unreachable"} onRetry={reload} />;
  const ok = data.ai === "configured";
  return (
    <>
      <PageHeader title="Settings" subtitle="System configuration status." />
      <Card className="max-w-xl p-6 space-y-3">
        <div className="flex items-center justify-between"><span className="text-sm font-medium">Backend</span><Badge kind="completed">{data.status}</Badge></div>
        <div className="flex items-center justify-between"><span className="text-sm font-medium">AI provider</span><Badge kind={ok ? "completed" : "failed"}>{ok ? "Configured" : "Not configured"}</Badge></div>
        {!ok && <p className="text-sm text-muted-foreground">{data.ai}. Analysis cannot run until the key is set; the app will not fake results.</p>}
      </Card>
    </>
  );
}
