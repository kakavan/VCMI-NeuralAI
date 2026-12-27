# MIDBRANCH001 — other early decisions in lost defence-vs-RANGED battles

Question: in battles SAFE lost as defender against RANGED, does any single
different decision in rounds 1–2 change the result?

No new snapshot format: each battle restarts from the sealed initial root with
the same seed, replays the recorded policy to step N, plays one other legal
action, then both tactics continue with their own memory.

Order:
1. Controls: each selected battle must replay identically (six signatures plus
   every tactic note). Any difference stops the run.
2. Branches: at each defender decision (step >1) in the first rounds, up to 3
   alternatives: wait, defend, other shot targets, or other moves. Melee
   decisions are not replaced in this version. Actions a tactic cannot accept
   are recorded as failed, not replaced.

Defaults: first 2 lost seeds of SF-GUARD002 run 20261227-151217, 12 workers.

Limits of interpretation: the search picks a winner on the same seed, so it has
effectively seen the dice. A winning alternative is a hypothesis only; check it
on other seeds before turning it into a rule or a training label. No weights,
tactics, champion or earlier results are changed. Spent seeds only.

Status: pure logic unit-tested and the driver run with a fake engine; not yet
run on the real engine.
