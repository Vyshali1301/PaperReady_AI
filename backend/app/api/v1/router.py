from fastapi import APIRouter

from app.api.v1.endpoints import analysis, anchors, annotations, compliance, conferences, documents, system

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(documents.router)
api_router.include_router(analysis.router)
api_router.include_router(anchors.router)
api_router.include_router(annotations.router)
api_router.include_router(conferences.router)
api_router.include_router(compliance.router)
