# PROGRESS037 — holdout result (2026-12-23)
Published report: research-results commit 879e0d887d9d1541288bbaefbc30722e7deb8136, research/castle/progress036/castle037/holdout.json, Git blob d112610b96dceaa9152f549c9aae096d0c431edd. User-uploaded report(20261223-130008).json matches Git blob exactly; SHA-256 95d6efb9cb3451cc5c80bf4912bad43de75a3d564d306d84eb72d5ad77199eea.
Task 06bfc80704ccd4aeb91585fba943f85b706eff75. Independent recomputation from 576 rows: full Cartesian grid (3 generations/candidates x2 teams x3 opponents x16 new seeds 890001–890016 x2 sides); 576 COMPLETE, no caps, 576 distinct result hashes, one unique initial hash overall, no initial mismatch. No direct verification of server raw journals/weights, only compact report and hashes. All teams tested in same fixed Castle mirror configuration; new random seeds are not new initial formations.
| Candidate | Wins /96 | Enemy army-value loss % | Own loss % | AttackFirst /32 | RetaliationAware /32 | Frozen G6 /32 |
|---|---:|---:|---:|---:|---:|---:|
| G0020 A |75|96.320833|84.760417|30|14|31|
| G0020 B |72|96.727083|79.160417|28|16|28|
| G0031 A |49|93.379167|89.956250|25|11|13|
| G0031 B |87|98.460417|73.108333|31|24|32|
| Warm A (from G0030, G0031 corpus)|67|96.358333|83.481250|28|15|24|
| Warm B (same)|67|95.875000|83.306250|27|9|31|

Primary report rule: enemy loss first; own loss only if every paired enemy outcome equal, paired seed bootstrap, no caps, 16 seeds, no mismatched initials. G31 A vs G20 A WORSE (-2.941667 pp enemy, CI95 [-4.929427,-0.907760]; +5.195833 own). G31 B vs G20 B INCONCLUSIVE on primary (+1.733333 pp enemy, CI [-0.083385,3.356302]; -6.052083 own, CI [-9.100156,-2.777031]; +15.625 pp win rate). Warm A vs G20 A INCONCLUSIVE (+0.0375 enemy, -1.279167 own); warm B vs G20 B INCONCLUSIVE (-0.852083 enemy, +4.145833 own). G31 B strongest observed across metrics in this exam; not a formal universal superiority/promotion. RetaliationAware hardest for all six, G31 B 24/32 wins. G31 B wins 42/48 side0 and45/48 side1. Earlier history G31 B 84/96, G20 A78/96, G20 B76/96, warm A68/96. 
Recommended next (not executed): preserve G20 A and G31 B as working reference candidates, G20 B and warm A as alternatives; compare warm vs cold over several starting generations with identical corpora, matched budgets and seed replicates; add varied mirror formations/scenarios, independent final test split not used to select these candidates; target improvements against RetaliationAware. No automatic promotion or training started. Holdout now consumed for selection, not for final unbiased assessment. Universal trainer deferred until new models are ready (see ../trainer/UNIVERSAL-TRAINER-ARCHITECTURE.md).
