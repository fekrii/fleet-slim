SET search_path TO fleet;

-- High volume. No unique constraint on (battery_id, measured_at) ON PURPOSE:
-- duplicates from gateway retries are part of the data and the pipeline must handle them.
CREATE TABLE IF NOT EXISTS battery_telemetry (
  telemetry_id        bigserial PRIMARY KEY,
  battery_id          int NOT NULL REFERENCES batteries,
  measured_at         timestamptz NOT NULL,  -- device clock (may drift)
  received_at         timestamptz NOT NULL,  -- server clock, monotonic
  state_of_charge_pct numeric(5,2) NOT NULL,
  power_kw            numeric(8,2) NOT NULL, -- +discharge to grid, -charge from grid
  temperature_c       numeric(5,2) NOT NULL,
  voltage_v           numeric(6,1) NOT NULL,
  status              text NOT NULL CHECK (status IN ('ok','warning','fault'))
);
-- Indexes are created AFTER the seed load (see simulator), loading 1.5M rows
-- into an indexed table is 3-4x slower.

CREATE TABLE IF NOT EXISTS meter_readings (
  reading_id     bigserial PRIMARY KEY,
  meter_id       int NOT NULL REFERENCES meters,
  reading_at     timestamptz NOT NULL,
  energy_kwh     numeric(14,3) NOT NULL,    -- cumulative register value, always increasing
  received_at    timestamptz NOT NULL
);
