from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    analysis,
    auth,
    evaluations,
    findings,
    architecture,
    comparison,
    improvement_planner,
    mentor,
    dependencies,
    hackathons,
    github_pr_gate,
    shared_reports,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(analysis.router)
api_router.include_router(evaluations.router)
api_router.include_router(findings.router)
api_router.include_router(architecture.router)
api_router.include_router(comparison.router)
api_router.include_router(improvement_planner.router)
api_router.include_router(mentor.router)
api_router.include_router(dependencies.router)
api_router.include_router(hackathons.router)
api_router.include_router(github_pr_gate.router)
api_router.include_router(shared_reports.router)
