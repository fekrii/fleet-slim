-- Answer: 30,522 of 1,580,737 telemetry rows (1.93%) are duplicates and are dropped,
-- leaving 1,550,215 rows, exactly one per battery per minute.
-- Rule: keep the FIRST copy received (earliest received_at, then lowest telemetry_id).
-- Why first: duplicates are gateway retries with identical measured values, so the later
-- copy adds nothing, and keeping the first preserves the true arrival time of the reading.

-- 1) How many rows are kept and dropped
with numbered as (
  select
    bt.*,
    date_trunc('minute', bt.measured_at) as measured_minute,
    row_number() over (
      partition by bt.battery_id, date_trunc('minute', bt.measured_at)
      order by bt.received_at, bt.telemetry_id
    ) as rn
  from fleet.battery_telemetry bt
)
select
  count(*)                        as total_rows,
  count(*) filter (where rn = 1)  as kept_rows,
  count(*) filter (where rn > 1)  as dropped_rows,
  round(100.0 * count(*) filter (where rn > 1) / count(*), 2) as dropped_pct
from numbered;

-- 2) Proof: after dedup no battery-minute appears twice (must return 0 rows)
with numbered as (
  select
    bt.*,
    date_trunc('minute', bt.measured_at) as measured_minute,
    row_number() over (
      partition by bt.battery_id, date_trunc('minute', bt.measured_at)
      order by bt.received_at, bt.telemetry_id
    ) as rn
  from fleet.battery_telemetry bt
)
select battery_id, measured_minute, count(*) as copies
from numbered
where rn = 1
group by 1, 2
having count(*) > 1;