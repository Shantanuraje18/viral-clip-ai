import axios from "axios";

const http = axios.create({ baseURL: "/api/v1", timeout: 30_000 });

// ── Types (mirror the Pydantic schemas in the backend) ─────────────────────

export type VideoStatus =
  | "PENDING"
  | "DOWNLOADING"
  | "TRANSCRIBING"
  | "ANALYZING"
  | "RENDERING"
  | "COMPLETED"
  | "FAILED";

export interface Clip {
  id: string;
  video_id: string;
  start_time: number;
  end_time: number;
  score: number;
  viral_title: string;
  reason: string | null;
  hook_type: string | null;
  output_path: string | null;
  thumbnail_path: string | null;
  status: VideoStatus;
}

export interface Video {
  id: string;
  source_type: "UPLOAD" | "YOUTUBE";
  source_url: string | null;
  title: string;
  original_filename: string | null;
  duration_seconds: number | null;
  width: number | null;
  height: number | null;
  status: VideoStatus;
  status_detail: string | null;
  progress_pct: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  clips: Clip[];
}

export interface VideoCreatedResponse {
  video_id: string;
  status: VideoStatus;
  message: string;
}

// ── API calls ───────────────────────────────────────────────────────────────

export const api = {
  uploadVideo: async (file: File, cropMode = "static"): Promise<VideoCreatedResponse> => {
    const form = new FormData();
    form.append("file", file);
    form.append("crop_mode", cropMode);
    const { data } = await http.post<VideoCreatedResponse>(
      `/videos/upload?crop_mode=${cropMode}`,
      form,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
    return data;
  },

  submitUrl: async (url: string, cropMode = "static"): Promise<VideoCreatedResponse> => {
    const { data } = await http.post<VideoCreatedResponse>(
      `/videos/from-url?crop_mode=${cropMode}`,
      { url }
    );
    return data;
  },

  listVideos: async (): Promise<Video[]> => {
    const { data } = await http.get<Video[]>("/videos");
    return data;
  },

  getVideo: async (id: string): Promise<Video> => {
    const { data } = await http.get<Video>(`/videos/${id}`);
    return data;
  },

  deleteVideo: async (id: string): Promise<void> => {
    await http.delete(`/videos/${id}`);
  },

  clipDownloadUrl: (clipId: string) => `/api/v1/clips/${clipId}/download`,
  clipThumbnailUrl: (clipId: string) => `/api/v1/clips/${clipId}/thumbnail`,
};
