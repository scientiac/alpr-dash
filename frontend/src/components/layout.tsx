import { useEffect, useRef } from "react"
import { NavLink, Outlet, useLocation, useNavigate } from "react-router"
import { useQuery } from "@tanstack/react-query"
import { useTheme } from "@/lib/theme"
import { BarChart3, Boxes, Camera, ChevronsUpDown, ClipboardCheck, LayoutDashboard, ListChecks, LogOut, Moon, ScanLine, ShieldAlert, Sun, Upload, Users } from "lucide-react"
import { toast } from "sonner"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupLabel, SidebarHeader, SidebarInset, SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarProvider, SidebarRail, SidebarTrigger, useSidebar } from "@/components/ui/sidebar"
import { useAuth } from "@/auth"
import { api, type RecordRow } from "@/lib/api"

const MAIN = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/live", label: "Live", icon: Camera },
  { to: "/uploads", label: "Uploads", icon: Upload },
  { to: "/records", label: "Traffic records", icon: ListChecks },
  { to: "/check", label: "Check records", icon: ClipboardCheck },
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

function UserMenu() {
  const { user, signOut } = useAuth()
  const { resolvedTheme, setTheme } = useTheme()
  const { isMobile } = useSidebar()
  return (
    <SidebarMenu><SidebarMenuItem>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <SidebarMenuButton size="lg" className="data-[state=open]:bg-sidebar-accent">
            <Avatar className="size-8 rounded-lg"><AvatarImage src={user?.picture} alt="" referrerPolicy="no-referrer" />
              <AvatarFallback className="rounded-lg">{user?.name?.[0]?.toUpperCase()}</AvatarFallback></Avatar>
            <div className="grid flex-1 text-left text-sm leading-tight"><span className="truncate font-medium">{user?.name}</span>
              <span className="text-muted-foreground truncate text-xs">{user?.email}</span></div>
            <ChevronsUpDown className="ml-auto size-4" />
          </SidebarMenuButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent side={isMobile ? "bottom" : "right"} align="end" sideOffset={6} className="w-60">
          <DropdownMenuLabel className="font-normal">
            <div className="font-medium">{user?.name}</div><div className="text-muted-foreground text-xs">{user?.email}</div>
            <div className="text-muted-foreground mt-1 text-xs">{user?.is_admin ? "Admin" : "Member"}</div>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
            {resolvedTheme === "dark" ? <Sun /> : <Moon />}{resolvedTheme === "dark" ? "Light theme" : "Dark theme"}</DropdownMenuItem>
          <DropdownMenuItem onClick={signOut}><LogOut />Sign out</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem></SidebarMenu>
  )
}

export function Layout() {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const { resolvedTheme, setTheme } = useTheme()
  const page = [...MAIN, ...ADMIN].find((i) => (i.to === "/" ? pathname === "/" : pathname.startsWith(i.to)))
  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader className="h-14 justify-center border-b">
          <SidebarMenu><SidebarMenuItem>
            <SidebarMenuButton asChild tooltip="Plate Recognition" className="h-10 group-data-[collapsible=icon]:p-0!">
              <NavLink to="/">
                <div className="bg-primary text-primary-foreground flex aspect-square size-8 shrink-0 items-center justify-center rounded-lg"><ScanLine className="size-4" /></div>
                <div className="grid flex-1 text-left text-sm leading-tight"><span className="truncate font-semibold">Plate Recognition</span>
                  <span className="text-muted-foreground truncate text-xs">Traffic records</span></div>
              </NavLink>
            </SidebarMenuButton>
          </SidebarMenuItem></SidebarMenu>
        </SidebarHeader>
        <SidebarContent><Nav items={MAIN} label="Monitor" />{user?.is_admin && <Nav items={ADMIN} label="Admin" />}</SidebarContent>
        <SidebarFooter className="border-t"><UserMenu /></SidebarFooter>
        <SidebarRail />
      </Sidebar>
      <SidebarInset className="min-w-0">
        <header className="bg-background/80 sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b px-4 backdrop-blur">
          <SidebarTrigger className="-ml-1" />
          <span className="ml-1 text-sm font-medium">{page?.label}</span>
          <div className="flex-1" />
          <Button variant="ghost" size="icon" aria-label="Toggle theme" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
            {resolvedTheme === "dark" ? <Sun /> : <Moon />}
          </Button>
        </header>
        <main className="mx-auto flex w-full max-w-7xl min-w-0 flex-1 flex-col gap-6 p-4 md:p-6"><Outlet /></main>
      </SidebarInset>
      <Alerts />
    </SidebarProvider>
  )
}
