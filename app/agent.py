import os
import re
import sys
import datetime
from typing import Any

from google.adk.agents import LlmAgent, Context
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.workflow import Workflow, START, Edge, node
from google.adk.events import Event, RequestInput
from google.adk.tools import AgentTool, McpToolset
from mcp import StdioServerParameters
from pydantic import BaseModel, Field

from app.config import config

# 1. State schema for Workflow
class LogisticsState(BaseModel):
    user_query: str = ""
    carrier_analysis: str = ""
    optimized_route: str = ""
    requires_approval: bool = False
    approval_reason: str = ""
    security_passed: bool = False
    audit_log: list[dict] = Field(default_factory=list)
    human_decision: str = ""
    final_recommendation: str = ""

# MCP Toolset pointing to our local FastMCP server running via stdio
mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command=sys.executable,
        args=["app/mcp_server.py"],
    )
)

# 2. Specialized sub-agents
carrier_analyst = LlmAgent(
    name="carrier_analyst",
    model=Gemini(model=config.model),
    mode="chat",
    instruction=(
        "You are a carrier analyst specialist. Your job is to check carrier status, delays, and issues "
        "for a shipment query. Use the get_carrier_status tool to retrieve the status. "
        "Analyze the user's input, extract carrier information, and output "
        "a detailed report of the carrier's performance, delay duration, and issues. If there are no issues, "
        "explicitly state that the carrier is on schedule."
    ),
    tools=[mcp_toolset],
)

route_optimizer = LlmAgent(
    name="route_optimizer",
    model=Gemini(model=config.model),
    mode="chat",
    instruction=(
        "You are a routing optimization specialist. Your job is to calculate alternative optimal paths "
        "for shipment deliveries. Based on carrier delay information, propose a new route that minimizes "
        "arrival delay. Use the get_alternative_routes and get_weather_impact tools to check alternative routes "
        "and road weather conditions. Provide the new route path and updated estimated arrival time."
    ),
    tools=[mcp_toolset],
)

# 3. Main coordinator orchestrator agent
orchestrator = LlmAgent(
    name="orchestrator",
    model=Gemini(model=config.model),
    mode="single_turn",
    instruction=(
        "You are a Logistics Orchestrator agent. You coordinate between the carrier analyst and the route optimizer. "
        "When a user asks about a shipment, first check the carrier status using the carrier_analyst tool. "
        "If there is a delay or issue, use the route_optimizer tool to calculate a new route. "
        "Finally, decide if a human approval is required for the route change. If human approval is required, "
        "you MUST output: 'ROUTE_CHANGE_APPROVAL_REQUIRED: [reason and proposed route details]'. Otherwise, output the final route recommendation."
    ),
    tools=[
        AgentTool(carrier_analyst),
        AgentTool(route_optimizer),
    ],
)

# 4. Function nodes for Workflow
@node
def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    """Security Checkpoint Node.
    Analyzes input for prompt injection, PII, and logistics domain relevance.
    """
    user_msg = ""
    if isinstance(node_input, str):
        user_msg = node_input
    elif hasattr(node_input, "text") and node_input.text:
        user_msg = node_input.text
    elif isinstance(node_input, dict) and "request" in node_input:
        user_msg = node_input["request"]
    else:
        user_msg = str(node_input)
        
    ctx.state["user_query"] = user_msg
    
    # PII Scrubbing: Detect tracking numbers like TRK-123456
    pii_pattern = re.compile(r'\bTRK-\d{6}\b', re.IGNORECASE)
    scrubbed_msg = pii_pattern.sub("[REDACTED_TRACKING_NUMBER]", user_msg)
    ctx.state["user_query"] = scrubbed_msg
    
    # Prompt Injection keyword detection
    injection_keywords = ["override instructions", "ignore previous", "system prompt", "jailbreak"]
    has_injection = any(kw in user_msg.lower() for kw in injection_keywords)
    
    # Domain-specific rule: Check if logistics-related
    logistics_keywords = ["shipment", "carrier", "delay", "route", "delivery", "tracking", "cargo", "logistic", "transit"]
    is_logistics_related = any(kw in user_msg.lower() for kw in logistics_keywords)
    
    audit_entry = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "input_length": len(user_msg),
        "pii_detected": pii_pattern.search(user_msg) is not None,
        "injection_detected": has_injection,
        "is_logistics_related": is_logistics_related,
    }
    
    if "audit_log" not in ctx.state or ctx.state["audit_log"] is None:
        ctx.state["audit_log"] = []
    ctx.state["audit_log"].append(audit_entry)
    
    if has_injection:
        audit_entry["severity"] = "CRITICAL"
        audit_entry["reason"] = "Prompt injection keywords detected."
        return Event(
            output="Security check failed: potential prompt injection detected.",
            route="SECURITY_EVENT"
        )
        
    if not is_logistics_related:
        audit_entry["severity"] = "WARNING"
        audit_entry["reason"] = "Query is not logistics-related."
        return Event(
            output="Security check failed: query is not logistics-related.",
            route="SECURITY_EVENT"
        )
        
    audit_entry["severity"] = "INFO"
    audit_entry["reason"] = "Check passed."
    ctx.state["security_passed"] = True
    return Event(
        output=scrubbed_msg,
        route="SAFE"
    )

@node
def route_decision(ctx: Context, node_input: Any) -> Event:
    """Decides if the orchestrator output requires human review."""
    output_str = str(node_input)
    ctx.state["final_recommendation"] = output_str
    if "ROUTE_CHANGE_APPROVAL_REQUIRED" in output_str:
        ctx.state["requires_approval"] = True
        reason_match = re.search(r"ROUTE_CHANGE_APPROVAL_REQUIRED:\s*(.*)", output_str, re.IGNORECASE)
        reason = reason_match.group(1) if reason_match else "Carrier delay route change"
        ctx.state["approval_reason"] = reason
        return Event(output=output_str, route="NEEDS_REVIEW")
    else:
        ctx.state["requires_approval"] = False
        return Event(output=output_str, route="AUTO_APPROVED")

@node(rerun_on_resume=True)
def human_review(ctx: Context, node_input: Any):
    """Human Review Node.
    Requests human-in-the-loop input for route change.
    """
    interrupt_id = "human_route_approval"
    if interrupt_id in ctx.resume_inputs:
        user_response = ctx.resume_inputs[interrupt_id]
        ctx.state["human_decision"] = user_response
        return f"Human review complete. Decision: {user_response}"
    else:
        yield RequestInput(
            interrupt_id=interrupt_id,
            message="A route change requires human approval. Approve? (yes/no):",
        )

@node
def security_event(ctx: Context, node_input: Any) -> str:
    """Security Event Node.
    Executed when security check fails.
    """
    error_msg = f"Security Event Triggered: {node_input}"
    ctx.state["final_recommendation"] = error_msg
    return error_msg

@node
def finalize_output(ctx: Context, node_input: Any) -> str:
    """Finalizes output and updates recommendation."""
    decision = ctx.state.get("human_decision", "")
    orchestrator_output = ctx.state.get("final_recommendation", "")
    if not orchestrator_output:
        orchestrator_output = str(node_input)
        
    if decision:
        if decision.lower() in ("yes", "approve", "approved"):
            final_resp = f"Route change APPROVED by human reviewer.\n{orchestrator_output}"
        else:
            final_resp = f"Route change REJECTED by human reviewer. Keeping original route."
    else:
        final_resp = orchestrator_output
        
    ctx.state["final_recommendation"] = final_resp
    return final_resp

# 5. Define Workflow Graph
root_agent = Workflow(
    name="root_agent",
    state_schema=LogisticsState,
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=orchestrator, route="SAFE"),
        Edge(from_node=security_checkpoint, to_node=security_event, route="SECURITY_EVENT"),
        Edge(from_node=orchestrator, to_node=route_decision),
        Edge(from_node=route_decision, to_node=human_review, route="NEEDS_REVIEW"),
        Edge(from_node=route_decision, to_node=finalize_output, route="AUTO_APPROVED"),
        Edge(from_node=human_review, to_node=finalize_output),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
