"use client";

import Link from "next/link";
import { Film, Trash2 } from "lucide-react";
import { Video, api } from "@/lib/api";
import StatusBadge from "./StatusBadge";
import ProgressBar from "./ProgressBar";

interface Props {
  video: Video;
  onDeleted: () => void;
}

export default function VideoCard({ video, onDeleted }: Props) {
  const inProgress = !["COMPLETED", "FAILED"].includes(video.status);

  const handleDelete = async (e: React.MouseEvent) => {
    e.preventDefault();
    if (!confirm("Delete this video and all its clips?")) return;
    await api.deleteVideo(video.id);
    onDeleted();
  };

  const duration = video.duration_seconds
    ? `${Math.floor(video.duration_seconds / 60)}m ${Math.floor(video.duration_seconds % 60)}s`
    : null;

  return (
    <Link
      href={`/videos/${video.id}`}
      className="group block rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 hover:border-brand-500/60 transition-colors animate-fade-in"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex-shrink-0 w-10 h-10 rounded-lg bg-[var(--bg)] flex items-center justify-center text-[var(--muted)] group-hover:text-brand-500 transition-colors">
            <Film size={20} />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-white truncate">{video.title}</p>
            <p className="text-xs text-[var(--muted)] mt-0.5">
              {duration && <span className="mr-2">{duration}</span>}
              {video.source_type === "YOUTUBE" ? "YouTube" : "Upload"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <StatusBadge status={video.status} />
          <button
            onClick={handleDelete}
            className="p-1.5 rounded-md text-[var(--muted)] hover:text-red-400 hover:bg-red-900/20 opacity-0 group-hover:opacity-100 transition-all"
          >
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      {inProgress && (
        <div className="mt-4 space-y-1.5">
          <ProgressBar pct={video.progress_pct} />
          {video.status_detail && (
            <p className="text-xs text-[var(--muted)]">{video.status_detail}</p>
          )}
        </div>
      )}

      {video.status === "COMPLETED" && video.clips.length > 0 && (
        <p className="mt-3 text-xs text-emerald-400 font-medium">
          {video.clips.length} clip{video.clips.length !== 1 ? "s" : ""} ready
        </p>
      )}

      {video.status === "FAILED" && video.error_message && (
        <p className="mt-3 text-xs text-red-400 line-clamp-2">{video.error_message}</p>
      )}
    </Link>
  );
}
