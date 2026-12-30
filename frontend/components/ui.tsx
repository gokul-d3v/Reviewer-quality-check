"use client";
import { Loader2, AlertCircle, Inbox, X } from "lucide-react";
import { cn, STATUS_LABEL } from "@/lib/utils";

export function Card({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-2xl border bg-card shadow-card", className)} {...p} />;
}
export const CardHeader = ({ title, action }: { title: string; action?: React.ReactNode }) => (
  <div className="flex items-center justify-between border-b px-5 py-3.5">
    <h3 className="text-sm font-semibold">{title}</h3>
    {action}
  </div>
);

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "outline" | "ghost" | "danger"; loading?: boolean };
export function Button({ variant = "primary", loading, className, children, disabled, ...p }: BtnProps) {
  const v = {
    primary: "bg-primary text-primary-foreground hover:opacity-90",
    outline: "border bg-card hover:bg-muted",
    ghost: "hover:bg-muted",
    danger: "bg-danger text-white hover:opacity-90",
  }[variant];
  return (
    <button disabled={disabled || loading}
      className={cn("inline-flex items-center justify-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition disabled:opacity-50 disabled:cursor-not-allowed", v, className)} {...p}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  );
}

const field = "w-full rounded-xl border bg-card px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-primary/30";
export const Input = (p: React.InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cn(field, p.className)} />;
export const Textarea = (p: React.TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cn(field, p.className)} />;
export const Select = (p: React.SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cn(field, p.className)} />;
export const Label = ({ children, hint }: { children: React.ReactNode; hint?: string }) => (
  <label className="mb-1 block text-xs font-medium text-muted-foreground">{children}{hint && <span className="ml-1 font-normal">({hint})</span>}</label>
);

const tone: Record<string, string> = {
  completed: "bg-success/15 text-success", active: "bg-primary/15 text-primary",
  needs_human_review: "bg-warning/20 text-warning", needs_upload: "bg-warning/20 text-warning",
  failed: "bg-danger/15 text-danger", neutral: "bg-muted text-muted-foreground",
};
export function Badge({ kind = "neutral", children }: { kind?: string; children: React.ReactNode }) {
  return <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium", tone[kind] || tone.neutral)}>{children}</span>;
}
export function StatusBadge({ status }: { status: string }) {
  const kind = ["completed", "failed", "needs_human_review", "needs_upload"].includes(status) ? status : "active";
  return <Badge kind={kind}>{STATUS_LABEL[status] || status}</Badge>;
}

export const Spinner = ({ label = "Loading..." }: { label?: string }) => (
  <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>
);
export const ErrorState = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <div className="flex flex-col items-center gap-3 py-14 text-center">
    <AlertCircle className="h-8 w-8 text-danger" />
    <p className="max-w-md text-sm text-muted-foreground">{message}</p>
    {onRetry && <Button variant="outline" onClick={onRetry}>Retry</Button>}
  </div>
);
export const EmptyState = ({ title, hint, action }: { title: string; hint?: string; action?: React.ReactNode }) => (
  <div className="flex flex-col items-center gap-2 py-14 text-center">
    <Inbox className="h-8 w-8 text-muted-foreground" />
    <p className="text-sm font-medium">{title}</p>
    {hint && <p className="max-w-sm text-sm text-muted-foreground">{hint}</p>}
    {action}
  </div>
);

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <Card className="max-h-[90vh] w-full max-w-lg overflow-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b px-5 py-3.5">
          <h3 className="font-semibold">{title}</h3>
          <button onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </div>
        <div className="p-5">{children}</div>
      </Card>
    </div>
  );
}

export const PageHeader = ({ title, subtitle, action }: { title: string; subtitle?: string; action?: React.ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
    </div>
    {action}
  </div>
);

export function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead><tr className="border-b text-xs uppercase tracking-wide text-muted-foreground">
          {head.map((h) => <th key={h} className="px-5 py-3 font-medium">{h}</th>)}
        </tr></thead>
        <tbody className="[&>tr]:border-b [&>tr:last-child]:border-0 [&>tr:hover]:bg-muted/50 [&_td]:px-5 [&_td]:py-3">{children}</tbody>
      </table>
    </div>
  );
}
