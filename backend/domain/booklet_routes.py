"""Author glossary labels and identify specific numbered sections and print lots."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain import booklet_registry as book,paragraph_index

router=APIRouter(tags=["Original artwork-free rulebook index"])


@router.post("/editions",status_code=201)
def edition(data:book.EditionInput,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return book.add_edition(conn,data)


@router.post("/editions/{code}/terms",status_code=201)
def term(code:book.Code,data:book.GlossaryInput,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return book.term(conn,code,data)


@router.post("/editions/{code}/paragraphs",status_code=201)
def paragraph(code:book.Code,data:paragraph_index.ParagraphInput,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return paragraph_index.add(conn,code,data)


@router.get("/editions/{code}")
def inspect(code:book.Code,_user=Depends(allow())):
    with transaction() as conn:
        edition=book.edition(conn,code)
        definitions=conn.execute("SELECT * FROM edition_terms WHERE edition=%s ORDER BY word",(code,)).fetchall()
        return {"edition":edition,"definitions":definitions,"sections":paragraph_index.transactions(conn,code)}


@router.post("/press-runs",status_code=201)
def run(data:book.RunInput,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return book.print_run(conn,data)
