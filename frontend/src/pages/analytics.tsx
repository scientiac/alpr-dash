import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Bar, BarChart, CartesianGrid, Cell, XAxis, YAxis } from "recharts"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Empty, PageHeader, StatCard, TypeBars } from "@/components/common"
import { WithHelp } from "@/components/help"
import { api, qs, type Stats, type Trend } from "@/lib/api"
import { cap, num, TYPES, typeColor } from "@/lib/format"

const typeConfig = Object.fromEntries(TYPES.map((t) => [t, { label: cap(t), color: typeColor(t) }])) satisfies ChartConfig

const ALL = "__all"
const label = (bucket: string, t: string) => {
  const d = new Date(t)
  return bucket === "day" ? d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) : d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
}

export function Analytics() {
  const [f, setF] = useState({ source: "", since: "", until: "", profile: "" })
  const q = qs(f)
  const stats = useQuery({ queryKey: ["stats", f], queryFn: () => api<Stats>(`/stats?${q}`), refetchInterval: 10000 })
  const trend = useQuery({ queryKey: ["trend", f], queryFn: () => api<Trend>(`/stats/trend?${q}`), refetchInterval: 10000 })
  const perf = useQuery({ queryKey: ["processing"], queryFn: () => api<{ avg_fps: number | null; jobs: { id: number; name: string; fps: number; profile__name: string }[] }>("/stats/processing") })
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<string[]>("/sources") })
  const s = stats.data
  const t = trend.data
  const shown = TYPES.filter((ty) => t?.points.some((p) => p.counts[ty]))
  const trendData = t?.points.map((p) => ({ t: label(t.bucket, p.t), ...p.counts })) ?? []
  const hours = Array.from({ length: 24 }, (_, h) => ({ h: `${h}`, n: s?.hours[h] ?? 0 }))
  const status = [["recognized", "Recognized", "oklch(0.65 0.17 150)"], ["review", "Requires review", "oklch(0.78 0.16 75)"], ["unrecognized", "Unrecognized", "oklch(0.6 0.2 25)"]] as const
  const statusData = status.map(([k, l, c]) => ({ k, l, n: s?.status[k] ?? 0, fill: c }))
  return (
    <>
      <PageHeader title="Analytics" description="Vehicle counts, recognition quality and traffic over time" help="analytics">
        <Select value={f.source || ALL} onValueChange={(v) => setF({ ...f, source: v === ALL ? "" : v })}>
          <SelectTrigger className="w-52"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All sources</SelectItem>{sources.data?.map((x) => <SelectItem key={x} value={x}>{x}</SelectItem>)}</SelectContent></Select>
        <Input type="datetime-local" className="w-auto" aria-label="From" value={f.since} onChange={(e) => setF({ ...f, since: e.target.value })} />
        <Input type="datetime-local" className="w-auto" aria-label="To" value={f.until} onChange={(e) => setF({ ...f, until: e.target.value })} />
        <Button variant="ghost" onClick={() => setF({ source: "", since: "", until: "", profile: "" })}>Clear</Button>
      </PageHeader>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Vehicles" value={num(s?.total)} hint={`${num(s?.unique_plates)} different plates`} />
        <StatCard label="Plates read" help="analytics.read" value={`${s?.read_rate ?? 0}%`} hint="recognized or requiring review" />
        <StatCard label="Average confidence" help="analytics.confidence" value={`${s?.avg_confidence ?? 0}%`} hint="of plates read" />
        <StatCard label="Processing speed" help="analytics.speed" value={perf.data?.avg_fps ? `${perf.data.avg_fps} fps` : "–"} hint="average of recent uploads" />
      </div>
      <Card>
        <CardHeader><CardTitle>Traffic over time</CardTitle><CardDescription>Vehicles per {t?.bucket ?? "hour"}, by type</CardDescription></CardHeader>
        <CardContent>{trendData.length ? (
          <ChartContainer config={typeConfig} className="h-64 w-full">
            <BarChart data={trendData}><CartesianGrid vertical={false} /><XAxis dataKey="t" tickLine={false} axisLine={false} minTickGap={24} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={32} />
              <ChartTooltip content={<ChartTooltipContent />} /><ChartLegend content={<ChartLegendContent />} />
              {shown.map((ty, i) => <Bar key={ty} dataKey={ty} stackId="a" fill={`var(--color-${ty})`} radius={i === shown.length - 1 ? [4, 4, 0, 0] : 0} maxBarSize={28} />)}
            </BarChart></ChartContainer>) : <Empty>No records in this range</Empty>}</CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><CardHeader><CardTitle>Vehicles by category</CardTitle></CardHeader><CardContent><TypeBars types={s?.types ?? {}} /></CardContent></Card>
        <Card><CardHeader><CardTitle>Recognition status</CardTitle></CardHeader><CardContent>
          <ChartContainer config={{ n: { label: "Records" } }} className="h-48 w-full">
            <BarChart data={statusData} layout="vertical" margin={{ left: 8 }}><XAxis type="number" hide /><YAxis dataKey="l" type="category" tickLine={false} axisLine={false} width={110} />
              <ChartTooltip content={<ChartTooltipContent hideLabel />} /><Bar dataKey="n" radius={4} maxBarSize={24}>{statusData.map((d) => <Cell key={d.k} fill={d.fill} />)}</Bar></BarChart></ChartContainer>
          <div className="text-muted-foreground mt-2 text-xs">{num(s?.direction.in)} incoming · {num(s?.direction.out)} outgoing · {num(s?.watch.block)} blacklist hits</div>
        </CardContent></Card>
        <Card><CardHeader><CardTitle>By hour of day</CardTitle></CardHeader><CardContent>
          <ChartContainer config={{ n: { label: "Vehicles", color: "var(--type-car)" } }} className="h-48 w-full">
            <BarChart data={hours}><XAxis dataKey="h" tickLine={false} axisLine={false} interval={2} /><ChartTooltip content={<ChartTooltipContent />} />
              <Bar dataKey="n" fill="var(--color-n)" radius={[3, 3, 0, 0]} /></BarChart></ChartContainer></CardContent></Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader><CardTitle><WithHelp id="analytics.profiles">Model profiles</WithHelp></CardTitle><CardDescription>Compare recognition quality between model sets</CardDescription></CardHeader>
          <CardContent><Table><TableHeader><TableRow><TableHead>Profile</TableHead><TableHead className="text-right">Records</TableHead><TableHead className="text-right">Read</TableHead><TableHead className="text-right">Avg. confidence</TableHead></TableRow></TableHeader>
            <TableBody>{Object.entries(s?.profiles ?? {}).map(([p, v]) => (
              <TableRow key={p}><TableCell>{p}</TableCell><TableCell className="text-right tabular-nums">{num(v.n)}</TableCell>
                <TableCell className="text-right tabular-nums">{v.n ? Math.round((100 * v.read) / v.n) : 0}%</TableCell><TableCell className="text-right tabular-nums">{v.conf}%</TableCell></TableRow>))}</TableBody></Table></CardContent></Card>
        <Card><CardHeader><CardTitle>Sources</CardTitle><CardDescription>Records per video or camera</CardDescription></CardHeader>
          <CardContent className="max-h-72 overflow-auto"><Table><TableBody>{Object.entries(s?.sources ?? {}).map(([k, n]) => (
            <TableRow key={k}><TableCell className="max-w-72 truncate">{k}</TableCell><TableCell className="text-right tabular-nums">{num(n)}</TableCell></TableRow>))}</TableBody></Table></CardContent></Card>
      </div>
    </>
  )
}
