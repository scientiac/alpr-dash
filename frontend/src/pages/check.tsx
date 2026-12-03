import { useEffect, useRef, useState } from "react"
import { Link, useSearchParams } from "react-router"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowLeft, ArrowRight, Ban, Check as CheckIcon, CheckCheck, ListChecks, Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { PageHeader, WatchBadge } from "@/components/common"
import { ExportMenu } from "@/components/export-menu"
import { Help } from "@/components/help"
import { useAuth } from "@/auth"
import { api, media, qs, type RecordRow } from "@/lib/api"
import { cap, dateTime, num, TYPES, typeColor, videoTime } from "@/lib/format"
import { cn } from "@/lib/utils"

const ALL = "__all"
const BATCH = 100
const FILTERS = ["show", "source", "status", "type", "job", "q", "since", "until", "watch"]
const VEHICLES = TYPES.filter((t) => t !== "unknown")
const COLOURS = ["white", "black", "silver", "grey", "red", "blue", "green", "yellow", "orange", "brown", "beige"]
const FIELDS = ["plate", "status", "vehicle_type", "colour", "make", "direction"] as const
type Field = (typeof FIELDS)[number]
type Values = Record<Field, string>
type Mark = "approved" | "fixed" | "unreadable" | "skipped" | "deleted" | "failed"
const MARK_STYLE: Record<Mark, string> = {
  approved: "border-emerald-500", fixed: "border-sky-500", unreadable: "border-amber-500",
  skipped: "border-muted-foreground/40 border-dashed", deleted: "border-destructive opacity-40", failed: "border-destructive",
}

/** Values the form starts with: the record as it is, with "requires review" turned into an approval. */
function initial(r: RecordRow): Values {
  const v = Object.fromEntries(FIELDS.map((f) => [f, (r[f] as string) ?? ""])) as Values
  if (v.status === "review" && v.plate) v.status = "recognized"
  return v
}

function Chips({ options, value, onChange, swatch }: { options: string[]; value: string; onChange: (v: string) => void; swatch?: (o: string) => string }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((o) => (
        <Button key={o} type="button" size="sm" variant={value === o ? "default" : "outline"} onClick={() => onChange(value === o ? "" : o)} className="h-7 px-2.5">
          {swatch && <span className="size-3 rounded-full border" style={{ background: swatch(o) }} />}{cap(o)}
        </Button>))}
    </div>
  )
}

function Section({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="grid gap-1.5">
      <div className="flex items-baseline justify-between gap-2"><span className="text-muted-foreground text-xs font-medium tracking-wide uppercase">{label}</span>
        {hint && <span className="text-muted-foreground truncate text-xs">{hint}</span>}</div>
      {children}
    </div>
  )
}

function Key({ children }: { children: React.ReactNode }) {
  return <kbd className="bg-muted text-muted-foreground rounded border px-1.5 py-0.5 font-mono text-[11px]">{children}</kbd>
}

/** The vehicle photo with the plate box drawn on it. */
function Photo({ r }: { r: RecordRow }) {
  const [size, setSize] = useState<{ src: string; w: number; h: number } | null>(null)
  const src = media(r.vehicle_image)
  const dims = size?.src === src ? size : null
  const box = r.plate_box && dims ? r.plate_box : null
  return (
    <div className="flex min-h-[40vh] items-center justify-center overflow-hidden rounded-lg bg-black">
      <div className="relative">
        <img src={src} alt="Vehicle" className="block max-h-[58vh] w-auto max-w-full"
          onLoad={(e) => setSize({ src, w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} />
        {box && dims && <div className="pointer-events-none absolute rounded-sm border-2 border-yellow-400 shadow-[0_0_0_9999px_rgba(0,0,0,0.25)]"
          style={{ left: `${(box[0] / dims.w) * 100}%`, top: `${(box[1] / dims.h) * 100}%`, width: `${((box[2] - box[0]) / dims.w) * 100}%`, height: `${((box[3] - box[1]) / dims.h) * 100}%` }} />}
      </div>
    </div>
  )
}

export function Check() {
  const [params, setParams] = useSearchParams()
  const f = Object.fromEntries(FILTERS.map((k) => [k, params.get(k) ?? ""]))
  const show = f.show || "no"
  const filters = { ...f, show: "", reviewed: show === "all" ? "" : show, sort: "oldest" }
  const set = (k: string, v: string) => setParams((p) => { if (v && v !== ALL) p.set(k, v); else p.delete(k); return p }, { replace: true })
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<string[]>("/sources") })
  const counts = useQuery({ queryKey: ["check-counts", filters], queryFn: async () => {
    const base = { ...filters, reviewed: "", limit: 1 }
    const [all, done] = await Promise.all([api<{ total: number }>(`/records?${qs(base)}`), api<{ total: number }>(`/records?${qs({ ...base, reviewed: "yes" })}`)])
    return { all: all.total, done: done.total }
  } })
  const total = counts.data?.all ?? 0
  const done = counts.data?.done ?? 0
  return (
    <>
      <PageHeader title="Check records" description="Confirm or correct what the models read, one vehicle at a time" help="check">
        <Button asChild variant="ghost"><Link to={`/records?${qs({ ...f, show: "", reviewed: show === "all" ? "" : show })}`}><ListChecks />Table view</Link></Button>
        <ExportMenu filters={{ ...filters, sort: "" }} />
      </PageHeader>
      <Card className="py-3"><CardContent className="flex flex-wrap items-center gap-2">
        <Select value={show} onValueChange={(v) => set("show", v === "no" ? "" : v)}><SelectTrigger className="w-40"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="no">Not checked</SelectItem><SelectItem value="yes">Already checked</SelectItem><SelectItem value="all">All records</SelectItem></SelectContent></Select>
        <Select value={f.status || ALL} onValueChange={(v) => set("status", v)}><SelectTrigger className="w-40"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All statuses</SelectItem><SelectItem value="review">Requires review</SelectItem><SelectItem value="recognized">Recognized</SelectItem><SelectItem value="unrecognized">Unrecognized</SelectItem></SelectContent></Select>
        <Select value={f.type || ALL} onValueChange={(v) => set("type", v)}><SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All types</SelectItem>{TYPES.map((t) => <SelectItem key={t} value={t === "unknown" ? "none" : t}>{cap(t)}</SelectItem>)}</SelectContent></Select>
        <Select value={f.source || ALL} onValueChange={(v) => set("source", v)}><SelectTrigger className="w-48"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All sources</SelectItem>{sources.data?.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent></Select>
        <div className="ml-auto flex min-w-56 flex-1 items-center gap-3 sm:max-w-sm">
          <Progress value={total ? (100 * done) / total : 0} className="flex-1" />
          <span className="text-muted-foreground text-sm whitespace-nowrap tabular-nums">{num(done)} / {num(total)} checked</span>
        </div>
      </CardContent></Card>
      <Queue key={JSON.stringify(filters)} filters={filters} show={show} />
    </>
  )
}

/** One record at a time from the records matching `filters`; remounted (fresh queue) when they change. */
function Queue({ filters, show }: { filters: Record<string, string>; show: string }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [queue, setQueue] = useState<RecordRow[]>([])
  const [more, setMore] = useState(true)
  const [loading, setLoading] = useState(true)
  const [idx, setIdx] = useState(0)
  const [marks, setMarks] = useState<Record<number, Mark>>({})
  const [edits, setEdits] = useState<Record<number, Values>>({})
  const [session, setSession] = useState(0)
  const plateRef = useRef<HTMLInputElement>(null)

  const [initialFilters] = useState(filters)
  const fetchPage = (offset: number) =>
    api<{ total: number; records: RecordRow[] }>(`/records?${qs({ ...initialFilters, limit: BATCH, offset })}`)
      .then((page) => {
        setQueue((q) => { const seen = new Set(q.map((x) => x.id)); return [...q, ...page.records.filter((x) => !seen.has(x.id))] })
        setMore(page.records.length === BATCH)
      })
      .catch((e: Error) => toast.error(e.message))
      .finally(() => setLoading(false))
  useEffect(() => { fetchPage(0) }, [])                // eslint-disable-line react-hooks/exhaustive-deps

  const r = queue[idx]
  const values = r ? edits[r.id] ?? initial(r) : null
  const setValue = (k: Field, v: string) => r && values && setEdits((e) => ({ ...e, [r.id]: { ...values, [k]: v } }))
  const changed = r && values ? FIELDS.filter((k) => k !== "status" && values[k] !== ((r[k] as string) ?? "")) : []

  const next = () => {
    const n = idx + 1
    if (n >= queue.length - 5 && more && !loading) {
      // Checked records leave the "not checked" list, so only the ones still unchecked count for the offset
      const offset = show === "no" ? queue.filter((q) => q.id !== r?.id && (!marks[q.id] || marks[q.id] === "skipped" || marks[q.id] === "failed")).length : queue.length
      setLoading(true)
      fetchPage(offset)
    }
    setIdx(Math.min(n, queue.length))
  }
  const prev = () => setIdx((i) => Math.max(0, i - 1))

  const save = (override?: Partial<Values>, mark?: Mark) => {
    if (!r || !values) return
    const v = { ...values, ...override }
    const body = Object.fromEntries(FIELDS.filter((k) => k === "status" || v[k] !== ((r[k] as string) ?? "")).map((k) => [k, v[k]]))
    const m: Mark = mark ?? (Object.keys(body).length > 1 ? "fixed" : "approved")
    setMarks((x) => ({ ...x, [r.id]: m }))
    setSession((n) => n + 1)
    const id = r.id
    api<RecordRow>(`/records/${id}`, { method: "PATCH", json: body })
      .then((saved) => {
        setQueue((q) => q.map((x) => (x.id === id ? saved : x)))
        setEdits((e) => { const { [id]: _, ...rest } = e; return rest })
        qc.invalidateQueries({ queryKey: ["check-counts"] })
        qc.invalidateQueries({ queryKey: ["records"] })
      })
      .catch((e: Error) => { setMarks((x) => ({ ...x, [id]: "failed" })); toast.error(`Record #${id}: ${e.message}`) })
    plateRef.current?.blur()
    next()
  }
  const unreadable = () => save({ plate: "", status: "unrecognized" }, "unreadable")
  const skip = () => { if (r && !marks[r.id]) setMarks((x) => ({ ...x, [r.id]: "skipped" })); next() }
  const remove = () => {
    if (!r || !confirm("Delete this record and its photos?")) return
    const id = r.id
    setMarks((x) => ({ ...x, [id]: "deleted" }))
    api(`/records/${id}`, { method: "DELETE" }).then(() => qc.invalidateQueries({ queryKey: ["check-counts"] })).catch((e: Error) => toast.error(e.message))
    next()
  }

  // Keyboard: Enter approves anywhere; the rest only when not typing
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      const typing = t.tagName === "INPUT" || t.tagName === "TEXTAREA"
      if (e.ctrlKey || e.metaKey || e.altKey || t.closest("[role=dialog],[role=listbox],[role=menu]")) return
      // Enter means "approve" even when a chip or button in the form has focus (preventDefault stops its click)
      if (e.key === "Enter" && (typing || t === document.body || t.tagName === "DIV" || t.closest("form"))) { e.preventDefault(); save(); return }
      if (e.key === "Escape" && typing) { t.blur(); return }
      if (e.key === "PageDown") { e.preventDefault(); skip(); return }
      if (e.key === "PageUp") { e.preventDefault(); prev(); return }
      if (typing) return
      const k = e.key.toLowerCase()
      if (k === "arrowright" || k === "j") skip()
      else if (k === "arrowleft" || k === "k") prev()
      else if (k === "e" || k === "/") { e.preventDefault(); plateRef.current?.focus(); plateRef.current?.select() }
      else if (k === "u") unreadable()
      else if (k === "i" || k === "o") setValue("direction", k === "i" ? "in" : "out")
      else if (/^[1-9]$/.test(k) && VEHICLES[Number(k) - 1]) setValue("vehicle_type", VEHICLES[Number(k) - 1])
      else if (k === "delete" && user?.is_admin) remove()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })

  const finished = !loading && queue.length > 0 && idx >= queue.length
  const strip = queue.slice(Math.max(0, idx - 4), Math.max(0, idx - 4) + 14)

  return (
    <>

      {loading && !queue.length ? <Skeleton className="h-[60vh]" /> : !queue.length || finished ? (
        <Card><CardContent className="grid place-items-center gap-3 py-16 text-center">
          <CheckCheck className="text-emerald-500 size-10" />
          <div className="text-lg font-medium">{queue.length ? "All done for these filters" : show === "no" ? "Nothing left to check" : "No records match"}</div>
          <p className="text-muted-foreground max-w-md text-sm">{session ? `You checked ${num(session)} records in this session. ` : ""}Export the checked records as training data to improve the models, or change the filters to check more.</p>
          <div className="flex gap-2">{queue.length > 0 && <Button variant="outline" onClick={prev}><ArrowLeft />Back to the last one</Button>}<ExportMenu filters={{ ...filters, sort: "" }} /></div>
        </CardContent></Card>
      ) : r && values && (
        <>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
            <Card className="py-4"><CardContent className="grid gap-3">
              <Photo r={r} />
              <div className="flex flex-wrap items-center gap-4">
                {r.plate_image ? <a href={media(r.plate_image)} target="_blank" rel="noreferrer" className="bg-muted overflow-hidden rounded-md border">
                  <img src={media(r.plate_image)} alt="Number plate" className="h-20 w-auto max-w-72 object-contain" /></a>
                  : <div className="text-muted-foreground grid h-20 w-48 place-items-center rounded-md border border-dashed text-xs">No plate photo</div>}
                <dl className="text-muted-foreground grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
                  <dt>Time</dt><dd className="text-foreground">{dateTime(r.time)}</dd>
                  <dt>Source</dt><dd className="text-foreground truncate">{r.source}{r.video_time != null && ` · ${videoTime(r.video_time)}`}</dd>
                  <dt>Reading</dt><dd className="text-foreground">{r.plate ? `${r.confidence}% from ${r.readings} frames` : "none"}</dd>
                  <dt>Record</dt><dd className="text-foreground">#{r.id}{r.reviewed_by && ` · checked by ${r.reviewed_by}`}</dd>
                </dl>
                <WatchBadge kind={r.watch} />
              </div>
              <div className="flex items-center gap-2 overflow-x-auto border-t pt-3 pb-1">
                <span className="text-muted-foreground shrink-0 text-xs tabular-nums">{idx + 1} of {num(queue.length)}{more ? "+" : ""} · {num(session)} this session</span>
                {strip.map((q) => {
                  const i = queue.indexOf(q)
                  return (
                    <button key={q.id} type="button" onClick={() => setIdx(i)} title={`#${q.id} ${q.plate || "unreadable"}`}
                      className={cn("bg-muted h-11 w-20 shrink-0 overflow-hidden rounded-md border-2 border-transparent", marks[q.id] && MARK_STYLE[marks[q.id]], i === idx && "ring-ring ring-2 ring-offset-2")}>
                      {q.plate_image ? <img src={media(q.plate_image)} alt="" loading="lazy" className="size-full object-contain" />
                        : <span className="font-mono text-[10px]">{q.plate || "–"}</span>}
                    </button>)
                })}
                <Help id="check.strip" />
              </div>
            </CardContent></Card>

            <Card className="py-4"><CardContent>
              <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save() }}>
                <Section label="Number plate" hint={r.original?.plate && r.original.plate !== values.plate ? `models read ${r.original.plate}` : undefined}>
                  <Input ref={plateRef} value={values.plate} onChange={(e) => setValue("plate", e.target.value)} placeholder="Unreadable"
                    className={cn("h-12 font-mono text-2xl tracking-widest md:text-2xl", changed.includes("plate") && "border-sky-500")} />
                </Section>
                <Section label="Status">
                  <div className="grid grid-cols-3 gap-1.5">
                    {([["recognized", "Correct"], ["review", "Unsure"], ["unrecognized", "Unreadable"]] as const).map(([s, label]) => (
                      <Button key={s} type="button" size="sm" variant={values.status === s ? "default" : "outline"} onClick={() => setValue("status", s)}>{label}</Button>))}
                  </div>
                </Section>
                <Section label="Vehicle type" hint="keys 1–5">
                  <Chips options={VEHICLES as unknown as string[]} value={values.vehicle_type} onChange={(v) => setValue("vehicle_type", v)} swatch={typeColor} />
                  <Input value={VEHICLES.includes(values.vehicle_type as never) ? "" : values.vehicle_type} onChange={(e) => setValue("vehicle_type", e.target.value.toLowerCase())}
                    placeholder="Other type (jeep, tempo, …)" className="h-8" />
                </Section>
                <Section label="Colour">
                  <Chips options={COLOURS} value={values.colour} onChange={(v) => setValue("colour", v)} swatch={(c) => c} />
                </Section>
                <div className="grid grid-cols-[1fr_auto] gap-3">
                  <Section label="Make"><Input value={values.make} onChange={(e) => setValue("make", e.target.value)} placeholder="e.g. Suzuki" className="h-8" /></Section>
                  <Section label="Direction">
                    <div className="flex gap-1">{([["in", "In"], ["out", "Out"], ["", "?"]] as const).map(([d, label]) => (
                      <Button key={d || "none"} type="button" size="sm" className="h-8 w-10" variant={values.direction === d ? "default" : "outline"} onClick={() => setValue("direction", d)}>{label}</Button>))}</div>
                  </Section>
                </div>
                <Button type="submit" size="lg" className="h-11 text-base">
                  {changed.length ? <><CheckIcon />Save fixes and next</> : <><CheckIcon />Approve and next</>}<Key>Enter</Key>
                </Button>
                <div className="grid grid-cols-3 gap-1.5">
                  <Button type="button" variant="outline" onClick={prev} disabled={idx === 0}><ArrowLeft />Back</Button>
                  <Button type="button" variant="outline" onClick={skip}>Skip<ArrowRight /></Button>
                  <Button type="button" variant="outline" onClick={unreadable}><Ban />Unreadable</Button>
                </div>
                <div className="flex items-center justify-between gap-2">
                  {changed.length ? <Button type="button" variant="ghost" size="sm" onClick={() => setEdits((e) => { const { [r.id]: _, ...rest } = e; return rest })}>Undo changes</Button> : <span />}
                  {user?.is_admin && <Button type="button" variant="ghost" size="sm" className="text-destructive" onClick={remove}><Trash2 />Delete record</Button>}
                </div>
                <div className="text-muted-foreground grid grid-cols-2 gap-x-3 gap-y-1 border-t pt-3 text-xs">
                  <span><Key>Enter</Key> approve / save</span><span><Key>E</Key> edit plate</span>
                  <span><Key>→</Key> skip <Key>←</Key> back</span><span><Key>U</Key> unreadable</span>
                  <span><Key>1</Key>–<Key>5</Key> vehicle type</span><span><Key>I</Key>/<Key>O</Key> in / out</span>
                  <span><Key>Esc</Key> stop typing</span>{user?.is_admin && <span><Key>Del</Key> delete</span>}
                </div>
              </form>
            </CardContent></Card>
          </div>

          {/* Preload the next photos so moving on is instant */}
          <div className="hidden">{queue.slice(idx + 1, idx + 4).map((q) => <img key={q.id} src={media(q.vehicle_image)} alt="" />)}</div>
        </>
      )}
    </>
  )
}
