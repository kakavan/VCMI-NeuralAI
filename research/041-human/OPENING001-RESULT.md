# OPENING001 R1 — complete result, 2026-12-26

Archive opening001-20261226-144232-768040.tar.gz SHA256 ed5a7fb65a7eb66bd6bd36fc79bb6e78971eb6508be812ec7c3f9b0c77874a91, exit0, 1988 manifest payloads, exact coverage, all hashes/bytes checked. Report SHA 555cacd1142f8e12ad752c299d77d7d9750435147cd8a515697267fe6c1a4288; roots 9e7858a22a896844e1834be0c10ede6142b3baa8507b1ba0638886778bca92c2 (identical to first run); captures 17ec99fd18b84aa566ad985753830d21b761ad62a561b0acc27307b2a7568817; outcomes 8f355c0b33a888924ba9b751bcc488c1d322800bd3ffc4551bba0ccfa1787a7a; paired-summary d0447fbae5894ab0232cc0c69b98fccb4f60aa724cdb7cd8e3a310601438e168; branch-plan bf550d20904d983a33cf4ab1a5c46ac17e99066880bda5d556d565995424d2b8. Complete 6 controls +384 seeded branches, zero caps, 46161 decisions in branch battles. Eight smoke jobs PASS, included in total. 1125.389s total, 1074.084s branch engine wall, 8 workers. No training, no labels promoted. All 384 job digests, paired keys, plan root/prefix/action/seed/policy, environment identity, terminal result hashes/model hashes, source seed, winner, decision counts, losses and stored capture hash equality independently verified. Independent arithmetic verifies all 384 global seeds and 640 existing streams with unchanged bias; 448 root damage draw records and64 streamInit. All 54 comparisons' mean enemy/own/win and enemy CI reproduced exactly (4000 bootstrap draws seed37, paired seed groups). Raw branch journals, full per-branch root captures, snapshot binaries not in compact archive, so cannot independently recheck individual horizons, live engine suffix decisions, actual checkpoint restoration or full root byte equality; server asserts those joins, capture files included. No new independent formation or generalization evidence.

Both players fixed TACTIC002 B, continuation greedy005/025, 8 seeds each (16 lanes/action). Six roots are previously observed exam states, not six independent formations/battles. O01/O03 and O04/O06 nearly duplicate observations/outcomes. Selected alternatives on known states, report both 4-seed blocks; don't train and test on these same positions. Values below are mean percentages (loss relative to initial army), wins out of16.

| Root | Action | Type | Enemy loss | Own loss | Wins |
|---|---:|---|---:|---:|---:|
| O01 |874|baseline|98.3625|90.575|13|
| O01 |870|alt melee|88.7625|94.125|8|
| O01 |923|WAIT|100|64.725|16|
| O01 |294|MOVE|99.5875|67.8875|15|
| O02 |888|baseline|100|76.6|16|
| O02 |883|alt melee|98.8875|80.8|15|
| O02 |934|WAIT|100|67.7875|16|
| O02 |317|MOVE|90.525|97.8875|3|
| O03 |874|baseline|98.8|90.95|13|
| O03 |870|alt melee|87.925|95.775|6|
| O03 |923|WAIT|100|64.3125|16|
| O03 |294|MOVE|99.5875|68.6875|15|
| O04 |888|baseline|98.625|77.2|14|
| O04 |883|alt melee|82.9625|98.075|3|
| O04 |934|WAIT|96.3125|86.675|12|
| O04 |317|MOVE|93.3|86.175|10|
| O05 |906|baseline|80.8375|96.3375|3|
| O05 |904|alt melee|89.9125|99.8125|1|
| O05 |955|WAIT|99.55|74.15|15|
| O05 |779|MOVE|100|77.175|16|
| O06 |888|baseline|98.625|78.675|14|
| O06 |883|alt melee|83.425|97.5125|4|
| O06 |934|WAIT|96.3125|86.7875|12|
| O06 |317|MOVE|93.7625|85.1875|11|

WAIT weakly dominates baseline mean losses (enemy >= baseline, own strictly less) at O01/O02/O03/O05, worse on both at O04/O06. Same directions in both 4-seed blocks and separately both continuation policies. O05 attack vs WAIT enemy +18.7125pp CI [14.3875,24.00125], own −22.1875pp, 3→15 wins. MOVE +19.1625pp CI [14.8121875,24.31375], own −19.1625pp, 3→16 wins. The alternative 904 actually improves enemy losses +9.075pp CI [4.274375,13.675], but own +3.475pp and 3→1 wins; historical whole-model degradation cannot all be attributed to changed destination. O01/O03/O04/O06 alt melee enemy decreases with CI entirely negative; O02 decreases −1.1125pp and own +4.2pp but enemy CI includes zero. At all five defender roots alternative attack on zealots gives immediate enemy loss7.6pp vs6.6pp attacking opposing archangel, own immediate quantity-value loss0 in both; final mean enemy loss worse and own higher at all five. Immediate loss is quantity-value, not HP. This directly supports investigating delayed effects of target selection, not unconditional targeting rule.

O05 baseline forecast enemy .9231 / own1.0086; WAIT .8062 /1.0165; MOVE .8015/1.003. Forecasts are raw regression outputs, not calibrated probabilities; own >1 possible. Measured ordering contradicts predicted ordering. O05 geometric melee_threat_value .460 baseline/.497 alt/.161 WAIT/MOVE, near_ally_value0 baseline/alt vs .069 WAIT/.267 MOVE; proxy not literal count or measured damage. All five defender WAIT candidates have wait_tempo0; O01/O03 vs O04/O06 similar forecast and threat values yet different effects. Need ordered threat, reachable follow-ups and actual HP / position information, not a blanket wait rule. Preserve frozen TACTIC002 A/B. Proposed next small independent test: predeclare early archangel correction only for initially unacted attacker, include exact observation-keyed demonstrator as restricted development control, evaluate on fresh full battles with same formation and separately varied armies; retain original action when guard applies or state mismatch. Exact-key correction does not establish generalization; reviewer linear residual should NOT use old exam-derived OPENING001 outcomes as independent holdout. User approval before new campaign. 

Native probes again 2/2 new captures/shadow action parity, same two canonical hashes dedd349ebf1f7909fe4993ca0e4933d47bc0a234a8b8c331bdca9e1f194f3ec0 and c1c860c1a091ab6ff2d4cfaf0866d2bb773fe90e58a677b16923c859473fadf7, no Gym hash matches; all isolation stages reported unchanged; no arbitrary-root full cold restore. Native snapshots remain on server under data/factions/castle/opening001/20261226-144232-768040/native-step{1,2}/snapshots/{1,2}. Do not claim Gym/native tactical parity or speedup from this run. Separate path for native arbitrary-root restoration with verified prefix and portable history; no new morale/luck investigation. 
