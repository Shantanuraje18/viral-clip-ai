"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import StatusBadge from "@/components/ui/StatusBadge";
import ProgressBar from "@/components/ui/ProgressBar";
import ClipCard from "@/components/ui/ClipCard";

export default function VideoDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();

  const { data: video, isLoading } = useQuery({
    queryKey: ["video", id],
    queryFn: () => api.getVideo(id),
    // Poll every 2s while the pipeline is running
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && ["COMPLETED", "FAILED"].includes(status) ? false : 2000;
    },
    enabled: !!id,
  });

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-[var(--muted)]">
        <Loader2 className="animate-spin mr-2" size={18} /> Loading…
      </div>
    );
  }

  if (!video) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 text-[var(--muted)]">
        <p>Video not found.</p>
        <Link href="/" className="text-brand-500 hover:underline text-sm">← Back</Link>
      </div>
    );
  }

  const inProgress = !["COMPLETED", "FAILED"].includes(video.status);

  const fmt = (s: number) => `${Math.floor(s / 60)}m ${Math.floor(s % 60)}s`;

  return (
    <main className="min-h-screen">
      {/* ── Nav ─────────────────────────────────────────────── */}
      <nav className="sticky top-0 z-10 border-b border-[var(--border)] bg-[var(--bg)]/90 backdrop-blur-sm">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center gap-4">
          <Link href="/" className="flex items-center gap-1.5 text-[var(--muted)] hover:text-white transition-colors text-sm">
            <ArrowLeft size={14} /> Back
          </Link>
          <div className="h-4 w-px bg-[var(--border)]" />
          <p className="text-sm text-white font-medium truncate">{video.title}</p>
          <StatusBadge status={video.status} />
        </div>
      </nav>

      <div className="max-w-5xl mx-auto px-6 py-10 space-y-10">
        {/* ── Video meta ─────────────────────────────────────── */}
        <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
          <div className="flex flex-wrap gap-6 text-sm text-[var(--muted)]">
            {video.duration_seconds && <span><strong className="text-white">Duration</strong> {fmt(video.duration_seconds)}</span>}
            {video.width && <span><strong className="text-white">Source</strong> {video.width}×{video.height}</span>}
            <span><strong className="text-white">Output</strong> 1080×1920 (9:16)</span>
            <span><strong className="text-white">Type</strong> {video.source_type === "YOUTUBE" ? "YouTube" : "File upload"}</span>
          </div>

          {/* Pipeline status */}
          {inProgress && (
            <div className="space-y-2">
              <div className="flex justify-between text-xs text-[var(--muted)]">
                <span>{video.status_detail ?? "Processing…"}</span>
                <span>{video.progress_pct}%</span>
              </div>
              <ProgressBar pct={video.progress_pct} />
            </div>
          )}

          {video.status === "COMPLETED" && (
            <div className="flex items-center gap-2 text-emerald-400 text-sm font-medium">
              <CheckCircle2 size={16} />
              Pipeline complete — {video.clips.length} clip{video.clips.length !== 1 ? "s" : ""} generated
            </div>
          )}

          {video.status === "FAILED" && (
            <div className="flex items-start gap-2 rounded-lg bg-red-900/20 border border-red-800 p-3">
              <AlertCircle size={16} className="text-red-400 flex-shrink-0 mt-0.5" />
              <p className="text-sm text-red-300">{video.error_message ?? "Unknown error."}</p>
            </div>
          )}
        </section>

        {/* ── Clips grid ─────────────────────────────────────── */}
        {video.clips.length > 0 && (
          <section className="space-y-4">
            <h2 className="text-lg font-semibold text-white">
              Viral Clips{" "}
              <span className="text-sm font-normal text-[var(--muted)]">ranked by AI score</span>
            </h2>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {video.clips.map((clip, i) => (
                <ClipCard key={clip.id} clip={clip} rank={i + 1} />
              ))}
            </div>
          </section>
        )}

        {inProgress && video.clips.length === 0 && (
          <div className="flex flex-col items-center gap-3 py-16 text-[var(--muted)]">
            <Loader2 className="animate-spin" size={24} />
            <p className="text-sm">Clips will appear here as they're rendered…</p>
          </div>
        )}
      </div>
    </main>
  );
}
