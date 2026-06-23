"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles, Film } from "lucide-react";
import { api, VideoCreatedResponse } from "@/lib/api";
import UploadZone from "@/components/ui/UploadZone";
import VideoCard from "@/components/ui/VideoCard";

export default function HomePage() {
  const queryClient = useQueryClient();
  const [activeIds, setActiveIds] = useState<Set<string>>(new Set());

  // Poll the video list; re-poll every 3s while any job is in-flight
  const { data: videos = [], refetch } = useQuery({
    queryKey: ["videos"],
    queryFn: api.listVideos,
    refetchInterval: activeIds.size > 0 ? 3000 : false,
  });

  // Keep track of which video IDs are still processing
  const inFlightCount = videos.filter(
    (v) => !["COMPLETED", "FAILED"].includes(v.status)
  ).length;

  const handleCreated = (r: VideoCreatedResponse) => {
    setActiveIds((s) => new Set([...s, r.video_id]));
    queryClient.invalidateQueries({ queryKey: ["videos"] });
  };

  const handleDeleted = () => {
    queryClient.invalidateQueries({ queryKey: ["videos"] });
  };

  return (
    <main className="min-h-screen">
      {/* ── Nav ─────────────────────────────────────────────────── */}
      <nav className="sticky top-0 z-10 border-b border-[var(--border)] bg-[var(--bg)]/90 backdrop-blur-sm">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center gap-3">
          <Sparkles size={20} className="text-brand-500" />
          <span className="font-bold text-white text-lg tracking-tight">Viral Clip AI</span>
          {inFlightCount > 0 && (
            <span className="ml-2 text-xs text-amber-400 animate-pulse">
              {inFlightCount} processing…
            </span>
          )}
        </div>
      </nav>

      <div className="max-w-5xl mx-auto px-6 py-10 space-y-10">
        {/* ── Hero ────────────────────────────────────────────────── */}
        <div className="text-center space-y-3 py-6">
          <h1 className="text-4xl font-extrabold tracking-tight text-white">
            Turn any long video into{" "}
            <span className="text-brand-500">viral shorts</span>
          </h1>
          <p className="text-[var(--muted)] max-w-xl mx-auto">
            Upload a podcast, stream or lecture. Our AI finds the best moments,
            auto-crops to 9:16 with face-tracking, and burns in word-by-word captions —
            ready for YouTube Shorts and Instagram Reels.
          </p>
        </div>

        {/* ── Upload ──────────────────────────────────────────────── */}
        <UploadZone onCreated={handleCreated} />

        {/* ── Videos ──────────────────────────────────────────────── */}
        {videos.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white flex items-center gap-2">
                <Film size={18} className="text-[var(--muted)]" />
                Your Videos
              </h2>
              <button
                onClick={() => refetch()}
                className="text-xs text-[var(--muted)] hover:text-white transition-colors"
              >
                Refresh
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {videos.map((v) => (
                <VideoCard key={v.id} video={v} onDeleted={handleDeleted} />
              ))}
            </div>
          </section>
        )}

        {videos.length === 0 && (
          <div className="text-center py-12 text-[var(--muted)] text-sm">
            No videos yet. Upload one above to get started.
          </div>
        )}
      </div>
    </main>
  );
}
