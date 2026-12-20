import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import typer

from .config import DBConfig, SimConfig
from .meters import METER_COLS, MeterGen
from .reference import FirmwareUpgrades, build_reference
from .telemetry import TELEMETRY_COLS, TelemetryGen
from .trading import TradingGen
from .writer import PgWriter

app = typer.Typer()

# Every table the simulator fills. TRUNCATE ... CASCADE would reach most of them from
# `customers`, but not the ones without foreign keys, so all are named explicitly.
ALL_TABLES = [
    "battery_telemetry",
    "meter_readings",
    "dispatch_commands",
    "trades",
    "contracts",
    "day_ahead_prices",
    "grid_frequency_events",
    "meters",
    "batteries",
    "sites",
    "customers",
    "market_products",
]

# Indexes on the big tables live in this file. It is applied AFTER the load, not by
# `make migrate` (the .post suffix keeps it out of the db/migrations/*.sql loop).
POST_LOAD_SQL = (
    Path(__file__).resolve().parent.parent / "db" / "migrations" / "004_indexes.sql.post"
)


@app.callback()
def main():
    """Battery fleet simulator."""


@app.command()
def generate(days: int = 365, telemetry_days: int = 30, end: str | None = None):
    """Wipe every table and generate the data again from scratch.

    DAYS is how much history to generate, counted back from END.
    TELEMETRY_DAYS is how many of the most recent days also get 1-minute telemetry.
    END is the day the history stops, as YYYY-MM-DD (default: today, UTC).
    """
    db = DBConfig()
    cfg = SimConfig(days=days, telemetry_days=telemetry_days)
    end_dt = (datetime.fromisoformat(end) if end else datetime.now(UTC)).replace(
        hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC
    )
    start = end_dt - timedelta(days=days)
    telemetry_from = end_dt - timedelta(days=cfg.telemetry_days)
    post_load_indexes = re.findall(r"CREATE INDEX IF NOT EXISTS (\w+)", POST_LOAD_SQL.read_text())
    t0 = time.perf_counter()

    with PgWriter(db.dsn) as w:
        # The big-table indexes are dropped first and built again after the load:
        # loading into an indexed table is several times slower.
        for name in post_load_indexes:
            w.execute(f"DROP INDEX IF EXISTS {name}")
        w.truncate(*ALL_TABLES)
        typer.echo(f"history window: {start:%Y-%m-%d} -> {end_dt:%Y-%m-%d}  (seed={cfg.seed})")

        ref = build_reference(cfg, w, start)
        typer.echo(
            f"reference: {cfg.n_customers} customers, {len(ref['sites'])} sites, "
            f"{len(ref['batteries'])} batteries, {len(ref['meters'])} meters, "
            f"{len(ref['products'])} products"
        )

        rng = np.random.default_rng(cfg.seed)
        trading = TradingGen(cfg, ref, rng, w)
        telemetry = TelemetryGen(cfg, ref["batteries"], rng)
        meters = MeterGen(cfg, ref, rng)
        firmware = FirmwareUpgrades(cfg, ref, rng, w)

        # --- the day loop: one pass per day of history, oldest first ---
        # Trading on day D decides what the batteries do on D+1, so the commands are
        # carried over: what trading returns today is what telemetry and meters use tomorrow.
        commands_for_tomorrow: dict = {}
        for d in range(days):
            day = start + timedelta(days=d)
            last_day = d == days - 1
            commands_today = commands_for_tomorrow

            firmware.day(day)
            # On the last day, bids for tomorrow are placed, but tomorrow has not happened
            # yet, so no commands are issued for it.
            commands_for_tomorrow = trading.day(day, dispatch=not last_day)

            if day >= telemetry_from:
                if day == telemetry_from:
                    telemetry.soc = trading.planned_soc(day)  # start where the plan stands
                w.copy("battery_telemetry", TELEMETRY_COLS, telemetry.day(day, commands_today))
                w.copy(
                    "battery_telemetry",
                    TELEMETRY_COLS,
                    telemetry.flush_late(day + timedelta(days=1)),
                )

            w.copy("meter_readings", METER_COLS, meters.day(day, commands_today))

            if (d + 1) % 30 == 0 or last_day:
                typer.echo(f"  day {d + 1}/{days}  {day:%Y-%m-%d}  {time.perf_counter() - t0:.1f}s")

        # Late telemetry that would arrive after the end of the history has not arrived yet.
        typer.echo(
            f"late telemetry rows still on their way (not loaded): {len(telemetry.pending_late)}"
        )

        w.run_sql_file(POST_LOAD_SQL)  # builds the indexes, then ANALYZE

        typer.echo("rows loaded:")
        for table in reversed(ALL_TABLES):
            n = w.fetch(f"select count(*) from {table}")[0][0]
            typer.echo(f"  {table:<22} {n:>10,}")
    typer.echo(f"done in {time.perf_counter() - t0:.1f}s")


@app.command()
def test_count():
    """Print the number of customers. Proves config + connection work."""
    cfg = DBConfig()
    with PgWriter(cfg.dsn) as w:
        rows = w.fetch("select count(*) from customers")
        typer.echo(rows[0][0])


@app.command()
def test_copy(keep: bool = False):
    """Bulk-load 3 throwaway customers with COPY, then remove them.

    Pass --keep to leave them in the table so you can look at them in DBeaver.
    Running it again without --keep removes them.
    """
    cfg = DBConfig()
    rows = [
        ("COPY TEST 1", "commercial"),
        ("COPY TEST 2", "industrial"),
        ("COPY TEST 3", "residential"),
    ]
    with PgWriter(cfg.dsn) as w:
        before = w.fetch("select count(*) from customers")[0][0]
        written = w.copy("customers", ["name", "segment"], rows)
        after = w.fetch("select count(*) from customers")[0][0]
        typer.echo(f"before={before}  copied={written}  after={after}")

        if not keep:
            w.execute("delete from customers where name like 'COPY TEST %'")
            final = w.fetch("select count(*) from customers")[0][0]
            typer.echo(f"cleaned up, back to {final}")


if __name__ == "__main__":
    app()
