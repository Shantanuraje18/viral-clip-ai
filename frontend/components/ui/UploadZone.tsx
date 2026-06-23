"use client";

import { useCallback, useRef, useState } from "react";
import { Upload, Link, Loader2 } from "lucide-react";
import { api, VideoCreatedResponse } from "@/lib/api";

interface Props {
  onCreated: (r: VideoCreatedResponse) => void;
}

export default function UploadZone({ onCreated }: Props) {
  const [mode, setMode] = useState<"file" | "url">("file");
  const [url, setUrl] = useState("");
  const [cropMode, setCropMode] = useState<"static" | "dynamic">("static");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback(
    async (file: File) => {
      setError(null);
      setUploading(true);
      try {
        const result = await api.uploadVideo(file, cropMode);
        onCreated(result);
      } catch (e: any) {
        setError(e?.response?.data?.detail ?? "Upload failed. Check the backend server is running.");
      } finally {
        setUploading(false);
      }
    },
    [cropMode, onCreated]
  );

  const handleUrl = async () => {
    if (!url.trim()) return;
    setError(null);
    setUploading(true);
    try {
      const result = await api.submitUrl(url.trim(), cropMode);
      onCreated(result);
      setUrl("");
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "Could not submit URL.");
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  return (
    <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
      {/* Mode tabs */}
      <div className="flex gap-2">
        {(["file", "url"] as const).map((m) => (
          <button
            key={m}
            onClick={() => { setMode(m); setError(null); }}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
              mode === m
                ? "bg-brand-600 text-white"
                : "text-[var(--muted)] hover:text-white hover:bg-[var(--border)]"
            }`}
          >
            {m === "file" ? <Upload size={14} /> : <Link size={14} />}
            {m === "file" ? "Upload file" : "YouTube URL"}
          </button>
        ))}
      </div>

      {/* Crop mode toggle */}
      <div className="flex items-center gap-3 text-sm text-[var(--muted)]">
        <span>Smart crop:</span>
        {(["static", "dynamic"] as const).map((c) => (
          <button
            key={c}
            onClick={() => setCropMode(c)}
            className={`rounded px-2.5 py-0.5 text-xs font-semibold transition-colors ${
              cropMode === c ? "bg-violet-800 text-violet-200" : "bg-[var(--border)] text-[var(--muted)] hover:text-white"
            }`}
          >
            {c === "static" ? "Static center" : "Dynamic face-track"}
          </button>
        ))}
      </div>

      {/* File drop zone */}
      {mode === "file" ? (
        <div
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onClick={() => !uploading && inputRef.current?.click()}
          className={`flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-12 cursor-pointer transition-colors ${
            dragging ? "border-brand-500 bg-brand-600/10" : "border-[var(--border)] hover:border-brand-500/60"
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            accept="video/mp4,video/webm,video/mov,video/quicktime,.mp4,.mov,.webm,.mkv"
            className="hidden"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
          />
          {uploading ? (
            <Loader2 size={32} className="animate-spin text-brand-500" />
          ) : (
            <Upload size={32} className="text-[var(--muted)]" />
          )}
          <p className="text-sm text-[var(--muted)]">
            {uploading ? "Uploading…" : "Drag & drop an MP4 here, or click to browse"}
          </p>
          <p className="text-xs text-[var(--muted)]/60">MP4 · MOV · WebM · MKV up to 5 GB</p>
        </div>
      ) : (
        <div className="flex gap-2">
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleUrl()}
            placeholder="https://youtube.com/watch?v=..."
            className="flex-1 rounded-lg bg-[var(--bg)] border border-[var(--border)] px-3 py-2.5 text-sm text-white placeholder-[var(--muted)] focus:outline-none focus:border-brand-500 transition-colors"
          />
          <button
            onClick={handleUrl}
            disabled={uploading || !url.trim()}
            className="flex items-center gap-2 rounded-lg bg-brand-600 hover:bg-brand-500 disabled:opacity-40 px-4 py-2.5 text-sm font-semibold text-white transition-colors"
          >
            {uploading ? <Loader2 size={14} className="animate-spin" /> : "Analyze"}
          </button>
        </div>
      )}

      {error && (
        <p className="rounded-lg bg-red-900/30 border border-red-800 px-3 py-2 text-sm text-red-300">
          {error}
        </p>
      )}
    </div>
  );
}
