"""Engine thresholds. Models are chosen by profile (see registry.py), paths by the app."""

THREADS = 4                # CPU threads per small model
VEHICLE_THREADS = 8        # the vehicle detector is larger and gains from more threads

# ---------- Vehicles: detection and tracking (ByteTrack) ----------
VEHICLE_EVERY = 3          # detect vehicles every Nth frame; the tracker predicts between
VEHICLE_EVERY_LIVE = 2     # ...for live streams, which already skip frames to keep up
TRACK_HIGH = 0.5           # confident detections, matched first
TRACK_LOW = 0.15           # weak detections, only keep existing tracks alive
TRACK_NEW = 0.6            # confidence needed to start a new vehicle track
TRACK_MATCH_IOU = 0.2
TRACK_BUFFER = 30          # frames a lost vehicle track is kept
MIN_VEHICLE_HITS = 6       # a plate-less vehicle needs this many detections,
MIN_VEHICLE_MOVE = 0.08    # must move this far (share of the frame; parked cars don't),
MIN_VEHICLE_AREA = 0.10    # and get this big (share of frame area) to be recorded
RECORD_VEHICLES_WITHOUT_PLATE = True
REJOIN_S = 3.0             # a track restarting this soon, where the last ended, is the same vehicle

# ---------- Plates: tracking and voting ----------
MATCH_IOU = 0.2            # box overlap needed to continue a plate track
MAX_JUMP = 1.5             # ...or centre distance, in plate widths
OCR_EVERY = 2              # min frames between OCR runs on one track
MAX_READS = 12             # keep this many best readings per track
LOST_FRAMES = 15           # frames without a detection before a plate track ends
MIN_HITS = 3
MIN_READS = 2
MIN_AGREE = 0.6
MIN_CONF = 0.5             # OCR confidence needed to keep a reading
ENHANCE_BELOW = 0.8        # OCR retried on an enhanced crop below this confidence
COOLDOWN_S = 30            # same plate again within this time = same pass
MIN_SIMILAR = 0.7          # plates this alike on a same-looking vehicle = same pass

# ---------- Recognition status ----------
REVIEW_CONF = 0.9
REVIEW_AGREE = 0.85
REVIEW_READS = 4
UNREADABLE_MIN_HITS = 8

# ---------- Direction ----------
TOWARDS_CAMERA = "in"      # "out" if the camera faces the exit
MIN_GROWTH = 1.15
MIN_SHIFT = 0.05

# ---------- Output ----------
STREAM_WIDTH = 960         # live and annotated video width
JPEG_QUALITY = 75
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
STREAM_PREFIXES = ("rtsp://", "rtmp://", "http://", "https://", "udp://", "tcp://")
