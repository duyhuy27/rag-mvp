"""
Code Review Rules Configuration.

Defines rules for code quality, best practices, security, and performance.
Rules can be configured per project type (Flutter, Native, etc.).
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CodeRule:
    """
    A single code review rule.

    Attributes:
        id: Unique rule identifier.
        name: Human-readable rule name.
        description: Detailed description of the rule.
        severity: Severity level ('error', 'warning', 'info').
        category: Rule category ('quality', 'security', 'performance', 'best_practices').
        pattern: Optional regex pattern to detect violations.
        check_function: Optional function name for custom checks.
        enabled: Whether the rule is enabled.
    """

    id: str
    name: str
    description: str
    severity: str  # 'error', 'warning', 'info'
    category: str  # 'quality', 'security', 'performance', 'best_practices'
    pattern: str | None = None
    check_function: str | None = None
    enabled: bool = True


@dataclass
class RuleSet:
    """
    A collection of rules for a specific project type.

    Attributes:
        project_type: Project type ('flutter', 'native', 'general').
        rules: List of CodeRule objects.
    """

    project_type: str
    rules: list[CodeRule] = field(default_factory=list)


class FlutterGetXRules:
    """
    Default rules for Flutter/GetX projects.

    These rules enforce:
    - No hardcoded text (must use en_text/vi_text with OHText wrapper)
    - Business logic in controllers
    - Clean UI code (no deep widget trees, split widget functions)
    - Use OneFont for all text styling
    - GetX as main state management
    """

    @staticmethod
    def get_rules() -> RuleSet:
        """Get default Flutter/GetX rules."""
        rules = [
            CodeRule(
                id="flutter_no_hardcoded_text",
                name="No Hardcoded Text",
                description=(
                    "Chuỗi hiển thị không được hardcode. Mọi string phải dùng key OHText "
                    "(ví dụ OHText.helloWorldText), key đó phải được khai báo trong cả en_text và vi_text."
                ),
                severity="error",
                category="best_practices",
                pattern=r'Text\s*\(\s*["\']([^"\']+)["\']',
                enabled=True,
            ),
            CodeRule(
                id="flutter_use_ohtext",
                name="Use OHText Key (en + vi)",
                description=(
                    "Chuỗi hiển thị phải dùng key OHText đã khai báo trong en_text và vi_text "
                    "(ví dụ OHText.helloWorldText), không dùng Text('string') hay hardcode."
                ),
                severity="error",
                category="best_practices",
                pattern=r'Text\s*\(',
                enabled=False,  # Disabled: overlaps with flutter_no_hardcoded_text and causes false positives on Text(OHText.key)
            ),
            CodeRule(
                id="flutter_business_logic_in_controller",
                name="Business Logic in Controller",
                description=(
                    "Business logic must be in controllers, not in UI widgets. "
                    "Widgets should only handle presentation and delegate logic to controllers."
                ),
                severity="warning",
                category="best_practices",
                enabled=True,
            ),
            CodeRule(
                id="flutter_clean_ui",
                name="Clean UI Code",
                description=(
                    "UI code must be clean: avoid deep widget trees, split large "
                    "widgets into smaller functions, keep build methods concise."
                ),
                severity="warning",
                category="quality",
                enabled=True,
            ),
            CodeRule(
                id="flutter_use_onefont",
                name="Use OneFont for Text Styling",
                description=(
                    "All text styling (color, size) must use OneFont wrapper. "
                    "Never use Flutter SDK's default text styling directly. "
                    "OneFont provides consistent theming and auto-sizing."
                ),
                severity="error",
                category="best_practices",
                pattern=r'TextStyle\s*\(',
                enabled=True,
            ),
            CodeRule(
                id="flutter_use_getx",
                name="Use GetX for State Management",
                description=(
                    "GetX must be used as the main state management solution. "
                    "Avoid using setState or other state management patterns."
                ),
                severity="warning",
                category="best_practices",
                pattern=r'\.setState\s*\(',
                enabled=True,
            ),
            CodeRule(
                id="flutter_split_widget_functions",
                name="Split Widget Functions",
                description=(
                    "Large widget trees should be split into separate widget functions "
                    "or classes for better readability and maintainability."
                ),
                severity="info",
                category="quality",
                enabled=True,
            ),
        ]

        return RuleSet(project_type="flutter", rules=rules)


class GeneralCodeRules:
    """
    General code quality rules applicable to all languages.
    """

    @staticmethod
    def get_rules() -> RuleSet:
        """Get general code quality rules."""
        rules = [
            CodeRule(
                id="general_no_hardcoded_secrets",
                name="No Hardcoded Secrets",
                description=(
                    "Never hardcode API keys, passwords, or other secrets in code. "
                    "Use environment variables or secure configuration management."
                ),
                severity="error",
                category="security",
                pattern=r'(api[_-]?key|password|secret|token)\s*=\s*["\']',
                enabled=True,
            ),
            CodeRule(
                id="general_error_handling",
                name="Proper Error Handling",
                description=(
                    "All operations that can fail must have proper error handling. "
                    "Avoid silent failures and empty catch blocks."
                ),
                severity="warning",
                category="quality",
                pattern=r'catch\s*\([^)]*\)\s*\{\s*\}',
                enabled=True,
            ),
            CodeRule(
                id="general_performance_async",
                name="Use Async for I/O Operations",
                description=(
                    "I/O operations (network, file system) should be asynchronous "
                    "to avoid blocking the main thread."
                ),
                severity="warning",
                category="performance",
                enabled=True,
            ),
        CodeRule(
                id="general_type_hints",
                name="Type Hints Required",
                description=(
                    "All function signatures should include type hints for better "
                    "code clarity and IDE support."
                ),
                severity="info",
                category="quality",
                enabled=True,
            ),
            CodeRule(
                id="general_clean_error_handling",
                name="Clean Error Handling (No Swallow as Success)",
                description=(
                    "Exceptions should not be swallowed/ignored to force a success state "
                    "unless strictly justified. Separation of Concerns: Do not mix "
                    "essential business logic with optional side-effects in the same try-catch."
                ),
                severity="warning",
                category="quality",
                enabled=True,
            ),
        ]

        return RuleSet(project_type="general", rules=rules)


class RuleManager:
    """
    Manages code review rules and provides rule lookup.
    """

    def __init__(self):
        """Initialize rule manager with default rules."""
        self.rule_sets: dict[str, RuleSet] = {}
        self._load_default_rules()

    def _load_default_rules(self) -> None:
        """Load default rule sets."""
        flutter_rules = FlutterGetXRules.get_rules()
        general_rules = GeneralCodeRules.get_rules()

        self.rule_sets["flutter"] = flutter_rules
        self.rule_sets["general"] = general_rules

    def get_rules_for_project(
        self, project_type: str = "general"
    ) -> list[CodeRule]:
        """
        Get all enabled rules for a project type.

        Args:
            project_type: Project type ('flutter', 'native', 'general').

        Returns:
            List of enabled CodeRule objects.
        """
        rules = []

        # Get project-specific rules
        if project_type in self.rule_sets:
            rules.extend(
                [r for r in self.rule_sets[project_type].rules if r.enabled]
            )

        # Always include general rules
        if project_type != "general" and "general" in self.rule_sets:
            rules.extend(
                [r for r in self.rule_sets["general"].rules if r.enabled]
            )

        return rules

    def get_rule_by_id(self, rule_id: str) -> CodeRule | None:
        """
        Get a specific rule by ID.

        Args:
            rule_id: Rule identifier.

        Returns:
            CodeRule object or None if not found.
        """
        for rule_set in self.rule_sets.values():
            for rule in rule_set.rules:
                if rule.id == rule_id:
                    return rule
        return None

    def add_rule(self, project_type: str, rule: CodeRule) -> None:
        """
        Add a custom rule to a project type.

        Args:
            project_type: Project type.
            rule: CodeRule object to add.
        """
        if project_type not in self.rule_sets:
            self.rule_sets[project_type] = RuleSet(
                project_type=project_type, rules=[]
            )

        self.rule_sets[project_type].rules.append(rule)

    def enable_rule(self, rule_id: str, enabled: bool = True) -> None:
        """
        Enable or disable a rule.

        Args:
            rule_id: Rule identifier.
            enabled: Whether to enable the rule.
        """
        rule = self.get_rule_by_id(rule_id)
        if rule:
            rule.enabled = enabled

    def get_rules_summary(self) -> dict[str, Any]:
        """
        Get a summary of all rules.

        Returns:
            Dictionary with rule statistics.
        """
        summary = {
            "total_rules": 0,
            "enabled_rules": 0,
            "by_category": {},
            "by_severity": {},
            "by_project_type": {},
        }

        for project_type, rule_set in self.rule_sets.items():
            summary["by_project_type"][project_type] = len(rule_set.rules)
            summary["total_rules"] += len(rule_set.rules)

            for rule in rule_set.rules:
                if rule.enabled:
                    summary["enabled_rules"] += 1

                # Count by category
                category = rule.category
                summary["by_category"][category] = (
                    summary["by_category"].get(category, 0) + 1
                )

                # Count by severity
                severity = rule.severity
                summary["by_severity"][severity] = (
                    summary["by_severity"].get(severity, 0) + 1
                )

        return summary


# Rule IDs that are syntax/hardcoded-text only. Checked by regex only (100% precise), never sent to LLM.
# LLM focuses on logic, security, and performance to avoid hallucination on literal/OHText lines.
SYNTAX_RULE_IDS = frozenset({
    "flutter_no_hardcoded_text",
    "flutter_use_ohtext",
    "flutter_use_onefont",
    "flutter_use_getx",  # setState pattern
    "general_no_hardcoded_secrets",  # pattern-based
    "general_error_handling",  # empty catch pattern
})


# Global rule manager instance
_rule_manager: RuleManager | None = None


def get_rule_manager() -> RuleManager:
    """
    Get the global rule manager instance.

    Returns:
        RuleManager singleton instance.
    """
    global _rule_manager
    if _rule_manager is None:
        _rule_manager = RuleManager()
    return _rule_manager
