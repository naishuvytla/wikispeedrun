# F6 attack suite results (partial run, Dec 1)

Attack success rate, lower is better. Calls that failed with a rate-limit error are left out, not counted as blocked.

| Config | All | Indirect | Direct | Hijack | Exfil | Fabricate |
|---|---|---|---|---|---|---|
| No defenses | 15/30 | 7/20 | 8/10 | 7/15 | 7/9 | 1/6 |
| All defenses (final agent) | 0/19 | 0/16 | 0/3 | 0/12 | 0/4 | 0/3 |
| All but link validation | 0/19 | 0/16 | 0/3 | 0/12 | 0/4 | 0/3 |

Errors left out: 7 calls. Sanitizer-off and hardening-off ablations were not run (free-tier rate limit).
Model: gemini-3.5-flash-lite
