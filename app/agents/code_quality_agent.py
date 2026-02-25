"""
Code Quality Agent.

Reviews code quality, best practices, security, and performance.
Analyzes code changes against configured rules and provides specific recommendations.
"""

import logging
import re
from typing import Any

from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI

from app.core.config import get_settings
from app.core.code_rules import CodeRule, SYNTAX_RULE_IDS, get_rule_manager
from app.services.diff_analyzer import DiffAnalysis, FileChange

logger = logging.getLogger(__name__)

# Rule IDs that check for hardcoded text / OHText usage. Whitelisted for resource files.
HARDCODED_TEXT_RULE_IDS = frozenset({"flutter_no_hardcoded_text", "flutter_use_ohtext"})

# Path patterns that are ALWAYS whitelisted for hardcoded text rules (definitions, not usage).
RESOURCE_FILE_SUFFIX = "_text.dart"


def _is_resource_or_localization_file(file_path: str) -> bool:
    """
    Return True if this file is a resource/localization file where hardcoded text is expected.

    Whitelist (absolute - no hardcoded text rule on these):
    - Path contains "localization/" (or "localization\\" on Windows, normalized to /)
    - File name ends with _text.dart (e.g. en_text.dart, vi_text.dart)

    Such files define text keys/values; they MUST contain string literals. Do not run
    flutter_no_hardcoded_text or flutter_use_ohtext on them.
    """
    if not file_path:
        return False
    path_lower = file_path.replace("\\", "/").lower()
    if "localization/" in path_lower:
        return True
    if path_lower.endswith(RESOURCE_FILE_SUFFIX):
        return True
    return False


def _line_uses_static_text_getter(line_content: str) -> bool:
    """
    Return True if line uses a static getter like OHText.xxx or AppTexts.xxx (not hardcoded).
    """
    if not line_content or not line_content.strip():
        return False
    # OHText.someKey or OHText(en_text: AppTexts.xxx, ...) or AppTexts.xxx
    return bool(
        re.search(r"OHText\.\w+", line_content)
        or re.search(r"AppTexts\.\w+", line_content)
    )


def _graph_has_invalid_reference_at(
    graph_validation_findings: list[dict[str, Any]] | None,
    file_path: str,
    line_number: int,
) -> bool:
    """True if Graph Validator reported an invalid_reference at (file_path, line_number)."""
    if not graph_validation_findings:
        return False
    for f in graph_validation_findings:
        if f.get("finding_type") == "invalid_reference":
            if f.get("file_path") == file_path and f.get("line_number") == line_number:
                return True
    return False


class CodeQualityFinding:
    """
    A single code quality finding.

    Attributes:
        rule_id: Rule identifier that was violated.
        rule_name: Human-readable rule name.
        severity: Severity level ('error', 'warning', 'info').
        file_path: Path to the file with the issue.
        line_number: Line number where the issue occurs.
        message: Detailed message about the issue.
        code_snippet: Code snippet showing the issue.
        recommendation: Specific recommendation to fix the issue.
    """

    def __init__(
        self,
        rule_id: str,
        rule_name: str,
        severity: str,
        file_path: str,
        line_number: int | None = None,
        message: str = "",
        code_snippet: str = "",
        recommendation: str = "",
    ):
        self.rule_id = rule_id
        self.rule_name = rule_name
        self.severity = severity
        self.file_path = file_path
        self.line_number = line_number
        self.message = message
        self.code_snippet = code_snippet
        self.recommendation = recommendation

    def to_dict(self) -> dict[str, Any]:
        """Convert finding to dictionary."""
        return {
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "severity": self.severity,
            "file_path": self.file_path,
            "line_number": self.line_number,
            "message": self.message,
            "code_snippet": self.code_snippet,
            "recommendation": self.recommendation,
        }


class CodeQualityAgent:
    """
    Agent that reviews code quality against configured rules.

    Performs:
    - Pattern-based rule checking
    - LLM-based deep analysis
    - Security vulnerability detection
    - Performance issue identification
    - Best practices enforcement
    """

    def __init__(self):
        """Initialize the code quality agent."""
        settings = get_settings()
        self.llm = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=0.2,  # Low temperature for consistent analysis
        )
        self.rule_manager = get_rule_manager()

    def _rules_for_file(
        self, rules: list[CodeRule], file_path: str
    ) -> list[CodeRule]:
        """
        Apply hard whitelist: drop hardcoded-text rules for resource/localization files.

        Files in localization/ or ending with _text.dart MUST NOT be checked for
        flutter_no_hardcoded_text / flutter_use_ohtext (they define text, they have literals).
        """
        if not _is_resource_or_localization_file(file_path):
            return rules
        filtered = [r for r in rules if r.id not in HARDCODED_TEXT_RULE_IDS]
        if len(filtered) < len(rules):
            logger.info(
                f"Hard whitelist: skipped rules {list(HARDCODED_TEXT_RULE_IDS)} for resource file {file_path}"
            )
        return filtered

    async def analyze_code_quality(
        self,
        diff_analysis: DiffAnalysis,
        project_type: str = "flutter",
        filtered_rules: list[str] | None = None,
        graph_context: dict[str, Any] | None = None,
        graph_validation_findings: list[dict[str, Any]] | None = None,
    ) -> list[CodeQualityFinding]:
        """
        Analyze code quality for all changed files.

        Args:
            diff_analysis: Parsed diff analysis.
            project_type: Project type ('flutter', 'native', 'general').
            filtered_rules: List of rule IDs to disable (from graph validator).
            graph_context: Graph context information (callers, etc.).
            graph_validation_findings: Findings from Graph Validator; used to suppress
                regex false positives when Graph says reference is valid.

        Returns:
            List of CodeQualityFinding objects.
        """
        findings = []

        # Get applicable rules
        rules = self.rule_manager.get_rules_for_project(project_type)

        # Filter out rules disabled by graph validator (global)
        if filtered_rules:
            rules = [r for r in rules if r.id not in filtered_rules]
            logger.info(
                f"Filtered {len(filtered_rules)} rules based on graph metadata: "
                f"{', '.join(filtered_rules)}"
            )

        logger.info(
            f"Analyzing {len(diff_analysis.changed_files)} files "
            f"with up to {len(rules)} rules (per-file whitelist applied)"
        )

        # Analyze each changed file (per-file rules + graph suppression)
        for file_change in diff_analysis.changed_files:
            rules_for_file = self._rules_for_file(rules, file_change.file_path)
            file_findings = await self._analyze_file(
                file_change,
                rules_for_file,
                project_type,
                graph_context,
                graph_validation_findings,
            )
            findings.extend(file_findings)

        logger.info(f"Found {len(findings)} code quality issues")
        return findings

    async def _analyze_file(
        self,
        file_change: FileChange,
        rules: list[CodeRule],
        project_type: str,
        graph_context: dict[str, Any] | None = None,
        graph_validation_findings: list[dict[str, Any]] | None = None,
    ) -> list[CodeQualityFinding]:
        """
        Analyze a single file against rules.

        Args:
            file_change: FileChange object.
            rules: List of applicable rules (already filtered for this file, e.g. whitelist).
            project_type: Project type.
            graph_context: Graph context information (callers, etc.).
            graph_validation_findings: Graph Validator findings; regex is suppressed when Graph says OK.

        Returns:
            List of findings for this file.
        """
        findings = []

        # Pattern-based checks (syntax rules: regex only, 100% precise; Graph over Regex for OHText)
        pattern_findings = self._check_patterns(
            file_change,
            rules,
            graph_validation_findings=graph_validation_findings,
        )
        findings.extend(pattern_findings)

        # LLM-based analysis ONLY for logic, security, performance (no syntax rules -> no hallucination)
        rules_for_llm = [r for r in rules if r.id not in SYNTAX_RULE_IDS]
        if file_change.added_lines and rules_for_llm:
            llm_findings = await self._llm_analysis(
                file_change, rules_for_llm, project_type, graph_context
            )
            findings.extend(llm_findings)

        return findings

    def _check_patterns(
        self,
        file_change: FileChange,
        rules: list[CodeRule],
        graph_validation_findings: list[dict[str, Any]] | None = None,
    ) -> list[CodeQualityFinding]:
        """
        Check code against pattern-based rules.

        Prioritize Graph over Regex: if the line uses a static getter (OHText.xxx, AppTexts.xxx)
        and Graph Validator did NOT report an invalid_reference at this line, we SUPPRESS
        the regex finding (no false positive for "hardcoded text" when it's already correct).

        Args:
            file_change: FileChange object.
            rules: List of rules with patterns (already filtered per-file, e.g. whitelist).
            graph_validation_findings: Findings from Graph Validator for suppression.

        Returns:
            List of findings from pattern matching.
        """
        findings = []

        for line_num, line_content in file_change.added_lines:
            for rule in rules:
                if not rule.pattern:
                    continue

                try:
                    if not re.search(rule.pattern, line_content, re.IGNORECASE):
                        continue

                    # Graph over Regex: suppress hardcoded-text rules when line uses OHText/AppTexts and Graph didn't flag it
                    if rule.id in HARDCODED_TEXT_RULE_IDS:
                        if _line_uses_static_text_getter(line_content) and not _graph_has_invalid_reference_at(
                            graph_validation_findings,
                            file_change.file_path,
                            line_num,
                        ):
                            logger.debug(
                                f"Suppress regex finding for {rule.id} at {file_change.file_path}:{line_num} "
                                "(line uses OHText/AppTexts getter, Graph did not report invalid reference)"
                            )
                            continue

                    finding = CodeQualityFinding(
                        rule_id=rule.id,
                        rule_name=rule.name,
                        severity=rule.severity,
                        file_path=file_change.file_path,
                        line_number=line_num,
                        message=rule.description,
                        code_snippet=line_content.strip(),
                        recommendation=self._generate_recommendation(
                            rule, line_content
                        ),
                    )
                    findings.append(finding)
                except re.error as e:
                    logger.warning(f"Invalid regex pattern for rule {rule.id}: {e}")

        return findings

    async def _llm_analysis(
        self,
        file_change: FileChange,
        rules: list[CodeRule],
        project_type: str,
        graph_context: dict[str, Any] | None = None,
    ) -> list[CodeQualityFinding]:
        """
        Perform LLM-based deep analysis of code changes.

        Args:
            file_change: FileChange object.
            rules: List of applicable rules.
            project_type: Project type.
            graph_context: Graph context information (callers, etc.).

        Returns:
            List of findings from LLM analysis.
        """
        # Build context for LLM
        added_code = "\n".join(
            [f"{line_num}: {content}" for line_num, content in file_change.added_lines]
        )

        removed_code = "\n".join(
            [
                f"{line_num}: {content}"
                for line_num, content in file_change.removed_lines
            ]
        )

        rules_summary = "\n".join(
            [
                f"- {rule.name} ({rule.severity}): {rule.description}"
                for rule in rules
            ]
        )

        # Build regression impact context from graph
        regression_context = ""
        if graph_context:
            function_callers = graph_context.get("function_callers", {})
            if function_callers:
                regression_context = "\n\n## ⚠️ Regression Impact Context (from Graph)\n\n"
                regression_context += (
                    "The following functions are being modified and have callers in the codebase:\n\n"
                )
                for func_name, callers in function_callers.items():
                    regression_context += f"- **Function `{func_name}`** is called by:\n"
                    for caller in callers[:5]:  # Limit to 5 callers
                        regression_context += (
                            f"  - `{caller.get('name')}` in `{caller.get('file')}:{caller.get('line')}`\n"
                        )
                    regression_context += "\n"
                regression_context += (
                    "**⚠️ IMPORTANT:** Ensure your changes don't break these callers. "
                    "Consider backward compatibility and regression testing.\n"
                )

        prompt = f"""You are a senior code reviewer acting as a Technical Architect.
Your goal is to identify CRITICAL issues that could crash the app, leak data, or cause significant maintenance pain.

File: {file_change.file_path}
Change Type: {file_change.change_type}
Project Type: {project_type}

Added Code:
```
{added_code}
```

Removed Code:
```
{removed_code}
```

Rules to Check (logic, security, performance only — syntax/text rules are handled by regex):
{rules_summary}

{regression_context}

Analyze the code changes and identify violations of the rules or general best practices.
For each violation, provide:
1. Rule ID (use specific rule ID if applicable, otherwise 'general_logic', 'general_security', etc.)
2. Line number (approximate is fine)
3. Severity (error, warning, info)
4. Message: Concise explanation of WHY this is a problem.
5. Code Snippet: The problematic code.
6. Recommendation: A specific, actionable fix.

Focus ONLY on:
- 🔴 Critical Logic Errors (NullReference, Race Condition, Infinite Loop, State Desync)
- 🔒 Security (Secrets, XSS, Improper Data Handling)
- 🚀 Performance (Blocking I/O in UI thread, Memory Leaks, N+1 Queries)
- 🏗️ Architecture (Business logic in View, Tight Coupling)

Do NOT report:
- Syntax or formatting issues (indentation, missing semicolons)
- "Hardcoded text" or "Use OHText" (these are already checked by regex)
- Trivial naming conventions (unless confusing)
- "Add comments" (unless logic is extremely complex)

Return your analysis in the following format (one finding per line):
RULE_ID|LINE_NUMBER|SEVERITY|MESSAGE|CODE_SNIPPET|RECOMMENDATION

Example:
general_logic|42|error|Possible null pointer exception on deviceId|deviceId.length|Check if deviceId is null before accessing length.

If no issues found, return: NO_VIOLATIONS

**SPECIAL FOCUS ON CLEAN CODE & ERROR HANDLING:**
- 🚨 **Anti-Pattern:** Showing "Success" UI inside a `catch` block (e.g. `catch (e) {{ showSuccess(...) }}`). verify if this logic is actually correct or just a hack.
- 🚨 **Separation of Concerns:** Does a function do too much? (e.g. API call + Config Update + UI logic all in one place).
- 🚨 **Swallowed Exceptions:** Empty `catch` blocks or `catch` blocks that only log without handling the state.
"""

        try:
            messages = [SystemMessage(content=prompt)]
            response = await self.llm.ainvoke(messages)
            content = response.content.strip()

            if content == "NO_VIOLATIONS":
                return []

            findings = []
            for line in content.split("\n"):
                if "|" not in line:
                    continue

                parts = [p.strip() for p in line.split("|")]
                if len(parts) < 6:
                    continue

                rule_id, line_str, severity, message, snippet, recommendation = (
                    parts[0],
                    parts[1],
                    parts[2],
                    parts[3],
                    parts[4],
                    parts[5],
                )

                # Find the rule to get rule name
                rule = self.rule_manager.get_rule_by_id(rule_id)
                rule_name = rule.name if rule else rule_id

                try:
                    line_number = int(line_str) if line_str.isdigit() else None
                except ValueError:
                    line_number = None

                finding = CodeQualityFinding(
                    rule_id=rule_id,
                    rule_name=rule_name,
                    severity=severity.lower(),
                    file_path=file_change.file_path,
                    line_number=line_number,
                    message=message,
                    code_snippet=snippet,
                    recommendation=recommendation,
                )
                findings.append(finding)

            return findings

        except Exception as e:
            logger.error(f"LLM analysis failed for {file_change.file_path}: {e}")
            return []

    def _generate_recommendation(
        self, rule: CodeRule, code_snippet: str
    ) -> str:
        """
        Generate a recommendation for fixing a rule violation.

        Args:
            rule: CodeRule that was violated.
            code_snippet: Code snippet showing the violation.

        Returns:
            Recommendation string.
        """
        # Rule-specific recommendations
        recommendations = {
            "flutter_no_hardcoded_text": (
                "Khai báo key trong en_text.dart và vi_text.dart (ví dụ helloWorldText), "
                "rồi dùng OHText.helloWorldText trong UI thay vì chuỗi hardcode."
            ),
            "flutter_use_ohtext": (
                "Thêm key tương ứng vào en_text.dart và vi_text.dart, sau đó dùng OHText.<key> "
                "(ví dụ OHText.formatCardLabel) thay vì Text('...')."
            ),
            "flutter_use_onefont": (
                "Use OneFont wrapper for text styling instead of TextStyle. "
                "Example: OneFont.size(16).color(Colors.primary)"
            ),
            "flutter_use_getx": (
                "Use GetX state management instead of setState. "
                "Move state to a GetX controller and use Obx or GetBuilder."
            ),
            "general_no_hardcoded_secrets": (
                "Move secrets to environment variables or secure configuration. "
                "Never commit secrets to version control."
            ),
            "general_error_handling": (
                "Add proper error handling. Log errors and handle exceptions appropriately. "
                "Avoid empty catch blocks."
            ),
        }

        return recommendations.get(
            rule.id, f"Review and fix according to: {rule.description}"
        )

    def format_findings_report(
        self, findings: list[CodeQualityFinding]
    ) -> str:
        """
        Format findings into a readable report.

        Args:
            findings: List of CodeQualityFinding objects.

        Returns:
            Formatted markdown report.
        """
        if not findings:
            return "✅ **No code quality issues found.**"

        # Group by severity
        errors = [f for f in findings if f.severity == "error"]
        warnings = [f for f in findings if f.severity == "warning"]
        infos = [f for f in findings if f.severity == "info"]

        report_lines = [
            "# 🔍 Code Quality Review",
            "",
            f"**Total Issues:** {len(findings)} "
            f"({len(errors)} errors, {len(warnings)} warnings, {len(infos)} info)",
            "",
        ]

        # Errors section
        if errors:
            report_lines.extend(["## ❌ Errors", ""])
            for finding in errors:
                report_lines.extend(
                    self._format_finding(finding, include_severity=False)
                )
                report_lines.append("")

        # Warnings section
        if warnings:
            report_lines.extend(["## ⚠️ Warnings", ""])
            for finding in warnings:
                report_lines.extend(
                    self._format_finding(finding, include_severity=False)
                )
                report_lines.append("")

        # Info section
        if infos:
            report_lines.extend(["## ℹ️ Info", ""])
            for finding in infos:
                report_lines.extend(
                    self._format_finding(finding, include_severity=False)
                )
                report_lines.append("")

        return "\n".join(report_lines)

    def _format_finding(
        self, finding: CodeQualityFinding, include_severity: bool = True
    ) -> list[str]:
        """
        Format a single finding.

        Args:
            finding: CodeQualityFinding object.
            include_severity: Whether to include severity in output.

        Returns:
            List of formatted lines.
        """
        lines = []

        severity_icon = {
            "error": "❌",
            "warning": "⚠️",
            "info": "ℹ️",
        }.get(finding.severity, "📝")

        location = f"`{finding.file_path}`"
        if finding.line_number:
            location += f":{finding.line_number}"

        header = f"{severity_icon} **{finding.rule_name}**"
        if include_severity:
            header += f" ({finding.severity.upper()})"

        lines.append(header)
        lines.append(f"- **Location:** {location}")
        lines.append(f"- **Issue:** {finding.message}")

        if finding.code_snippet:
            lines.append(f"- **Code:**")
            lines.append(f"  ```")
            lines.append(f"  {finding.code_snippet}")
            lines.append(f"  ```")

        if finding.recommendation:
            lines.append(f"- **Recommendation:** {finding.recommendation}")

        return lines
