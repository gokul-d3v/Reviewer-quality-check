import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...i: ClassValue[]) => twMerge(clsx(i));

export function fmtTs(sec: number) {
  const s = Math.floor(sec);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const mm = String(m).padStart(2, "0"), ss = String(r).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export const STATUS_LABEL: Record<string, string> = {
  submitted: "Submitted", validating: "Validating", downloading: "Downloading", uploaded: "Uploaded",
  transcribing: "Transcribing", identifying_speakers: "Identifying speakers", evaluating: "Evaluating",
  completed: "Completed", needs_human_review: "Needs human review", needs_upload: "Manual upload needed",
  failed: "Failed",
};
export const ACTIVE_STATUSES = ["submitted", "validating", "downloading", "uploaded", "transcribing", "identifying_speakers", "evaluating"];
export const PIPELINE_STEPS = ["submitted", "validating", "downloading", "uploaded", "transcribing", "identifying_speakers", "evaluating", "completed"];
