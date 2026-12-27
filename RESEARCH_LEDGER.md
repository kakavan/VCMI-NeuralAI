# Накопительный журнал исследований
Добавлять новые записи в конец. Статусы: подтверждено файлом, локальный тест, наблюдение, гипотеза, не подтверждено. Не удалять неудачи; исправления добавлять явно.
## 2026-12-21 — исходная сводка
| Этап | Результат | Ограничение |
|---|---|---|
| 0.1.9–0.2.0 | B5–B21, MMAI и BattleAI завершили 17/17; одинаковый старт; совпадение результата с эталоном MMAI 17/17, BattleAI 4/17 | Журнал vcmi-020.log; не доказательство точного replay произвольного хода |
| 0.2.1–0.2.2 | Ручные повторные бои; экспорт B9: 2 попытки, 122 события, 64 действия | Число действий не равно числу решений игрока |
| 0.2.3.2 | Ручная передача через mount; успех копирования отделён от импорта | Локальный отчёт 18/18; ResourceWarning о незакрытых SQLite соединениях; реальные права mount и импорт поздних боёв не подтверждены |
| 0.2.4 | 4 локальных теста, интеграция на seed-данных (17 сценариев, 40 baseline runs, 2 ручных боя согласно журналу этапа); 64 действия, 32 совпадения с запросом игроку, 30 действий стороны противника, 2 плохой морали | train_ready=false: неполное состояние, нет легальных альтернатив и replay RNG |
| 0.2.5 | 5 локальных тестов, интеграция на 2 боях через имитированный API | Реальная Qwen4 и точность тактики не испытаны. Никакие веса не обучены |

B9: первая попытка 494 потерь AI Value, вторая 340, контроль 354; обе победы. Улучшение 31,17% относительно первой, 3,95% относительно контроля. Стоимость начальной армии 6322. Более поздние 640 и 240 были видны на скриншотах; записи и серверный импорт не проверены. Вывод об ожидании — гипотеза, не причинный результат. [Доказательства](research/2026-12-21-baseline.md).

## 2026-12-21 — изучение методов MMAI и начало базы знаний
Источник: [дневник vcmi-gym](https://smanolloff.github.io/projects/vcmi-gym/). [Краткие выводы и наш протокол](research/mmai-training.md). Чужие результаты не являются нашими измерениями.
Создан [индекс FizMiG](knowledge/README.md) и план карточек проверяемых правил. Версия 2.94 указана на HoMM Hub; сам PDF получить не удалось. На этом этапе ни одно правило не помечено как извлечённое из 2.94 или проверенное симуляцией. Обучение ещё не запускалось.

## 2026-12-21 — Knowledge Base 0.1.0
Получены оригиналы, [реестр SHA-256](knowledge/SOURCES.md). PDF: 743/743 страницы, 406 закладок, 2 384 585 символов текстового слоя, пустых страниц нет; XLSM: 82 листа, макросы не запускались. Опубликованы 65 разделов с диапазонами, [индекс для программ](knowledge/fizmig/index.json), [три карточки](knowledge/fizmig/combat-notes.md), локальный индексатор. Проверена выборка 514–518. Исходные цвета, формулы, изображения и таблицы требуют визуальной сверки; XLSM значения пока не извлечены. Ни одна карточка не проверена движком. Qwen4 ещё не подключена к индексу. Публичная копия исходного справочника не размещена. Приоритет — база знаний и сбор тактик.

## 2026-12-21 — Knowledge Base 0.1.1
Создан полный локальный текстовый каталог: 66 Markdown-файлов (65 разделов и предисловие), 743 страницы, 2 384 585 символов. Сверены с индексом 0.1.0, проверены хеши текста. Поиск 'ответн удар' вернул 586, 588, 668. Опубликованы [код и инструкция](knowledge/fizmig/TEXT_CATALOG.md), [10 дополнительных собственных карточек](knowledge/fizmig/rules-011.md) / JSON. Это не публикация полного текста: явная лицензия на републикацию не обнаружена в предоставленном PDF и на странице HoMM Hub. Новые карточки проверены по текстовому слою; цветовые различия, исключения и движок ещё требуют проверки. Интеграция Qwen4 не выполнена, веса не обучались.

## 2026-12-21 — разрешение и подготовка KB 0.1.2
Владелец репозитория сообщил о согласии автора FizMiG на размещение и указал официальное хранилище https://vk.ru/docs-19157427. HoMM Hub обозначено как зеркало. Повторно извлечён текст предоставленного PDF с проверенным SHA-256: все 743 записи равны ранее полученным, 66 Markdown-файлов совпадают с JSONL по каждой странице; 406 закладок, 2 384 585 символов. Проверен пакет с манифестом и программой verify.py. Загрузка полного текста в GitHub пока не подтверждена. Проверка цветов, формул и таблиц по изображениям и проверка механик в VCMI остаются отдельными задачами.

## KB 0.1.2 — публикация текста FizMiG
По сообщению владельца репозитория, автор разрешил размещение. Официальные файлы: https://vk.ru/docs-19157427. Опубликованы 743 страницы текстового слоя, 66 Markdown-файлов, JSONL и 406 закладок; повторное извлечение из предоставленного PDF совпало с исходным каталогом. Проверка verify.py подтверждает равенство Markdown/JSONL для каждой страницы и контрольные суммы. Изображения, цвет и геометрия таблиц не перенесены; правила VCMI не верифицированы.

## 2026-12-21 — проект протокола обучения
Опубликован [протокол](research/training-protocol.md) с ролями справочника/Qwen4/движка, учебной программой, диагностическим пилотом и критериями измерений. Число состояний и seed — стартовый экспериментальный бюджет, не выполненные прогоны. Совместимость и производительность vcmi-gym не проверены; никаких весов не обучалось.

## 2026-12-21 — 0.2.6A: аудит и подготовка сборки
План обучения утверждён пользователем. Проверены исходники V15, pinned fork, требования CMake и ограничения seed/процессов; [аудит](research/026-gym-audit/README.md). Опубликован скрипт подготовки и сборки на 20 потоков, без изменений текущей игры. Фактический результат сервера ещё неизвестен; скрипт локально не исполнялся. Следующий контроль — libmlclient.so, затем коннекторы и 100 пилотных боёв.

## 2026-12-21 — 0.2.6A PASS, 0.2.6B подготовка
Сборка VCMI fork d5b2e438 на сервере завершена 100%, ENGINE_BUILT exit=0, libmlclient.so 15M, ONNX Runtime найден, ldd без not found. GCC/CMake предупреждения сохранены как ограничение. [Отчёт с хешами доказательств и план B](research/026-gym-audit/026A-result-026B-plan.md). Python 3.13 выбран отдельно от системного 3.14 для pinned pybind11 2.13.6. Скрипт connectors.sh ещё не испытан, боёв и обучения нет.

## 2026-12-21 — 0.2.6B PASS, 0.2.6C подготовка
4/4 native-модуля собраны и импортированы, pip check OK; V15 пять типов действий, MAX_ROUNDS=30. [Отчёт с SHA256 журнала](research/026-gym-audit/026B-result-026C-plan.md). Пилот C: ml-mini, StupidAI, случайная допустимая политика, trace и терминальный итог, внешний лимит. Реальный бой и replay пока не подтверждены.

## 2026-12-21 — 0.2.6C PARTIAL
Первый реальный терминальный бой V15 vs StupidAI: 15 решений, 8 раундов, поражение, 1.455 с, SIGSEGV после записи результата. Штатный PASS не достигнут. [Отчёт, хеш журнала и план C1](research/026-gym-audit/026C-result-026C1-plan.md). Гипотеза двойного native shutdown не доказана; процессная изоляция — отдельный обход с внешней проверкой. Ожидается серверный тест, веса не обучались.

## 2026-12-21 — 0.2.6C1 PASS
Архив проверен независимо: три равные трассы, 45/45 допустимых действий по экспортированным ID, 2799 доступных ID, 0 аварий по supervisor; исходный SIGSEGV обойдён, не исправлен. [Хеш доказательства и план 026DE](research/026-gym-audit/026C1-result-026DE-plan.md). Подготовлены 50 пар seed, 100 последовательных запусков; ещё не исполнены. Веса не обучались.

## 2026-12-21 — 026DE launch correction (026DE.1)
Журнал пользователя: прежний launcher компилировал batch-pilot.py, но запускал supervise.py с --control; argparse exit=2, затем tar завершился ошибкой из-за отсутствующего results. Ни одного боя серии не начато. Исправлен единый путь BATCH для компиляции и запуска; архив включает launch-status.txt даже при отсутствии results, сохраняет исходный код возврата. Добавлен тест реального shell launcher с подменённым runtime (success/early failure/partial failure). Рабочий движок, smoke-process.py и batch-pilot.py оставлены без изменений. Испытания реальных боёв ещё не возобновлены.

## 2026-12-21 — 026DE PASS
Independently checked 100 traces: 50/50 equal pairs, 1640 legal decisions, no worker failures. One initial observation, 50 distinct endings, random policy 0 wins. 161.88 s. [Evidence hash and parallel plan](research/026-gym-audit/026DE-result-026F-plan.md). 026F uses mount namespace isolation, 24 matched seeds per width 1/2/4/8; no server result yet. Native shutdown not repaired; no trained weights.

## 2026-12-21 — 026F PASS / 027A preparation
96 verified battles, 1572 valid decisions, 105264 legal ID entries, all fingerprints equal to DE references; original inventory unchanged. 1/2/4/8 workers: 2209/4295/8339/15134 battles/hour. [Evidence and branch protocol](research/026-gym-audit/026F-result-027A-plan.md). 027A enumerates 25 actions at one replay-verified state, two repeats; diagnostic quantized net army-value score, no expected-value or training claim. Native shutdown not repaired. Server execution pending.

## 2026-12-21 — 027A PARTIAL / 027A.1
Eight terminal traces independently verified, 136 legal decisions, original action 101 exact control match; group gate failure on action 98. No pairs or accepted tactical ranking. [Evidence and correction](research/026-gym-audit/027A-result-027A1-plan.md). Added bounded group drain, persistent groups and forced cleanup remain failures. Rerun 50 cases; tests and actual server run pending.

## 2026-12-21 — 027A.1 PASS
50 terminal traces, 25 matched pairs, 858 selected legal IDs; original control exact. Two actions 214/215 give 23 permille net enemy value loss, others 0, all losses; one seed only. [Evidence and 027B protocol](research/026-gym-audit/027A1-result-027B-plan.md). 425 runs prepared, fixed engine seed, eight continuation seeds per policy, separate rankings. No server execution yet.

## 2026-12-21 — 027B PASS / 027C preparation
425 terminal traces independently validated, 7338 legal decisions, 25 controls exactly match A1. Fixed state and engine seed: Attack First 24.31% mean enemy net value loss vs 8.79% uniform; 133 better/67 equal/0 worse, all losses. [Evidence, limits and next test](research/026-gym-audit/027B-result-027C-plan.md). Preserve provisional heuristic, not universal rule. 027C: 104 runs with 48 pairs across maps/opponents, full observations, server test pending. No weights trained.

## 2026-12-21 — 027C PARTIAL / 027C1
40 terminal traces and 846 frames verified; Attack First improves all 16 matched pairs on ML Mini against two opponents, one win StupidAI. Eight map startup failures owner=2, no result; 56 not started. [Evidence, fault and next plan](research/026-gym-audit/027C-result-027C1-plan.md). 027C1 uses native random armies with target 30K/100K, paired smoke gate, 8 controls and 64 new runs. Previous evidence preserved; server test pending, no weights trained.

## 2026-12-21 — 027C1 PARTIAL / 027C2
72 terminal results, 1692 decisions, 1764 observation hashes independently checked; one material initial-state mismatch at seed 272006 100K BattleAI. Matched-only 31/31 improvements, 66.42% vs 23.68% net enemy loss; 9 vs 0 wins. [Evidence, exclusion and diagnostic plan](research/026-gym-audit/027C1-result-027C2-plan.md). 027C2 fixed repeats, no cherry-picking. No server result yet; no trained weights.

## 2026-12-21 — 027C2 technical PASS / reproducibility FAIL
40/40 terminal, 821 legal decisions, 861 frame hashes; three groups reproducible, BattleAI seed 272006 5 initial variants and 8 trace variants, including sequential. [Evidence, source finding and native trace plan](research/026-gym-audit/027C2-result-027C3-plan.md). Default RNG seeded by time/thread is concrete candidate, not established cause. 027C3 20 runs prepared, no engine patch, no trained weights.

## 2026-12-21 — 027C3 PARTIAL
8 verified control battles, 120 legal decisions, 128 frames. RNG configuration regex gate failed before first traced battle; original inventory unchanged. [Evidence and 027C3.1 correction](research/026-gym-audit/027C3-result-027C31-plan.md). Structural private settings edit, six tests prepared; same 20-case plan. No new RNG evidence or trained weights.

## 2026-12-21 — 027C3.1 technical PASS / reproducibility FAIL
20 verified terminal traces, 398 legal decisions, 418 observation hashes; 12 native traces. Six BattleAI runs at seed 272006 yield distinct activeStack RNG seeds before first Python action; six distinct battle fingerprints, three initial states. [Evidence and limits](research/026-gym-audit/027C31-result.md). Close bounded diagnostic, keep BattleAI nonreproducibility visible. User proposed GitHub two-way Qwen task/report/correction exchange; [Research Control R1 protocol](research/research-control/PROTOCOL.md) proposed only, no active runner or training.

## 2026-12-21 — Research Control R1a preparation
Role clarification: ChatGPT studies tactics/FizMiG and designs experiments, Python verifies metrics, Qwen classifies technical reports, VCMI simulates, separate GNN training later. RC001 r1 pinned 027C3.1 archive, no new battles, one model call, bounded report to research-results. Six gate tests prepared; real execution not verified. [R1a](research/research-control/R1A.md). Next 028A target selection after feature audit.

## 2026-12-21 — RC001 r1 GitHub transport PASS
Remote report bc5ce305, only report file changed, task SHA verified, main unchanged by server. Metrics match prior archive audit. Qwen classifications accepted; priority revised to reproducible_tactics, continue_stupidai. [Review and r2](research/research-control/RC001-review.md). r2 manual acknowledgement prepared; no new battles or weights, server run pending.

## 2026-12-21 — RC001 r2 PASS / 028A initial feature audit
Remote revision 2 confirms correction with unchanged facts and exact prior commit; manual two-way exchange verified, automation not demonstrated. [Review](research/research-control/RC001-r2-result.md). Local archive audit joins all 2564 attack entries in 398 decision frames to owner, primary target and damage estimate. [Feature audit and limits](research/028-tactics/028A-feature-audit.md). Next validate encoding and tactical policy. No weights trained.

## 2026-12-21 — 028A prepared
Pinned V15 signed HP/net-value estimates and primary-target edges support four fixed scoring policies. 136 runs planned, StupidAI, 30K/100K, 16 development and 16 fresh scenario cases, exact initial/legacy/Attack First gates. [Protocol](research/028-tactics/028A-plan.md). No runtime result or training yet.

## 2026-12-21 — 028A PASS / 028B preparation
136 terminal traces, 3337 decisions, 3473 observation hashes, 241064 legal entries independently verified. Retaliation Aware fresh seeds 79.36% vs Attack First 69.47%; overall 77.89% vs 74.32%, heterogeneous results. Kill Priority lowest own loss overall. Preserve candidates and baseline. [Results and 028B design](research/028-tactics/028A-result-028B-plan.md): 3 development states, 331 planned trials, exact prefix gate, compact report to results branch. No training yet.

## 2026-12-21 — 028B compact report reviewed / 028C
Server report 89610471: 331 terminal, 10792 decisions, 11123 frames. Recalculated rankings and aggregate consistency; all three selected positions favor MOVE/WAIT on four conditional draws. Selection bias, S01 best loses all four. [Evidence, limits and fixed confirmation plan](research/028-tactics/028B-result-028C-plan.md). 243 fresh continuation trials planned, no new engine seeds, no training. Full evidence local.

## 2026-12-21 — 028C remote review / 028D preparation
Server report c9daa613: 243 terminal; per-seed published aggregates recalculated, no discrepancies. S01/S03 movement supported, S02 WAIT depends on continuation; S01 WAIT exploratory +17.75pp under Retaliation Aware. [Evidence, limitations and 028D plan](research/028-tactics/028C-result-028D-plan.md). Fresh 16 seeds, bounded all-action labels, explicit split and provenance. No weights trained.

## 2026-12-21 — 028D PARTIAL
Publication PASS, experiment FAIL at new-baselines. 3 tests passed; 8 of 9 attempted baseline checks passed, 1 failed; 7 unattempted. No labels or training. Compact failure report missing diagnostic detail. [Evidence and next step](research/028-tactics/028D-partial.md).

## 2026-12-21 — 028D diagnosis and D1
D08 seed274008, 14 completed decisions, unexpected HP gain at next decision. Engine supports healing in exchange, sign restriction invalid; exact effect unverified. Eight accepted baseline rows reported 145 decisions,153 frames,9768 legal entries. [Fix and controls](research/028-tactics/028D1-fix.md). Same seeds/budget, no training.

## 2026-12-21 — 028D1 remote PASS / 029A preparation
Report 403cf0de: 1227 terminal, 15 complete root graphs, 299 legal actions, 1196 labeled continuations. 11 development/4 validation roots, MOVE dominates. D08 fixed, eight prior controls match. Remote summary checked; raw archive not independently revalidated here. [Audit and GNN smoke protocol](research/029-learning/029A-plan.md). No training yet; targeted FizMiG curriculum retained.

## 2026-12-21 — 029A dataset audit PASS / learning blocked
Server confirmed local archive, root graphs, labels and outcomes audit for 15 positions / 299 actions. TORCH_UNAVAILABLE, no training or new battles. [Result and isolated environment plan](research/029-learning/029A-audit-result.md).

## 2026-12-21 — 029A technical learning PASS / 029B
Server report 570a181d: CPU PyTorch GNN trained 100 epochs in 17.4 s, train loss decreased 98.12%, validation MSE worse than constant. Preserve first weights, no generalization claim. [Controlled-map lesson pilot](research/029-learning/029A-result-029B-plan.md) prepared: same creature totals, 0/1/3/5 singletons, exact runtime quantity and repeat gates; 16 runs pending. No G001 promotion.

## 2026-12-21 — 029B partial / 029B1
Server report d25dacb6: maps stage BadZipFile, no battles, originals unchanged. Old ZIP reuse locally reproduced; copied metadata passes minimal reproduction. Source map header/objects CRC checked. [Fix and regression tests](research/029-learning/029B1-fix.md). T01 unchanged; no new training.

## 2026-12-21 — 029B1 PASS / 029C
Remote report d3aedc82: controlled-map generation and 16 repeated battles PASS. All losses; n0 Retaliation Aware best descriptive enemy loss50.08%; splitting without coordinated tactics not helpful here. 029C evaluates every legal action at selected one-creature turns, archived maps and full replay controls. [Evidence and plan](research/029-learning/029B1-result-029C-plan.md). Raw archive local; no new model training.

## 2026-12-21 — 029C PASS / 029D
Remote report 1cc5ef1b: all 356 branch outcome joins and means checked, 359 terminal, 89 actions (83 moves). Best conditional improvement n1 +17.953pp, all defeats; no attack root or verified guard mechanism. [Results and new guarding hypothesis](research/029-learning/029C-result-029D-plan.md). 68 controlled trials prepared, original weights preserved.

## 2026-12-21 — 029D PASS / tactical refinement / 029E
Remote report 5505a1c9: 68 terminal, 1467 decisions, 1535 frames, 32 pairs enemy 2 better/30 equal/0 worse, mean +0.443pp, 12 wins each. Guard proxy not promoted. User clarified terminal damage priority, corner/full-stack guard, wait tempo and conditional retaliation consumption. [Principles](research/028-tactics/TACTICAL-PRINCIPLES.md), [results and instrumented replay plan](research/029-learning/029D-result-029E-plan.md). No new weights.

## 2026-12-21 — 029E PASS / NIGHT029
44 exact instrumented replays, zero strict retaliation opportunities; n5 extra SHOOT and +10.08pp correlated, mechanism not proved. User requested overnight accumulation with Qwen. [Campaign](research/029-learning/NIGHT029-plan.md) prepared: bounded batches, deterministic coverage, strict model menu, local evidence and compact publication. No new training, first runtime pilot pending.

## 2026-12-21 — NIGHT029 first batch partial
Report e8e4e591: 8 baselines pass, one control worker failure seed2900007, 15 verified terminal/16 attempts, 319 decisions/334 frames, no accepted labels, Qwen skipped. Original data unchanged per report. [Diagnosis pending](research/029-learning/NIGHT029-first-batch.md).

## 2026-12-21 — NIGHT029R1
User log confirms pre-root transition mismatch after step9, same initial and eight preceding transitions, exit1 clean. Exact causal source unknown. [R1 protocol](research/029-learning/NIGHT029R1-fix.md): only verified explicit transition divergence quarantined, entire root excluded; systemic or other errors stop. No engine/weight changes.

## 2026-12-21 — NIGHT029R1 first full cycle PASS
Remote report b6f71226: 542/542 terminal, zero failures, 6 complete roots/132 actions, 9653 decisions,10195 frames. Qwen accepted mandatory WAIT mode; absent SHOOT labels noted. Compact counts and coverage independently verified; full raw data local. [Evidence](research/029-learning/NIGHT029R1-first-pass.md). No new training.

## 2026-12-21 — NIGHT029R1 three batches
Snapshot d40cdd13: 1230 terminal, 23889 decisions, 25119 frames; one verified-by-server quarantine with campaign continuation. Qwen accepted attack for fourth batch. Guard no enemy loss gains, one own loss improvement0.749pp. [Details](research/029-learning/NIGHT029R1-three-batches.md). Compact checks only, no code or weight changes.

## 2026-12-22 — NIGHT029R1 fourth PASS, fifth FAILED
Report ba7a2b98: four accepted batches 1791 terminal,39201 decisions,40992 frames,17 roots/433 actions, four Qwen analyses. Fifth failed seed2900047 control; 16 terminal/17 attempts not accepted, original unchanged. [Evidence and pending diagnosis](research/029-learning/NIGHT029R1-four-pass-fifth-failed.md). No code changes.

## 2026-12-22 — NIGHT029R2
User diagnostic confirms first-decision state/legality assertion, no native crash; exact failing conjunct unknown. R2 only quarantines explicit different initial hashes with both raw frames and metadata verified; R1 transition handling unchanged. [Protocol](research/029-learning/NIGHT029R2-fix.md). Preserve prior four batches, no new weights.

- R2 initial launch blocked at compile: incorrect quarantine indentation, no runtime. Syntax-only hotfix; local worker compile PASS.

## 2026-12-22 — NIGHT029R2 first PASS, R3 full-control quarantine
R2 14/14 startup tests,481 accepted terminal/5 roots/117 actions. Second batch failed seed2900064 full baseline fingerprint mismatch; original unchanged. R3 validates divergent full control independently before quarantine, no label accepted. Local helper tests8/8 PASS; runtime pending. [Details](research/029-learning/NIGHT029R3-fix.md).

## 2026-12-22 — NIGHT029R3 three batches
Snapshot d2d34958: 944 terminal,27953 decisions,28897 frames,9 roots/225 actions including first SHOOT label of night. Two quarantines, no fatal failures; Qwen fallback once, continued. R3 full-control quarantine remains untested with engine. [Details](research/029-learning/NIGHT029R3-three-batches.md). No training or code changes.

## 2026-12-22 — NIGHT030 pilot preparation
User requests own/early damage and initiative/priority target statistics. R3 retained. New family schedule and tempo audit, same terminal objectives/label schema, 12/16 Qwen threads. [Protocol](research/030-learning/NIGHT030-plan.md). No runtime result claimed; bounded pilot pending.

## 2026-12-22 — NIGHT030 first batch PASS
531 terminal,8542 decisions,3 roots/130 actions,10 SHOOT. Two isolated divergences incl full-control. Exploratory own loss −21.99pp with same enemy100%, enemy gain+9.86pp with same own100% in separate root. No validation roots; no causal claim. Qwen12/16 8.86 tok/s, no proven speedup. [Evidence](research/030-learning/NIGHT030-first-batch.md).

## 2026-12-22 — NIGHT030 final review and NIGHT031 proposal
All13 compact reports reconciled;12 PASS6663 fights/45 unique roots/1532 actions. Failed final retaliation batch2/4 selected quarantined, no worker crashes, not causal proof. NIGHT031 isolation useful but accounting and cross-mode repeatability checks require revision; inspect saved frames first. Qwen6 fallback of12. [Review](research/030-learning/NIGHT030-final-NIGHT031-review.md). No code change or promotion.

## 2026-12-22 — NIGHT031A IsShotBy
Two saved mismatch frames have 7 and 2 differences exclusively in IsShotBy source-index list. No evidence yet that aligned edge records are equal. Read-only audit and six tests prepared; no new runs or acceptance changes.

## 2026-12-22 — NIGHT031A result / NIGHT031B pilot
Six tests passed server;13/14 archived discrepancy frames equal except IsShotBy order; 2900214 has additional differences. Narrow canonicalization diagnostic pilot retains raw evidence, replays all14 seeds width1/8, no label promotion. [Protocol](research/030-learning/NIGHT031B-canonical-pilot.md). No engine change or runtime claim.

## 2026-12-22 — NIGHT031B replay audit
Report SHA59c98704: 24/26 known order-only cases pass plus2/2 seed2900214, 68 terminal/69 attempts. Seed2900022 reward71 vs68 at transition13; strict full pilot criterion not met. Keep narrow canonicalization, retain real quarantine; 031C read-only diagnosis. [Details](research/030-learning/NIGHT031B-result-NIGHT031C-plan.md).

## 2026-12-22 — NIGHT031C result / NIGHT031D pilot
Read-only diagnosis complete; genuine transition divergence confirmed, not proven RNG. Preserve narrow IsShotBy canonicalization and quarantine. NIGHT031D bounded three-batch collector with raw evidence, canonical history and separated tempo counts. [Protocol](research/030-learning/NIGHT031C-result-NIGHT031D-plan.md). No runtime result or weight changes.

## 2026-12-22 — G001 preparation
Freeze published snapshot b413811c, audit 104 roots/2928 actions/11712 continuation labels before canonical dedup. Train two-layer GNN on historical dev split, compare fixed rules on validation; no promotion or native match claim. [Protocol](research/031-learning/G001-plan.md).

## 2026-12-22 — G001 first launch fix
Relative Git path filter returned no root-level reports. Reproduced locally, add --full-tree and counts; do not lower snapshot expectations. Training not yet executed.

## 2026-12-22 — NIGHT031D CPU4
Published batch6 PASS, cumulative2846 verified fights/18 roots/693 actions. Restore Qwen4 generation/12 prompt threads in separate controller; report metadata updated. No matched speed benchmark or new runtime claim. G001 snapshot unchanged.

## 2026-12-22 — G001 first training complete
Uploaded report SHA105b4164; model SHA049d5261, 40 epochs, CPU2,104 roots. MSE improved, action choice weaker than AF/RA on16 validation roots. Preserve checkpoint, no promotion. G001A frozen fresh18-root test prepared. [Evidence](research/031-learning/G001-result-G001A.md).

## 2026-12-22 — G001A fresh evaluation / G001B preparation
Report SHA629062dd:18 positions,693 actions, no reported overlap. G001 enemy83.083 vs AF83.600/RA83.768; own73.784 vs72.855/72.052. Forward median7.295ms. Freeze model, native bridge/preflight and 26-battle pilot prepared, runtime pending. No promotion.

## 2026-12-22 — G001B bridge preflight
Console SHA ffe98142: G001_BRIDGE_PREFLIGHT_PASS, syntax checked, exact model/graph/direct-vs-RPC choice gate passed. NumPy warning nonfatal. Native pilot pending, no model promotion.

## 2026-12-22 — G001B native full battles
Report SHA e689c42c;26 terminal,527 decisions,553 frames,196 G001 decisions including repeats,2 exact repeats. G001 enemy60.58 own93.13 wins2/8, AF60.68/95.33 wins1, RA73.05/86.87 wins2. Strong positive seed310101 and several weak cases; no superiority or promotion. [Evidence](research/031-learning/G001B-result.md). Preserve model, resume collection, human integration pending.

## 2026-12-22 — G001C export preparation
Archived trainer/old V15 loader and pinned V15 ABI reviewed. Prepare attacker-only ONNX, exact recorded-decision parity before native loading; no defender or game compatibility claim, no code installed in game. Local ONNX deps unavailable, server validation pending. [Protocol](research/031-learning/G001C-plan.md).

## 2026-12-22 — G001C export complete
Uploaded report SHA d12c5a90; ONNX SHA0f9b9300,196/196 decisions and392 variants matched per server; model bytes440677. Stage on primary PC via manual verified copy, inspect actual trainer and isolated attacker-role integration. No runtime game claim or weight changes. [Evidence](research/031-learning/G001C-result-G001D.md).

## 2026-12-22 — G001D PC direct game
Model transfer SHA matched. User requests direct launch; existing trainer forces human attacker, use explicitly experimental defender compatibility trial without metadata change or training import. Isolated MMAI config and log gates; local syntax/mock tests passed, real game pending.

## 2026-12-22 — G001D.1 runtime compatibility
First graphical launch failed at version preflight (ORT ABI VERS_1.29.0 missing). Prepare isolated runtime copy and actual symbol/version checks, no system downgrade. No battle executed.

## 2026-12-22 — G001D.2 rebuild
PC cached runtime search stopped; user authorized rebuild. Copy exact patched trainer source from mounted server and preserve Git identity; compile on PC with installed ORT1.32, isolated build and direct B9 launch. No native success yet.

## 2026-12-22 — G001D.3
PC compilation reached662/662. MMAI OBJECT is bundled into facade at 5f7a0bc; correct post-build gate, verify actual link inputs and ORT dependency before game. No native match yet.

## 2026-12-22 — G001D.4 first human battle
Report SHA5acf1e0e: EXPERIMENTAL_GAME_COMPLETE,15 logged decisions, no logged fallback, manual human attacker vs attacker-trained G001 defender. Initial packet matched, result exists, model unchanged. Need raw outcome and traces before tactical evaluation or training import. No model promotion.

## 2026-12-22 — G001D first human battle audit
Archive SHA7503c58d; B9 exact historical start packet. Human win with4 skeleton warriors lost (340/6322 AI Value); G001 loses40 gnolls, first14 actions MOVE/WAIT, final attack killed by retaliation. 37 valid actions/4 hits,15 G001 decisions. Attacker-trained model used as defender; no causal or strength claim. Keep as diagnostic evidence, not supervised labels. [Analysis](research/031-learning/G001D-human-B9-analysis.md).

## 2026-12-22 — G001D.6 B10 and evidence archive
B10 report SHA e6bf2235,7 decisions, no logged fallback; shooter choice concern awaiting trace/legal evidence. Archive helper verified locally with B9; automatic per-game packing and exact report hash recovery. No rebuild or model change.

## 2026-12-22 — G001D.7 B10/B11 human tactical audit
Both archive manifests verified, human wins, exact packets. B10 full-stack magog melee costly, actual shot legality unknown. B11 positive four consecutive attacks/16 skeletons killed, costly20 hobgoblins lost; record user speed/initiative insight and matched controls. No training labels, model/collector unchanged. [Evidence](research/031-learning/G001D-human-B10-B11-analysis.md).

## 2026-12-22 — T11 tactical proposal
User speed/slow-stack mutual support hypothesis grounded in FizMiG text and B11 human observation. Pinned V15 Unit has no explicit speed feature, ActsBefore and reach-derived edges present. Record controlled scenario curriculum and optional diagnostic feature audit; no native implementation, no G001/NIGHT031D changes. [Plan](research/028-tactics/T11-speed-initiative-support.md).

## 2026-12-22 — G002 preparation and mirror proposal
Published coverage 49 batches/22664 verified fights/181 roots/5251 actions/21004 outcomes. Train same graph schema with within-root ranking and exact G001 comparator, frozen snapshot bfc45908. Ranking helper smoke passed, native training pending. T11 movement and mirror armies with swapped sides planned, no collector changes.

## 2026-12-22 — G002 offline result
Report SHA a94135d3,181 positions,5251 actions,21004 rollouts,60 epochs,155.953s. Validation G002 +1.64pp enemy/-1.26pp own vs G001,8/17/9 enemy; later13 nearly tied, single large gain influences mean. No full battle or promotion. Prepare V15 parity export; T11/MIRROR pending.

## 2026-12-22 — G002C1
G002C failed (report SHA2069d49c),181 roots pass,89 battle decisions pass. New epsilon selection policy with exact revised parity, strict diagnostics and root outcome re-evaluation; no weight or collector changes. Five local selector tests pass; ONNX integration pending.

## 2026-12-22 — G002C1 parity complete
Report SHA ed8add7f;181 roots,196 recorded decisions,573 graph variants. Two strict mismatches represent same near-tie decision; revised selection matches both runtimes. Zero root choice changes; checkpoint unchanged. Separate G002 human launcher and archive prepared, native defender trial pending.

## 2026-12-22 — G002D B9
Archive SHA ad0fffe1, manifest verified, same packet as G001. Human wins with340/6322 loss, G002 6MOVE/1WAIT/1AMOVE, same final losses as G001, no superiority. Preserve both generations; no training import.

## 2026-12-22 — NIGHT032 preparation
User requests troop-only tactical data. B13–B16 zero G002 decisions, trivial armies/spell-retreat cases not suitable. New fixed-map collector with 5 weighted families, explicit speed/damage/queue telemetry, mirror initial-stat gates and exact branch controls. Separate data/night032, no G001/G002 changes. Native validation pending. [Plan](research/032-learning/NIGHT032-plan.md).

## 2026-12-22 — G002E independent ablation
Proceed without waiting for reviewer. Separate offline researcher with signed exchange estimates and conditional graph threat/target counts, nominal equal-size head control, frozen G002 snapshot and paired seeds. Commit 7a8ca4a. No native changes, NIGHT032 interruption or G003 promotion; server preflight/training pending.

## 2026-12-22 — TACTICAL TEAM R1 result
Report SHA e3bd39f3; independently recomputed 11 x18 metrics. Four specialists +0.147pp enemy/+0.244pp own vs matched generic; only four changed actions. DEFENSE paired positive, ATTACK and TEAM not improved on primary metric. Attack labels scarce73 development. Hindsight shortlist oracle diagnostic only. No new fights, no promotion. Next fresh candidate replay and richer attack coverage. [Result](research/034-team/TEAM-R1-result.md).

## 2026-12-22 — CASTLE 0.1
New faction-specific direction: fixed 285 creatures per side, all seven levels, mirror same faction, dual control and later four specialists/coordinator. Pinned Gym supports OTHER_ENV; first six-battle technical pilot, static creature knowledge, runtime initial stat checks and both perspectives. Active resurrection not exposed by V15. Separate faction data, no training or promotion. Server evidence pending.

## 2026-12-22 — CASTLE 0.1 first native failure
Report SHA7fcdc8ca, first AF/AF worker exit1, external timeout false, no orphan processes; original data unchanged per report. Three synthetic tests pass. Underlying exception unavailable; request process.log before changes. No promotion or training.

## 2026-12-22 — CASTLE 0.1a
Archive SHA3813a157; both mirror armies and stats validated, first action followed by invalid retreat-like terminal500/464. Defender connect calls reset, native active reset retreats. Correct raw initial connect and terminal handoff, preserve all data. Four synthetic protocol tests passed, native rerun pending.

## 2026-12-22 — CASTLE 0.1b
Report SHA e61ae297: seven tests pass, actual dual decision stream and matching terminal callbacks, exit139 after11.13s. Suspect secondary env destructor shutting down shared connector; lifetime correction and fault diagnostics prepared, no gate relaxation, zero accepted battles. Native validation pending.

## 2026-12-22 — CASTLE 0.1b result / 0.2
Report SHA1008a1b5,6/6 PASS,360 decisions,53.409s summed worker time, RA4/4 cross-policy wins on two seeds. Dual terminal/lifecycle checks pass per report. Prepare separate eight-battle G002 compatibility pilot with recorded scores and exact model hash, no faction training. Native 0.2 pending.

## 2026-12-22 — CASTLE 0.2a
Report SHA e30c50c4,8 tests pass,RA/RA PASS74 decisions; G002/G002 startup fails missing NumPy, zero neural decisions. Switch to proven export venv and preflight74 archived control states both sides. No model or engine changes. Native validation pending.

## 2026-12-22 — CASTLE 0.2a / 0.3
Report SHA6d627706:8/8 PASS,469 decisions,203 neural,RA4/4 cross-policy wins. Prepare dual replay with full canonical controls and per-side forced alternatives, interval/terminal labels; three helper tests pass, native integration pending. Preserve separate compatibility and faction data, no training/promotion.

## 2026-12-22 — CASTLE 0.3 result / 0.3b
Report SHA4a006224:16/16 PASS,1119 decisions,4 roots/3 hashes/16 action records; initial defender WAIT reverses defeat on both seeds, exploratory. No SHOOT/DEFEND labels. Prepare four independent replay lanes with opening/shoot/later strata and class-balanced candidates. Two local selector tests pass; new runner native validation pending, training_eligible false.

## 2026-12-22 — CASTLE 0.3b result / 0.3c
Report SHA989218f7. 111/111 terminal,7408 decisions,24 complete roots/19 hashes/127 action records; all reported terminal joins independently recomputed. Hindsight alternative improves18/24; opening attacker WAIT4/4 wins vs2/4 baseline. Four control checks pass per report; raw intervals not independently verified. 0.3c eight fresh seed lanes, two per AF/RA pair, exact same worker and selector; record continuation policies. No promotion or training. Server validation pending.

## 2026-12-22 — CASTLE 0.3c / NIGHT004
Uploaded report SHA38a3ca5e. 221/221 PASS,14210 decisions,48 roots/38 hashes/253 action records. Independent compact checks passed, raw not audited. Opening WAIT7/8 wins vs3/8 original. Night adds movement-only stratum and bounded repeated eight-seed batches with atomic cursor, stop gates and evidence archives. No training/promotion; native integration pending.

## 2026-12-22 — CASTLE SELFPLAY 0.5
User requests actual neural self-play and overnight learning, not AF/RA collection alone. Separate Castle-only implementation with 396 audited bootstrap samples, four NumPy MLP specialists + learned coordinator, hash-disjoint training groups, frozen weights during battles, selected trajectory and controlled alternative labels, retrain between batches, checkpoint history and resume. Three synthetic tests and archived initial-graph feature calculation passed locally. No native run yet, no strength claim or promotion; active resurrection unsupported, interval labels not causal attribution. [Plan](research/035-castle/CASTLE-SELFPLAY005-plan.md).

## 2026-12-22 — CASTLE A/B SELFPLAY 0.6
User clarifies independent teams A/B, fight/analyze/retrain continuously. Adapt shared-weight 0.5 to separate weights and experience, balanced sides, shorter eight-lane batches, explicit per-team loss/forecast-error and alternative comparison reports; immutable paired checkpoint update. Two local helper tests pass. Server bootstrap and native validation pending; no claim of improvement.

## 2026-12-22 — CASTLE AB006 / AB007
Report SHA dcc15533:47 PASS/3 FAILED,4520 decisions,11 complete roots/44 actions; batch not accepted, no retraining. AB007 adds19 tactical proxies, guided exploration, stronger progress guard, validated round cap-only exclusion and minimum completed orientation coverage. New schema/bootstrap, preserve old artifacts. Three local synthetic tests pass; native validation pending.

## 2026-12-22 — CASTLE AB007 / AB008
Report SHA f09ecf15:64/64 PASS,7921 decisions,16 roots/15 hashes/64 actions,8 completed lanes. A6/B2 baseline wins; no training evidence in report. AB008 Qwen mentor selects concrete legal untested actions for strict replay and measured labels, preserves committed 007 pair and separate state. Local strict menu test pass, integrated server validation pending.

## 2026-12-22 — CASTLE publication009
008 startup confirmed generation6,4301 combined examples, Qwen ready; first batch started, outcomes pending. Add immutable GitHub report after each trained cycle and backfill existing trained entries; measured Qwen vs baseline and prior best, no claims of causal learning benefit. Two local tests pass, preserve 008 state and seed cursor.

## 2026-12-23 — Qwen010 timeout correction
Published192 battles/12960 decisions/1752 examples, generation9; Qwen0/3 accepted. Native log11710 prompt tokens in130.08s, generation8.75tok/s and cancellation after2000+ generated tokens at360s. Compact prompt, 1024 cap, 600s timeout; local payload test passed. Preserve previous checkpoints and publication. Server validation pending.

## 2026-12-23 — CASTLE Qwen011
010 four accepted queries/eight verified actions,6 better than baseline/0 better than prior best; actor/percentage errors observed. 011 adds graph/renderer join, measured historical memory, exact structured action echo and long thinking with STOP cancellation. Preserve weights, feature schema and cursor; two local context tests pass, server integration pending.


## 2026-12-23 — PROGRESS037 and universal trainer decision
- PROGRESS037 holdout: all 576 complete, no caps/mismatches; G0031 B 87/96 wins, enemy98.46%/own73.11%; G0020 A 75/96, enemy96.32%/own84.76%. G31 A worse than G20 A under primary; G31 B primary vs G20 B inconclusive despite more wins and lower own losses. One initial formation only. [Full analysis](research/037-progress/HOLDOUT-RESULT.md). Preserve candidates, no automatic promotion. Research next; independent future test split needed.
- User approved [Universal Trainer Core 0.4.0](research/trainer/UNIVERSAL-TRAINER-ARCHITECTURE.md): native GUI, replaceable scenario and model packages, versioned protocol, no recompilation for compatible packages. Defer implementation until next models to test. No browser trainer; Native039 experimental only. No engine/model code changes in this documentation update.

## 2026-12-25 — R1B.7 and R1C.1 preparation

R1B.7 uploaded report a4d04bfe9e0db3984affe90239935d95019d6f1a6fa6e7ecb3f244e138af2905: 30/30, 15 repeat pairs, 2616 actions, 756 omitted. R1C.1 private native RNG pilot prepared in separate branch, source anchors checked, compile and execution pending. No new training labels. See research/041-human/CHECKPOINT-SEARCH-R1C.md.

R1C.1 first server run (archive e14401f3b1e5d77658c4c20625fa119575f6a4b93bca0840570746544b24c896): 8/8 pretests, 763/763 compile/link, publication symbol gate failed, 0/21 battles. ABI-aware symbol check prepared; no native reseed result yet.

R1C.1 second launch: archive 71c01ac166d9ed2d0ca41f8d3b85960cf69d4276c550083b6c0b17de7ff490f6; ABI symbol confirmed, 6/6 tests, shell syntax regression exit 2 before build, 0/21. Fixed script syntax and actual archived symbol-gate check passed locally; no C++ changes.

R1C.1 native pilot PASS: report 5c0c7dc4e496ff61a7058363a15805429d34db2b63134297b7ac468d3168831b; 21/21, 2069 decisions, 238 omitted, 84.12s, six exact repeat pairs, six unseeded R1A parity checks, 390 preserved biases, 100 actual root damage draws. Winner varies in 2/3 roots. Actual morale/luck/ability draws not covered; seeded prefix-vs-checkpoint parity pending; zero labels. See detailed archive audit in CHECKPOINT-SEARCH-R1C.md.

User decision: no separate morale/luck investigation; RNG stays hidden from policy, tactics evaluated across hidden seeds. Dedicated RNG-mechanic coverage deferred; R1C.1 accepted in demonstrated scope. Next proposed matched seeded backend parity then bounded paired multi-policy tactical evaluation. No code, model or label changes.

TACTIC001 prepared: reuse successful R1C engine, 240 development rollouts + 160–240 seed holdout, two policies, 12 workers requested, automatic experimental ranker fit/exam. Old roots only, no promotion, server validation pending.

TACTIC002 prepared: 40 fresh source battles, 64 unique roots, 2048 paired Gym R2 branches, warm-start G20A/G31B with measured aggregate 10-column targets plus old corpus, 384 fresh full-battle exam trials, 8 parallel Gym workers. No rebuild or promotion; source-derived implementation pending server validation. See TACTIC002.md.

TACTIC002 COMPLETE: 2472/2472 terminal, 64 unique roots, 256 paired aggregated samples, 213604 decisions, 5474.25s. Both full-battle candidates BETTER against G20A/G31B on fresh paired seeds: A +1.51875pp enemy, B +5.9125pp enemy, 9 more wins each /96. Independent compact audit matches. One fixed formation, own-loss CIs cross zero, no promotion. Preserve candidates; see TACTIC002-RESULT.md.

TACTIC002 B R30.2 human trial 1 COMPLETE: 70 final actions, 4 rewinds, human victory own loss36.3258%, enemy100%. All 480 archive payloads verified. Opening AI archangels exposed and eliminated by second activation; observed weak zealot/halberdier retaliation sacrifice followed by concentrated counter-free strikes. Preserve as tactical hypotheses and prioritize timing/exposure and retaliation sequences for TACTIC003, not automatic labels. See TACTIC002-HUMAN-01.md.

TACTIC003 NIGHT prepared: user battle exact compact episodes + targeted 192 roots, up to6144 paired branches, Qwen4 train-only hypotheses/rules, cumulative warmfit and historical-only ablation, 576 independent-seed exam and optional128 full rule trials. 8+4 CPU budget, no rebuild/promotion, new orchestration pending server execution.

TACTIC003 NIGHT COMPLETE: 6848/6848 terminal, 647035 decisions, 192 unique roots, 576 samples, 4h48m. A inconclusive vs TACTIC002 (+2.823pp enemy vs ablation), B WORSE (-10.8875pp enemy/+10.5917pp own vs reference). Qwen 2 successful requests, 10 rules, 0 pass; invalid normalized thresholds and WAIT/melee type mismatch; only 5 round1 roots, one archangel opening where WAIT improves enemy +8.30pp/own -18.775pp (train only). Preserve TACTIC002, no promotion; explicit quota/feature contract and recipe screens before new large runs. See TACTIC003-RESULT.md.

TACTIC003 READONLY: retrospective train-only same-root paired transfer, strict utility gate min>3 on first2 seeds across both continuations selects 8 A/4 B; all12 positive mean utility on second2 seeds, own reductions mean7.25/13.6375pp. Strict coverage lower and aggregate utility lower than mean-positive gate; no learned correction or opening rule. Prepared read-only source baseline forecasts + 384 exam first-divergence diagnostic, pending server run. No new training/battles.

TACTIC003 read-only COMPLETE: all144 train/384 exam pairs, no errors. Greedy measured72 A/60 B, exclude12 B lacking deterministic baseline, reanchor A2300530-t82. Strict same-state transfer still8 A/4 B. B candidate first divergence round1 95/96, melee->melee95; 906->904 48 turn1,888->883 26 turn2 with mean enemy −26.64pp / own +14.25pp for latter. Whole-model comparisons, not single-action causal evidence. Preserve TACTIC002; target matched interventions, inform reviewer. See TACTIC003-READONLY-RESULT.md.

OPENING001 prepared: six exact B opening states from 82 diagnosed first-divergence pairs, 6 capture controls +192–384 paired intervention branches, frozen TACTIC002 B, no new training. Two fresh native R1C snapshot capture probes with shadow action proof and canonical comparison; arbitrary-root cold restore not yet connected. No rebuild or model changes; pending server execution.

OPENING001 first run PARTIAL: 6/6 exact roots, 3 historical full parity, 2/2 new native captures (no Gym hash match), all six actors archangels. 64 seeded jobs failed 053 request identity due missing env. R1 sets seed/turn env, checks plan match and adds 8 actual planned smoke jobs before remainder. No new labels or weights; 384 planned unchanged.

OPENING001 R1 COMPLETE: 384/384 branches, 6 controls, 46161 decisions, 18m45s. WAIT mean enemy/own better or noninferior enemy/less own at4/6 known roots, worse at2/6. O05 attacker archangel WAIT +18.7125pp enemy/−22.1875pp own, wins3→15/16; MOVE wins16/16. O05 904 vs906 +9.075 enemy but higher own losses and fewer wins; not all TACTIC003 degradation caused by first action. All five defender zealot alternatives give larger immediate loss but worse final mean enemy/own. No generalization, training or promotion. Native capture2/2 no Gym match, full arbitrary restore not connected. See OPENING001-RESULT.md.

SNAPSHOT001 prepared at user request: focus on native fresh snapshot portability before tactical training. Five fresh roots across two trajectories, 15 warm +40 cold, isolated root-0 transport per manifest, exact unseeded suffix parity and seeded repeats. No rebuild or weight change. Pending server test; no claim arbitrary restore yet.

SNAPSHOT001 PASS: 5 fresh native roots, 15 full controls, 40 cold suffixes, 4294 decisions, 824 omitted prefix actions, 493.675s. Independent audit 987 payloads, ten exact unseeded suffixes, ten identical seeded repeat pairs, all five actual package inventories, 30 global/768 stream seeds. Preliminary 1.456x warm capture vs cold sum; not matched throughput. SNAPSHOT002 prepared 180 matched ordinary replay/cold trials at4/8/12 plus30 seeded concurrent regression at12, no capture in warm, no training or rebuild. Pending server run. No GUI/Gym compatibility claim.

SNAPSHOT002 PASS: 210/210, 2943 payloads checked, 90 exact unseeded cold/replay suffixes and30 seeded repeat signatures; 24,134 decisions, 2,472 omitted. 12 workers34.864 cold/min vs24.337 replay/min, 1.433x (30.19% less elapsed), 8 workers1.491x. Integrate native branch API now: SNAPSHOT003 10 regression +160 actual cold-only counterfactuals, no played alternative required, fixed package/legality/seed/policy, no training or rebuild. Pending server test; B13 only.

SNAPSHOT003 PASS:10/10 exact archived regression,160/160 new branches,10 new actions without warm alternative,16604 branch decisions,3296 omitted,316.410s overall. Independent audit 2730 payloads,17716 decision/event records,170 seed receipts,120 paired differences. Native B13 snapshot backend approved for scoped research. Native Research R1 prepared: automated12 fresh roots across6 initial trajectories,24 capture/graph controls,384 cold branches, no model changes. New source generation not yet tested on server; still two warm controls per root, no GUI/Gym import or varied-army claim.

Native Research R1 PASS:12/12 fresh snapshots from6 opening trajectories,24 warm controls,384 cold branches,45220 branch decisions,4032 omitted,729.703s total;41.22 branches/min during cold stage. Independent audit 6786 files,12 package inventories,384 action/result/seed joins,288 paired differences. 14/36 alternatives mean Pareto better,6/36 both policies,0/36 every continuation. Native B13 pipeline operational; export 48 native state-action samples/36 paired deltas prepared, no new training or battles. Next independent formation diversity and GUI checkpoint compatibility, no repeated fixed-root tests.

RANGED001 prepared at user's request: equal Castle B13 armies; explicit WAIT–shooter raid–return, shooter focus and defensive cover. 16 paired seeds, 112 full native initial-snapshot battles plus1 prior control regression, separate RAID/HOLD/combined arms on both sides. No model changes, army variations or training. Log actual behavior, ranged superiority and terminal losses, guard-based opponent moves. Pending server test.

RANGED001 R1 before first run: user expanded speed-relative WAIT→late strike→early withdrawal and supporting raider plus slower guard counterattack. Preserve control/RAID/HOLD/RANGED, add TEMPO one dynamic raider and TEAM up to two,176 matched equal-army native initial-snapshot battles plus1 regression, actual sortie audit, conservative reach/support proxies explicitly not guaranteed. Pending server test; no weights or army changes.

RANGED001 R1.1 PASS:176 full battles +1 regression,20695 new decisions,291.944s,3020 manifest payloads audited. RAID and TEAM each32/32 wins; base attack16/16 defense0/16. Attack TEAM own loss -35.11pp, defense RAID -42.68pp, defense TEAM -28.14pp. TEAM defense26 griffin/25 angel sorties,25 rounds both,44 pursuit-intercept choices; attack no second-stack raids. TEMPO defense worse. Preserve policies, no promotion/training. Next focused development snapshot interventions in actual tactical sequence; no army strength changes per user. See RANGED001-RESULT.md.

RANGED002 prepared: fixed equal B13 armies, four fresh deterministic RAID/TEAM/TEMPO source trajectories, up to13 tactical roots, actual native snapshots plus explicit strategy memory, full unseeded suffix parity before seeded branches. Up to416 paired branches, strategy vs frozen continuation, no training or weight changes. Old seeded intermediate snapshot unavailable; missing categories reported. Pending server test.

RANGED002 PASS:13/13 tactical roots,13 exact full unseeded strategy-memory suffixes,416/416 new branches,39925 decisions,8000 omitted,825.911s,8130 payloads audited. 15/39 strategy and17/39 frozen mean Pareto better,8 both;3 all8 pairs (R08 return348,R09 marksman1147,R10 archangel intercept1028). R11 same-target adjacent attack footprint reduces own loss47.00→24.20% and preserves more shooters. R01 waiting beneficial with RAID, immediate attack better with frozen follow-up. No training/promotion, equal armies; next isolate target/position and verify observation-only tactical adjustments in fresh full battles. See RANGED002-RESULT.md.

RANGED003 prepared: eight sealed RANGED002 melee roots, all36 same-target legal footprints verified against uploaded graph edges;144 natural continuations on4 new seeds plus up to288 actual first enemy reply interventions; exact prefix and menu parity before forced reply, original stateful tactics preserved, observe first8 actual legal menus and terminal outcomes. No second-level binary snapshots (replay short suffix from root), no weights or army variation; finite stress not minimax. Pending server test.

RANGED003 first smoke PARTIAL:50/50 archive payloads verified,26 unit tests pass,1 natural PASS,2 reply smoke fail on uncategorized base_opponent forced reason None. Fix explicit enemy_response category, preserve actual opponent memory, add all action-type/side/variant and pursuit regressions; pin successful natural and original two failed response menu/IDs. Experiment unchanged; server rerun pending.

RANGED003 R1 PASS:388/388 (144 natural+244 sampled replies),33600 decisions,7332 omitted,546.745s,6990 files checked;8/28 natural and8/28 sampled-extrema mean Pareto better,3 both. R11 974 natural own31.57%/sampled max36.12% vs baseline53.82%/54.80%;976 natural24.28% but sampled max63.06%. Independent review requested; no Step1 pooled A exam, new training or promotion approved. See RANGED003-RESULT.md and RANGED-REVIEW-REQUEST.md.

RANGED004 PASS:256/256 new full cross-play battles +7/7 reported regression,32028 decisions,422.153s,4481 archive payloads verified. Robust both sides RANGED/TEAM; RAID only defense. TEAM beats RAID32:0, RANGED beats RAID28:4, RANGED beats TEAM22:10. Second TEAM raider only appeared as defender vs BASE. RANGED vs TEAM attacker first marksmen raids and early shooter survival promising; TEAM attack vs RANGED loses shooters despite10 wins. No causal inference or model promotion. Next validate two-sided seeded mid-battle snapshots before spatial interventions. See RANGED004-RESULT.md.

RANGED005 prepared:6 fixed RANGED004 source replays (3 matchups x2 original seeds), exact full trace and two-sided memory reconstruction, up to24 early logical replay roots and48 single-action interventions, real legal menus, no midbattle binary or new reseed claimed. No weights/engine changes; pending server execution.

RANGED005 PASS:6 exact RANGED004 source replays,24/24 logical roots,40/40 alternatives,6808 decisions,111.433s,988 manifest files audited;19 better,15 worse,6 tied on enemy/own,8 loss→win and4 win→loss. TEAM vs RANGED first raid marksmen instead of zealots wins2/2 on both sides (separate interventions); RANGED defender vs RAID same target change loses2/2. RANGED cover→WAIT worsens own loss and loses shooters both seeds. Context-dependent, no universal target/position rule; no fresh seeds or binary midbattle snapshot. Next predeclared fresh-seed factorial of cover/shot/raid, no training or promotion. See RANGED005-RESULT.md.

RANGED006 prepared:18 old trace regressions,384 new full factorial battles (3 contexts x8 fixed masks x16 seeds994101..116), C/S/R observation-only one-time rules, actual eligibility and application logged, exact two-sided memory, complete root legal menus and short outcome windows. Primary TEAM attack triple versus base with predeclared coverage/paired enemy-own/win gate; negative controls retained, all interactions descriptive. No engine/model/training change. Pending server test.

RANGED006 PASS:384/384 fresh +18/18 old exact regressions,61427 new/64317 total decisions,755.715s,13271 manifest files verified. Primary TEAM CSR passes preregistered candidate gate (15/16 vs9, own83.72 vs92.70); exploratory TEAM CR16/16 own57.61 vs69.78 R, lower losses every16; RANGED defense CS16/16 own50.17 vs64.42, R0/16 but SR16/16. S changes natural raid target, adaptive interactions not fixed-target causality. RANGED attack R unavailable64/64, C removal worse, S0/16. TEAM CR earlier raid and archangel survival3 vs0.375 mean R despite same early shooter HP. Preserve findings/negative controls; fresh replication and mechanism isolation before training/promotion. See RANGED006-RESULT.md.

RANGED007 prepared:360 new matched games,8 focal contexts,18 exact R006 regressions. TEAM attack CR and RANGED defense CS replicate at16 fresh seeds in anchors and8 seeds against each other prior opponent; single factors and TEAM CSR controls; no opponent-specific tactical tuning. Automatic20MiB archive splitting. Human-play track: separately named hybrid B+RANGED defense policy after audit, dedicated R30.2 branch-aware Python memory adapter required; no new weight training or promotion. See RANGED007.md.

RANGED007 PASS:360 fresh +18 exact old regressions,53555 new/56226 total decisions,684.219s,12320 manifest files,all36 cells/224 paired contrasts/32 interactions independently recomputed. Both anchor gates pass TEAM CR own57.30 vs92.07 and RANGED defense CS50.21 vs64.53. Transfer context-dependent: TEAM CR worse vs RAID, R unavailable vs TEAM; RANGED CS fails vs TEAM, C alone8/8; BASE C unavailable S alone8/8. No universal promotion. RANGED-H1 human-play prototype added with selectable original/C/CS modes, frozen B, branch-aware memory, defender legal graphs and auto archive; live GUI and tests pending, no new weights.

HUMAN001 RANGED-H1 first live game COMPLETE: human wins,48 human/44 AI actions,92 accepted,565 payload hashes verified, own68.974% enemy100%, no rewinds. First raid step17 no legal attack on protected marksmen; step51 marksmen45→0. Observed retaliation sequences54–59 and76–78 (last griffin sacrifice then champions no counter). Owner requirements: dynamic shooter value/defense release, weak-stack retaliation bait with several coordinated allies, contingent occupancy on death/survival, relative speed and late/early activation. Human active-view graphs absent, reconstruct/verify before labels; no training or production promotion. See HUMAN001-RANGED-H1.md.

HUMAN002 prepared: pinned HUMAN001 source, full exact 92-step dual headless replay gate, reconstruct48 human/44 AI legal graphs, six fixed human roots5/11/15/54/76/78 with native shadow and graph/history proof,13 full replays if pass,6 workers. R30.2→R1C parity untested, fail closed. No cold continuation, training labels or weights changed; pending server run. See HUMAN002.md.

HUMAN002 PASS:13/13 exact human replay battles,1196 decisions,56.505s,703 manifest payloads verified;48 human +44 AI legal menus,7760 rows;44 original defender request bytes/choices exact,179 ACTION/HIT events semantically match with7 representation-only differences. Six portable roots/contract inventories verified,468 legal mappings; cold continuation not yet tested. H054 human griffin targets champions vs greedy archangels; H076 human/greedy same archangel target different footprints, observed sacrifice and spent retaliation; H078 both choose champion followup (4 legal choices). No training labels, no weights changed. Next unseeded cold parity then paired fresh-seed legal interventions and multi-stack continuation study. See HUMAN002-RESULT.md.

HUMAN003 prepared: six exact recorded cold suffix gates, eight fresh root seeds, deduplicated human/greedy/wait/defend/cover/footprint candidates, RANGED defender memory from actual prefix, natural greedy attacker and bounded observed spent-retaliation followup on H054/H076/H078. No future human actions in seeded continuation, no training or promotion. Server test pending.

HUMAN003 PASS:6 exact cold recorded suffixes,328/328 paired seeded branches,20717 new/21036 total decisions,349.760s,5994 manifest payloads verified; all41 cells and96 paired contrasts independently recomputed. H054 human attack then coordinated spent-retaliation followups 8/8 wins own75.18 vs94.96 natural and97.58 greedy; own lower every8, actual two no-counter ally attacks each. Same-target alternative footprint C own90.04. H011 human move6/8 vs0/8 greedy; H005/H015 human choice fails under greedy continuation. H076 sacrifice better than WAIT but ties DEFEND, no necessity or footprint-reuse proof; H078 WAIT lower losses. One trajectory, no training or promotion. Next observation-only plan selection and independent source trajectories. See HUMAN003-RESULT.md.

HUMAN004 / H2.1 prepared: cumulative RANGED + observed-state ordinary-retaliation plan selection and legal followups. No hardcoded target, static disjoint footprint proxy, preserve prior raid/return/shooter/cover. 13 exact regressions,96 fresh human-root branches,180 full B13 battles across BASE/RAID/RANGED/TEAM both sides, predeclared engineering gate; no promotion/training. Source code and roadmap HUMAN004.md. Server test pending.

HUMAN004 source review correction: preserve acting policy memory on actual singleton action, observe actual action using opponent full legal menu (TEAM pursuit memory allowed to differ); archive full raw legal menus/graphs at plan events; read-only root preflight. Added synthetic two-ally, unlimited-retaliation and weak-actor gate test. Pending server test.

HUMAN004 completed engineering PASS, candidate screen FAIL:13 exact regressions,96 local/180 full,29786 new/31153 total decisions,430.097s,9100 payloads verified,973 plan captures. H054 automatic human action1003, local0→8 wins own100→69.43; defense vs BASE4→12 own96.37→47.61; attack vs RANGED own+4.81pp violates gate; attack TEAM shooter retention -7.74pp. Full252 starts,127 with two distinct followups,89/504 assigned actor+endpoint matches. Keep H1; no promotion/training. Independent review requested before overnight study: HUMAN004-RESULT.md and HUMAN004-REVIEW-REQUEST.md.

NIGHT056 prepared following independent review bfa34af: H1 unchanged, SF/S/F/G ablations,27 regressions,2496 fresh A full games, conditional B up to3952, fixed gates and resume/STOP/storage controls; queue ordinal supported by30864 observations/24897 comparable transitions. Teacher T deferred pending exact two-sided plan memory restore. No reviewer follow-up request, no training or promotion. Server test pending. See NIGHT056.md.

NIGHT056 storage revision at owner request: remove run-size cap and 100GiB free floor including inherited S.resources; 10GiB actual free-space reserve only, pilot projection advisory, check before phases and after each completion batch, drain in-flight workers, RAM/STOP unchanged. Existing initial and human-root native snapshot restore unchanged; new midbattle teacher snapshots deferred. No tactical or statistical changes; new server run pending.

NIGHT056 COMPLETE (7fa6d91):27/27 reg,2496/2496 A,3120/3120 B,748620 new decisions,9124.113s,19247 manifest files,5643 result joins,81 sampled trace lanes/10003 decisions,160 metric estimates independently checked. A SF/G eligible, SF selected; B SF own losses lower all8, wins1206→1365/1664, defense BASE92→208, defense RANGED0→24, attack RAID161→180. FAIL acceptance: attack TEAM shooter retention -8.217pp (lower95 -9.549), only1 Holm improvement beyond2pp. Prior attack RANGED regression not reproduced. H1 retained, no training/promotion. B spent. Roadmap c6df4e0; scoreboard fbc53b0 exactly one additive commit on night code, expected2496 imports+332 new games. Next reproducible scoreboard then verified calculators and new midbattle memory snapshot/lessons. See NIGHT056-RESULT.md.

SCOREBOARD stage0 PASS (fbc53b0):2496 reused NIGHT056 A results exactly matched,320 new+12 exact repeats,482.585s,2816 distinct games;1337 archive files,332 result byte hashes/joins,48 table rows/80 paired estimates checked. No full new traces or archive manifest; no engine rerun. B109/H1 366/F381/S401/G405/SF415 descriptive wins/512; H1 retained, SF B exam failed. Reviewer learning roadmap supported with prerequisite verified mechanics + portable midbattle policy/plan-memory parity, actual branch labels and grouped splits. Next proposed FIZMIG057 damage/retaliation validation in unchanged equal B13; no new run or training yet. See SCOREBOARD-RESULT.md.

FIZMIG057 prepared: ordinary melee effective HP bounds from FizMiG p514 (current A/D, integer floor, lethal clipping); preliminary26/26 isolated human hits in bounds, development only. Seven exact NIGHT056 regressions and28 fresh full games, >=200 distinct observed positions and zero mismatches scoped gate. Native HIT has no raw damage; use adjacent observations only when isolated direct hit, preserve exclusions and mismatches. No weights/tactics changed; server test pending. See FIZMIG057.md.

FIZMIG057 complete, calculator screen FAIL: 7+28 battles,4535 decisions,70.610s,707 manifest payloads checked; fresh704/726 hits in bounds,22 errors; reg172/176. All26 errors one HP below rational bounds for archangel vs griffin A-D21 qty2/4. Binary64 then truncate hypothesis matches all902 known hits (not source proof/new validation). FIZMIG057.1 prepared: 35 exact regressions+28 fresh, separate archive, zero mismatch and coverage gates including both rounding cases. No weights/policy edits. See FIZMIG057-RESULT.md.

SF-TEAM-DIAG001 prepared after reviewer feedback: A SF shooter retention29.99→21.94%,24/64 worse,40 tied,0 better; all64 wins. S/F near H1, G smaller drop. Read-only 320 existing traces across H1/SF/S/F/G, first divergence, observed subsequent shooter losses, actual plan overrides, full evidence archive. Sample998101 tested (tie, first SF difference step105); 24 harmed raw pairs require server. No new fights, no patch/promotion; FIZMIG057.1 remains separate, distinguish coverage from numerical mismatch. See SF-TEAM-DIAG001.md.

FIZMIG057.1 PASS:35 exact reg +28 fresh,8066 decisions,107.467s,1268 payloads checked,902/902 known and698/698 fresh isolated melee hits,686 distinct fresh positions, both rounding cases9/10; scoped binary64 endpoints accepted empirically, no universal formula proof. SF-TEAM-DIAG001 COMPLETE:320 traces/52179 decisions,2242 payloads checked,256 comparisons. All24 harmed SF pairs first SF/S divergence own champion redirects same endpoint from faster enemy griffin to crusader; S retains H1 shooter count all24, SF first extra shooter harm12 crusader/12 griffin. Same-endpoint faster-threat veto retrospective24/24 harmed and11/40 ties. SF-GUARD002 prepared15 exact regressions+736 fresh full games, no promotion/training, server pending. Next FIZMIG058 counter/double strike mechanics. See separate result/plan docs.

SF-GUARD002 prospective gate amendment following review: retain original SF recovery and all8 nonregression checks, additionally require attack TEAM safe-vs-H1 shooter retention one-sided paired bootstrap lower95 >= -5pp. Record individual check statuses and actual bound. Same policy, 15 regressions+736 fresh games, same seeds; no champion promotion. Added boundary test, server pending. No new reviewer assignment.

SF-GUARD002 development PASS, both runs identical751 signatures (not independent):15 reg+736 fresh,96979 fresh decisions,1217s each. 9518 payload hashes,1502 job joins,262 sampled trace lanes/40696 decisions,192 paired metric estimates checked. Attack TEAM SF21.44→SAFE29.71% shooter retention (+8.276pp,lower95+5.375), exactly H1 in all32;13 better vs SF,19 tied. All4 gates pass. Defense BASE32/32 retained vs H1 17; defense TEAM19→18 wins, weak defense RANGED5/32. H1 champion unchanged, SAFE frozen research candidate; no automatic exam/promotion, continue FIZMIG058. See SF-GUARD002-RESULT.md.

After reviewer feedback: keep old champion gate, no costly exam or promotion yet. FIZMIG058 prototype retrospective all63 F057.1 lanes:1687/1687 ordinary melee/counter/second-hit HP envelopes (D484 DC843 DD151 DCD209), conservative intervals; 7 reg+28 fresh confirmation prepared, separate accuracy/coverage. RANGED-DEF-DIAG003 prepared read-only96 existing defender traces,64 comparisons, opening HP and shooter/angel timeline, no tactics changed; sample1000301 suggests initiative disadvantage, not established cause. See FIZMIG058-PLAN.md. Server execution pending.

FIZMIG058 PASS:7 reg+28 fresh,4565 decisions,72.432s,743 payloads verified,950 sequence checks (760 fresh,751 distinct) and918 isolated damage checks independently recomputed, zero mismatches; scoped conservative envelopes accepted, no model changes. FIZMIG059 prepared: retrospective4565 observed queue contracts and2493 nonattack transitions match refined WAIT boundary/new-round logic; naive next Queue failed18. 7 reg+28 fresh, separate accuracy/coverage and ambiguous WAIT ties, no attack next-actor certainty. RANGED-DEF-DIAG003 pending. See FIZMIG058-RESULT.md and FIZMIG059.md.

Review follow-up before launch: F059 unchanged. RANGED-DEF-DIAG003 summary corrected to wins/losses and own-loss delta cohorts, per-round HP denominators, first divergence distributions; status corrected, synthetic tests added. Next F058 unconditional envelope sharpness measurement and F060 reachability, first consumer SAFE threat arbitration with unsupported-state fallback; no strength claim or champion exam yet. Server pending.

FIZMIG059 PASS:7+28 games,4674 decisions,2589 checked queue transitions incl2096 fresh,zero mismatch,778 payloads verified. F058 sharpness on785 fresh: unconditional median width actor0HP/target6HP (0/1.94%), p90 relative11.96/21.03%, both exact208, sequence ambiguous17. RANGED-DEF-DIAG003 complete96 traces/14704 decisions,674 payloads,64 pairs: five wins same first coordinated angel attack as26 losses; early shooter attrition near-identical, no proven opening fix. F060 prototype92/92 HUMAN002 MOVE and MELEE endpoint sets; prepare7+28 fresh static BFS/flying footprint checks, first consumer SAFE threat arbitration after scoped verification. See result/plan files; no weights or champion gate changes.

FIZMIG060 PASS:7 reg+28 fresh,4714 decisions,74.376s,813 manifest files and supplied split SHA verified. Independently recomputed all4714 static reach sets, fresh3742/3742,3533 distinct,281243 MOVE/24094 MELEE,0 extra/missing. SAFE-MECHANICS001 prepared: extra same-footprint veto beyond unchanged SAFE using observed queue, projected static paths, scoped sequence survival/quantity reduction and damage upper-bound reduction; unsupported cases abstain. 23 exact old reg+736 fresh games, direct SAFE control, exploratory benefit/nonregression screen, no champion exam or weights. Server pending. See FIZMIG060-RESULT.md and SAFE-MECHANICS001.md.

SAFE-MECHANICS001 prelaunch amendment: per-lane/side and per-context first-return reason counts with sum/veto consistency, separate NO_TRIGGER/INSUFFICIENT_COVERAGE/COVERED_EXPLORATORY. Minimum8/32 changed paired seeds in a context for exploratory benefit (engineering choice, not statistical power); preserve original guard and nonregression, seeds and schedule. Sparse vetoes not evidence mechanics useless. Next principal stage SNAPSHOT061 exact unmodified midbattle suffix parity with both policy/plan memories and history, then counterfactual lessons. Server tests pending.

SAFE-MECHANICS001 COMPLETE, NO_TRIGGER:23 reg+736 fresh,98147 fresh decisions,1227.084s;7303 payloads checked,243 detailed lanes32587 decisions,96 paired estimates.200 extra assessments119 games,197 different footprint/3 target already acted,0 new veto; all256 SAFE/MECH paired decision/native digests and metrics identical. No treatment exposure; keep SAFE, no repeated run/promotion. SNAPSHOT061 prepared:6 unseeded source trajectories,12 midbattle roots (early shot/active plan/no plan, both sides), native capture+graph histories+unseeded cold parity of autonomous full suffix, both sides' tactic/plan memories sealed. 42 planned worker runs, no alternatives/training yet. Server pending. See SAFE-MECHANICS001-RESULT.md and SNAPSHOT061.md.

SNAPSHOT061 PASS:6 discovery,12 captures+12 graph+12 cold,6130 decisions incl1465 exact autonomous suffix,401 omitted prefix,118.141s,941 payloads verified, all12 package and policy memory seals, unseeded RNG/native/terminal parity. Render-only Last action blank on restore, remaining bytes same; no GUI portability claim. LESSON062A prepared:4 existing early shots+2 new SAFE defense vs RANGED step8/10 roots with exact parity, all legal shot targets x8 new paired seeds,12 repeats. Actual shooter/observer memory reconciliation, fixed continuation, terminal separate losses/win, no training labels or weights. Server pending.

LESSON062A COMPLETE:336 unique+12 repeats,49656 decisions,721.773s;6494 manifest payloads,6 package seals,348 trace joins and12 repeat signatures,36 paired summaries checked. Defense-shot-10 marksman->marksman vs zealot yields1/8->8/8 wins, own -35.374pp, enemy+19.239pp, all8 Pareto better; one root exploratory only. MIDBRANCH001 COMPLETE reviewer branch:2 controls78 alternatives,12106 decisions,159.862s,405 manifest payloads checked, two hindsight winners MOVE angel step18 and DEFEND zealot step8; native raw absent. Published SNAPSHOT061-INTEGRATION.md handoff: reuse sealed roots, seed=0 original RNG parity, actual two-sided memory, seeded-prefix capture adapter not yet proven, general WAIT/DEFEND/MOVE intervention requires validation. No reviewer branch edits or promotion. See LESSON062A-MIDBRANCH001-RESULT.md.

LESSON062B prepared fresh32 initial seeds1000901..1000932 RANGED attack SAFE defend,2 old exact regressions, first round first shots both defender shooters, all legal alternate same-footprint targets (up to384 alternatives), up to4 repeat checks. Proven initial-root replay with exact prefix; seeded midbattle capture not available in current W.warm (private R1C reseed only inside cold suffix). Deliberate one continuation per source seed instead of8 per root; no labels/promotion, new server run pending. SNAPSHOT061B separate generic action parity and native seeded capture work.

SNAPSHOT061B prepared: six existing sealed LESSON062A shooter roots,6 exact known seed baseline controls then legal WAIT/DEFEND/MOVE lowest ID vs original shot,2 fresh paired seeds each,12 repeat checks, max66 launches. Protected shooter memory reconciliation, both sides, no prefix execution, report coverage per kind. Actual seeded SOURCE snapshot capture remains separate native adapter research; no C++ change yet. New tests/server pending.

LESSON062B COMPLETE 422 runs66872 decisions,7809 manifest files checked,384 paired alternatives. Defense first marksman shot marksman vs zealot 2/32->32/32 wins, own99.751->68.554% (-31.198pp), enemy78.722->100%, all32 Pareto better. Zealot same switch0/32; not universal. SNAPSHOT061B COMPLETE66 runs9243 decisions,1303 payloads checked,6 old baseline parity,48 new+12 repeats; WAIT/DEFEND/MOVE all covered on protected shooter roots only. SAFE-SHOT001 prepared autonomous defender first-round marksman priority no opponent/seed/step hardcode,4 source reg+256 fresh all4 defender contexts+4 repeats, prospective anchor improvement/point nonregression checks, no training or promotion. Seeded-source capture/general fast-unit action substitution still open. See result and plan docs.

SAFE-SHOT001 COMPLETE but development FAIL:4 reg+256 fresh+4 repeat,33002 decisions,447.139s,5746 payloads checked. Defense RANGED5->32 wins, own -28.721pp; TEAM14->30, own -19.812pp; BASE32/32 but own +4.230pp violates +2 gate; RAID -0.837pp. Prior enemy marksman shot targets own archangel in all64 BASE/RAID, own zealot in all64 RANGED/TEAM. SAFE-SHOT002 prepared conditional observed counterfire, no opponent input,16 old reg+256 fresh+4 repeats, unchanged gates. Predicate confounded with opponent in B13, needs fresh validation; no promotion/weights. See result and plan docs.

SAFE-SHOT002 development PASS:16 reg+256 fresh+4 repeats,35142 decisions,462.249s,6214 payloads checked. Defense RANGED4->32 wins own -31.357pp, TEAM20->29 own -13.568pp; BASE/RAID exact unchanged all64 pairs. TEAM shooter -4.714pp, lower95 -8.917, exploratory only. Freeze defense candidate, H1 champion, no weights. LESSON062C1 prepared four sealed round2 archangel return roots09..12;4 unseeded suffix controls, 8 fresh matched seeds each legal original/WAIT/DEFEND/other retreat/attack up to160 branches+8 repeats. Existing explicit return memory protocol, actual next activation evidence, no active-plan root, no claims full double-turn or training. Server pending.

LESSON062C1 COMPLETE:4 unseeded controls+160 unique+8 repeats,23531 total decisions,294.965s,3163 manifest payloads checked. Return preserves1250 HP until next activation all32, repeat attack trades250 enemy/200 own in every root but terminal differs: root10 own -24.873pp all8 better, root11 4->8 wins own -14.287pp, root09 4->0 wins. No unconditional attack/retreat rule. LESSON062C2 prepared six unseeded first-round roots (two WAIT, four late raids), new capture/graph/cold parity then eight fresh paired seeds, legal action alternatives, actual raid-to-next-activation metrics; no weights or promotion. Server pending.

LESSON062C2 COMPLETE:6 new sealed roots+264 unique+12 repeats,38647 seeded decisions,547.525s;5401 payloads,6 package seals,216 paired deltas and all cycle observations checked. All48 baseline raid->round2 MOVE with zero slower enemy actions; immediate attack harmful vs BASE but beneficial vs RANGED in one early root. Late zealot->marksman three roots wins3->8/8->8/0->8, own -29.265/-31.889/-40.806pp; no universal timing rule. SAFE-RAID001 prepared narrow observed late raid target preference,8 old control reg+512 fresh both roles+8 repeats, separate SAFE comparison (SHOT002 not combined), no champion exam/weights. Server pending.

User-directed pivot to EXPERIENCE001 persistent play/branch/learn/evaluate loop. Reuse SAFE+SHOT002, verified protected shooter and archangel intervention memory, accumulate SQLite receipts and matched examples, small learned pairwise multioutput MLP, grouped validation, fresh paired research-incumbent admission, automatic next generation; H1/deployed weights unchanged. 8 anchor reg+64 source games up to384 alternatives+8 repeat and256 fresh eval per generation; initial seeded replay not portable capture. New code pending server native validation; no claim learned policy exists before run. See EXPERIENCE001.md.

2026-12-27 — User feedback: research drift, no working demonstrated learning cycle despite accumulated evidence. Return to original README/PROMPT objective: maximize expected enemy army damage (AI Value), minimize own losses at comparable damage; wins are a separately measured metric. EXPERIENCE001 at 9c2976e is a prepared, unvalidated prototype, not an accepted solution. Its arbitrary 2*win+own preservation+0.5*enemy damage objective was not agreed, prior examples are not imported, and learned decisions are restricted to shooters/archangels. Do not start unlimited training or another isolated tactic campaign as the next step. First reconcile existing experience schema and evidence, preserve both positive and negative outcomes, implement and validate one complete native generation with the original objective, show that the learned decisions are used and retained for the next generation, then verify native GUI use. Keep H1 and original weights. This entry corrects priorities, not code or results.
