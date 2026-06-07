"""Anthropic Claude API client for rename validation."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from renamer import RenameEntry, RenameStatus


def _load_env() -> None:
    """Load .env from the app directory or any parent folder."""
    for directory in (Path(__file__).resolve().parent, *Path(__file__).resolve().parents):
        env_file = directory / ".env"
        if env_file.is_file():
            load_dotenv(env_file)
            return
    load_dotenv()


_load_env()

DEFAULT_MODEL = "claude-sonnet-4-6"


@dataclass
class ValidationResult:
    summary: str
    collisions: list[str]
    warnings: list[str]
    safe_to_apply: bool
    raw_response: str | None = None


def get_api_key() -> str | None:
    """Return the Anthropic API key from environment."""
    return os.getenv("ANTHROPIC_API_KEY")


def create_client(api_key: str | None = None) -> Anthropic:
    """Create an Anthropic client."""
    key = api_key or get_api_key()
    if not key:
        raise ValueError(
            "ANTHROPIC_API_KEY is not set. Add it to your .env file or environment."
        )
    return Anthropic(api_key=key)


def test_connection(api_key: str | None = None) -> str:
    """Send a minimal request to verify the API key works."""
    client = create_client(api_key)
    message = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=32,
        messages=[{"role": "user", "content": "Reply with exactly: OK"}],
    )
    return message.content[0].text


def _entries_to_payload(entries: list[RenameEntry]) -> list[dict[str, str]]:
    return [
        {"original": e.original_name, "proposed": e.proposed_name}
        for e in entries
        if e.status != RenameStatus.UNCHANGED
    ]


def _local_flags(entries: list[RenameEntry]) -> dict[str, list[str]]:
    collisions: list[str] = []
    conflicts: list[str] = []

    collision_targets: dict[str, list[str]] = {}
    for entry in entries:
        if entry.status == RenameStatus.COLLISION:
            collision_targets.setdefault(entry.proposed_name, []).append(
                entry.original_name
            )
        elif entry.status == RenameStatus.TARGET_EXISTS:
            conflicts.append(
                f"{entry.original_name} -> {entry.proposed_name} (target already exists)"
            )

    for target, sources in collision_targets.items():
        collisions.append(f"{target}: {', '.join(sources)}")

    return {"collisions": collisions, "target_conflicts": conflicts}


def _extract_json(text: str) -> dict:
    """Parse JSON from Claude's response, tolerating markdown fences."""
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", text, re.DOTALL)
        if brace_match:
            text = brace_match.group(0)

    return json.loads(text)


def validate_renames(
    entries: list[RenameEntry],
    api_key: str | None = None,
) -> ValidationResult:
    """Ask Claude to review proposed renames and return structured feedback."""
    client = create_client(api_key)
    payload = _entries_to_payload(entries)
    local_flags = _local_flags(entries)

    prompt = f"""You are validating a batch rename of Revit family files (.rfa).

Rename rule: replace spaces, hyphens, and dash-like characters (including en-dash, em-dash, minus sign) with underscores in the filename (before the .rfa extension).

Proposed renames:
{json.dumps(payload, indent=2)}

Local pre-check flags (already detected in Python):
{json.dumps(local_flags, indent=2)}

Review the proposed renames. Flag duplicate target names, naming issues (e.g. leading/trailing underscores, very long names, ambiguous names), and any other concerns.

Respond with ONLY valid JSON in this exact shape (no other text):
{{
  "summary": "Short overview for the user",
  "collisions": ["list of duplicate target names or collision descriptions"],
  "warnings": ["other issues"],
  "safe_to_apply": true
}}

Set safe_to_apply to false if there are collisions, target conflicts, or serious naming issues that should block renaming."""

    message = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = message.content[0].text

    try:
        data = _extract_json(raw)
        return ValidationResult(
            summary=data.get("summary", ""),
            collisions=data.get("collisions", []),
            warnings=data.get("warnings", []),
            safe_to_apply=bool(data.get("safe_to_apply", False)),
        )
    except (json.JSONDecodeError, KeyError, TypeError):
        return ValidationResult(
            summary=raw,
            collisions=local_flags["collisions"],
            warnings=local_flags["target_conflicts"],
            safe_to_apply=not local_flags["collisions"] and not local_flags["target_conflicts"],
            raw_response=raw,
        )
