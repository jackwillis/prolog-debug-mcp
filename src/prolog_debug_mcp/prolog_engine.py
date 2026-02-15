"""Wrapper for janus-swi Prolog engine with debugging rules."""

from pathlib import Path
from typing import Any

import janus_swi as janus


def _query_succeeded(result: dict) -> bool:
    """Check if a janus query_once result indicates success.

    janus.query_once always returns a dict with 'truth' key:
    - {'truth': True, ...} for successful queries (may include bindings)
    - {'truth': False} for failed queries
    """
    return result["truth"]


class PrologEngine:
    """Manages a SWI-Prolog engine via janus-swi for debugging/diagnostic reasoning."""

    def __init__(self):
        """Initialize the Prolog engine and load core rules."""
        self._initialized = False
        self._init_engine()

    def _init_engine(self) -> None:
        """Initialize janus and load the debug_core module."""
        if self._initialized:
            return

        # Load the core debugging rules
        core_pl = Path(__file__).parent / "prolog" / "debug_core.pl"
        if not core_pl.exists():
            raise FileNotFoundError(f"Core Prolog rules not found: {core_pl}")

        # Consult the core rules file
        janus.consult(str(core_pl))
        self._initialized = True

    def assert_dependency(self, service: str, depends_on: str) -> bool:
        """Assert that service depends on depends_on.

        Args:
            service: The dependent service name
            depends_on: The service it depends on

        Returns:
            True if assertion succeeded
        """
        result = janus.query_once(
            "debug_core:assert_dependency(Service, DependsOn)",
            {"Service": service, "DependsOn": depends_on},
        )
        return _query_succeeded(result)

    def assert_error(self, service: str, symptom: str) -> bool:
        """Assert an observed error/symptom for a service.

        Args:
            service: The service with the error
            symptom: Description of the error/symptom

        Returns:
            True if assertion succeeded
        """
        result = janus.query_once(
            "debug_core:assert_error(Service, Symptom)",
            {"Service": service, "Symptom": symptom},
        )
        return _query_succeeded(result)

    def retract_dependency(self, service: str, depends_on: str) -> bool:
        """Remove a dependency assertion.

        Args:
            service: The dependent service name
            depends_on: The service it depends on

        Returns:
            True if retraction succeeded
        """
        result = janus.query_once(
            "debug_core:retract_dependency(Service, DependsOn)",
            {"Service": service, "DependsOn": depends_on},
        )
        return _query_succeeded(result)

    def retract_error(self, service: str, symptom: str) -> bool:
        """Remove an error assertion.

        Args:
            service: The service with the error
            symptom: Description of the error/symptom

        Returns:
            True if retraction succeeded
        """
        result = janus.query_once(
            "debug_core:retract_error(Service, Symptom)",
            {"Service": service, "Symptom": symptom},
        )
        return _query_succeeded(result)

    def clear_all(self) -> bool:
        """Clear all asserted facts (dependencies and errors).

        Returns:
            True if clear succeeded
        """
        result = janus.query_once("debug_core:clear_all")
        return _query_succeeded(result)

    def find_root_causes(self, service: str) -> list[dict[str, Any]]:
        """Find all root causes for a service's errors.

        Args:
            service: The service to analyze

        Returns:
            List of dicts with 'symptom' and 'path' keys
        """
        result = janus.query_once(
            "debug_core:all_root_causes(Service, Causes)",
            {"Service": service},
        )
        if not _query_succeeded(result):
            return []

        causes = result.get("Causes", [])
        # Convert Prolog dicts to Python dicts
        return [
            {"symptom": str(c.get("symptom", "")), "path": list(c.get("path", []))}
            for c in causes
        ]

    def suggest_checks(self, service: str) -> list[str]:
        """Get suggested services to check based on dependencies.

        Args:
            service: The service to get suggestions for

        Returns:
            List of service names to check
        """
        result = janus.query_once(
            "debug_core:suggest_checks(Service, Checks)",
            {"Service": service},
        )
        if not _query_succeeded(result):
            return []
        return list(result.get("Checks", []))

    def has_cycle(self, service: str) -> bool:
        """Check if there's a dependency cycle involving this service.

        Args:
            service: The service to check

        Returns:
            True if a cycle exists
        """
        result = janus.query_once(
            "debug_core:has_cycle(Service)",
            {"Service": service},
        )
        return _query_succeeded(result)

    def get_dependencies(self, service: str) -> list[str]:
        """Get all direct dependencies for a service.

        Args:
            service: The service to query

        Returns:
            List of service names this service depends on
        """
        result = janus.query_once(
            "debug_core:get_dependencies(Service, Deps)",
            {"Service": service},
        )
        if not _query_succeeded(result):
            return []
        return list(result.get("Deps", []))

    def get_errors(self, service: str) -> list[str]:
        """Get all errors for a service.

        Args:
            service: The service to query

        Returns:
            List of error symptoms
        """
        result = janus.query_once(
            "debug_core:get_errors(Service, Errors)",
            {"Service": service},
        )
        if not _query_succeeded(result):
            return []
        return list(result.get("Errors", []))

    def get_all_services(self) -> list[str]:
        """Get all known services.

        Returns:
            List of all service names
        """
        result = janus.query_once("debug_core:get_all_services(Services)")
        if not _query_succeeded(result):
            return []
        return list(result.get("Services", []))

    def impact_analysis(self, service: str) -> list[str]:
        """Find all services that would be affected if this service fails.

        Args:
            service: The service to analyze

        Returns:
            List of affected service names
        """
        result = janus.query_once(
            "debug_core:impact_analysis(Service, Affected)",
            {"Service": service},
        )
        if not _query_succeeded(result):
            return []
        return list(result.get("Affected", []))

    def query(self, prolog_query: str) -> list[dict[str, Any]]:
        """Run an arbitrary Prolog query.

        Args:
            prolog_query: A Prolog query string (without trailing period)

        Returns:
            List of solution dictionaries
        """
        solutions = []
        try:
            for solution in janus.query(prolog_query):
                # Convert any Prolog-specific types to Python types
                solutions.append({k: self._convert_value(v) for k, v in solution.items()})
        except Exception as e:
            raise PrologQueryError(f"Query failed: {prolog_query}") from e
        return solutions

    def query_once(self, prolog_query: str) -> dict[str, Any] | None:
        """Run a Prolog query and return the first solution.

        Args:
            prolog_query: A Prolog query string (without trailing period)

        Returns:
            First solution dictionary, or None if no solution
        """
        result = janus.query_once(prolog_query)
        if not _query_succeeded(result):
            return None
        return {k: self._convert_value(v) for k, v in result.items()}

    def _convert_value(self, value: Any) -> Any:
        """Convert Prolog values to Python-native types."""
        if isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, list):
            return [self._convert_value(v) for v in value]
        if isinstance(value, dict):
            return {k: self._convert_value(v) for k, v in value.items()}
        # For other types (atoms, etc.), convert to string
        return str(value)


class PrologQueryError(Exception):
    """Raised when a Prolog query fails."""

    pass
