import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Pencil, Plus, Trash2, Upload } from "lucide-react"
import { toast } from "sonner"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { PageHeader } from "@/components/common"
import { Help, WithHelp } from "@/components/help"
import { api, upload, type ModelInfo, type Profile } from "@/lib/api"

const KINDS = [["plate_detector", "Plate detector"], ["ocr", "OCR"], ["vehicle_detector", "Vehicle detector"], ["vehicle_attributes", "Colour / make (optional)"]] as const
const FIELD = { plate_detector: "plate_detector", ocr: "ocr", vehicle_detector: "vehicle_detector", vehicle_attributes: "attributes" } as const
const NONE = "__none"
type Draft = Omit<Profile, "id"> & { id?: number }
const blank: Draft = { name: "", description: "", plate_detector: "", ocr: "", vehicle_detector: "", attributes: "", is_default: false }

export function Models() {
  const qc = useQueryClient()
  const models = useQuery({ queryKey: ["models"], queryFn: () => api<ModelInfo[]>("/models") })
  const profiles = useQuery({ queryKey: ["profiles"], queryFn: () => api<Profile[]>("/profiles") })
  const [draft, setDraft] = useState<Draft | null>(null)
  const [pkg, setPkg] = useState<{ file: File | null; slug: string; p: number | null }>({ file: null, slug: "", p: null })
  const done = () => qc.invalidateQueries()
  const fail = (e: Error) => toast.error(e.message)
  const save = useMutation({ mutationFn: (d: Draft) => d.id ? api(`/profiles/${d.id}`, { method: "PUT", json: d }) : api("/profiles", { json: d }),
    onSuccess: () => { setDraft(null); done() }, onError: fail })
  const delProfile = useMutation({ mutationFn: (id: number) => api(`/profiles/${id}`, { method: "DELETE" }), onSuccess: done, onError: fail })
  const delModel = useMutation({ mutationFn: (slug: string) => api(`/models/${slug}`, { method: "DELETE" }), onSuccess: done, onError: fail })
  async function install(e: React.FormEvent) {
    e.preventDefault()
    const form = new FormData()
    form.append("file", pkg.file!)
    form.append("slug", pkg.slug)
    try { await upload("/models", form, (p) => setPkg((x) => ({ ...x, p }))); toast.success("Model installed"); setPkg({ file: null, slug: "", p: null }); done() }
    catch (err) { toast.error((err as Error).message); setPkg((x) => ({ ...x, p: null })) }
  }
  const of = (kind: string) => models.data?.filter((m) => m.kind === kind) ?? []
  return (
    <>
      <PageHeader title="Models" description="Choose and compare the recognition models" help="models">
        <Button onClick={() => setDraft({ ...blank })}><Plus />New profile</Button>
      </PageHeader>
      <Card>
        <CardHeader><CardTitle><WithHelp id="models.profiles">Profiles</WithHelp></CardTitle><CardDescription>Sets of models used together, e.g. one per country</CardDescription></CardHeader>
        <CardContent><Table><TableHeader><TableRow><TableHead>Profile</TableHead>{KINDS.map(([, l]) => <TableHead key={l}>{l}</TableHead>)}<TableHead /></TableRow></TableHeader>
          <TableBody>{profiles.data?.map((p) => (
            <TableRow key={p.id}>
              <TableCell><div className="font-medium">{p.name} {p.is_default && <Badge variant="secondary">default</Badge>}</div><div className="text-muted-foreground text-xs">{p.description}</div></TableCell>
              <TableCell className="text-xs">{p.plate_detector}</TableCell><TableCell className="text-xs">{p.ocr}</TableCell>
              <TableCell className="text-xs">{p.vehicle_detector}</TableCell><TableCell className="text-xs">{p.attributes || "–"}</TableCell>
              <TableCell className="text-right whitespace-nowrap"><Button size="icon" variant="ghost" aria-label="Edit" onClick={() => setDraft(p)}><Pencil /></Button>
                <Button size="icon" variant="ghost" aria-label="Delete" disabled={p.is_default} onClick={() => confirm(`Delete profile ${p.name}?`) && delProfile.mutate(p.id)}><Trash2 /></Button></TableCell>
            </TableRow>))}</TableBody></Table></CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle><WithHelp id="models.kinds">Installed models</WithHelp></CardTitle><CardDescription>Models available to profiles</CardDescription></CardHeader>
        <CardContent className="grid gap-4">
          <Table><TableHeader><TableRow><TableHead>Model</TableHead><TableHead>Kind</TableHead><TableHead>Language</TableHead><TableHead>Licence</TableHead><TableHead>Used by</TableHead><TableHead /></TableRow></TableHeader>
            <TableBody>{models.data?.map((m) => (
              <TableRow key={m.slug}>
                <TableCell><div className="font-medium">{m.name}</div><div className="text-muted-foreground text-xs">{m.slug} · {m.adapter} · {m.builtin ? "built-in" : `uploaded${m.uploaded_by ? ` by ${m.uploaded_by}` : ""}`}</div></TableCell>
                <TableCell>{KINDS.find(([k]) => k === m.kind)?.[1]}</TableCell><TableCell>{m.language || "–"}</TableCell>
                <TableCell className="max-w-56 text-xs whitespace-normal">{m.licence}</TableCell><TableCell className="text-xs whitespace-normal">{m.profiles.join(", ") || "–"}</TableCell>
                <TableCell className="text-right"><Button size="icon" variant="ghost" aria-label="Delete model" disabled={m.builtin || m.profiles.length > 0} title={m.builtin ? "Built-in models cannot be deleted" : m.profiles.length ? "Used by a profile" : undefined}
                  onClick={() => confirm(`Delete model ${m.slug}?`) && delModel.mutate(m.slug)}><Trash2 /></Button></TableCell>
              </TableRow>))}</TableBody></Table>
          <form onSubmit={install} className="grid gap-2 border-t pt-4 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
            <div className="grid gap-1.5"><Label htmlFor="slug">New model name</Label><Input id="slug" required placeholder="ocr-devanagari-v1" value={pkg.slug} onChange={(e) => setPkg({ ...pkg, slug: e.target.value })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="pkg" className="gap-1.5">Model package (.zip)<Help id="models.install" /></Label><Input id="pkg" type="file" accept=".zip" required onChange={(e) => setPkg({ ...pkg, file: e.target.files?.[0] ?? null })} /></div>
            <Button type="submit" disabled={pkg.p !== null}><Upload />{pkg.p !== null ? `${Math.round(pkg.p * 100)}%` : "Install"}</Button>
          </form>
        </CardContent>
      </Card>
      <Dialog open={!!draft} onOpenChange={(o) => !o && setDraft(null)}>
        <DialogContent><DialogHeader><DialogTitle>{draft?.id ? "Edit profile" : "New profile"}</DialogTitle><DialogDescription>Choose one model of each kind <Help id="models.kinds" /></DialogDescription></DialogHeader>
          {draft && (<form id="profile" className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(draft) }}>
            <div className="grid gap-1.5"><Label htmlFor="pname">Name</Label><Input id="pname" required value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="pdesc">Description</Label><Input id="pdesc" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></div>
            {KINDS.map(([kind, l]) => { const field = FIELD[kind]; return (
              <div key={kind} className="grid gap-1.5"><Label>{l}</Label>
                <Select value={draft[field] || (kind === "vehicle_attributes" ? NONE : "")} onValueChange={(v) => setDraft({ ...draft, [field]: v === NONE ? "" : v })}>
                  <SelectTrigger><SelectValue placeholder="Choose a model" /></SelectTrigger>
                  <SelectContent>{kind === "vehicle_attributes" && <SelectItem value={NONE}>None</SelectItem>}
                    {of(kind).map((m) => <SelectItem key={m.slug} value={m.slug}>{m.name}</SelectItem>)}</SelectContent></Select></div>) })}
            <label className="flex items-center gap-2 text-sm"><Switch checked={draft.is_default} onCheckedChange={(v) => setDraft({ ...draft, is_default: v })} />Default profile</label>
          </form>)}
          <DialogFooter><Button variant="outline" onClick={() => setDraft(null)}>Cancel</Button><Button type="submit" form="profile" disabled={save.isPending}>Save</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
