"""AWS Strands Agent coordinator connected to Amazon Bedrock for PARALI_BAZAAR."""

from __future__ import annotations

import math
import os
import re
from typing import Any, Dict, Optional, Sequence, Tuple

from backend.agents.prompts import build_recommendation_prompt, build_system_prompt
from backend.agents.tools import ALL_TOOLS, FARMER_TOOLS, OWNER_TOOLS

DEFAULT_BEDROCK_MODEL_ID = "us.anthropic.claude-3-7-sonnet-20250219-v1:0"
DEFAULT_AWS_REGION = "ap-south-1"
DEFAULT_TEMPERATURE = 0.2


class AgentCoordinatorError(RuntimeError):
    """Base error for Strands agent initialization or execution failures."""


class AgentDependencyError(AgentCoordinatorError):
    """Raised when required Strands SDK or AWS dependencies are unavailable."""


class AgentExecutionError(AgentCoordinatorError):
    """Raised when the Bedrock-backed agent fails to produce a valid response."""


def _resolve_model_id(model_id: Optional[str]) -> str:
    candidate = (
        model_id
        or os.getenv("PARALI_BEDROCK_MODEL_ID")
        or os.getenv("BEDROCK_MODEL_ID")
        or DEFAULT_BEDROCK_MODEL_ID
    )
    if not isinstance(candidate, str) or not candidate.strip():
        raise ValueError("Bedrock model_id must be a non-empty string.")
    return candidate.strip()


def _resolve_region_name(region_name: Optional[str]) -> str:
    candidate = (
        region_name
        or os.getenv("AWS_REGION")
        or os.getenv("AWS_DEFAULT_REGION")
        or DEFAULT_AWS_REGION
    )
    if not isinstance(candidate, str) or not candidate.strip():
        raise ValueError("AWS region_name must be a non-empty string.")
    return candidate.strip()


def _resolve_temperature(temperature: Optional[float]) -> float:
    if temperature is None:
        env_value = os.getenv("PARALI_AGENT_TEMPERATURE")
        value = DEFAULT_TEMPERATURE if env_value is None else float(env_value)
    else:
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
            raise ValueError("temperature must be a finite number between 0 and 1.")
        value = float(temperature)

    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("temperature must be a finite number between 0 and 1.")
    return value


def _normalize_role(role: Optional[str]) -> Optional[str]:
    if role is None:
        return None
    if not isinstance(role, str) or not role.strip():
        raise ValueError("role must be 'farmer', 'owner', or None.")
    normalized = role.strip().lower()
    if normalized not in {"farmer", "owner"}:
        raise ValueError("role must be 'farmer' or 'owner'.")
    return normalized


def _select_tools(
    role: Optional[str],
    tools: Optional[Sequence[Any]],
) -> list[Any]:
    if tools is not None:
        return list(tools)
    if role == "farmer":
        return list(FARMER_TOOLS)
    if role == "owner":
        return list(OWNER_TOOLS)
    return list(ALL_TOOLS)


def _load_strands_dependencies() -> Tuple[Any, Any]:
    """Lazily import Strands Agent and BedrockModel."""
    try:
        from strands import Agent
        from strands.models import BedrockModel
    except ImportError as exc:
        raise AgentDependencyError(
            "strands-agents (and boto3) must be installed to initialize the Bedrock coordinator."
        ) from exc
    return Agent, BedrockModel


def create_coordinator(
    *,
    role: Optional[str] = None,
    model_id: Optional[str] = None,
    region_name: Optional[str] = None,
    temperature: Optional[float] = None,
    tools: Optional[Sequence[Any]] = None,
    system_prompt: Optional[str] = None,
) -> Any:
    """Initialize and return a Strands Agent configured with Amazon Bedrock."""
    normalized_role = _normalize_role(role)
    resolved_model_id = _resolve_model_id(model_id)
    resolved_region = _resolve_region_name(region_name)
    resolved_temperature = _resolve_temperature(temperature)
    selected_tools = _select_tools(normalized_role, tools)
    resolved_prompt = (
        system_prompt
        if isinstance(system_prompt, str) and system_prompt.strip()
        else build_system_prompt(normalized_role)
    )
    resolved_prompt = (
        resolved_prompt.rstrip()
        + "\n\nSafety rule: Never retry a failed tool call with guessed or invented values. "
        "If required inputs for a tool are missing or unavailable, skip calling that tool and "
        "respond immediately with concise, practical, farmer-friendly advice using only the provided context. "
        "STRICTLY DO NOT invent or fabricate buyer names, distances, prices, quantities, dates, commissions, "
        "or fire-risk numbers that are not explicitly in the provided context. "
        "Write in 3 to 5 short, clear plain-text sentences (no Markdown headings like ### or **bold** markers)."
    )

    Agent, BedrockModel = _load_strands_dependencies()
    try:
        bedrock_model = BedrockModel(
            model_id=resolved_model_id,
            region_name=resolved_region,
            temperature=resolved_temperature,
        )
        return Agent(
            model=bedrock_model,
            tools=selected_tools,
            system_prompt=resolved_prompt,
        )
    except Exception as exc:
        raise AgentCoordinatorError(
            f"Failed to initialize Strands Bedrock coordinator: {exc}"
        ) from exc


def _strip_thinking_tags(text: str) -> str:
    """Remove model reasoning blocks and raw Markdown markers from user-facing output."""
    cleaned = re.sub(r"<thinking>.*?</thinking>", "", text, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("**", "").replace("__", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _extract_response_text(result: Any) -> str:
    """Extract clean text from a Strands AgentResult or message structure."""
    if isinstance(result, str) and result.strip():
        cleaned = _strip_thinking_tags(result)
        if cleaned:
            return cleaned

    message = getattr(result, "message", None)
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, list):
            chunks = [
                block.get("text", "").strip()
                for block in content
                if isinstance(block, dict) and isinstance(block.get("text"), str)
            ]
            joined = "\n".join(chunk for chunk in chunks if chunk)
            cleaned = _strip_thinking_tags(joined)
            if cleaned:
                return cleaned
        elif isinstance(content, str) and content.strip():
            cleaned = _strip_thinking_tags(content)
            if cleaned:
                return cleaned

    text = _strip_thinking_tags(str(result)) if result is not None else ""
    if not text:
        raise AgentExecutionError("The AI coordinator returned an empty response.")
    return text


def generate_recommendation(
    *,
    role: str,
    question: Optional[str] = None,
    context: Optional[Dict[str, Any]] = None,
    model_id: Optional[str] = None,
    region_name: Optional[str] = None,
    temperature: Optional[float] = None,
    tools: Optional[Sequence[Any]] = None,
    agent: Optional[Any] = None,
) -> Dict[str, Any]:
    """Run the Strands coordinator to generate an advisory plan without executing transactions."""
    normalized_role = _normalize_role(role)
    if normalized_role is None:
        raise ValueError("role must be 'farmer' or 'owner'.")

    resolved_model_id = _resolve_model_id(model_id)
    prompt = build_recommendation_prompt(
        role=normalized_role,
        question=question,
        context=context,
    )

    coordinator = (
        agent
        if agent is not None
        else create_coordinator(
            role=normalized_role,
            model_id=resolved_model_id,
            region_name=region_name,
            temperature=temperature,
            tools=tools,
        )
    )

    try:
        raw_result = coordinator(prompt)
        recommendation = _extract_response_text(raw_result)
    except AgentCoordinatorError:
        raise
    except Exception as exc:
        raise AgentExecutionError(
            f"Amazon Bedrock agent execution failed: {exc}"
        ) from exc

    return {
        "status": "success",
        "role": normalized_role,
        "recommendation": recommendation,
        "advisory_only": True,
        "requires_user_approval": True,
        "model_id": resolved_model_id,
    }


__all__ = [
    "AgentCoordinatorError",
    "AgentDependencyError",
    "AgentExecutionError",
    "DEFAULT_AWS_REGION",
    "DEFAULT_BEDROCK_MODEL_ID",
    "DEFAULT_TEMPERATURE",
    "create_coordinator",
    "generate_recommendation",
]
