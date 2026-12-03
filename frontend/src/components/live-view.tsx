import { useState } from "react"
import type { Job } from "@/lib/api"

/** MJPEG live view of a running job; reconnects if the stream ends. */
export function LiveView({ job }: { job: Job | null }) {
  const [n, setN] = useState(0)                 // bumped to reconnect after an error
  if (!job) return <div className="text-muted-foreground flex aspect-video items-center justify-center rounded-lg bg-black text-sm">Nothing is being processed</div>
  return (
    <div className="aspect-video overflow-hidden rounded-lg bg-black">
      <img key={`${job.id}-${n}`} src={`/api/jobs/${job.id}/live.mjpg?n=${n}`} alt={`Live view of ${job.name}`} className="size-full object-contain"
        onError={() => setTimeout(() => setN((x) => x + 1), 2000)} />
    </div>
  )
}
