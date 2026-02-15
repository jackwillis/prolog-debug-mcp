"""Tests for the Prolog engine wrapper."""

import pytest

from prolog_debug_mcp.prolog_engine import PrologEngine, PrologQueryError


@pytest.fixture
def engine():
    """Create a fresh Prolog engine for each test."""
    eng = PrologEngine()
    eng.clear_all()  # Ensure clean state
    return eng


class TestDependencies:
    """Tests for dependency management."""

    def test_assert_dependency(self, engine: PrologEngine):
        """Test asserting a dependency."""
        assert engine.assert_dependency("webapp", "database")
        deps = engine.get_dependencies("webapp")
        assert "database" in deps

    def test_multiple_dependencies(self, engine: PrologEngine):
        """Test a service with multiple dependencies."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("webapp", "cache")
        engine.assert_dependency("webapp", "auth")

        deps = engine.get_dependencies("webapp")
        assert set(deps) == {"database", "cache", "auth"}

    def test_dependency_chain(self, engine: PrologEngine):
        """Test a chain of dependencies."""
        engine.assert_dependency("webapp", "api")
        engine.assert_dependency("api", "database")
        engine.assert_dependency("database", "disk")

        assert engine.get_dependencies("webapp") == ["api"]
        assert engine.get_dependencies("api") == ["database"]
        assert engine.get_dependencies("database") == ["disk"]

    def test_retract_dependency(self, engine: PrologEngine):
        """Test removing a dependency."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("webapp", "cache")

        engine.retract_dependency("webapp", "cache")
        deps = engine.get_dependencies("webapp")
        assert deps == ["database"]

    def test_no_duplicate_dependencies(self, engine: PrologEngine):
        """Test that duplicate dependencies are ignored."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("webapp", "database")

        deps = engine.get_dependencies("webapp")
        assert deps == ["database"]


class TestErrors:
    """Tests for error/symptom management."""

    def test_assert_error(self, engine: PrologEngine):
        """Test asserting an error."""
        assert engine.assert_error("webapp", "500_error")
        errors = engine.get_errors("webapp")
        assert "500_error" in errors

    def test_multiple_errors(self, engine: PrologEngine):
        """Test multiple errors for the same service."""
        engine.assert_error("webapp", "500_error")
        engine.assert_error("webapp", "timeout")
        engine.assert_error("webapp", "connection_refused")

        errors = engine.get_errors("webapp")
        assert set(errors) == {"500_error", "timeout", "connection_refused"}

    def test_retract_error(self, engine: PrologEngine):
        """Test removing an error."""
        engine.assert_error("webapp", "500_error")
        engine.assert_error("webapp", "timeout")

        engine.retract_error("webapp", "timeout")
        errors = engine.get_errors("webapp")
        assert errors == ["500_error"]


class TestRootCauseAnalysis:
    """Tests for root cause finding."""

    def test_simple_root_cause(self, engine: PrologEngine):
        """Test finding a simple root cause (no dependencies)."""
        engine.assert_error("database", "connection_refused")

        causes = engine.find_root_causes("database")
        assert len(causes) == 1
        assert causes[0]["symptom"] == "connection_refused"
        assert causes[0]["path"] == ["database"]

    def test_root_cause_through_dependency(self, engine: PrologEngine):
        """Test finding root cause through dependency chain."""
        engine.assert_dependency("webapp", "database")
        engine.assert_error("webapp", "500_error")
        engine.assert_error("database", "disk_full")

        causes = engine.find_root_causes("webapp")
        assert len(causes) == 1
        assert causes[0]["symptom"] == "disk_full"
        assert causes[0]["path"] == ["webapp", "database"]

    def test_deep_root_cause(self, engine: PrologEngine):
        """Test finding root cause through deep dependency chain."""
        engine.assert_dependency("webapp", "api")
        engine.assert_dependency("api", "database")
        engine.assert_dependency("database", "disk")

        engine.assert_error("webapp", "500_error")
        engine.assert_error("api", "timeout")
        engine.assert_error("database", "slow_queries")
        engine.assert_error("disk", "io_error")

        causes = engine.find_root_causes("webapp")
        # Should trace all the way to disk
        assert any(c["path"] == ["webapp", "api", "database", "disk"] for c in causes)

    def test_multiple_root_causes(self, engine: PrologEngine):
        """Test when there are multiple possible root causes."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("webapp", "cache")

        engine.assert_error("webapp", "500_error")
        engine.assert_error("database", "connection_refused")
        engine.assert_error("cache", "eviction_error")

        causes = engine.find_root_causes("webapp")
        assert len(causes) == 2
        paths = [c["path"] for c in causes]
        assert ["webapp", "database"] in paths
        assert ["webapp", "cache"] in paths

    def test_no_errors_no_causes(self, engine: PrologEngine):
        """Test that no errors means no root causes."""
        engine.assert_dependency("webapp", "database")

        causes = engine.find_root_causes("webapp")
        assert causes == []

    def test_healthy_dependency_not_root_cause(self, engine: PrologEngine):
        """Test that healthy dependencies are not reported as root causes."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("webapp", "cache")

        engine.assert_error("webapp", "500_error")
        engine.assert_error("cache", "connection_error")
        # database is healthy

        causes = engine.find_root_causes("webapp")
        # Only cache should be a root cause
        assert len(causes) == 1
        assert causes[0]["path"] == ["webapp", "cache"]


class TestCycleDetection:
    """Tests for dependency cycle detection."""

    def test_no_cycle(self, engine: PrologEngine):
        """Test that no cycle is detected in a DAG."""
        engine.assert_dependency("webapp", "api")
        engine.assert_dependency("api", "database")

        assert not engine.has_cycle("webapp")
        assert not engine.has_cycle("api")
        assert not engine.has_cycle("database")

    def test_simple_cycle(self, engine: PrologEngine):
        """Test detection of a simple cycle."""
        engine.assert_dependency("a", "b")
        engine.assert_dependency("b", "a")

        assert engine.has_cycle("a")
        assert engine.has_cycle("b")

    def test_indirect_cycle(self, engine: PrologEngine):
        """Test detection of an indirect cycle."""
        engine.assert_dependency("a", "b")
        engine.assert_dependency("b", "c")
        engine.assert_dependency("c", "a")

        assert engine.has_cycle("a")
        assert engine.has_cycle("b")
        assert engine.has_cycle("c")


class TestSuggestChecks:
    """Tests for check suggestions."""

    def test_suggest_checks(self, engine: PrologEngine):
        """Test getting suggestions for what to check."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("webapp", "cache")
        engine.assert_dependency("webapp", "auth")

        checks = engine.suggest_checks("webapp")
        assert set(checks) == {"database", "cache", "auth"}

    def test_no_dependencies(self, engine: PrologEngine):
        """Test suggestions when there are no dependencies."""
        checks = engine.suggest_checks("isolated_service")
        assert checks == []


class TestImpactAnalysis:
    """Tests for impact analysis."""

    def test_no_dependents(self, engine: PrologEngine):
        """Test impact analysis when nothing depends on the service."""
        engine.assert_dependency("webapp", "database")

        affected = engine.impact_analysis("webapp")
        assert affected == []

    def test_direct_dependents(self, engine: PrologEngine):
        """Test finding direct dependents."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("api", "database")

        affected = engine.impact_analysis("database")
        assert set(affected) == {"webapp", "api"}


class TestSessionManagement:
    """Tests for session management."""

    def test_clear_all(self, engine: PrologEngine):
        """Test clearing all facts."""
        engine.assert_dependency("webapp", "database")
        engine.assert_error("webapp", "500_error")

        engine.clear_all()

        assert engine.get_all_services() == []
        assert engine.get_dependencies("webapp") == []
        assert engine.get_errors("webapp") == []

    def test_get_all_services(self, engine: PrologEngine):
        """Test getting all known services."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("api", "cache")
        engine.assert_error("auth", "timeout")

        services = engine.get_all_services()
        assert set(services) == {"webapp", "database", "api", "cache", "auth"}


class TestRawQueries:
    """Tests for raw Prolog query execution."""

    def test_simple_query(self, engine: PrologEngine):
        """Test running a simple query."""
        engine.assert_dependency("webapp", "database")

        # Note: Must use module prefix for dynamic predicates
        solutions = engine.query("debug_core:depends(X, Y)")
        assert len(solutions) == 1
        assert solutions[0]["X"] == "webapp"
        assert solutions[0]["Y"] == "database"

    def test_query_once(self, engine: PrologEngine):
        """Test running a query that returns one solution."""
        engine.assert_dependency("webapp", "database")
        engine.assert_dependency("api", "database")

        result = engine.query_once("debug_core:depends(X, database)")
        assert result is not None
        assert result["X"] in ["webapp", "api"]

    def test_no_solutions(self, engine: PrologEngine):
        """Test query with no solutions."""
        solutions = engine.query("debug_core:depends(nonexistent, something)")
        assert solutions == []

        result = engine.query_once("debug_core:depends(nonexistent, something)")
        assert result is None
