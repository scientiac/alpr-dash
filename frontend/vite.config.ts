import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// In development the API runs on :8000; the proxy keeps everything on one origin,
// so the session cookie and CSRF work exactly as in production (behind Caddy).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  server: { proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } } },
})
