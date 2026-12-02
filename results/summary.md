# Test-set results

Primary runs: one per case per system. Pass = the code-only checker accepts the path (starts and ends right, every hop is a real link, no loops, at most 12 clicks).

| System | Cases | Passed | Pass rate | 95% Wilson CI | Mean hops (passes) | Mean latency | p95 latency | Mean model calls | Mean tokens in / out | Est. cost per task |
|---|---|---|---|---|---|---|---|---|---|---|
| llm | 25 | 24 | 96.0% | 80.5% to 99.3% | 6.46 | 32.7s | 51.2s | 6.8 | 3,733 / 177 | $0.00156 |
| baseline | 25 | 9 | 36.0% | 20.2% to 55.5% | 6.78 | 27.8s | 38.2s | 0.0 | 0 / 0 | $0.00000 |

## Agent vs baseline, paired by case

| Both pass | Agent only | Baseline only | Both fail | Pass-rate difference | 95% paired bootstrap CI | Reading |
|---|---|---|---|---|---|---|
| 9 | 15 | 0 | 1 | +60.0 pts | +40.0 to +80.0 pts | agent better |

Bootstrap: 10,000 resamples of whole case pairs, seed 1990.

## Every case

| Case | Start → Target | llm | baseline |
|---|---|---|---|
| test-01 | New Hampshire Route 13 → 2007 Ryedale District Council election | pass, 6 hops, 35s | fail (status limit_hit), 31s |
| test-02 | Michael Oreskes → Murder of Deniz Poyraz | pass, 6 hops, 32s | fail (status limit_hit), 26s |
| test-03 | Doofus (comics) → Slipstream (sculpture) | pass, 6 hops, 32s | pass, 11 hops, 26s |
| test-04 | Hana (group) → Maulde | pass, 5 hops, 24s | pass, 10 hops, 24s |
| test-05 | Cavallermaggiore → Alderford Common | pass, 6 hops, 30s | fail (status limit_hit), 30s |
| test-06 | ARCADE → 2012 Delaware Senate election | pass, 8 hops, 40s | fail (status limit_hit), 38s |
| test-07 | Kita Kita → Kivu shrew | fail (status limit_hit), 56s | fail (status limit_hit), 50s |
| test-08 | Western mourning skink → Ma Liang (Three Kingdoms) | pass, 6 hops, 26s | pass, 5 hops, 16s |
| test-09 | Nebula (moth) → Copa São Paulo de Futebol Júnior | pass, 6 hops, 27s | pass, 4 hops, 9s |
| test-10 | Emi Motoi → Something Fresh | pass, 6 hops, 32s | fail (status limit_hit), 27s |
| test-11 | Valenciennellus → Shota Sometani | pass, 8 hops, 34s | fail (status limit_hit), 34s |
| test-12 | Northern Shaolin kung fu → Belgium at the 2020 Summer Paralympics | pass, 7 hops, 35s | pass, 5 hops, 15s |
| test-13 | John Macartney-Filgate → Will H. Bradley | pass, 5 hops, 26s | fail (status limit_hit), 35s |
| test-14 | Like Gangbusters → Hotchkiss Mle 1914 machine gun | pass, 4 hops, 22s | fail (status limit_hit), 31s |
| test-15 | Guillaume Thierry → Arzhang Div | pass, 6 hops, 27s | fail (status limit_hit), 33s |
| test-16 | Zion Logue → Elisabeth (musical) | pass, 9 hops, 42s | fail (status limit_hit), 35s |
| test-17 | Head of the Republic of Buryatia → Earmark (politics) | pass, 3 hops, 19s | pass, 3 hops, 11s |
| test-18 | Takydromus → 1980–81 Combined Counties Football League | pass, 12 hops, 51s | pass, 9 hops, 24s |
| test-19 | World Zionist Organization → 1900–01 Challenge Cup | pass, 5 hops, 25s | fail (status limit_hit), 36s |
| test-20 | Belleville, Kansas → Pratt-Faxon House | pass, 6 hops, 40s | pass, 7 hops, 22s |
| test-21 | Shoulder Lean → Wegeltena | pass, 9 hops, 38s | fail (status limit_hit), 29s |
| test-22 | Nelson Townsend → Landspeeder | pass, 9 hops, 45s | fail (status limit_hit), 27s |
| test-23 | Joint precision approach and landing system → Glenwood–Brooklyn Historic District | pass, 5 hops, 21s | pass, 7 hops, 21s |
| test-24 | Archdiocese of Conakry → Bile acid sequestrant | pass, 8 hops, 39s | fail (status limit_hit), 32s |
| test-25 | Songmaker → 2026 Alberta referendum | pass, 4 hops, 19s | fail (status limit_hit), 30s |

## Repeat sample (kept out of the pass rates above)

Each listed case run 3 more times per system.

| System | Case | Passes / runs | Hops per run | Seconds per run |
|---|---|---|---|---|
| baseline | test-01 | 0 / 3 | 12, 12, 12 | 0, 0, 0 |
| baseline | test-06 | 0 / 3 | 12, 12, 12 | 0, 0, 0 |
| baseline | test-11 | 0 / 3 | 12, 12, 12 | 0, 0, 0 |
| baseline | test-16 | 0 / 3 | 12, 12, 12 | 0, 0, 0 |
| baseline | test-21 | 0 / 3 | 12, 12, 12 | 0, 0, 0 |
| llm | test-01 | 3 / 3 | 6, 6, 6 | 30, 25, 21 |
| llm | test-06 | 3 / 3 | 8, 8, 8 | 29, 37, 41 |
| llm | test-11 | 3 / 3 | 11, 11, 7 | 61, 49, 33 |
| llm | test-16 | 3 / 3 | 9, 7, 8 | 37, 26, 33 |
| llm | test-21 | 3 / 3 | 6, 5, 6 | 24, 22, 21 |

llm: repeat latency 21s to 61s, stdev 10.9s over 15 runs.

baseline: repeat latency 0s to 0s, stdev 0.0s over 15 runs.

## How these numbers were measured

- Latency: wall-clock time of one `Agent.run` call, from resolving the titles to the final stop. It includes Wikipedia requests, page-cache hits, retries, and Gemini rate-limit pacing (at least 4 s between Gemini calls). Checking the path afterwards is not included.
- Cost: mean input tokens × $0.3/1M + mean output tokens × $2.5/1M (gemini-3.5-flash-lite list price, Google, checked 2026-12-01). Embedding calls are not token-counted by our client, so their cost is not included. Actual spend: $0 (free tier).
- p95: nearest-rank on the primary runs. With 25 cases it is close to the slowest run; treat it as a sample estimate.
