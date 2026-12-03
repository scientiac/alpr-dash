import { lazy, Suspense } from "react"
import { BrowserRouter, Navigate, Route, Routes } from "react-router"
import { Skeleton } from "@/components/ui/skeleton"
import { Layout } from "@/components/layout"
import { useAuth } from "@/auth"
import { Login, Pending } from "@/pages/login"

const Analytics = lazy(() => import("@/pages/analytics").then((m) => ({ default: m.Analytics })))
const Check = lazy(() => import("@/pages/check").then((m) => ({ default: m.Check })))
const Dashboard = lazy(() => import("@/pages/dashboard").then((m) => ({ default: m.Dashboard })))
const Live = lazy(() => import("@/pages/live").then((m) => ({ default: m.Live })))
const Models = lazy(() => import("@/pages/models").then((m) => ({ default: m.Models })))
const Records = lazy(() => import("@/pages/records").then((m) => ({ default: m.Records })))
const Uploads = lazy(() => import("@/pages/uploads").then((m) => ({ default: m.Uploads })))
const Users = lazy(() => import("@/pages/users").then((m) => ({ default: m.Users })))
const Watchlist = lazy(() => import("@/pages/watchlist").then((m) => ({ default: m.Watchlist })))

export default function App() {
  const { user, loading } = useAuth()
  if (loading) return <div className="p-8"><Skeleton className="h-40" /></div>
  if (!user) return <Login />
  if (user.status !== "active") return <Pending />
  return (
    <BrowserRouter>
      <Suspense fallback={<div className="p-8"><Skeleton className="h-40" /></div>}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="live" element={<Live />} />
          <Route path="uploads" element={<Uploads />} />
          <Route path="records" element={<Records />} />
          <Route path="check" element={<Check />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="watchlist" element={<Watchlist />} />
          {user.is_admin && <Route path="models" element={<Models />} />}
          {user.is_admin && <Route path="users" element={<Users />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      </Suspense>
    </BrowserRouter>
  )
}
