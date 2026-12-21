"""AI assistant response schema."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AIResponse:
    answer: str
    mode: str  # "gemini" | "local_grounded"
    reporting_period: str
    data_basis: str
    references: list[dict[str, str]] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
