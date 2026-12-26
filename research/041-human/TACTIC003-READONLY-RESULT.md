# TACTIC003 read-only diagnostic result — 2026-12-26

Archive tactic003-readonly-20261226-135359-757602.tar.gz SHA256 c7379cedba5fe552146e201c1bc45b0c24f8dbcd3db94e02a7881fcfea1298b9. All three manifest-listed payloads and exact archive coverage checked. report.json SHA256 6a00fe2a565fcc1fda39baaecc89897ebdc63da1b01a7570d19b161f2b34c44b; train-baseline-forecasts.json 1a88ff5029225f361f5eaf4e889dd7c2b564385144fabb5a8a6dec4408037e4c; exam-first-divergence.json 10aa4ce386071c430b52a213b5c6bcae594d2823c3c90ffbb57698992829a362. COMPLETE, no errors, no training or new battles. All 144 train identity joins and 576 measured action IDs/types/rounded forecast final columns match the original TACTIC003 archive (positions.json). All 384 exam keys, enemy/own/win differences match original exam. All 384 records mark FIRST_OWN_CHANGE on the designated model side, actions legal and distinct, shared_actions=turn-1. Underlying full source/exam journals not copied into this diagnostic archive; their audit reported by server script, not independently repeated here.

## Exact baseline anchors for reviewer
| Team | Train roots | Recorded=deterministic greedy005 | Greedy measured | Greedy not measured | Explore flag |
|---|---:|---:|---:|---:|---:|
| A |72|71|72|0|1|
| B |72|60|60|12|13|

132 eligible roots / 528 measured state-actions / 396 alternative-to-greedy comparisons. For A 2300530-t82 re-anchor recorded59 to measured deterministic37 (use actual measured outcome, not recorded label). B exclude from baseline-paired training the following 12 roots, unless later measure the actual baseline; no new battles needed for first pilot. Do not equate exploration flag with changed action (13 exploratory B but12 mismatches).
| B root | Recorded | True greedy005 absent from menu |
|---|---:|---:|
|2300511-t16|1039|1014|
|2300521-t52|685|677|
|2300526-t57|787|830|
|2300530-t16|795|778|
|2300541-t30|862|852|
|2300542-t50|533|812|
|2300558-t75|220|184|
|2300559-t20|171|920|
|2300561-t16|983|994|
|2300569-t45|845|726|
|2300588-t16|654|778|
|2300590-t47|799|753|

Recomputed previous strict transfer using exact greedy anchors and only 132 eligible roots. Identical 8 selected A/4 B; positive mean E gain−0.5 own change on second seed block for all12; A mean enemy +10.8625pp, own −7.25pp; B +1.925pp, own −13.6375pp. Strict minimum >3pp across four select continuations (seed940101/2 and both policies); evaluate remaining four (940103/4 and both policies). Same-state retrospective result, NOT independent generalization or learned ensemble. Source groups 72 A,60 B; do not treat 396 comparisons as independent states. All 10 stored forecast columns provided by server diagnostic; no need to re-infer them, first8 exact expert forecasts, last2 total forecasts. No test roots in training export.

## First divergence, exam paired candidate/reference and ablation/reference
| Variant | Pairs | First change round1 | First change turn1 | First change turn2 | Lost wins | Gained wins |
|---|---:|---:|---:|---:|---:|---:|
| A candidate |96|94|48|0|17|13|
| A ablation |96|96|48|48|25|6|
| B candidate |96|95|48|43|39|6|
| B ablation |96|66|0|35|16|11|

B candidate first change melee->different melee95/96, move->shoot1. A candidate melee->melee54, melee->defend4, move->defend11, wait->defend1, shoot->shoot1, move->wait9, melee->shoot16. A ablation melee->melee96. All first divergences are choice changes on same canonical state, not observed state or opponent divergence.
B candidate transitions:
- 906->904, 48 pairs, turn1, single canonical graph bf721c57b66eac3127c253387393dc9ae4a8032b6915ffe52975de74979654, mean enemy −4.7166667pp / own +6.8541667pp; 16 lost wins,5 gained.
- 888->883, 26 pairs, turn2, three distinct canonical graphs (21 at ca7ad653fcf3107c9ba7f28b0c9de9f74640aeea133b05d91ad34fb5dd2869dc; four at bd515304242940a86fa4b5e0832915a9353be6909883f7371b9d73cee8f59fea), mean enemy −26.6384615pp / own +14.2461538pp;17 lost,1 gained.
- 874->870, 8 pairs, turn2, two distinct graphs, mean enemy −14.875pp / own +20.2pp;5 lost,0 gained.
Top two transitions cover 74/96 comparisons, 33/39 lost wins, not independent root positions. Entire model differs after the first choice, so NOT causal evidence that one changed action caused these outcomes. Cannot infer target hex/active stack solely from numeric action IDs or queue; exam journal lacks full graph and forecasts. A candidate and ablation both 895->904 on identical opening state in48 attacker cases; A ablation all96 first change round1. Opening degradation despite only 5/192 round1 sampled roots is an observed coverage mismatch, not proof of cause.

Next independent work: targeted matched first-action interventions: capture the exact opening and second-decision states under verified replay, force reference or alternative action, then identical frozen TACTIC002 continuations, shared hidden seeds and two policies. Start with B 906/904 and 888/883 (and 874/870 if root identity/legality validated). Record actor, target, destination, observed damage, legal WAIT/support alternatives, terminal enemy/own losses, next activation. Test snapshots vs Gym only after same root/prefix/engine observation parity. No global rule or automatic promotion. Do not use examined seed outcomes for final residual holdout; fresh full-battle exam remains necessary. This document does not launch a new campaign.
