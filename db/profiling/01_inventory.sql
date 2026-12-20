select schemaname, relname , n_live_tup, relid,
    pg_size_pretty(pg_total_relation_size(pg.relid)) AS total_size,
    pg_size_pretty(pg_relation_size(pg.relid)) AS table_only_size,
    pg_size_pretty(pg_indexes_size(pg.relid)) AS indexes_size
from pg_stat_user_tables pg
where pg.schemaname = 'fleet'
order by pg_total_relation_size(pg.relid) desc;




select schemaname, relname , n_live_tup, relid,
    pg_size_pretty(pg_total_relation_size(pg.relid)) AS total_size,
    pg_size_pretty(pg_relation_size(pg.relid)) AS table_only_size,
    pg_size_pretty(pg_indexes_size(pg.relid)) AS indexes_size,
    pg_relation_size(pg.relid) / pg.n_live_tup  as bytes_per_row
from pg_stat_user_tables pg
where pg.schemaname = 'fleet' and relname = 'battery_telemetry'
order by pg_total_relation_size(pg.relid) desc;



select schemaname, relname , n_live_tup, relid,
    pg_size_pretty(pg_total_relation_size(pg.relid)) AS total_size,
    pg_size_pretty(pg_relation_size(pg.relid)) AS table_only_size,
    pg_size_pretty(pg_indexes_size(pg.relid)) AS indexes_size,
           round(100.0 * pg_total_relation_size(pg.relid)
             / sum(pg_total_relation_size(pg.relid)) OVER (), 1) 
from pg_stat_user_tables pg
where pg.schemaname = 'fleet'
order by pg_total_relation_size(pg.relid) desc;




-- columns and types
SELECT table_name, ordinal_position, column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'fleet'
ORDER BY table_name, ordinal_position;



-- the foreign-key map
SELECT conrelid::regclass  AS child_table,
       a.attname           AS child_column,
       confrelid::regclass AS parent_table,
       NOT a.attnotnull    AS nullable
FROM pg_constraint c
JOIN pg_attribute a
  ON a.attrelid = c.conrelid
 AND a.attnum   = c.conkey[1]
WHERE c.contype = 'f'
  AND c.connamespace = 'fleet'::regnamespace
ORDER BY 1, 2;






/*
reference or event
Table	Rows	Kind	Note
customers	8	reference	
sites	12	reference	
batteries	36	reference	changes in place
meters	36	reference	
market_products	3	reference	
contracts	262	reference	versioned: a new row per price period
day_ahead_prices	26,280	event	external data, published once a day
grid_frequency_events	2,207	event	external data
trades	60,008	event	status changes after insert
dispatch_commands	164,946	event	status changes after insert
meter_readings	315,360	event	append-only
battery_telemetry	1,580,737	event	append-only
*/