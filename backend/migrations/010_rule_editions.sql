CREATE TABLE glossary_editions (
    code text PRIMARY KEY, booklet text NOT NULL,
    revision_no integer NOT NULL CHECK(revision_no>0), UNIQUE(booklet,revision_no)
);
CREATE TABLE edition_terms (
    edition text NOT NULL REFERENCES glossary_editions(code), word text NOT NULL,
    display_label text NOT NULL, meaning_code text NOT NULL,
    PRIMARY KEY(edition,word)
);
CREATE TABLE rule_paragraphs (
    edition text NOT NULL REFERENCES glossary_editions(code), ref text NOT NULL,
    printed_page integer NOT NULL CHECK(printed_page>0),
    PRIMARY KEY(edition,ref)
);
CREATE TABLE paragraph_words (
    edition text NOT NULL, paragraph text NOT NULL, word text NOT NULL,
    PRIMARY KEY(edition,paragraph,word),
    FOREIGN KEY(edition,paragraph) REFERENCES rule_paragraphs(edition,ref),
    FOREIGN KEY(edition,word) REFERENCES edition_terms(edition,word)
);
CREATE TABLE press_runs (
    code text PRIMARY KEY, edition text NOT NULL REFERENCES glossary_editions(code),
    press_ticket text NOT NULL UNIQUE
);
