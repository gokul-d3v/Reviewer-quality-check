"use client";
import { FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { download } from "@/lib/api";
import { Button, Card, PageHeader } from "@/components/ui";

export default function Reports() {
  return (
    <>
      <PageHeader title="Reports" subtitle="Individual PDF and Excel reports are available on each recording's page once it is evaluated." />
      <Card className="max-w-xl p-6">
        <div className="flex items-start gap-4">
          <FileSpreadsheet className="mt-1 h-8 w-8 text-success" />
          <div className="flex-1">
            <p className="font-medium">All interviews workbook</p>
            <p className="mb-4 mt-1 text-sm text-muted-foreground">Reviewer summary, interview scores, category scores, timestamped evidence and processing status.</p>
            <Button onClick={() => download("/api/reports/export/excel", "interviewer-evaluations.xlsx").catch((e) => toast.error(e.message))}>Download Excel</Button>
          </div>
        </div>
      </Card>
    </>
  );
}
