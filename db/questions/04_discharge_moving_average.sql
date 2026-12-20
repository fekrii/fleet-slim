-- How much energy did the whole fleet discharge each day, and what is the 7-day moving average of that?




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
from sum_discharged_by_day ;