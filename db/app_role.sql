-- The deployed page's database role (DESIGN 5.12, "Database role"; issue #84).
--
-- jrag_app reads the tables the Postgres adapter and the trace store query, appends to
-- answer_trace, and calls in_force_on. Nothing else: no UPDATE, DELETE or TRUNCATE, no INSERT
-- on a corpus or seed table, and no CREATE in any schema or of a schema. Row level security is
-- enabled with no policy on every table (db/schema.sql), so each table the role reads gets a
-- SELECT policy for it, and answer_trace an INSERT policy.
--
-- CREATE: the script revokes a direct CREATE grant on the schema it grants in. A privilege held
-- through PUBLIC cannot be revoked from one role, and revoking it from PUBLIC would change every
-- role on a shared database, so instead the script stops with an error if, after that revoke, the
-- role can still CREATE in any schema that exists then, or create schemas in the database.
-- PostgreSQL 15 and later give PUBLIC no CREATE on the public schema; earlier versions did.
-- Temporary tables are the one exception: PostgreSQL's default gives PUBLIC TEMPORARY on each
-- database, the script leaves that in place, and the role can create temporary tables, which
-- live in its session's own pg_temp schema and are dropped when the session ends.
--
-- An existing jrag_app keeps its attributes and its memberships (CREATE ROLE runs only when it is
-- absent), so the script stops with an error if it has SUPERUSER, BYPASSRLS, CREATEDB, CREATEROLE
-- or REPLICATION, or if it is a member of any role (a membership passes on that role's
-- privileges, which the grants below would not show).
--
-- The last block reads back what was granted, because a GRANT by a runner without grant option
-- only warns (a run by the wrong role would otherwise pass); it stops with an error if anything
-- is missing. USAGE on the schema and EXECUTE on in_force_on are read from jrag_app's own ACL
-- entry (aclexplode over pg_namespace.nspacl and pg_proc.proacl; a NULL ACL, defaults only,
-- counts as not granted), because PUBLIC can hold both and has_schema_privilege and
-- has_function_privilege pass through PUBLIC. Each table privilege is read with
-- has_table_privilege. What the check proves: jrag_app's own ACL entry holds USAGE and EXECUTE,
-- and the role holds each table privilege. What it does not prove: that a table privilege came
-- from this script's GRANT rather than from PUBLIC (has_table_privilege counts PUBLIC; the first
-- block rules out memberships), or anything outside the target schema's tables and in_force_on.
--
-- Scope: the revokes, the grants and "exactly" cover the target schema's tables and in_force_on
-- only. Apart from the CREATE check above, privileges an already-existing jrag_app holds in
-- other schemas, on sequences or other functions, through default privileges, or by owning
-- objects are not examined. The script is meant for a role it creates itself; the first hosted
-- run creates it.
--
-- Run as the table owner, after db/schema.sql, in the schema that holds the tables (the current
-- schema; public on the hosted database). Run the whole file as one transaction, so an error
-- rolls back every block: psql -v ON_ERROR_STOP=1 -1 -f db/app_role.sql, or the whole file sent
-- as one simple-query call (one string, no parameters). Those two forms are confirmed to run as
-- one transaction (PostgreSQL 17 docs, protocol-flow "Multiple Statements in a Simple Query" and
-- psql --single-transaction, read 13 Nov 2026); whether the provider's SQL editor runs a pasted
-- file as one transaction is not verified. Plain psql -f commits each block on its own, so a
-- later stop would leave the earlier blocks applied. Running it twice gives the same result: the
-- role is created only if absent, its table and function privileges here are revoked and granted
-- again, and each policy is dropped if present and created again.
--
-- The script sets no password. The owner sets it once in the database's SQL editor; it lives
-- only there and in the host's settings. Each hosted run is logged in docs/SCHEMA_RUNS.md.
--
-- tests/test_app_role.py checks read_tables and append_tables against the tables the queries
-- name, that the first block holds the membership stop, and that the last block's self-check
-- reads the ACL for USAGE and EXECUTE; tests/web/test_role_db.py checks the grants, the
-- policies, the refusals, every stop, the self-check on a normal run, that PUBLIC's USAGE and
-- EXECUTE satisfy has_*_privilege but not the ACL read, and a second run.

DO $$
DECLARE
    powers text;
    memberships text;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jrag_app') THEN
        CREATE ROLE jrag_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;
    SELECT concat_ws(', ', CASE WHEN rolsuper THEN 'superuser' END, CASE WHEN rolbypassrls THEN 'bypassrls' END,
                     CASE WHEN rolcreatedb THEN 'createdb' END, CASE WHEN rolcreaterole THEN 'createrole' END,
                     CASE WHEN rolreplication THEN 'replication' END)
      INTO powers FROM pg_roles WHERE rolname = 'jrag_app';
    IF powers <> '' THEN
        RAISE EXCEPTION 'jrag_app already exists with %; remove the attribute(s) and run again', powers;
    END IF;
    SELECT string_agg(granted.rolname, ', ' ORDER BY granted.rolname) INTO memberships
      FROM pg_auth_members m
      JOIN pg_roles granted ON granted.oid = m.roleid
      JOIN pg_roles app ON app.oid = m.member
     WHERE app.rolname = 'jrag_app';
    IF memberships IS NOT NULL THEN
        RAISE EXCEPTION 'jrag_app already exists as a member of %; revoke the membership(s) and run again', memberships;
    END IF;
END
$$;

DO $$
DECLARE
    target_schema text := current_schema();
    creatable text;
BEGIN
    EXECUTE format('REVOKE CREATE ON SCHEMA %I FROM jrag_app', target_schema);

    SELECT string_agg(nspname, ', ' ORDER BY nspname) INTO creatable FROM pg_namespace
     WHERE nspname !~ '^pg_(toast_)?temp_' AND has_schema_privilege('jrag_app', oid, 'CREATE');
    IF creatable IS NOT NULL THEN
        RAISE EXCEPTION 'jrag_app can still create objects in schema(s) % (through PUBLIC, a role it belongs to, or a direct grant there); revoke it and run again', creatable;
    END IF;
    IF has_database_privilege('jrag_app', current_database(), 'CREATE') THEN
        RAISE EXCEPTION 'jrag_app can create schemas in this database; revoke CREATE on the database and run again';
    END IF;
END
$$;

DO $$
DECLARE
    read_tables text[] := ARRAY['answer_trace', 'employer_presence', 'employment_event', 'instrument',
                                'location', 'person_residence', 'section', 'section_text',
                                'topic_cell', 'topic_cell_section'];
    append_tables text[] := ARRAY['answer_trace'];
    target_schema text := current_schema();
    target_table text;
    in_force_fn text := format('%I.in_force_on(date, date, date)', current_schema());
    missing text[] := '{}';
BEGIN
    -- Start from nothing on this schema's tables and in_force_on, so the grants below are
    -- exactly the role's grants there (nothing else is examined; see the header).
    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM jrag_app', target_schema);
    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM jrag_app', in_force_fn);

    EXECUTE format('GRANT USAGE ON SCHEMA %I TO jrag_app', target_schema);
    -- Every retrieval query calls it (D1).
    EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO jrag_app', in_force_fn);

    FOREACH target_table IN ARRAY read_tables LOOP
        EXECUTE format('GRANT SELECT ON %I.%I TO jrag_app', target_schema, target_table);
        EXECUTE format('DROP POLICY IF EXISTS jrag_app_read ON %I.%I', target_schema, target_table);
        EXECUTE format('CREATE POLICY jrag_app_read ON %I.%I FOR SELECT TO jrag_app USING (true)',
                       target_schema, target_table);
    END LOOP;

    -- Append-only: the trigger of DESIGN 5.9 still refuses UPDATE, DELETE and TRUNCATE.
    FOREACH target_table IN ARRAY append_tables LOOP
        EXECUTE format('GRANT INSERT ON %I.%I TO jrag_app', target_schema, target_table);
        EXECUTE format('DROP POLICY IF EXISTS jrag_app_append ON %I.%I', target_schema, target_table);
        EXECUTE format('CREATE POLICY jrag_app_append ON %I.%I FOR INSERT TO jrag_app WITH CHECK (true)',
                       target_schema, target_table);
    END LOOP;

    -- Self-check: a GRANT by a runner without grant option warns and grants nothing. USAGE and
    -- EXECUTE are read from jrag_app's own ACL entry, because PUBLIC can hold both (a NULL ACL,
    -- defaults only, gives aclexplode no rows and so counts as not granted).
    IF NOT EXISTS (SELECT 1 FROM pg_namespace n, aclexplode(n.nspacl) a
                    WHERE n.nspname = target_schema AND a.grantee = 'jrag_app'::regrole::oid
                      AND a.privilege_type = 'USAGE') THEN
        missing := missing || format('USAGE on schema %I', target_schema);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_proc p, aclexplode(p.proacl) a
                    WHERE p.oid = in_force_fn::regprocedure AND a.grantee = 'jrag_app'::regrole::oid
                      AND a.privilege_type = 'EXECUTE') THEN
        missing := missing || format('EXECUTE on %s', in_force_fn);
    END IF;
    FOREACH target_table IN ARRAY read_tables LOOP
        IF NOT has_table_privilege('jrag_app', format('%I.%I', target_schema, target_table), 'SELECT') THEN
            missing := missing || format('SELECT on %I.%I', target_schema, target_table);
        END IF;
    END LOOP;
    FOREACH target_table IN ARRAY append_tables LOOP
        IF NOT has_table_privilege('jrag_app', format('%I.%I', target_schema, target_table), 'INSERT') THEN
            missing := missing || format('INSERT on %I.%I', target_schema, target_table);
        END IF;
    END LOOP;
    IF cardinality(missing) > 0 THEN
        RAISE EXCEPTION 'jrag_app does not hold %; run the script as the owner of the tables', array_to_string(missing, ', ');
    END IF;
END
$$;
