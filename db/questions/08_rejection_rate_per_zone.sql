-- Q8: For each grid zone and month, what share of trades were rejected, and what share of
-- all trades does that zone-month account for?
--
-- Answer: 39 rows (3 zones x 13 months). Monthly rejection rates range from 4.57% to 7.33%;
-- the worst month is IT-NORD in 2026-08 (7.33%). Over the whole history: DE-LU 5.85%,
-- NL 6.01%, IT-NORD 6.29%. The three zones each carry about a third of all trades.
--
-- Changed from the original plan ("per market product"): every trade in the data is
-- DA_HOURLY, so a per-product share would be 100% on every row.
--
-- "Rejected" = status 'rejected' only (the market said no). 'cancelled' is our own side
-- withdrawing the bid, so it is not counted as a rejection, but it stays in the total.
--
-- Techniques:
--   count(*) filter (where ...)   counts a subset inside the same group
--   100.0 * ...                   forces decimal division (integer / integer rounds down)
--   sum(count(*)) over ()         window over the grouped result: the grand total of all rows.
--                                 Allowed because window functions run after GROUP BY.

select
  s.grid_zone,
  date_trunc('month', t.delivery_start at time zone 'UTC')::date as month,
  count(*)                                        as trades,
  count(*) filter (where t.status = 'rejected')   as rejected,
  round(100.0 * count(*) filter (where t.status = 'rejected') / count(*), 2) as rejection_rate_pct,
  round(100.0 * count(*) / sum(count(*)) over (), 2)                         as share_of_all_trades_pct
from fleet.trades t
join fleet.sites s on s.site_id = t.site_id
group by 1, 2
order by 1, 2;
