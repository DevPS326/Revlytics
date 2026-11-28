# Order-risk prioritisation experiment

Test: 212 decision days (Jan–Jul 2018), 2629.3 open delivered orders per day on average, late rate 16.1%.

| Strategy | P@10 | P@25 | P@50 | R@10 | R@25 | R@50 |
|---|---:|---:|---:|---:|---:|---:|
| risk_model | 0.806 | 0.750 | 0.682 | 0.041 | 0.090 | 0.149 |
| oldest_open_first | 0.525 | 0.498 | 0.468 | 0.028 | 0.059 | 0.102 |
| closest_promise_first | 0.815 | 0.759 | 0.690 | 0.041 | 0.087 | 0.143 |
| random_expectation | 0.142 | 0.142 | 0.142 | – | – | – |

Paired bootstrap over test days (risk model minus each baseline, precision):

- risk_minus_oldest_precision_at_10: +0.281 (95% CI +0.254 to +0.307)
- risk_minus_oldest_precision_at_25: +0.252 (95% CI +0.232 to +0.272)
- risk_minus_oldest_precision_at_50: +0.214 (95% CI +0.199 to +0.231)
- risk_minus_closest_promise_precision_at_10: -0.009 (95% CI -0.028 to +0.012)
- risk_minus_closest_promise_precision_at_25: -0.010 (95% CI -0.025 to +0.005)
- risk_minus_closest_promise_precision_at_50: -0.008 (95% CI -0.019 to +0.003)

Leakage controls: features use only information timestamped before the decision day; seller/category/state late rates use deliveries strictly before the decision day; training pairs limited to deliveries before 2018-01-01; model fit once at the cutoff; identical open-order population for every strategy; orders already past their promised date on day d are excluded (their outcome is already known).
