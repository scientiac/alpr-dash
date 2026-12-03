import type { ReactNode } from "react"
import { AlertTriangle, CheckCircle2, CircleX } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { cap, num, TYPES, typeColor } from "@/lib/format"
import { Help } from "@/components/help"
import type { HelpId } from "@/lib/help"
import type { Status } from "@/lib/api"

const STATUS = {
  recognized: { label: "Recognized", icon: CheckCircle2, cls: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20" },
  review: { label: "Requires review", icon: AlertTriangle, cls: "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20" },
  unrecognized: { label: "Unrecognized", icon: CircleX, cls: "bg-red-500/10 text-red-700 dark:text-red-400 border-red-500/20" },
}

export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS[status]
  return <Badge variant="outline" className={s.cls}><s.icon />{s.label}</Badge>
}

const JOB: Record<string, string> = {
  done: STATUS.recognized.cls, processing: "bg-sky-500/10 text-sky-700 dark:text-sky-400 border-sky-500/20",
  queued: STATUS.review.cls, failed: STATUS.unrecognized.cls,
}
export const JobBadge = ({ status }: { status: string }) => <Badge variant="outline" className={JOB[status]}>{cap(status)}</Badge>

export const WatchBadge = ({ kind }: { kind?: string | null }) =>
  kind ? <Badge variant={kind === "block" ? "destructive" : "secondary"}>{kind === "block" ? "Blacklist" : "Whitelist"}</Badge> : null

export function TypeLabel({ type }: { type: string }) {
  return <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: typeColor(type) }} />{cap(type || "unknown")}</span>
}

export function PageHeader({ title, description, help, children }: { title: string; description?: string; help?: HelpId; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">{title}{help && <Help id={help} side="right" />}</h1>
        {description && <p className="text-muted-foreground text-sm">{description}</p>}</div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  )
}

export function StatCard({ label, value, hint, icon: Icon, help }: { label: string; value: ReactNode; hint?: ReactNode; icon?: typeof CheckCircle2; help?: HelpId }) {
  return (
    <Card className="gap-1">
      <CardHeader><CardDescription className="flex items-center gap-1.5">{Icon && <Icon className="size-4" />}{label}{help && <Help id={help} className="ml-auto" />}</CardDescription>
        <CardTitle className="text-3xl font-semibold tabular-nums">{value}</CardTitle></CardHeader>
      {hint && <CardContent className="text-muted-foreground text-xs">{hint}</CardContent>}
    </Card>
  )
}

export const Empty = ({ children }: { children: ReactNode }) => <div className="text-muted-foreground py-10 text-center text-sm">{children}</div>

/** Horizontal bars, one per vehicle type (also used on the dashboard). */
export function TypeBars({ types }: { types: Record<string, number> }) {
  const rows = TYPES.map((t) => [t, types[t] ?? 0] as const).filter(([, n]) => n)
  const max = Math.max(1, ...rows.map(([, n]) => n))
  if (!rows.length) return <p className="text-muted-foreground text-sm">No vehicles yet</p>
  return <div className="grid gap-2.5">{rows.map(([t, n]) => (
    <div key={t} className="grid grid-cols-[90px_1fr_48px] items-center gap-3 text-sm" title={`${cap(t)}: ${n}`}>
      <span>{cap(t)}</span><div className="h-3"><div className="h-3 rounded-r" style={{ width: `${(n / max) * 100}%`, background: typeColor(t), minWidth: 2 }} /></div>
      <span className="text-right tabular-nums">{num(n)}</span></div>))}</div>
}

