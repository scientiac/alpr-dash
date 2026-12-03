"""Measure an engine (a model profile) against manually verified plates.

Ground truth CSV: video, plate, vehicle_type, difficulty, note
  one row per vehicle whose plate a person can read; difficulty clear|difficult.
Used by `manage.py evaluate`; nothing is written to the database.
"""

import csv
import time
from collections import defaultdict
from pathlib import Path

from .pipeline import process
from .recorder import Recorder, Sink
from .text import clean, key


class MemorySink(Sink):
    def __init__(self):
        self.rows = {}

    def insert(self, row, plate_jpg, vehicle_jpg):
        rid = len(self.rows) + 1
        self.rows[rid] = {**row, "id": rid, "has_plate_photo": plate_jpg is not None}
        return rid

    def update(self, rid, row, plate_jpg=None, vehicle_jpg=None):
        self.rows[rid].update(row)
        if plate_jpg is not None:
            self.rows[rid]["has_plate_photo"] = True


def evaluate(engine, truth_csv, videos_dir, limit=None, log=print):
    """limit: only the first N videos (quick checks)."""
    truth = list(csv.DictReader(open(truth_csv, newline="", encoding="utf-8")))
    empty = [t["video"] for t in truth if not (t.get("plate") or "").strip()]
    if empty:
        log(f"Skipping {len(empty)} ground-truth row(s) without a plate: {', '.join(empty)}")
    truth = [t for t in truth if (t.get("plate") or "").strip()]
    names = sorted({t["video"] for t in truth})[:limit]
    truth = [t for t in truth if t["video"] in names]
    per_video, rows_by_video, frames, secs = {}, {}, 0, 0.0
    for n in names:
        sink = MemorySink()
        rec = Recorder(sink, engine)
        t0 = time.perf_counter()
        r = process(str(Path(videos_dir) / n), engine, rec, name=n)
        rec.close()
        dt = time.perf_counter() - t0
        frames, secs = frames + r["frames"], secs + dt
        per_video[n] = {"frames": r["frames"], "seconds": round(dt, 1), "fps": round(r["frames"] / dt, 1)}
        rows_by_video[n] = list(sink.rows.values())
        log(f"{n}: {len(sink.rows)} records, {per_video[n]['fps']} fps")

    out, exact, found, typed, used = [], 0, 0, 0, set()
    by_diff = defaultdict(lambda: [0, 0])
    for t in truth:
        recs = rows_by_video[t["video"]]
        k = key(t["plate"])
        mine = [r for r in recs if r["plate"] and key(r["plate"]) == k]
        hit = mine[0] if mine else next((r for r in recs if r["status"] == "unrecognized"
                                         and r["has_plate_photo"] and r["id"] not in used), None)
        if hit:
            used.add(hit["id"])
        ok = bool(mine) and clean(mine[0]["plate"]) == clean(t["plate"]) and mine[0]["status"] != "unrecognized"
        exact += ok
        found += bool(hit and hit["has_plate_photo"])
        typed += bool(hit and hit["vehicle_type"] == t["vehicle_type"])
        by_diff[t["difficulty"]][0] += ok
        by_diff[t["difficulty"]][1] += 1
        out.append({"video": t["video"], "truth": t["plate"], "read": hit["plate"] if hit else "",
                    "status": hit["status"] if hit else "missed", "exact": ok, "copies": len(mine)})
    keys = {key(t["plate"]) for t in truth}
    plated = [r for v in names for r in rows_by_video[v] if r["status"] != "unrecognized"]
    return {
        "videos": len(names), "vehicles": len(truth), "exact": exact, "plate_found": found,
        "type_correct": typed, "by_difficulty": dict(by_diff),
        "false_plates": [r["plate"] for r in plated if key(r["plate"]) not in keys],
        "duplicates": sum(max(0, o["copies"] - 1) for o in out),
        "records": sum(len(v) for v in rows_by_video.values()),
        "fps": round(frames / max(secs, 1e-6), 1), "per_video": per_video, "rows": out,
    }
