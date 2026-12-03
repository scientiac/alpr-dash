// Light / dark / system theme without a library: a class on <html>, saved in localStorage.
import { useSyncExternalStore } from "react"

type Theme = "light" | "dark" | "system"
const media = matchMedia("(prefers-color-scheme: dark)")
const listeners = new Set<() => void>()
const stored = () => (localStorage.getItem("theme") as Theme) || "system"
const resolved = () => (stored() === "system" ? (media.matches ? "dark" : "light") : (stored() as "light" | "dark"))

function apply() {
  document.documentElement.classList.toggle("dark", resolved() === "dark")
  listeners.forEach((l) => l())
}
media.addEventListener("change", apply)
apply()

export function useTheme() {
  const theme = useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), stored)
  return {
    theme, resolvedTheme: theme === "system" ? (media.matches ? "dark" : "light") : theme,
    setTheme: (t: Theme) => { localStorage.setItem("theme", t); apply() },
  }
}
