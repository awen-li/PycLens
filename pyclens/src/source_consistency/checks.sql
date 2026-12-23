-- All files, one row per origin per file, primary state visible.
SELECT origin, state, count(*) AS files
FROM links GROUP BY origin, state;

-- Independent population of other-archive candidates.
SELECT local_state, count(*) AS planned, count(strict) AS comparable,
       sum(strict = 1) AS agreements, sum(strict = 0) AS differences
FROM outcomes WHERE origin = 'other' AND state = 'unique'
GROUP BY local_state;

-- Header diagnostics within their applicable populations.
SELECT origin, json_extract(detail,'$.header_type') AS mode,
       count(*) AS applicable, sum(json_extract(detail,'$.hash_match')) AS hash_matches,
       sum(json_extract(detail,'$.size_match')) AS size_matches
FROM outcomes WHERE json_extract(detail,'$.header_type') IS NOT NULL
GROUP BY origin, mode;

-- A consistency check. Any returned row needs a pipeline audit.
SELECT s.file, s.link, p.link FROM outcomes s JOIN outcomes p USING(file)
WHERE s.origin = 'same' AND p.origin = 'other'
  AND s.source_sha = p.source_sha AND s.strict <> p.strict;

-- Sensitivity to duplication. Do not collapse identical bytecode with distinct sources.
WITH g AS (
 SELECT origin, sha, source_sha, magic, primary_opt,
        min(strict) AS low, max(strict) AS high, count(*) AS copies
 FROM outcomes WHERE strict IS NOT NULL
 GROUP BY origin, sha, source_sha, magic, primary_opt
)
SELECT origin,count(*) AS distinct_pairs,sum(copies) AS compared_files,
       sum(low <> high) AS conflicts,sum(low = 1 AND high = 1) AS matching_pairs
FROM g GROUP BY origin;

-- Recalculate agreement without the largest bytecode contributors.
WITH top_projects AS (
 SELECT a.project FROM files f JOIN archives a ON a.id = f.archive
 GROUP BY a.project ORDER BY count(*) DESC, a.project LIMIT 10
)
SELECT origin,count(*) AS planned,count(strict) AS comparable,avg(strict) AS agreement
FROM outcomes WHERE state='unique' AND project NOT IN (SELECT project FROM top_projects)
GROUP BY origin;
