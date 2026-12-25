# TACTIC001 — independent review request (2026-12-25)

## Reproduction and evidence

Source run: commit 6904607d4df244939a3632f70d1820e35794e33a. R1C.1 native engine, frozen G0031 B continuation weights, margin051 and greedy policies. See tactic001.py and run_tactic001_server.sh. No engine recompilation, no production weights changed, no promotion. Server archive tactic001-20261225-204229-287479.tar.gz (12,732,492 bytes), SHA256 12721fe7a7f816d77f9c4cdfbf0e848c73b7cc68b14fe673c4b3064f327ca5e1. Report SHA256 6b2188dba4c3cbdf1729d54163c6f93f4b0cd3de55903109ab8be6822ca57287. Candidate SHA256 2fc5ba6e184176bca2cb4b72db31857d14491da3fa6737ff769a62770a49a462. Evidence export: run publish_tactic001_review.sh in a separate clean checkout/worktree of this review branch. It publishes only allowlisted experiment outputs under review-evidence/tactic001; raw full archive remains on server. This review note exists before the server evidence push.

## Findings

TACTIC001_EXPERIMENT_COMPLETE. 240/240 development trials, 160/160 exam trials, 32,162 decisions (19,183 development and 12,979 exam). First 4 development lanes then up to 12 concurrent lanes. All 400 terminal trials complete, zero caps, no production labels. 5 historical roots, 3 actions each, side 0 only, 8 disjoint seeds per phase and 2 policies. 15 aggregated training samples, 901 input features -> tanh(16) -> 2 loss outputs. The "original" comparator is the recorded human action, not an independently played old neural agent. All 5 chosen actions equal the original; exam deduplicates identical action IDs. Thus model vs original is an identity comparison, not a superiority test. This is a root ranker, not a new whole-battle policy.

Independent archive audit: all 400 exact scheduled case keys, lane receipts vs summary, root request hashes, terminal stack values/loss and win recalculation, zero-prefix isolation markers, trace decision counts and chosen root actions checked. Model/selection/features hashes match report. All 15 dev aggregate targets recalculated; saved model predictions and selected actions independently recalculated with NumPy. Audit is file-based, not independent engine replay or retraining. No independent battle/map holdout; seed holdout only. No claim of full RNG coverage; user declined separate morale/luck investigation. Keep RNG hidden from model.

| Root | Original | Model | Direct empirical dev selector | Random control |
|---|---:|---:|---:|---:|
| 0 | 1018 | 1018 | 1018 | 539 |
| 7 | 1006 | 1006 | 1006 | 1075 |
| 24 | 1113 | 1113 | 1113 | 1170 |
| 39 | 821 | 821 | 431 | 431 |
| 48 | 789 | 789 | 789 | 503 |

Direct empirical selector applies the same 0.025 enemy-loss tolerance and minimum-own-loss tie break to measured dev averages rather than network predictions. Root 39: all three actions have dev enemy loss 100%; own losses 46.1523% (431), 52.5879% (445), 51.3785% (821). Network predicts 50.8047%, 50.4465%, 50.0832% respectively, hence prefers 821. On exam the already predeclared random-control action 431 has equal enemy loss, and lower own loss by 4.5815 pp (margin051), 7.8153 pp (greedy) vs 821. This is an exploratory post-hoc interpretation, not a new independent confirmation. Need fresh seeds and independent roots for any claim. Other roots' direct empirical choices equal original.

| Policy | Comparator | Wins/40 | Enemy loss % | Own loss % |
|---|---|---:|---:|---:|
| margin051 | original/model | 16 | 84.3596 | 86.5684 |
| margin051 | random | 14 | 77.7699 | 86.4221 |
| greedy | original/model | 21 | 87.7195 | 84.4423 |
| greedy | random | 21 | 85.8656 | 84.7486 |

Do not treat the 400 trials as 400 independent training states. Only 15 unique state-action pairs; root/battle correlations and limited action menu matter. No superiority or generalization claimed.

## Questions to reviewer

Please review code and evidence, not just status PASS. Prioritize a practical model that actually plays better, rather than more sequential infrastructure gates.

1. Audit root-feature extraction/901 columns for leakage, scaling, action-specific information, target semantics, and model inference compatibility. RNG seed/state/future outcomes must never enter policy features.
2. Explain why direct measured rankings select 431 at root39 while fitted ranker selects 821. Compare direct lookup, pairwise ranking/delta learning, baseline-network residual learning, and existing full policy training. Propose the simplest useful architecture with enough independent states; avoid training a high-dimensional model on 15 unique samples.
3. Propose a concrete next batch: number of *new independent battles*, diverse roots and legal action menus (WAIT, protection, shooters, no-retaliation, movement), paired seeds and two continuations. Keep dev/holdout by source battle, no post-hoc tuning on this exam. Make a cost/storage estimate and recommend parallelism; up to 12 lanes now actually ran. Do not require separate morale/luck fixtures.
4. Recommend integration into actual full battles against frozen strong reference models (both sides, fresh formations and seeds), with enemy loss primary, own loss secondary, wins, caps and paired uncertainty; no automatic promotion. How to reuse existing data/weights and avoid starting from scratch?
5. Identify actionable code defects and proposed changes separately from optional research. If modifying code, use a separate review branch, no main merge or running-server changes. Return concise verdict, prioritized concrete next steps, and test budget.

User wants faster progress: use one automatically chained campaign, parallel rollouts and model development, existing engine; defer matched seeded backend parity unless a specific defect warrants it. Preserve R1C.1 limitations. Night campaign, if still running, must remain untouched. Review outcome is not yet available.
