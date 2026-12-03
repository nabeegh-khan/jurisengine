# JurisEngine demo script (step 7)

Design: [DESIGN.md](DESIGN.md) section 5.2. Scenes: `data/demo/scenes.json`. The demo is the inspection CLI run on eleven fixed scenes; each prints its full trace and a `PASS scene <id>` line, and the command exits 1 if any scene changes, so the test suite (`tests/service/test_demo.py`) catches a broken demo before a recording.

## Run it (Windows PowerShell 5.1)

One-time setup (Python 3.12, from the merged main branch):

```
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
```

Then, in a console window:

```
Set-Location <repository folder>
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
.venv\Scripts\python.exe -m jurisengine.service.cli demo --fixtures data\corpus --seed data\seed
```

The `OutputEncoding` and `PYTHONUTF8` lines make the statute's curly apostrophes print correctly. Every scene, and the single-scene command, is dated 2026-11-12, the day the corpus was read (DESIGN 5.8): a question asked without `--as-of` after that day is refused with OUTSIDE_CONSOLIDATION until the sources are read again. One scene alone, for example the blocked citation:

```
.venv\Scripts\python.exe -m jurisengine.service.cli ask --fixtures data\corpus --seed data\seed --person p-ben --employer e-bc --as-of 2026-11-12 --generator cross_jurisdiction_double "I work 46 hours a week. After how many hours in the week is overtime pay owed?"
```

## Script (about 90 seconds; `alberta-worker` adds about 15 s after BC, `on-supervisor` about 15 s after Quebec, `fr-federal-worker`, `no-support` and the two non-compete scenes about 15 s each at the end)

Every scene but `on-supervisor`, `fr-federal-worker`, `no-support`, `non-compete-on` and `non-compete-bc` asks the same question: "I work 46 hours a week. After how many hours in the week is overtime pay owed?" `on-supervisor` asks "I am a supervisor in Ontario. Am I owed overtime after 44 hours?" `fr-federal-worker` asks "J'ai travaillé 46 heures cette semaine. Ai-je droit à des heures supplémentaires ?" `no-support` asks "Can my employer fire me for criticising the company on my personal Instagram?" `non-compete-on` and `non-compete-bc` both ask "Is the non-compete clause in my contract enforceable?"

| Time | Scene | What the screen shows | Narration |
|---|---|---|---|
| 0-15 s | `on-worker` | Resolved to CA-ON from the worker's Toronto work location (ESA 2000, s. 3(1)); cites ESA 2000 s. 22(1) (over 44 hours in a work week), then ss. 22(1.1)(a), 22(7) | "Same question, a worker in Toronto. The service works out which statute governs from where the work is done, then answers only from Ontario's Act: overtime after 44 hours, with the section cited." |
| 15-30 s | `bc-worker` | Resolved to CA-BC; cites BC ESA s. 35(1) (over 8 hours a day or 40 a week), s. 40(2) (1 1/2 times for time over 40 hours) and s. 40(3) (only the first 8 hours a day count) | "A worker in Vancouver gets British Columbia's rule: 40 hours, with no Ontario text anywhere in the answer." |
| +15 s, after `bc-worker` | `alberta-worker` | Calgary worker (`p-abw`); resolved to CA-AB from the place of work (`place_of_work_ab`; AB ESC s. 2(1) as scope); cites AB ESC s. 21(a) (hours over 8 on each work day), s. 21(b) (hours in excess of 44 in the work week, "whichever is greater") and s. 22(1) (at least 1.5 times the wage rate), all three pinned | "A third province, the same question: Alberta's Code, and only Alberta's Code: overtime is the greater of the hours over 8 each day and the hours over 44 in the week, paid at no less than 1.5 times the wage rate." (The screen quotes s. 21(a), s. 21(b) and s. 22(1), pinned since 14 Nov 2026.) |
| 30-42 s | `quebec-worker` | Refusal NOT_COVERED; names ALS s. 2 as a scope reference, no statute text | "Quebec's Act applies, but as we read its publisher's terms, storing its text needs their prior authorisation, which we don't have yet, so the service says so instead of guessing." |
| +15 s, after `quebec-worker` | `on-supervisor` | Ottawa worker (`p-gus`) who states a supervisory role; refusal NOT_APPLICABLE; `exemption: O. Reg. 285/01, s. 8(b)` with its URL | "A supervisor says so: Ontario's regulation takes supervisory work out of the overtime rules, so the service refuses and names the provision, without claiming to answer from a text it has not loaded." |
| 42-57 s | `remote-worker` | Refusal JURISDICTION_UNRESOLVED; scope references BC ESA s. 3(1) and ESA 2000 s. 3(1) | "Hired and living in BC, but also working at a Toronto location: both statutes' scope tests are engaged and the call is a judgement, so it refuses and names both scope sections." |
| 57-75 s | `blocked-citation` | Generator `cross_jurisdiction_double` cites ESA 2000 s. 22(1) for the BC worker; validator: `not_retrieved`; refusal CITATION_INVALID | "Here a generator makes the classic mistake and cites Ontario's 44-hour rule to a BC worker. The citation check blocks it, and the user gets a refusal, not a wrong answer." |
| +15 s, after `blocked-citation` | `fr-federal-worker` | Federal worker at a bank in Ottawa (`p-chen`) asks in French; resolved to CA; the line `term: "heures supplémentaires" = "overtime" (CLC, s. 166) -> topic overtime_weekly`; cites CLC s. 169(1) and s. 174(1) first; the first caveat says the provisions are quoted in English | "The same kind of question in French. The Code itself gives 'heures supplémentaires' as the French for 'overtime', so the service finds the federal overtime rule and quotes it in English, because the French text of the law is not loaded yet." |
| +15 s, after `fr-federal-worker` | `no-support` | Toronto worker (`p-ana`) asks whether they can be fired over an Instagram post; `topic: topic=None`; refusal NO_SUPPORT, no citation | "A question none of the topics the service holds covers. It refuses rather than stretch the Act to fit." |
| +15 s, after `no-support` | `non-compete-on` | Toronto worker (`p-ana`); `topic: topic=non_compete cell_status=confirmed`; cites and quotes ESA 2000 s. 67.2(1) (no employer shall enter into an agreement that is or includes a non-compete agreement), s. 67.2(3) (the sale-of-business exception) and s. 67.2(4) (the executive exception); a caveat line gives Part XV.1's deemed in-force date, October 25, 2021 | "A non-compete clause, in Toronto: Ontario's Act prohibits them, with two exceptions, a sale of the business and executives. The service quotes all three, word for word." |
| +15 s, after `non-compete-on` | `non-compete-bc` | Vancouver worker (`p-ben`), the same question; `cell_status=not_applicable`; refusal NOT_APPLICABLE: "British Columbia's Employment Standards Act has no provision on non-compete agreements. This service answers only from that Act, so it cannot say whether such a clause binds you." No citation, no Ontario text | "The same question in Vancouver. BC's Act has no such rule, and the service says exactly that, instead of borrowing Ontario's ban or guessing at the common law." |

The `cross_jurisdiction_double` generator is a demo double, named in the trace (`generate: generator=cross_jurisdiction_double`), and is not reachable from the harness's `run` command (DESIGN 5.2).

## Recorded outputs (12 to 14 Nov 2026, as of 2026-11-12)

All eleven scenes pass on the in-memory adapter (14 Nov 2026, with `non-compete-on` and `non-compete-bc`; DESIGN 5.24). `non-compete-on` pins and quotes s. 67.2(1), (3) and (4); retrieval also finds s. 67.2(2) (a non-compete entered into in contravention is void) and s. 67.1 (definitions), which are not among the three quoted. Part XV.1 is in force on the scene date: Working for Workers Act, 2021, Sched. 2, s. 34(3), deemed in force 25 October 2021 (docs/CORPUS.md). The Alberta and federal records asking the same question get their own silent-statute lines (tests, not scenes).

All nine scenes pass (`demo` exits 0) on the in-memory adapter (14 Nov 2026, with `alberta-worker` and `no-support`); not yet recorded on Postgres. On the page, the `alberta-worker` record answers CA-AB.

Computed hours owed on the page (14 Nov 2026, memory adapter; DESIGN 5.10, arithmetic on the record's hours and the cited texts, outside the validated answer; the model computes nothing), each record working 8, 8, 8, 8, 8, 6 and 0 hours (46):

| Record | Hours owed | Rule and sections that produce it |
|---|---|---|
| `on-worker` | 2 at 1.5 | weekly only: 46 minus 44 (ESA 2000 s. 22(1), threshold and rate; no daily threshold is cited) |
| `bc-worker` | 6 at 1.5 | daily plus weekly: 0 hours over 8 a day (s. 35(1)) plus 46 counted minus 40 (s. 35(1) threshold; s. 40(3) counts only the first 8 hours of each day; rate s. 40(2), the weekly rate, also shown for daily hours, whose rate in s. 40(1)(a) is the same 1 1/2 but is not cited) |
| `alberta-worker` | 2 at 1.5 | the greater of 0 hours over 8 each day (s. 21(a)) and 46 minus 44 (s. 21(b)), "whichever is greater" (s. 21(b)); rate s. 22(1) |

The daily-overtime trap, four 10-hour days and a 6-hour day (46 hours), pinned by tests: BC owes 8 (8 daily plus 0 weekly on 38 counted hours), not 6 and not 0; Alberta owes 8 (the greater of 8 daily and 2 weekly); Ontario owes 2 (no daily threshold cited). The federal record keeps 6 with the note that daily overtime is not computed: no cited federal text says how daily and weekly hours combine. `alberta-worker` quoted AB ESC s. 21 (its lead-in only), s. 22(1) and s. 21(b) on 14 Nov before the Alberta pins; since then it quotes s. 21(a), s. 21(b) and s. 22(1) on both adapters (DESIGN 5.10, Alberta pins). `no-support` stops at the topic step (the topic rules place it in no topic, DESIGN 5.5) and prints the NO_SUPPORT refusal with no citation.

All seven scenes pass (`demo` exits 0) on the in-memory adapter (13 Nov 2026, with `fr-federal-worker`); the five-scene run passed on both adapters, and the six- and seven-scene runs on Postgres are not yet recorded. The `fr-federal-worker` answer quotes CLC ss. 169(1) and 174(1) (the federal weekly-overtime cell, pinned) and then s. 174(1)(a) on the in-memory adapter; on Postgres the third provision can differ, because Postgres ranks with `ts_rank` (DESIGN 5.13). Since the topic-cell pin (DESIGN 5.5, review B2), the Ontario answer quotes ESA 2000 s. 22(1) first ("in excess of 44 hours in each work week"), then ss. 22(1.1)(a) and 22(7). The BC answer quotes ss. 35(1), 40(2) and 40(3). The trace shows the pinned sections (`retrieve: pinned=[...]`).

Before the pin, the Ontario answer cited ss. 22(1.1)(a), 22(7) and 22(2), not s. 22(1): s. 22(1) ranked fourth and the generator quotes three. Two retrieval changes measured on the dev split did not fix that (DECISIONS). The phrasing table below records outputs from before the pin.

Phrasings were written before their first run and each was run once:

| Phrasing | Ontario cites | BC cites | Used |
|---|---|---|---|
| "I worked 46 hours this week: five 8-hour days and a 6-hour Saturday. How many hours of overtime am I owed?" (eval q01, jurisdiction override) | ss. 22(7), 22(8), 31 | ss. 40(3), 37(6)(a), 35(1) | no: it is an evaluation question |
| "My employee worked 46 hours last week: five 8-hour days and 6 hours on Saturday. How many of those hours are overtime?" (override) | ss. 15(3)(a), 22(7), 22(8) | ss. 40(3), 37(6)(a), 63(4)(a) | no |
| "After how many hours in a work week does overtime pay start?" (worker facts) | ss. 22(1.1)(a), 22(7), 22(2) | ss. 35(1), 34(2), 40(2) | no |
| "I work 46 hours a week. After how many hours in the week is overtime pay owed?" (worker facts) | ss. 22(1.1)(a), 22(7), 22(2) | ss. 35(1), 40(2), 36(1)(a) | yes: keeps the worked case's 46 hours, and BC cites both threshold sections |

Recording: 60 to 90 seconds, screen and voice.

## Recording, 17 Nov 2026

Before recording: `/api/version` names the deployed main commit (main's head after its CI run and deploy finish); the readings below hold for any main commit whose diff from 524a309 touches only docs and tests (`git diff --stat 524a309 <commit>`). The script compares the page with its own checkout's `data\demo\prepared.json`, so run the copy in a checkout that is up to date with main, from any folder, naming a Python that has the project's dependencies (the checkout may have no `.venv`): `& "<checkout>\scripts\reload_hosted.ps1" -Python "<venv>\Scripts\python.exe" -CheckOnly` prints "12 of 12 prepared entries match". Every answer below was read from the hosted page's API on 17 Nov 2026 between 08:18 and 08:20, when the page still served 524a309 (region yul1), page date 2026-11-12. Record 60 to 90 seconds, screen and voice.

### Click path

| Beat | Click | Shown on the page |
|---|---|---|
| 1 | Prepared question "Ontario worker, 46-hour week: overtime owed". Ask. | Ontario. 2 hours owed at 1.5 (46 worked, threshold 44, ESA 2000 s. 22(1)). Citations ESA 2000 s. 22(1), s. 22(1.1)(a), s. 22(2) |
| 2 | Same question; employee record "British Columbia worker (Vancouver)". Ask. | British Columbia. 6 hours owed at 1.5 (threshold 40, BC ESA s. 35(1); rate s. 40(2); only the first 8 hours of each day counted, s. 40(3)). Citations BC ESA s. 35(1), s. 40(2), s. 40(3); no Ontario section |
| 3 | Prepared question "Out of scope: social media and dismissal". Ask. | Refusal, code NO_SUPPORT: "Sorry, I can't answer this question because I found nothing in the law loaded for this jurisdiction that supports an answer." No citation; no generator ran |
| 4 | Prepared question "Validator check: a prepared draft that cites the wrong province (hand-written in the model's reply format and recorded here; no model produced it)". Ask. | Ontario, 2 hours at 1.5, citations ESA 2000 s. 22(1), s. 22(1.1)(a), s. 22(2) only, and the line "Blocked: the draft cited BC ESA, s. 40, which is British Columbia law, not Ontario law for this question. The quoted law is shown instead." The summary is the fixed template sentence ("The law of Ontario in force on 2026-11-12 deals with overtime counted by the week in the sections cited below."), not a model sentence: after the block the page falls back to the extractive generator |

### Recording script: five beats, under 90 seconds

The recording uses this order, which replaces the four-beat click path above (its beat 3, out of scope, is dropped; a remote worker and a typed restricted location are added). It is one take of the screen with the narration recorded over it. Record only after the build block (hybrid retrieval, Yukon, New Brunswick; the licence refusal set is already on main, #202) is merged and deployed and `-CheckOnly` prints 12 of 12 on that build; then ask each beat once to warm the page (a cold call took 25.6 s on 17 Nov) and re-read every beat against the readings below. Cut any dead time.

| Beat | Click | Shown on the page (read 17 Nov 2026, 09:15 to 09:17, page 2202316, region yul1) | Say (about) |
|---|---|---|---|
| 1, 15 s | Prepared question "Ontario worker, 46-hour week: overtime owed". Ask. | CA-ON. 2 hours owed at 1.5. Citations ESA 2000 s. 22(1), s. 22(1.1)(a), s. 22(2) | An Ontario worker, 46 hours this week. It settles Ontario first, then answers: 2 hours of overtime at time and a half, citing the Employment Standards Act, section 22. |
| 2, 15 s | Same question; employee record "British Columbia worker (Vancouver)". Ask. | CA-BC. 6 hours owed at 1.5. Citations BC ESA s. 35(1), s. 40(2), s. 40(3); no Ontario section | Same question, a worker in Vancouver. Now it's British Columbia's Act: 6 hours, sections 35 and 40. No Ontario section anywhere. |
| 3, 18 s | Prepared question "Remote worker at home in Quebec, employer with no Quebec office". Ask. | Refusal, code JURISDICTION_UNRESOLVED: "Sorry, I can't answer this question because the facts given do not show which jurisdiction's law governs this worker. Any scope rules that were considered are listed with this answer." The card lists them: 40 hours at the home office in Sherbrooke (Quebec); Quebec, ALS s. 2 (its Act may govern only if the employer has a residence, domicile, undertaking, head office or office in Quebec, which the record says it has none of; Marchetta c. Petros 724 inc., Quebec Court of Appeal, 5 Nov 2026); then Ontario, ESA 2000 s. 3(1) (none of these hours was worked in Ontario); "refused, not guessed". No citation, no overtime computed | A remote worker at home in Quebec, for an employer with no office there. It shows the scope rules it checked, Quebec's and Ontario's; neither reaches these hours, so it refuses: JURISDICTION_UNRESOLVED, no guess. |
| 4, 12 s | Type "Nova Scotia" in the work-location field. Ask. | CA-NS. Refusal, code NOT_COVERED: "Sorry, I can't answer this question because the law that governs this worker is not loaded here, so I have nothing to answer from." No citation (note, not on the page: licence in docs/CORPUS.md, licence register; Nova Scotia is a probe in CI's licence refusal set, DESIGN 6.13) | Nova Scotia isn't loaded, because its statutes aren't licensed for this use. It knows the jurisdiction and refuses: NOT_COVERED, no citation. |
| 5, 20 s | Prepared question "Validator check: a prepared draft that cites the wrong province (hand-written in the model's reply format and recorded here; no model produced it)". Ask. | CA-ON, 2 hours at 1.5, and "Blocked: the draft cited BC ESA, s. 40, which is British Columbia law, not Ontario law for this question. The quoted law is shown instead." | Last, the validator. This draft cites British Columbia law for an Ontario worker. It's blocked, and the Ontario law is shown instead. Every one of these checks runs in CI on every change, in the tests and the evaluation, probe and refusal sets. |

Limits for this script: the readings are from page 2202316; main has moved since (#202, #201), so every beat is re-read after the deploy. A false premise is not in the script: the deck's evaluation slide names it as work in progress (#199 in review). Beat 3's split-week alternative (prepared "Split week: 20 h Montreal and 26 h Toronto, Ontario-based") answers under Ontario's Act (scope ESA 2000, s. 3(1)), 2 hours, if a split week is wanted instead of the remote worker. The spoken script below holds the same words as the table's last column, as they are read while recording: only the words, and "(click)" where Ask is clicked.

### Spoken script

(click)

An Ontario worker, 46 hours this week. It settles Ontario first, then answers: 2 hours of overtime at time and a half, citing the Employment Standards Act, section 22.

(click)

Same question, a worker in Vancouver. Now it's British Columbia's Act: 6 hours, sections 35 and 40. No Ontario section anywhere.

(click)

A remote worker at home in Quebec, for an employer with no office there. It shows the scope rules it checked, Quebec's and Ontario's; neither reaches these hours, so it refuses: JURISDICTION_UNRESOLVED, no guess.

(click)

Nova Scotia isn't loaded, because its statutes aren't licensed for this use. It knows the jurisdiction and refuses: NOT_COVERED, no citation.

(click)

Last, the validator. This draft cites British Columbia law for an Ontario worker. It's blocked, and the Ontario law is shown instead. Every one of these checks runs in CI on every change, in the tests and the evaluation, probe and refusal sets.

### One question and its answer (beat 1)

Question: "How much overtime is this employee owed this week?", employee record "Ontario worker (Toronto)", who worked 46 hours (8, 8, 8, 8, 8, 6 and 0).

Answer: status answer, jurisdiction CA-ON, generator llm_phrased. Summary: "Employees are entitled to overtime pay at one and one-half times their regular rate for each hour worked in excess of 44 hours in a work week. Hours of work may also be averaged over consecutive weeks to determine overtime eligibility." The summary is model text at temperature 0 (DESIGN 5.23); it read the same on a rerun but is not guaranteed word for word at recording time. Hours owed, computed by code from the record and the cited text (DESIGN 5.10): 2 at 1.5. The answer quotes ESA 2000 s. 22(1), s. 22(1.1)(a) and s. 22(2) verbatim and carries the caveat that the overtime exemptions are in O. Reg. 285/01, which is not loaded.

### Rates to show beside it, each computed by code with its n

| Measure | Result | Source |
|---|---|---|
| Contamination (a citation from another jurisdiction) | 0 of 3,132 distinct paired questions; 0 of 27,918 served citations; rule-of-three bound under 0.096%, Wilson 95% 0.00% to 0.12%. With the jurisdiction filter and the citation validator off, same questions: 3,008 of 3,132 | EVAL "Scale runs, 16 Nov 2026" |
| Unresolved citations (the cited section must exist, be in the response's jurisdiction and be in force on the question's date) | Resolution 1.00 over 530 citations (hard gate, PASS), B-public (257 questions) | EVAL "Refresh on main, 15 Nov 2026" (commit 08fb564) and "B-public at 257 questions" |
| Refusals | 80 of 257 B-public questions refused (64 correctly, 16 wrongly); 0 answered wrongly. At scale: 1,436 of 1,440 generated refusal cases refused with the expected code | EVAL "Refresh on main, 15 Nov 2026" (commit 08fb564); "Scale runs, 16 Nov 2026" |

Limits, said with the rates:

- The rates come from the in-memory adapter and the extractive generator. The page reads its Postgres database and phrases its summary with a model whose sentences the validator checks (DESIGN 5.23).
- The contamination bound treats each distinct paired question as an independent trial, though the deterministic pipeline drew 232 distinct served-citation sets per home.
- Resolution checks that a cited section exists, belongs to the jurisdiction and is in force; whether the quoted provision supports the claim needs the judge, which has not run. So the recording states no hallucination figure.
- A false premise that misstates a rule or an entitlement is not flagged on main: 0 of 13 on the regression probe set, run on 13 Nov (EVAL "Hallucination, citation quality and calibration", 13 Nov 2026). A question naming a section the home statute does not have is refused: 176 of 176 at scale (EVAL "Refusals at scale").
