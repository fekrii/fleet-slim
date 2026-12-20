SET search_path TO fleet;

BEGIN;

INSERT INTO customers (customer_id, name, segment) VALUES
  (1,  'Nordlicht Energie GmbH',   'industrial'),
  (2,  'Solare Adriatica SpA',     'commercial'),
  (3,  'Iberia Storage SL',        'industrial'),
  (4,  'Rheinland Logistik AG',    'commercial'),
  (5,  'Familie Becker',           'residential'),
  (6,  'Lusitania Renovaveis Lda', 'commercial'),
  (7,  'Polder Power BV',          'industrial'),
  (8,  'Alpes Froid SARL',         'commercial'),
  (9,  'Casa Moretti',             'residential'),
  (10, 'Hanse Kuehlhaus GmbH',     'industrial');

INSERT INTO sites
  (site_id, customer_id, name, country_code, timezone, grid_zone, latitude, longitude, commissioned_at) VALUES
  (1,  1,  'Hamburg Hafen',       'DE', 'Europe/Berlin',    'DE-LU',   53.54130,  9.98420, '2024-03-01 08:00+00'),
  (2,  1,  'Leipzig Nord',        'DE', 'Europe/Berlin',    'DE-LU',   51.39670, 12.37310, '2024-06-15 08:00+00'),
  (3,  2,  'Milano Est',          'IT', 'Europe/Rome',      'IT-NORD', 45.46420,  9.19000, '2024-04-10 07:00+00'),
  (4,  3,  'Sevilla Sur',         'ES', 'Europe/Madrid',    'ES',      37.38910, -5.98450, '2024-05-20 07:00+00'),
  (5,  4,  'Koeln Niehl',         'DE', 'Europe/Berlin',    'DE-LU',   50.98670,  6.96210, '2024-09-01 08:00+00'),
  (6,  5,  'Becker Hausspeicher', 'DE', 'Europe/Berlin',    'DE-LU',   48.13510, 11.58200, '2025-01-12 09:00+00'),
  (7,  6,  'Sines Porto',         'PT', 'Europe/Lisbon',    'PT',      37.95610, -8.86980, '2024-11-05 09:00+00'),
  (8,  7,  'Rotterdam Maasvlakte','NL', 'Europe/Amsterdam', 'NL',      51.95250,  4.02830, '2024-07-22 07:00+00'),
  (9,  8,  'Grenoble Sud',        'FR', 'Europe/Paris',     'FR',      45.18850,  5.72450, '2025-02-03 08:00+00'),
  (10, 9,  'Moretti Casa',        'IT', 'Europe/Rome',      'IT-NORD', 45.07030,  7.68690, '2025-03-18 08:00+00');

INSERT INTO batteries
  (battery_id, site_id, serial_number, model, capacity_kwh, max_power_kw, firmware_version, status, installed_at) VALUES
  (1,  1,  'BF-2024-00001', 'GridCell 500',  500.00,  250.00, '2.1.0', 'active',         '2024-03-01 08:00+00'),
  (2,  1,  'BF-2024-00002', 'GridCell 500',  500.00,  250.00, '2.1.0', 'active',         '2024-03-01 08:00+00'),
  (3,  2,  'BF-2024-00003', 'GridCell 1000', 1000.00, 500.00, '2.2.1', 'active',         '2024-06-15 08:00+00'),
  (4,  3,  'BF-2024-00004', 'GridCell 500',  500.00,  250.00, '2.0.4', 'maintenance',    '2024-04-10 07:00+00'),
  (5,  4,  'BF-2024-00005', 'GridCell 1000', 1000.00, 500.00, '2.2.1', 'active',         '2024-05-20 07:00+00'),
  (6,  5,  'BF-2024-00006', 'GridCell 250',  250.00,  125.00, '2.1.0', 'active',         '2024-09-01 08:00+00'),
  (7,  6,  'BF-2025-00007', 'HomeCell 13',   13.50,   5.00,   '1.4.2', 'active',         '2025-01-12 09:00+00'),
  (8,  7,  'BF-2024-00008', 'GridCell 500',  500.00,  250.00, '2.0.4', 'decommissioned', '2024-11-05 09:00+00'),
  (9,  8,  'BF-2024-00009', 'GridCell 2000', 2000.00, 1000.00,'2.2.1', 'active',         '2024-07-22 07:00+00'),
  (10, 9,  'BF-2025-00010', 'GridCell 250',  250.00,  125.00, '2.1.0', 'active',         '2025-02-03 08:00+00');

-- the ids above were given explicitly, so move the serial counters past them
SELECT setval('customers_customer_id_seq', (SELECT max(customer_id) FROM customers));
SELECT setval('sites_site_id_seq',         (SELECT max(site_id)     FROM sites));
SELECT setval('batteries_battery_id_seq',  (SELECT max(battery_id)  FROM batteries));

COMMIT;