import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { Empty, PageHeader } from "@/components/common"
import { LiveView } from "@/components/live-view"
import { Help, WithHelp } from "@/components/help"
import { useAuth } from "@/auth"
import { api, type Camera, type Job, type Profile } from "@/lib/api"
import { num } from "@/lib/format"

export function Live() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [pick, setPick] = useState<string>("")
  const [form, setForm] = useState({ name: "", url: "", profile: "" })
  const jobs = useQuery({ queryKey: ["jobs", "running"], queryFn: () => api<Job[]>("/jobs?limit=30"), refetchInterval: 1500,
    select: (j) => j.filter((x) => x.status === "processing") })
  const cams = useQuery({ queryKey: ["cameras"], queryFn: () => api<Camera[]>("/cameras"), refetchInterval: 3000 })
  const profiles = useQuery({ queryKey: ["profiles"], queryFn: () => api<Profile[]>("/profiles") })
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api<{ allow_testset: boolean }>("/settings") })
  const allowTestset = useMutation({
    mutationFn: (on: boolean) => api("/settings", { method: "PATCH", json: { allow_testset: on } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }), onError: (e) => toast.error(e.message),
  })
  const run = jobs.data ?? []
  const job = run.find((j) => String(j.id) === pick) ?? run[0] ?? null
  const refresh = () => qc.invalidateQueries({ queryKey: ["cameras"] })
  const fail = (e: Error) => toast.error(e.message)
  const toggle = useMutation({ mutationFn: (c: Camera) => api(`/cameras/${c.id}`, { method: "PATCH", json: { enabled: !c.enabled } }), onSuccess: refresh, onError: fail })
  const remove = useMutation({ mutationFn: (id: number) => api(`/cameras/${id}`, { method: "DELETE" }), onSuccess: refresh, onError: fail })
  const add = useMutation({
    mutationFn: () => api("/cameras", { json: { ...form, profile: form.profile ? Number(form.profile) : null } }),
    onSuccess: () => { setForm({ name: "", url: "", profile: "" }); refresh() }, onError: fail,
  })
  return (
    <>
      <PageHeader title="Live" description="Watch processing as it happens" help="live">
        <Select value={job ? String(job.id) : ""} onValueChange={setPick} disabled={!run.length}>
          <SelectTrigger className="w-72"><SelectValue placeholder="Nothing running" /></SelectTrigger>
          <SelectContent>{run.map((j) => <SelectItem key={j.id} value={String(j.id)}>{j.name}{j.kind === "camera" ? " (camera)" : ""}</SelectItem>)}</SelectContent>
        </Select>
      </PageHeader>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2 overflow-hidden p-0"><LiveView job={job} /></Card>
        <Card><CardHeader><CardTitle>Now</CardTitle><CardDescription>{job ? `${job.live.fps ?? job.fps ?? 0} fps` : "Idle"}</CardDescription></CardHeader>
          <CardContent className="grid gap-3 text-sm">
            {job ? (<>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
                <dt className="text-muted-foreground">Source</dt><dd className="truncate">{job.live.source ?? job.name}</dd>
                <dt className="text-muted-foreground">Vehicles in view</dt><dd>{num(job.live.vehicles)}</dd>
                <dt className="text-muted-foreground">Frames</dt><dd>{num(job.frames)}</dd>
                <dt className="text-muted-foreground">Records</dt><dd>{num(job.records)}</dd>
                {job.error && <><dt className="text-muted-foreground">Note</dt><dd>{job.error}</dd></>}
              </dl>
              <div className="flex flex-wrap gap-2">{job.live.active?.map((a) => <Badge key={a.id} variant="secondary" className="font-mono tracking-wider">{a.plate || "…"}</Badge>)}</div>
            </>) : <p className="text-muted-foreground">Upload a video or switch on a camera.</p>}
          </CardContent></Card>
      </div>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1.5"><CardTitle><WithHelp id="live.cameras">Cameras</WithHelp></CardTitle><CardDescription>Switch a camera on to process it continuously</CardDescription></div>
          {user?.is_admin && <label className="flex items-center gap-2 text-sm">
            <Switch checked={!!settings.data?.allow_testset} onCheckedChange={(v) => allowTestset.mutate(v)} aria-label="Allow testset://" />
            <WithHelp id="live.testset"><span className="font-mono text-xs">Allow testset://</span></WithHelp></label>}
        </CardHeader>
        <CardContent className="grid gap-4">
          {!cams.data?.length ? <Empty>No cameras yet</Empty> : cams.data.map((c) => (
            <div key={c.id} className="flex flex-wrap items-center gap-3 rounded-lg border p-3">
              <div className="min-w-0 flex-1"><div className="font-medium">{c.name}</div><div className="text-muted-foreground truncate text-xs">{c.url} · {c.profile ?? "default profile"}</div></div>
              {c.job ? <Badge variant="outline" className={c.job.error ? "text-amber-600" : "text-emerald-600"}>{c.job.error ? "Reconnecting" : c.job.frames ? "Running" : "Connecting"}</Badge> : <Badge variant="outline">Off</Badge>}
              {user?.is_admin && <><Switch checked={c.enabled} onCheckedChange={() => toggle.mutate(c)} aria-label={`Switch ${c.name}`} />
                <Button size="icon" variant="ghost" aria-label="Remove camera" onClick={() => confirm(`Remove ${c.name}?`) && remove.mutate(c.id)}><Trash2 /></Button></>}
            </div>))}
          {user?.is_admin && (
            <form className="grid gap-2 sm:grid-cols-[1fr_2fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
              <Input required placeholder="Name, e.g. Gate 1" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              <div className="relative"><Input required className="pr-8" placeholder="Stream address, e.g. rtsp://…" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} /><Help id="live.url" className="absolute top-2.5 right-2.5" /></div>
              <Select value={form.profile} onValueChange={(v) => setForm({ ...form, profile: v })}>
                <SelectTrigger aria-label="Model profile"><SelectValue placeholder="Default model profile" /></SelectTrigger>
                <SelectContent>{profiles.data?.map((p) => <SelectItem key={p.id} value={String(p.id)}>{p.name}</SelectItem>)}</SelectContent>
              </Select>
              <Button type="submit" disabled={add.isPending}>Add camera</Button>
            </form>)}
        </CardContent>
      </Card>
    </>
  )
}
