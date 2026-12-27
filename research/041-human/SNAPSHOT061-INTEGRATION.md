# SNAPSHOT061 integration guide for MIDBRANCH
2026-12-27. Read this before adapting experiment/midbranch001 (1fccb126b52543c1ba293da34e806dc7c3af87f4). Working native snapshot implementation and completed LESSON062A are pinned at 5b071802b685d3ffb540c73f53dd4846422f006f, experiment/ranged004. Do not overwrite or merge either research branch automatically. Compare refs before integrating; use a separate experimental branch if implementing a new program. No new engine build, changes to frozen B/H1/SAFE or champion gate, new armies, or training until validated.
 
## 1. Architecture
MIDBRANCH001 currently uses sealed INITIAL root, original source seed, replays prefix to selected step, forces one alternative, then autonomous continuation. This is a useful discovery control, not midbattle restore. SNAPSHOT061 (12/12 native parity, 1465 autonomous suffix decisions) provides native midbattle world+battle+units+RNG and both sides' observable tactical and plan memories, graph histories, root legal action map, original root request and render. LESSON062A subsequently proves seeded alternate SHOOT targets from six portable roots with 336 branches +12 exact repeats. Read these files in order:
- SNAPSHOT061.md and SNAPSHOT061-RESULT.md
- snapshot061.py: trial(), discovery/capture/graph/cold jobs and sealing.
- snapshot061_state.py: pack_state(names,enabled,n), restore_state(v). Memory BEFORE chosen action, not after. Recorder uses a separate Study per isolated worker.
- snapshot061_worker.py: Recorder, run_warm, run_cold. W.warm wrapper is pinned by source blob and originally UNSEEDED. Do not assume it captures seeded SF-GUARD002 traces.
- snapshot001.py: package(base,pkg), attach_histories(pkg,graph,m), package_inventory(pkg).
- lesson062a.py: prepare(), contract and all shot alternatives, launch(), summarize().
- lesson062a_worker.py: Branch, one root intervention and both policy memories observe actual action; native_branch003.py execute() is the transport, ranged005_worker.adapt() is controller adapter.
- midbranch001_core.py: alternatives/forced_choose for wider action types, useful but not yet tested on midbattle packages. Do not silently use shooter-only memory equality on WAIT/DEFEND/MOVE.
 
## 2. Concrete tested package
Server ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
Python ROOT/programs/vcmi-gym026/venv313/bin/python
Runtime ROOT/programs/checkpoint-search-r1c-systemort-runtime
Weights ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json
Source ROOT/castle-lesson062a/20261227-183348-1602245
Example roots/defense-shot-10/package, step10 round1 actor1:1, RANGED attacker / SAFE defender, history_count9; natural shot1019 -> enemy0:4; alternative1016 -> enemy0:1. Root request SHA985a51b442d1329a68dff4a2c61254c642f716a0493313f47f667c9bb559d336; package inventory digest3ced27f4df3f1ec2343b5343e7ed31a35511c41966dfde87d81c578cb4eee60a; state SHA5f5b0a9889c8dbe273096cf81ee712935cb7ff595fd79978193f6d51a009a59d. Contract is sibling roots/defense-shot-10/contract.json, SHAa724b8ce0bca1abcdc2b7ec8f94a6e3226c17410f2b060000b33189385f7866a. Actual tested job branches/defense-shot-10-a1016-s1000801-r0/job.json; preserve original absolute paths and digests, no manual action-ID invention.
Package layout: initial.txt, policy-state.json, histories.json and histories/state-{0,1}.txt; roots/root-0/{manifest.json,world.bin,battle.bin,units.bin,randomizer.bin,before.txt,derived.txt,units.txt,root-request.json,root-render.txt,prefix-actions.txt,root-decision.json}. S.package_inventory returns relative path->file SHA; digest(encoded(inventory)) seal. Legal action map is exported by graph worker and is in contract. Native action IDs are root-local, use actual semantics and root menu; do not use IDs from another position. Keep package RO and new output dir for each branch. The root graph/hash/serials and both history lengths are checked.
 
## 3. Reproduce an existing branch (server only; optional engineering check, not new evidence)
First ensure no other run holds campaign lock. Use pinned working source, no checkout changes while runs execute. Can inspect original branch result and job without running anything. To reproduce a single previously verified alternative:
```bash
cd "$HOME/Projects/VCMI-NeuralAI-r1c"
git fetch origin experiment/ranged004
git switch --detach 5b071802b685d3ffb540c73f53dd4846422f006f
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$PWD/research/041-human"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
SRC="$ROOT/castle-lesson062a/20261227-183348-1602245"
JOB="$SRC/branches/defense-shot-10-a1016-s1000801-r0/job.json"
OUT="$ROOT/castle-snapshot-demo/$(date +%Y%m%d-%H%M%S)-$$"
mkdir -p "$OUT"
(
  set -e
  cd "$ROOT"
  exec 9>"$ROOT/castle-dual042/campaign.lock"; flock -n 9
  export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
  unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
  (cd "$RT/bin" && sha256sum -c SHA256SUMS)
  bwrap --die-with-parent --unshare-pid --unshare-net --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --bind "$OUT" "$OUT" -- "$PY" -u "$HERE/lesson062a_worker.py" --runtime "$RT" --weights "$WEIGHTS" --out "$OUT" --job "$JOB"
) 2>&1 | tee "$OUT/worker.log"
```
This command is a documented example derived from the successful launcher/job; it has not been rerun separately here. Prefer existing completed archive to avoid unnecessary repetition. Compare executed, decision_sha256, native_sha256, terminal, root_post, pre_action_rng, reseed, roll, audit_sha256 and intervention_sha256 against original result. Ignore wall/engine time differences. prefix_omitted must be9 and bootstrap_actions0. This is a repeat of spent seed1000801, not a new experiment.
 
## 4. How to port MIDBRANCH001 correctly
A. Separate source discovery and branches. The proven unseeded workflow is discovery -> capture at chosen step (replay original trajectory exactly) -> graph replay + S.attach_histories -> pack_state from pre-action note -> seal -> autonomous cold control seed=0. Seed=0 here means no reseed, preserve snapshot RNG. Keep both sides' old and plan memory incl active plans and history. Compare full autonomous suffix, every note, native ACTION/HIT and terminal/root-post hashes, same root request/graph, no executed prefix and original RNG. Only after parity can other legal actions branch. Use a fresh process for every branch.
B. IMPORTANT seeded source caveat. MIDBRANCH001 uses SF-GUARD002 spent seeds1000301/1000302 (initial root reseed). SNAPSHOT061 warm discovery starts unseeded. Merely putting a seed number into a warm job does not reproduce the source. Before claiming snapshots of these exact lost games, implement a capture path on the same initial-root seeded execution (or use native capture from the seeded prefix with independently proven identity); check exact original note and native prefix/suffix, root request, RNG and policy memories. Then cold restore without reseed must reproduce the source suffix. No proof of this seeded capture adapter exists yet. If it is unavailable, use already sealed LESSON062A and SNAPSHOT061 roots as first engineering controls, and keep MIDBRANCH001 full-prefix control for original seeded games. Do not substitute an unseeded root from a visually similar position. Do not use future source notes to force the policy after restore; only compare outputs.
C. Forced action protocol. Start from restore_state(v) for both policies and plans; compute natural note for comparison without retaining rejected memory. For alternative, update acting side from pre-state with selected legal action and other side as observer of ACTUAL action; preserve/expire/cancel existing plans according to real action and explicit contract, never carry a plan started by a rejected move. MIDBRANCH001 forced_choose is an implementation starting point; test WAIT/DEFEND/MOVE separately (they can affect wait/home/pending and observer memory differently from SHOOT). Do not alter native legal menu except the singleton view for policy memory reconciliation. Record natural and actual action IDs and semantics, before/after memories; check next note chains. Existing lesson062a_worker accepts only same-footprint shooter-target replacement. A generic intervention adapter must be validated with original-action control, then test one alternative at a time. Avoid unsupported melee/plan-start cases initially.
D. Paired outcomes. A same-seed replay identifies interesting hypotheses (hindsight), not a reliable rule. To measure alternate outcomes in a sealed root, N.execute() uses contract and package with root-local action, fresh private reseed at root shared by every action of that root/seed. In parity use no reseed through SNAPSHOT061 run_cold. Keep root observations sealed, verify matched pre_action_rng for paired choices, duplicate exact signatures for baseline and alternative. No future seed/roll/features as model inputs. Eight exploratory seeds are not an exam. Sample new source trajectories too; group train/dev/test by source trajectory, not different actions/snapshots from same trajectory. Preserve win, own loss, enemy loss separately, include ties/negative/unsupported. Do not train or promote yet.
 
## 5. Next narrow experiment
MIDBRANCH001 found two hindsight winners: seed1000301 step18 defender archangel MOVE [87,88] (action375), seed1000302 step8 defender zealot DEFEND [104] (237). Validate seeded capture parity for these two original positions before any fresh-root tests. LESSON062A found defender marksman first-round shot0:1 instead of0:4 at defense-shot-10 (1/8 -> 8/8 wins, own loss98.176% ->62.802%); use it as already demonstrated snapshot control, not universal policy. Then examine alternate shots, WAIT/DEFEND and MOVE from verified roots on matched new seeds and new trajectories. Keep no fixed storage cap, actual 10GiB floor/RAM/STOP, max12 workers, source read-only, exclusive campaign lock, original/parts SHA, full manifests and archive including all job/result/receipt, native ACTION/HIT, root package seals and failure diagnostics. No merge, no change to champion. Report performance (actual prefix omitted, wall time), counts, all failures. The reviewer has no engine in their environment; synthetic tests only establish integration logic, native server tests required.
