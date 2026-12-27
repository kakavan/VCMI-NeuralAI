# NIGHT056 — complete, SF independent confirmation, acceptance FAIL

2026-12-27. Code 7fa6d91abf2ffa2e02b7c15fddf2b59bdf7384bc. Archive night056-20261226-232952-1032468.tar.gz, assembled from two parts; SHA256 f3bfb6a2aeb08deb45e9352d307e699c66de99547703ae93a8ac91d063e364ba; original and both part checksums verified. Raw run /mnt/pci1_hp/Projects/VCMI-NeuralAI/castle-night056/20261226-232952-1032468. Report SHA 34c3efb0d4372b08bc0a3656795c6918fad707a1b129b09e0e21c568ee5859b0; A-plan b7bb961e9f1f98e3ce71fd76eeec67e297e3a683c2735e511af1310bb4207b79; A-summary c6d8b1145de010addaaaabfda40c149261d20a7d715331f8341c838c7e0c04d5; B-plan 8f1e328e8c50ab3e37de4e5421e96c004ecfc899e4658daa7393a6b08aa5b3e0; B-summary f127e6683da7b5f1e4bd22150fc13dc417da78fce5ee34cb258b9702c6ce59c0; selection b5c944a0a4c2e5455adebc84200ebc05cf7498d7defb90590d8f8a22d23597e4; regression-plan aa8dc574090222c5eed04306c4bd15914523c0267052c1a837dcc7563ed897ad; A-results 4b88e9630b6f9199f38373ecbf6eb5fdb375ec3fa9da0942b3e609d37ad9c6b7; B-results de35860ea6648c638da7693b77999fd9818dcc4c3f7d419a8af02b425dccfb00.

Exit0, NIGHT056_COMPLETE, candidate sf, candidate_screen false. 63 tests reported OK; R27/27 (2730 decisions), A2496/2496 (335150), B3120/3120 (413470). Total5643 battles,748620 new decisions,751350 incl regressions; 9124.113s wall 12 workers; no errors. Pilots39/15 included in A/B, not extra games. Same R1C engine, frozen B, equal Castle B13. Native root snapshots, no new intermediate plan-memory teacher roots. No training/promotion. Free bytes after pilot A585858146304, at end336779743232 (~313.65GiB), decrease ~231.97GiB; free-space change not exact run size, may include other writes. Removed 100GiB cap allowed completion; reserve10GiB. No need to delete evidence before next scoreboard.

## Independent compact archive audit
Exact manifest coverage and SHA/size for all19247 payloads, all5643 plan/job/result joins and result digests, receipts and reported root identity/zero-bootstrap/omitted-prefix proof. All27 regression results equal six expected signatures in supplied frozen regression plan (not separately compared against original HUMAN004 raw archive in this audit). Full traces available for 81 sampled lanes (27 R,39 A,15 B),10003 decisions: verified decision array digest, decision/note correspondence (step, side, serial, choice, actor, round, values, request hash, action), contiguous step and both memory chains; actual digest of every included receipt file. All40 paired context comparisons and160 metric estimates independently recomputed from per-game result data, including individual seed deltas, mean, one-sided and two-sided intervals, approximate centered bootstrap p, Holm decisions, win counts and plan counts. All compared root RNG receipts equal within paired groups. Archive compact by design: cannot independently verify missing full traces for remaining5562 games, native event digest, raw terminal arithmetic, engine legality/inference or true RNG derivation for all games. No engine replay here. Results conditional on one formation and fixed opponents. A used for selection/development; B spent, cannot be reused as fresh confirmation after future changes.

## Stage A — 64 paired seeds 998101..998164
Table own-loss deltas pp vs H1 (negative better), wins in parentheses /64. H1 base wins listed.
|Side / opponent|H1 wins|S|F|SF|G|
|---|---:|---|---|---|---|
|Attack BASE|64|-4.586 (64)|-.075 (64)|-1.255 (64)|+4.649 (64)|
|Attack RAID|51|+3.659 (46)|+6.626 (24)|-1.771 (53)|-1.491 (48)|
|Attack RANGED|64|+1.294 (64)|-.475 (64)|+1.004 (64)|+1.257 (64)|
|Attack TEAM|64|-.069 (64)|+.313 (64)|-1.397 (64)|+.743 (64)|
|Defense BASE|23|-51.369 (64)|-40.209 (64)|-50.836 (64)|-50.793 (64)|
|Defense RAID|64|+3.712 (64)|+.141 (64)|+.640 (64)|+.813 (64)|
|Defense RANGED|0|0 (0)|0 (0)|-.609 (6)|0 (0)|
|Defense TEAM|36|+.020 (35)|-.055 (37)|-.035 (36)|-.028 (37)|

S and F fail A screen (attack RAID wins46 and24 vs51), G and SF eligible; both 1 improved context, SF mean own delta -6.782pp vs G -5.606pp, selected by fixed ranking. S mean -5.917, F -4.217, not eligible. S starts never follow up, F starts never override first attack, consistent with declared ablation from aggregate counts. Defense BASE: S and F each sufficient to show large improvement under tested variants, but no pure causal decomposition of identical trajectories, first-hit and followup effects can interact. In attack RAID SF preserved wins vs isolated mechanisms (S/F), useful observation. G improved spatial rules/cancellation do not imply stronger outcomes; G attack BASE loses shooter retention -10.078pp and own +4.649pp. G not tested in B. No posthoc universal fusion or opponent-name classifier.

## Stage B — 208 fresh paired seeds 999101..999308
|Side / opponent|H1 wins|SF wins|Own H1→SF %|Own delta pp, one-sided lower/upper 95%|Enemy delta pp|Shooter delta pp|Noninferiority|
|---|---:|---:|---|---|---:|---:|---|
|Attack BASE|208|208|58.115→57.775|-.341 [-1.675,.971]|0|-3.173|pass|
|Attack RAID|161|180|89.003→86.096|-2.907 [-4.037,-1.785]|+.419|+2.970|pass|
|Attack RANGED|208|208|70.863→70.428|-.435 [-1.379,.523]|0|+3.623|pass|
|Attack TEAM|208|208|49.337→47.363|-1.973 [-2.481,-1.450]|0|-8.217|FAIL|
|Defense BASE|92|208|96.231→47.702|-48.528 [-49.682,-47.387]|+3.853|+32.879|pass|
|Defense RAID|208|208|63.702→63.079|-.624 [-1.243,.001]|0|+.374|pass|
|Defense RANGED|0|24|100→98.890|-1.110 [-1.490,-.756]|+9.584|0|pass|
|Defense TEAM|121|121|92.657→92.542|-.115 [-.202,-.038]|+.146|+.430|pass|

SF own mean lower in all8; total descriptive wins1206→1365/1664 (shared mirror control, not independent samples); mean own delta -7.004pp dominated by defense BASE. HUMAN004 attack RANGED +4.81pp loss regression not reproduced: B -0.435pp, upper95+.523 passes. Attack TEAM shooter loss persists: delta -8.217pp, one-sided lower95 -9.549 (required >=-5). Seven of eight noninferiority contexts pass; superiority only defense BASE survives Holm vs -2pp threshold (p=.00012498; attack RAID p=.09111). Two improvements required, gate false both reasons. Preserve H1 as working champion, SF research candidate, keep G/S/F and negative evidence. Do not equate aggregate win increase with passing gate. No gate change or re-use of B as new exam. 
## Roadmap / next run
Reviewer roadmap c6df4e0 research/056-roadmap/ROADMAP.md and scoreboard fbc53b0fc6a6648b9901d559508bd3d4ec307524 received. GitHub compare proves scoreboard exactly one commit ahead of night code7fa6d91, only five new files (STEP0-SCOREBOARD.md, scoreboard.py, pack_scoreboard.py, run_scoreboard_server.sh, test_scoreboard.py). No old battle code changes. A full grid eligible for reuse via job and receipt validation; expected import2496 (448 H1 control +2048 variants), play320 missing BASE-control cells plus12 same-job first-seed repeats=332 new games. Scoreboard is development, not new exam; server execution not yet verified. Run pinned scoreboard in separate checkout/branch, don't alter raw NIGHT056 or merge into main. Next prioritize reproducible measurement then engine-verified FizMiG calculators and portable midbattle snapshots with both policy/plan memories, then lessons and arbitration; use equal armies, no morale/luck research, no old48 holdout, no new weights until appropriate validated trajectory-grouped labels. No further reviewer assignment. 
