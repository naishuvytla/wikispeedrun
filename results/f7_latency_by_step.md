# F7: latency by step type (25 test runs, final agent)

| Step | Count | Total s | Mean s | Share of time |
|---|---|---|---|---|
| step | 167 | 457 | 2.74 | 56% |
| click (model pick) | 143 | 301 | 2.11 | 37% |
| plan | 25 | 53 | 2.11 | 6% |
| start | 25 | 7 | 0.30 | 1% |
| click (direct, no model) | 24 | 0 | 0.00 | 0% |
| done | 25 | 0 | 0.00 | 0% |

Model calls: 169 (6.8 per run), 93,318 input and 4,431 output tokens (552 in / 26 out per call). Tokens are logged per run, not per call, so plan and pick calls share one average. At list price that is $0.00023 per model call.
Wikipedia requests: 424 total, 17.0 per run (free).
