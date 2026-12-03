import { ChevronDown, Download } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Help } from "@/components/help"
import { download, qs } from "@/lib/api"

/** CSV and training-data downloads for the records matching `filters`. */
export function ExportMenu({ filters }: { filters: Record<string, string> }) {
  const get = (path: string) => download(path).catch((e: Error) => toast.error(e.message))
  const f = { ...filters, reviewed: "" }          // training export chooses checked/all itself
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild><Button variant="outline"><Download />Export<ChevronDown /></Button></DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuItem asChild><a href={`/api/records/export.csv?${qs(filters)}`}>Records as CSV</a></DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="text-muted-foreground flex items-center gap-1.5 text-xs font-normal">Training data (zip)<Help id="records.training" /></DropdownMenuLabel>
        <DropdownMenuItem onSelect={() => get(`/records/export-training.zip?${qs(f)}`)}>From checked records</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => get(`/records/export-training.zip?${qs({ ...f, include: "all" })}`)}>From all matching records</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
