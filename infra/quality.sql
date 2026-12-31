SELECT count(*) AS n,
       count(claim_id) AS with_id,
       count(DISTINCT claim_id) AS different_ids,
       count_if(route IN ('ready', 'review')) AS known_route,
       round(count(total) * 1.0 / count(*), 3) AS has_total,
       min(total) AS lowest_total,
       round(count(damage) * 1.0 / count(*), 3) AS has_damage
FROM claims
