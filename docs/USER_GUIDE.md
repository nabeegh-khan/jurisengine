# User guide: the JurisEngine page

The page runs locally (see the README, "Run it locally"); the hosted demo is not kept running. It answers employment-standards questions for synthetic workers from the statutes loaded here (Ontario, British Columbia, Alberta, federal Part III of the Canada Labour Code), as of 12 Nov 2026. It is a demonstration, not legal advice.

## The form

- **Prepared question**: a list of ready-made questions, each with its worker. Choosing one fills the question box and the worker; you can still edit the question before asking. Once you edit anything, the list goes back to "(choose a prepared question)".
- **Question**: up to 500 characters. **Enter** asks; **Shift+Enter** starts a new line.
- **Employee record**: a synthetic worker whose facts (where they work, live and were hired, their employer, their role, their hours) are on record. The jurisdiction is decided from these facts, not from the question text.
- **or work location**: used only when no record is chosen ("(none: type a location)"). Type a province or territory name (`Ontario`) or code (`CA-ON`), `Canada (federal)` for federal law, or a postal code (full, `K1A 0B1`, or its first three characters, `K1A`); the code's first letter gives the province or territory (except X, which covers both the Northwest Territories and Nunavut and decides nothing). A city name is not looked up; the card says what to type instead. A location gives the jurisdiction only: there are no hours, so no amount is computed.
- **Ask**: the answer or refusal appears below as one card.

## The prepared questions

| Entry | What it shows |
|---|---|
| Ontario worker, 46-hour week: overtime owed | The worked case: 2 hours of overtime over Ontario's 44-hour week, at 1.5 times, computed in code and shown above the answer. |
| Alberta worker, same week: overtime owed | Same hours, Alberta's rule (the greater of daily and weekly overtime): 2 hours. |
| Role pair, 1 of 2: Ontario supervisor (role from the HR record) | The role comes from the worker's HR record. A supervisor may be exempt from the overtime rule under a regulation the corpus does not hold, so the answer is a refusal (`NOT_APPLICABLE`) naming the exemption. |
| Role pair, 2 of 2: Ontario worker, same question | The same question for a worker without that role is answered. Typing a role into the question never changes the role on record. |
| Non-compete clause: Ontario worker | Answered from ESA 2000, s. 67.2, Ontario's prohibition on non-compete agreements. |
| Non-compete clause: British Columbia worker | BC's Employment Standards Act has no rule on non-competes, so the answer is a refusal (`NOT_APPLICABLE`) rather than Ontario's rule. |
| Out of scope: social media and dismissal | A question employment-standards law does not answer: refused `NO_SUPPORT`. |
| Section explanation: what ESA 2000, s. 67.2 says | Asking about a section by number quotes that section. |
| Split week: 20 h Montreal and 26 h Toronto, Ontario-based | One week worked in two provinces. The card shows the hours by location, which law governs and why (the scope rule and its section), the overtime under that law, and the other laws checked and why each was set aside. |
| Split week: Montreal, Toronto and Vancouver, Ontario-hired | The same, across three provinces. |
| Remote worker at home in Quebec, employer with no Quebec office | The facts on record do not settle which law governs, so the answer is a refusal (`JURISDICTION_UNRESOLVED`). The card shows the hours, each law checked, and why none governs on the facts on record. |
| Validator check: a prepared draft that cites the wrong province (label shortened) | Shows the validator at work without a live model call. A prepared draft, hand-written in the model's reply format (no model produced it), cites a British Columbia section for an Ontario worker. The card shows a "Blocked:" line saying what was wrong, and serves the quoted Ontario law instead. Nothing is charged. |

## Typed questions

Type a question on a topic the engine answers: overtime (weekly, daily, averaging), vacation, public holidays, termination notice and severance, and non-compete clauses. Other topics are refused: hours of work and leaves of absence (other than annual leave), for example, are refused `NO_SUPPORT` unless the question asks what a section of the loaded statute says (for example, "What does s. 46 say?"), which quotes that section; a topic governed by a regulation or another Act that is not loaded is refused `NOT_COVERED`, naming that instrument, where that instrument is on record for the worker's jurisdiction (workplace harassment in Ontario, Alberta and federally; WHMIS and accessibility in Ontario and federally; workplace privacy in British Columbia, Alberta and federally); elsewhere these topics are refused `NO_SUPPORT`. Choose a worker, or type a location. The engine:

1. decides the jurisdiction from the record (or the location), and refuses if it cannot;
2. looks only at that jurisdiction's sections in force on the date;
3. answers with the sections it found, or refuses with a reason.

What to expect:

- A question naming another province ("I work in Toronto, but what does BC say about vacation?") is still answered from the worker's own jurisdiction. Ask with a worker or location in the other province instead.
- A named foreign statute (for example the Fair Labor Standards Act) is refused `NOT_COVERED` and nothing is cited. A foreign place with the word "law" ("under Texas law") is answered from the worker's own law, with a notice saying so.
- Questions about topics the corpus does not cover are refused, not guessed. Wording matters on every topic: some valid questions are refused because their words do not match the topic's rule ("How much vacation do I get?" is refused, "How many weeks of vacation am I entitled to?" is answered; "How much overtime am I owed?" is refused, "How much overtime am I owed this week?" is answered). Using the statute's own terms helps. Notice of termination is the worst measured case (see [EVAL.md](EVAL.md)).
- The answer is drawn from the statute text. When a model phrases it (the chip says "answered by llm_phrased"), the validator has checked the sentence; when the chip says "answered by extractive", the card quotes the sections directly.

## What the card shows

**An answer card**, top to bottom:

- **The amount** (overtime questions with a record that has hours): hours owed and the rate, then a "Computed outside the answer" line: the hours counted, the threshold and its citation, and the conditions the calculation assumes (for example, that every hour counts toward the weekly total, or that only the first hours of each day count, as the cited section says).
- **The summary**: one plain sentence (the model's, or the extractive one).
- **A "Blocked:" line**, when the validator rejected a draft: what was wrong. The quoted law is shown instead.
- **The hours breakdown**, when the record has shift entries (a split week, or a remote worker): hours by location, which law governs and why, and each other law checked.
- **Each citation**: the section and its jurisdiction, with a short exact quote from that section; the words that answer the question are in bold.
- **Caveats**: for example, that exemptions sit in a regulation that is not loaded.
- **Chips**: the jurisdiction, the as-of date, the worker, and which generator answered.
- **Scope tested**: the scope sections checked to decide the jurisdiction.
- **The trace link** (`trace <id>`), which shows the run's request, outcome and steps as JSON; under it, the time taken to resolve, retrieve and validate, and in total.

**A refusal card** leads with a plain sentence saying why it cannot answer (usually beginning "Sorry, I can't answer"; for a topic the governing statute is silent on, it says so directly). When the record has shift entries (a split week, or a remote worker), the hours and each law checked come next. Then, in small type, the reason code; then any missing fact, a hint about the location, or the provision that excludes the worker.

## Refusal codes

| Code | What it means | What to do |
|---|---|---|
| `JURISDICTION_UNRESOLVED` | The facts do not show which jurisdiction's law governs (for example, a remote worker whose home and employer are in different provinces). The card lists the missing facts, or shows each law checked and why it was set aside. | Supply the missing fact, or choose a worker whose facts settle it. |
| `NOT_COVERED` | The governing law is not loaded here (for example Quebec, whose text is not licensed for this use); the topic is governed by an instrument that is not loaded (a regulation, for example); or the question names a foreign statute. | None on this page. |
| `NOT_APPLICABLE` | The rule does not apply to this worker: a stated exemption (the card names the provision), or a topic the governing statute has no rule on. | Check the worker's role, or the jurisdiction. |
| `NO_SUPPORT` | Nothing in the loaded law for this jurisdiction supports an answer: the topic is outside the statutes loaded, outside the topics the engine answers, or worded in a way it does not recognise. | Reword with the statute's own terms, or accept that the corpus does not answer it. |
| `NOT_IN_FORCE` | The provisions on this topic are not in force on the date asked. | None: this is the law on that date. |
| `OUTSIDE_CONSOLIDATION` | The date asked is outside the period the loaded copy of the law covers. | None on this page: its date is fixed at 12 Nov 2026. |
| `CITATION_INVALID` | No answer whose citations pass the validator could be produced, so none is given. | None: the engine would rather refuse than serve an unchecked citation. |

A request the page cannot complete shows the same card shape: a polite line, then the HTTP status small under it (4xx: something in the request was not accepted; 5xx: the service did not respond as it should).
