"""Turn finished tracks into stored records, in a background thread.

Records come from two places:
  - a plate track that ended (its plate was read, uncertain or unreadable);
  - a moving vehicle track that ended without any plate seen on it.

For each one the recorder describes the vehicle, drops duplicates, saves the
plate and vehicle photos, and writes one row. This takes about 0.1 s per
vehicle and happens off the video loop.

Two records of one run are the same vehicle when
  - they carry the same vehicle tracking ID, or
  - the plate text is identical (within COOLDOWN_S), or
  - the vehicle looks the same (type and colour) and either the plate texts
    are mostly the same (e.g. a far-away partial reading "01KN" and the full
    "KR701KN"), or one plate sat inside the other's vehicle box at the same
    moment (e.g. a second plate or sticker on one car).
Only the best one is kept: recognized before review before unrecognized,
then the more confident reading.
"""

import queue
import threading
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import settings as config
from .adapters.vehicles import Vehicle
from .text import key

RANK = {"recognized": 2, "review": 1, "unrecognized": 0}


@dataclass
class Sighting:
    """Everything the video loop knows about one vehicle or plate."""
    run: int                   # which processing run it came from
    job_id: int | None
    source: str
    status: str                # recognized, review or unrecognized
    plate: str                 # '' if unreadable
    conf: float                # 0-1
    readings: int
    first_seen: float          # seconds from the start of the video
    last_seen: float
    direction: str | None
    frame: np.ndarray          # the frame used for the photos
    frame_idx: int
    plate_box: tuple | None    # None when no plate was seen
    history: dict              # frame index -> plate box
    track_id: int | None = None            # vehicle tracking ID
    vehicle_box: tuple | None = None       # vehicle box in `frame`, if known
    vehicle_type: str | None = None        # from the vehicle tracker
    vehicle_history: dict | None = None    # frame index -> vehicle box (plate-less records)


@dataclass
class Entry:
    """A stored record, remembered for a while to catch duplicates."""
    id: int
    s: Sighting
    vehicle: Vehicle
    images: tuple
    views: list = field(default_factory=list)   # (frame index, vehicle box)

    def rank(self):
        return (RANK[self.s.status], round(self.s.conf, 2), self.s.readings,
                self.s.plate_box is not None)


def _bounds(frame, box, margin):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = (int(v) for v in box)
    mx, my = int(margin * (x2 - x1)), int(margin * (y2 - y1))
    return max(0, x1 - mx), max(0, y1 - my), min(w, x2 + mx), min(h, y2 + my)


def _crop(frame, box, margin):
    x1, y1, x2, y2 = _bounds(frame, box, margin)
    return frame[y1:y2, x1:x2]


def _similar(a, b):
    """Share of the shorter plate found, in order, in the other one,
    counting easily confused characters as equal."""
    a, b = key(a), key(b)
    # Longest common subsequence, by dynamic programming
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1] / max(1, min(len(a), len(b)))


def _carries(a: Entry, b: Entry):
    """Was b's plate inside a's vehicle box when a was photographed?"""
    for f, vbox in a.views:
        for d in (0, -1, 1, -2, 2, -3, 3):
            box = b.s.history.get(f + d)
            if box is not None:
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                if vbox[0] <= cx <= vbox[2] and vbox[1] <= cy <= vbox[3]:
                    return True
                break
    return False


def _rejoins(a: Entry, b: Entry):
    """Did vehicle track b start close to where and when track a ended?
    (The tracker lost the vehicle behind something and found it again.)"""
    if not (a.s.vehicle_history and b.s.vehicle_history):
        return False
    if a.s.first_seen > b.s.first_seen:
        a, b = b, a
    if not 0 <= b.s.first_seen - a.s.last_seen <= config.REJOIN_S:
        return False
    end = a.s.vehicle_history[max(a.s.vehicle_history)]
    start = b.s.vehicle_history[min(b.s.vehicle_history)]
    w = max(end[2] - end[0], start[2] - start[0], 1)
    dist = np.hypot((end[0] + end[2] - start[0] - start[2]) / 2, (end[1] + end[3] - start[1] - start[3]) / 2)
    return dist <= 0.75 * w


def same_vehicle(a: Entry, b: Entry):
    if a.s.run != b.s.run:
        return False
    if a.s.track_id is not None and a.s.track_id == b.s.track_id:
        return True
    va, vb = a.vehicle, b.vehicle
    if va.type is not None and (va.type, va.colour) == (vb.type, vb.colour) and _rejoins(a, b):
        return True
    if (a.s.first_seen > b.s.last_seen + config.COOLDOWN_S
            or b.s.first_seen > a.s.last_seen + config.COOLDOWN_S):
        return False
    if a.s.plate and a.s.plate == b.s.plate:
        return True
    va, vb = a.vehicle, b.vehicle
    if va.type is None or (va.type, va.colour) != (vb.type, vb.colour):
        return False
    if a.s.plate and b.s.plate and _similar(a.s.plate, b.s.plate) >= config.MIN_SIMILAR:
        return True
    return _carries(a, b) or _carries(b, a)


def jpeg(img, quality=90):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


class Sink:
    """Where records go. The app implements it (database + file storage)."""

    def insert(self, row: dict, plate_jpg: bytes | None, vehicle_jpg: bytes) -> int: ...

    def update(self, rid: int, row: dict, plate_jpg=None, vehicle_jpg=None) -> None:
        """Change a record; photos given replace the old ones."""


class Recorder:
    """One per processing run. Stores what the run finds, in a background thread."""

    def __init__(self, sink: Sink, engine):
        self.sink, self.engine = sink, engine
        self._queue = queue.Queue()
        self._recent: list[Entry] = []
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def add(self, sighting: Sighting):
        self._queue.put(sighting)

    def close(self):
        """Store everything queued, then stop."""
        if self._thread.is_alive():
            self._queue.put(None)
            self._thread.join()

    def _run(self):
        while (s := self._queue.get()) is not None:
            try:
                self._record(s)
            except Exception as e:      # one bad record must not stop the others
                print(f"Could not record {s.plate or 'vehicle'}: {e}")

    def _describe(self, s: Sighting):
        box, kind = s.vehicle_box, s.vehicle_type
        if box is None and s.plate_box is not None:
            box, kind = self.engine.vehicles.find(s.frame, s.plate_box)
        if box is None:
            return Vehicle()
        if self.engine.attributes is None:
            return Vehicle(tuple(box), kind)
        return self.engine.attributes.describe(s.frame, box, kind)

    def _record(self, s: Sighting):
        v = self._describe(s)
        new = Entry(0, s, v, (None, None), [(s.frame_idx, v.box)] if v.box else [])
        self._recent = [e for e in self._recent[-80:]
                        if e.s.last_seen >= s.first_seen - 3 * config.COOLDOWN_S
                        or (e.s.track_id is not None and e.s.track_id == s.track_id)]
        old = next((e for e in reversed(self._recent) if same_vehicle(e, new)), None)
        if old is not None:
            self._merge(old, new)
            return
        photos = self._photos(new)                 # first: it also finds the plate in the photo
        new.id = self.sink.insert(self._row(new), *photos)
        self._recent.append(new)

    def _merge(self, old: Entry, new: Entry):
        """Keep the better of two records of one vehicle."""
        first, last = min(old.s.first_seen, new.s.first_seen), max(old.s.last_seen, new.s.last_seen)
        history, views = {**old.s.history, **new.s.history}, old.views + new.views
        photos = (None, None)
        if new.rank() > old.rank():
            photos = self._photos(new)
            new.id = old.id
            self._recent[self._recent.index(old)] = new
            kept, dropped = new, old
        else:
            kept, dropped = old, new
        kept.s.first_seen, kept.s.last_seen, kept.s.history, kept.views = first, last, history, views
        if old.s.vehicle_history or new.s.vehicle_history:
            kept.s.vehicle_history = {**(old.s.vehicle_history or {}), **(new.s.vehicle_history or {})}
        kept.s.direction = kept.s.direction or dropped.s.direction
        kept.s.track_id = kept.s.track_id if kept.s.track_id is not None else dropped.s.track_id
        if kept.vehicle.type is None:
            kept.vehicle = dropped.vehicle
        elif kept.vehicle.type == dropped.vehicle.type:
            kept.vehicle.make = kept.vehicle.make or dropped.vehicle.make
        dropped.s.frame = None
        self.sink.update(kept.id, self._row(kept), *photos)

    def _photos(self, e: Entry):
        s = e.s
        plate = jpeg(_crop(s.frame, s.plate_box, 0.15)) if s.plate_box is not None else None
        ox, oy, ex, ey = _bounds(s.frame, e.vehicle.box, 0.05) if e.vehicle.box else (0, 0, *s.frame.shape[1::-1])
        vehicle = jpeg(s.frame[oy:ey, ox:ex])
        e.plate_in_photo = None                    # plate box inside the vehicle photo (for detector training)
        if s.plate_box is not None:
            x1, y1, x2, y2 = (int(v) for v in s.plate_box)
            box = [max(0, x1 - ox), max(0, y1 - oy), min(ex - ox, x2 - ox), min(ey - oy, y2 - oy)]
            if box[2] > box[0] and box[3] > box[1]:
                e.plate_in_photo = box
        s.frame = None             # photos are made; free the memory
        return plate, vehicle

    @staticmethod
    def _row(e: Entry):
        s, v = e.s, e.vehicle
        return {"video_time": round(s.first_seen, 2), "source": s.source, "track_id": s.track_id,
                "plate": s.plate, "confidence": round(s.conf * 100), "readings": s.readings,
                "status": s.status, "direction": s.direction, "vehicle_type": v.type or s.vehicle_type,
                "colour": v.colour, "make": v.make, "plate_box": getattr(e, "plate_in_photo", None)}
