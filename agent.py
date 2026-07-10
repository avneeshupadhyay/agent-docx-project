"""agent.py — plan / execute / reflect / revise."""
from __future__ import annotations
import logging
from typing import List

from models import ExecutionPlan, PlanStep, SectionContent, ReflectionResult
from llm_client import generate_json, generate, LLMUnavailableError

logger = logging.getLogger("agent.core")

PLAN_PROMPT = """You are an autonomous business-documentation agent.
A user has made this request:

\"\"\"{request}\"\"\"

Your job: decide (a) what TYPE of business document best satisfies this
request (choose from: Project Proposal, Meeting Minutes, Business Report,
Technical Design Document, Standard Operating Procedure, Product
Specification, or another close fit if none apply), and (b) break the
work into a concrete execution plan of 4-7 steps, where each step maps to
one section of the final document.

If the request is ambiguous, missing information, or has conflicting
requirements, do NOT ask the user anything back -- autonomously make and
record reasonable assumptions instead, and list them explicitly.

Respond with STRICT JSON only, no markdown fences, matching exactly:
{{
  "document_type": "string",
  "document_title": "string",
  "assumptions": ["string", ...],
  "steps": [
    {{"step_id": 1, "title": "string", "description": "string", "section_heading": "string"}}
  ]
}}
"""


def plan(request: str) -> ExecutionPlan:
    try:
        data = generate_json(PLAN_PROMPT.format(request=request))
        steps = [PlanStep(**s) for s in data["steps"]]
        return ExecutionPlan(
            document_type=data["document_type"],
            document_title=data["document_title"],
            assumptions=data.get("assumptions", []),
            steps=steps,
        )
    except LLMUnavailableError:
        logger.warning("LLM unavailable during planning; using offline fallback plan")
        return _fallback_plan(request)


def _fallback_plan(request: str) -> ExecutionPlan:
    steps = [
        PlanStep(step_id=1, title="Overview", description="Summarize the request and objective.", section_heading="Overview"),
        PlanStep(step_id=2, title="Scope", description="Define scope and assumptions.", section_heading="Scope & Assumptions"),
        PlanStep(step_id=3, title="Details", description="Elaborate the core content.", section_heading="Details"),
        PlanStep(step_id=4, title="Next Steps", description="List next steps / action items.", section_heading="Next Steps"),
    ]
    return ExecutionPlan(
        document_type="Business Report",
        document_title="Auto-Generated Report",
        assumptions=["LLM backend was unavailable; generated using offline fallback template."],
        steps=steps,
    )
STEP_PROMPT = """You are drafting one section of a "{doc_type}" document titled "{doc_title}".

Original user request:
\"\"\"{request}\"\"\"

Assumptions already agreed for this document: {assumptions}

Now write the section "{section_heading}" (step goal: {description}).
Write 2-5 well-formed paragraphs OR a clean bullet list, whichever suits
the content better. Use realistic, specific, professional business content.
Where real data isn't available, use clearly-labelled reasonable mock data
(e.g. "Est. $45,000") rather than leaving placeholders blank.
Do NOT repeat the section heading in your answer, just the body text.
"""


def execute(request: str, execution_plan: ExecutionPlan) -> List[SectionContent]:
    sections: List[SectionContent] = []
    for step in execution_plan.steps:
        try:
            body = generate(
                STEP_PROMPT.format(
                    doc_type=execution_plan.document_type,
                    doc_title=execution_plan.document_title,
                    request=request,
                    assumptions="; ".join(execution_plan.assumptions) or "None",
                    section_heading=step.section_heading,
                    description=step.description,
                ),
                temperature=0.5,
            )
        except LLMUnavailableError:
            logger.warning("LLM unavailable for step %s; using offline fallback content", step.step_id)
            body = _fallback_section_body(step)
        sections.append(SectionContent(
    section_heading=step.section_heading,
    body=_clean_section_body(body, step.section_heading),
))
    return sections

import re


def _clean_section_body(body: str, section_heading: str) -> str:
    """Strip a redundant leading heading Gemini sometimes re-emits, and
    convert markdown bold (**text**) into plain text since docgen renders
    plain paragraphs, not markdown."""
    lines = body.strip().splitlines()
    if lines and lines[0].strip().strip("*").strip() == section_heading.strip():
        lines = lines[1:]
    cleaned = "\n".join(lines).strip()
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned)  # **bold** -> bold
    return cleaned

def _fallback_section_body(step: PlanStep) -> str:
    return (
        f"[Offline fallback content] This section should cover: {step.description} "
        f"Please regenerate with a valid GEMINI_API_KEY for full AI-authored content."
    )
REFLECT_PROMPT = """You are QA-reviewing a draft document before it is sent to a user.

Original user request:
\"\"\"{request}\"\"\"

Draft sections (heading -> body):
{draft}

Check: does the draft, taken as a whole, actually satisfy everything the
user asked for? Look specifically for requested items that are missing,
requirements that were ignored, or numbers/specifics the user asked for
that the draft never provided.

Respond with STRICT JSON only, no markdown fences:
{{
  "is_complete": true/false,
  "missing_points": ["string", ...],
  "notes": "one sentence summary"
}}
"""

REVISE_PROMPT = """The following section of a "{doc_type}" was flagged as incomplete
during self-review.

Section heading: {section_heading}
Current body:
\"\"\"{body}\"\"\"

Original user request:
\"\"\"{request}\"\"\"

Gaps identified during self-review: {gaps}

Rewrite the section body to close these gaps while keeping what already
works. Return only the revised body text, no heading, no commentary.
"""


def reflect(request: str, sections: List[SectionContent]) -> ReflectionResult:
    draft_text = "\n\n".join(f"## {s.section_heading}\n{s.body}" for s in sections)
    try:
        data = generate_json(REFLECT_PROMPT.format(request=request, draft=draft_text))
        return ReflectionResult(**data)
    except LLMUnavailableError:
        return ReflectionResult(is_complete=True, missing_points=[], notes="Reflection skipped (LLM unavailable).")
    except Exception as e:
        logger.warning("Reflection parse failed: %s", e)
        return ReflectionResult(is_complete=True, missing_points=[], notes="Reflection parse error; skipped.")


def revise(request: str, execution_plan: ExecutionPlan, sections: List[SectionContent],
           reflection: ReflectionResult) -> List[SectionContent]:
    if reflection.is_complete or not reflection.missing_points:
        return sections
    gaps_text = "; ".join(reflection.missing_points)
    revised: List[SectionContent] = []
    for section in sections:
        try:
            new_body = generate(
                REVISE_PROMPT.format(
                    doc_type=execution_plan.document_type,
                    section_heading=section.section_heading,
                    body=section.body,
                    request=request,
                    gaps=gaps_text,
                ),
                temperature=0.4,
            )
            revised.append(SectionContent(section_heading=section.section_heading, body=_clean_section_body(new_body, section.section_heading)))
        except LLMUnavailableError:
            revised.append(section)
    return revised