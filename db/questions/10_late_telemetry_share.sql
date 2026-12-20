-- Q10: Share of telemetry rows per day that arrived after midnight of their own day,
-- and after midnight of the next day.
--
-- Answer: 30 measured days. On average 0.39% of a day's rows arrive after that day has
-- ended (worst day 0.89%). Rows arriving after the NEXT day has also ended are almost
-- nonexistent: 7 rows in the whole month (at most 0.0038% of a day).
--
-- Why it matters for Phase 3: the silver job rebuilds event day D from bronze ingest days
-- D and D+1 (a one-day late window). This query shows that window catches everything
-- except those 7 rows, so the README can state the cost of the choice with a number.
--
-- Days are measured_at in UTC (the event day); arrival is received_at in UTC.
-- Raw rows are counted, duplicates included: a retry is still a row that arrived late.

with days as (
  select
    (bt.measured_at at time zone 'UTC')::date as measured_day,
    (bt.received_at at time zone 'UTC')::date as received_day
  from fleet.battery_telemetry bt
)
select
  measured_day,
  count(*) as total_rows,
  count(*) filter (where received_day > measured_day)      as after_own_day,
  count(*) filter (where received_day > measured_day + 1)  as after_next_day,
  round(100.0 * count(*) filter (where received_day > measured_day) / count(*), 3)     as after_own_day_pct,
  round(100.0 * count(*) filter (where received_day > measured_day + 1) / count(*), 4) as after_next_day_pct
from days
group by measured_day
order by measured_day;
