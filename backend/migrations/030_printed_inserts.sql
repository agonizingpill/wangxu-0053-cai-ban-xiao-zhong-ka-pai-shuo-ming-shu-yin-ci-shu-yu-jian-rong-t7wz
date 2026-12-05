CREATE TABLE press_inserts (
    case_code text PRIMARY KEY REFERENCES insert_cases(code),
    insert_ref text NOT NULL UNIQUE, print_run text NOT NULL REFERENCES press_runs(code),
    insert_instructions jsonb NOT NULL, approved_by text NOT NULL REFERENCES users(username)
);
