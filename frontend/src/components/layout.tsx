import { useEffect, useRef } from "react"
import { NavLink, Outlet, useLocation, useNavigate } from "react-router"
import { useQuery } from "@tanstack/react-query"
import { useTheme } from "@/lib/theme"
import { BarChart3, Boxes, Camera, LayoutDashboard, ListChecks, LogOut, Moon, ScanLine, ShieldAlert, Sun, Upload, Users } from "lucide-react"
import { toast } from "sonner"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Separator } from "@/components/ui/separator"
import { Sidebar, SidebarContent, SidebarGroup, SidebarGroupLabel, SidebarHeader, SidebarInset, SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { useAuth } from "@/auth"
import { api, type RecordRow } from "@/lib/api"

const MAIN = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/live", label: "Live", icon: Camera },
  { to: "/uploads", label: "Uploads", icon: Upload },
  { to: "/records", label: "Traffic records", icon: ListChecks },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/watchlist", label: "Watchlist", icon: ShieldAlert },
]
const ADMIN = [{ to: "/models", label: "Models", icon: Boxes }, { to: "/users", label: "Users", icon: Users }]

function Nav({ items, label }: { items: typeof MAIN; label: string }) {
  const { pathname } = useLocation()
  return (
    <SidebarGroup><SidebarGroupLabel>{label}</SidebarGroupLabel><SidebarMenu>
      {items.map((i) => (
        <SidebarMenuItem key={i.to}>
          <SidebarMenuButton asChild isActive={i.to === "/" ? pathname === "/" : pathname.startsWith(i.to)} tooltip={i.label}>
            <NavLink to={i.to}><i.icon /><span>{i.label}</span></NavLink>
          </SidebarMenuButton>
        </SidebarMenuItem>))}
    </SidebarMenu></SidebarGroup>
  )
}

/** Raises a toast when a blacklisted plate is recorded. */
function Alerts() {
  const nav = useNavigate()
  const last = useRef<number | null>(null)
  const { data } = useQuery({
    queryKey: ["alerts"], refetchInterval: 3000,
    queryFn: () => api<{ latest: number; alerts: RecordRow[] }>(`/alerts?after=${last.current ?? 0}`),
  })
  useEffect(() => {
    if (!data) return
    if (last.current !== null)
      for (const r of data.alerts)
        toast.error(`Blacklisted plate ${r.plate}`, { description: `${r.source}${r.watch_note ? " · " + r.watch_note : ""}`, duration: 15000,
          action: { label: "Open", onClick: () => nav(`/records?open=${r.id}`) } })
    last.current = data.latest
  }, [data, nav])
  return null
}

export function Layout() {
  const { user, signOut } = useAuth()
  const { resolvedTheme, setTheme } = useTheme()
  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          <div className="flex items-center gap-2 px-1 py-1.5">
            <div className="bg-primary text-primary-foreground flex size-8 shrink-0 items-center justify-center rounded-lg"><ScanLine className="size-4" /></div>
            <div className="grid text-sm leading-tight group-data-[collapsible=icon]:hidden"><span className="font-semibold">Plate Recognition</span><span className="text-muted-foreground text-xs">Traffic records</span></div>
          </div>
        </SidebarHeader>
        <SidebarContent><Nav items={MAIN} label="Monitor" />{user?.is_admin && <Nav items={ADMIN} label="Admin" />}</SidebarContent>
      </Sidebar>
      <SidebarInset>
        <header className="bg-background/80 sticky top-0 z-20 flex h-14 items-center gap-2 border-b px-4 backdrop-blur">
          <SidebarTrigger /><Separator orientation="vertical" className="mr-1 h-5" />
          <div className="flex-1" />
          <Button variant="ghost" size="icon" aria-label="Toggle theme" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
            {resolvedTheme === "dark" ? <Sun /> : <Moon />}
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger asChild><Button variant="ghost" size="icon" className="rounded-full" aria-label="Account">
              <Avatar className="size-8"><AvatarImage src={user?.picture} /><AvatarFallback>{user?.name?.[0]?.toUpperCase()}</AvatarFallback></Avatar>
            </Button></DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuLabel className="font-normal"><div className="font-medium">{user?.name}</div><div className="text-muted-foreground text-xs">{user?.email}</div></DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={signOut}><LogOut />Sign out</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </header>
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 p-4 md:p-6"><Outlet /></main>
      </SidebarInset>
      <Alerts />
    </SidebarProvider>
  )
}
