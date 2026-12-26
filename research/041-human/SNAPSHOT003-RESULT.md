# SNAPSHOT003 — audited PASS and integration decision

Archive snapshot003-20261226-154739-806954.tar.gz SHA256 bc986160ca519470ca58e00b64115ba959f92bd2fcaadfe1ffebc4a64651f4c9. Exit0, 2730 manifest-listed files, exact archive coverage, all byte sizes and SHA256 verified. Report f028751d8abbca81003d779981a4b3cff960931216612fcd1ab67b15abf4eefc; roots 650ed7a7f8a69e96f195e8ad60309f6a726f870785c0ea9cbbd666d80c5a5ff6; plan 0322a2f8691433334a16fb74056c05efaab182129082f7e7d8534e7974fbbe5a; paired-summary 8be340bbe444213d60d98c988c7bd81153bd53cbd733a27944c83194fc16dcfc. 10/10 prior regression signatures match archived SNAPSHOT001; 160/160 cold-only new branches, ten previously unplayed alternative actions, 16604 new branch decisions,3296 omitted prefix actions,264.831s new branch wall (36.25/min); total316.410s. 12 workers. No model changes.

Independent compact audit of all170 jobs/results/contract hashes, exact root-request hashes and legal action mapping, native accepted ACTION/HIT and decision digests, terminal stacks and recalculated quantity-value enemy/own losses, actual decision count 17716 including regression, zero bootstrap/isolation receipts, seed request and consumption identities, 170 global/4352 stream seed derivations, 1029 recorded draws, paired identical pre-action RNG across both policies and all actions. All120 paired differences and 15 means reproduced. No full per-branch graphs, root-post binary blobs, or complete bootstrap logs in archive, so per-step independent inference and binary replay not repeated. The original snapshot inventory was checked on server and independently in SNAPSHOT001, not recopied in this archive. Native B13 fixed Castle mirror only. No inference of Gym or graphical trainer checkpoint compatibility.

Tactical observations (descriptive means, paired 4 seeds x2 policies, pp quantity-value losses):
| Root | Alternative | Enemy gain | Own change |
|---|---|---:|---:|
|early-1|WAIT1061|1.8564|-16.8532|
|early-2|WAIT1047|5.7612|-7.3520|
|middle|WAIT1087|2.9441|-2.2961|
|late|SHOOT370|1.9323|-6.1074|
|wait-path|MOVE139|9.0608|-1.6678|
|wait-path|MOVE140|4.0252|-0.1576|

All six have mean enemy >=0 and own <=0 separately under both continuations (strict own/positive enemy not always both). Other moves can be poor; late WAIT is worse on both overall. Same five known source states, not generalization, no training or hard-coded rule. The practical success is that new choices 370 and140 did not require a separate full reference battle.

## Next operating stage — native research R1
Stop repeating fixed-root benchmarks. Existing native_branch003 is the working continuation backend for B13. Automate fresh snapshot generation via existing capture + graph proof (still two warm controls per root, no per-action warm reference). Six initial action trajectories (base, WAIT, DEFEND, two distinct legal MOVE, one alternate MELEE), predeclared capture at decisions5/18. Pin actual first request and legal ID, exact replay for graph/history, two source positions per group, require six distinct trajectories, twelve distinct new canonical roots and no overlap with prior five. Keep grouping; not independent armies. 24 source controls, 384 cold branches (4 legal actions including actual baseline x4 fresh seeds980101..104 x2 policies). Four source workers, 12 continuation workers; first two sources and first four branches are fail-fast smoke blocks that count toward totals. No C++ rebuild, weights/training unchanged, archives on failure. New code pending actual server test. Only initial path variation, same B13 formation. Later reduce duplicate capture/graph preparation via single-pass native export; graphical trainer import and varied armies still separate tasks. This is actual generation and measurement, not an additional throughput benchmark.
