SET search_path TO fleet;

CREATE TABLE IF NOT EXISTS meters (
  meter_id       serial PRIMARY KEY,
  site_id        int NOT NULL REFERENCES sites,
  meter_type     text NOT NULL CHECK (meter_type IN ('grid_import','grid_export','battery')),
  serial_number  text NOT NULL UNIQUE
);



CREATE TABLE IF NOT EXISTS meter_readings (
  reading_id     bigserial PRIMARY KEY,
  meter_id       int NOT NULL REFERENCES meters,
  reading_at     timestamptz NOT NULL,
  energy_kwh     numeric(14,3) NOT NULL,
  received_at    timestamptz NOT NULL
);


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

CREATE TABLE IF NOT EXISTS grid_frequency_events (
  event_id       bigserial PRIMARY KEY,
  grid_zone      text NOT NULL,
  event_at       timestamptz NOT NULL,
  frequency_hz   numeric(6,3) NOT NULL,
  severity       text NOT NULL CHECK (severity IN ('minor','major')),
  received_at    timestamptz NOT NULL
);