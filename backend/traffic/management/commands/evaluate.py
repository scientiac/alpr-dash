"""`manage.py evaluate [--profile NAME] [--truth CSV] [--videos N] [--out FILE]`

Scores a model profile against manually verified plates. Use it to compare a
newly trained model with the current one before making it the default.
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from anpr.evaluate import evaluate

from ...models import ModelProfile
from ...services import default_profile, engine_for


class Command(BaseCommand):
    help = "Measure a model profile against a ground-truth CSV"

    def add_arguments(self, p):
        p.add_argument("--profile", help="profile name (default: the default profile)")
        p.add_argument("--truth", default=str(settings.TESTSET_DIR / "ground_truth.csv"))
        p.add_argument("--videos-dir", default=str(settings.TESTSET_DIR))
        p.add_argument("--videos", type=int, help="only the first N videos")
        p.add_argument("--out", help="write the full results as JSON")

    def handle(self, profile=None, truth=None, videos_dir=None, videos=None, out=None, **_):
        prof = ModelProfile.objects.filter(name=profile).first() if profile else default_profile()
        if not prof:
            raise CommandError(f"No profile named {profile!r}")
        self.stdout.write(f"Profile: {prof.name}")
        r = evaluate(engine_for(prof), truth, videos_dir, videos, log=self.stdout.write)
        n = r["vehicles"]
        pct = lambda a, b: f"{a}/{b} ({100 * a / max(b, 1):.0f}%)"
        self.stdout.write(f"\nExact plate match: {pct(r['exact'], n)}")
        for d, (ok, tot) in r["by_difficulty"].items():
            self.stdout.write(f"  {d}: {pct(ok, tot)}")
        self.stdout.write(f"Plate found:       {pct(r['plate_found'], n)}")
        self.stdout.write(f"Type correct:      {pct(r['type_correct'], n)}")
        self.stdout.write(f"False plates:      {len(r['false_plates'])} {r['false_plates']}")
        self.stdout.write(f"Duplicates:        {r['duplicates']}")
        self.stdout.write(f"Speed:             {r['fps']} fps")
        for row in r["rows"]:
            mark = "ok" if row["exact"] else "--"
            self.stdout.write(f"  {mark} {row['video']}: {row['truth']} -> {row['read'] or '-'} ({row['status']})")
        if out:
            Path(out).write_text(json.dumps({"profile": prof.name, **r}, indent=2, default=str))
