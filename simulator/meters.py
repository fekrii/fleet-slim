"""Hourly meter readings that agree with the dispatch plan.

Every site has three meters. Each one is a register that only ever counts up:
- battery:      energy through the batteries, charge + discharge
- grid_export:  energy sent to the grid   = discharge minus a 1-3 % conversion loss
- grid_import:  energy taken from the grid = charge plus the loss, plus a small auxiliary
                load (cooling, controls) that never stops

The energy comes from the completed dispatch commands of the day, the same commands that
drive telemetry, so meters and telemetry agree up to the loss.

A reading taken at reading_at holds the register at that instant, so the energy of the
hour [h, h+1) is reading(h+1) - reading(h).
"""

import math
from collections import defaultdict
from datetime import datetime, timedelta

import numpy as np

from .config import SimConfig

METER_COLS = ["meter_id", "reading_at", "energy_kwh", "received_at"]

AUX_KW = 1.5  # site auxiliary load, always drawn from the grid


class MeterGen:
    def __init__(self, cfg: SimConfig, ref: dict, rng: np.random.Generator):
        self.cfg, self.rng = cfg, rng
        self.meters = ref["meters"]  # (meter_id, site_id, type)
        self.site_of_battery = {b[0]: b[1] for b in ref["batteries"]}
        # every register starts at some value: the meter existed before our history
        self.register = {m[0]: round(float(rng.uniform(10_000, 500_000)), 3) for m in self.meters}

    def day(self, day_start: datetime, commands_by_battery: dict[int, list[tuple]]):
        """Yield (meter_id, reading_at, energy_kwh, received_at): 24 readings per meter."""
        charge = defaultdict(lambda: np.zeros(24))  # site_id -> kWh per hour
        discharge = defaultdict(lambda: np.zeros(24))
        for bid, commands in commands_by_battery.items():
            site_id = self.site_of_battery[bid]
            for start, end, command_type, target_kw in commands:
                h0 = max(0, int((start - day_start).total_seconds() // 3600))
                h1 = min(24, math.ceil((end - day_start).total_seconds() / 3600))
                for h in range(h0, h1):
                    hour = day_start + timedelta(hours=h)
                    overlap_h = (
                        min(end, hour + timedelta(hours=1)) - max(start, hour)
                    ).total_seconds() / 3600
                    if command_type == "charge":
                        charge[site_id][h] += target_kw * overlap_h
                    elif command_type == "discharge":
                        discharge[site_id][h] += target_kw * overlap_h

        sites = sorted({m[1] for m in self.meters})
        loss = {s: self.rng.uniform(*self.cfg.meter_loss, 24) for s in sites}
        aux = {s: np.clip(AUX_KW + self.rng.normal(0, 0.2, 24), 0.5, None) for s in sites}
        energy = {
            "battery": lambda s: charge[s] + discharge[s],
            "grid_export": lambda s: discharge[s] * (1 - loss[s]),
            "grid_import": lambda s: charge[s] * (1 + loss[s]) + aux[s],
        }

        for meter_id, site_id, meter_type in self.meters:
            per_hour = energy[meter_type](site_id)
            for h in range(24):
                self.register[meter_id] = round(self.register[meter_id] + float(per_hour[h]), 3)
                reading_at = day_start + timedelta(hours=h + 1)  # the end of hour h
                received = reading_at + timedelta(seconds=float(self.rng.uniform(20, 300)))
                if self.rng.random() < self.cfg.meter_late_share:  # mess: late reading
                    received += timedelta(hours=float(self.rng.uniform(1, 6)))
                yield (meter_id, reading_at, self.register[meter_id], received)
