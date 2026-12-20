-- How much energy did the whole fleet discharge each day, and what is the 7-day moving average of that?
--
-- Answer: over 30 days (2026-11-06 to 2026-12-05) the fleet discharges about 7,100 kWh a day
-- on average. Single days range from 6,150 kWh (2026-11-16) to 7,547 kWh (2026-11-11);
-- once a full 7 days is available, the moving average stays between 6,915 and 7,237 kWh.
--
-- Energy: power_kw is a rate, one row is one minute, so a row's energy is power_kw / 60 kWh.
-- Positive power_kw is discharge to the grid, so only rows with power_kw > 0 are summed.
--
-- Caveats:
--   The first 6 days have fewer than 7 days behind them, so their average covers 1-6 days.
--   Totals are slightly inflated: about 1.9% of rows are duplicate retries (see Q5),
--   and a plain sum counts them twice.

with sum_discharged_by_day as (
select 
date_trunc('day', bt.measured_at at time zone 'UTC')::date as measured_day,
sum(bt.power_kw / 60) filter (where bt.power_kw > 0) as discharged_kwh
from fleet.battery_telemetry bt 
group by 1
)
select 
measured_day,
discharged_kwh,
avg(discharged_kwh) over (order by measured_day rows between 6 preceding and current row) as avg_7_days
from sum_discharged_by_day
order by measured_day;