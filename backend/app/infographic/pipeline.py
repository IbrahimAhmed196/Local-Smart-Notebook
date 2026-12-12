"""End-to-end infographic plan generation from text or any supported document."""

from pathlib import Path

from pydantic import ValidationError

from app.infographic.analysis import analyze_report
from app.infographic.data_validation import validate_infographic_data
from app.infographic.ingestion import extract_text_from_file
from app.infographic.schema import InfographicPlan


def generate_infographic_plan(report: str) -> InfographicPlan:
    if not report or not report.strip():
        raise ValueError("The source report is empty.")

    # Step 1: Extract JSON using the local Ollama model.
    data = analyze_report(report)

    # Step 2: Validate JSON structure and types.
    try:
        plan = InfographicPlan.model_validate(data)
    except ValidationError as exc:
        raise ValueError(
            f"Schema validation failed:\n{exc}"
        ) from exc

    # Step 3: Verify facts against the original report.
    errors = validate_infographic_data(plan, report)

    if errors:
        details = "\n".join(f"- {error}" for error in errors)
        raise ValueError(f"Data verification failed:\n{details}")

    return plan


def generate_infographic_plan_from_file(file_path: str | Path) -> InfographicPlan:
    """Extract text from PDF, DOCX, CSV, XLSX, PPTX, TXT, MD, HTML, or image and generate a plan."""
    report_text = extract_text_from_file(file_path)
    return generate_infographic_plan(report_text)
