-- Net revenue per site per month from executed trades (sells minus buys).
-- site 10 on may 2026 has the most revenue of 1738.2 Eur

with monthly as (
  select
    t.site_id,
    date_trunc('month', t.delivery_start at time zone 'UTC')::date as month,
    coalesce(sum(t.quantity_mwh * t.price_eur_mwh) filter (where t.side = 'sell'), 0) as sell_amount,
    coalesce(sum(t.quantity_mwh * t.price_eur_mwh) filter (where t.side = 'buy'), 0)  as buy_amount
  from fleet.trades t
  where t.status = 'executed'
  group by 1, 2
)
select
  site_id,
  month,
  sell_amount,
  buy_amount,
  sell_amount - buy_amount as net_revenue
from monthly
order by site_id, month;

