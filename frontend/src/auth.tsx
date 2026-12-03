import { createContext, useContext, useEffect, useRef, type ReactNode } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { api, ApiError, type User } from "@/lib/api"

interface Auth { user: User | null; loading: boolean; refresh: () => void; signOut: () => Promise<void> }
const Ctx = createContext<Auth>(null!)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const me = useQuery({
    queryKey: ["me"], retry: false,
    queryFn: () => api<User>("/auth/me").catch((e) => { if (e instanceof ApiError && e.status === 401) return null; throw e }),
  })
  const value: Auth = {
    user: me.data ?? null, loading: me.isLoading,
    refresh: () => qc.invalidateQueries(),
    signOut: async () => { await api("/auth/logout", { method: "POST" }); qc.clear(); location.href = "/" },
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

declare global {
  interface Window { google?: { accounts: { id: {
    initialize: (o: { client_id: string; callback: (r: { credential: string }) => void }) => void
    renderButton: (el: HTMLElement, o: Record<string, unknown>) => void
  } } } }
}

let initialised = ""
let onCredential: (credential: string) => void = () => {}

/** The official "Sign in with Google" button (Google Identity Services). */
export function GoogleButton({ clientId, onDone, onError }: { clientId: string; onDone: () => void; onError: (m: string) => void }) {
  const el = useRef<HTMLDivElement>(null)
  useEffect(() => {
    onCredential = (credential) => { api("/auth/google", { json: { credential } }).then(onDone, (e) => onError(e.message)) }
  }, [onDone, onError])
  useEffect(() => {
    const render = () => {
      if (initialised !== clientId) {        // initialise once (React runs effects twice in development)
        window.google!.accounts.id.initialize({ client_id: clientId, callback: ({ credential }) => onCredential(credential) })
        initialised = clientId
      }
      if (el.current) window.google!.accounts.id.renderButton(el.current, { theme: "outline", size: "large", shape: "pill", width: 280 })
    }
    if (window.google) return render()
    const s = document.createElement("script")
    s.src = "https://accounts.google.com/gsi/client"
    s.async = true
    s.onload = render
    document.head.appendChild(s)
  }, [clientId])
  return <div ref={el} />
}
