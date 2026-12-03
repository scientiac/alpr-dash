import { useEffect, useState } from "react"
import { useSearchParams } from "react-router"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { ChevronDown, Download, Search, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Empty, PageHeader, StatusBadge, TypeLabel, WatchBadge } from "@/components/common"
import { RecordDialog } from "@/components/record-dialog"
import { Help, WithHelp } from "@/components/help"
import { api, download, media, qs, type RecordRow, type Similar } from "@/lib/api"
import { toast } from "sonner"
import { cap, dateTime, num, TYPES, videoTime } from "@/lib/format"

const PAGE = 50
const ALL = "__all"

export function Records() {
  const [params, setParams] = useSearchParams()
  const f = Object.fromEntries(["q", "type", "status", "source", "job", "since", "until", "sort", "watch", "reviewed"].map((k) => [k, params.get(k) ?? ""]))
  const page = Number(params.get("page") ?? 0)
  const [q, setQ] = useState(f.q)
  const set = (k: string, v: string) => setParams((p) => { if (v && v !== ALL) p.set(k, v); else p.delete(k); p.delete("page"); return p }, { replace: true })
  useEffect(() => { const t = setTimeout(() => q !== f.q && set("q", q), 300); return () => clearTimeout(t) })   // debounce search
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<string[]>("/sources") })
  const data = useQuery({ queryKey: ["records", f, page], placeholderData: keepPreviousData, refetchInterval: 5000,
    queryFn: () => api<{ total: number; records: RecordRow[] }>(`/records?${qs({ ...f, limit: PAGE, offset: page * PAGE })}`) })
  const similar = useQuery({ queryKey: ["similar", f], enabled: f.q.trim().length >= 2,
    queryFn: () => api<Similar[]>(`/records/similar?${qs(f)}`) })
  const norm = (t: string) => t.replace(/[^\p{L}\p{N}\p{M}]/gu, "").toUpperCase()
  const exact = data.data?.records.some((r) => r.plate && norm(r.plate) === norm(f.q)) ?? false
  const open = params.get("open")
  const total = data.data?.total ?? 0
  return (
    <>
      <PageHeader title="Traffic records" description="Every vehicle recorded, with its evidence photos" help="records">
        <Help id="records.export" />
        <DropdownMenu>
          <DropdownMenuTrigger asChild><Button variant="outline"><Download />Export<ChevronDown /></Button></DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuItem asChild><a href={`/api/records/export.csv?${qs(f)}`}>Records as CSV</a></DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuLabel className="text-muted-foreground flex items-center gap-1.5 text-xs font-normal">Training data (zip)<Help id="records.training" /></DropdownMenuLabel>
            <DropdownMenuItem onSelect={() => download(`/records/export-training.zip?${qs(f)}`).catch((e) => toast.error(e.message))}>From checked records</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => download(`/records/export-training.zip?${qs({ ...f, include: "all" })}`).catch((e) => toast.error(e.message))}>From all matching records</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </PageHeader>
      <Card className="sticky top-14 z-10 py-3"><CardContent className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64"><Search className="text-muted-foreground absolute top-2.5 left-2.5 size-4" />
          <Input className="pr-8 pl-8" placeholder="Search plate…" value={q} onChange={(e) => setQ(e.target.value)} /><Help id="records.search" className="absolute top-2.5 right-2.5" /></div>
        <Select value={f.type || ALL} onValueChange={(v) => set("type", v)}><SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All types</SelectItem>{TYPES.map((t) => <SelectItem key={t} value={t === "unknown" ? "none" : t}>{cap(t)}</SelectItem>)}</SelectContent></Select>
        <Select value={f.status || ALL} onValueChange={(v) => set("status", v)}><SelectTrigger className="w-44"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All statuses</SelectItem><SelectItem value="recognized">Recognized</SelectItem><SelectItem value="review">Requires review</SelectItem><SelectItem value="unrecognized">Unrecognized</SelectItem></SelectContent></Select>
        <Select value={f.source || ALL} onValueChange={(v) => set("source", v)}><SelectTrigger className="w-48"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All sources</SelectItem>{sources.data?.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent></Select>
        <Input type="datetime-local" className="w-auto" aria-label="From" value={f.since} onChange={(e) => set("since", e.target.value)} />
        <Input type="datetime-local" className="w-auto" aria-label="To" value={f.until} onChange={(e) => set("until", e.target.value)} />
        <Select value={f.sort || "newest"} onValueChange={(v) => set("sort", v === "newest" ? "" : v)}><SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="newest">Newest first</SelectItem><SelectItem value="oldest">Oldest first</SelectItem></SelectContent></Select>
        <Select value={f.reviewed || ALL} onValueChange={(v) => set("reviewed", v)}><SelectTrigger className="w-40" aria-label="Checked by a person"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>Checked or not</SelectItem><SelectItem value="yes">Checked</SelectItem><SelectItem value="no">Not checked</SelectItem></SelectContent></Select>
        <Help id="records.checked" />
        {f.job && <Button variant="secondary" size="sm" onClick={() => set("job", "")}>Job #{f.job}<X /></Button>}
        <Button variant="ghost" onClick={() => { setQ(""); setParams({}) }}>Clear</Button>
      </CardContent></Card>
      <Card><CardContent>
        {!data.data?.records.length ? <Empty>{data.isLoading ? "Loading…" : "No records match"}</Empty> : (
          <Table><TableHeader><TableRow>
            <TableHead>Date and time</TableHead><TableHead>Number plate</TableHead><TableHead>Vehicle type</TableHead>
            <TableHead className="text-right"><WithHelp id="records.videotime">Video time</WithHelp></TableHead><TableHead className="text-right"><WithHelp id="records.confidence">Confidence</WithHelp></TableHead>
            <TableHead>Plate image</TableHead><TableHead>Vehicle image</TableHead><TableHead><WithHelp id="records.status">Status</WithHelp></TableHead></TableRow></TableHeader>
            <TableBody>{data.data.records.map((r) => (
              <TableRow key={r.id} className="cursor-pointer" onClick={() => set("open", String(r.id))}>
                <TableCell><div className="tabular-nums">{dateTime(r.time)}</div><div className="text-muted-foreground max-w-48 truncate text-xs">{r.source}</div></TableCell>
                <TableCell>{r.plate ? <div className="flex items-center gap-2"><span className="font-mono font-semibold tracking-wider">{r.plate}</span><WatchBadge kind={r.watch} /></div>
                  : <span className="text-muted-foreground">Not readable</span>}</TableCell>
                <TableCell><TypeLabel type={r.vehicle_type} />{r.track_id && <span className="text-muted-foreground text-xs"> #{r.track_id}</span>}
                  <div className="text-muted-foreground text-xs">{[cap(r.colour), r.make, r.direction && (r.direction === "in" ? "incoming" : "outgoing")].filter(Boolean).join(" · ")}</div></TableCell>
                <TableCell className="text-right tabular-nums">{videoTime(r.video_time)}</TableCell>
                <TableCell className="text-right tabular-nums">{r.plate ? `${r.confidence}%` : "–"}</TableCell>
                <TableCell>{r.plate_image ? <img src={media(r.plate_image)} alt="" loading="lazy" className="bg-muted h-8 max-w-28 rounded object-contain" /> : "–"}</TableCell>
                <TableCell><img src={media(r.vehicle_image)} alt="" loading="lazy" className="bg-muted h-11 w-20 rounded object-cover" /></TableCell>
                <TableCell><StatusBadge status={r.status} />{r.reviewed_by && <div className="text-muted-foreground text-xs">checked</div>}</TableCell>
              </TableRow>))}</TableBody></Table>)}
        <div className="text-muted-foreground flex items-center justify-between pt-4 text-sm">
          <span>{total ? `${num(page * PAGE + 1)}–${num(Math.min(total, (page + 1) * PAGE))} of ${num(total)}` : "0 records"}</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={page === 0} onClick={() => setParams((p) => { p.set("page", String(page - 1)); return p })}>Previous</Button>
            <Button variant="outline" size="sm" disabled={(page + 1) * PAGE >= total} onClick={() => setParams((p) => { p.set("page", String(page + 1)); return p })}>Next</Button>
          </div>
        </div>
      </CardContent></Card>
      {f.q.trim().length >= 2 && !exact && !!similar.data?.length && (
        <Card>
          <CardContent className="grid gap-3">
            <div className="flex items-center gap-1.5 font-medium">No exact match for “{f.q}”. Closest plates<Help id="records.similar" /></div>
            <Table><TableHeader><TableRow><TableHead>Number plate</TableHead><TableHead className="text-right">Likeness</TableHead>
              <TableHead className="text-right">Seen</TableHead><TableHead>Last seen</TableHead><TableHead>Vehicle</TableHead><TableHead>Plate image</TableHead><TableHead /></TableRow></TableHeader>
              <TableBody>{similar.data.map((s) => (
                <TableRow key={s.record.id} className="cursor-pointer" onClick={() => set("open", String(s.record.id))}>
                  <TableCell className="font-mono font-semibold tracking-wider">{s.record.plate}</TableCell>
                  <TableCell className="text-right tabular-nums">{Math.round(s.score * 100)}%</TableCell>
                  <TableCell className="text-right tabular-nums">{num(s.count)}×</TableCell>
                  <TableCell className="tabular-nums">{dateTime(s.last_seen)}</TableCell>
                  <TableCell><TypeLabel type={s.record.vehicle_type} /><span className="text-muted-foreground text-xs"> {[cap(s.record.colour), s.record.make].filter(Boolean).join(" · ")}</span></TableCell>
                  <TableCell>{s.record.plate_image ? <img src={media(s.record.plate_image)} alt="" loading="lazy" className="bg-muted h-8 max-w-28 rounded object-contain" /> : "–"}</TableCell>
                  <TableCell className="text-right"><Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setQ(s.record.plate); set("q", s.record.plate) }}>All records</Button></TableCell>
                </TableRow>))}</TableBody></Table>
          </CardContent>
        </Card>)}
      <RecordDialog id={open ? Number(open) : null} onClose={() => set("open", "")} />
    </>
  )
}
