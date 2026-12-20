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