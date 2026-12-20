SET search_path TO fleet;


-- market products table

CREATE TABLE IF NOT EXISTS market_products (
    product_id serial PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE ,
    resolution_minutes int NOT NULL
);

CREATE TABLE IF NOT EXISTS contracts (
    contract_id    serial PRIMARY KEY,
    site_id        int NOT NULL REFERENCES sites,
    product_id     int NOT NULL REFERENCES market_products,
    valid_from     timestamptz NOT NULL,
    valid_to       timestamptz,    
    price_eur_mwh  numeric(10,2) NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS day_ahead_prices (
    price_id       serial PRIMARY KEY,
    delivery_hour  timestamptz NOT NULL,
    price_eur_mwh  numeric(10,2) NOT NULL,
    market         text NOT NULL,   
    published_at   timestamptz NOT NULL,
    UNIQUE (market, delivery_hour)
);

CREATE TABLE IF NOT EXISTS trades (
    trade_id       bigserial PRIMARY KEY,
    site_id        int NOT NULL REFERENCES sites,
    product_id     int NOT NULL REFERENCES market_products,
    contract_id    int REFERENCES contracts,
    side           text NOT NULL CHECK (side IN ('buy','sell')),
    created_at     timestamptz NOT NULL,
    executed_at    timestamptz,  
    delivery_start timestamptz NOT NULL,
    delivery_end   timestamptz NOT NULL,
    quantity_mwh   numeric(10,3) NOT NULL,
    price_eur_mwh  numeric(10,2) NOT NULL,
    status         text NOT NULL CHECK (status IN ('submitted','executed','rejected','cancelled')),
    updated_at     timestamptz NOT NULL
);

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