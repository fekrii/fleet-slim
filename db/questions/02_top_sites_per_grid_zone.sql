/*
top 3 sites by grid zones are :

10	Muenchen Storage 10	DE-LU	37372.89013	17534.60954	19838.28059	1
4	Leipzig Storage 4	DE-LU	32903.90005	15520.57131	17383.32874	2
7	Koeln Storage 7	DE-LU	25425.02401	11946.53331	13478.49070	3
11	Verona Storage 11	IT-NORD	29564.70644	16138.90538	13425.80106	1
5	Torino Storage 5	IT-NORD	29806.23632	16381.16153	13425.07479	2
8	Bologna Storage 8	IT-NORD	29626.60788	16223.86442	13402.74346	3
3	Rotterdam Storage 3	NL	25830.70261	12523.48932	13307.21329	1
9	Eindhoven Storage 9	NL	21313.16347	10300.69985	11012.46362	2
12	Groningen Storage 12	NL	21374.02382	10400.79674	10973.22708	3
*/


with grouped_with_sites as (
  select
    t.site_id,
    s."name"  as site_name,
    s.grid_zone ,
    coalesce(sum(t.quantity_mwh * t.price_eur_mwh) filter (where t.side = 'sell'), 0) as sell_amount,
    coalesce(sum(t.quantity_mwh * t.price_eur_mwh) filter (where t.side = 'buy'), 0)  as buy_amount

  from fleet.trades t
  join fleet.sites s on t.site_id = s.site_id
  where t.status = 'executed'
  group by 1, 2,3
),
grouped_with_sites_with_rank as (
select
  site_id,
  site_name,
  grid_zone,
  sell_amount,
  buy_amount,
  sell_amount - buy_amount as net_revenue,
  rank() over (partition by grid_zone order by sell_amount - buy_amount desc) as ranked
from grouped_with_sites
)

select * from grouped_with_sites_with_rank
where ranked <= 3
order by grid_zone, ranked;