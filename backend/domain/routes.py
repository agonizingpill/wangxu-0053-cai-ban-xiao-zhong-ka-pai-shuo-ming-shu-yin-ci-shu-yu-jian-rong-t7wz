"""Wire the rulebook edition, inspection, editorial proof and print release."""
from fastapi import APIRouter
from domain import booklet_routes,comparison_routes,printing_routes,proof_routes,identification_routes

router=APIRouter()
for module in (booklet_routes,comparison_routes,proof_routes,printing_routes,identification_routes):
    router.include_router(module.router)
