import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { PageHeader } from "@/components/common"
import { WithHelp } from "@/components/help"
import { useAuth } from "@/auth"
import { api, type User } from "@/lib/api"
import { cap, dateTime } from "@/lib/format"

export function Users() {
  const qc = useQueryClient()
  const { user: me } = useAuth()
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users"), refetchInterval: 10000 })
  const change = useMutation({
    mutationFn: ({ id, ...body }: { id: number; status?: string; is_admin?: boolean }) => api(`/users/${id}`, { method: "PATCH", json: body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }), onError: (e) => toast.error(e.message),
  })
  const pending = users.data?.filter((u) => u.status === "pending").length ?? 0
  return (
    <>
      <PageHeader title="Users" description={pending ? `${pending} waiting for approval` : "Approve people and choose who administers the system"} help="users" />
      <Card><CardContent>
        <Table><TableHeader><TableRow><TableHead>User</TableHead><TableHead><WithHelp id="users.status">Status</WithHelp></TableHead><TableHead><WithHelp id="users.admin">Admin</WithHelp></TableHead><TableHead>Last sign-in</TableHead><TableHead /></TableRow></TableHeader>
          <TableBody>{users.data?.map((u) => (
            <TableRow key={u.id}>
              <TableCell><div className="flex items-center gap-3"><Avatar className="size-8"><AvatarImage src={u.picture} alt="" referrerPolicy="no-referrer" /><AvatarFallback>{u.name[0]?.toUpperCase()}</AvatarFallback></Avatar>
                <div><div className="font-medium">{u.name}</div><div className="text-muted-foreground text-xs">{u.email}</div></div></div></TableCell>
              <TableCell><Badge variant={u.status === "active" ? "secondary" : u.status === "pending" ? "outline" : "destructive"}>{cap(u.status)}</Badge>{u.owner && <Badge variant="outline" className="ml-2">Owner</Badge>}</TableCell>
              <TableCell><Switch checked={u.is_admin} disabled={u.id === me?.id || u.owner} onCheckedChange={(v) => change.mutate({ id: u.id, is_admin: v })} aria-label="Admin" /></TableCell>
              <TableCell className="text-muted-foreground">{dateTime(u.last_login)}</TableCell>
              <TableCell className="space-x-2 text-right">
                {u.status !== "active" && <Button size="sm" onClick={() => change.mutate({ id: u.id, status: "active" })}>Approve</Button>}
                {u.status !== "disabled" && u.id !== me?.id && !u.owner && <Button size="sm" variant="outline" onClick={() => change.mutate({ id: u.id, status: "disabled" })}>Disable</Button>}
              </TableCell>
            </TableRow>))}</TableBody></Table>
      </CardContent></Card>
    </>
  )
}
