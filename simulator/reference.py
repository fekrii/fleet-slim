"""Reference data: the small tables that describe the fleet.

customers -> sites -> batteries and meters, plus the list of market products.
Everything here is generated once, before the day-by-day history.
"""

import random
from datetime import datetime, timedelta

from .config import SimConfig
from .writer import PgWriter

# What we know about each grid zone: its country, its timezone, and some places in it.
ZONES = {
    "DE-LU": {
        "country": "DE",
        "timezone": "Europe/Berlin",
        "cities": [
            ("Hamburg", 53.55, 9.99),
            ("Leipzig", 51.34, 12.37),
            ("Koeln", 50.94, 6.96),
            ("Muenchen", 48.14, 11.58),
        ],
    },
    "IT-NORD": {
        "country": "IT",
        "timezone": "Europe/Rome",
        "cities": [
            ("Milano", 45.46, 9.19),
            ("Torino", 45.07, 7.69),
            ("Bologna", 44.49, 11.34),
            ("Verona", 45.44, 10.99),
        ],
    },
    "NL": {
        "country": "NL",
        "timezone": "Europe/Amsterdam",
        "cities": [
            ("Rotterdam", 51.92, 4.48),
            ("Utrecht", 52.09, 5.12),
            ("Eindhoven", 51.44, 5.47),
            ("Groningen", 53.22, 6.57),
        ],
    },
}

CUSTOMER_NAMES = [
    "Nordlicht Energie",
    "Solare Adriatica",
    "Polder Power",
    "Rheinland Logistik",
    "Alpen Kuehlhaus",
    "Delta Datacenters",
    "Lombardia Acciai",
    "Hanse Speicher",
    "Veneto Agricola",
    "Brabant Foods",
    "Elbe Chemie",
    "Piemonte Motori",
]
SEGMENTS = ["commercial", "industrial", "residential"]

# (model name, capacity in kWh, max power in kW). Every model takes 2 hours to empty.
BATTERY_MODELS = [("BX-100", 100, 50), ("BX-250", 250, 125), ("BX-500", 500, 250)]

# (code, name, market, resolution in minutes)
MARKET_PRODUCTS = [
    ("DA_HOURLY", "Day-ahead hourly", "day_ahead", 60),
    ("ID_15MIN", "Intraday 15-minute", "intraday", 15),
    ("FCR", "Frequency containment reserve", "ancillary", 240),
]

METER_TYPES = {"grid_import": "IMP", "grid_export": "EXP", "battery": "BAT"}


def build_reference(cfg: SimConfig, w: PgWriter, start: datetime) -> dict:
    """Generate and load the reference tables. `start` is the first day of history.

    Returns the rows later steps need in memory, so they do not query per day.
    """
    rng = random.Random(cfg.seed)

    # --- customers -----------------------------------------------------------------
    # A customer signed up some time before the history starts.
    customers = []
    for i in range(cfg.n_customers):
        name = CUSTOMER_NAMES[i % len(CUSTOMER_NAMES)]
        if i >= len(CUSTOMER_NAMES):
            name = f"{name} {i // len(CUSTOMER_NAMES) + 1}"  # keep names distinct
        created = start - timedelta(days=rng.randint(420, 700))
        # segments are dealt in turn, so every segment exists even with few customers
        customers.append((name, SEGMENTS[i % len(SEGMENTS)], created))
    w.copy("customers", ["name", "segment", "created_at"], customers)

    # --- sites ---------------------------------------------------------------------
    # Zones are assigned in turn, so sites are spread evenly over the grid zones.
    # The first n_customers sites go one to each customer, so nobody has zero sites.
    sites = []
    for i in range(cfg.n_sites):
        zone = cfg.grid_zones[i % len(cfg.grid_zones)]
        info = ZONES[zone]
        city, lat, lon = info["cities"][(i // len(cfg.grid_zones)) % len(info["cities"])]
        customer_id = i + 1 if i < cfg.n_customers else rng.randint(1, cfg.n_customers)
        commissioned = start - timedelta(days=rng.randint(60, 400))
        sites.append(
            (
                customer_id,
                f"{city} Storage {i + 1}",
                info["country"],
                info["timezone"],
                zone,
                round(lat + rng.uniform(-0.05, 0.05), 5),
                round(lon + rng.uniform(-0.05, 0.05), 5),
                commissioned,
                commissioned,
            )
        )
    w.copy(
        "sites",
        [
            "customer_id",
            "name",
            "country_code",
            "timezone",
            "grid_zone",
            "latitude",
            "longitude",
            "commissioned_at",
            "created_at",
        ],
        sites,
    )

    # --- batteries -----------------------------------------------------------------
    # Installed within 3 weeks after the site went live. updated_at starts equal to
    # installed_at: the row has never been changed yet.
    batteries = []
    for site_id in range(1, cfg.n_sites + 1):
        commissioned = sites[site_id - 1][7]
        for b in range(cfg.batteries_per_site):
            model, kwh, kw = rng.choice(BATTERY_MODELS)
            installed = commissioned + timedelta(days=rng.randint(0, 20))
            batteries.append(
                (
                    site_id,
                    f"SN-{site_id:03d}-{b + 1:02d}",
                    model,
                    kwh,
                    kw,
                    "1.4.0",
                    "active",
                    installed,
                    installed,
                )
            )
    w.copy(
        "batteries",
        [
            "site_id",
            "serial_number",
            "model",
            "capacity_kwh",
            "max_power_kw",
            "firmware_version",
            "status",
            "installed_at",
            "updated_at",
        ],
        batteries,
    )

    # --- market products -----------------------------------------------------------
    w.copy("market_products", ["code", "name", "market", "resolution_minutes"], MARKET_PRODUCTS)

    # --- meters: three per site ----------------------------------------------------
    meters = [
        (site_id, meter_type, f"MT-{site_id:03d}-{suffix}")
        for site_id in range(1, cfg.n_sites + 1)
        for meter_type, suffix in METER_TYPES.items()
    ]
    w.copy("meters", ["site_id", "meter_type", "serial_number"], meters)

    # Read back what the day-by-day generators will need, with the real ids.
    return {
        "sites": w.fetch("SELECT site_id, grid_zone FROM sites ORDER BY 1"),
        "batteries": w.fetch(
            "SELECT battery_id, site_id, capacity_kwh, max_power_kw FROM batteries ORDER BY 1"
        ),
        "meters": w.fetch("SELECT meter_id, site_id, meter_type FROM meters ORDER BY 1"),
        "products": w.fetch(
            "SELECT product_id, code, resolution_minutes FROM market_products ORDER BY 1"
        ),
    }


# Firmware versions a battery moves through, oldest first.
FIRMWARE_LADDER = ["1.4.0", "1.4.2", "1.5.0", "1.5.2"]


class FirmwareUpgrades:
    """Now and then a battery gets a firmware upgrade.

    The application does what applications do: it UPDATEs the battery row in place.
    The old version is overwritten; only updated_at shows that something changed.
    """

    def __init__(self, cfg: SimConfig, ref: dict, rng, w: PgWriter):
        self.cfg, self.rng, self.w = cfg, rng, w
        self.level = {b[0]: 0 for b in ref["batteries"]}  # battery_id -> index in the ladder

    def day(self, day: datetime) -> int:
        """Maybe upgrade some batteries on this day. Returns how many were upgraded."""
        draws = self.rng.random(len(self.level))
        upgraded = 0
        for (bid, level), draw in zip(list(self.level.items()), draws):
            if draw < self.cfg.firmware_upgrade_probability and level < len(FIRMWARE_LADDER) - 1:
                at = day + timedelta(hours=float(self.rng.uniform(8, 16)))  # during working hours
                self.w.execute(
                    "UPDATE batteries SET firmware_version = %s, updated_at = %s "
                    "WHERE battery_id = %s",
                    (FIRMWARE_LADDER[level + 1], at, bid),
                )
                self.level[bid] = level + 1
                upgraded += 1
        return upgraded
