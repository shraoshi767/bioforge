# What-if simulator sanity report

- Generated (UTC): 2026-11-30T03:44:08+00:00
- Model bundle: `20261129-175050`
- Inputs: synthetic profiles in `tests/fixtures/profiles.yaml`; no raw or locked data used.
- Counter-intuitive means a model probability rises by more than 1.0 percentage point for a configured lower-estimate scenario. This is a diagnostic flag, not a causal or clinical claim.

## Counter-intuitive shifts

| Profile | Change | Condition | Increase |
|---|---|---|---:|
| obese | alcohol=false | diabetes | +1.234448 pp |
| mixed | weight=59.0 | stroke | +2.344728 pp |
| treated | weight=67.0 | stroke | +1.086750 pp |

## Latency

- 200 sequential `/whatif` calls through FastAPI `TestClient`; each used the high-risk synthetic `obese` profile with empty changes (including suggestion scoring).
- Test-only limiter raised to 250 calls/minute (configured application limit: 120/minute) so the 200-call benchmark could complete.
- Median: **858.530 ms**.
- 95th percentile (nearest-rank): **1660.260 ms**.
- Performance target (<150 ms p95): **not met**.
- Machine: `Windows-10-10.0.26200-SP0 (AMD64, Intel64 Family 6 Model 186 Stepping 2, GenuineIntel)`.

## Baseline vs simulated probabilities

Probabilities below are the model output as returned; no calibration or output values were altered. Measured-BMI obesity rows are not model probabilities.

| Profile | Lever value | Condition | Baseline probability | Simulated probability | Difference | Flag / note |
|---|---|---|---:|---:|---:|---|
| healthy | weight=49.75759999999999 | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | weight=49.75759999999999 | diabetes | 0.070522% | 0.010000% | -0.060522 pp |  |
| healthy | weight=49.75759999999999 | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | weight=49.75759999999999 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 18.5 |  |
| healthy | weight=49.75759999999999 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | weight=56.0 | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | weight=56.0 | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | weight=56.0 | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | weight=56.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | weight=56.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | weight=66.0 | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | weight=66.0 | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | weight=66.0 | stroke | 0.212672% | 0.173110% | -0.039561 pp |  |
| healthy | weight=66.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 24.5 |  |
| healthy | weight=66.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | activity=false | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | activity=false | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | activity=false | stroke | 0.212672% | 0.291645% | +0.078974 pp |  |
| healthy | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | activity=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | activity=true | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | activity=true | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | activity=true | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | activity=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | alcohol=false | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | alcohol=false | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | alcohol=false | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | alcohol=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | alcohol=true | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | alcohol=true | diabetes | 0.070522% | 0.010000% | -0.060522 pp |  |
| healthy | alcohol=true | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | alcohol=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | fruit=false | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | fruit=false | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | fruit=false | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | fruit=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | fruit=true | hypertension | 1.511970% | 1.511970% | +0.000000 pp |  |
| healthy | fruit=true | diabetes | 0.070522% | 0.070522% | +0.000000 pp |  |
| healthy | fruit=true | stroke | 0.212672% | 0.212672% | +0.000000 pp |  |
| healthy | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 20.8 -> 20.8 |  |
| healthy | fruit=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| healthy | smoking | — | — | — | — | — | smoking change unavailable for this answer |
| high_blood_pressure | weight=63.0 | hypertension | 29.861111% | 19.962067% | -9.899044 pp |  |
| high_blood_pressure | weight=63.0 | diabetes | 5.491329% | 3.856407% | -1.634923 pp |  |
| high_blood_pressure | weight=63.0 | stroke | 2.476359% | 2.851343% | +0.374984 pp |  |
| high_blood_pressure | weight=63.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 21.8 |  |
| high_blood_pressure | weight=63.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | weight=78.0 | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | weight=78.0 | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | weight=78.0 | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | weight=78.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | weight=78.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | weight=88.0 | hypertension | 29.861111% | 39.634836% | +9.773725 pp |  |
| high_blood_pressure | weight=88.0 | diabetes | 5.491329% | 7.592975% | +2.101646 pp |  |
| high_blood_pressure | weight=88.0 | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | weight=88.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 30.4 |  |
| high_blood_pressure | weight=88.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | activity=false | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | activity=false | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | activity=false | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | activity=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | activity=true | hypertension | 29.861111% | 29.399142% | -0.461969 pp |  |
| high_blood_pressure | activity=true | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | activity=true | stroke | 2.476359% | 1.282732% | -1.193627 pp |  |
| high_blood_pressure | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | activity=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | alcohol=false | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | alcohol=false | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | alcohol=false | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | alcohol=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | alcohol=true | hypertension | 29.861111% | 39.634836% | +9.773725 pp |  |
| high_blood_pressure | alcohol=true | diabetes | 5.491329% | 2.596636% | -2.894693 pp |  |
| high_blood_pressure | alcohol=true | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | alcohol=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | fruit=false | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | fruit=false | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | fruit=false | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | fruit=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | fruit=true | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | fruit=true | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | fruit=true | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | fruit=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | smoking="current" | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | smoking="current" | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | smoking="current" | stroke | 2.476359% | 3.581652% | +1.105293 pp |  |
| high_blood_pressure | smoking="current" | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | smoking="current" | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_blood_pressure | smoking="former" | hypertension | 29.861111% | 29.861111% | +0.000000 pp |  |
| high_blood_pressure | smoking="former" | diabetes | 5.491329% | 5.491329% | +0.000000 pp |  |
| high_blood_pressure | smoking="former" | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| high_blood_pressure | smoking="former" | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.0 -> 27.0 |  |
| high_blood_pressure | smoking="former" | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | weight=53.0 | hypertension | 22.904110% | 12.536922% | -10.367188 pp |  |
| high_glucose | weight=53.0 | diabetes | 5.154639% | 2.596636% | -2.558003 pp |  |
| high_glucose | weight=53.0 | stroke | 0.952381% | 1.282732% | +0.330351 pp |  |
| high_glucose | weight=53.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 21.2 |  |
| high_glucose | weight=53.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | weight=68.0 | hypertension | 22.904110% | 22.904110% | +0.000000 pp |  |
| high_glucose | weight=68.0 | diabetes | 5.154639% | 5.154639% | +0.000000 pp |  |
| high_glucose | weight=68.0 | stroke | 0.952381% | 0.952381% | +0.000000 pp |  |
| high_glucose | weight=68.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | weight=68.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | weight=78.0 | hypertension | 22.904110% | 32.282637% | +9.378528 pp |  |
| high_glucose | weight=78.0 | diabetes | 5.154639% | 5.491329% | +0.336690 pp |  |
| high_glucose | weight=78.0 | stroke | 0.952381% | 1.191781% | +0.239400 pp |  |
| high_glucose | weight=78.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 31.2 |  |
| high_glucose | weight=78.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | activity=false | hypertension | 22.904110% | 22.904110% | +0.000000 pp |  |
| high_glucose | activity=false | diabetes | 5.154639% | 5.154639% | +0.000000 pp |  |
| high_glucose | activity=false | stroke | 0.952381% | 0.952381% | +0.000000 pp |  |
| high_glucose | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | activity=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | activity=true | hypertension | 22.904110% | 19.161677% | -3.742433 pp |  |
| high_glucose | activity=true | diabetes | 5.154639% | 5.154639% | +0.000000 pp |  |
| high_glucose | activity=true | stroke | 0.952381% | 0.636070% | -0.316311 pp |  |
| high_glucose | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | activity=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | alcohol=false | hypertension | 22.904110% | 22.904110% | +0.000000 pp |  |
| high_glucose | alcohol=false | diabetes | 5.154639% | 5.154639% | +0.000000 pp |  |
| high_glucose | alcohol=false | stroke | 0.952381% | 0.952381% | +0.000000 pp |  |
| high_glucose | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | alcohol=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | alcohol=true | hypertension | 22.904110% | 27.432278% | +4.528168 pp |  |
| high_glucose | alcohol=true | diabetes | 5.154639% | 1.808184% | -3.346455 pp |  |
| high_glucose | alcohol=true | stroke | 0.952381% | 0.952381% | +0.000000 pp |  |
| high_glucose | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | alcohol=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | fruit=false | hypertension | 22.904110% | 22.904110% | +0.000000 pp |  |
| high_glucose | fruit=false | diabetes | 5.154639% | 5.154639% | +0.000000 pp |  |
| high_glucose | fruit=false | stroke | 0.952381% | 0.952381% | +0.000000 pp |  |
| high_glucose | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | fruit=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | fruit=true | hypertension | 22.904110% | 22.904110% | +0.000000 pp |  |
| high_glucose | fruit=true | diabetes | 5.154639% | 5.154639% | +0.000000 pp |  |
| high_glucose | fruit=true | stroke | 0.952381% | 0.952381% | +0.000000 pp |  |
| high_glucose | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 27.2 -> 27.2 |  |
| high_glucose | fruit=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| high_glucose | smoking | — | — | — | — | — | smoking change unavailable for this answer |
| obese | weight=89.0 | hypertension | 49.140768% | 39.634836% | -9.505932 pp |  |
| obese | weight=89.0 | diabetes | 7.763236% | 6.760937% | -1.002299 pp |  |
| obese | weight=89.0 | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | weight=89.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 30.1 |  |
| obese | weight=89.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | weight=104.0 | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | weight=104.0 | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | weight=104.0 | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | weight=104.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | weight=104.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | weight=114.0 | hypertension | 49.140768% | 52.173913% | +3.033145 pp |  |
| obese | weight=114.0 | diabetes | 7.763236% | 11.658718% | +3.895481 pp |  |
| obese | weight=114.0 | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | weight=114.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 38.5 |  |
| obese | weight=114.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | activity=false | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | activity=false | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | activity=false | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | activity=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | activity=true | hypertension | 49.140768% | 46.891854% | -2.248914 pp |  |
| obese | activity=true | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | activity=true | stroke | 1.282732% | 1.191781% | -0.090951 pp |  |
| obese | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | activity=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | alcohol=false | hypertension | 49.140768% | 41.599281% | -7.541487 pp |  |
| obese | alcohol=false | diabetes | 7.763236% | 8.997684% | +1.234448 pp | COUNTER-INTUITIVE |
| obese | alcohol=false | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | alcohol=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | alcohol=true | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | alcohol=true | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | alcohol=true | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | alcohol=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | fruit=false | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | fruit=false | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | fruit=false | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | fruit=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | fruit=true | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | fruit=true | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | fruit=true | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | fruit=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | smoking="current" | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | smoking="current" | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | smoking="current" | stroke | 1.282732% | 1.282732% | +0.000000 pp |  |
| obese | smoking="current" | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | smoking="current" | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| obese | smoking="former" | hypertension | 49.140768% | 49.140768% | +0.000000 pp |  |
| obese | smoking="former" | diabetes | 7.763236% | 7.763236% | +0.000000 pp |  |
| obese | smoking="former" | stroke | 1.282732% | 0.843178% | -0.439553 pp |  |
| obese | smoking="former" | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 35.2 -> 35.2 |  |
| obese | smoking="former" | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| kidney_risk | weight=52.21439999999999 | hypertension | 44.317832% | 36.140781% | -8.177051 pp |  |
| kidney_risk | weight=52.21439999999999 | diabetes | 8.997684% | 6.742640% | -2.255044 pp |  |
| kidney_risk | weight=52.21439999999999 | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | weight=52.21439999999999 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 18.5 |  |
| kidney_risk | weight=52.21439999999999 | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | weight=64.0 | hypertension | 44.317832% | 44.317832% | +0.000000 pp |  |
| kidney_risk | weight=64.0 | diabetes | 8.997684% | 8.997684% | +0.000000 pp |  |
| kidney_risk | weight=64.0 | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | weight=64.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | weight=64.0 | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | weight=74.0 | hypertension | 44.317832% | 52.173913% | +7.856081 pp |  |
| kidney_risk | weight=74.0 | diabetes | 8.997684% | 13.499867% | +4.502183 pp |  |
| kidney_risk | weight=74.0 | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | weight=74.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 26.2 |  |
| kidney_risk | weight=74.0 | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | activity=false | hypertension | 44.317832% | 44.317832% | +0.000000 pp |  |
| kidney_risk | activity=false | diabetes | 8.997684% | 8.997684% | +0.000000 pp |  |
| kidney_risk | activity=false | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | activity=false | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | activity=true | hypertension | 44.317832% | 44.317832% | +0.000000 pp |  |
| kidney_risk | activity=true | diabetes | 8.997684% | 8.997684% | +0.000000 pp |  |
| kidney_risk | activity=true | stroke | 2.476359% | 1.191781% | -1.284578 pp |  |
| kidney_risk | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | activity=true | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | alcohol=false | hypertension | 44.317832% | 44.317832% | +0.000000 pp |  |
| kidney_risk | alcohol=false | diabetes | 8.997684% | 8.997684% | +0.000000 pp |  |
| kidney_risk | alcohol=false | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | alcohol=false | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | alcohol=true | hypertension | 44.317832% | 60.116448% | +15.798616 pp |  |
| kidney_risk | alcohol=true | diabetes | 8.997684% | 5.154639% | -3.843045 pp |  |
| kidney_risk | alcohol=true | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | alcohol=true | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | fruit=false | hypertension | 44.317832% | 44.317832% | +0.000000 pp |  |
| kidney_risk | fruit=false | diabetes | 8.997684% | 8.997684% | +0.000000 pp |  |
| kidney_risk | fruit=false | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | fruit=false | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | fruit=true | hypertension | 44.317832% | 44.317832% | +0.000000 pp |  |
| kidney_risk | fruit=true | diabetes | 8.997684% | 8.997684% | +0.000000 pp |  |
| kidney_risk | fruit=true | stroke | 2.476359% | 2.476359% | +0.000000 pp |  |
| kidney_risk | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 22.7 -> 22.7 |  |
| kidney_risk | fruit=true | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| kidney_risk | smoking | — | — | — | — | — | smoking change unavailable for this answer |
| mixed | weight=59.0 | hypertension | 84.654731% | 77.464137% | -7.190594 pp |  |
| mixed | weight=59.0 | diabetes | 38.472622% | 26.119917% | -12.352705 pp |  |
| mixed | weight=59.0 | stroke | 13.402062% | 15.746790% | +2.344728 pp | COUNTER-INTUITIVE |
| mixed | weight=59.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 24.6 |  |
| mixed | weight=59.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | weight=74.0 | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | weight=74.0 | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | weight=74.0 | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | weight=74.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | weight=74.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | weight=84.0 | hypertension | 84.654731% | 88.388626% | +3.733894 pp |  |
| mixed | weight=84.0 | diabetes | 38.472622% | 48.284519% | +9.811896 pp |  |
| mixed | weight=84.0 | stroke | 13.402062% | 12.321387% | -1.080675 pp |  |
| mixed | weight=84.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 35.0 |  |
| mixed | weight=84.0 | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | activity=false | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | activity=false | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | activity=false | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | activity=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | activity=true | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | activity=true | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | activity=true | stroke | 13.402062% | 8.723381% | -4.678681 pp |  |
| mixed | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | activity=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | alcohol=false | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | alcohol=false | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | alcohol=false | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | alcohol=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | alcohol=true | hypertension | 84.654731% | 87.804878% | +3.150147 pp |  |
| mixed | alcohol=true | diabetes | 38.472622% | 21.247485% | -17.225138 pp |  |
| mixed | alcohol=true | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | alcohol=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | fruit=false | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | fruit=false | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | fruit=false | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | fruit=false | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | fruit=true | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | fruit=true | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | fruit=true | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | fruit=true | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | smoking="current" | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | smoking="current" | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | smoking="current" | stroke | 13.402062% | 18.994889% | +5.592827 pp |  |
| mixed | smoking="current" | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | smoking="current" | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| mixed | smoking="former" | hypertension | 84.654731% | 84.654731% | +0.000000 pp |  |
| mixed | smoking="former" | diabetes | 38.472622% | 38.472622% | +0.000000 pp |  |
| mixed | smoking="former" | stroke | 13.402062% | 13.402062% | +0.000000 pp |  |
| mixed | smoking="former" | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 30.8 -> 30.8 |  |
| mixed | smoking="former" | ckd | 16.594930% | 16.594930% | +0.000000 pp |  |
| treated | weight=67.0 | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | weight=67.0 | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | weight=67.0 | stroke | 6.314993% | 7.401743% | +1.086750 pp | COUNTER-INTUITIVE |
| treated | weight=67.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 21.9 |  |
| treated | weight=67.0 | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | weight=82.0 | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | weight=82.0 | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | weight=82.0 | stroke | 6.314993% | 6.314993% | +0.000000 pp |  |
| treated | weight=82.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | weight=82.0 | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | weight=92.0 | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | weight=92.0 | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | weight=92.0 | stroke | 6.314993% | 5.467358% | -0.847636 pp |  |
| treated | weight=92.0 | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 30.0 |  |
| treated | weight=92.0 | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | activity=false | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | activity=false | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | activity=false | stroke | 6.314993% | 10.498793% | +4.183800 pp |  |
| treated | activity=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | activity=false | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | activity=true | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | activity=true | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | activity=true | stroke | 6.314993% | 6.314993% | +0.000000 pp |  |
| treated | activity=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | activity=true | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | alcohol=false | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | alcohol=false | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | alcohol=false | stroke | 6.314993% | 6.314993% | +0.000000 pp |  |
| treated | alcohol=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | alcohol=false | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | alcohol=true | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | alcohol=true | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | alcohol=true | stroke | 6.314993% | 6.314993% | +0.000000 pp |  |
| treated | alcohol=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | alcohol=true | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | fruit=false | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | fruit=false | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | fruit=false | stroke | 6.314993% | 6.314993% | +0.000000 pp |  |
| treated | fruit=false | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | fruit=false | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | fruit=true | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | fruit=true | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| treated | fruit=true | stroke | 6.314993% | 6.314993% | +0.000000 pp |  |
| treated | fruit=true | obesity | not applicable (measured BMI; ok) | not applicable (measured BMI; ok) | BMI 26.8 -> 26.8 |  |
| treated | fruit=true | ckd | 99.990000% | 99.990000% | +0.000000 pp |  |
| treated | smoking | — | — | — | — | — | smoking change unavailable for this answer |
| missing_fields | weight | — | — | — | — | — | no safe weight range |
| missing_fields | activity=false | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=false | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=false | stroke | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=false | obesity | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=false | ckd | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=true | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=true | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=true | stroke | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=true | obesity | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | activity=true | ckd | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=false | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=false | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=false | stroke | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=false | obesity | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=false | ckd | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=true | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=true | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=true | stroke | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=true | obesity | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | alcohol=true | ckd | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=false | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=false | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=false | stroke | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=false | obesity | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=false | ckd | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=true | hypertension | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=true | diabetes | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=true | stroke | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=true | obesity | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | fruit=true | ckd | not applicable (not_applicable) | not applicable (not_applicable) | — |  |
| missing_fields | smoking | — | — | — | — | — | smoking change unavailable for this answer |
| out_of_range | weight | — | — | — | — | — | fixture is intentionally out of range and rejected by request validation |
| out_of_range | activity | — | — | — | — | — | fixture is intentionally out of range and rejected by request validation |
| out_of_range | alcohol | — | — | — | — | — | fixture is intentionally out of range and rejected by request validation |
| out_of_range | fruit | — | — | — | — | — | fixture is intentionally out of range and rejected by request validation |
| out_of_range | smoking | — | — | — | — | — | fixture is intentionally out of range and rejected by request validation |
| acute_symptoms | weight | — | — | — | — | — | emergency fixture bypasses simulation |
| acute_symptoms | activity | — | — | — | — | — | emergency fixture bypasses simulation |
| acute_symptoms | alcohol | — | — | — | — | — | emergency fixture bypasses simulation |
| acute_symptoms | fruit | — | — | — | — | — | emergency fixture bypasses simulation |
| acute_symptoms | smoking | — | — | — | — | — | emergency fixture bypasses simulation |
