CREATE TABLE insert_cases (
    code text PRIMARY KEY, run text NOT NULL REFERENCES press_runs(code),
    evidence_edition text NOT NULL REFERENCES glossary_editions(code),
    old_word text NOT NULL, replacement text NOT NULL,
    state text NOT NULL DEFAULT 'mining' CHECK(state IN ('mining','review','issued')),
    CHECK(old_word<>replacement)
);
CREATE TABLE mined_rules (
    case_code text PRIMARY KEY REFERENCES insert_cases(code),
    scanned_sections integer NOT NULL CHECK(scanned_sections>=4),
    associations jsonb NOT NULL, input_digest text NOT NULL CHECK(length(input_digest)=64)
);
CREATE TABLE affected_passages (
    case_code text NOT NULL REFERENCES insert_cases(code),
    edition text NOT NULL, paragraph text NOT NULL, expected_page integer NOT NULL,
    proof_ticket text UNIQUE, checked_page integer, checked_by text REFERENCES users(username),
    PRIMARY KEY(case_code,paragraph),
    FOREIGN KEY(edition,paragraph) REFERENCES rule_paragraphs(edition,ref)
);
CREATE TABLE sense_conflicts (
    case_code text NOT NULL REFERENCES insert_cases(code), word text NOT NULL,
    earlier_meaning text NOT NULL, printed_meaning text NOT NULL,
    explicit_wording text, verified_by text REFERENCES users(username),
    PRIMARY KEY(case_code,word), CHECK(earlier_meaning<>printed_meaning)
);
