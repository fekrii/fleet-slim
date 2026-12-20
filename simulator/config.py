from pathlib import Path
from urllib.parse import quote

from pydantic_settings import BaseSettings, SettingsConfigDict

# The .env file sits in the project root, one level above this package.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class DBConfig(BaseSettings):
    """Database connection settings, read from the same .env that docker compose uses.

    Each field is filled from the environment variable of the same name
    (PG_USER -> pg_user). A real environment variable wins over the .env file.
    """

    pg_user: str
    pg_password: str
    pg_db: str
    pg_port: int
    pg_host: str = "localhost"  # the simulator runs on the Mac, not inside Docker

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    @property
    def dsn(self) -> str:
        """Connection URL built from the parts, e.g. postgresql://user:pass@localhost:5444/db"""
        user = quote(self.pg_user, safe="")
        password = quote(self.pg_password, safe="")
        return f"postgresql://{user}:{password}@{self.pg_host}:{self.pg_port}/{self.pg_db}"


class SimConfig(BaseSettings):
    """Every knob of the simulator in one place.

    Each one can be overridden with an environment variable prefixed SIM_,
    e.g. SIM_N_SITES=6 uv run python -m simulator generate
    """

    seed: int = 42  # same seed -> same generated data

    # fleet shape
    n_customers: int = 8
    n_sites: int = 12
    batteries_per_site: int = 3
    grid_zones: list[str] = ["DE-LU", "IT-NORD", "NL"]

    # time range (set from the command line)
    days: int = 365  # history for prices, trades, dispatch, meters
    telemetry_days: int = 30  # 1-minute telemetry only for the last N days

    # market
    day_ahead_publish_hour_utc: int = 11  # prices for tomorrow come out around 12:45 CET

    # trading strategy (sized so that one day of trades fits the batteries)
    trade_hours_per_side: int = 6  # SELL the N most expensive hours, BUY the N cheapest (+1 each)
    trade_usable_share: float = 0.8  # share of a site's capacity one day of sells may move
    trade_reject_rate: float = 0.08  # share of bids that end rejected or cancelled
    dispatch_fail_rate: float = 0.02  # share of commands that fail: the battery idles

    # --- realistic mess: every item can be turned off by setting it to 0 ---
    # telemetry
    duplicate_rate: float = 0.02  # share of rows posted twice (gateway retry)
    gap_probability: float = 0.15  # chance a battery goes offline on a given day
    gap_minutes: tuple[int, int] = (30, 180)  # length of an offline gap
    late_batch_share: float = 0.7  # share of gap rows that arrive later; the rest are lost
    late_delay_minutes: tuple[int, int] = (10, 1500)  # how late: up to ~25 h, crosses midnight
    clock_drift_batteries: int = 4  # batteries whose device clock runs fast
    clock_drift_sec_per_day: float = 2.5
    clock_resync_sec: float = 45.0  # the device re-syncs once drift passes this (< 60 s)
    hvac_fault_probability: float = 0.01  # chance a battery's cooling fails for 2-6 h on a day
    hot_batteries: int = 1  # batteries with weak cooling (+4 C, always)
    # contracts
    contract_reprice_days: int = 45
    contract_inplace_update_share: float = 0.2  # re-priced by UPDATE: the old price is lost
    # batteries
    firmware_upgrade_probability: float = 0.002  # per battery per day; UPDATE in place
    # meters
    meter_loss: tuple[float, float] = (0.01, 0.03)  # conversion loss between battery and grid
    meter_late_share: float = 0.01  # share of readings delivered 1-6 h late

    model_config = SettingsConfigDict(env_prefix="SIM_", env_file=ENV_FILE, extra="ignore")
