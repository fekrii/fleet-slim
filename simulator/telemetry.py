"""One-minute battery telemetry, generated one day at a time.

State of charge follows the dispatch plan: a 'charge' command pulls power from the grid
and raises SoC, a 'discharge' command pushes power to the grid and lowers it. Between
commands the battery idles with a small self-discharge.

Sign convention: power_kw is POSITIVE when discharging to the grid, NEGATIVE when charging.

Cell temperature = cooling setpoint + half of the outdoor heat above it + heating from the
charge rate (+ a constant offset on weak-cooling batteries). A cooling fault adds 14-23 C
for a few hours. That is what produces status 'warning' (> 38 C) and 'fault' (> 45 C).

The mess, each behind a switch in SimConfig:
  1. clock drift   a few devices have a fast clock: measured_at is a few seconds off
  2. gaps          a battery goes offline; its rows are missing ...
  2b. late rows    ... most of them arrive later, up to ~25 hours late; the rest are lost
  3. duplicates    the gateway posts some rows twice, with a later received_at
"""

from datetime import datetime, timedelta

import numpy as np

from .config import SimConfig

TELEMETRY_COLS = [
    "battery_id",
    "measured_at",
    "received_at",
    "state_of_charge_pct",
    "power_kw",
    "temperature_c",
    "voltage_v",
    "status",
]

HVAC_SETPOINT_C = 24.0  # the enclosure cooling holds the cells here while it can


class TelemetryGen:
    def __init__(self, cfg: SimConfig, batteries: list[tuple], rng: np.random.Generator):
        self.cfg, self.rng = cfg, rng
        self.batteries = batteries  # (battery_id, site_id, kwh, kw)
        self.soc = {b[0]: 50.0 for b in batteries}  # carried from one day to the next
        self.drift_ids = {b[0] for b in batteries[: cfg.clock_drift_batteries]}
        self.drift_sec = {bid: 0.0 for bid in self.drift_ids}
        self.hot_ids = {b[0] for b in batteries[len(batteries) - cfg.hot_batteries :]}
        self.pending_late: list[tuple] = []  # rows that will arrive on a later day

    def _ambient(self, day_start: datetime) -> np.ndarray:
        """Outdoor temperature per minute: season + day/night swing + weather."""
        doy = day_start.timetuple().tm_yday
        mean = 11 + 9 * np.cos(2 * np.pi * (doy - 200) / 365.25)  # ~20 C July, ~2 C Jan
        mean += self.rng.normal(0, 3) + (10 if self.rng.random() < 0.03 else 0)  # rare heat wave
        diurnal = 6 * np.cos(2 * np.pi * (np.arange(1440) / 1440 - 13 / 24))  # warmest ~14:00
        return mean + diurnal

    def day(self, day_start: datetime, commands_by_battery: dict[int, list[tuple]]):
        """Yield the rows the database receives on time for this day.

        commands_by_battery: battery_id -> [(start_at, end_at, command_type, target_kw)]
        Rows that arrive late are kept in self.pending_late; see flush_late().
        """
        cfg, rng = self.cfg, self.rng
        ambient = self._ambient(day_start)  # one weather for the whole fleet

        for bid, _site_id, kwh, _max_kw in self.batteries:
            kwh = float(kwh)

            # --- power per minute, from the commands ---
            power = np.zeros(1440)
            for start, end, command_type, target_kw in commands_by_battery.get(bid, []):
                i0 = max(0, int((start - day_start).total_seconds() // 60))
                i1 = min(1440, int((end - day_start).total_seconds() // 60))
                sign = 1 if command_type == "discharge" else -1 if command_type == "charge" else 0
                power[i0:i1] = sign * float(target_kw)
            power += rng.normal(0, 0.8, 1440)  # measurement noise

            # --- state of charge: add up the power minute by minute, within 5..100 % ---
            soc = np.empty(1440)
            s = self.soc[bid]
            for i in range(1440):
                s = s - power[i] / 60.0 / kwh * 100.0 - 0.0004  # incl. self-discharge
                s = min(100.0, max(5.0, s))
                if s >= 99.9 and power[i] < 0:
                    power[i] = 0.0  # a full battery stops charging
                if s <= 5.1 and power[i] > 0:
                    power[i] = 0.0  # an empty battery stops discharging
                soc[i] = s
            self.soc[bid] = s

            # --- temperature, voltage, status ---
            c_rate_pct = np.abs(power) / kwh * 100  # % of capacity per hour
            temp = (
                HVAC_SETPOINT_C
                + 0.5 * np.maximum(0, ambient - HVAC_SETPOINT_C)
                + 0.15 * c_rate_pct
                + (4.0 if bid in self.hot_ids else 0.0)
                + rng.normal(0, 0.5, 1440)
            )
            if rng.random() < cfg.hvac_fault_probability:  # the cooling fails for 2-6 hours
                f_len = int(rng.integers(120, 360))
                f0 = int(rng.integers(0, 1440 - f_len))
                rise = float(rng.uniform(14, 23))
                temp[f0 : f0 + f_len] += rise * np.minimum(np.arange(f_len) / 30, 1)  # 30 min ramp
            volt = 760 + (soc - 50) * 0.8 + rng.normal(0, 1.5, 1440)
            status = np.where(temp > 45, "fault", np.where(temp > 38, "warning", "ok"))

            # --- mess 1: clock drift ---
            # The device clock gains a little every day and re-syncs before it reaches a
            # minute, so measured_at is off by seconds, never by a whole minute.
            drift = 0.0
            if bid in self.drift_ids:
                self.drift_sec[bid] += cfg.clock_drift_sec_per_day
                if self.drift_sec[bid] > cfg.clock_resync_sec:
                    self.drift_sec[bid] = 0.0
                drift = self.drift_sec[bid]

            # --- mess 2: an offline gap ---
            gap_start = gap_end = -1
            if rng.random() < cfg.gap_probability:
                g_len = int(rng.integers(*cfg.gap_minutes))
                gap_start = int(rng.integers(0, 1440 - g_len))
                gap_end = gap_start + g_len
            gap_end_time = day_start + timedelta(minutes=gap_end)

            # all the per-row random draws at once (much faster than one call per row)
            receive_delay = rng.uniform(2, 20, 1440)  # seconds, normal case
            is_duplicate = rng.random(1440) < cfg.duplicate_rate
            duplicate_delay = rng.uniform(5, 90, 1440)  # seconds
            arrives_late = rng.random(1440) < cfg.late_batch_share
            late_delay = rng.integers(*cfg.late_delay_minutes, 1440)  # minutes

            soc_r = np.round(soc, 2).tolist()
            power_r = np.round(power, 2).tolist()
            temp_r = np.round(temp, 2).tolist()
            volt_r = np.round(volt, 1).tolist()
            status_l = status.tolist()

            for i in range(1440):
                true_time = day_start + timedelta(minutes=i)
                measured = true_time + timedelta(seconds=drift)  # what the device says
                values = (soc_r[i], power_r[i], temp_r[i], volt_r[i], status_l[i])

                if gap_start <= i < gap_end:
                    # --- mess 2b: the row is buffered and arrives late, or is lost ---
                    if arrives_late[i]:
                        received = gap_end_time + timedelta(minutes=int(late_delay[i]))
                        self.pending_late.append((bid, measured, received, *values))
                    continue

                received = true_time + timedelta(seconds=float(receive_delay[i]))
                yield (bid, measured, received, *values)

                # --- mess 3: the gateway posts the same row again ---
                if is_duplicate[i]:
                    again = received + timedelta(seconds=float(duplicate_delay[i]))
                    yield (bid, measured, again, *values)

    def flush_late(self, before: datetime):
        """Yield the late rows whose received_at is before `before`; keep the rest waiting."""
        keep = []
        for row in self.pending_late:
            if row[2] < before:
                yield row
            else:
                keep.append(row)
        self.pending_late = keep
