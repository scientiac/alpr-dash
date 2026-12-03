import { useState, type ReactNode } from "react"
import { CircleHelp } from "lucide-react"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { HELP, type HelpId } from "@/lib/help"
import { cn } from "@/lib/utils"

/** A small "?" that explains something. Opens on hover, keyboard focus or tap. */
export function Help({ id, className, side = "top" }: { id: HelpId; className?: string; side?: "top" | "right" | "bottom" | "left" }) {
  const [open, setOpen] = useState(false)
  const h = HELP[id]
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger asChild>
        <button type="button" aria-label={`Help: ${h.title}`} onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((o) => !o) }}
          className={cn("text-muted-foreground hover:text-foreground focus-visible:ring-ring inline-flex size-4 shrink-0 items-center justify-center rounded-full align-middle outline-none focus-visible:ring-2", className)}>
          <CircleHelp className="size-3.5" />
        </button>
      </TooltipTrigger>
      <TooltipContent side={side} sideOffset={6} className="block max-w-72 px-3 py-2 text-left text-[13px] leading-snug font-normal">
        <span className="mb-0.5 block font-semibold">{h.title}</span>{h.text}
      </TooltipContent>
    </Tooltip>
  )
}

/** A label followed by its help icon. */
export function WithHelp({ id, children, className }: { id: HelpId; children: ReactNode; className?: string }) {
  return <span className={cn("inline-flex items-center gap-1.5", className)}>{children}<Help id={id} /></span>
}
