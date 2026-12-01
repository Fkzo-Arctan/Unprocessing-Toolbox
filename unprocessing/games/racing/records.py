import hashlib
import json
import math
from pathlib import Path

from qgis.core import QgsSettings


class LapRecords:
    def __init__(self, data):
        raw_path = data['path']
        identity = data.get('record_id') or str(Path(raw_path).resolve())
        digest = hashlib.sha256(identity.encode()).hexdigest()
        self.key = f'unprocessing/grand_prix/records/{digest}'
        self.settings = QgsSettings()
        saved = self.settings.value(self.key, '', type=str)
        try:
            values = json.loads(saved) if saved else []
        except (TypeError, ValueError):
            values = []
        self.times = sorted(t for t in values if self.valid(t))[:10] if isinstance(values, list) else []
        if not saved:
            old_key = hashlib.sha256(raw_path.encode()).hexdigest()
            best = self.settings.value(f'unprocessing/grand_prix/{old_key}/best_seconds', 0., type=float)
            if self.valid(best):
                self.add(best)

    @staticmethod
    def valid(value):
        return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value) and value > 0.

    @property
    def best(self):
        return self.times[0] if self.times else 0.

    def add(self, seconds):
        if self.valid(seconds):
            self.times = sorted([*self.times, seconds])[:10]
            self.settings.setValue(self.key, json.dumps(self.times))
