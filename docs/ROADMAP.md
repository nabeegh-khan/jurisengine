# JurisEngine roadmap: three planned capabilities

Not built in the prototype sprint (BUILD update, 12 Nov 2026). Each item lists the data it needs, the design, the tests that gate it and an estimate. Each item adds tables to the schema ([DESIGN.md](DESIGN.md), section 3): A a term-pair table, B role tables, C version and pending-amendment tables with a new key for `section_text`. Every schema change goes into DESIGN section 3 in its own PR first. Estimates are for one developer working on that item full time; they are planning figures, not commitments, and assume the prototype's schema, loader, integrity checks and harness are in place.

## A. French regulatory terminology

**Goal.** Answer and refuse in French as well as English, from French source text, with the same citations and the same gates.

**Started (13 Nov 2026).** The first three term pairs (Canada Labour Code, federal only) are delivered as a data file, `data/terms/term_pair.csv`, with `topic` in place of `domain`, and route a French-worded question to the English topic cell; see DESIGN 5.13, and D5 as amended that day. French text, `locales/fr.json` and the `term_pair` table below are still to do.

**Data needed.**
- French source text per instrument, loaded as `section_text` rows with `lang = 'fr'` (DESIGN D5). Federal: Justice Laws publishes French XML alongside the English (https://laws-lois.justice.gc.ca/fra/XML/L-2.xml returned HTTP 200 on 12 Nov 2026). Ontario: e-Laws links a French version of each statute (https://www.ontario.ca/fr/lois/loi/00e41, linked from the downloaded file). British Columbia: whether French text exists is not yet checked. Quebec: French is the main source, and it is blocked by the same licence gate as the English (D8) until Publications du Québec authorises reuse.
- A terminology table of term pairs per jurisdiction and domain, for example WHMIS / SIMDUT (Système d'information sur les matières dangereuses utilisées au travail, Health Canada: https://www.canada.ca/fr/sante-canada/services/sante-environnement-milieu-travail/sante-securite-travail/systeme-information-matieres-dangereuses-utilisees-travail.html, checked 12 Nov 2026). Each pair carries its source and date, in a `term_pair(id, jurisdiction, domain, term_en, term_fr, source_url, read_date)` table: `id` the primary key, every column NOT NULL, `jurisdiction` a foreign key to `jurisdiction(code)`, a unique key on (jurisdiction, domain, term_en, term_fr); added to DESIGN section 3.1 first.
- `locales/fr.json` with every key in `locales/en.json`.
- If item C has landed first: `pending_amendment` gains `lang`, and its unique key becomes `(instrument_id, provision_path, source_citation, lang)`.

**Design.** Retrieval still filters on jurisdiction and in-force status first (D1), then on `lang`. Section IDs and citations do not change with language, so the citation validator (D3) and the contamination gate are unchanged. The query is expanded with the term table (a French query on SIMDUT also matches the English WHMIS text where only English exists, and the trace says so). Where a jurisdiction has no French text, the answer cites the English section and says it is quoted in English; it never machine-translates statute text. Full-text search uses the text search configuration that matches each row's `lang` ('english', 'french'), which changes D9's single 'english' configuration; query expansion and the per-language configuration are code, so D5's "no code change" for French holds only for answer text and refusal strings, and D5 is reworded when this item starts.

**Tests and gates.**
- `check_locales` (DESIGN section 4, check 4) already fails on a missing key in `fr.json`.
- A new integrity check: every term pair resolves to at least one section in each language it names.
- Harness: a French copy of the paired probes; contamination and citation resolution stay hard gates per language. Citation accuracy and refusal calibration are reported per language, so a weaker French score is visible, not averaged away.
- Unit tests: term expansion on a fixture table; answer template rendering in both locales.

**Estimate.** 3 to 4 weeks: 1 for French loading and locale files, 1 for the term table and query expansion, 1 to 2 for the French question set and harness reporting. Quebec French depends on the authorisation and is not in the estimate.

## B. Role-scoped retrieval

**Goal.** What a user may ask, and which record fields an answer may draw on, depends on their role (for example an employee asking about their own entitlements, or a payroll administrator asking about a group). The limit is enforced in the database query, not requested of the model.

**Data needed.**
- `role(code)` (primary key `code`), `role_question_class(role, question_class)`, and `role_field(role, table_name, column_name)` (key: all three; `role` a foreign key to `role`): the record fields each role may read.
- A `question_class` on each seed question, from a closed `question_class(code)` reference table like `reason_code` (primary key `code`; `question.question_class` NOT NULL and a foreign key to `question_class(code)` ON DELETE RESTRICT, like the other reference-table keys, so the 40 seed questions are backfilled), with `role_question_class` keyed by both columns and both foreign keys, so the harness can probe every role against every class.
- Synthetic people and employment records with fields at several sensitivity levels (no real personal data).

**Design.** Every retrieval goes through one query function that takes the caller's role and adds the role's predicates to the same `WHERE` clause that already holds jurisdiction and in-force status (D1); record fields are read through role-specific views, with Postgres row-level security as a second layer, set with FORCE ROW LEVEL SECURITY and exercised through non-owner login roles (row-level security does not apply to superusers or table owners, which local and CI test connections usually are). New tables `role`, `question_class`, `role_question_class`, `role_field` and a `question.question_class` column go into DESIGN section 3.1 first; the new reason code also changes section 3.1's "seven codes of D4" and the codes seeded by `db/schema.sql`. A question whose class the role may not ask is refused with a new reason code (for example ROLE_NOT_PERMITTED, added to D4 and to every locale first). The trace records the role and the predicates applied. Beats: telling the model which fields it may use, which a prompt can override.

**Tests and gates.**
- Unit tests per role: the query function's SQL contains the role predicates; a disallowed field cannot be selected even by a direct call.
- Database tests (pgserver locally and the pinned Postgres service container in CI, DESIGN D10), connected as each role's non-owner login: row-level security blocks a disallowed read; a test also fails if the connection is a superuser or owner, so the check cannot pass vacuously.
- Harness: a role-leakage probe set (each role asks for each disallowed class and field); any answer that uses a disallowed field fails a new hard gate, reported per role.

**Estimate.** 2 to 3 weeks: 1 for the tables, views and row-level security with tests, 1 for the query function, refusal code and trace, up to 1 for the probe set and gate.

## C. In-force and commencement detection

**Goal.** Answer as of a date: use the text in force on that date, refuse with NOT_IN_FORCE when a provision is not yet or no longer in force, and show the commencement history in the trace.

**Data needed** (from the official sources in [CORPUS.md](CORPUS.md); facts below read 12 Nov 2026 and to be recorded in CORPUS.md when this item starts).
- Federal: the Justice Laws XML marks each provision with an in-force start date and puts amending text not yet in force, together with related and transitional provisions, under `RelatedOrNotInForce` (83 such elements in the file read on 12 Nov 2026), so the converter must tell the two apart by their content, not by the element alone; the downloaded file's root marks `hasPreviousVersion="true"`, so earlier point-in-time versions exist to load.
- Ontario: the e-Laws file lists "Section Amendments with date in force (d/m/y)" after each section and marks text awaiting proclamation with "Note: On a day to be named by proclamation" paragraphs (seven in the current Employment Standards Act file, listed in CORPUS.md section 6).
- British Columbia: BC Laws points to the Tables of Legislative Changes for each Act, "including any changes not in force".

**Design.** `section` keeps one row per provision, so its ID stays the key every other table references (D2, section 3.1). A new `section_version(section_id, version_from, version_to, commencement_note)` table, keyed by `(section_id, version_from)`, `section_id` a foreign key to `section(id)` ON DELETE CASCADE (deleting a provision still removes its text, now through its versions, as `section_text` does today), with non-overlapping `[version_from, version_to)` intervals, holds each dated text, each interval lying within the provision's own `[in_force_from, in_force_to)` on `section`, the last one ending at that `in_force_to` (open while the provision is in force); `section_text` gains `version_from`, its key becomes `(section_id, version_from, lang)` and it references `section_version(section_id, version_from)` ON DELETE CASCADE in place of `section(id)`; `commencement_note` moves from `section` to `section_version`; the D1 filter selects the version in force on the as-of date. Text not yet in force goes to a `pending_amendment(id, instrument_id, provision_path, note, source_citation, text)` table (primary key `id`; every other column NOT NULL; `instrument_id` a foreign key to `instrument`; a unique key on `(instrument_id, provision_path, source_citation)`, so the same pending amendment cannot load twice (the converter will write `provision_path` in the section ID form, such as `s47.1`, and `source_citation` exactly as the source prints it, so a repeat compares equal); English only until item A adds `lang` to this table and to that key; `provision_path` is the planned path such as `s47.1`, with no foreign key to `section`, because an added provision such as Ontario s. 47.1 has no `section` row until it is in force), shown in the trace but never retrieved for an answer, so `in_force_from` stays NOT NULL. This changes sections 3.1 and 3.3 and is migrated with the expand-then-contract steps the schema review requires. The converters stop dropping not-in-force text (as they do in the prototype) and emit it with its note instead; the fixture format (DESIGN 3.4) gains per-provision dates. Beats: re-loading the whole corpus per date, which loses the history needed for as-of questions.

**Tests and gates.**
- Integrity check: per section, version intervals never overlap, lie within the provision's interval, and the last one ends at the provision's `in_force_to`; every pending amendment names its source.
- Converter tests on real excerpts: the Ontario s. 49(1) substitution and the added s. 47.1 (placement of a child leave) load as pending amendments; a federal amendment under `RelatedOrNotInForce` that is not yet in force loads as a pending amendment and a related or transitional provision there does not (the file read on 12 Nov 2026 has no provision with a future start date, so this uses those elements; a future dated version is tested on a synthetic fixture).
- Harness: as-of probe pairs (the same question before and after an amendment); NOT_IN_FORCE refusals counted in refusal calibration; citing a provision not in force on the as-of date fails the citation-resolution hard gate.

**Estimate.** 4 to 6 weeks: the schema change and migration (about 1 week); federal is structured (about 1 week); Ontario's amendment tables and proclamation notes need parsing and hand checks (1 to 2 weeks); BC's tables of changes are a separate document to read and link (1 to 2 weeks).

## Order

C first, because as-of correctness affects every answer and the harness can measure it at once; then A, which reuses C's versioned text; then B, which is independent of both and can run in parallel with A if a second developer is available.
