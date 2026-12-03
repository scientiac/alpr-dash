export const num = (n: number | null | undefined) => (n ?? 0).toLocaleString()
export const cap = (s?: string | null) => (s ? s[0].toUpperCase() + s.slice(1) : "")
export function videoTime(s: number | null | undefined) {
  if (s == null) return "–"
  const m = Math.floor(s / 60)
  return `${m}:${(s - m * 60).toFixed(1).padStart(4, "0")}`
}
export const dateTime = (t?: string | null) => (t ? new Date(t).toLocaleString() : "–")
export const time = (t?: string | null) => (t ? new Date(t).toLocaleTimeString() : "–")
export const bytes = (n: number) => (n > 1 << 30 ? `${(n / (1 << 30)).toFixed(1)} GB` : `${(n / (1 << 20)).toFixed(1)} MB`)
export const TYPES = ["car", "van", "motorcycle", "bus", "truck", "unknown"] as const
export const typeColor = (t: string) => `var(--type-${TYPES.includes((t || "unknown") as never) ? t || "unknown" : "unknown"})`
