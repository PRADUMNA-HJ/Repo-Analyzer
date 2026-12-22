import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
import uuid
from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.dependencies_analyzer.dependency_service import DependencyIntelligenceService
from app.dependencies_analyzer.license_service import classify_license
from app.models.evaluation import Evaluation
from app.models.part2 import VulnerabilityAdvisory


def test_multiecosystem_manifest_and_lockfile_parsers() -> None:
    svc = DependencyIntelligenceService()
    files = {
        "package.json": '{"dependencies": {"react": "^18.3.1", "lodash": "4.17.20"}}',
        "package-lock.json": '{"packages": {"": {}, "node_modules/lodash": {"version": "4.17.20", "license": "MIT"}, "node_modules/transitive-pkg": {"version": "1.0.0", "license": "GPL-3.0"}}}',
        "requirements.txt": "fastapi==0.115.0\nrequests>=2.28.0\n",
        "pyproject.toml": '[project]\ndependencies = ["pydantic==2.10.0"]\n',
        "pom.xml": "<project><dependencies><dependency><groupId>org.springframework</groupId><artifactId>spring-core</artifactId><version>6.1.0</version></dependency></dependencies></project>",
        "build.gradle": "implementation 'com.google.guava:guava:33.0.0-jre'\n",
        "go.mod": "module example.com/app\nrequire (\n  github.com/gin-gonic/gin v1.10.0\n  golang.org/x/net v0.20.0 // indirect\n)\n",
        "Cargo.toml": '[dependencies]\nserde = "1.0.200"\n',
        "Cargo.lock": '[[package]]\nname = "proc-macro2"\nversion = "1.0.80"\n',
        "conanfile.txt": "[requires]\nzlib/1.3.1\n",
        "vcpkg.json": '{"dependencies": ["fmt"]}',
    }
    deps, manifests, lockfiles = svc.parse_files(files)
    names = {d.package_name for d in deps}
    ecos = {d.ecosystem for d in deps}

    assert {"react", "lodash", "transitive-pkg", "fastapi", "requests", "pydantic", "org.springframework:spring-core", "com.google.guava:guava", "github.com/gin-gonic/gin", "serde", "proc-macro2", "zlib", "fmt"}.issubset(names)
    assert {"npm", "PyPI", "Maven", "Go", "crates.io", "Conan", "vcpkg"}.issubset(ecos)
    # Declared range without lockfile must NOT be reported as resolved version!
    req_dep = next(d for d in deps if d.package_name == "requests")
    assert req_dep.resolved_version is None
    assert req_dep.version_range == ">=2.28.0"
    # Transitive detection works from lockfiles
    trans = next(d for d in deps if d.package_name == "transitive-pkg")
    assert trans.is_direct is False
    # License risk classification
    assert classify_license("MIT")[2] == "PERMISSIVE"
    assert classify_license("GPL-3.0")[2] == "REVIEW_REQUIRED"
    assert classify_license(None)[2] == "UNKNOWN"


def test_dependency_scan_api_with_osv_and_failure_honesty(client: TestClient) -> None:
    aid = str(uuid.uuid4())
    async def seed():
        async with AsyncSessionLocal() as db:
            db.add(Evaluation(
                id=aid, target_type="repository", target_identifier="demo/deps-app",
                is_demo=True, overall_score=8.0, evaluation_date=datetime.now(timezone.utc),
            ))
            await db.commit()
    asyncio.run(seed())

    # 1. Mock OSV unavailable -> MUST report UNAVAILABLE, never falsely "clean"
    with patch("app.dependencies_analyzer.osv_provider.OSVProvider.lookup_batch", new=AsyncMock(return_value=({}, "UNAVAILABLE", "OSV down"))):
        scan = client.post(f"/api/v1/analyses/{aid}/dependencies/scan")
        assert scan.status_code == 201
        assert scan.json()["scan_status"] == "UNAVAILABLE"

    # 2. Mock OSV hit with cached advisory
    async def make_adv():
        async with AsyncSessionLocal() as db:
            adv = await db.get(VulnerabilityAdvisory, "GHSA-test-0001")
            if not adv:
                adv = VulnerabilityAdvisory(
                    advisory_id="GHSA-test-0001", cve_id="CVE-2026-0001", ghsa_id="GHSA-test-0001",
                    ecosystem="PyPI", package_name="httpx", summary="Test advisory summary",
                    severity="HIGH", fixed_version="0.29.0", source="OSV.dev",
                    affected_ranges_json=[], references_json=[], raw_payload_json={},
                )
                db.add(adv)
                await db.commit()
            return adv

    adv_obj = asyncio.run(make_adv())
    with patch("app.dependencies_analyzer.osv_provider.OSVProvider.lookup_batch", new=AsyncMock(return_value=({2: [adv_obj]}, "COMPLETED", None))):
        scan2 = client.post(f"/api/v1/analyses/{aid}/dependencies/scan")
        assert scan2.status_code == 201
        assert scan2.json()["scan_status"] == "COMPLETED"
        assert scan2.json()["vuln_counts"]["HIGH"] == 1

    # 3. Query summary, vulnerabilities, licenses, and graph
    deps_res = client.get(f"/api/v1/analyses/{aid}/dependencies")
    assert deps_res.status_code == 200
    assert deps_res.json()["total_count"] >= 3

    vulns_res = client.get(f"/api/v1/analyses/{aid}/dependencies/vulnerabilities")
    assert vulns_res.status_code == 200
    assert len(vulns_res.json()["items"]) == 1
    assert vulns_res.json()["items"][0]["cve_id"] == "CVE-2026-0001"

    lic_res = client.get(f"/api/v1/analyses/{aid}/dependencies/licenses")
    assert lic_res.status_code == 200
    assert "disclaimer" in lic_res.json()["summary"]

    graph_res = client.get(f"/api/v1/analyses/{aid}/dependencies/graph")
    assert graph_res.status_code == 200
    assert len(graph_res.json()["nodes"]) >= 4
