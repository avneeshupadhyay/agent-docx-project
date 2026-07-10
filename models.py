"""models.py — Pydantic schemas shared across the pipeline."""
from __future__ import annotations
from typing import List
from pydantic import BaseModel, Field, field_validator


class AgentRequest(BaseModel):
    request: str = Field(..., min_length=8, max_length=4000)

    @field_validator("request")
    @classmethod
    def not_just_whitespace(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("request cannot be empty or whitespace-only")
        return v.strip()


class PlanStep(BaseModel):
    step_id: int
    title: str
    description: str
    section_heading: str


class ExecutionPlan(BaseModel):
    document_type: str
    document_title: str
    assumptions: List[str] = Field(default_factory=list)
    steps: List[PlanStep]


class SectionContent(BaseModel):
    section_heading: str
    body: str


class ReflectionResult(BaseModel):
    is_complete: bool
    missing_points: List[str] = Field(default_factory=list)
    notes: str = ""


class AgentResponse(BaseModel):
    status: str
    document_type: str
    document_title: str
    plan: ExecutionPlan
    reflection: ReflectionResult
    revised: bool
    download_path: str
    message: str
    llm_backend: str