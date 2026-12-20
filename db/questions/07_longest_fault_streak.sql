-- Answer: only 14 of the 36 batteries ever left 'ok' status. Their longest bad-status run
-- ranges from 113 to 277 minutes; the longest is battery 11, 277 minutes on 2026-11-16
-- (07:59 to 12:35 UTC). These match the simulator's 2-6 hour cooling faults.
--
-- Method: gaps and islands. Inside one unbroken run, "row number among all readings" and
-- "row number among bad readings" both go up by 1 per row, so their difference is constant;
-- an 'ok' row breaks the run and changes the difference. Each run gets its own island_id.
--
-- Built on deduplicated telemetry (question 5 rule), otherwise a retried reading would count
-- as an extra minute. Ordered by measured_at, because the question is about the battery's
-- own timeline, not the order readings reached the server.
--
-- run_minutes counts readings, not elapsed time. A run can contain a few lost minutes, so
-- its elapsed time (run_end - run_start) can be longer than the count (e.g. battery 15).

with deduped as (
  select bt.*
  from (
    select
      bt.*,
      row_number() over (
        partition by bt.battery_id, date_trunc('minute', bt.measured_at)
        order by bt.received_at, bt.telemetry_id
      ) as rn
    from fleet.battery_telemetry bt
  ) bt
  where bt.rn = 1
),
islands as (
  select
    d.battery_id,
    d.measured_at,
    d.status,
    row_number() over (partition by d.battery_id order by d.measured_at)
      - row_number() over (partition by d.battery_id, (d.status <> 'ok') order by d.measured_at)
      as island_id
  from deduped d
),
bad_runs as (
  select
    battery_id,
    island_id,
    count(*)          as run_minutes,
    min(measured_at)  as run_start,
    max(measured_at)  as run_end,
    row_number() over (
      partition by battery_id
      order by count(*) desc, min(measured_at)   -- longest first; on a tie, the earliest
    ) as run_rank
  from islands
  where status <> 'ok'
  group by battery_id, island_id
)
select battery_id, run_minutes, run_start, run_end
from bad_runs
where run_rank = 1
order by run_minutes desc, battery_id;