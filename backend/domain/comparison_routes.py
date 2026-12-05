"""Open errata analysis and inspect version-specific impacts."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain import booklet_registry,edition_comparison,erratum_cases

router=APIRouter(prefix="/errata",tags=["Edition-specific term changes"])


@router.post("",status_code=202)
def create(data:erratum_cases.CaseInput,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return erratum_cases.open_case(conn,data)


@router.get("/{code}")
def read(code:booklet_registry.Code,_user=Depends(allow())):
    with transaction() as conn:
        return {"case":erratum_cases.fetch(conn,code),**edition_comparison.findings(conn,code)}
