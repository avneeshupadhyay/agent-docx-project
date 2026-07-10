"""docgen.py — python-docx rendering."""
from __future__ import annotations
import os, re, uuid
from datetime import datetime
from typing import List

from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from models import ExecutionPlan, SectionContent

OUTPUT_DIR = os.environ.get("AGENT_OUTPUT_DIR", "generated_docs")
ACCENT_COLOR = RGBColor(0x1F, 0x4E, 0x79)


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return slug[:40] or "document"


def build_document(execution_plan: ExecutionPlan, sections: List[SectionContent], original_request: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    doc = Document()

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    title = doc.add_heading(execution_plan.document_title, level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.color.rgb = ACCENT_COLOR

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(f"{execution_plan.document_type}  |  Generated {datetime.now().strftime('%B %d, %Y')}")
    run.italic = True
    run.font.size = Pt(11)

    doc.add_paragraph()
    doc.add_heading("Source Request", level=1)
    p = doc.add_paragraph()
    p.add_run(original_request).italic = True

    if execution_plan.assumptions:
        doc.add_heading("Assumptions Made by the Agent", level=1)
        for a in execution_plan.assumptions:
            doc.add_paragraph(a, style="List Bullet")

    doc.add_page_break()

    for section in sections:
        doc.add_heading(section.section_heading, level=1)
        _write_body(doc, section.body)

    doc.add_page_break()
    foot = doc.add_paragraph()
    foot_run = foot.add_run(
        "This document was generated autonomously by an AI agent based on the request above. "
        "Figures marked as estimates are mock data where real data was not supplied."
    )
    foot_run.font.size = Pt(9)
    foot_run.italic = True

    filename = f"{_slugify(execution_plan.document_title)}_{uuid.uuid4().hex[:8]}.docx"
    path = os.path.join(OUTPUT_DIR, filename)
    doc.save(path)
    return path


def _write_body(doc: Document, body: str) -> None:
    lines = [ln.rstrip() for ln in body.strip().splitlines()]
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(("- ", "* ")):
            doc.add_paragraph(stripped[2:].strip(), style="List Bullet")
        elif re.match(r"^\d+\.\s", stripped):
            doc.add_paragraph(re.sub(r"^\d+\.\s", "", stripped), style="List Number")
        else:
            doc.add_paragraph(stripped)