import { useState } from "react"
import { Link } from "react-router"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Empty, PageHeader, WatchBadge } from "@/components/common"
import { useAuth } from "@/auth"
import { api, type WatchEntry } from "@/lib/api"
import { dateTime, num } from "@/lib/format"

export function Watchlist() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [form, setForm] = useState({ plate: "", kind: "block", note: "" })
  const list = useQuery({ queryKey: ["watchlist"], queryFn: () => api<WatchEntry[]>("/watchlist") })
  const done = () => qc.invalidateQueries({ queryKey: ["watchlist"] })
  const add = useMutation({ mutationFn: () => api("/watchlist", { json: form }), onSuccess: () => { setForm({ ...form, plate: "", note: "" }); done() }, onError: (e) => toast.error(e.message) })
  const del = useMutation({ mutationFn: (id: number) => api(`/watchlist/${id}`, { method: "DELETE" }), onSuccess: done })
  return (
    <>
      <PageHeader title="Watchlist" description="Blacklisted plates raise an alert when they are recorded. Everyone can add plates; only admins can remove them." />
      <Card>
        <CardHeader><CardTitle>Add a plate</CardTitle><CardDescription>Spaces and look-alike characters (O/0, I/1) are ignored when matching</CardDescription></CardHeader>
        <CardContent><form className="grid gap-2 sm:grid-cols-[1fr_10rem_2fr_auto]" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
          <Input required className="font-mono" placeholder="Plate number" value={form.plate} onChange={(e) => setForm({ ...form, plate: e.target.value })} />
          <Select value={form.kind} onValueChange={(v) => setForm({ ...form, kind: v })}><SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="block">Blacklist</SelectItem><SelectItem value="allow">Whitelist</SelectItem></SelectContent></Select>
          <Input placeholder="Note (optional)" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
          <Button type="submit">Add</Button></form></CardContent>
      </Card>
      <Card><CardContent>
        {!list.data?.length ? <Empty>The watchlist is empty</Empty> : (
          <Table><TableHeader><TableRow><TableHead>Plate</TableHead><TableHead>List</TableHead><TableHead>Note</TableHead><TableHead className="text-right">Times seen</TableHead><TableHead>Last seen</TableHead><TableHead /></TableRow></TableHeader>
            <TableBody>{list.data.map((w) => (
              <TableRow key={w.id}>
                <TableCell className="font-mono font-semibold tracking-wider">{w.plate}</TableCell><TableCell><WatchBadge kind={w.kind} /></TableCell>
                <TableCell className="text-muted-foreground">{w.note}</TableCell>
                <TableCell className="text-right tabular-nums">{w.seen ? <Link className="underline" to={`/records?q=${encodeURIComponent(w.plate)}`}>{num(w.seen)}</Link> : 0}</TableCell>
                <TableCell>{w.last_seen ? dateTime(w.last_seen) : "never"}</TableCell>
                <TableCell className="text-right">{user?.is_admin && <Button size="icon" variant="ghost" aria-label="Remove" onClick={() => del.mutate(w.id)}><Trash2 /></Button>}</TableCell>
              </TableRow>))}</TableBody></Table>)}
      </CardContent></Card>
    </>
  )
}
