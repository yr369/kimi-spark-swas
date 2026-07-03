"""
Pydantic request/response models for all 21 API endpoints.
"""

from pydantic import BaseModel, Field
from typing import Literal


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1)
    platform: Literal["bugcrowd", "hackerone"]


class ProjectOut(ProjectCreate):
    id: int
    status: str
    created_at: str


# ---------------------------------------------------------------------------
# Scope
# ---------------------------------------------------------------------------

class ScopeTargetCreate(BaseModel):
    target: str = Field(..., min_length=1)
    target_type: Literal["website", "api", "mobile", "hardware", "unknown"] = "unknown"
    in_scope: bool = True
    reward_range: str | None = None
    notes: str | None = None


class ScopeTargetOut(ScopeTargetCreate):
    id: int
    project_id: int
    created_at: str


# ---------------------------------------------------------------------------
# Scope Intake (AI parsing)
# ---------------------------------------------------------------------------

class ParseTextRequest(BaseModel):
    platform: Literal["bugcrowd", "hackerone"]
    raw_text: str = Field(..., min_length=1)


class ParseFileRequest(BaseModel):
    platform: Literal["bugcrowd", "hackerone"]
    filename: str
    content: str  # base64 or plain text — frontend decodes before sending


class ConfirmScopeRequest(BaseModel):
    project_name: str = Field(..., min_length=1)
    platform: Literal["bugcrowd", "hackerone"]
    targets: list[ScopeTargetCreate]


class ParsedTargetPreview(BaseModel):
    target: str
    target_type: Literal["website", "api", "mobile", "hardware", "unknown"]
    in_scope: bool
    confidence: float = 1.0


# ---------------------------------------------------------------------------
# Phase Runs (checkpoints)
# ---------------------------------------------------------------------------

class PhaseRunOut(BaseModel):
    id: int
    project_id: int
    target_id: int
    phase_name: str
    status: str
    started_at: str | None
    completed_at: str | None
    error_message: str | None
    retry_count: int
    created_at: str


# ---------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------

class FindingOut(BaseModel):
    id: int
    project_id: int
    target_id: int
    tool_name: str
    vuln_type: str
    severity: str
    evidence: str | None
    raw_output_path: str | None
    status: str
    created_at: str


# ---------------------------------------------------------------------------
# Triage
# ---------------------------------------------------------------------------

class TriageResult(BaseModel):
    confidence: float  # 0.0 – 1.0
    model_used: str
    severity: str | None
    reasoning: str
    vrt_category: str | None


class ReadinessCheck(BaseModel):
    ready: bool
    failed_checks: list[str]


# ---------------------------------------------------------------------------
# Outcomes (learning loop)
# ---------------------------------------------------------------------------

class OutcomeCreate(BaseModel):
    finding_id: int | None = None
    signature: str = Field(..., min_length=1)
    outcome: Literal[
        "accepted", "duplicate", "rejected", "informative",
        "not_applicable", "no_response"
    ]
    platform: Literal["bugcrowd", "hackerone"] | None = None
    notes: str | None = None


class SignatureStats(BaseModel):
    signature: str
    total: int
    breakdown: dict[str, int]
