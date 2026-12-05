"""Attach different evidence for semantic approval and page-level print proof."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain import booklet_registry as book,erratum_cases,patch_proofs

router=APIRouter(prefix="/errata/{code}",tags=["Actual folio and same-word verification"])


@router.post("/meanings/{word}")
def reconcile(code:book.Code,word:book.Code,data:patch_proofs.SenseInput,user=Depends(allow("operator"))):
    with transaction() as conn:
        erratum_cases.fetch(conn,code,lock=True,state="review")
        return patch_proofs.check_sense(conn,code,word,data,user["username"])


@router.post("/pages/{paragraph}")
def page(code:book.Code,paragraph:book.Code,data:patch_proofs.FolioInput,user=Depends(allow("operator"))):
    with transaction() as conn:
        erratum_cases.fetch(conn,code,lock=True,state="review")
        return patch_proofs.check_page(conn,code,paragraph,data,user["username"])
