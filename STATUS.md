# Текущая точка продолжения — 2026-12-21
- Qwen Research 0.2.5: локальные тесты и интеграция с имитированным API; реальный запуск на сервере не подтверждён.
- Trainer 0.2.1 / Sync 0.2.3.2: ручное копирование через сетевую папку. Импорт всех последних попыток на сервер ещё не подтверждён.
- Проверенный экспорт B9: 2 ручные попытки, 122 события, 64 действия. Поздние попытки видны в интерфейсе, но записи ещё не получены.
- Есть автоматические контрольные прогоны MMAI/BattleAI. Точное ветвление произвольного хода, полный список легальных действий, экспорт RNG и обучение весов пока не подтверждены.
- Knowledge Base 0.1.0: получены PDF 2.94 и XLSM 2.9. Проверены SHA-256, 743 страницы/406 закладок/82 листа, опубликован индекс 65 разделов и три карточки по оригинальным страницам. Локальное извлечение текста и выборка проверены; правила движком не проверены, XLSM значения не извлечены. Сейчас приоритет пользователя — наполнение базы знаний и сбор тактик.
- KB 0.1.1: сформированы 66 локальных Markdown-файлов, все 743 страницы с SHA-256, добавлен поиск; проверено совпадение с KB 0.1.0. На GitHub 10 дополнительных текстовых карточек и код генерации. Полный текст не опубликован: разрешение на публичную републикацию не обнаружено. Qwen4 ещё не подключена.
- KB 0.1.2 (подготовка): владелец сообщил о разрешении автора. Официальное хранилище указано в SOURCES.md. Полная текстовая копия сверена с повторным извлечением PDF; 743 страницы и 66 Markdown-файлов, JSONL, 406 закладок. Пакет загрузки проверен; публикация включена в KB 0.1.2.

- KB 0.1.2: 743 страницы, 66 Markdown-файлов, JSONL, 406 закладок в GitHub; контроль текста проверен. Не проверены визуально все таблицы и формулы; интеграция Qwen4 ещё не выполнена.

## Следующий этап 0.2.6
1. Проверить серверную базу, импортировать новые битвы вручную, запустить Qwen Research 0.2.5 на уже установленной Qwen4, проверить выводы по фактам.
2. Аудит vcmi-gym и используемой версии VCMI: лицензии, совместимость, сохранения, легальные действия, RNG, CPU, параллельность, экспорт моделей.
3. Изолированный пилот: один сценарий, одинаковое начало, воспроизводимый ход, ответ и итог. Сверить с движком, измерить скорость.
4. KB 0.1.2: подключить опубликованный индекс и текст к Qwen4, начать последовательную визуальную сверку боевых разделов; составлять карточки и тесты. Индекс 0.1.0 уже опубликован; оригиналы локально.
5. До результата пилота не выбирать окончательный алгоритм и не объявлять NeuralAI обученным.

- Предлагаемый [протокол обучения](research/training-protocol.md): учебные семейства, B9-пилот, независимая оценка, роли Qwen4 и движка. Следующая реализация — изолированный аудит vcmi-gym; серверный пилот и обучение весов пока не проведены.

- 0.2.6A: план утверждён; проверены upstream vcmi-gym 9cdfe841 и fork d5b2e438. [Аудит и скрипт изолированной сборки](research/026-gym-audit/README.md) опубликованы. Ожидается отчёт сервера. Qwen4, коннекторы, бои и обучение ещё не запускались на этом этапе.

- 0.2.6A: ENGINE_BUILT, exit=0, серверный журнал проверен; mlclient и mlclient-cli собраны, ldd без пропусков. 0.2.6B: подготовлен скрипт изолированной сборки Python-коннекторов, ожидается серверный запуск. [Отчёт](research/026-gym-audit/026A-result-026B-plan.md).

- 0.2.6B PASS: 4/4 коннектора, Python 3.13.18, CONNECTORS_READY exit=0. [Отчёт и план C](research/026-gym-audit/026B-result-026C-plan.md). Первый бой ещё не запущен; подготовлены скрипты first-battle.sh и smoke.py.

- 0.2.6C PARTIAL: первый терминальный бой состоялся (15 решений, 8 раундов, 1.455 с до результата), но shutdown SIGSEGV exit=139. 0.2.6C1: подготовлен процессный обход с проверкой trace и тремя повторениями; native shutdown не исправлен. [Отчёт](research/026-gym-audit/026C-result-026C1-plan.md).

- 0.2.6C1 PASS: 3/3 изолированных процессов, 45/45 допустимых решений, три равные трассы, 1.582 с среднее полное время; native shutdown не исправлен. 0.2.6DE: подготовлено 100 последовательных запусков, 50 пар seed; [отчёт и план](research/026-gym-audit/026C1-result-026DE-plan.md).

- 026DE.1: исправлен запуск ошибочного entrypoint, 0/100 боёв в неудачной попытке; добавлен тест launcher и архив диагностики. Ожидается повторный запуск.

- 026DE PASS: 100/100 terminal processes, 50/50 paired traces, 1640 valid decisions, all five action types exercised; 2224 battles/hour sequential. 026F: prepared namespace-isolated parallel benchmark, awaiting execution. [Report](research/026-gym-audit/026DE-result-026F-plan.md).

- 026F PASS: 96/96 terminal traces matched DE, 15134 battles/hour with 8 isolated workers on ml-mini. 027A: prepared exhaustive 25-action replay-prefix branch pilot, two repeats per action, 8 workers. [Report](research/026-gym-audit/026F-result-027A-plan.md). Not yet run; no weights trained.

- 027A PARTIAL: 8 terminal branches, 7 accepted, 1 group cleanup gate failure; exact prefix and original action control verified. 027A.1 prepared bounded group drain, same 50 cases; [report](research/026-gym-audit/027A-result-027A1-plan.md).

- 027A.1 PASS: 50/50 terminal, 25/25 matched pairs, 858 legal selected IDs. 027B: 25 legacy controls and 400 continuation trials prepared; [report](research/026-gym-audit/027A1-result-027B-plan.md). No training yet.

- 027B PASS: 425/425 terminal, 25 controls match A1, 7338 legal decisions. Attack First improves mean net enemy loss 8.79%→24.31% on one state, 133/200 paired improvements, 67 ties, 0 worse; no wins. 027C prepared 104 opening-policy runs on 3 maps and 2 opponents with full observation recording. [Report](research/026-gym-audit/027B-result-027C-plan.md). Real server run pending; weights not trained.

- 027C PARTIAL: 40/48 attempted terminal verified, 806 decisions and 846 full observations. ML Mini Attack First 61.37% vs 11.94% StupidAI, 49.95% vs 11.94% BattleAI, 16/16 paired improvements. Generated map failed owner=2 before battle; remaining 56 not run. 027C1 prepared native random armies on proven map, 72 runs; [report](research/026-gym-audit/027C-result-027C1-plan.md). Not yet run; no training.

- 027C1 PARTIAL: 72/72 terminal, 1692 legal decisions, 1764 verified frame hashes; one of 32 pairs has different initial observation. 31 matched pairs: Attack First 66.42% vs 23.68% enemy loss, 31 improvements, 9 vs 0 wins. 027C2 diagnostic prepared: 40 runs, widths 1/8, same worker. [Report](research/026-gym-audit/027C1-result-027C2-plan.md). No training yet.

- 027C2 technical PASS, reproducibility FAIL: 40 terminal, 821 decisions, 861 frames; BattleAI seed 272006 varies even with one worker. Found uncontrolled default RNG in BattleAI source; causal link not proved. 027C3 native log diagnostic prepared (20 runs). [Report](research/026-gym-audit/027C2-result-027C3-plan.md). No training yet.

- 027C3 PARTIAL: 8/8 control battles, 120 decisions, 128 frames; first diagnostic job stopped before worker due to RNG logger configuration. 027C3.1 structural settings correction and 6 tests prepared; [report](research/026-gym-audit/027C3-result-027C31-plan.md). No new RNG evidence or training.

- 027C3.1 technical PASS / reproducibility FAIL: 20 terminal, 398 decisions, 418 verified frames; native prefix logs confirm varying extra RNG seeds in BattleAI activeStack thread, exact causal mechanism not proved. [Report](research/026-gym-audit/027C31-result.md). User proposed GitHub-mediated Qwen collaboration; [Research Control R1 design](research/research-control/PROTOCOL.md), not installed or running. Keep deterministic tactical work unblocked, no weights trained.

- Research Control R1a: RC001 revision 1 prepared, manual archive audit and Qwen categorical report to separate research-results branch. ChatGPT leads tactics, Qwen technical reporting; no new battles or weights. [Implementation](research/research-control/R1A.md). Server execution pending.

- RC001 r1 remote report verified: transport PASS, 20/398/418 metrics match; accepted classifications, revised priority to reproducible_tactics. r2 manual acknowledgement prepared, no new battles. [Review](research/research-control/RC001-review.md). r2 server run pending.

- RC001 r2 PASS: remote acknowledgement 1f4a74b1, facts unchanged, corrected tactical priority accepted. Manual two-way GitHub exchange verified. [Review](research/research-control/RC001-r2-result.md). 028A local feature audit: 398 decision frames, 2564 legal attack entries all joined to owner, primary target and damage estimate; [audit](research/028-tactics/028A-feature-audit.md). No new battles or trained weights.

- 028A prepared: 136 runs, four fixed legal-action policies, 8 legacy controls and 16 previous Attack First controls, separate development/fresh seeds, full graphs and choice replay. [Plan](research/028-tactics/028A-plan.md). Server run pending; no new policy benefit or weights yet.

- 028A PASS: 136 terminal, 3337 decisions, 3473 frames; all 32 paired groups verified. Retaliation Aware fresh seeds +9.89pp mean enemy loss vs Attack First, all +3.57pp with 12 better/8 equal/12 worse. 028B prepared: 3 pinned states, all 82 root actions x4 continuations +3 controls, compact GitHub report. [Report](research/028-tactics/028A-result-028B-plan.md). Server run pending; no weights trained.

- 028B server PASS / compact report checked: 331 terminal, 10792 decisions, 11123 frames reported, all 82 action aggregates internally consistent. MOVE/WAIT best on three selected positions. 028C fixed confirmation 243 runs prepared; [report and limits](research/028-tactics/028B-result-028C-plan.md). Raw 028B frames not independently checked this turn; no training.

- 028C server PASS / remote report checked: 243 terminal, 7739 decisions, 7982 frames reported. Fixed movement candidates improved both continuations; WAIT S02 mixed. 028D fresh scenario dataset pilot prepared, up to 2080 runs. [Report](research/028-tactics/028C-result-028D-plan.md). Raw C archive not independently checked; no training.

- 028D PARTIAL: 8/9 attempted baselines PASS, 1 failed, 7 not attempted; no labels. Remote failure report verified, root cause missing from compact report. [Diagnosis](research/028-tactics/028D-partial.md). Await failed worker evidence before patch.

- 028D1 prepared: D08 failure step15 due to invalid nonpositive HP assumption. Pinned source supports healing; signed gain accepted without loosening other gates. Require 8 prior fingerprints and D08 exact prefix/positive gain reproduction, structured failure report. [Fix](research/028-tactics/028D1-fix.md). Run pending.

- 028D1 server PASS: 1227 terminal, 28571 decisions, 29798 frames; 15 roots, 299 actions, 1196 rollouts; 8 prior controls match, D08 gain confirmed. 029A local audit + small CPU GNN smoke prepared; [plan](research/029-learning/029A-plan.md). Torch availability/server execution pending; no G001 yet.

- 029A dataset audit PASS (remote report 35d4a66d), training not started: TORCH_UNAVAILABLE. Separate CPU torch environment planned; [result](research/029-learning/029A-audit-result.md). Same smoke task pinned fff4b25.

- 029A technical learning PASS: 91,558 parameters, 100 epochs, training MSE .009741, validation .175537 worse than constant .113148; checkpoint reload verified by server. No trained gameplay. 029B controlled-map T01 smoke 16 runs prepared. [Report](research/029-learning/029A-result-029B-plan.md).

- 029B PARTIAL: BadZipFile at map creation, 0/16 battles; original map/data unchanged. 029B1 fixes reproducible ZipInfo reuse defect and private map symlink safety, same scenario budget. [Fix](research/029-learning/029B1-fix.md). Runtime pending.

- 029B1 server PASS: 4 controlled maps, 16 terminal, 8 exact repeat pairs, 254 decisions/270 frames; all defeats, simple splitting reduced damage. 029C singleton-root action study prepared (max387), exact renderer quantity and replay. [Report](research/029-learning/029B1-result-029C-plan.md). No training changes.

- 029C server PASS: 359 terminal, 6921 decisions/7280 frames, 89 root actions; all losses, n1 move +17.95pp conditional enemy loss. No attack roots. 029D guard hypothesis on 25/50 swordsmen, 4 layouts and 4 fresh seeds (68 runs including controls) prepared. [Plan](research/029-learning/029C-result-029D-plan.md). No training changes.

- 029D technical PASS, Guard Approach not promoted: 32 pairs, +0.443pp mean enemy loss, no extra wins. User tactical refinement recorded; 029E exact replay diagnostic 44 old battles, shooter actions and retaliation opportunities. [Plan](research/029-learning/029D-result-029E-plan.md).

- 029E PASS: 44 exact replays, 897 decisions, 941 frames, no strict T02 candidates; one extra SHOOT action correlated with +10.08pp enemy loss. NIGHT029 autonomous local bounded campaign prepared (8 workers, fresh seeds, guarded Qwen mode selection, stop file, no training). [Plan](research/029-learning/NIGHT029-plan.md). Runtime pending.

- NIGHT029 first batch FAILED at seed2900007 control; 15 terminal/16 attempts, zero accepted roots, Qwen skipped, originals unchanged. Await local worker diagnostic; no blind retry. [Partial report](research/029-learning/NIGHT029-first-batch.md).

- NIGHT029 failure diagnosed: pre-root transition mismatch step9 seed2900007, no lifecycle error. R1 prepared strict root quarantine with systemic stop, detailed attempt counts and Qwen markers. [Fix](research/029-learning/NIGHT029R1-fix.md). Runtime pending.

- NIGHT029R1 first complete cycle PASS: 542 terminal, 9653 decisions, 6 fully labeled roots/132 actions, Qwen accepted, next WAIT. [Report](research/029-learning/NIGHT029R1-first-pass.md). No code changes, allow overnight run to continue.

- NIGHT029R1 first 3 batches PASS: 1230 terminal/1231 attempts, 1 root quarantined, 12 complete roots/296 actions, Qwen accepted x3 and selected attack for batch4. [Snapshot](research/029-learning/NIGHT029R1-three-batches.md). Continue running; no code changes.

- NIGHT029R1 stopped batch005: 4 accepted batches,1791 terminal,17 roots/433 actions, Qwen accepted x4. Seed2900047 control worker failure; exact local error pending. [Snapshot](research/029-learning/NIGHT029R1-four-pass-fifth-failed.md). Preserve prior data; no restart yet.

- NIGHT029R1 fifth failure: first-decision state/legality mismatch seed2900047, clean process exit1. R2 prepared verified initial graph divergence quarantine, raw-frame checks, same-hash legality mismatch fatal. [Fix](research/029-learning/NIGHT029R2-fix.md). Runtime pending.

- R2 preflight IndentationError fixed; no battles started. Corrected worker syntax locally compiled. Server tests pending.

- R2 first batch PASS481, second stopped full control mismatch seed2900064. Combined accepted2272 fights/22 roots/550 actions. R3 strict full-control quarantine prepared; eight synthetic tests local PASS; server preflight pending. [Protocol](research/029-learning/NIGHT029R3-fix.md).

- R3 first three batches PASS: 944 terminal/946 attempts, two verified-by-server quarantines (initial graph and prefix transition), zero fatal worker failures. Qwen 2 accepted/1 fallback. Combined night3216 fights/31 roots/775 actions. [Snapshot](research/029-learning/NIGHT029R3-three-batches.md). Continue; no runtime changes.

- NIGHT030 R0 diversity/tempo pilot prepared. Eight coverage-balanced position families, per-fight and per-root damage trajectories, cumulative evidence for Qwen, 12/16 Qwen threads. R3 retained. Compile/tests and three-batch native pilot pending. [Plan](research/030-learning/NIGHT030-plan.md).

- NIGHT030 preflight hardened: verify decoder on three copied accepted R3 battles (including SHOOT); preserve incomplete/STOPPED data without promotion; prior tactical hypotheses and aggregate outcomes available to Qwen. Runtime not yet verified.

- NIGHT030 SHOOT first batch PASS:531 terminal/533 attempts,3 complete roots/130 actions including10 SHOOT, tempo audit531, full-control quarantine exercised, Qwen accepted TARGET. [Evidence](research/030-learning/NIGHT030-first-batch.md). Continue bounded pilot; no changes.

- NIGHT030 complete review:12 PASS/1 FAILED,6663 verified/6635 terminal,45 complete roots/1532 actions,7 accepted-batch quarantines plus2 last batch,6 Qwen accept/6 fallback. NIGHT031 branch reviewed, not merged; diagnose saved frames, fix accounting and cross-mode guard before bounded pilot. [Review](research/030-learning/NIGHT030-final-NIGHT031-review.md).

- NIGHT031A saved mismatch diff: both last-batch cases differ only in IsShotBy source indices. Order-only hypothesis pending exact edge multiset audit; [diagnostic](research/030-learning/NIGHT031A-edge-diagnosis.md). No runtime change.

- NIGHT031A server audit PASS:13/14 mismatch frames differ only in IsShotBy order, all aligned records equal; seed2900214 other fields differ. NIGHT031B narrow canonical workers/raw proof and matched width1/8 pilot prepared, tests/runtime pending. [Protocol](research/030-learning/NIGHT031B-canonical-pilot.md).

- NIGHT031B 26/28 scenario PASS, 68 terminal/69 jobs,1727 frames (1277 reordered); remaining seed2900022 genuine reward divergence at step13 in both execution modes. Read-only 031C saved-frame comparison prepared; no new runner or weights. [Result](research/030-learning/NIGHT031B-result-NIGHT031C-plan.md).

- NIGHT031C PASS diagnosis: seed2900022 same frame12/action468, actual state divergence reward71/68 at step13; old2900214 residual damage/player values. NIGHT031D canonical collection pilot prepared; strict gates and eight families retained; compile/tests/native pilot pending. [Plan](research/030-learning/NIGHT031C-result-NIGHT031D-plan.md).

- G001 first offline training prepared, frozen 104-root NIGHT029/030 snapshot, strict compact join audit and CPU2 thread training; no native matches or human integration yet. NIGHT031D unchanged. [Plan](research/031-learning/G001-plan.md).

- G001 first launch stopped before audit/training due to relative ls-tree filters; --full-tree correction, local Git reproduction verified. Retry unchanged frozen snapshot; NIGHT031D unaffected.

- NIGHT031D six accepted batches (2846 verified fights,18 roots/693 actions). User stopped and requested 4/12 Qwen restart, unchanged simulation and gates; G001 independently on CPU2. [CPU4 restart](research/030-learning/NIGHT031D-cpu4.md).

- G001 trained on104 audited positions (88/16), 91558 params,60.8s; validation enemy59.29% vs AF60.84%, own92.70 vs92.51; no promotion. G001A fresh offline eval on18 new NIGHT031D roots prepared. [Result](research/031-learning/G001-result-G001A.md).

- G001A fresh evaluation complete:18 roots/693 actions; G001 slightly weaker than AF/RA,7.3ms median forward. G001B native bridge and 26-battle pilot prepared; requires engine lock, no automatic stop. [Result](research/031-learning/G001A-result-G001B.md).

- G001B server bridge preflight PASS at 46ea54d; no native battle yet. Next run 26-battle pilot after releasing NIGHT031D engine lock. No code change.

- G001B native pilot completed:26/26 terminal,527 decisions,2/2 exact G001 repeats,8 matched seed groups. G001 wins2/8, enemy60.58 own93.13 vs RA73.05/86.87; no promotion. Normal game integration pending. Resume NIGHT031D CPU4. [Result](research/031-learning/G001B-result.md).

- G001C prepared: dynamic native V15 ONNX export (attacker only), exact 196-decision/392-graph parity against G001B. Old trainer human-attacker role requires separate integration; no game/model changes yet. [Plan](research/031-learning/G001C-plan.md).

- G001C ONNX_PARITY_COMPLETE:196 decisions/392 variants, max score difference4.77e-7, 440677 bytes, attacker-only. G001D PC staging and real trainer/loader audit next. [Result](research/031-learning/G001C-result-G001D.md). Native game test pending; no model promotion.

- G001 PC model transfer PASS. Direct experimental B9 human-attacker vs G001-defender launcher prepared, isolated profile, local syntax/mock tests; native graphical match pending. Correct trained-side role integration remains open. [Plan](research/031-learning/G001D-direct-game.md).

- G001D launch blocked before game by missing ONNX Runtime VERS_1.29.0. Private runtime launcher prepared; no system package changes, no native game evidence yet.

- G001D.1 compatible runtime search did not succeed on PC (ORT1.32.0-1). User approved isolated trainer021 rebuild against installed libraries; auto launch after dependency/version gates, actual build pending.

- G001D.2 PC build completed 662/662; incorrect standalone MMAI file check blocked launch. G001D.3 corrects integrated libvcmi.so checks, no rebuild required for existing binary.

- G001D first graphical human vs G001 B9 completed per report:15 logged model decisions, no logged fallback, manual human attacker, exact initial packet, exit0. Defender experimental; battle outcome/action traces pending. [Evidence](research/031-learning/G001D-direct-game.md).

- G001D first human B9 archive audited: human win,340/6322 AI Value lost, all40 gnolls killed; G001 9 MOVE/5 WAIT/1 AMOVE, two stacks died without attack. Defender role mismatch confirmed, no fallback in console. [Analysis](research/031-learning/G001D-human-B9-analysis.md). No training import or promotion.

- G001D B10 completed per report,7 logged decisions; user observed shooter approach instead of firing. Automatic allowlisted battle archive prepared and helper tested with B9 evidence; full B10 trace pending. [Notes](research/031-learning/G001D-B10-archive.md).

- B10/B11 human archives verified. B10 human loss1432/10865, G001 4 SHOOT/3 AMOVE; B11 human loss1708/8431, G001 four consecutive attacks killed16 skeletons, lost20 hobgoblins in exchange. Speed/initiative curriculum proposed, not implemented. [Analysis](research/031-learning/G001D-human-B10-B11-analysis.md).

- G002 frozen snapshot bfc45908:49 accepted batches,22664 verified fights,181 roots/5251 actions before dedup. Ranking-focused training prepared, G001 comparator, no runtime result yet. T11 movement and paired mirror-army policy comparisons proposed. [Plan](research/031-learning/G002-plan.md).

- G002 offline training complete:181 unique positions,34 validation, enemy71.59 own84.80 regret3.37 vs G00169.95/86.06/5.01; later13 only +0.09pp enemy. No promotion. G002C export prepared (573 graph comparisons), runtime pending. [Result](research/031-learning/G002-result.md).

- G002C strict ONNX export failed at action684 vs683 after359 graph checks; G002C1 explicit numerical near-tie selector and diagnostics prepared, checkpoint unchanged, re-evaluation and exact parity pending.

- G002C1 export parity complete:573/573 variants, zero root choice changes, exact ONNX SHA844471d4. Separate G002D PC launcher/archive prepared; native game pending. G001 preserved, NIGHT032 pending.

- G002D first human B9 complete;8 model decisions, no logged fallback, identical terminal losses to G001 B9 (human340/6322, all gnolls lost). [Analysis](research/031-learning/G002D-human-B9.md). No promotion.

- NIGHT032 prepared: controlled multi-stack armies, fixed hero stats/mana0, movement/initiative/support/mirror/shoot roots with slot telemetry, new isolated data and existing replay/tempo gates. True self-play not implemented. Server test pending.

- G002E direct-action offline ablation prepared (A/A0/B/C/D x5 paired seeds). Frozen 181 roots, NIGHT032 untouched; server preflight and training pending. [Plan](research/033-learning/G002E-plan.md).

- TEAM R1 offline complete: 8 models, 18 validation roots; specialist ensemble enemy85.47/own81.67/regret6.77 vs generic85.32/81.43/6.92. No established specialization advantage. [Audit](research/034-team/TEAM-R1-result.md). Preserve all models, no promotion.

- CASTLE 0.1 faction-specific mirror pilot prepared: seven upgraded stacks 100/70/50/30/20/10/5, static knowledge14 creatures, actual OTHER_ENV dual control probe with two non-neural reference policies. Native validation pending; no training or existing data changes. [Plan](research/035-castle/CASTLE-001-plan.md).

- CASTLE 0.1 first native attempt FAILED: 3 synthetic tests pass, first AF/AF worker exit1 after61.26s, no accepted battles; exact process.log needed. Original data unchanged per report. [Evidence](research/035-castle/CASTLE-001-first-failure.md).

- CASTLE 0.1a: diagnostic proves one attacking action then defender initial reset failure, mirror stats equal. Fix initial connect and first-terminal acknowledgement protocol; four local helper tests pass, native rerun pending. [Fix](research/035-castle/CASTLE-001a-fix.md).

- CASTLE 0.1a: both sides finished AF/AF, same terminal winner1/[0,24], but worker exit139; no accepted battles. 0.1b retains both envs, parks workers, adds fault diagnostics. Native rerun pending. [Fix](research/035-castle/CASTLE-001b-fix.md).

- CASTLE 0.1b complete 6/6 dual control,360 decisions, RA4/4 vs AF. CASTLE 0.2 bounded G002 compatibility pilot prepared separately, no faction training or promotion. [Evidence/plan](research/035-castle/CASTLE-002-plan.md).

- CASTLE 0.2 first control PASS (74 decisions), G002 startup failed: NumPy absent in learning venv. 0.2a uses existing export venv and requires offline parity on all74 control graphs before native launch. Server rerun pending.

- CASTLE 0.2a PASS8/8,469 decisions,203 G002; RA4/4 vs G002. 0.3 bounded dual replay pilot prepared on fresh Castle mirror seeds, initial RA control, no training yet. [Result/plan](research/035-castle/CASTLE-003-plan.md).

- CASTLE 0.3 PASS16/16,1119 decisions,4 roots (3 unique graphs),16 action records. WAIT promising on two seeds, no training. 0.3b four isolated stratified collection lanes prepared, native validation pending. [Evidence/plan](research/035-castle/CASTLE-003b-plan.md).

- CASTLE 0.3b PASS111/111,7408 decisions,24 roots/19 unique hashes/127 action records. Attacker opening WAIT4/4 vs RA baseline2/4, exploratory. 0.3c eight isolated lanes with preassigned AF/RA policy pairs prepared; no training yet. [Result/plan](research/035-castle/CASTLE-003c-plan.md).

- CASTLE 0.3c PASS 221/221, 14210 decisions, 48 roots / 38 hashes, 253 action records. NIGHT 0.4 prepared: eight-seed batches, movement-only stratum, reserve/cursor, compact per-batch audit archives and morning summary. Native preflight pending. [Plan](research/035-castle/CASTLE-NIGHT004-plan.md).

- CASTLE SELFPLAY 0.5 experimental neural night prepared: bootstrap 396 Castle action labels, four specialists + coordinator, both sides frozen neural weights, retrain after each accepted eight-lane batch. Three local synthetic tests passed (labels, train/restore, guard/selection); archived initial graph yields 882 features per action. Native integration pending; no claim of improvement or promotion. [Plan](research/035-castle/CASTLE-SELFPLAY005-plan.md).

- CASTLE A/B SELFPLAY 0.6 prepared: independent neural teams, common Castle-only bootstrap then separate corpora, short eight-lane batches, both retrained between batches, no promotion. Server native preflight pending. [Plan](research/035-castle/CASTLE-AB006-plan.md).

- CASTLE AB006 first batch FAILED: 47 terminal/3 non-normal terminal, 4520 decisions, no new generation. AB007 tactical priors and cap-only exclusion prepared, 3 local helper tests pass, server integration pending. [Plan](research/035-castle/CASTLE-AB007-plan.md).

- CASTLE AB007 first battle batch PASS64/64,7921 decisions,16 roots/64 actions; training not confirmed by battle report. AB008 adds Qwen choice of up to two extra verified alternatives and imports last committed trained 007 checkpoint. Native validation pending.

- SELFPLAY008 started at generation6 (A2215/B2086 examples),21 tests pass,Qwen ready. Publication update009 prepared, preserves 008 state/cursor, automatic compact reports on research-results. Local Git test passed, server integration pending.

- CASTLE Qwen010: GitHub publication works; 3 published cycles trained through G0009 but all Qwen requests timed out. Compact prompt, 1024 token cap, 600s timeout and explicit no-thinking request prepared; same state and weights, server validation pending.

- CASTLE 011 prepared: exact graph/renderer identities, measured mentor memory, explicit loss percentages and structured action echo; no inference wall-clock deadline, STOP cancellation. Same state/weights. Two synthetic context tests passed, native integration pending.


## 2026-12-23 — PROGRESS037 and universal trainer decision
- PROGRESS037 holdout: all 576 complete, no caps/mismatches; G0031 B 87/96 wins, enemy98.46%/own73.11%; G0020 A 75/96, enemy96.32%/own84.76%. G31 A worse than G20 A under primary; G31 B primary vs G20 B inconclusive despite more wins and lower own losses. One initial formation only. [Full analysis](research/037-progress/HOLDOUT-RESULT.md). Preserve candidates, no automatic promotion. Research next; independent future test split needed.
- User approved [Universal Trainer Core 0.4.0](research/trainer/UNIVERSAL-TRAINER-ARCHITECTURE.md): native GUI, replaceable scenario and model packages, versioned protocol, no recompilation for compatible packages. Defer implementation until next models to test. No browser trainer; Native039 experimental only. No engine/model code changes in this documentation update.
