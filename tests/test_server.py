"""Tests for the MCP server."""

import json

import pytest

from prolog_debug_mcp.server import call_tool, get_engine


@pytest.fixture(autouse=True)
def clean_engine():
    """Ensure clean state before each test."""
    engine = get_engine()
    engine.clear_all()
    yield
    engine.clear_all()


class TestAssertDependency:
    """Tests for assert_dependency tool."""

    @pytest.mark.asyncio
    async def test_assert_dependency(self):
        """Test adding a dependency."""
        result = await call_tool("assert_dependency", {
            "service": "webapp",
            "depends_on": "database"
        })
        assert len(result) == 1
        assert "Added dependency: webapp → database" in result[0].text

    @pytest.mark.asyncio
    async def test_assert_multiple_dependencies(self):
        """Test adding multiple dependencies."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "cache"})

        result = await call_tool("get_status", {})
        status = json.loads(result[0].text)
        assert set(status["services"]["webapp"]["dependencies"]) == {"database", "cache"}


class TestAssertError:
    """Tests for assert_error tool."""

    @pytest.mark.asyncio
    async def test_assert_error(self):
        """Test recording an error."""
        result = await call_tool("assert_error", {
            "service": "webapp",
            "symptom": "500_error"
        })
        assert len(result) == 1
        assert "Recorded error: webapp has symptom '500_error'" in result[0].text


class TestFindRootCauses:
    """Tests for find_root_causes tool."""

    @pytest.mark.asyncio
    async def test_find_root_causes(self):
        """Test finding root causes through dependencies."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})
        await call_tool("assert_error", {"service": "webapp", "symptom": "500_error"})
        await call_tool("assert_error", {"service": "database", "symptom": "connection_refused"})

        result = await call_tool("find_root_causes", {"service": "webapp"})
        data = json.loads(result[0].text)

        assert data["service"] == "webapp"
        assert len(data["root_causes"]) == 1
        assert data["root_causes"][0]["symptom"] == "connection_refused"
        assert data["root_causes"][0]["path"] == ["webapp", "database"]

    @pytest.mark.asyncio
    async def test_no_errors(self):
        """Test when no errors are recorded."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})

        result = await call_tool("find_root_causes", {"service": "webapp"})
        assert "No errors recorded" in result[0].text


class TestSuggestChecks:
    """Tests for suggest_checks tool."""

    @pytest.mark.asyncio
    async def test_suggest_checks(self):
        """Test getting check suggestions."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "cache"})

        result = await call_tool("suggest_checks", {"service": "webapp"})
        data = json.loads(result[0].text)

        assert set(data["suggested_checks"]) == {"database", "cache"}

    @pytest.mark.asyncio
    async def test_no_dependencies(self):
        """Test suggestions when there are no dependencies."""
        result = await call_tool("suggest_checks", {"service": "isolated"})
        assert "No dependencies recorded" in result[0].text


class TestImpactAnalysis:
    """Tests for impact_analysis tool."""

    @pytest.mark.asyncio
    async def test_impact_analysis(self):
        """Test impact analysis."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})
        await call_tool("assert_dependency", {"service": "api", "depends_on": "database"})

        result = await call_tool("impact_analysis", {"service": "database"})
        data = json.loads(result[0].text)

        assert set(data["affected_services"]) == {"webapp", "api"}

    @pytest.mark.asyncio
    async def test_no_impact(self):
        """Test when nothing depends on the service."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})

        result = await call_tool("impact_analysis", {"service": "webapp"})
        assert "No services depend on webapp" in result[0].text


class TestCheckCycles:
    """Tests for check_cycles tool."""

    @pytest.mark.asyncio
    async def test_no_cycle(self):
        """Test when there's no cycle."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})

        result = await call_tool("check_cycles", {"service": "webapp"})
        assert "No cycles detected" in result[0].text

    @pytest.mark.asyncio
    async def test_has_cycle(self):
        """Test cycle detection."""
        await call_tool("assert_dependency", {"service": "a", "depends_on": "b"})
        await call_tool("assert_dependency", {"service": "b", "depends_on": "a"})

        result = await call_tool("check_cycles", {"service": "a"})
        assert "Cycle detected" in result[0].text


class TestGetStatus:
    """Tests for get_status tool."""

    @pytest.mark.asyncio
    async def test_get_status(self):
        """Test getting session status."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})
        await call_tool("assert_error", {"service": "webapp", "symptom": "500_error"})

        result = await call_tool("get_status", {})
        status = json.loads(result[0].text)

        assert "webapp" in status["services"]
        assert "database" in status["services"]
        assert status["services"]["webapp"]["dependencies"] == ["database"]
        assert status["services"]["webapp"]["errors"] == ["500_error"]

    @pytest.mark.asyncio
    async def test_empty_status(self):
        """Test status when nothing is recorded."""
        result = await call_tool("get_status", {})
        assert "No services recorded" in result[0].text


class TestClearSession:
    """Tests for clear_session tool."""

    @pytest.mark.asyncio
    async def test_clear_session(self):
        """Test clearing the session."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})
        await call_tool("assert_error", {"service": "webapp", "symptom": "500_error"})

        result = await call_tool("clear_session", {})
        assert "Session cleared" in result[0].text

        status_result = await call_tool("get_status", {})
        assert "No services recorded" in status_result[0].text


class TestQuery:
    """Tests for raw query tool."""

    @pytest.mark.asyncio
    async def test_query(self):
        """Test running a raw Prolog query."""
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "database"})

        # Note: Must use module prefix for dynamic predicates
        result = await call_tool("query", {"prolog_query": "debug_core:depends(X, Y)"})
        data = json.loads(result[0].text)

        assert len(data["solutions"]) == 1
        assert data["solutions"][0]["X"] == "webapp"
        assert data["solutions"][0]["Y"] == "database"

    @pytest.mark.asyncio
    async def test_query_no_solutions(self):
        """Test query with no solutions."""
        result = await call_tool("query", {"prolog_query": "debug_core:depends(nonexistent, something)"})
        assert "No solutions found" in result[0].text


class TestIntegration:
    """Integration tests simulating real usage."""

    @pytest.mark.asyncio
    async def test_webapp_database_redis_scenario(self):
        """Test the example scenario from the plan."""
        # Setup dependencies
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "postgres"})
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "redis"})

        # Record errors
        await call_tool("assert_error", {"service": "webapp", "symptom": "500_error"})
        await call_tool("assert_error", {"service": "redis", "symptom": "crashloopbackoff"})

        # Find root causes
        result = await call_tool("find_root_causes", {"service": "webapp"})
        data = json.loads(result[0].text)

        assert len(data["root_causes"]) == 1
        assert data["root_causes"][0]["symptom"] == "crashloopbackoff"
        assert data["root_causes"][0]["path"] == ["webapp", "redis"]

    @pytest.mark.asyncio
    async def test_complex_dependency_chain(self):
        """Test a more complex dependency scenario."""
        # webapp -> api -> database -> disk
        await call_tool("assert_dependency", {"service": "webapp", "depends_on": "api"})
        await call_tool("assert_dependency", {"service": "api", "depends_on": "database"})
        await call_tool("assert_dependency", {"service": "database", "depends_on": "disk"})

        # Errors cascade up
        await call_tool("assert_error", {"service": "webapp", "symptom": "503_error"})
        await call_tool("assert_error", {"service": "api", "symptom": "timeout"})
        await call_tool("assert_error", {"service": "database", "symptom": "slow_queries"})
        await call_tool("assert_error", {"service": "disk", "symptom": "io_error"})

        # Root cause should be disk
        result = await call_tool("find_root_causes", {"service": "webapp"})
        data = json.loads(result[0].text)

        # Find the deepest path
        paths = [c["path"] for c in data["root_causes"]]
        assert ["webapp", "api", "database", "disk"] in paths
