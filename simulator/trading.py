"""The trading side, generated one day at a time.

For each day D, in this order (each step feeds the next):

0. contracts: created on the first day, one per site per product. Every
   cfg.contract_reprice_days they are re-priced. Most of the time the old row is closed
   (valid_to = D) and a new row is inserted. Sometimes the price is simply UPDATEd in
   place and the old price is lost.                                        <-- mess
1. day-ahead prices for D+1: 24 per grid zone, published once around midday on D.
2. trades for delivery on D+1, per site: SELL in the most expensive hours, BUY in the
   cheapest. Quantities are sized so the batteries can actually deliver them.
   A share of the bids ends rejected or cancelled.
3. dispatch commands for every executed trade: the energy is split over the site's
   batteries. A share of the commands fails: that battery stays idle.
4. grid frequency events for D: about 2 per zone.

day() returns the completed commands grouped by battery. They are for D+1, and they are
what drives the telemetry and the meter readings of D+1.
"""

import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from .config import SimConfig
from .reference import ZONES
from .writer import PgWriter

# Average price level per grid zone, EUR/MWh.
ZONE_BASE_EUR = {"DE-LU": 85.0, "IT-NORD": 105.0, "NL": 88.0}

# How the price moves through a day, added to the level. Index = LOCAL hour 0..23.
# Cheap at night, a morning peak, a dip at midday when solar floods the grid,
# and the highest prices in the evening.
HOUR_SHAPE = np.array(
    [
        -25,
        -30,
        -33,
        -35,
        -33,
        -25,
        -5,
        25,
        35,
        20,
        0,
        -10,
        -18,
        -20,
        -15,
        -5,
        10,
        35,
        50,
        45,
        25,
        10,
        0,
        -12,
    ],
    dtype=float,
)

# The trading plan keeps every battery inside this state-of-charge band (percent).
SOC_MIN, SOC_MAX = 10.0, 95.0
SELF_DISCHARGE_PCT_PER_DAY = 0.0004 * 1440  # the same rate telemetry applies per minute

PRICE_COLS = ["market", "delivery_hour", "price_eur_mwh", "published_at"]
TRADE_COLS = [
    "site_id",
    "product_id",
    "contract_id",
    "side",
    "delivery_start",
    "delivery_end",
    "quantity_mwh",
    "price_eur_mwh",
    "status",
    "created_at",
    "executed_at",
    "updated_at",
]
DISPATCH_COLS = [
    "battery_id",
    "trade_id",
    "command_type",
    "target_power_kw",
    "start_at",
    "end_at",
    "status",
    "issued_at",
    "acknowledged_at",
    "updated_at",
]
FREQ_COLS = ["grid_zone", "event_at", "frequency_hz", "severity", "received_at"]


class TradingGen:
    def __init__(self, cfg: SimConfig, ref: dict, rng: np.random.Generator, w: PgWriter):
        self.cfg, self.rng, self.w = cfg, rng, w
        self.zone_by_site = dict(ref["sites"])  # site_id -> grid zone
        self.zones = sorted(set(self.zone_by_site.values()))
        self.products = {code: pid for pid, code, _res in ref["products"]}  # code -> product_id
        self.batteries_by_site: dict[int, list[tuple[int, float, float]]] = {}
        for bid, site_id, kwh, max_kw in ref["batteries"]:
            self.batteries_by_site.setdefault(site_id, []).append((bid, float(kwh), float(max_kw)))

        self.contracts: dict[tuple[int, int], list] = {}  # (site_id, product_id) -> [id, price]
        self.day_index = 0
        self.last_trade_id = 0
        # Planned state of charge per battery, in percent. The plan moves it with every
        # trade, so a later trade never sells energy the battery does not hold.
        self.soc = {b[0]: 50.0 for b in ref["batteries"]}
        self.soc_at_start: dict = {}  # date -> {battery_id: planned SoC}

    def planned_soc(self, day: datetime) -> dict[int, float]:
        """Planned SoC per battery at the start of `day`. Telemetry starts from it."""
        return dict(self.soc_at_start.get(day.date(), {bid: 50.0 for bid in self.soc}))

    def day(self, day: datetime, dispatch: bool = True) -> dict[int, list[tuple]]:
        """Write everything that happens on day D.

        Returns the completed commands for D+1: battery_id -> [(start, end, type, kW)].
        With dispatch=False the trades are placed but no commands are issued.
        """
        if self.day_index == 0:
            self._create_contracts(day)
        elif self.day_index % self.cfg.contract_reprice_days == 0:
            self._reprice_contracts(day)
        self.day_index += 1

        prices, published = self._prices(day)
        trades = self._trades(day, prices, published)
        commands = self._dispatch(trades) if dispatch else {}
        self._grid_frequency(day)
        return commands

    # --- 0. contracts ----------------------------------------------------------------

    def _contract_price(self, code: str, zone: str) -> float:
        base = ZONE_BASE_EUR[zone]
        if code == "DA_HOURLY":
            return round(base - float(self.rng.uniform(5, 15)), 2)
        if code == "ID_15MIN":
            return round(base + float(self.rng.uniform(0, 10)), 2)
        return round(float(self.rng.uniform(12, 20)), 2)  # FCR is paid as a capacity fee

    def _insert_contract(self, site_id: int, product_id: int, price: float, at: datetime) -> None:
        # created_at / updated_at are simulated time, not now(): the row must look as if it
        # was written on day `at`.
        ((contract_id,),) = self.w.fetch(
            "INSERT INTO contracts (site_id, product_id, price_eur_mwh, valid_from, status, "
            "created_at, updated_at) VALUES (%s, %s, %s, %s, 'active', %s, %s) RETURNING contract_id",
            (site_id, product_id, price, at, at, at),
        )
        self.contracts[(site_id, product_id)] = [contract_id, price]

    def _create_contracts(self, day: datetime) -> None:
        for site_id, zone in self.zone_by_site.items():
            for code, product_id in self.products.items():
                self._insert_contract(site_id, product_id, self._contract_price(code, zone), day)

    def _reprice_contracts(self, day: datetime) -> None:
        for (site_id, product_id), (contract_id, price) in list(self.contracts.items()):
            new_price = round(price * float(self.rng.uniform(0.92, 1.10)), 2)
            if self.rng.random() < self.cfg.contract_inplace_update_share:
                # mess: the price is overwritten, the old one is gone
                self.w.execute(
                    "UPDATE contracts SET price_eur_mwh = %s, updated_at = %s "
                    "WHERE contract_id = %s",
                    (new_price, day, contract_id),
                )
                self.contracts[(site_id, product_id)][1] = new_price
            else:
                # proper versioning: close the old row, open a new one
                self.w.execute(
                    "UPDATE contracts SET valid_to = %s, status = 'expired', "
                    "updated_at = %s WHERE contract_id = %s",
                    (day, day, contract_id),
                )
                self._insert_contract(site_id, product_id, new_price, day)

    # --- 1. day-ahead prices ---------------------------------------------------------

    def _prices(self, day: datetime) -> tuple[dict[str, np.ndarray], dict[str, datetime]]:
        """On day D, publish 24 hourly prices per zone for delivery on D+1.

        price = zone level + season + weekend + shape of the day + noise
        """
        delivery_day = day + timedelta(days=1)

        # Season: highest in mid-January (+18), lowest in mid-July (-18).
        day_of_year = delivery_day.timetuple().tm_yday
        season = 18 * np.cos(2 * np.pi * (day_of_year - 15) / 365.25)
        # Weekends: factories and offices are closed, demand and prices are lower.
        weekend = -10.0 if delivery_day.weekday() >= 5 else 0.0

        prices, published, rows = {}, {}, []
        for zone in self.zones:
            # The 24 delivery hours are UTC instants. The shape of the day follows the
            # clock on the wall, so each instant is converted to the zone's local hour.
            tz = ZoneInfo(ZONES[zone]["timezone"])
            delivery_hours = [delivery_day + timedelta(hours=h) for h in range(24)]
            local_hours = [d.astimezone(tz).hour for d in delivery_hours]

            day_level = ZONE_BASE_EUR[zone] + season + weekend + self.rng.normal(0, 10)
            hourly = day_level + HOUR_SHAPE[local_hours] + self.rng.normal(0, 7, 24)
            hourly = np.round(hourly, 2)

            # All 24 prices of a zone are published together, once, around midday on D.
            publish_time = day + timedelta(
                hours=self.cfg.day_ahead_publish_hour_utc, minutes=float(self.rng.uniform(0, 45))
            )

            rows += [(zone, delivery_hours[h], float(hourly[h]), publish_time) for h in range(24)]
            prices[zone], published[zone] = hourly, publish_time

        self.w.copy("day_ahead_prices", PRICE_COLS, rows)
        return prices, published

    # --- 2. trades -------------------------------------------------------------------

    def _trades(self, day: datetime, prices: dict, published: dict) -> list[tuple]:
        """Place the bids for delivery on D+1 and decide how each executed trade is split
        over the batteries. Returns [(trade_id, side, start, end, status, allocation)]."""
        cfg, rng = self.cfg, self.rng
        delivery_day = day + timedelta(days=1)
        product_id = self.products["DA_HOURLY"]
        n = cfg.trade_hours_per_side

        rows, meta = [], []
        self.soc_at_start[delivery_day.date()] = dict(self.soc)
        self.soc_at_start.pop((delivery_day - timedelta(days=3)).date(), None)

        for site_id, bats in self.batteries_by_site.items():
            zone = self.zone_by_site[site_id]
            p = prices[zone]
            order = [int(h) for h in np.argsort(p)]  # cheapest hour first
            middle = order[n:-n]
            buy = order[:n] + [int(rng.choice(middle[: len(middle) // 2]))]
            sell = order[-n:] + [int(rng.choice(middle[len(middle) // 2 :]))]

            site_kwh = sum(b[1] for b in bats)
            site_kw = sum(b[2] for b in bats)
            # One day of sells may move trade_usable_share of the site's capacity, and no
            # single hour can exceed the site's power.
            plan_mwh = round(min(site_kwh * cfg.trade_usable_share / len(sell), site_kw) / 1000, 3)
            contract_id = self.contracts[(site_id, product_id)][0]

            # walk through the day in time order, so the planned SoC evolves correctly
            for h, side in sorted([(h, "buy") for h in buy] + [(h, "sell") for h in sell]):
                start = delivery_day + timedelta(hours=h)
                end = start + timedelta(hours=1)
                hours = 1.0

                # What each battery can still take (buy) or give (sell) inside the SoC band,
                # limited by its power for the hour. The trade is never bigger than the sum.
                caps = []
                for bid, kwh, max_kw in bats:
                    soc = self.soc[bid]
                    room_pct = SOC_MAX - soc if side == "buy" else soc - SOC_MIN
                    caps.append(max(0.0, min(room_pct / 100 * kwh, max_kw * hours)))
                qty_mwh = math.floor(min(plan_mwh, sum(caps) / 1000) * 1000) / 1000
                if qty_mwh < plan_mwh / 4:
                    continue  # too full to buy or too empty to sell: no bid this hour

                price = round(float(p[h] + rng.uniform(-1.5, 1.5)), 2)
                # bids go in during the hour before the prices are published
                created = day + timedelta(
                    hours=cfg.day_ahead_publish_hour_utc - 1, minutes=float(rng.uniform(0, 55))
                )
                r = rng.random()
                if r < cfg.trade_reject_rate * 0.75:
                    status, executed, updated = "rejected", None, published[zone]
                elif r < cfg.trade_reject_rate:
                    status, executed = "cancelled", None
                    updated = created + timedelta(minutes=float(rng.uniform(1, 30)))
                else:
                    status = "executed"
                    executed = published[zone] + timedelta(seconds=float(rng.uniform(1, 60)))
                    updated = executed

                # Split the energy by each battery's room, so the emptiest batteries charge
                # most and the fullest discharge most. Failures are decided here, so the
                # planned SoC only moves for batteries that will really run.
                alloc = []  # (battery_id, target_kw, failed)
                if status == "executed":
                    sign = 1 if side == "buy" else -1
                    for (bid, kwh, _max_kw), cap in zip(bats, caps, strict=True):
                        energy_kwh = qty_mwh * 1000 * cap / sum(caps)
                        if energy_kwh < 0.5:
                            continue
                        failed = bool(rng.random() < cfg.dispatch_fail_rate)
                        if not failed:
                            self.soc[bid] += sign * energy_kwh / kwh * 100
                        alloc.append((bid, round(energy_kwh / hours, 2), failed))

                rows.append(
                    (
                        site_id,
                        product_id,
                        contract_id,
                        side,
                        start,
                        end,
                        qty_mwh,
                        price,
                        status,
                        created,
                        executed,
                        updated,
                    )
                )
                meta.append((side, start, end, status, alloc))

        for bid in self.soc:
            self.soc[bid] -= SELF_DISCHARGE_PCT_PER_DAY

        self.w.copy("trades", TRADE_COLS, rows)
        # COPY returns no ids. They are assigned in row order, so read them back in order.
        ids = [
            r[0]
            for r in self.w.fetch(
                "SELECT trade_id FROM trades WHERE trade_id > %s ORDER BY trade_id",
                (self.last_trade_id,),
            )
        ]
        if ids:
            self.last_trade_id = ids[-1]
        return [(trade_id, *m) for trade_id, m in zip(ids, meta, strict=True)]

    # --- 3. dispatch commands --------------------------------------------------------

    def _dispatch(self, trades: list[tuple]) -> dict[int, list[tuple]]:
        rows, commands = [], {}
        for trade_id, side, start, end, status, alloc in trades:
            if status != "executed":
                continue
            command_type = "discharge" if side == "sell" else "charge"
            issued = start - timedelta(minutes=5)
            for bid, target_kw, failed in alloc:
                if failed:
                    cmd_status, ack = "failed", None
                    updated = issued + timedelta(seconds=float(self.rng.uniform(30, 120)))
                else:
                    cmd_status, updated = "completed", end
                    ack = issued + timedelta(seconds=float(self.rng.uniform(1, 30)))
                    commands.setdefault(bid, []).append((start, end, command_type, target_kw))
                rows.append(
                    (
                        bid,
                        trade_id,
                        command_type,
                        target_kw,
                        start,
                        end,
                        cmd_status,
                        issued,
                        ack,
                        updated,
                    )
                )
        self.w.copy("dispatch_commands", DISPATCH_COLS, rows)
        return commands

    # --- 4. grid frequency events ----------------------------------------------------

    def _grid_frequency(self, day: datetime) -> None:
        rows = []
        for zone in self.zones:
            for _ in range(int(self.rng.poisson(2))):
                at = day + timedelta(seconds=float(self.rng.uniform(0, 86400)))
                f = float(np.clip(50 + self.rng.normal(0, 0.08), 49.8, 50.2))
                severity = "major" if abs(f - 50) > 0.15 else "minor"
                received = at + timedelta(seconds=float(self.rng.uniform(1, 10)))
                rows.append((zone, at, round(f, 3), severity, received))
        self.w.copy("grid_frequency_events", FREQ_COLS, rows)
