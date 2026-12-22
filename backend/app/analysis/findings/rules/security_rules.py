"""Security static detection rules (zero secret leakage)."""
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
from app.analysis.findings.redaction import build_safe_excerpt

_ASSIGN_SECRET_RE = re.compile(
    r"(?:const|let|var|export\s+const|\s|^)([A-Za-z0-9_]*(?:password|passwd|secret|api_?key|access_?token|private_?key|client_?secret|auth_?token))\s*[:=]\s*['\"]([A-Za-z0-9_\-\./+=]{8,})['\"]",
    re.IGNORECASE,
)
_AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_GH_TOKEN_RE = re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b")
_INSECURE_HTTP_RE = re.compile(
    r"['\"]http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0|schemas\.|www\.w3\.org|example\.com|testserver)[a-zA-Z0-9\-\.]+\.[a-zA-Z]{2,}(?::\d+)?(?:/[^'\"]*)?['\"]"
)
_IGNORED_HINT_WORDS = ("example", "placeholder", "dummy", "changeme", "your_", "xxx", "mock", "os.environ", "os.getenv", "process.env", "redact")
_DEBUG_TRUE_RE = re.compile(r"^\s*DEBUG\s*=\s*True\b", re.MULTILINE)


class HardcodedCredentialRule(AnalysisRule):
    rule_id = "SEC-001"
    title = "Potential Hardcoded Credential Detected"
    description = "Detects string literals resembling credentials, API keys, or access tokens assigned directly in source code."
    category = "security"
    pillar = "security"
    default_severity = Severity.HIGH
    default_confidence = Confidence.MEDIUM

    def supports(self, context: RuleContext) -> bool:
        return bool(context.file_contents)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            lower_path = path.lower()
            if any(seg in lower_path for seg in ("test", "mock", "fixture", ".example", ".md")):
                continue
            for idx, line in enumerate(content.splitlines(), start=1):
                if line.strip().startswith(("#", "//")):
                    continue
                if _AWS_KEY_RE.search(line) or _GH_TOKEN_RE.search(line):
                    findings.append(FindingCandidate(
                        rule_id=self.rule_id,
                        title="Potential Cloud or VCS Access Token Literal",
                        description="A string literal matching a high-entropy access token prefix was detected in source code. Requires human verification to confirm whether it is live.",
                        category=self.category,
                        pillar=self.pillar,
                        severity=Severity.CRITICAL,
                        confidence=Confidence.HIGH,
                        file_path=path,
                        start_line=idx,
                        end_line=idx,
                        symbol_name="token_literal",
                        signature="token_prefix_match",
                        evidence_summary=f"Line {idx} matches a known cloud or GitHub token format. The matched value has been redacted.",
                        redacted_excerpt=build_safe_excerpt(content, idx, idx),
                        recommendation="Move the credential to an environment variable or secrets manager and rotate it immediately if genuine.",
                        remediation_guidance="Remove the literal from source code, purge it from git history if committed, inject via runtime environment configuration, and rotate the exposed token.",
                    ))
                    continue

                match = _ASSIGN_SECRET_RE.search(line)
                if match and not any(w in line.lower() for w in _IGNORED_HINT_WORDS):
                    key_name = match.group(1)
                    findings.append(FindingCandidate(
                        rule_id=self.rule_id,
                        title=self.title,
                        description=f"A hardcoded string literal is assigned to variable '{key_name}', which matches a credential-related naming pattern.",
                        category=self.category,
                        pillar=self.pillar,
                        severity=Severity.HIGH,
                        confidence=Confidence.MEDIUM,
                        file_path=path,
                        start_line=idx,
                        end_line=idx,
                        symbol_name=key_name,
                        signature=f"secret_assign:{key_name.lower()}",
                        evidence_summary=f"Variable '{key_name}' on line {idx} is assigned a non-empty literal value. Value redacted; human verification recommended.",
                        redacted_excerpt=build_safe_excerpt(content, idx, idx),
                        recommendation="Replace hardcoded credentials with environment variables or a dedicated secrets manager.",
                        remediation_guidance=f"Read '{key_name}' from os.environ / process.env (e.g., os.getenv('{key_name.upper()}')) and provide placeholders only in .env.example.",
                    ))
        return findings


class DangerousExecutionRule(AnalysisRule):
    rule_id = "SEC-002"
    title = "Dangerous Dynamic Code Execution Pattern"
    description = "Detects calls to eval(), exec(), or dynamic Function constructors that may execute untrusted strings."
    category = "security"
    pillar = "security"
    default_severity = Severity.HIGH
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files() or context.has_js_ts_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if path.lower().endswith(".py"):
                try:
                    tree = ast.parse(content, filename=path)
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        name = node.func.id if isinstance(node.func, ast.Name) else (
                            node.func.attr if isinstance(node.func, ast.Attribute) else ""
                        )
                        if name in ("eval", "exec"):
                            findings.append(FindingCandidate(
                                rule_id=self.rule_id,
                                title=f"Use of Dynamic '{name}()' Call",
                                description=f"Calling '{name}()' can execute arbitrary code if any input derives from untrusted data.",
                                category=self.category,
                                pillar=self.pillar,
                                severity=Severity.HIGH,
                                confidence=Confidence.HIGH,
                                file_path=path,
                                start_line=node.lineno,
                                end_line=getattr(node, "end_lineno", node.lineno),
                                symbol_name=name,
                                signature=f"py_call:{name}",
                                evidence_summary=f"AST detected call to '{name}()' at line {node.lineno}.",
                                redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno),
                                recommendation="Replace dynamic code evaluation with structured parsing or safe lookup maps.",
                                remediation_guidance="Use json.loads(), ast.literal_eval() for data literals, or explicit dispatch dictionaries instead of eval()/exec().",
                            ))
            elif path.lower().endswith((".js", ".jsx", ".ts", ".tsx")):
                for idx, line in enumerate(content.splitlines(), start=1):
                    if re.search(r"\beval\s*\(|\bnew\s+Function\s*\(", line) and not line.strip().startswith("//"):
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title="Use of Dynamic eval()/Function() in JavaScript/TypeScript",
                            description="Dynamic code execution weakens runtime security and risks code injection.",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.HIGH,
                            confidence=Confidence.MEDIUM,
                            file_path=path,
                            start_line=idx,
                            end_line=idx,
                            symbol_name="eval",
                            signature="js_eval",
                            evidence_summary=f"Static pattern matched dynamic execution at line {idx}.",
                            redacted_excerpt=build_safe_excerpt(content, idx, idx),
                            recommendation="Replace eval()/Function() with JSON.parse() or explicit functions.",
                            remediation_guidance="Refactor dynamic expressions into typed switch/map handlers and validate inputs against strict schemas.",
                        ))
        return findings


class ShellInjectionRiskRule(AnalysisRule):
    rule_id = "SEC-003"
    title = "Subprocess Executed with shell=True"
    description = "Flags Python subprocess calls configured with shell=True, which increases command injection exposure."
    category = "security"
    pillar = "security"
    default_severity = Severity.HIGH
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py"):
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func_name = node.func.id if isinstance(node.func, ast.Name) else (
                        node.func.attr if isinstance(node.func, ast.Attribute) else ""
                    )
                    if func_name in ("Popen", "run", "call", "check_call", "check_output"):
                        for kw in node.keywords:
                            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                                findings.append(FindingCandidate(
                                    rule_id=self.rule_id,
                                    title=self.title,
                                    description=f"'{func_name}()' invokes a system shell with shell=True, which can enable command injection if arguments include user input.",
                                    category=self.category,
                                    pillar=self.pillar,
                                    severity=Severity.HIGH,
                                    confidence=Confidence.HIGH,
                                    file_path=path,
                                    start_line=node.lineno,
                                    end_line=getattr(node, "end_lineno", node.lineno),
                                    symbol_name=func_name,
                                    signature=f"subprocess_shell_true:{func_name}",
                                    evidence_summary=f"AST found {func_name}(..., shell=True) at line {node.lineno}.",
                                    redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno),
                                    recommendation="Pass command arguments as a list and remove shell=True.",
                                    remediation_guidance="Replace string commands with an explicit argument list, e.g., subprocess.run(['cmd', arg], check=True), with shell=False.",
                                ))
        return findings


class InsecureHttpUsageRule(AnalysisRule):
    rule_id = "SEC-004"
    title = "Potential Unencrypted HTTP Endpoint Usage"
    description = "Detects hardcoded non-localhost http:// URLs in source files that may transmit data without TLS."
    category = "security"
    pillar = "security"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.LOW

    def supports(self, context: RuleContext) -> bool:
        return bool(context.file_contents)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if any(seg in path.lower() for seg in ("test", ".md", "svg", "lock")):
                continue
            seen_in_file = 0
            for idx, line in enumerate(content.splitlines(), start=1):
                if seen_in_file >= 3:
                    break
                if line.strip().startswith(("#", "//")):
                    continue
                if _INSECURE_HTTP_RE.search(line):
                    seen_in_file += 1
                    findings.append(FindingCandidate(
                        rule_id=self.rule_id,
                        title=self.title,
                        description="An external unencrypted http:// URL literal was found in source code.",
                        category=self.category,
                        pillar=self.pillar,
                        severity=Severity.MEDIUM,
                        confidence=Confidence.LOW,
                        file_path=path,
                        start_line=idx,
                        end_line=idx,
                        symbol_name="http_literal",
                        signature=f"insecure_http:{idx if seen_in_file > 1 else 'primary'}",
                        evidence_summary=f"Non-localhost http:// URL literal detected at line {idx}. Verify whether TLS (https://) is expected.",
                        redacted_excerpt=build_safe_excerpt(content, idx, idx),
                        recommendation="Prefer HTTPS (TLS) URLs for external service communication.",
                        remediation_guidance="Upgrade external endpoints to https:// or configure the base URL through environment variables.",
                    ))
        return findings


class UnsafeHtmlInjectionRule(AnalysisRule):
    rule_id = "SEC-005"
    title = "Potential XSS Risk via dangerouslySetInnerHTML"
    description = "Detects direct raw HTML injection patterns in React components."
    category = "security"
    pillar = "security"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.MEDIUM

    def supports(self, context: RuleContext) -> bool:
        return context.has_js_ts_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith((".js", ".jsx", ".ts", ".tsx")):
                continue
            for idx, line in enumerate(content.splitlines(), start=1):
                if "dangerouslySetInnerHTML" in line and not line.strip().startswith("//"):
                    findings.append(FindingCandidate(
                        rule_id=self.rule_id,
                        title=self.title,
                        description="dangerouslySetInnerHTML bypasses React's default HTML escaping, risking cross-site scripting if untrusted content is rendered.",
                        category=self.category,
                        pillar=self.pillar,
                        severity=Severity.MEDIUM,
                        confidence=Confidence.MEDIUM,
                        file_path=path,
                        start_line=idx,
                        end_line=idx,
                        symbol_name="dangerouslySetInnerHTML",
                        signature="react_dangerous_html",
                        evidence_summary=f"dangerouslySetInnerHTML usage detected at line {idx}.",
                        redacted_excerpt=build_safe_excerpt(content, idx, idx),
                        recommendation="Sanitize HTML with DOMPurify or render safe JSX elements directly.",
                        remediation_guidance="Avoid raw HTML injection. If rich HTML is strictly required, pass it through DOMPurify.sanitize() immediately prior to rendering.",
                    ))
        return findings


class UnsafeConfigDefaultsRule(AnalysisRule):
    rule_id = "SEC-006"
    title = "Permissive or Debug Configuration Default"
    description = "Detects potential production-unsafe configuration defaults such as DEBUG=True or wildcard CORS with credentials."
    category = "security"
    pillar = "security"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.MEDIUM

    def supports(self, context: RuleContext) -> bool:
        return bool(context.file_contents)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if any(seg in path.lower() for seg in ("test", "example")):
                continue
            debug_match = _DEBUG_TRUE_RE.search(content)
            if debug_match and path.lower().endswith(".py"):
                line_no = content[:debug_match.start()].count("\n") + 1
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title="Hardcoded DEBUG = True Default",
                    description="Enabling debug mode unconditionally can expose tracebacks and internal configuration in production.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.MEDIUM,
                    confidence=Confidence.MEDIUM,
                    file_path=path,
                    start_line=line_no,
                    end_line=line_no,
                    symbol_name="DEBUG",
                    signature="debug_true_default",
                    evidence_summary=f"Static assignment 'DEBUG = True' found at line {line_no}.",
                    redacted_excerpt=build_safe_excerpt(content, line_no, line_no),
                    recommendation="Control DEBUG via an environment variable defaulting to False.",
                    remediation_guidance="Use os.getenv('DEBUG', 'false').lower() == 'true' so production stays locked down by default.",
                ))
            if 'allow_origins=["*"]' in content.replace(" ", "") and "allow_credentials=True" in content.replace(" ", ""):
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title="Wildcard CORS Origin Combined with Credentials",
                    description="Configuring wildcard CORS ('*') alongside allow_credentials=True is insecure and violates browser CORS standards.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.HIGH,
                    confidence=Confidence.HIGH,
                    file_path=path,
                    start_line=1,
                    end_line=1,
                    symbol_name="CORSMiddleware",
                    signature="cors_wildcard_credentials",
                    evidence_summary="Detected both allow_origins=['*'] and allow_credentials=True in the same module.",
                    recommendation="Specify explicit trusted origins from environment configuration.",
                    remediation_guidance="Replace '*' with a validated allowlist loaded from environment variables (e.g., ALLOWED_ORIGINS).",
                ))
        return findings
