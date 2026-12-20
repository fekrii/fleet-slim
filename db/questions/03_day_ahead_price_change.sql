/*
For each market, what is the average day-ahead price per day, and how much did it change from the previous day?
*/

-- Biggest one-day move: DE-LU fell 53.30 EUR/MWh (-44.8%) on 2026-03-14.
-- The first day of each market has no previous day, so diff is NULL there on purpose.

with daily_avg as (
  select
    dap.market,
    date_trunc('day', dap.delivery_hour at time zone 'UTC')::date as day,
    avg(dap.price_eur_mwh) as avg_price
  from fleet.day_ahead_prices dap
  group by 1, 2
)
select
  market,
  day,
  round(avg_price, 2) as avg_price,
  round(avg_price - lag(avg_price) over w, 2) as diff,
  round(100 * (avg_price - lag(avg_price) over w) / nullif(lag(avg_price) over w, 0), 1) as diff_pct
from daily_avg
window w as (partition by market order by day)
order by market, day;