"""Returned coverless booklets: transcription, discriminating-page dispatch and verdict.

A returned booklet has lost its cover, so its edition is unknown.  The clerk
first transcribes one page (``booklet_page_copies``).  When that page cannot
separate the editions of the same booklet, the 辨版 interface
(``claim_dispatch``) picks one registered folio from the booklet's editions for
a supplementary transcription.  The pick balances two goals:

* editions with more registered press runs (``press_runs``) are favoured in the
  deterministic ranking, because more batches mean more printed copies in the
  returned stream;
* a per-booklet exploration turn every third dispatch probes the coldest
  edition that still has a separating page, so obscure editions keep a chance.

The actually copied words must agree with exactly one edition across the two
pages before the case is finalised (``confirmed`` / 定版).  If the two pages
cannot be matched to one edition (``pages_do_not_match``) or still leave two or
more editions inseparable (``edition_not_separated``), the case is held
``pending_verification`` (待核).

Two clerks requesting the supplementary page for the same case at the same
time receive the very same page: the return row is locked first and
``supplement_dispatches.return_code`` is UNIQUE as the backstop.  After
finalisation, a late copy record that contradicts the original verdict reopens
the case to 待核 while the original decision (``decision`` /
``decided_edition``) and the conflicting words (``conflict`` and the copy row)
are preserved.
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import paragraph_index

# --- 状态词表（同时在响应里给出英文状态与中文口径） -------------------------
STATE_REGISTERED = "registered"                    # 已登记退册
STATE_COPYING = "copying"                          # 首抄已收，待辨版
STATE_DISPATCHED = "dispatched"                    # 补抄页已派，待补抄
STATE_CONFIRMED = "confirmed"                      # 定版
STATE_PENDING = "pending_verification"             # 待核

STATE_LABELS = {
    STATE_REGISTERED: "已登记",
    STATE_COPYING: "首抄已收·待辨版",
    STATE_DISPATCHED: "补抄页已派·待补抄",
    STATE_CONFIRMED: "已定版",
    STATE_PENDING: "待核",
}

POLICY = "batch_weighted_discrimination"
# 每本小册每 EXPLORE_STRIDE 次派页留一个冷门版探查轮，保证冷门版有机会被认出。
EXPLORE_STRIDE = 3

_RETURN_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
_TOKEN_OK = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,35}$")


# --- 输入模型：兼容 words / copied_words / tokens / text 等常见载荷名 -------
class RegisterInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    booklet: str | None = None
    booklet_code: str | None = None
    note: str | None = None
    # 允许登记时一并交首抄页
    words: list[str] | str | None = None
    copied_words: list[str] | str | None = None
    copy_words: list[str] | str | None = None
    word_list: list[str] | str | None = None
    tokens: list[str] | str | None = None
    text: str | None = None
    copied_text: str | None = None
    raw_text: str | None = None
    printed_page: int | None = Field(default=None, ge=1, le=200)
    page: int | None = Field(default=None, ge=1, le=200)
    actual_page: int | None = Field(default=None, ge=1, le=200)
    paragraph_ref: str | None = None
    ref: str | None = None
    paragraph: str | None = None


class CopyInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    words: list[str] | str | None = None
    copied_words: list[str] | str | None = None
    copy_words: list[str] | str | None = None
    word_list: list[str] | str | None = None
    tokens: list[str] | str | None = None
    text: str | None = None
    copied_text: str | None = None
    raw_text: str | None = None
    printed_page: int | None = Field(default=None, ge=1, le=200)
    page: int | None = Field(default=None, ge=1, le=200)
    actual_page: int | None = Field(default=None, ge=1, le=200)
    paragraph_ref: str | None = None
    ref: str | None = None
    paragraph: str | None = None
    request_ref: str | None = None
    claim_ref: str | None = None


class DispatchInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_ref: str | None = None
    claim_ref: str | None = None
    strategy: str | None = None
    policy: str | None = None


class DiscriminateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    return_code: str | None = None
    return_id: str | None = None
    booklet_return: str | None = None
    case_code: str | None = None
    request_ref: str | None = None
    claim_ref: str | None = None


def _tokens(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return _TOKEN_RE.findall(value)
    if isinstance(value, (list, tuple, set)):
        out: list[str] = []
        for item in value:
            if isinstance(item, str):
                out.extend(_TOKEN_RE.findall(item))
            elif item is not None:
                out.append(str(item))
        return out
    return [str(value)]


def normalize_words(body: BaseModel) -> list[str]:
    """Collect every accepted word payload, uppercase and de-duplicate."""
    raw: list[str] = []
    for field_name in ("words", "copied_words", "copy_words", "word_list", "tokens",
                       "text", "copied_text", "raw_text"):
        raw.extend(_tokens(getattr(body, field_name, None)))
    words: list[str] = []
    seen: set[str] = set()
    for token in raw:
        word = token.strip().upper()
        if not word:
            continue
        if not _TOKEN_OK.fullmatch(word):
            raise DomainError(422, f"Copied token is not a valid rulebook word code: {token}")
        if word not in seen:
            seen.add(word)
            words.append(word)
    if not words:
        raise DomainError(422, "The copied page must contain at least one word")
    return sorted(words)


def effective_page(body: BaseModel) -> int | None:
    for field_name in ("printed_page", "page", "actual_page"):
        value = getattr(body, field_name, None)
        if value is not None:
            return int(value)
    return None


def effective_ref(body: BaseModel) -> str | None:
    for field_name in ("paragraph_ref", "ref", "paragraph"):
        value = getattr(body, field_name, None)
        if value:
            return str(value)
    return None


# --- 读取与索引 -------------------------------------------------------------
def fetch_return(conn, code: str, *, lock: bool = False) -> dict:
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute("SELECT * FROM returned_booklets WHERE code=%s" + suffix, (code,)).fetchone()
    if row is None:
        raise DomainError(404, f"Returned booklet case {code} was not registered")
    return row


def list_returns(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM returned_booklets ORDER BY created_at DESC, code DESC"
    ).fetchall()
    return [_summary(row) for row in rows]


def _summary(row: dict) -> dict:
    return {
        "code": row["code"],
        "booklet": row["booklet"],
        "state": row["state"],
        "status": row["state"],
        "phase": row["state"],
        "state_label": STATE_LABELS.get(row["state"], row["state"]),
        "decided_edition": row["decided_edition"],
        "confirmed_edition": row["decided_edition"],
        "dispatch_id": row["dispatch_id"],
        "first_copy_id": row["first_copy_id"],
        "pending_verification": row["state"] == STATE_PENDING,
        "confirmed": row["state"] == STATE_CONFIRMED,
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def booklet_index(conn, booklet: str) -> dict[str, dict]:
    """All editions of one booklet with registered press-batch counts and pages."""
    editions = conn.execute(
        "SELECT code, booklet, revision_no FROM glossary_editions "
        "WHERE booklet=%s ORDER BY revision_no, code",
        (booklet,),
    ).fetchall()
    if not editions:
        raise DomainError(404, f"No edition is registered for booklet {booklet}")
    index: dict[str, dict] = {}
    for edition in editions:
        code = edition["code"]
        batch_count = conn.execute(
            "SELECT count(*) AS n FROM press_runs WHERE edition=%s", (code,)
        ).fetchone()["n"]
        pages = []
        for section in paragraph_index.transactions(conn, code):
            words = sorted(section["words"])
            pages.append({
                "ref": section["ref"],
                "printed_page": section["printed_page"],
                "words": words,
                "word_set": set(words),
            })
        index[code] = {"edition": edition, "batch_count": int(batch_count), "pages": pages}
    return index


def match_copy(index: dict[str, dict], words: list[str], page_hint: int | None):
    """Exact word-set agreement between one copied page and registered folios."""
    wanted = set(words)
    report: list[dict] = []
    for edition_code, data in index.items():
        for page in data["pages"]:
            if page_hint is not None and page["printed_page"] != page_hint:
                continue
            if page["word_set"] == wanted:
                report.append({
                    "edition": edition_code,
                    "edition_code": edition_code,
                    "paragraph_ref": page["ref"],
                    "ref": page["ref"],
                    "printed_page": page["printed_page"],
                    "page": page["printed_page"],
                    "match": "exact",
                })
    editions = sorted({item["edition"] for item in report})
    return report, editions


def _folio_units(index: dict[str, dict], editions: set[str], printed_page: int):
    units = []
    for edition_code in sorted(editions):
        for page in index[edition_code]["pages"]:
            if page["printed_page"] == printed_page:
                units.append((edition_code, page))
    return units


def _pair_separation(units) -> float:
    """Fraction of folio pairs at one page number whose word signatures differ."""
    total = len(units) * (len(units) - 1) / 2
    if total == 0:
        return 0.0
    groups: dict[tuple[str, ...], int] = {}
    for _edition, page in units:
        signature = tuple(page["words"])
        groups[signature] = groups.get(signature, 0) + 1
    same_pairs = sum(n * (n - 1) / 2 for n in groups.values())
    return round((total - same_pairs) / total, 6)


def build_candidates(index: dict[str, dict], plausible: set[str]):
    candidates: list[dict] = []
    for edition_code, data in index.items():
        batch_count = data["batch_count"]
        for page in data["pages"]:
            units = _folio_units(index, plausible, page["printed_page"])
            separation = _pair_separation(units)
            candidates.append({
                "edition": edition_code,
                "edition_code": edition_code,
                "paragraph_ref": page["ref"],
                "ref": page["ref"],
                "printed_page": page["printed_page"],
                "page": page["printed_page"],
                "folio": page["printed_page"],
                "words": page["words"],
                "batch_count": batch_count,
                "edition_batch_count": batch_count,
                "cold": batch_count == 0,
                "discrimination": separation,
                "separation": separation,
                "discriminates": separation > 0,
                "plausible": edition_code in plausible,
            })
    ranked = sorted(
        candidates,
        key=lambda c: (
            0 if c["discriminates"] else 1,
            -c["discrimination"],
            -c["batch_count"],
            c["printed_page"],
            c["edition"],
            c["paragraph_ref"],
        ),
    )
    return candidates, ranked


def select_page(conn, ret: dict, index: dict[str, dict], first_copy: dict | None):
    """Pick the supplementary folio: batch-weighted ranking plus cold rotation."""
    booklet = ret["booklet"]
    # 同册派页序号需要跨案件确定；事务级咨询锁把同册的轮转串行化。
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)",
                 (f"returned-booklet-dispatch:{booklet}",))
    prior = conn.execute(
        "SELECT count(*) AS n FROM supplement_dispatches d "
        "JOIN returned_booklets r ON r.code=d.return_code WHERE r.booklet=%s",
        (booklet,),
    ).fetchone()["n"]
    sequence = int(prior) + 1

    plausible: set[str] = set()
    if first_copy is not None:
        _report, editions = match_copy(
            index, first_copy["words"], first_copy.get("printed_page"),
        )
        plausible = set(editions)
    if not plausible:
        # 首抄词未吻到任何登记页时，不预先排除任何版。
        plausible = set(index.keys())

    candidates, ranked = build_candidates(index, plausible)
    exploration_turn = (sequence % EXPLORE_STRIDE == 0)
    chosen = None
    reason = "batch_weighted_discrimination"
    exploration = False

    if exploration_turn:
        cold_options = [c for c in ranked if c["cold"] and c["discriminates"] and c["plausible"]]
        if cold_options:
            chosen = cold_options[0]
            reason = "cold_edition_exploration"
            exploration = True

    if chosen is None:
        preferred = [c for c in ranked if c["plausible"]] or ranked
        separating = [c for c in preferred if c["discriminates"]]
        chosen = (separating or preferred)[0]

    chosen = {**chosen, "sequence_no": sequence, "exploration": exploration, "selection_reason": reason}
    return chosen, candidates, sequence, reason


# --- 事件与视图 -------------------------------------------------------------
def _event(conn, code: str, kind: str, *, edition: str | None = None,
           copy_id: int | None = None, detail: dict | None = None, actor: str | None = None):
    return conn.execute(
        "INSERT INTO identification_events(return_code,kind,edition,copy_id,detail,actor) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, kind, edition, copy_id, Jsonb(detail or {}), actor),
    ).fetchone()


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _flat_dispatch(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "return_code": row["return_code"],
        "dispatch_id": row["id"],
        "edition": row["edition"],
        "edition_code": row["edition"],
        "paragraph_ref": row["paragraph_ref"],
        "ref": row["paragraph_ref"],
        "printed_page": row["printed_page"],
        "page": row["printed_page"],
        "folio": row["printed_page"],
        "words": row["words"],
        "batch_count": row["batch_count"],
        "edition_batch_count": row["batch_count"],
        "candidates": row["candidates"],
        "options": row["candidates"],
        "policy": row["policy"],
        "sequence_no": row["sequence_no"],
        "exploration": row["exploration"],
        "request_ref": row["request_ref"],
        "dispatched_by": row["dispatched_by"],
        "created_at": _iso(row["created_at"]),
    }


def _copy_row(row: dict) -> dict:
    return {
        **row,
        "copy_id": row["id"],
        "copied_words": row["words"],
        "words": row["words"],
    }


def build_view(conn, code: str) -> dict:
    ret = fetch_return(conn, code)
    copies = conn.execute(
        "SELECT * FROM booklet_page_copies WHERE return_code=%s ORDER BY ordinal, id", (code,),
    ).fetchall()
    dispatch = conn.execute(
        "SELECT * FROM supplement_dispatches WHERE return_code=%s", (code,),
    ).fetchone()
    events = conn.execute(
        "SELECT * FROM identification_events WHERE return_code=%s ORDER BY id", (code,),
    ).fetchall()
    conflict_copy = None
    conflict = ret["conflict"]
    if conflict and conflict.get("conflicting_copy_id"):
        conflict_copy = conn.execute(
            "SELECT * FROM booklet_page_copies WHERE id=%s", (conflict["conflicting_copy_id"],),
        ).fetchone()
    batch_counts = {
        row["code"]: int(row["n"])
        for row in conn.execute(
            "SELECT e.code AS code, count(r.code) AS n FROM glossary_editions e "
            "LEFT JOIN press_runs r ON r.edition=e.code WHERE e.booklet=%s "
            "GROUP BY e.code ORDER BY e.code", (ret["booklet"],),
        ).fetchall()
    }
    copies_out = [_copy_row(row) for row in copies]
    return {
        "code": code,
        "return": ret,
        "case": ret,
        "returned_booklet": ret,
        "booklet": ret["booklet"],
        "state": ret["state"],
        "status": ret["state"],
        "phase": ret["state"],
        "state_label": STATE_LABELS.get(ret["state"], ret["state"]),
        "pending_verification": ret["state"] == STATE_PENDING,
        "confirmed": ret["state"] == STATE_CONFIRMED,
        "identified": ret["state"] == STATE_CONFIRMED,
        "decided_edition": ret["decided_edition"],
        "confirmed_edition": ret["decided_edition"],
        "decision": ret["decision"],
        "original_decision": ret["decision"],
        "verdict": ret["verdict"],
        "conflict": conflict,
        "conflicting_copy": _copy_row(conflict_copy) if conflict_copy else None,
        "copies": copies_out,
        "copy_records": copies_out,
        "page_copies": copies_out,
        "transcripts": copies_out,
        "records": copies_out,
        "dispatch": dispatch,
        "assignment": dispatch,
        "dispatched_page": _flat_dispatch(dispatch),
        "events": events,
        "edition_batch_counts": batch_counts,
    }


# --- 登记 -------------------------------------------------------------------
def register(conn, data: RegisterInput, actor: str) -> dict:
    code = (data.code or f"RET-{uuid.uuid4().hex[:10].upper()}").strip()
    if not _RETURN_CODE_RE.fullmatch(code):
        raise DomainError(422, "Returned booklet code must be 1-64 letters, digits, '-' or '_'")
    booklet = (data.booklet or data.booklet_code or "").strip()
    if not booklet:
        raise DomainError(422, "booklet is required")
    booklet_index(conn, booklet)  # 同册必须至少登记一个版
    if conn.execute("SELECT 1 FROM returned_booklets WHERE code=%s", (code,)).fetchone():
        raise DomainError(409, f"Returned booklet case {code} already registered")
    row = conn.execute(
        "INSERT INTO returned_booklets(code,booklet,state,note,created_by) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (code, booklet, STATE_REGISTERED, data.note, actor),
    ).fetchone()
    _event(conn, code, "registered", actor=actor,
           detail={"booklet": booklet, "note": data.note})
    view = build_view(conn, code)
    # 登记时可顺带交首抄页，形成完整的“先抄一页”。
    if any(getattr(data, name, None) not in (None, [], "")
           for name in ("words", "copied_words", "copy_words", "word_list", "tokens",
                        "text", "copied_text", "raw_text")):
        record_copy(conn, code, data, actor)
        view = build_view(conn, code)
    view["registered"] = row
    return view


# --- 抄页提交与判定 ----------------------------------------------------------
def _insert_copy(conn, code: str, ordinal: int, stage: str, words: list[str],
                 body: CopyInput | RegisterInput, match_report: list[dict],
                 candidate_editions: list[str], match_page: int | None,
                 dispatch_id: int | None, actor: str) -> dict:
    word_text = None
    for name in ("text", "copied_text", "raw_text"):
        value = getattr(body, name, None)
        if isinstance(value, str) and value.strip():
            word_text = value.strip()
            break
    row = conn.execute(
        "INSERT INTO booklet_page_copies "
        "(return_code,ordinal,stage,dispatch_id,printed_page,paragraph_ref,words,word_text,"
        "match_report,candidate_editions,submitted_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, ordinal, stage, dispatch_id, match_page, effective_ref(body),
         Jsonb(words), word_text, Jsonb(match_report), Jsonb(candidate_editions), actor),
    ).fetchone()
    return row


def _confirm(conn, ret: dict, edition: str, copies: list[dict], verdict: dict, actor: str):
    first = copies[0]
    supplement = copies[-1]
    decision = {
        "edition": edition,
        "rule": "copied_words_match_exactly_one_edition",
        "first_copy_id": first["id"],
        "supplement_copy_id": supplement["id"],
        "first_words": first["words"],
        "supplement_words": supplement["words"],
        "confirmed_by": actor,
    }
    conn.execute(
        "UPDATE returned_booklets SET state=%s, decided_edition=%s, decision=%s, verdict=%s, "
        "updated_at=now() WHERE code=%s",
        (STATE_CONFIRMED, edition, Jsonb(decision), Jsonb(verdict), ret["code"]),
    )
    _event(conn, ret["code"], "confirmed", edition=edition, copy_id=supplement["id"],
          detail={"decision": decision}, actor=actor)


def _hold_pending(conn, ret: dict, reason: str, verdict: dict, actor: str, *, event_kind: str = "pending"):
    verdict = {**verdict, "reason": reason}
    conn.execute(
        "UPDATE returned_booklets SET state=%s, verdict=%s, updated_at=now() WHERE code=%s",
        (STATE_PENDING, Jsonb(verdict), ret["code"]),
    )
    _event(conn, ret["code"], event_kind, detail={"reason": reason, **verdict}, actor=actor)


def record_copy(conn, code: str, body: CopyInput | RegisterInput, actor: str) -> dict:
    ret = fetch_return(conn, code, lock=True)
    words = normalize_words(body)
    page_hint = effective_page(body)
    copies = conn.execute(
        "SELECT * FROM booklet_page_copies WHERE return_code=%s ORDER BY ordinal, id", (code,),
    ).fetchall()
    dispatch = conn.execute(
        "SELECT * FROM supplement_dispatches WHERE return_code=%s", (code,),
    ).fetchone()

    ordinal = (max((c["ordinal"] for c in copies), default=0)) + 1
    has_supplement = any(c["stage"] == "supplement" for c in copies)
    if not copies:
        stage = "first"
    elif dispatch is not None and not has_supplement:
        stage = "supplement"
    elif ret["state"] == STATE_CONFIRMED:
        stage = "late"
    else:
        stage = "extra"

    # 补抄/迟到记录抄的是派页指定的那一folio；客户端未显式给页时以派页为准。
    match_page = page_hint
    if stage in ("supplement", "late") and dispatch is not None and match_page is None:
        match_page = dispatch["printed_page"]

    index = booklet_index(conn, ret["booklet"])
    report, candidate_editions = match_copy(index, words, match_page)
    copy_row = _insert_copy(
        conn, code, ordinal, stage, words, body, report, candidate_editions,
        match_page, dispatch["id"] if dispatch else None, actor,
    )

    if stage == "first":
        conn.execute(
            "UPDATE returned_booklets SET state=%s, first_copy_id=%s, verdict=%s, updated_at=now() "
            "WHERE code=%s",
            (STATE_COPYING, copy_row["id"],
             Jsonb({"stage": "first", "candidate_editions": candidate_editions,
                    "match_report": report, "can_dispatch": True,
                    "ambiguous": len(candidate_editions) != 1}),
             code),
        )
        _event(conn, code, "first_copy", copy_id=copy_row["id"], actor=actor,
               detail={"words": words, "printed_page": match_page,
                       "candidate_editions": candidate_editions})

    elif stage == "supplement":
        first = copies[0]
        first_editions = set(first["candidate_editions"] or [])
        second_editions = set(candidate_editions)
        joint = sorted(first_editions & second_editions)
        verdict = {
            "stage": "supplement",
            "first_copy_id": first["id"],
            "supplement_copy_id": copy_row["id"],
            "first_candidate_editions": sorted(first_editions),
            "supplement_candidate_editions": candidate_editions,
            "joint_editions": joint,
            "dispatch": _flat_dispatch(dispatch),
        }
        if len(joint) == 1:
            _confirm(conn, ret, joint[0], [first, copy_row], verdict, actor)
        elif len(joint) == 0:
            _hold_pending(conn, ret, "pages_do_not_match", verdict, actor)
        else:
            _hold_pending(conn, ret, "edition_not_separated", verdict, actor)
        _event(conn, code, "supplement_copy", copy_id=copy_row["id"], actor=actor,
               detail={"words": words, "candidate_editions": candidate_editions,
                       "joint_editions": joint})

    elif stage == "late":
        _handle_late(conn, ret, copy_row, copies, candidate_editions, report, actor)

    else:
        # 待核之后的额外抄页：留痕并刷新匹配诊断，但不自动改判（人工核版口径）。
        conn.execute(
            "UPDATE returned_booklets SET verdict=%s, updated_at=now() WHERE code=%s",
            (Jsonb({"stage": "extra", "copy_id": copy_row["id"],
                    "candidate_editions": candidate_editions, "match_report": report}), code),
        )
        _event(conn, code, "supplement_copy",
               copy_id=copy_row["id"], actor=actor,
               detail={"stage": "extra", "candidate_editions": candidate_editions})

    return build_view(conn, code)


def _handle_late(conn, ret: dict, late_copy: dict, prior_copies: list[dict],
                 late_editions: list[str], late_report: list[dict], actor: str):
    """A post-finalisation record that contradicts 原判 reopens to 待核, preserving both."""
    original_edition = ret["decided_edition"]
    consistent = (original_edition is not None and late_editions == [original_edition])
    if consistent:
        # 两名店员抄同一页且词一致：迟到记录与原判不相冲，定版保持。
        conn.execute(
            "UPDATE booklet_page_copies SET is_conflicting=false WHERE id=%s", (late_copy["id"],),
        )
        _event(conn, ret["code"], "late_consistent", edition=original_edition,
               copy_id=late_copy["id"], actor=actor,
               detail={"candidate_editions": late_editions})
        return

    if not late_editions:
        reason = "late_copy_pages_do_not_match"
    elif original_edition not in late_editions:
        reason = "late_copy_implies_another_edition"
    else:
        reason = "late_copy_leaves_editions_inseparable"
    conflict = {
        "reason": reason,
        "original_edition": original_edition,
        "original_decision": ret["decision"],
        "conflicting_copy_id": late_copy["id"],
        "conflicting_words": late_copy["words"],
        "conflicting_printed_page": late_copy["printed_page"],
        "competing_editions": late_editions,
        "match_report": late_report,
        "reported_by": late_copy["submitted_by"],
        "reported_at": late_copy["created_at"].isoformat() if hasattr(late_copy["created_at"], "isoformat")
        else str(late_copy["created_at"]),
    }
    conn.execute(
        "UPDATE booklet_page_copies SET is_conflicting=true WHERE id=%s", (late_copy["id"],),
    )
    conn.execute(
        "UPDATE returned_booklets SET state=%s, conflict=%s, verdict=%s, updated_at=now() "
        "WHERE code=%s",
        (STATE_PENDING, Jsonb(conflict),
         Jsonb({"stage": "late_conflict", "reason": reason, "joint_editions": late_editions}),
         ret["code"]),
    )
    # 注意：decided_edition 与 decision（原判）刻意保留，不被相冲记录覆盖。
    _event(conn, ret["code"], "conflict_reopen", edition=original_edition,
           copy_id=late_copy["id"], actor=actor, detail=conflict)


# --- 辨版接口：派页（并发同案只派同一页） ------------------------------------
def claim_dispatch(conn, code: str, body: DispatchInput | DiscriminateRequest | None,
                   actor: str) -> dict:
    ret = fetch_return(conn, code, lock=True)
    existing = conn.execute(
        "SELECT * FROM supplement_dispatches WHERE return_code=%s", (code,),
    ).fetchone()
    if existing is not None:
        payload = _flat_dispatch(existing)
        payload.update({"replayed": True, "deduplicated": True, "same_page": True,
                        "already_dispatched": True,
                        "state": ret["state"], "state_label": STATE_LABELS.get(ret["state"])})
        return payload

    request_ref = (getattr(body, "request_ref", None) or getattr(body, "claim_ref", None)
                   if body is not None else None)
    if request_ref:
        bound = conn.execute(
            "SELECT return_code FROM supplement_dispatches WHERE request_ref=%s", (request_ref,),
        ).fetchone()
        if bound is not None and bound["return_code"] != code:
            raise DomainError(409, "request_ref is already bound to another returned booklet")

    copies = conn.execute(
        "SELECT * FROM booklet_page_copies WHERE return_code=%s ORDER BY ordinal, id", (code,),
    ).fetchall()
    first_copy = copies[0] if copies else None
    index = booklet_index(conn, ret["booklet"])
    chosen, candidates, sequence, reason = select_page(conn, ret, index, first_copy)

    row = conn.execute(
        "INSERT INTO supplement_dispatches "
        "(return_code,edition,paragraph_ref,printed_page,words,batch_count,candidates,policy,"
        "sequence_no,exploration,request_ref,dispatched_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, chosen["edition"], chosen["paragraph_ref"], chosen["printed_page"],
         Jsonb(chosen["words"]), int(chosen["batch_count"]), Jsonb(candidates), POLICY,
         sequence, bool(chosen["exploration"]), request_ref, actor),
    ).fetchone()
    conn.execute(
        "UPDATE returned_booklets SET state=%s, dispatch_id=%s, updated_at=now() WHERE code=%s",
        (STATE_DISPATCHED, row["id"], code),
    )
    _event(conn, code, "dispatched", edition=row["edition"],
           detail={"dispatch_id": row["id"], "printed_page": row["printed_page"],
                   "paragraph_ref": row["paragraph_ref"], "sequence_no": sequence,
                   "exploration": bool(chosen["exploration"]), "reason": reason,
                   "candidate_count": len(candidates)},
           actor=actor)
    payload = _flat_dispatch(row)
    payload.update({"replayed": False, "deduplicated": False, "same_page": True,
                    "selection_reason": reason, "sequence_no": sequence,
                    "exploration": bool(chosen["exploration"]),
                    "state": STATE_DISPATCHED,
                    "state_label": STATE_LABELS[STATE_DISPATCHED]})
    return payload
