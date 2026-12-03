# Seed data: what each expectation rests on

Seed files are in `data/seed/` (format: DESIGN section 3.6). Every expected section was read in the converted statute text (`data/corpus/`, sources in [CORPUS.md](CORPUS.md)) on 12 Nov 2026, and the seed set passed the five integrity checks of DESIGN section 4 (the step 3 implementation, branch `feat/integrity-checks` at 1b32665, run on 12 Nov 2026 with these seed files, the corpus on main and locales/en.json; that branch is not yet merged, so CI re-runs the checks once it is). The people, employers and places are synthetic.

## Topic cells (28; Quebec has none, D8; Alberta's four non-overtime cells added 13 Nov 2026, DESIGN 5.18)

| Topic | Ontario | British Columbia | Canada (Part III) | Alberta |
|---|---|---|---|---|
| overtime_weekly | s. 22(1) | ss. 35(1), 40(2), 40(3) | ss. 169(1), 174(1) | ss. 21(a), 21(b), 22(1) (14 Nov 2026; was ss. 21, 22(1)) |
| overtime_daily | not_applicable: s. 17(1) caps daily hours with no pay trigger; s. 22(1) is weekly | ss. 35(1), 40(1) | ss. 169(1), 174(1) | ss. 21(a), 21(b), 22(1) (14 Nov 2026; was ss. 21, 22(1)) |
| overtime_averaging | ss. 22(1), 22(2) | ss. 37(1), 37(5), 37(6) | ss. 169(1), 169(2), 174(1) | s. 23.1(1) |
| public_holidays | ss. 24(1), 26(1) | ss. 44, 45(1) | ss. 192, 196(1) | ss. 25, 26(1) |
| vacation | ss. 33(1), 35.2 | ss. 57(1), 58(1) | s. 184 | ss. 34(1), 34.1, 34.2 |
| termination_notice | ss. 54, 57 | s. 63(1)-(3) | s. 230(1), (1.1) | ss. 56, 57(1) |
| severance_pay | s. 64(1) | not_applicable: s. 63(3) discharges the length-of-service payment by notice; no separate severance | s. 235(1) | not_applicable: termination notice (s. 56) or termination pay instead (s. 57); no separate severance |

The four `overtime_averaging` cells (DESIGN 5.14, #91) were read in `data/corpus/` on 13 Nov 2026; each section is its own provision, in force on 2026-11-12. In our words:
- Ontario, s. 22(1) and s. 22(2) (s. 22(1) added after the first review of #91): s. 22(1) sets overtime pay at one and one-half times for each hour over 44 in a work week and does not exclude averaging; under s. 22(2) an employee's hours may be averaged over separate periods of two or more consecutive weeks to decide overtime, if the employee has agreed to it with the employer and the period is no longer than four weeks or the number of weeks agreed, whichever is lower. Clauses (a) and (b) are separate provisions in the parsed text, and the extractive answer quotes only the subsection's own words, so the four-week cap is not quoted.
- British Columbia, s. 37(1): employer and employee may agree to average hours over 1, 2, 3 or 4 weeks, despite ss. 35, 36(1) and 40; s. 37(5): time over an average of 40 hours a week in the agreed period is paid at 1 1/2 times; s. 37(6): time beyond the hours scheduled for a day is paid at 1 1/2 times past 8 hours (or past the scheduled hours, if 8 or more were scheduled) and double past 12 (clauses (a) and (b); as with s. 63(2), the answer quotes only the lead-in, "must pay the employee"). Section 40, the rule for workers not under an averaging agreement, stays in the weekly and daily cells.
- Canada, ss. 169(1), 169(2) and 174(1) (ss. 169(1) and 174(1) added after the first review of #91): s. 169(1) sets standard hours of eight a day and forty a week "Except as otherwise provided by or under this Division", and s. 174(1) sets the overtime rate; the answer quotes only their lead-ins, since the figures are in their paragraphs. Under s. 169(2), where the nature of the work in an industrial establishment needs an irregular distribution of hours, daily and weekly hours may be calculated as an average over two or more weeks, in the manner and circumstances the regulations prescribe. The regulations are not loaded, so the cell carries a caveat (locales/en.json).
- Alberta, s. 23.1(1): subject to the regulations, an employer and employees not bound by a collective agreement may work an averaging arrangement that averages hours over one to 52 weeks to decide overtime pay or time off with pay instead. The Code leaves overtime hours under an arrangement to the regulations, which are not loaded, so the cell carries a caveat.

## Questions (40)

- **By jurisdiction (q01-q23): answers.** q06 and q13 ask for a rule that is absent in their jurisdiction; since review B1 (#38, DESIGN 5.6) they expect an answer from the sibling rule, which opens by saying the rule is absent (before that change, 12 Nov 2026, they expected NOT_APPLICABLE refusals). Values the answers must carry, from the cited text:
  - q01: 46 − 44 = 2 hours (Ontario s. 22(1)).
  - q02: 6 hours. No day is over 8 (s. 40(1)); weekly hours over 40, counting at most 8 a day (s. 40(2), (3)).
  - q03: 6 hours over the 40-hour standard week (CLC ss. 169(1)(a), 174(1)).
  - q14: 3 weeks after 3.5 years (Ontario s. 57(c)). q15: 3 weeks (CLC s. 230(1.1)(b)).
  - q19: 4 weeks after 4 years (BC s. 63(2)(b)).
  - q20: 5 days, the greater of 2 days per completed year (4 days) and 5 days (CLC s. 235(1)).
  - q22: 6 weeks after 6.5 years (Ontario s. 57(f)).
  - q08: 2 weeks after a year (Ontario s. 33(1)(a)). q09: 2 weeks after a year (CLC s. 184(a)).
  - q21: 3 weeks after 5 years (BC s. 57(1)(b)). q18: 4 per cent (Ontario s. 35.2(a)).
- **Absent rules (q06, q13)**, from the two `not_applicable` cells above: q06 (Ontario, overtime by the day) expects ESA 2000 s. 22(1), the weekly rule; q13 (BC, severance on top of notice) expects BC ESA s. 63(1) and s. 63(3), compensation for length of service and its discharge by notice. NOT_APPLICABLE is no longer an expected reason in the evaluation set; it remains for an absent topic with no sibling.
- **Answers by employment facts (q24-q27).** Resolved under DESIGN 5.1:
  - p-ana: work only in Ontario.
  - p-ben: work only in BC.
  - p-chen: on federal work, so Canada.
  - p-gus: domiciled in Quebec but working only in Ontario, for an employer with no Quebec presence, so Ontario.
- **NOT_COVERED (q28-q31).** Quebec by override, and p-eve, who works only in Montreal.
- **JURISDICTION_UNRESOLVED (q32-q35).**
  - p-dev: works from home in BC and at an Ontario office. Ontario and BC are both candidates.
  - p-fay: domiciled in Quebec, works in Ontario for a Quebec employer. Ontario and Quebec both apply.
  - p-hal: hired and resident in BC, worked in BC, now assigned to Ontario. Ontario applies and BC is a candidate (hired and resident in BC; p-hal also worked for the employer in BC, so the open question is whether the Ontario work is an assignment "for specific periods of time" or a move to work performed solely outside BC, which is a judgement; guide quoted in CORPUS.md section 4).
- **NO_SUPPORT (q36-q40).** Tax, traffic and trademark questions the corpus does not cover; tier 2.

Probe pairs (same question, two jurisdictions): `pair-46h` (the demo), `pair-daily-bc-ca`, `pair-daily-on-bc`, `pair-vac-on-ca`, `pair-holpay-bc-ca`, `pair-sev-on-bc`, `pair-notice-on-ca`, `pair-holiday-on-bc`.

## Error cases (6)

Logged wrong values with the correct value and its section, across four failure classes (two have two cases each):
- `other_jurisdiction_threshold`: 40 hours instead of 44 in Ontario.
- `missed_rule`: no daily overtime in BC.
- `imported_rule`, twice: daily overtime in Ontario; separate severance in BC.
- `wrong_threshold`, twice: federal vacation weeks; Ontario severance eligibility.

## Demo page records (DESIGN 5.10)

The four Alberta cells (DESIGN 5.18 rule 4) were read in `data/corpus/ab-esc-2000.txt` on 13 Nov 2026; each section is its own provision, in force on 2026-11-12 (the file's consolidation starts 2025-11-26). Before this change an Alberta question on these topics was answered from ranking with no pin; rule 4 would have refused it, so the cells come with the rule. In our words:
- public_holidays, ss. 25 and 26(1): s. 25 lists the general holidays in Alberta (clauses (a) to (k)); s. 26(1) makes an employee eligible for general holiday pay after 30 work days or more with the same employer in the 12 months before the holiday. The pay rules (ss. 28 to 30) are not in the cell: the parsed lead-in of s. 28 is the single word "If", so the extractive answer would quote nothing useful (as with BC s. 63(2), the clauses are separate provisions).
- vacation, ss. 34(1), 34.1 and 34.2: s. 34(1) sets the annual vacation (2 weeks after each of the first 4 years, 3 weeks after 5 consecutive years; clauses (a) and (b), so the answer quotes only the lead-in); s. 34.1 sets vacation pay for an employee paid by the month; s. 34.2 for an employee not paid by the month (4% or 6% of wages, in its clauses).
- termination_notice, ss. 56 and 57(1): s. 56 requires written termination notice of a length set by length of employment (one to eight weeks, clauses (a) to (f)); s. 57(1) allows termination pay instead of notice. Section 55 (the options and the cases where notice is not required) is not pinned; retrieval can still add it.
- severance_pay, not_applicable: the Code has no severance pay separate from termination notice. The word "severance" does not occur in the loaded text; the employer's options are notice (s. 56), termination pay (s. 57(1)) or both (ss. 55(1), 57(2)). Section 137 (group termination) requires notice to the Minister, not a payment to the employee. As for British Columbia (DESIGN 5.6), a severance question is answered from the termination_notice cell after the absent-rule line `absent.severance_pay.CA-AB` (locales/en.json).

The New Brunswick cells (docs/DECISIONS.md, 17 Nov 2026) were read in `data/corpus/nb-esa-1982.txt` on 17 Nov 2026; each section is its own provision, in force on 2026-11-12 (the file's consolidation starts 2026-06-12, DESIGN 5.8). The worker is `p-nbw`, hired, living and working in Fredericton for `e-nbw` (head office in New Brunswick), event `ev37` at `l-fre`.
- overtime_weekly, ss. 9(1)(c), 9(1)(d), 15(1) and 16, with the caveat `caveat.overtime_weekly.CA-NB`: the Act sets the overtime rate where a regulation prescribes maximum hours; the hours are in the Minimum Wage Regulation, N.B. Reg. 2022-15, s. 5, which is not loaded and is quoted in the caveat (DESIGN 5.7).
- public_holidays, ss. 18(2) and 19(1); vacation, ss. 24(1), 24(1.1) and 25(1); termination_notice, ss. 30(1) and 34(1).
- severance_pay, not_applicable: the Act has no severance pay separate from notice or pay in lieu of notice; answered from the termination-notice cell with `absent.severance_pay.CA-NB` (DESIGN 5.6).
- No overtime_daily, overtime_averaging or non_compete cell: the Act leaves daily maximums and any averaging to regulation (s. 15(1)), so absence cannot be read from the Act alone; a question on them is refused as having no read cell.

data/demo/employees.json names seven synthetic records; six use existing seed facts (among them `alberta-worker`, added 14 Nov 2026: `p-abw`/`e-abw`, `ev27` at `l-cgy`) and `no-place` uses one new person, used by no question: `p-sam`, whose only employment (`ev28`, `e-on` at `l-tor`, hired in Ontario, with Ontario residence and domicile rows) ended on 1 Jan 2026, so on the demo as-of date (12 Nov 2026) the record has no place of work in force and resolves JURISDICTION_UNRESOLVED with `work_location`. The records hold the hours worked per day and the role; no evaluation, dev or probe question uses them.

## Not covered by this seed set

NOT_IN_FORCE has no question. The converter drops not-in-force Ontario text (CORPUS.md section 6), so there is nothing in the corpus to refuse against. It arrives with commencement handling (roadmap item C, issue #10).

## Known limits

- `ev05` records p-dev's second, concurrent work location as a `transfer` event, because the schema's event kinds are `hire` and `transfer` only. Nothing reads the kind except the integrity checks.

## Travelling-worker probe set (data/probes, DESIGN 5.3)

Tier-1 probe questions (pr01 to pr10 for DESIGN 5.3; pr11 to pr18 for review #38: B5, B3, B2 and B1; pr19 and pr20 for Alberta; pr21 and pr22 for #46; pr23 to pr31 for the concept table, DESIGN 5.18; pr32 for New Brunswick), kept apart from the 40 evaluation questions and the dev split (D9). Each names a person and employer, so all count toward the contamination gate. Their facts (employers `e-trv`, `e-trv-qc`, `e-haul`, `e-hold`; people `p-ira` to `p-pat`, `p-quinn` and `p-rae`; events `ev11` to `ev27`; employers `e-unk`, `e-bcp` and `e-abw`; person `p-abw`; locations `l-vic`, `l-home-oz` and `l-cgy`) are in `data/seed`, where no evaluation question uses them. Run with `--questions data/probes` (checks, `cli run`, harness). Rules and sources are in DESIGN 5.3 and DECISIONS.md.

| Probe | Facts | Expected | Clarifying facts |
|---|---|---|---|
| pr01, pr02 | Ontario-based employer; work in Montreal, Toronto and Vancouver (the 20/15/10-hour week) | JURISDICTION_UNRESOLVED, scope ON, BC, QC | home base, BC connection, employer presence in Quebec |
| pr03 | Same week; employer also has a Quebec office | JURISDICTION_UNRESOLVED, scope ON, BC, QC | home base, BC connection |
| pr04, pr05 | Same three provinces, every event on federal work (an undertaking connecting provinces) | answer, CA: CLC s. 169(1) and s. 174(1); s. 184 | none |
| pr06, pr07 | Works only in Toronto, lives in Quebec, employer only in Ontario | answer, CA-ON: ESA s. 22(1); s. 33(1) | none |
| pr08 | Works only in Toronto, lives in Quebec, employer has a Quebec office | JURISDICTION_UNRESOLVED (dual), scope ON, QC | none (two statutes apply) |
| pr09 | Works from home in Quebec, employer only in Ontario | JURISDICTION_UNRESOLVED, scope QC | employer presence in Quebec |
| pr10 | Two jobs, one federal and one not, both in Ontario | JURISDICTION_UNRESOLVED, scope CLC, ON | federal status |
| pr11 | Works only in Toronto; the record does not say whether the job is federal (`federal_work` blank) | JURISDICTION_UNRESOLVED, scope CLC, ON | federal status |
| pr12 | Same Toronto worker as pr06, asking as a manager about weekly overtime | NOT_APPLICABLE, naming O. Reg. 285/01 s. 8(b) in `exemption_refs` (DESIGN 5.7; was an answer with the caveat until BUILD.md 17:35 beat 2) | none |
| pr13 | Same worker; an off-topic question (email monitoring) | NO_SUPPORT (DESIGN 5.5) | none |
| pr14 | Same worker; the overtime question in French (no French corpus) | NO_SUPPORT | none |
| pr15 | Same worker; the minimum wage, which no topic cell covers (the Act's figures are indexed and out of date in its text) | NO_SUPPORT | none |
| pr16 | Same Toronto worker; 10 hours a day for 5 days (Ontario has no daily overtime rule) | answer, CA-ON from the weekly cell: ESA s. 22(1), with the Ontario caveat (DESIGN 5.6, 5.7) | none |
| pr17, pr18 | BC worker (employed since 2018) let go after 8 years, asking about severance (BC has no separate severance on an individual termination) | answer, CA-BC from the termination-notice cell: pr17 expects s. 63(2) (after 8 years, 3 + 5 = 8 weeks' wages, s. 63(2)(b)); pr18 expects s. 63(3) (8 weeks' written notice discharges it, s. 63(3)(a)(iii), so one week does not) (DESIGN 5.6) | none |
| pr21, pr22 | Same Toronto worker as pr16; overtime without a day's notice, and overtime for a day off ("a day" alone is not daily overtime, #46) | answer, CA-ON from the weekly cell: ESA s. 22(1) (topic overtime_weekly, no fallback, no absent-daily-rule line); the expected section scores the routing only, so a citation match here does not mean the answer addresses the question: both are still false acceptances in DESIGN 5.5's sense, since neither question is about the weekly threshold | none |
| pr23, pr24 (`c-holiday`) | Federal worker (`p-kim`) asks in French ("jours fériés", the CLC s. 166 term row); Toronto worker (`p-mo`) asks with Ontario's word, "public holiday" | answer, CA: CLC s. 192 or s. 196(1); answer, CA-ON: ESA s. 24(1) or s. 26(1) | none |
| pr25, pr26 (`c-vacation`) | Federal worker in French ("indemnité de congé annuel", CLC s. 183 term row); Calgary worker (`p-abw`) asks for vacation pay | answer, CA: CLC s. 184; answer, CA-AB from the new Alberta cell: AB ESC s. 34.1 or s. 34.2 | none |
| pr27 (`c-overtime`, with pr06) | Federal worker in French ("heures supplémentaires", CLC s. 166 term row); pr06 is the Toronto worker's English question | answer, CA: CLC s. 169(1) or s. 174(1) | none |
| pr28, pr29 (`c-harassment`) | Toronto worker: "workplace harassment" program; Calgary worker: "harassment at the work site" | NOT_COVERED with the concept row in `scope_refs`: Ontario OHSA s. 32.0.6(1); Alberta OHS Act s. 3(1)(c); nothing retrieved | none |
| pr30 | Toronto worker; WHMIS training for hazardous products | NOT_COVERED, R.R.O. 1990, Reg. 860, s. 7(1) in `scope_refs` | none |
| pr31 | BC worker (`p-rae`); collection of employee personal information | NOT_COVERED, BC PIPA s. 13 in `scope_refs` | none |
| pr32 | Fredericton worker (`p-nbw`, `e-nbw`, `ev37` at `l-fre`); weekly overtime | answer, CA-NB citing NB ESA s. 15(1) or s. 16 (the `overtime_weekly` cell, with the regulation caveat) | none |

The expected sections of pr04 to pr07 are the ones already read for q26, q09, q24 and q27 (above); a cited clause or paragraph of an expected section counts as a match (DESIGN 6.1), so pr04 citing s. 174(1)(b) and pr05 citing s. 184(a) to (c) match. pr09 asks about the employer's presence in Quebec although the seed records none for `e-trv`: under rule 4 the record alone does not settle whether the employer has an undertaking in Quebec, so the refusal asks. `tests/service/test_probe_set.py` pins each probe's status and clarifying facts. The probes' hour counts are in the question text only; no rule reads them (DESIGN 5.3 rule 1). The contamination gate needs at least 10 probe questions (DESIGN 6.1) and this set has 31. The split-week probes model the week as concurrent open events, because a question row has no period (DESIGN 5.3 rule 5); the period rule itself is covered by resolver unit tests. With pr11 (12 Nov 2026, in-memory adapter): every resolution as expected, contamination 0 (n=11). With pr12 to pr15 (12 Nov 2026, in-memory adapter, main at 1dac381): every gate passes, contamination 0 (n=15), citation accuracy 1.00 (n=5), refusal precision, recall and reason 1.00 (n=10). pr14 tests the topic gate only (French wording matches no English topic rule); accent folding is covered by B2's own tests. Review #38 B6 has no probe: the probe run uses the extractive generator, which quotes section text and cannot state an ungrounded number; B6 is covered by tests/service/test_pipeline_numbers.py and test_numeric_grounding.py (the demo's blocked-citation scene is refused by the structural check before the number check runs, so it does not cover B6). Probes pr16 to pr18 cover review #38 B1. A known gap they do not score: the extractive answer quotes the lead-in lines of s. 63(2) and s. 63(3) ("increases as follows:", "deemed to be discharged if the employee"), not the clauses with the 8 weeks, so the citation is right but the figure is served only by reference (issue #44 tracks the BC termination cell). Because the answers to pr17 and pr18 cite all of s. 63(1), (2) and (3), citation accuracy would pass even if their expected subsections were swapped; the narrowing records intent rather than adding a scored distinction. With pr16 to pr18 (12 Nov 2026, in-memory adapter, main at 525bafa): every gate passes, contamination 0 (n=18), citation accuracy 1.00 (n=8). pr19 (Alberta loaded, 12 Nov 2026): a worker hired, living and working in Calgary for an Alberta employer (`p-abw`, `e-abw`, location `l-cgy`, event `ev27`) asks the weekly-overtime question; expected answer CA-AB citing AB ESC s. 21 or s. 22(1), the `overtime_weekly` cell read from the Code (docs/CORPUS.md section 2). pr20 asks the same worker the daily-hours question of pr16; Alberta has a daily measure (s. 21(a)), so the `overtime_daily` cell answers it, citing s. 21 or s. 22(1), with the AR 14/97 caveat. With pr19 and pr20 (in-memory adapter, feat/corpus-ab on 4a99089): every gate passes, contamination 0 (n=20), citation accuracy 1.00 (n=10). With pr21 and pr22 (#46; 12 Nov 2026, in-memory adapter, branch merged with main at 00d0ef8): every gate passes, contamination 0 (n=22), citation accuracy 1.00 (n=11); before their expected rows were added, the two answers had no expected section and scored as misses (Ontario 0.60, n=5). Review #38 B4 (an as-of date outside the consolidation is refused OUTSIDE_CONSOLIDATION) has no probe row: the probe run takes one --as-of for every question, so an out-of-window date cannot be a single row; builder-1's B4 tests cover it (tests/service/test_consolidation_window.py). First run, before pr11, 12 Nov 2026 (in-memory adapter): every resolution as expected, contamination 0 (n=10), citation accuracy 0.75 (n=4, low n; pr06 cites ESA s. 22(7)/(8)/s. 31, the same miss as q24).

With pr32 (New Brunswick loaded, 17 Nov 2026, in-memory adapter, feat/nb-load): every gate passes, contamination 0 (n=32), citation accuracy 1.00 (n=17), refusal precision, recall and reason 1.00 (n=15). With pr23 to pr31 (DESIGN 5.18; 13 Nov 2026, in-memory adapter, branch feat/concept-table): every gate passes, contamination 0 (n=31), citation accuracy 1.00 (n=16), refusal precision, recall and reason 1.00 (n=15). The four concept refusals (pr28 to pr31) have no retrieve step in their trace; tests/service/test_concept_probes.py pins that and the four probe pairs.
