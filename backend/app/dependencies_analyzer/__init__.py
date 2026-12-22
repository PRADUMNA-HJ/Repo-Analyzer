"""Dependency & Security Intelligence (SCA) package."""
from app.dependencies_analyzer.dependency_service import DependencyIntelligenceService
from app.dependencies_analyzer.osv_provider import OSVProvider
from app.dependencies_analyzer.license_service import classify_license, summarize_licenses

__all__ = [
    "DependencyIntelligenceService",
    "OSVProvider",
    "classify_license",
    "summarize_licenses",
]
