"""MCP server exposing SWI-Prolog as a debugging/diagnostic reasoning engine."""

import json
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import GetPromptResult, Prompt, PromptMessage, TextContent, Tool

from .prolog_engine import PrologEngine, PrologQueryError

# Create the MCP server
server = Server("prolog-debug")

# Global Prolog engine instance
_engine: PrologEngine | None = None


def get_engine() -> PrologEngine:
    """Get or create the Prolog engine singleton."""
    global _engine
    if _engine is None:
        _engine = PrologEngine()
    return _engine


# Define available tools
TOOLS = [
    Tool(
        name="assert_dependency",
        description="Add a dependency relationship: service depends on depends_on. "
        "IMPORTANT: Prolog uses exact string matching — 'webapp', 'web-app', and 'WebApp' "
        "are three different services. Call get_status first to check existing names. "
        "Use lowercase_underscores consistently.",
        inputSchema={
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The service that has the dependency",
                },
                "depends_on": {
                    "type": "string",
                    "description": "The service it depends on",
                },
            },
            "required": ["service", "depends_on"],
        },
    ),
    Tool(
        name="assert_error",
        description="Record an observed error or symptom for a service. "
        "Service name must exactly match what was used in assert_dependency — "
        "call get_status to verify. Use snake_case for symptom names.",
        inputSchema={
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The service experiencing the error",
                },
                "symptom": {
                    "type": "string",
                    "description": "Description of the error or symptom (e.g., '500_error', 'timeout', 'crashloopbackoff')",
                },
            },
            "required": ["service", "symptom"],
        },
    ),
    Tool(
        name="find_root_causes",
        description="Trace through the dependency graph to find root causes of a service's errors. "
        "Returns each root cause with the full causal path. "
        "Only finds causes through asserted dependencies — if a dependency is missing "
        "from the graph, its failure won't appear. If results seem incomplete, "
        "call get_status to verify the graph is correct before concluding.",
        inputSchema={
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The service to analyze for root causes",
                },
            },
            "required": ["service"],
        },
    ),
    Tool(
        name="suggest_checks",
        description="List all dependencies of a service to investigate. "
        "Use this before recording errors, when you know something is wrong but "
        "haven't identified which services are failing. "
        "Once you have error data, use find_root_causes instead.",
        inputSchema={
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The service to get suggestions for",
                },
            },
            "required": ["service"],
        },
    ),
    Tool(
        name="impact_analysis",
        description="Find all services that would be affected if a given service fails. "
        "Useful for understanding blast radius.",
        inputSchema={
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The service to analyze impact for",
                },
            },
            "required": ["service"],
        },
    ),
    Tool(
        name="check_cycles",
        description="Check if there are any dependency cycles involving a service. "
        "Cycles can cause cascading failures.",
        inputSchema={
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The service to check for cycles",
                },
            },
            "required": ["service"],
        },
    ),
    Tool(
        name="get_status",
        description="Get the current status of the debugging session: all services, "
        "their dependencies, and any recorded errors.",
        inputSchema={
            "type": "object",
            "properties": {},
        },
    ),
    Tool(
        name="clear_session",
        description="Clear all asserted facts (dependencies and errors) and start fresh.",
        inputSchema={
            "type": "object",
            "properties": {},
        },
    ),
    Tool(
        name="query",
        description="Run an arbitrary Prolog query (advanced). "
        "The query should be valid Prolog without a trailing period. "
        "Available predicates: depends/2, error/2, root_cause/3, path_to/3.",
        inputSchema={
            "type": "object",
            "properties": {
                "prolog_query": {
                    "type": "string",
                    "description": "The Prolog query to execute (e.g., 'depends(X, Y)')",
                },
            },
            "required": ["prolog_query"],
        },
    ),
]


PROMPTS = [
    Prompt(
        name="debug-workflow",
        description="Instructions for using the Prolog debugging tools to find root causes",
    ),
]

DEBUG_WORKFLOW_PROMPT = """\
# Prolog Debugging Workflow

Use these tools to diagnose system failures through logical reasoning.

## Critical: Naming Consistency

Prolog uses exact string matching. Inconsistent names create disconnected facts:
- "webapp", "web-app", "WebApp", "frontend" are ALL DIFFERENT services
- Pick ONE canonical name per service and use it consistently
- Use `get_status` to see existing names before adding new facts
- Recommended: lowercase with underscores (e.g., "auth_service", "user_db")

Before asserting, check: "Have I already referred to this service by another name?"

## Workflow

1. **Model the system** - Use `assert_dependency` to define service relationships:
   - `assert_dependency("webapp", "database")` means webapp depends on database
   - Build the full dependency graph before analyzing

2. **Record symptoms** - Use `assert_error` for each observed failure:
   - `assert_error("webapp", "500_error")`
   - `assert_error("redis", "crashloopbackoff")`
   - Use descriptive symptom names (snake_case recommended)

3. **Find root causes** - Use `find_root_causes` on the failing service:
   - Returns paths tracing from the symptom to the deepest failing dependency
   - A root cause is a service with errors that has no failing dependencies

4. **Interpret results** - The path shows the causal chain:
   - `["webapp", "api", "database"]` means: webapp failed because api failed because database failed
   - The last service in the path is the root cause to investigate

## Example

User reports: "Our webapp is returning 500 errors"

```
assert_dependency("webapp", "api")
assert_dependency("webapp", "cache")
assert_dependency("api", "database")
assert_error("webapp", "500_error")
assert_error("api", "timeout")
assert_error("database", "connection_refused")
find_root_causes("webapp")
```

Result: `{"root_causes": [{"symptom": "connection_refused", "path": ["webapp", "api", "database"]}]}`

Interpretation: The database connection issue is causing API timeouts, which cause webapp 500s.

## Other useful tools

- `get_status` - See current dependency graph and all recorded errors
- `suggest_checks` - List dependencies to investigate for a service
- `impact_analysis` - Find what breaks if a service fails
- `check_cycles` - Detect circular dependencies
- `clear_session` - Reset and start fresh

## Maintaining consistency across the conversation

When the user mentions a service:
1. Check `get_status` to see if it matches an existing name
2. If the user says "the web app" and you have "webapp", use "webapp"
3. If the user introduces a new name, normalize it (lowercase, underscores) and use that going forward
4. If ambiguous, ask: "Is 'auth-service' the same as 'auth_api' from earlier?"

The knowledge base persists across the conversation. Every fact you assert stays until `clear_session`.
"""


@server.list_prompts()
async def list_prompts() -> list[Prompt]:
    """List available prompts."""
    return PROMPTS


@server.get_prompt()
async def get_prompt(name: str) -> GetPromptResult:
    """Get a prompt by name."""
    if name == "debug-workflow":
        return GetPromptResult(
            messages=[
                PromptMessage(
                    role="user",
                    content=TextContent(type="text", text=DEBUG_WORKFLOW_PROMPT),
                )
            ]
        )
    raise ValueError(f"Unknown prompt: {name}")


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List available tools."""
    return TOOLS


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool calls."""
    engine = get_engine()

    try:
        if name == "assert_dependency":
            service = arguments["service"]
            depends_on = arguments["depends_on"]
            success = engine.assert_dependency(service, depends_on)
            if success:
                result = f"Added dependency: {service} → {depends_on}"
            else:
                result = f"Failed to add dependency: {service} → {depends_on}"

        elif name == "assert_error":
            service = arguments["service"]
            symptom = arguments["symptom"]
            success = engine.assert_error(service, symptom)
            if success:
                result = f"Recorded error: {service} has symptom '{symptom}'"
            else:
                result = f"Failed to record error for {service}"

        elif name == "find_root_causes":
            service = arguments["service"]
            causes = engine.find_root_causes(service)
            if causes:
                result = json.dumps({"service": service, "root_causes": causes}, indent=2)
            else:
                errors = engine.get_errors(service)
                if not errors:
                    result = f"No errors recorded for {service}. Use assert_error first."
                else:
                    result = f"No root causes found for {service}. The errors may be local to this service."

        elif name == "suggest_checks":
            service = arguments["service"]
            checks = engine.suggest_checks(service)
            if checks:
                result = json.dumps(
                    {"service": service, "suggested_checks": checks}, indent=2
                )
            else:
                result = f"No dependencies recorded for {service}. Nothing to check."

        elif name == "impact_analysis":
            service = arguments["service"]
            affected = engine.impact_analysis(service)
            if affected:
                result = json.dumps(
                    {"service": service, "affected_services": affected}, indent=2
                )
            else:
                result = f"No services depend on {service}. Impact is isolated."

        elif name == "check_cycles":
            service = arguments["service"]
            has_cycle = engine.has_cycle(service)
            if has_cycle:
                result = f"⚠️ Cycle detected involving {service}! This can cause cascading failures."
            else:
                result = f"No cycles detected involving {service}."

        elif name == "get_status":
            services = engine.get_all_services()
            status = {"services": {}}
            for svc in services:
                status["services"][svc] = {
                    "dependencies": engine.get_dependencies(svc),
                    "errors": engine.get_errors(svc),
                }
            if services:
                result = json.dumps(status, indent=2)
            else:
                result = "No services recorded yet. Use assert_dependency and assert_error to add data."

        elif name == "clear_session":
            engine.clear_all()
            result = "Session cleared. All dependencies and errors have been removed."

        elif name == "query":
            prolog_query = arguments["prolog_query"]
            solutions = engine.query(prolog_query)
            if solutions:
                result = json.dumps({"query": prolog_query, "solutions": solutions}, indent=2)
            else:
                result = f"No solutions found for query: {prolog_query}"

        else:
            result = f"Unknown tool: {name}"

    except PrologQueryError as e:
        result = f"Prolog error: {e}"
    except Exception as e:
        result = f"Error: {e}"

    return [TextContent(type="text", text=result)]


async def run_server():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main():
    """Entry point for the MCP server."""
    import asyncio

    asyncio.run(run_server())


if __name__ == "__main__":
    main()
