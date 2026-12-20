-- Q9: For each executed trade, the day-ahead price of its delivery hour in its grid zone,
-- and the spread.
--
-- Answer: all 55,148 executed trades find their day-ahead price (no unmatched rows), and
-- every trade price equals the day-ahead price of its hour exactly: spread_vs_hour = 0.
-- That is a property of the simulator (it clears every bid at the day-ahead price), worth
-- knowing before you trust any "trading margin" built on it.
--
-- The useful spread is against the day's average price in the same zone: sells average
-- +32.77 EUR/MWh above the daily average and buys -28.35 below it. The strategy sells the
-- expensive hours and buys the cheap ones, which is where the revenue in Q1 comes from.
--
-- The join: trades have a timestamp (delivery_start), prices have one row per market per
-- hour. date_trunc('hour', ...) turns the trade time into the price table's key, and
-- grid_zone (from sites) matches the price table's market column.
-- All trades are exactly one hour and start on the hour, so truncating loses nothing.

-- 1) One row per executed trade
with daily_avg as (
  select
    market,
    (delivery_hour at time zone 'UTC')::date as day,
    avg(price_eur_mwh) as day_avg_price
  from fleet.day_ahead_prices
  group by 1, 2
)
select
  t.trade_id,
  t.site_id,
  s.grid_zone,
  t.side,
  t.delivery_start,
  t.price_eur_mwh                              as trade_price,
  p.price_eur_mwh                              as day_ahead_price,
  t.price_eur_mwh - p.price_eur_mwh            as spread_vs_hour,
  round(d.day_avg_price, 2)                    as day_avg_price,
  round(t.price_eur_mwh - d.day_avg_price, 2)  as spread_vs_day_avg
from fleet.trades t
join fleet.sites s
  on s.site_id = t.site_id
left join fleet.day_ahead_prices p
  on  p.market = s.grid_zone
  and p.delivery_hour = date_trunc('hour', t.delivery_start)
left join daily_avg d
  on  d.market = s.grid_zone
  and d.day = (t.delivery_start at time zone 'UTC')::date
where t.status = 'executed'
order by t.delivery_start, t.site_id;

-- 2) Summary: match rate and average spreads per side
with daily_avg as (
  select
    market,
    (delivery_hour at time zone 'UTC')::date as day,
    avg(price_eur_mwh) as day_avg_price
  from fleet.day_ahead_prices
  group by 1, 2
)
select
  t.side,
  count(*)                                              as executed_trades,
  count(p.price_id)                                     as matched_to_price,
  round(avg(t.price_eur_mwh - p.price_eur_mwh), 2)      as avg_spread_vs_hour,
  round(avg(t.price_eur_mwh - d.day_avg_price), 2)      as avg_spread_vs_day_avg
from fleet.trades t
join fleet.sites s
  on s.site_id = t.site_id
left join fleet.day_ahead_prices p
  on  p.market = s.grid_zone
  and p.delivery_hour = date_trunc('hour', t.delivery_start)
left join daily_avg d
  on  d.market = s.grid_zone
  and d.day = (t.delivery_start at time zone 'UTC')::date
where t.status = 'executed'
group by 1
order by 1;
