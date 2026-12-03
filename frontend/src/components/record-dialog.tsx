import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { StatusBadge, WatchBadge } from "@/components/common"
import { useAuth } from "@/auth"
import { Help } from "@/components/help"
import { api, media, type RecordRow } from "@/lib/api"
import { cap, dateTime, videoTime } from "@/lib/format"

// Suggestions only: any value can be typed, e.g. a vehicle type the detector does not know
const TYPE_OPTIONS = ["car", "jeep", "van", "motorcycle", "scooter", "bus", "minibus", "truck", "tempo", "tractor"]
const COLOUR_OPTIONS = ["white", "black", "silver", "grey", "red", "blue", "green", "yellow", "orange", "brown", "beige"]
const FIELDS = ["plate", "status", "vehicle_type", "colour", "make", "direction"] as const
type Field = (typeof FIELDS)[number]
type Values = Record<Field, string>
const LABEL: Record<Field, string> = { plate: "Plate", status: "Status", vehicle_type: "Type", colour: "Colour", make: "Make", direction: "Direction" }

function TextField({ id, label, value, onChange, options, className }: {
  id: string; label: string; value: string; onChange: (v: string) => void; options?: string[]; className?: string
}) {
  return (
    <div className="grid gap-1.5"><Label htmlFor={id}>{label}</Label>
      <Input id={id} value={value} onChange={(e) => onChange(e.target.value)} list={options ? `${id}-list` : undefined} className={className} />
      {options && <datalist id={`${id}-list`}>{options.map((o) => <option key={o} value={o} />)}</datalist>}
    </div>
  )
}

export function RecordDialog({ id, onClose }: { id: number | null; onClose: () => void }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const { data: r } = useQuery({ queryKey: ["record", id], enabled: id != null, queryFn: () => api<RecordRow>(`/records/${id}`) })
  const [edit, setEdit] = useState<{ id: number; values: Values } | null>(null)
  const saved: Values | null = r ? Object.fromEntries(FIELDS.map((f) => [f, (r[f] as string) ?? ""])) as Values : null
  const values = edit && r && edit.id === r.id ? edit.values : saved      // unsaved changes to this record
  const set = (f: Field, v: string) => r && values && setEdit({ id: r.id, values: { ...values, [f]: v } })
  const changed = values && saved ? FIELDS.filter((f) => values[f] !== saved[f]) : []
  const done = () => { qc.invalidateQueries() }
  const fail = (e: Error) => toast.error(e.message)
  const save = useMutation({
    // Saving without changes still marks the record as checked by a person
    mutationFn: () => api(`/records/${id}`, { method: "PATCH", json: Object.fromEntries((changed.length ? changed : ["status"] as Field[]).map((f) => [f, values![f]])) }),
    onSuccess: () => { setEdit(null); done(); onClose() }, onError: fail,
  })
  const list = useMutation({ mutationFn: (kind: string) => api("/watchlist", { json: { plate: r!.plate, kind } }), onSuccess: done, onError: fail })
  const del = useMutation({ mutationFn: () => api(`/records/${id}`, { method: "DELETE" }), onSuccess: () => { done(); onClose() }, onError: fail })
  const corrected = r?.original ? FIELDS.filter((f) => (r.original![f] ?? "") !== ((r[f] as string) ?? "")) : []
  const rows: [string, React.ReactNode][] = r ? [
    ["Date and time", dateTime(r.time)], ["Video time", videoTime(r.video_time)], ["Source", r.source],
    ["Tracking ID", r.track_id ? `#${r.track_id}` : "–"],
    ["Confidence", r.plate ? `${r.confidence}% (${r.readings} readings)` : "–"],
    ["Model profile", r.profile || "–"],
    ["Checked by", r.reviewed_by ? `${r.reviewed_by}${r.reviewed_at ? `, ${dateTime(r.reviewed_at)}` : ""}` : "Not checked"],
  ] : []
  return (
    <Dialog open={id != null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="flex flex-wrap items-center gap-2">
            <span className="font-mono tracking-wider">{r?.plate || "Unreadable plate"}</span>
            {r && <StatusBadge status={r.status} />}<WatchBadge kind={r?.watch} />
          </DialogTitle>
          <DialogDescription>Record #{id}{r?.watch_note ? ` · ${r.watch_note}` : ""}</DialogDescription>
        </DialogHeader>
        {!r || !values ? <Skeleton className="h-80" /> : (<>
          <div className="grid gap-4 md:grid-cols-[3fr_2fr]">
            <a href={media(r.vehicle_image)} target="_blank" rel="noreferrer" className="overflow-hidden rounded-lg bg-black">
              <img src={media(r.vehicle_image)} alt="Vehicle" className="max-h-[50vh] w-full object-contain" /></a>
            <div className="grid content-start gap-4">
              {r.plate_image && <a href={media(r.plate_image)} target="_blank" rel="noreferrer" className="bg-muted overflow-hidden rounded-lg">
                <img src={media(r.plate_image)} alt="Number plate" className="max-h-28 w-full object-contain" /></a>}
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
                {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd className="break-words">{v}</dd></div>)}
              </dl>
              {corrected.length > 0 && (
                <p className="text-muted-foreground text-xs leading-relaxed">
                  <span className="font-medium">The models said:</span>{" "}
                  {corrected.map((f) => `${LABEL[f]} ${(r.original![f] as string) || "–"}`).join(" · ")}
                </p>)}
            </div>
          </div>
          <form className="grid gap-3 border-t pt-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
            <div className="flex items-center gap-1.5 text-sm font-medium">Correct this record<Help id="record.review" /></div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <TextField id="plate" label="Number plate" value={values.plate} onChange={(v) => set("plate", v)} className="font-mono" />
              <div className="grid gap-1.5"><Label>Status</Label>
                <Select value={values.status} onValueChange={(v) => set("status", v)}><SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="recognized">Recognized</SelectItem><SelectItem value="review">Requires review</SelectItem><SelectItem value="unrecognized">Unrecognized</SelectItem></SelectContent>
                </Select></div>
              <TextField id="vtype" label="Vehicle type" value={cap(values.vehicle_type)} onChange={(v) => set("vehicle_type", v.toLowerCase())} options={TYPE_OPTIONS.map(cap)} />
              <TextField id="colour" label="Colour" value={cap(values.colour)} onChange={(v) => set("colour", v.toLowerCase())} options={COLOUR_OPTIONS.map(cap)} />
              <TextField id="make" label="Make" value={values.make} onChange={(v) => set("make", v)} />
              <div className="grid gap-1.5"><Label>Direction</Label>
                <Select value={values.direction || "none"} onValueChange={(v) => set("direction", v === "none" ? "" : v)}><SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="in">Incoming</SelectItem><SelectItem value="out">Outgoing</SelectItem><SelectItem value="none">Unknown</SelectItem></SelectContent>
                </Select></div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" disabled={save.isPending}>{changed.length ? "Save corrections" : "Mark as checked"}</Button>
              {changed.length > 0 && <Button type="button" variant="ghost" onClick={() => setEdit(null)}>Undo changes</Button>}
              <div className="flex-1" />
              <Help id="record.lists" />
              <Button type="button" variant="outline" disabled={!r.plate} onClick={() => list.mutate("block")}>Blacklist</Button>
              <Button type="button" variant="outline" disabled={!r.plate} onClick={() => list.mutate("allow")}>Whitelist</Button>
              {user?.is_admin && <Button type="button" variant="destructive" onClick={() => confirm("Delete this record and its photos?") && del.mutate()}>Delete</Button>}
            </div>
          </form>
        </>)}
      </DialogContent>
    </Dialog>
  )
}
