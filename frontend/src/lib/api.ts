// Typed client for the Django API. Writes send the CSRF token from the cookie.

export type Status = "recognized" | "review" | "unrecognized"
export interface User { id: number; owner: boolean; email: string; name: string; picture: string; status: "pending" | "active" | "disabled"; is_admin: boolean; joined: string; last_login: string | null }
export interface RecordRow {
  id: number; time: string; video_time: number | null; source: string; job_id: number | null; track_id: number | null
  plate: string; confidence: number; readings: number; status: Status; direction: string; vehicle_type: string
  colour: string; make: string; profile: string; plate_image: string; vehicle_image: string
  watch: "allow" | "block" | null; watch_note: string | null; reviewed_by: string | null
  reviewed_at: string | null; original: Partial<Record<string, string>> | null; plate_box: number[] | null
}
export interface Similar { score: number; count: number; last_seen: string; record: RecordRow }
export interface Job {
  id: number; kind: "upload" | "camera"; name: string; size: number; camera_id: number | null; status: string
  progress: number; frames: number; fps: number | null; duration: number | null; error: string; output: string
  live: { fps?: number; vehicles?: number; active?: { id: number; plate: string }[]; source?: string }
  created: string; started: string | null; finished: string | null; profile: string | null; records: number | null
  created_by: string | null
}
export interface Camera { id: number; name: string; url: string; enabled: boolean; profile: string | null; profile_id: number | null; job: Job | null }
export interface Profile { id: number; name: string; description: string; plate_detector: string; ocr: string; vehicle_detector: string; attributes: string; is_default: boolean }
export interface ModelInfo {
  slug: string; kind: string; adapter: string; name: string; description: string; language: string; licence: string
  source: string; profiles: string[]; builtin: boolean; size?: number; uploaded?: string; uploaded_by?: string | null
}
export interface WatchEntry { id: number; plate: string; kind: "allow" | "block"; note: string; seen: number; last_seen: string | null }
export interface Stats {
  total: number; unique_plates: number; status: Record<string, number>; types: Record<string, number>
  direction: Record<string, number>; sources: Record<string, number>; read_rate: number; avg_confidence: number
  hours: Record<string, number>; watch: Record<string, number>
  profiles: Record<string, { n: number; read: number; conf: number }>
}
export interface Trend { bucket: string; points: { t: string; counts: Record<string, number> }[] }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

function csrf() {
  return document.cookie.split("; ").find((c) => c.startsWith("csrftoken="))?.split("=")[1] ?? ""
}

export async function api<T = unknown>(path: string, opts: { method?: string; json?: unknown; form?: FormData } = {}): Promise<T> {
  const method = opts.method ?? (opts.json !== undefined || opts.form ? "POST" : "GET")
  const headers: Record<string, string> = {}
  if (method !== "GET") headers["X-CSRFToken"] = csrf()
  if (opts.json !== undefined) headers["Content-Type"] = "application/json"
  const res = await fetch(`/api${path}`, {
    method, headers, credentials: "same-origin",
    body: opts.form ?? (opts.json !== undefined ? JSON.stringify(opts.json) : undefined),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new ApiError(res.status, (data as { detail?: string }).detail ?? res.statusText)
  return data as T
}

/** Upload with progress (fetch cannot report upload progress). */
export function upload<T>(path: string, form: FormData, onProgress: (p: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open("POST", `/api${path}`)
    xhr.setRequestHeader("X-CSRFToken", csrf())
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
    xhr.onload = () => {
      const data = (() => { try { return JSON.parse(xhr.responseText) } catch { return {} } })()
      if (xhr.status < 300) resolve(data)
      else reject(new ApiError(xhr.status, data.detail ?? "Upload failed"))
    }
    xhr.onerror = () => reject(new ApiError(0, "Network error"))
    xhr.send(form)
  })
}

/** Download a file from the API; errors are thrown with the server's message. */
export async function download(path: string) {
  const res = await fetch(`/api${path}`, { credentials: "same-origin" })
  if (!res.ok) throw new ApiError(res.status, ((await res.json().catch(() => ({}))) as { detail?: string }).detail ?? res.statusText)
  const name = /filename="?([^"]+)"?/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "download"
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement("a")
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}

export const media = (name: string) => (name ? `/api/media/${name}` : "")
export const qs = (o: Record<string, unknown>) =>
  new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "" && v != null).map(([k, v]) => [k, String(v)])).toString()
