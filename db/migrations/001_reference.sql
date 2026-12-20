CREATE SCHEMA IF NOT EXISTS fleet;
SET search_path TO fleet;

CREATE TABLE IF NOT EXISTS customers (
  customer_id    serial PRIMARY KEY,
  name           text NOT NULL,
  segment        text NOT NULL CHECK (segment IN ('residential','commercial','industrial')),
  created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sites (
  site_id        serial PRIMARY KEY,
  customer_id    int NOT NULL REFERENCES customers,
  name           text NOT NULL,
  country_code   char(2) NOT NULL,
  timezone       text NOT NULL,            -- IANA, e.g. 'Europe/Berlin'
  grid_zone      text NOT NULL,            -- e.g. 'DE-LU', 'IT-NORD'
  latitude       numeric(8,5),
  longitude      numeric(8,5),
  commissioned_at timestamptz NOT NULL,
  created_at     timestamptz NOT NULL DEFAULT now()
);

-- Updated IN PLACE when firmware is upgraded or capacity re-rated.
-- This is the source for dim_battery SCD2 (Week 5) and a CDC target (Week 3).
CREATE TABLE IF NOT EXISTS batteries (
  battery_id       serial PRIMARY KEY,
  site_id          int NOT NULL REFERENCES sites,
  serial_number    text NOT NULL UNIQUE,
  model            text NOT NULL,
  capacity_kwh     numeric(8,2) NOT NULL,
  max_power_kw     numeric(8,2) NOT NULL,
  firmware_version text NOT NULL,
  status           text NOT NULL CHECK (status IN ('active','maintenance','decommissioned')),
  installed_at     timestamptz NOT NULL,
  updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS market_products (
  product_id         serial PRIMARY KEY,
  code               text NOT NULL UNIQUE,   -- 'DA_HOURLY', 'ID_15MIN', 'FCR'
  name               text NOT NULL,
  market             text NOT NULL,          -- 'day_ahead', 'intraday', 'ancillary'
  resolution_minutes int NOT NULL,
  currency           char(3) NOT NULL DEFAULT 'EUR'
);

-- A contract fixes the price a site gets for a product over a period.
-- Normally a price change closes the old row (valid_to) and inserts a new one.
-- The simulator will sometimes (switch) UPDATE price in place instead: realistic mess.
CREATE TABLE IF NOT EXISTS contracts (
  contract_id    serial PRIMARY KEY,
  site_id        int NOT NULL REFERENCES sites,
  product_id     int NOT NULL REFERENCES market_products,
  price_eur_mwh  numeric(10,2) NOT NULL,
  valid_from     timestamptz NOT NULL,
  valid_to       timestamptz,               -- NULL = open
  status         text NOT NULL CHECK (status IN ('active','expired','cancelled')),
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meters (
  meter_id       serial PRIMARY KEY,
  site_id        int NOT NULL REFERENCES sites,
  meter_type     text NOT NULL CHECK (meter_type IN ('grid_import','grid_export','battery')),
  serial_number  text NOT NULL UNIQUE
);
