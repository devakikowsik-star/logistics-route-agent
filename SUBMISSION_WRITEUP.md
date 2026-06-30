# ADK Agent Builder Submission Write-Up

## Problem Statement
In logistics operations, carrier delays due to weather, mechanical failure, or route congestion can lead to cascading supply chain disruptions, missed SLA targets, and customer dissatisfaction. Manually tracking carrier delays, calculating alternative routes, and obtaining approvals is time-consuming and prone to human error. There is a critical need for an automated system that monitors cargo delays in real-time, designs optimal alternative routes, filters out security threats, and seamlessly integrates a human-in-the-loop review for decision validation.

## Solution Architecture

```mermaid
graph TD
    START --> Sec[Security Checkpoint]
    Sec -- UNSAFE --> SecEv[Security Event Node]
    Sec -- SAFE --> Orch[Logistics Orchestrator]
    Orch --> RouteDec[Route Decision Node]
    RouteDec -- AUTO_APPROVED --> Final[Finalize Output]
    RouteDec -- NEEDS_REVIEW --> HITL[Human Review Node]
    HITL --> Final
    
    Orch --> |AgentTool| Analyst[Carrier Analyst Sub-Agent]
    Orch --> |AgentTool| Optimizer[Route Optimizer Sub-Agent]
    
    Analyst <--> |Stdio| MCPSrv[MCP Server]
    Optimizer <--> |Stdio| MCPSrv
```

## Concepts Used

1. **ADK 2.0 Workflow**: Orchestrates the sequential execution of nodes, state routing, and human-in-the-loop pauses. Defined in [agent.py](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/app/agent.py).
2. **LlmAgent**: Configures specialized sub-agents (`carrier_analyst` and `route_optimizer`) and the coordinator (`orchestrator`). Defined in [agent.py](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/app/agent.py).
3. **AgentTool**: Packages sub-agents as tools for the orchestrator to dynamically delegate queries. Defined in [agent.py](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/app/agent.py).
4. **MCP Server**: Hosts specific logistics tools for real-time status and route updates using stdio transport. Implemented in [mcp_server.py](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/app/mcp_server.py).
5. **Security Checkpoint**: Intercepts queries at the START node to perform scrubbing and content filtering. Defined in [agent.py](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/app/agent.py).
6. **Agents CLI**: Project scaffolded and run locally via `agents-cli`. Configured in [agents-cli-manifest.yaml](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/agents-cli-manifest.yaml).

## Security Design

1. **PII Scrubbing**: Prevents exposing sensitive tracking IDs to external APIs by sanitizing strings matching `TRK-\d{6}`.
2. **Prompt Injection Mitigation**: Uses keyword-based filtering (`jailbreak`, `override instructions`, etc.) to intercept malicious prompts at the border and route them to a terminating security event node.
3. **Structured Audit Logging**: Logs details for every incoming query into `ctx.state["audit_log"]` with designated severity levels (`INFO`, `WARNING`, `CRITICAL`) for accountability.
4. **Domain Filtering**: Ensures the agent responds only to logistics queries, preventing misuse for unrelated tasks.

## MCP Server Design

The Model Context Protocol (MCP) server runs as a local stdio process in [mcp_server.py](file:///c:/Users/DELL/Desktop/kaggle/logistics-route-agent/app/mcp_server.py). It exposes three tools:
1. `get_carrier_status`: Retrieves delays and tracking status for carriers.
2. `get_alternative_routes`: Generates optimal alternative routes based on current delays.
3. `get_weather_impact`: Verifies the visibility and conditions on alternative routes.

## HITL Flow
Any change in cargo routing is a critical operational decision that must be validated by a human.
- The `route_decision` node inspects the orchestrator's output. If a route change is recommended, it sets `route="NEEDS_REVIEW"`.
- The `human_review` node executes next, yielding a `RequestInput` which interrupts workflow execution.
- Once approved/rejected by the user, the workflow resumes and `finalize_output` generates the final decision.

## Demo Walkthrough
- **Test Case 1 (Delay & HITL)**: Querying a delayed FedEx shipment redacts PII, runs the orchestrator tools, recommends Route B, pauses for human approval, and completes successfully once approved.
- **Test Case 2 (On-Time)**: Querying a DHL shipment returns ON_TIME. No optimization is needed, and the workflow terminates automatically with "DHL is on schedule."
- **Test Case 3 (Security Violation)**: A prompt injection query triggers the security node, generates a `CRITICAL` log, and returns a warning, terminating the workflow instantly.

## Impact / Value Statement
By integrating automated tracking, intelligent optimization, and security check gates with human verification, this agent:
- Reduces response times for transit delays from hours to seconds.
- Minimizes SLA penalties through proactive alternative routing.
- Secures company systems from injection attacks and PII leaks.
- Retains human authority over critical operational decisions.
