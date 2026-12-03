import { useState } from "react"
import { Link } from "react-router"
import { useQuery } from "@tanstack/react-query"
import { AlertTriangle, CheckCircle2, CircleX, ListChecks } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Empty, PageHeader, StatCard, StatusBadge, TypeBars, TypeLabel } from "@/components/common"
import { RecordDialog } from "@/components/record-dialog"
import { api, type Job, type RecordRow, type Stats } from "@/lib/api"
import { num, time } from "@/lib/format"

export function Dashboard() {
  const [open, setOpen] = useState<number | null>(null)
  const stats = useQuery({ queryKey: ["stats", {}], queryFn: () => api<Stats>("/stats"), refetchInterval: 5000 })
  const latest = useQuery({ queryKey: ["records", "latest"], queryFn: () => api<{ records: RecordRow[] }>("/records?limit=8"), refetchInterval: 5000 })
  const running = useQuery({ queryKey: ["jobs", "running"], queryFn: () => api<Job[]>("/jobs?limit=20"), refetchInterval: 2000,
    select: (j) => j.filter((x) => x.status === "processing" || x.status === "queued") })
  const s = stats.data
  const st = s?.status ?? {}
  return (
    <>
      <PageHeader title="Dashboard" description="What has been recorded and what is running now" help="dashboard">
        <Button asChild><Link to="/uploads">Upload video</Link></Button>
      </PageHeader>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Vehicle records" help="stat.records" icon={ListChecks} value={num(s?.total)} hint={`${num(s?.unique_plates)} different plates`} />
        <StatCard label="Recognized" help="stat.recognized" icon={CheckCircle2} value={num(st.recognized)} hint={`${s?.read_rate ?? 0}% read · avg. ${s?.avg_confidence ?? 0}% confidence`} />
        <StatCard label="Requires review" help="stat.review" icon={AlertTriangle} value={num(st.review)} hint={<Link className="underline" to="/records?status=review">Check them</Link>} />
        <StatCard label="Unreadable plates" help="stat.unreadable" icon={CircleX} value={num(st.unrecognized)} hint="Plate not found or not readable" />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Latest records</CardTitle><CardDescription>Click a row for the photos</CardDescription></CardHeader>
          <CardContent>
            {latest.data?.records.length ? (
              <Table><TableHeader><TableRow><TableHead>Time</TableHead><TableHead>Plate</TableHead><TableHead>Vehicle</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                <TableBody>{latest.data.records.map((r) => (
                  <TableRow key={r.id} className="cursor-pointer" onClick={() => setOpen(r.id)}>
                    <TableCell className="tabular-nums">{time(r.time)}</TableCell>
                    <TableCell className="font-mono font-semibold tracking-wider">{r.plate || <span className="text-muted-foreground font-sans font-normal">Not readable</span>}</TableCell>
                    <TableCell><TypeLabel type={r.vehicle_type} /></TableCell><TableCell><StatusBadge status={r.status} /></TableCell>
                  </TableRow>))}</TableBody></Table>
            ) : <Empty>No records yet. <Link className="underline" to="/uploads">Upload a video</Link> to start.</Empty>}
          </CardContent>
        </Card>
        <div className="grid content-start gap-4">
          <Card><CardHeader><CardTitle>Vehicle types</CardTitle></CardHeader><CardContent><TypeBars types={s?.types ?? {}} /></CardContent></Card>
          <Card><CardHeader><CardTitle>Processing now</CardTitle></CardHeader>
            <CardContent className="grid gap-3">
              {running.data?.length ? running.data.map((j) => (
                <div key={j.id} className="grid gap-1.5 text-sm">
                  <div className="flex justify-between gap-2"><span className="truncate font-medium">{j.name}</span>
                    <span className="text-muted-foreground shrink-0">{j.status === "queued" ? "queued" : j.kind === "camera" ? `${j.live.fps ?? 0} fps` : `${Math.round(j.progress * 100)}%`}</span></div>
                  {j.kind === "upload" && <Progress value={j.progress * 100} />}
                </div>)) : <p className="text-muted-foreground text-sm">Nothing is running.</p>}
            </CardContent></Card>
        </div>
      </div>
      <RecordDialog id={open} onClose={() => setOpen(null)} />
    </>
  )
}
