import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { StatusBadge, TypeLabel, WatchBadge } from "@/components/common"
import { useAuth } from "@/auth"
import { Help } from "@/components/help"
import { api, media, type RecordRow } from "@/lib/api"
import { cap, dateTime, videoTime } from "@/lib/format"

export function RecordDialog({ id, onClose }: { id: number | null; onClose: () => void }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const { data: r } = useQuery({ queryKey: ["record", id], enabled: id != null, queryFn: () => api<RecordRow>(`/records/${id}`) })
  const [edit, setEdit] = useState<{ id: number; plate: string; status: string } | null>(null)
  const mine = edit && r && edit.id === r.id ? edit : null      // unsaved changes to this record
  const plate = mine ? mine.plate : r?.plate ?? ""
  const status = mine ? mine.status : r?.status ?? ""
  const setPlate = (v: string) => r && setEdit({ id: r.id, plate: v, status })
  const setStatus = (v: string) => r && setEdit({ id: r.id, plate, status: v })
  const done = () => { qc.invalidateQueries() }
  const fail = (e: Error) => toast.error(e.message)
  const save = useMutation({ mutationFn: () => api(`/records/${id}`, { method: "PATCH", json: { plate, status } }), onSuccess: () => { done(); onClose() }, onError: fail })
  const list = useMutation({ mutationFn: (kind: string) => api("/watchlist", { json: { plate: r!.plate, kind } }), onSuccess: done, onError: fail })
  const del = useMutation({ mutationFn: () => api(`/records/${id}`, { method: "DELETE" }), onSuccess: () => { done(); onClose() }, onError: fail })
  const rows: [string, React.ReactNode][] = r ? [
    ["Date and time", dateTime(r.time)], ["Video time", videoTime(r.video_time)], ["Source", r.source],
    ["Vehicle type", <TypeLabel key="type" type={r.vehicle_type} />], ["Tracking ID", r.track_id ? `#${r.track_id}` : "–"],
    ["Colour / make", [cap(r.colour), r.make].filter(Boolean).join(" · ") || "–"],
    ["Direction", r.direction === "in" ? "Incoming" : r.direction === "out" ? "Outgoing" : "–"],
    ["Confidence", r.plate ? `${r.confidence}% (${r.readings} readings)` : "–"],
    ["Model profile", r.profile || "–"], ["Checked by", r.reviewed_by ?? "Not checked"],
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
        {!r ? <Skeleton className="h-80" /> : (
          <div className="grid gap-4 md:grid-cols-[3fr_2fr]">
            <a href={media(r.vehicle_image)} target="_blank" rel="noreferrer" className="overflow-hidden rounded-lg bg-black">
              <img src={media(r.vehicle_image)} alt="Vehicle" className="max-h-[50vh] w-full object-contain" /></a>
            <div className="grid content-start gap-4">
              {r.plate_image && <a href={media(r.plate_image)} target="_blank" rel="noreferrer" className="bg-muted overflow-hidden rounded-lg">
                <img src={media(r.plate_image)} alt="Number plate" className="max-h-28 w-full object-contain" /></a>}
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
                {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd className="break-words">{v}</dd></div>)}
              </dl>
            </div>
          </div>)}
        {r && (
          <form className="flex flex-wrap items-end gap-3 border-t pt-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
            <div className="grid gap-1.5"><Label htmlFor="plate">Number plate</Label>
              <Input id="plate" value={plate} onChange={(e) => setPlate(e.target.value)} className="w-44 font-mono" /></div>
            <div className="grid gap-1.5"><Label>Status</Label>
              <Select value={status} onValueChange={setStatus}><SelectTrigger className="w-44"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="recognized">Recognized</SelectItem><SelectItem value="review">Requires review</SelectItem><SelectItem value="unrecognized">Unrecognized</SelectItem></SelectContent>
              </Select></div>
            <Button type="submit" disabled={save.isPending}>Save review</Button><Help id="record.review" className="self-center" />
            <div className="flex-1" />
            <Help id="record.lists" className="self-center" />
            <Button type="button" variant="outline" disabled={!r.plate} onClick={() => list.mutate("block")}>Blacklist</Button>
            <Button type="button" variant="outline" disabled={!r.plate} onClick={() => list.mutate("allow")}>Whitelist</Button>
            {user?.is_admin && <Button type="button" variant="destructive" onClick={() => confirm("Delete this record and its photos?") && del.mutate()}>Delete</Button>}
          </form>)}
      </DialogContent>
    </Dialog>
  )
}
