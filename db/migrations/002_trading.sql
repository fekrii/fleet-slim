SET search_path TO fleet;

-- Day-ahead prices for the NEXT day are published once, around 12:45 on day D.
-- published_at vs delivery_hour is the "arrives once a day for the next 24h" mess.
CREATE TABLE IF NOT EXISTS day_ahead_prices (
  price_id       bigserial PRIMARY KEY,
  market         text NOT NULL,             -- grid_zone, e.g. 'DE-LU'
  delivery_hour  timestamptz NOT NULL,      -- start of the delivery hour, UTC
  price_eur_mwh  numeric(10,2) NOT NULL,
  published_at   timestamptz NOT NULL,
  UNIQUE (market, delivery_hour)
);

CREATE TABLE IF NOT EXISTS trades (
  trade_id       bigserial PRIMARY KEY,
  site_id        int NOT NULL REFERENCES sites,
  product_id     int NOT NULL REFERENCES market_products,
  contract_id    int REFERENCES contracts,
  side           text NOT NULL CHECK (side IN ('buy','sell')),
  delivery_start timestamptz NOT NULL,
  delivery_end   timestamptz NOT NULL,
  quantity_mwh   numeric(10,3) NOT NULL,
  price_eur_mwh  numeric(10,2) NOT NULL,
  status         text NOT NULL CHECK (status IN ('submitted','executed','rejected','cancelled')),
  created_at     timestamptz NOT NULL,      -- when the bid was placed
  executed_at    timestamptz,               -- when it cleared (NULL unless executed)
  updated_at     timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS trades_delivery_idx ON trades (delivery_start);
CREATE INDEX IF NOT EXISTS trades_site_idx ON trades (site_id, delivery_start);

-- A trade is fulfilled by one or more commands to specific batteries.
CREATE TABLE IF NOT EXISTS dispatch_commands (
  command_id      bigserial PRIMARY KEY,
  battery_id      int NOT NULL REFERENCES batteries,
  trade_id        bigint REFERENCES trades,   -- NULL for operator-initiated commands
  command_type    text NOT NULL CHECK (command_type IN ('charge','discharge','idle')),
  target_power_kw numeric(8,2) NOT NULL,
  start_at        timestamptz NOT NULL,
  end_at          timestamptz NOT NULL,
  status          text NOT NULL CHECK (status IN ('issued','acknowledged','completed','failed')),
  issued_at       timestamptz NOT NULL,
  acknowledged_at timestamptz,
  updated_at      timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS dispatch_battery_idx ON dispatch_commands (battery_id, start_at);

CREATE TABLE IF NOT EXISTS grid_frequency_events (
  event_id       bigserial PRIMARY KEY,
  grid_zone      text NOT NULL,
  event_at       timestamptz NOT NULL,
  frequency_hz   numeric(6,3) NOT NULL,
  severity       text NOT NULL CHECK (severity IN ('minor','major')),
  received_at    timestamptz NOT NULL
);
