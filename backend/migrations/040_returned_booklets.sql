-- 退回小册（封面遗失）辨版流程：
--   returned_booklets      退册辨版案卷（一册一案）
--   booklet_page_copies    抄页记录（首抄 / 补抄 / 定版后迟到记录，全部留痕）
--   supplement_dispatches  辨版接口派出的补抄页（同案并发请求只派同一页，一案一行）
--   identification_events   判定与相冲退回的事件留痕（原判与相冲抄词长期保留）
--
-- 状态口径（returned_booklets.state）：
--   registered             已登记退册
--   copying                首抄页已收，尚待辨版派页
--   dispatched             辨版接口已派补抄页，等待补抄词
--   confirmed              定版：实抄词只吻合一版（原判）
--   pending_verification    待核：两页对不上 / 分不开，或定版后迟到抄词与原判相冲
CREATE TABLE returned_booklets (
    code text PRIMARY KEY,
    booklet text NOT NULL,
    state text NOT NULL DEFAULT 'copying'
        CHECK (state IN ('registered','copying','dispatched','confirmed','pending_verification')),
    note text,
    first_copy_id bigint,
    dispatch_id bigint,
    decided_edition text REFERENCES glossary_editions(code),
    decision jsonb,
    verdict jsonb,
    conflict jsonb,
    created_by text NOT NULL REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX returned_booklets_booklet_idx ON returned_booklets(booklet);
CREATE INDEX returned_booklets_state_idx ON returned_booklets(state);

CREATE TABLE booklet_page_copies (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    return_code text NOT NULL REFERENCES returned_booklets(code) ON DELETE CASCADE,
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    stage text NOT NULL DEFAULT 'first'
        CHECK (stage IN ('first','supplement','late','extra')),
    dispatch_id bigint,
    printed_page integer CHECK (printed_page IS NULL OR printed_page BETWEEN 1 AND 200),
    paragraph_ref text,
    words jsonb NOT NULL,
    word_text text,
    match_report jsonb NOT NULL DEFAULT '[]',
    candidate_editions jsonb NOT NULL DEFAULT '[]',
    is_conflicting boolean NOT NULL DEFAULT false,
    submitted_by text NOT NULL REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (return_code, ordinal)
);
CREATE INDEX booklet_page_copies_return_idx ON booklet_page_copies(return_code, id);

CREATE TABLE supplement_dispatches (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    return_code text NOT NULL UNIQUE REFERENCES returned_booklets(code) ON DELETE CASCADE,
    edition text NOT NULL REFERENCES glossary_editions(code),
    paragraph_ref text NOT NULL,
    printed_page integer NOT NULL CHECK (printed_page BETWEEN 1 AND 200),
    words jsonb NOT NULL,
    batch_count integer NOT NULL DEFAULT 0 CHECK (batch_count >= 0),
    candidates jsonb NOT NULL DEFAULT '[]',
    policy text NOT NULL DEFAULT 'batch_weighted_discrimination',
    sequence_no integer NOT NULL DEFAULT 1,
    exploration boolean NOT NULL DEFAULT false,
    request_ref text UNIQUE,
    dispatched_by text NOT NULL REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE identification_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    return_code text NOT NULL REFERENCES returned_booklets(code) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN (
        'registered','first_copy','dispatched','supplement_copy',
        'confirmed','pending','conflict_reopen','late_consistent')),
    edition text,
    copy_id bigint,
    detail jsonb NOT NULL DEFAULT '{}',
    actor text REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX identification_events_return_idx ON identification_events(return_code, id);

-- 常见资源名的只读别名视图：便于按不同接口口径核读同一批案卷。
CREATE OR REPLACE VIEW booklet_returns AS
    SELECT code, booklet, state, note, first_copy_id, dispatch_id,
           decided_edition, decision, verdict, conflict,
           created_by, created_at, updated_at
    FROM returned_booklets;

CREATE OR REPLACE VIEW booklet_identification_cases AS
    SELECT code AS case_code, booklet, state, decided_edition AS edition,
           decision, verdict, conflict, created_by, created_at, updated_at
    FROM returned_booklets;

CREATE OR REPLACE VIEW page_copy_records AS
    SELECT id, return_code, ordinal, stage, dispatch_id, printed_page,
           paragraph_ref, words, word_text, match_report, candidate_editions,
           is_conflicting, submitted_by, created_at
    FROM booklet_page_copies;

CREATE OR REPLACE VIEW copied_pages AS
    SELECT id, return_code, ordinal, stage, printed_page, paragraph_ref,
           words, is_conflicting, submitted_by, created_at
    FROM booklet_page_copies;

CREATE OR REPLACE VIEW supplement_copy_requests AS
    SELECT id, return_code, edition, paragraph_ref, printed_page, words,
           batch_count, candidates, policy, sequence_no, exploration,
           request_ref, dispatched_by, created_at
    FROM supplement_dispatches;

CREATE OR REPLACE VIEW page_dispatch_assignments AS
    SELECT id, return_code, edition AS edition_code, paragraph_ref AS ref,
           printed_page AS page, words, batch_count, candidates,
           dispatched_by, created_at
    FROM supplement_dispatches;
