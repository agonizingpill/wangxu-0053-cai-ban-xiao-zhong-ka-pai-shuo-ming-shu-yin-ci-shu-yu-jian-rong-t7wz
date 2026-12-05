"""Issue an immutable insert for one physical run, using live reconciliation results."""
from psycopg.types.json import Jsonb
from pydantic import BaseModel
from core.errors import DomainError
from domain import booklet_registry as book,edition_comparison


class InsertInput(BaseModel):
    insert_ref:book.Code


def issue(conn,case,data,actor):
    code=case["code"]
    matches=edition_comparison.findings(conn,code)
    if any(not c["verified_by"] for c in matches["meaning_changes"]):
        raise DomainError(409,"Same-word meanings differ between editions and need explicit wording review")
    if not matches["proof_pages"] or any(not p["proof_ticket"] for p in matches["proof_pages"]):
        raise DomainError(409,"Every affected passage needs its actual printed folio proof")
    instructions={"old_word":case["old_word"],"replacement":case["replacement"],
                  "proof_pages":matches["proof_pages"],"meaning_changes":matches["meaning_changes"]}
    record=conn.execute(
        "INSERT INTO press_inserts(case_code,insert_ref,print_run,insert_instructions,approved_by) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING *",(code,data.insert_ref,case["run"],Jsonb(instructions),actor),
    ).fetchone()
    conn.execute("UPDATE insert_cases SET state='issued' WHERE code=%s",(code,))
    return record


def read(conn,code):
    row=conn.execute("SELECT * FROM press_inserts WHERE case_code=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"No correction insert was approved")
    return row
