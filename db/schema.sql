-- JurisEngine schema (docs/DESIGN.md section 3). Runs on PostgreSQL 16 (pgserver,
-- D10) and 17 (CI). Tables are created in the current schema; extensions in public.
-- Every _to date is exclusive: an interval is [from, to).

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

-- Reference data -----------------------------------------------------------

CREATE TABLE jurisdiction (
    code  text PRIMARY KEY CHECK (code ~ '^CA(-[A-Z]{2})?$'),
    name  text NOT NULL,
    level text NOT NULL CHECK (level IN ('federal', 'provincial', 'territorial')),
    CHECK ((code = 'CA') = (level = 'federal'))
);

CREATE TABLE reason_code (
    code text PRIMARY KEY
);

CREATE TABLE scope_rule (
    code        text PRIMARY KEY CHECK (code ~ '^[a-z0-9]+(_[a-z0-9]+)*$'),
    description text NOT NULL
);

-- Statutes ------------------------------------------------------------------

CREATE TABLE instrument (
    id                 text PRIMARY KEY CHECK (id ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    jurisdiction       text NOT NULL REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    title              text NOT NULL CHECK (title <> ''),
    short_cite         text NOT NULL CHECK (short_cite <> ''),
    kind               text NOT NULL CHECK (kind IN ('statute', 'regulation')),
    consolidation_date date NOT NULL,
    source_url         text NOT NULL CHECK (source_url <> ''),
    licence            text NOT NULL CHECK (licence <> ''),
    ingest_status      text NOT NULL CHECK (ingest_status IN ('ingested', 'not_licensed')),
    read_date          date NOT NULL,
    read_method        text NOT NULL CHECK (read_method <> ''),
    scope_rule         text NOT NULL REFERENCES scope_rule (code) ON DELETE RESTRICT,
    scope_citation     text NOT NULL CHECK (scope_citation <> ''),
    scope_url          text NOT NULL CHECK (scope_url <> ''),
    UNIQUE (id, jurisdiction)
);
CREATE INDEX instrument_jurisdiction_idx ON instrument (jurisdiction);
CREATE INDEX instrument_scope_rule_idx ON instrument (scope_rule);

CREATE TABLE section (
    id                text PRIMARY KEY,
    instrument_id     text NOT NULL,
    jurisdiction      text NOT NULL,
    parent_id         text REFERENCES section (id) ON DELETE RESTRICT,
    level             text NOT NULL CHECK (level IN ('section', 'subsection', 'clause')),
    number            text NOT NULL CHECK (number <> ''),
    citation          text NOT NULL CHECK (citation <> ''),
    heading           text,
    in_force_from     date NOT NULL,
    in_force_to       date,
    commencement_note text,
    UNIQUE (id, jurisdiction),
    FOREIGN KEY (instrument_id, jurisdiction)
        REFERENCES instrument (id, jurisdiction) ON DELETE RESTRICT,
    CHECK ((parent_id IS NULL) = (level = 'section')),
    CHECK (in_force_to IS NULL OR in_force_to > in_force_from),
    CHECK (starts_with(id, instrument_id || ':')),
    -- DESIGN 3.3: the parent is the direct parent by ID, and the number matches the ID
    CHECK (parent_id IS NULL OR id = parent_id || '(' || number || ')'),
    CHECK (parent_id IS NOT NULL OR id = instrument_id || ':s' || number)
);
CREATE INDEX section_instrument_idx ON section (instrument_id, jurisdiction);
CREATE INDEX section_parent_idx ON section (parent_id);
CREATE INDEX section_jurisdiction_idx ON section (jurisdiction, in_force_from);

-- DESIGN 3.1: a subsection's parent is a section; a clause's parent is a subsection or a section.
CREATE FUNCTION check_section_parent_level() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
DECLARE parent_level text;
BEGIN
    IF NEW.parent_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT level INTO parent_level FROM section WHERE id = NEW.parent_id;
    IF parent_level IS NULL THEN
        RETURN NEW;  -- the foreign key reports a missing parent
    END IF;
    IF (NEW.level = 'subsection' AND parent_level <> 'section')
       OR (NEW.level = 'clause' AND parent_level NOT IN ('section', 'subsection')) THEN
        RAISE EXCEPTION 'section %: a % cannot sit under a %', NEW.id, NEW.level, parent_level;
    END IF;
    -- a section has direct clauses or subsections, never both (DESIGN 3.1)
    IF parent_level = 'section' AND EXISTS (
        SELECT 1 FROM section c
        WHERE c.parent_id = NEW.parent_id AND c.id <> NEW.id AND c.level <> NEW.level
    ) THEN
        RAISE EXCEPTION 'section %: has both clauses and subsections', NEW.parent_id;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER section_parent_level BEFORE INSERT OR UPDATE ON section
    FOR EACH ROW EXECUTE FUNCTION check_section_parent_level();

-- A section's place in the tree is fixed once inserted (DESIGN 3.3): changing a
-- parent's level would not re-check children already checked against it.
CREATE FUNCTION freeze_section_structure() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
    RAISE EXCEPTION 'section %: id, parent_id and level cannot change after insert', OLD.id;
END $$;

CREATE TRIGGER section_structure_frozen BEFORE UPDATE OF id, parent_id, level ON section
    FOR EACH ROW
    WHEN (OLD.id IS DISTINCT FROM NEW.id OR OLD.parent_id IS DISTINCT FROM NEW.parent_id
          OR OLD.level IS DISTINCT FROM NEW.level)
    EXECUTE FUNCTION freeze_section_structure();

-- D1: in force on a date; [from, to).
CREATE FUNCTION in_force_on(from_date date, to_date date, as_of date)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT from_date <= as_of AND (to_date IS NULL OR as_of < to_date)
$$;

-- Text and embedding per language (D5). openai/text-embedding-3-small, 1536 floats, no index (DESIGN 5.33).
CREATE TABLE section_text (
    section_id text NOT NULL REFERENCES section (id) ON DELETE CASCADE,
    lang       text NOT NULL CHECK (lang IN ('en', 'fr')),
    text       text NOT NULL CHECK (text <> ''),  -- blank provisions have no row (DESIGN 3.4)
    embedding  public.vector(1536),
    PRIMARY KEY (section_id, lang)
);

-- Topics --------------------------------------------------------------------

CREATE TABLE topic_cell (
    topic        text NOT NULL,
    jurisdiction text NOT NULL REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    status       text NOT NULL CHECK (status IN ('confirmed', 'not_applicable', 'needs_read')),
    PRIMARY KEY (topic, jurisdiction)
);
CREATE INDEX topic_cell_jurisdiction_idx ON topic_cell (jurisdiction);

CREATE TABLE topic_cell_section (
    topic        text NOT NULL,
    jurisdiction text NOT NULL,
    section_id   text NOT NULL,
    PRIMARY KEY (topic, jurisdiction, section_id),
    FOREIGN KEY (topic, jurisdiction) REFERENCES topic_cell (topic, jurisdiction) ON DELETE CASCADE,
    FOREIGN KEY (section_id, jurisdiction) REFERENCES section (id, jurisdiction) ON DELETE RESTRICT
);
CREATE INDEX topic_cell_section_section_idx ON topic_cell_section (section_id, jurisdiction);

-- People, employers, places (D6) ---------------------------------------------

CREATE TABLE employer (
    id text PRIMARY KEY
);

CREATE TABLE employer_presence (
    employer_id    text NOT NULL REFERENCES employer (id) ON DELETE RESTRICT,
    jurisdiction   text NOT NULL REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    kind           text NOT NULL
        CHECK (kind IN ('residence', 'domicile', 'undertaking', 'head_office', 'office')),
    effective_from date NOT NULL,
    effective_to   date,
    PRIMARY KEY (employer_id, jurisdiction, kind, effective_from),
    CHECK (effective_to IS NULL OR effective_to > effective_from)
);
CREATE INDEX employer_presence_jurisdiction_idx ON employer_presence (jurisdiction);

CREATE TABLE person (
    id text PRIMARY KEY
);

CREATE TABLE person_residence (
    person_id      text NOT NULL REFERENCES person (id) ON DELETE RESTRICT,
    jurisdiction   text NOT NULL REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    kind           text NOT NULL CHECK (kind IN ('residence', 'domicile')),
    effective_from date NOT NULL,
    effective_to   date,
    PRIMARY KEY (person_id, kind, effective_from),
    CHECK (effective_to IS NULL OR effective_to > effective_from)
);
CREATE INDEX person_residence_jurisdiction_idx ON person_residence (jurisdiction);

CREATE TABLE location (
    id           text PRIMARY KEY,
    jurisdiction text NOT NULL REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    exists_from  date NOT NULL,
    exists_to    date,
    CHECK (exists_to IS NULL OR exists_to > exists_from)
);
CREATE INDEX location_jurisdiction_idx ON location (jurisdiction);

CREATE TABLE employment_event (
    id             text PRIMARY KEY,
    person_id      text NOT NULL REFERENCES person (id) ON DELETE RESTRICT,
    employer_id    text NOT NULL REFERENCES employer (id) ON DELETE RESTRICT,
    location_id    text NOT NULL REFERENCES location (id) ON DELETE RESTRICT,
    kind           text NOT NULL CHECK (kind IN ('hire', 'transfer')),
    federal_work   boolean,  -- null: the record does not say (DESIGN 3.1, review #38 B5)
    hired_in       text REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    effective_from date NOT NULL,
    effective_to   date,
    CHECK (effective_to IS NULL OR effective_to > effective_from),
    CHECK ((kind = 'hire') = (hired_in IS NOT NULL))
);
CREATE INDEX employment_event_person_idx ON employment_event (person_id, employer_id, location_id);
CREATE INDEX employment_event_employer_idx ON employment_event (employer_id);
CREATE INDEX employment_event_location_idx ON employment_event (location_id);
CREATE INDEX employment_event_hired_in_idx ON employment_event (hired_in);

-- Overlap triggers (DESIGN 3.3): no btree_gist on pgserver, so not exclusion constraints.

CREATE FUNCTION reject_employment_overlap() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
    -- A reversed interval is left to the CHECK constraint (daterange would raise first).
    IF NEW.effective_from IS NULL
       OR (NEW.effective_to IS NOT NULL AND NEW.effective_to <= NEW.effective_from) THEN
        RETURN NEW;
    END IF;
    IF EXISTS (
        SELECT 1 FROM employment_event e
        WHERE e.person_id = NEW.person_id AND e.employer_id = NEW.employer_id
          AND e.location_id = NEW.location_id AND e.id <> NEW.id
          AND daterange(e.effective_from, e.effective_to, '[)')
              && daterange(NEW.effective_from, NEW.effective_to, '[)')
    ) THEN
        RAISE EXCEPTION 'employment_event %: overlaps another interval for %/%/%',
            NEW.id, NEW.person_id, NEW.employer_id, NEW.location_id;
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION reject_residence_overlap() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
    -- A reversed interval is left to the CHECK constraint (daterange would raise first).
    IF NEW.effective_from IS NULL
       OR (NEW.effective_to IS NOT NULL AND NEW.effective_to <= NEW.effective_from) THEN
        RETURN NEW;
    END IF;
    IF EXISTS (
        SELECT 1 FROM person_residence r
        WHERE r.person_id = NEW.person_id AND r.kind = NEW.kind
          AND NOT (TG_OP = 'UPDATE' AND r.person_id = OLD.person_id
                   AND r.kind = OLD.kind AND r.effective_from = OLD.effective_from)
          AND daterange(r.effective_from, r.effective_to, '[)')
              && daterange(NEW.effective_from, NEW.effective_to, '[)')
    ) THEN
        RAISE EXCEPTION 'person_residence %/%: overlapping interval', NEW.person_id, NEW.kind;
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION reject_presence_overlap() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
    -- A reversed interval is left to the CHECK constraint (daterange would raise first).
    IF NEW.effective_from IS NULL
       OR (NEW.effective_to IS NOT NULL AND NEW.effective_to <= NEW.effective_from) THEN
        RETURN NEW;
    END IF;
    IF EXISTS (
        SELECT 1 FROM employer_presence p
        WHERE p.employer_id = NEW.employer_id AND p.kind = NEW.kind
          AND p.jurisdiction = NEW.jurisdiction
          AND NOT (TG_OP = 'UPDATE' AND p.employer_id = OLD.employer_id AND p.kind = OLD.kind
                   AND p.jurisdiction = OLD.jurisdiction
                   AND p.effective_from = OLD.effective_from)
          AND daterange(p.effective_from, p.effective_to, '[)')
              && daterange(NEW.effective_from, NEW.effective_to, '[)')
    ) THEN
        RAISE EXCEPTION 'employer_presence %/%/%: overlapping interval',
            NEW.employer_id, NEW.kind, NEW.jurisdiction;
    END IF;
    RETURN NEW;
END $$;

-- employment_event is append-only, except two one-time fills: closing an open
-- interval (effective_to null -> date) and recording an unknown federal status
-- (federal_work null -> true/false, review #38 B5). Nothing else may change.
CREATE FUNCTION employment_event_append_only() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
    IF TG_OP = 'UPDATE'
       AND (NEW.id, NEW.person_id, NEW.employer_id, NEW.location_id, NEW.kind,
            NEW.hired_in, NEW.effective_from)
           IS NOT DISTINCT FROM
           (OLD.id, OLD.person_id, OLD.employer_id, OLD.location_id, OLD.kind,
            OLD.hired_in, OLD.effective_from)
       AND (NEW.effective_to IS NOT DISTINCT FROM OLD.effective_to
            OR (OLD.effective_to IS NULL AND NEW.effective_to IS NOT NULL))
       AND (NEW.federal_work IS NOT DISTINCT FROM OLD.federal_work
            OR (OLD.federal_work IS NULL AND NEW.federal_work IS NOT NULL))
    THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'employment_event % is append-only (% refused)', OLD.id, TG_OP;
END $$;

CREATE TRIGGER employment_event_no_overlap BEFORE INSERT OR UPDATE ON employment_event
    FOR EACH ROW EXECUTE FUNCTION reject_employment_overlap();
CREATE TRIGGER employment_event_append_only BEFORE UPDATE OR DELETE ON employment_event
    FOR EACH ROW EXECUTE FUNCTION employment_event_append_only();

CREATE FUNCTION refuse_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only (TRUNCATE refused)', TG_TABLE_NAME;
END $$;

CREATE TRIGGER employment_event_no_truncate BEFORE TRUNCATE ON employment_event
    FOR EACH STATEMENT EXECUTE FUNCTION refuse_truncate();
CREATE TRIGGER person_residence_no_overlap BEFORE INSERT OR UPDATE ON person_residence
    FOR EACH ROW EXECUTE FUNCTION reject_residence_overlap();
CREATE TRIGGER employer_presence_no_overlap BEFORE INSERT OR UPDATE ON employer_presence
    FOR EACH ROW EXECUTE FUNCTION reject_presence_overlap();

-- Evaluation data -------------------------------------------------------------

CREATE TABLE question (
    id              text PRIMARY KEY,
    text            text NOT NULL,
    lang            text NOT NULL CHECK (lang IN ('en', 'fr')),
    tier            smallint NOT NULL CHECK (tier >= 1),
    person_id       text REFERENCES person (id) ON DELETE RESTRICT,
    employer_id     text REFERENCES employer (id) ON DELETE RESTRICT,
    jurisdiction    text REFERENCES jurisdiction (code) ON DELETE RESTRICT,
    topic           text,
    expected        text NOT NULL CHECK (expected IN ('answer', 'refusal')),
    expected_reason text REFERENCES reason_code (code) ON DELETE RESTRICT,
    probe_pair      text,
    UNIQUE (id, jurisdiction),
    CHECK ((expected = 'refusal') = (expected_reason IS NOT NULL)),
    CHECK ((person_id IS NULL) = (employer_id IS NULL)),
    CHECK ((jurisdiction IS NULL)
           = (expected_reason IS NOT DISTINCT FROM 'JURISDICTION_UNRESOLVED')),
    CHECK (expected_reason IS DISTINCT FROM 'JURISDICTION_UNRESOLVED' OR person_id IS NOT NULL)
);
CREATE INDEX question_person_idx ON question (person_id);
CREATE INDEX question_employer_idx ON question (employer_id);
CREATE INDEX question_jurisdiction_idx ON question (jurisdiction);
CREATE INDEX question_reason_idx ON question (expected_reason);

CREATE TABLE question_section (
    question_id  text NOT NULL,
    jurisdiction text NOT NULL,
    section_id   text NOT NULL,
    PRIMARY KEY (question_id, section_id),
    FOREIGN KEY (question_id, jurisdiction) REFERENCES question (id, jurisdiction) ON DELETE CASCADE,
    FOREIGN KEY (section_id, jurisdiction) REFERENCES section (id, jurisdiction) ON DELETE RESTRICT
);
CREATE INDEX question_section_question_idx ON question_section (question_id, jurisdiction);
CREATE INDEX question_section_section_idx ON question_section (section_id, jurisdiction);

CREATE TABLE question_scope (
    question_id   text NOT NULL REFERENCES question (id) ON DELETE CASCADE,
    instrument_id text NOT NULL REFERENCES instrument (id) ON DELETE RESTRICT,
    PRIMARY KEY (question_id, instrument_id)
);
CREATE INDEX question_scope_instrument_idx ON question_scope (instrument_id);

CREATE TABLE error_case (
    id            text PRIMARY KEY,
    instrument_id text NOT NULL REFERENCES instrument (id) ON DELETE RESTRICT,
    question_id   text NOT NULL REFERENCES question (id) ON DELETE RESTRICT,
    wrong_value   text NOT NULL,
    correct_value text NOT NULL,
    failure_class text NOT NULL CHECK (failure_class <> '')
);
CREATE INDEX error_case_instrument_idx ON error_case (instrument_id);
CREATE INDEX error_case_question_idx ON error_case (question_id);

-- Answers given, for trace replay (DESIGN 5.9). Append-only: a stored answer is evidence.

CREATE TABLE answer_trace (
    trace_id   uuid PRIMARY KEY,
    request    jsonb NOT NULL,
    outcome    jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION answer_trace_append_only() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
    RAISE EXCEPTION 'answer_trace % is append-only (% refused)', OLD.trace_id, TG_OP;
END $$;

CREATE TRIGGER answer_trace_append_only BEFORE UPDATE OR DELETE ON answer_trace
    FOR EACH ROW EXECUTE FUNCTION answer_trace_append_only();
CREATE TRIGGER answer_trace_no_truncate BEFORE TRUNCATE ON answer_trace
    FOR EACH STATEMENT EXECUTE FUNCTION refuse_truncate();

-- Row level security (D11, DESIGN 3.3): enabled with no policy on every table, so a
-- role that does not own the tables (the hosted database's Data API roles) sees no row.
-- The owner is not restricted (enabled, not forced). A new table needs its own line.

ALTER TABLE jurisdiction ENABLE ROW LEVEL SECURITY;
ALTER TABLE reason_code ENABLE ROW LEVEL SECURITY;
ALTER TABLE scope_rule ENABLE ROW LEVEL SECURITY;
ALTER TABLE instrument ENABLE ROW LEVEL SECURITY;
ALTER TABLE section ENABLE ROW LEVEL SECURITY;
ALTER TABLE section_text ENABLE ROW LEVEL SECURITY;
ALTER TABLE topic_cell ENABLE ROW LEVEL SECURITY;
ALTER TABLE topic_cell_section ENABLE ROW LEVEL SECURITY;
ALTER TABLE employer ENABLE ROW LEVEL SECURITY;
ALTER TABLE employer_presence ENABLE ROW LEVEL SECURITY;
ALTER TABLE person ENABLE ROW LEVEL SECURITY;
ALTER TABLE person_residence ENABLE ROW LEVEL SECURITY;
ALTER TABLE location ENABLE ROW LEVEL SECURITY;
ALTER TABLE employment_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE question ENABLE ROW LEVEL SECURITY;
ALTER TABLE question_section ENABLE ROW LEVEL SECURITY;
ALTER TABLE question_scope ENABLE ROW LEVEL SECURITY;
ALTER TABLE error_case ENABLE ROW LEVEL SECURITY;
ALTER TABLE answer_trace ENABLE ROW LEVEL SECURITY;

-- Hosted database (D11): Supabase's default privileges grant every new table in
-- public to its Data API roles, TRUNCATE included, which RLS does not cover.
-- Revoke them where those roles exist; elsewhere this does nothing.
DO $$
DECLARE api_role text;
BEGIN
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM %I', current_schema(), api_role);
        END IF;
    END LOOP;
END
$$;

-- Reference rows (tests/test_schema.py checks these; the checks package mirrors them) --

INSERT INTO jurisdiction (code, name, level) VALUES
    ('CA', 'Canada (federal)', 'federal'),
    ('CA-NL', 'Newfoundland and Labrador', 'provincial'),
    ('CA-PE', 'Prince Edward Island', 'provincial'),
    ('CA-NS', 'Nova Scotia', 'provincial'),
    ('CA-NB', 'New Brunswick', 'provincial'),
    ('CA-QC', 'Quebec', 'provincial'),
    ('CA-ON', 'Ontario', 'provincial'),
    ('CA-MB', 'Manitoba', 'provincial'),
    ('CA-SK', 'Saskatchewan', 'provincial'),
    ('CA-AB', 'Alberta', 'provincial'),
    ('CA-BC', 'British Columbia', 'provincial'),
    ('CA-YT', 'Yukon', 'territorial'),
    ('CA-NT', 'Northwest Territories', 'territorial'),
    ('CA-NU', 'Nunavut', 'territorial');

INSERT INTO reason_code (code) VALUES
    ('NO_SUPPORT'), ('NOT_APPLICABLE'), ('NOT_IN_FORCE'),
    ('CITATION_INVALID'), ('JURISDICTION_UNRESOLVED'), ('NOT_COVERED'),
    ('OUTSIDE_CONSOLIDATION');

INSERT INTO scope_rule (code, description) VALUES
    ('work_location', 'the work is performed in the jurisdiction (ESA 2000, s. 3(1))'),
    ('federal_work', 'employment on a federal work, undertaking or business (CLC, s. 167(1))'),
    ('qc_als_s2', 'Quebec test adding employer presence and worker domicile or residence (ALS, s. 2)'),
    ('sufficient_connection', 'sufficient connection between the employment and the province (BC ESA, s. 3(1); Branch interpretive guide, s. 3)'),
    ('place_of_work_ab', 'prototype: the work is performed in Alberta; the Code states no territorial test (AB ESC, s. 2(1))'),
    ('place_of_work_nb', 'prototype: the work is performed in New Brunswick; the Act names no place-of-work test (NB ESA, s. 2)');
