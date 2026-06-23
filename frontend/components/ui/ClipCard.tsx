"use client";

import { Download, Clock, Zap } from "lucide-react";
import { Clip, api } from "@/lib/api";
import StatusBadge from "./StatusBadge";

const HOOK_COLORS: Record<string, string> = {
  story:            "bg-blue-900/40 text-blue-300",
  controversial_take:"bg-orange-900/40 text-orange-300",
  punchline:        "bg-yellow-900/40 text-yellow-300",
  emotional:        "bg-pink-900/40 text-pink-300",
  educational:      "bg-teal-900/40 text-teal-300",
  other:            "bg-zinc-700 text-zinc-300",
};

export default function ClipCard({ clip, rank }: { clip: Clip; rank: number }) {
  const dur = Math.round(clip.end_time - clip.start_time);
  const hookCls = HOOK_COLORS[clip.hook_type ?? "other"] ?? HOOK_COLORS.other;

  const fmt = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${String(sec).padStart(2, "0")}`;
  };

  return (
    <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 animate-fade-in space-y-3">
      {/* Header row */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          {/* Rank bubble */}
          <div className="flex-shrink-0 w-8 h-8 rounded-full bg-brand-600 flex items-center justify-center text-xs font-bold text-white">
            #{rank}
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-white leading-snug">{clip.viral_title}</h3>
            {clip.hook_type && (
              <span className={`inline-block mt-1 rounded-full px-2 py-0.5 text-xs font-medium ${hookCls}`}>
                {clip.hook_type.replace("_", " ")}
              </span>
            )}
          </div>
        </div>

        {/* Score ring */}
        <div className="flex-shrink-0 flex flex-col items-center">
          <div className="relative w-12 h-12">
            <svg className="w-full h-full -rotate-90" viewBox="0 0 36 36">
              <circle cx="18" cy="18" r="15" fill="none" stroke="var(--border)" strokeWidth="3" />
              <circle
                cx="18" cy="18" r="15" fill="none"
                stroke={clip.score >= 80 ? "#10b981" : clip.score >= 60 ? "#f59e0b" : "#6b7280"}
                strokeWidth="3"
                strokeDasharray={`${(clip.score / 100) * 94.2} 94.2`}
                strokeLinecap="round"
              />
            </svg>
            <span className="absolute inset-0 flex items-center justify-center text-xs font-bold text-white">
              {Math.round(clip.score)}
            </span>
          </div>
          <span className="text-xs text-[var(--muted)] mt-0.5">score</span>
        </div>
      </div>

      {/* Meta row */}
      <div className="flex flex-wrap gap-3 text-xs text-[var(--muted)]">
        <span className="flex items-center gap-1">
          <Clock size={11} />
          {fmt(clip.start_time)} – {fmt(clip.end_time)} ({dur}s)
        </span>
        <StatusBadge status={clip.status} />
      </div>

      {/* Reason */}
      {clip.reason && (
        <p className="text-xs text-[var(--muted)] leading-relaxed line-clamp-2">
          <Zap size={10} className="inline mr-1 text-amber-400" />
          {clip.reason}
        </p>
      )}

      {/* Download */}
      {clip.status === "COMPLETED" && clip.output_path && (
        <a
          href={api.clipDownloadUrl(clip.id)}
          download
          className="flex items-center justify-center gap-2 w-full rounded-lg bg-brand-600 hover:bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white transition-colors"
        >
          <Download size={14} />
          Download clip
        </a>
      )}
    </div>
  );
}
