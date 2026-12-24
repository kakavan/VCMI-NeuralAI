# CHECKPOINT-SEARCH R1 — direct-root research proposal

The R30.2 success is an interactive in-process rollback milestone. Preserve exact tested engine and runner; never modify the approved trainer for a research experiment. Use a separate experiment namespace, CHECKPOINT-SEARCH R1.

## Goal
Eliminate repeated prefix replay in SEARCH-style alternative-action experiments while maintaining the same native outcomes, policy and continuation seeds. Reuse an identical root for all legal candidate actions and repeat draws. This proposal is not an implemented runner or performance claim.

## Distinguish two mechanisms
1. In-process rollback: validated in R30.2, B13 human vs G0031 B, seven committed rewinds including two round boundaries. Internal Root and MMAI data are process-local. A research worker can exploit that mechanism without recreating the whole prefix each time, once its automated branching interface is verified.
2. Portable checkpoint: not yet validated. Persist server world/battle/unit/bonus/RNG state, active actor/round, relevant native flow and callbacks reconstructed safely, MMAI state including attack logs and previous graph/action, model/engine/map/rules fingerprints, and exact policy history. R30.2 compact archive intentionally contains no binary snapshots or complete bridge graphs. Do not equate replay journal with full serialized checkpoint; no need to resend current archive. Keep larger checkpoints local on research disk. Never serialize process pointers as portable identities.

## Stage A — equivalence, then timing
- Choose 5 early/middle/late roots from the existing reference B13 replay, not cherry-picked by outcome. Include at least one across-round case and ordinary stack death. Keep frozen original model, action set, RNG, map, continuation policy, engine binary fingerprint. Match exact root and legality before comparisons.
- At each root test original move plus 2 legal alternatives, 2 repetitions per method: 5 × 3 × 2 = 30 runs by prefix replay and 30 by direct restore, 60 total. First confirm repeatability within each method. Use isolated workers and restore fresh checkpoint before each branch; no residual history or RNG drift. Compare legal actions, graph, accepted action sequence, next-decision state, terminal win and army-value loss. Reject incomplete/divergent runs; never treat them as equivalent or training labels. Preserve failures and raw evidence. If direct restoring only same-process is possible, label it accordingly; portable loading is a separate gate.
- Measure actual wall time by prefix/capture/load/continuation/cleanup and memory/disk. Compare same worker count, same output, same seeds. Measure amortized total including initial checkpoint creation and cache load. No speedup extrapolation until data. Cold and warm cache separate.
- After parity, test fresh RNG draws separately with reproducibility controls; new random seeds deliberately change outcomes, so not part of exact equivalence.

## Stage B — scale only after A passes
Integrate separate experimental search runner with existing root selection, paired candidate evaluation and deduplication; retain original prefix replay as fallback/control, keep abandoned human paths separate from final branch, publish compact reports and manifests. Never silently replace SEARCH047/051 or existing Gym backend. CastleNative and Gym are different engines/interfaces; server portability and independent maps/armies require explicit testing. Human branch data are related positions, not independent samples; no new model training or champion promotion based on one human win. No change to existing night run, main code or weights.

Acceptance: all 30 pairs agree under the frozen setup, all native gates pass, no leakage across restores, and measured end-to-end throughput improves. Then benchmark more maps, longer prefixes, more actions and controlled seeds. If any gate fails, retain prefix replay until resolved.
