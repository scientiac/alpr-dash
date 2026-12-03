import { useRef, useState } from "react"
import { Link } from "react-router"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Film, Trash2, Upload as UploadIcon, X } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Empty, JobBadge, PageHeader } from "@/components/common"
import { useAuth } from "@/auth"
import { Help, WithHelp } from "@/components/help"
import { api, media, upload, type Job, type Profile } from "@/lib/api"
import { bytes, dateTime, videoTime } from "@/lib/format"

export function Uploads() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState<{ name: string; p: number } | null>(null)
  const [profile, setProfile] = useState("")
  const [watch, setWatch] = useState<Job | null>(null)
  const cfg = useQuery({ queryKey: ["config"], queryFn: () => api<{ max_upload_mb: number; video_exts: string[] }>("/config") })
  const profiles = useQuery({ queryKey: ["profiles"], queryFn: () => api<Profile[]>("/profiles") })
  const jobs = useQuery({ queryKey: ["jobs", "upload"], queryFn: () => api<Job[]>("/jobs?kind=upload&limit=100"), refetchInterval: 1500 })
  const act = useMutation({
    mutationFn: ({ id, what }: { id: number; what: "cancel" | "delete" }) =>
      what === "cancel" ? api(`/jobs/${id}/cancel`, { method: "POST" }) : api(`/jobs/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }), onError: (e) => toast.error(e.message),
  })

  async function send(files: FileList | File[]) {
    const exts = cfg.data?.video_exts ?? [], max = (cfg.data?.max_upload_mb ?? 2048) * 1048576
    for (const f of Array.from(files)) {
      const ext = "." + f.name.split(".").pop()!.toLowerCase()
      if (!exts.includes(ext)) { toast.error(`${f.name}: not a supported video type`); continue }
      if (f.size > max) { toast.error(`${f.name}: larger than ${cfg.data?.max_upload_mb} MB`); continue }
      const form = new FormData()
      form.append("file", f)
      if (profile) form.append("profile", profile)
      setBusy({ name: f.name, p: 0 })
      try {
        await upload("/uploads", form, (p) => setBusy({ name: f.name, p }))
        toast.success(`${f.name} uploaded and queued`)
      } catch (e) { toast.error(`${f.name}: ${(e as Error).message}`) }
      setBusy(null)
      qc.invalidateQueries({ queryKey: ["jobs"] })
    }
  }

  return (
    <>
      <PageHeader title="Uploads" description="Upload recorded traffic videos for processing" help="uploads">
        <Help id="uploads.profile" />
        <Select value={profile} onValueChange={setProfile}>
          <SelectTrigger className="w-64"><SelectValue placeholder="Model profile: default" /></SelectTrigger>
          <SelectContent>{profiles.data?.map((p) => <SelectItem key={p.id} value={String(p.id)}>{p.name}{p.is_default ? " (default)" : ""}</SelectItem>)}</SelectContent>
        </Select>
      </PageHeader>
      <Card className={over ? "border-primary bg-muted/50" : "border-dashed"}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files) }}>
        <CardContent className="flex flex-col items-center gap-3 py-6 text-center">
          {busy ? (<div className="grid w-full max-w-md gap-2 text-sm"><div className="truncate">{busy.name} — {busy.p < 1 ? `uploading ${Math.round(busy.p * 100)}%` : "checking the video…"}</div><Progress value={busy.p * 100} /></div>) : (<>
            <UploadIcon className="text-muted-foreground size-7" />
            <div><div className="flex items-center justify-center gap-1.5 font-medium">Drop traffic videos here<Help id="uploads.drop" /></div>
              <div className="text-muted-foreground text-sm">{cfg.data?.video_exts.map((e) => e.slice(1).toUpperCase()).join(", ")} · up to {cfg.data?.max_upload_mb} MB</div></div>
            <Button onClick={() => input.current?.click()}>Choose files</Button></>)}
          <input ref={input} type="file" multiple hidden accept={cfg.data?.video_exts.join(",")} onChange={(e) => { if (e.target.files) send(e.target.files); e.target.value = "" }} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Processing results</CardTitle><CardDescription>Progress of each upload; open its records or the <WithHelp id="jobs.video">annotated video</WithHelp></CardDescription></CardHeader>
        <CardContent>
          {!jobs.data?.length ? <Empty>No uploads yet</Empty> : (
            <Table><TableHeader><TableRow><TableHead>Video</TableHead><TableHead>Status</TableHead><TableHead className="w-40">Progress</TableHead>
              <TableHead className="text-right"><WithHelp id="jobs.speed">Speed</WithHelp></TableHead><TableHead className="text-right">Length</TableHead><TableHead className="text-right">Records</TableHead><TableHead /></TableRow></TableHeader>
              <TableBody>{jobs.data.map((j) => (
                <TableRow key={j.id}>
                  <TableCell className="max-w-72"><div className="truncate font-medium">{j.name}</div>
                    <div className="text-muted-foreground text-xs">{dateTime(j.created)} · {bytes(j.size)} · {j.profile} · {j.created_by ?? "–"}</div>
                    {j.error && <div className={j.status === "failed" ? "text-destructive text-xs" : "text-muted-foreground text-xs"}>{j.error}</div>}</TableCell>
                  <TableCell><JobBadge status={j.status} /></TableCell>
                  <TableCell><Progress value={j.progress * 100} /><span className="text-muted-foreground text-xs">{Math.round(j.progress * 100)}%</span></TableCell>
                  <TableCell className="text-right tabular-nums">{j.fps ? `${j.fps} fps` : "–"}</TableCell>
                  <TableCell className="text-right tabular-nums">{videoTime(j.duration)}</TableCell>
                  <TableCell className="text-right tabular-nums">{j.records ? <Link className="underline" to={`/records?job=${j.id}`}>{j.records}</Link> : 0}</TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {j.output && <Button size="sm" variant="outline" onClick={() => setWatch(j)}><Film />Video</Button>}
                    {!(user?.is_admin || j.created_by === user?.email) ? null : ["queued", "processing"].includes(j.status)
                      ? <Button size="sm" variant="ghost" onClick={() => act.mutate({ id: j.id, what: "cancel" })}><X />Cancel</Button>
                      : <Button size="icon" variant="ghost" aria-label="Delete job" onClick={() => confirm("Delete this job and its videos? Records stay.") && act.mutate({ id: j.id, what: "delete" })}><Trash2 /></Button>}
                  </TableCell>
                </TableRow>))}</TableBody></Table>)}
        </CardContent>
      </Card>
      <Dialog open={!!watch} onOpenChange={(o) => !o && setWatch(null)}>
        <DialogContent className="sm:max-w-4xl"><DialogHeader><DialogTitle>{watch?.name}</DialogTitle></DialogHeader>
          {watch && <video src={media(watch.output)} controls autoPlay className="w-full rounded-lg bg-black" />}</DialogContent>
      </Dialog>
    </>
  )
}
