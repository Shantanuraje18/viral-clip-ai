import { VideoStatus } from "@/lib/api";

const CONFIG: Record<VideoStatus, { label: string; cls: string }> = {
  PENDING:      { label: "Pending",      cls: "bg-zinc-700 text-zinc-300" },
  DOWNLOADING:  { label: "Downloading",  cls: "bg-blue-900/60 text-blue-300" },
  TRANSCRIBING: { label: "Transcribing", cls: "bg-indigo-900/60 text-indigo-300" },
  ANALYZING:    { label: "Analyzing",    cls: "bg-violet-900/60 text-violet-300" },
  RENDERING:    { label: "Rendering",    cls: "bg-amber-900/60 text-amber-300" },
  COMPLETED:    { label: "Completed",    cls: "bg-emerald-900/60 text-emerald-300" },
  FAILED:       { label: "Failed",       cls: "bg-red-900/60 text-red-300" },
};

export default function StatusBadge({ status }: { status: VideoStatus }) {
  const { label, cls } = CONFIG[status] ?? CONFIG.PENDING;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {(status !== "COMPLETED" && status !== "FAILED" && status !== "PENDING") && (
        <span className="h-1.5 w-1.5 rounded-full bg-current animate-pulse" />
      )}
      {label}
    </span>
  );
}
