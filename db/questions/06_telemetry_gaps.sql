-- Answer: 156 periods longer than 30 minutes where a battery sent nothing, spread over
-- all 36 batteries, lasting from 31 minutes to about 3 hours.
--
-- Measured on received_at (server clock), because the question is "when did the battery
-- stop talking to us". On measured_at (device clock) the same query returns 0 rows:
-- while offline the device keeps measuring and buffers the readings, then sends them late
-- with their original measured_at, which fills the timeline back in. The longest step
-- on measured_at is 24 minutes, from readings that never arrived at all.
--   received_at gaps = connectivity outages (monitoring)
--   measured_at gaps = missing data (completeness)

-- 1) The answer: silent periods on the server clock
with gaps as (
  select
    bt.battery_id,
    lag(bt.received_at) over w                   as gap_start,
    bt.received_at                               as gap_end,
    bt.received_at - lag(bt.received_at) over w  as gap_length
  from fleet.battery_telemetry bt
  window w as (partition by bt.battery_id order by bt.received_at)
)
select battery_id, gap_start, gap_end, gap_length
from gaps
where gap_length > interval '30 minutes'
order by battery_id, gap_start;

-- 2) Evidence: the same check on the device clock returns 0 rows
with gaps as (
  select
    bt.battery_id,
    lag(bt.measured_at) over w                   as gap_start,
    bt.measured_at                               as gap_end,
    bt.measured_at - lag(bt.measured_at) over w  as gap_length
  from fleet.battery_telemetry bt
  window w as (partition by bt.battery_id order by bt.measured_at)
)
select battery_id, gap_start, gap_end, gap_length
from gaps
where gap_length > interval '30 minutes'
order by battery_id, gap_start;