"""Documentation completeness static detection rules."""
import ast
import re
from typing import List
from app.analysis.findings.base_rule import AnalysisRule
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    RuleContext,
    Severity,
)


class MissingReadmeRule(AnalysisRule):
    rule_id = "DOC-001"
    title = "Missing README Documentation"
    description = "Flags repositories that do not contain a README file explaining project purpose and usage."
    category = "documentation"
    pillar = "documentation"
    default_severity = Severity.HIGH
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return True

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        if context.readme_content and context.readme_content.strip():
            return []
        if context.doc_data.get("has_readme"):
            return []
        return [FindingCandidate(
            rule_id=self.rule_id,
            title=self.title,
            description="No README documentation was found to explain what the project does or how to run it.",
            category=self.category,
            pillar=self.pillar,
            severity=Severity.HIGH,
            confidence=Confidence.HIGH,
            symbol_name="README.md",
            signature="missing_readme",
            evidence_summary="GitHub README endpoint returned empty content.",
            recommendation="Add a structured README.md covering overview, setup, usage, and architecture.",
            remediation_guidance="Include problem statement, prerequisites, installation steps, environment variables, test commands, and license notes.",
        )]


class IncompleteReadmeSetupRule(AnalysisRule):
    rule_id = "DOC-002"
    title = "README Lacks Installation / Setup Instructions"
    description = "Flags READMEs that exist but do not explain how to install dependencies or start the project locally."
    category = "documentation"
    pillar = "documentation"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.MEDIUM

    def supports(self, context: RuleContext) -> bool:
        return bool(context.readme_content and context.readme_content.strip())

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        if context.doc_data.get("has_installation"):
            return []
        if re.search(r"(install|getting started|setup|prerequisites|quick\s*start|how to run)", context.readme_content or "", re.I):
            return []
        return [FindingCandidate(
            rule_id=self.rule_id,
            title=self.title,
            description="The repository includes a README, but explicit installation or local setup instructions were not detected.",
            category=self.category,
            pillar=self.pillar,
            severity=Severity.MEDIUM,
            confidence=Confidence.MEDIUM,
            file_path="README.md",
            start_line=1,
            symbol_name="installation_section",
            signature="readme_missing_setup",
            evidence_summary="Scanned README.md headings and prose; no setup/installation keywords detected.",
            recommendation="Add a clear step-by-step installation and run guide.",
            remediation_guidance="Document required runtime versions, dependency install commands, env setup, and dev server launch commands.",
        )]


class MissingEnvTemplateRule(AnalysisRule):
    rule_id = "DOC-003"
    title = "Missing Environment Variable Template (.env.example)"
    description = "Flags repositories that read environment variables in code without documenting them via an .env.example file."
    category = "documentation"
    pillar = "documentation"
    default_severity = Severity.LOW
    default_confidence = Confidence.MEDIUM

    _ENV_USE_RE = re.compile(r"\b(os\.getenv|os\.environ|process\.env\.|import\.meta\.env\.)")

    def supports(self, context: RuleContext) -> bool:
        return bool(context.file_contents)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        has_env_template = any(
            p.lower().endswith((".env.example", ".env.template", ".env.sample"))
            for p in context.tree_paths
        )
        if has_env_template:
            return []
        referenced_files = [
            p for p, content in context.file_contents.items()
            if self._ENV_USE_RE.search(content)
        ]
        if not referenced_files:
            return []
        return [FindingCandidate(
            rule_id=self.rule_id,
            title=self.title,
            description="Source code references environment variables, but no .env.example template file was found in the repository.",
            category=self.category,
            pillar=self.pillar,
            severity=Severity.LOW,
            confidence=Confidence.MEDIUM,
            file_path=referenced_files[0],
            symbol_name=".env.example",
            signature="missing_env_example",
            evidence_summary=f"Environment variable lookups found in {len(referenced_files)} inspected file(s) (e.g., '{referenced_files[0]}'), with no .env.example present.",
            recommendation="Add a placeholder .env.example documenting required and optional variables.",
            remediation_guidance="Commit an .env.example file containing empty/placeholder keys only (never real secrets) and keep real .env files in .gitignore.",
        )]


class UndocumentedPublicPythonRule(AnalysisRule):
    rule_id = "DOC-004"
    title = "Low Docstring Coverage on Public Python Symbols"
    description = "Flags Python modules where more than 60% of public functions and classes lack docstrings."
    category = "documentation"
    pillar = "documentation"
    default_severity = Severity.LOW
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py") or "test" in path.lower() or "migration" in path.lower():
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            public_symbols = [
                n for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("_")
            ]
            if len(public_symbols) < 3:
                continue
            missing = sum(1 for n in public_symbols if not ast.get_docstring(n))
            ratio_missing = missing / len(public_symbols)
            if ratio_missing > 0.6:
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title=f"Low Public Docstring Coverage ({missing}/{len(public_symbols)} undocumented)",
                    description=f"{int(ratio_missing * 100)}% of top-level public classes/functions in '{path}' lack docstrings.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.LOW,
                    confidence=Confidence.HIGH,
                    file_path=path,
                    start_line=1,
                    symbol_name=path.split("/")[-1],
                    signature="low_docstring_coverage",
                    evidence_summary=f"AST found {missing} of {len(public_symbols)} public symbols without docstrings in '{path}'.",
                    recommendation="Add concise docstrings describing purpose, parameters, and return behavior.",
                    remediation_guidance="Document public module interfaces using standard Python docstrings (Google/NumPy/PEP 257 style).",
                    metadata={"missing_docstrings": missing, "total_public": len(public_symbols)},
                ))
                if len(findings) >= 5:
                    break
        return findings
