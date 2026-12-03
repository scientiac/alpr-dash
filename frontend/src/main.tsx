import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { AuthProvider } from "@/auth"
import App from "@/App"
import "./index.css"
import "@/lib/theme"

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 2000, refetchOnWindowFocus: true } } })

createRoot(document.getElementById("root")!).render(
  <StrictMode>
      <QueryClientProvider client={client}>
        <TooltipProvider delayDuration={250}><AuthProvider><App /></AuthProvider></TooltipProvider>
        <Toaster richColors position="top-right" />
      </QueryClientProvider>
  </StrictMode>,
)
