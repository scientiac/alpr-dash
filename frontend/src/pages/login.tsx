import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Clock, ScanLine } from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { GoogleButton, useAuth } from "@/auth"
import { api } from "@/lib/api"

function Shell({ children }: { children: React.ReactNode }) {
  return <div className="bg-muted/40 flex min-h-svh items-center justify-center p-4">
    <Card className="w-full max-w-sm">{children}</Card></div>
}

export function Login() {
  const { refresh } = useAuth()
  const [error, setError] = useState("")
  const [email, setEmail] = useState("")
  const { data } = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ google_client_id: string; dev_login: boolean }>("/auth/config") })
  return (
    <Shell>
      <CardHeader className="items-center text-center">
        <div className="bg-primary text-primary-foreground mx-auto mb-2 flex size-10 items-center justify-center rounded-xl"><ScanLine className="size-5" /></div>
        <CardTitle className="text-xl">Plate Recognition</CardTitle>
        <CardDescription>Sign in with your Google account to continue</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col items-center gap-4">
        {data?.google_client_id
          ? <GoogleButton clientId={data.google_client_id} onDone={refresh} onError={setError} />
          : data && !data.dev_login && <p className="text-muted-foreground text-center text-sm">Sign-in is not available right now. Please contact your administrator.</p>}
        {data?.dev_login && (
          <form className="flex w-full flex-col gap-2 border-t pt-4" onSubmit={(e) => { e.preventDefault(); api("/auth/dev", { json: { email } }).then(refresh, (x) => setError(x.message)) }}>
            <p className="text-muted-foreground text-xs">Developer sign-in (this computer only)</p>
            <Input type="email" required placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Button type="submit" variant="secondary">Continue</Button>
          </form>)}
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        <p className="text-muted-foreground text-center text-xs leading-relaxed">New accounts are reviewed by an administrator before they can see any data.</p>
      </CardContent>
    </Shell>
  )
}

export function Pending() {
  const { user, signOut } = useAuth()
  return (
    <Shell>
      <CardHeader className="items-center text-center">
        <Clock className="text-muted-foreground mx-auto mb-2 size-8" />
        <CardTitle>{user?.status === "disabled" ? "Access disabled" : "Waiting for approval"}</CardTitle>
        <CardDescription>{user?.status === "disabled" ? "An administrator disabled this account." : `Signed in as ${user?.email}. An administrator has to approve your account before you can use the system.`}</CardDescription>
      </CardHeader>
      <CardContent className="flex justify-center"><Button variant="outline" onClick={signOut}>Sign out</Button></CardContent>
    </Shell>
  )
}
