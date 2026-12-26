# TACTIC003 read-only diagnostics — parallel to 054-residual

No new battles, no new training and no change to frozen models. Reviewer 6c9e289 is developing pairwise residual separately.

## Measured-data exploratory abstention test (already executed locally)

Archive SHA256 00f3e72f789c9e6e90656fce88101a6d39a4c762d4a037bf639eb8a04aa8afc9, exact 144 train roots (72 per team), outcomes SHA pinned to TACTIC003 result. No test roots used. Delta utility = enemy loss gain - 0.5 * own loss change, in percentage points, as proposed by reviewer. For each of 3 measured alternatives to the recorded action, use four matched continuations (seed940101/2 and both greedy005/025). Compare (a) select max mean utility if positive, (b) abstain unless all four utilities >3 pp, select by max minimum, tie lower action ID. Evaluate selected actions on seed940103/4 × both policies. No selection using those second-block values. This is post hoc same-position transfer, NOT independent source-battle generalization, NOT an ensemble of learned predictors. Recorded action may be exploratory rather than exact deterministic baseline; do not call it a deployed correction or use future measured outcomes at runtime.

| Team | Gate | Changes/72 | Positive eval mean among changed | Negative | All four eval positive | Enemy delta per changed | Own delta per changed | Utility per all roots incl no changes |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| A | mean >0 |46|40|4|22|4.9739|-2.6761|4.0326|
| A | min >3 |8|8|0|6|10.8625|-7.25|1.6097|
| B | mean >0 |42|37|5|14|1.6940|-5.2024|2.5056|
| B | min >3 |4|4|0|3|1.9250|-13.6375|0.4858|

The strict gate reduces observed wrong changes but also cuts aggregate benefit/coverage. Do not select threshold solely for 12/12 or treat outcomes as confidence bounds. All 12 strict alternatives replace original melee; nine MOVE, two WAIT, one different MELEE. All in rounds2,3,6, not opening. Exact 12 roots in TACTIC003-strict-transfer.csv; two B alternatives have zero enemy change and save own value. No generalized preference for retreat/wait is proven.

## Server journal diagnostic (prepared, not yet executed)

Run python3 research/041-human/tactic003_readonly.py --selftest, then python3 research/041-human/tactic003_readonly.py. Default server run is exact 20261226-003039-499974. No network/engine/numpy dependencies. Pinned report/position/outcome/exam SHA. Read exact source forecasts for train only: verify legal menu, preaction canonical root identity, raw graph hash, source model, recorded action, and full legal greedy005 choice from stored forecasts; return exact 10-column forecasts for measured actions and true greedy action. Report whether true greedy was measured; never fabricate label if absent. This is intended to resolve residual anchoring and avoid redundant inference. Compare 384 full exam pairs (candidate/reference and ablation/reference, A/B): verify journal SHA against lifecycle, exact model and result identities, legal choices; identify first action divergence only while canonical observations and prior executed actions match. State mismatch separately, opponent mismatch separately. Store outcome deltas and exact turn, round, action types, legal IDs, slots. Exam logs lack full per-action graphs/forecasts and explicit active creature ID; no reconstruction claimed. Not proof the first divergent action alone caused loss. Existing exam already exposed, use only diagnosis, not tuning/final exam. If raw logs removed, record failures and archive partial data. No old files modified. Built-in pure logic self-tests before processing; full server integration has not run. Archive automatically generated under ROOT/archives/tactic003-readonly-*.tar.gz. Share train forecasts with reviewer; exam diagnostic not to become training labels. Preserve existing linear residual plan.
