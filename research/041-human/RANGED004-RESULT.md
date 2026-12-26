# RANGED004 — completed cross-play tournament

2026-12-26. Server code 34c18af3ec44ded83035737457f4c95f35a79a31. Archive ranged004-20261226-185142-910428.tar.gz SHA256 bb840cf795b3dec67e410d20616b6588421f517b80eb67c159dae78a05aa1574. Exit 0; report SHA256 7d995ac51b975e7047732e5fc87611deac8989c0d01b4626d1c84e7eed244429; plan 50340d888bcb6c82bf5e24d74e84b9072ff301ef04c4d56309786d1a0ff24ee4; paired-summary 19d18303152b052c75128d7e1fcece637968eadb44fdf2d422271925079721ce. Raw run /mnt/pci1_hp/Projects/VCMI-NeuralAI/castle-ranged004/20261226-185142-910428. 256/256 new full battles; 7/7 previous battle regressions PASS according to report; 31 unit tests passed in server log; 32028 new decisions; 422.153s wall; 12 workers; no cap or errors. Frozen TACTIC002 B, same initial B13 equal armies, seeds 993101..993116. No training/promotion.

Independent audit of uploaded archive: 4481/4481 manifest payload sizes and SHA256, exact archive coverage; 256 unique schedule keys and job/result/report equality and result/request/audit/decision hashes, 32028 consecutive decision records matched against tactic notes, active policy identity and independent memory-side identities; base choices equal recorded baseline; zero-bootstrap and isolation receipts, matched starting RNG digest in each of 16 seed groups, reseed/roll JSON equality, noncapped winner and own loss arithmetic from reported final counts and root creature values. Recalculated all24 comparison totals and robust verdicts from reported metrics (not the bootstrap intervals). Regression agreement accepted from server report, not rerun here. No independent engine replay, forecast inference, native ACTION/HIT digest or policy-state transition recomputation. Archive not published on GitHub.

## Attacker wins /16 (rows attack, columns defense)

| |BASE|RAID|RANGED|TEAM|
|---|---:|---:|---:|---:|
|BASE|14|0|11|0|
|RAID|15|10|0|0|
|RANGED|16|12|16|16|
|TEAM|16|16|10|16|

## Attacker own loss %, means

| |BASE|RAID|RANGED|TEAM|
|---|---:|---:|---:|---:|
|BASE|89.11|100|96.47|100|
|RAID|80.71|82.24|100|100|
|RANGED|55.77|88.35|70.77|48.62|
|TEAM|48.48|73.09|92.81|65.65|

Robust (predeclared point-estimate comparison with BASE on same side against same opponent, not statistical proof): RAID attack false (2/4 not worse, -11 wins vs RANGED); RAID defense true (4/4); RANGED attack and defense true (4/4 each); TEAM attack and defense true (3/4 each). Attacker wins BASE25, RAID25, RANGED60, TEAM58 /64; defender BASE3, RAID26, RANGED27, TEAM32 /64. Overall side appearances incl self-play: BASE28, RAID51, RANGED87, TEAM90 /128. Not independent samples; self-play contributes one winner by definition. Head-to-head across both sides: TEAM beats RAID32:0; RANGED beats RAID28:4; RANGED beats TEAM22:10. Baseline asymmetry remains (14:2 on fresh seeds, not always 16:0). Thus improvements are not exclusively exploitation of BASE, but limited to current opponents and one army formation.

## Tactical observations from recorded traces (descriptive, not causal)

TEAM used second-stack (royal griffin) raids only as defender against BASE: 24 griffin and21 angel raids, 45 total, 43 pursuit-intercept decisions; zero griffin raids in other seven side/opponent combinations (including TEAM self-play on both sides). No proof that second-raider option causes aggregate strength. TEAM also 19 pursuit-intercept decisions as attacker against BASE, 1 vs RAID; defender vs RAID 2. Need distinguish explicit raid from ordinary griffin melee.

RAID attacker vs RANGED or TEAM: 0/16 wins in each, all own shooters destroyed by start of round4, opponent observed ranged supremacy at round4 in all16 per cell. RAID still made32 sorties per cell and all32 observed next activations/return actions. Executing a raid and return is not sufficient. In example seed993101, RAID's first two shooter attacks (zealots and marksmen) target enemy archangels while the other side shoots own zealots. Not evidence of optimal target rule.

RANGED attacker vs TEAM defender:16/16 wins, natural own loss48.62%, mean own shooter remaining29.56% of initial shooter value, archangel survivors2.75; TEAM loses all shooters. Both sides exactly16 first raids, all return at next observed activation. RANGED first raid always targets marksmen1:1, TEAM first raid always zealots0:4. At start round2 shooter HP RANGED700 vs TEAM434.8 (mean, all16), round3 613.7 vs321.8, round4 527.4 vs205.1. RANGED observed ranged supremacy round5 in6 and round6 in10. Seed993101 steps3/4: RANGED griffin cover[105,106] vs TEAM griffin WAIT[73,74]; step15 TEAM griffin fallback cover[102,103]; step16 RANGED angel melee marksmen[42,43]; step17 TEAM angel melee zealots[91,92]; both retreat steps18/19. Different target, position, and allied movements confounded. Need actual legal menu at raid step and before griffin decision to test whether blocking and/or scoring caused choices.

TEAM attacker vs RANGED defender: TEAM10/16 wins but 92.81% own losses, no surviving own shooters even in wins; RANGED observed supremacy in all16 (round6 in9, round7 in7), yet wins6/16. Both first raids always zealots. Shooter supremacy is valuable but not sufficient for victory, and losing it is not automatically terminal defeat. RANGED shooter retention5.12% averaged including defeats. Need examine follow-up after own shooters disappear, including no_own_ammo_release.

## Next proposed research (requires owner approval)
Keep all prior strategies and negative controls. First establish two-sided seeded mid-battle capture/replay with exact full prefix, root RNG, both tactic memories before action, actual legal graph, natural suffix parity. RANGED004 archive only includes opening request and per-turn compact records; not saved intermediate binaries or full menus. Do not claim existing single-side adapter directly restores these. A practical pilot: 3 matchups (RANGED vs TEAM, TEAM vs RANGED, RAID vs RANGED), predefined early source seeds, examine griffin pre-raid support, first angel target/footprint, shooter focus and later response after loss of shooting advantage. Use actual source trajectories; controls separate target from footprint, record equal-budget opponent responses and actor identities; paired new hidden seeds and independent continuation policies. No outcomes used to pick best move before evaluation. Larger 24-root research only after capture pilot. Preserve prior 48 holdout positions and defer pooled A exam. No new training or battles initiated.
