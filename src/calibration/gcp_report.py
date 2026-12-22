"""Load, validate, and report on a ground-control-point template.

The template is intentionally a small JSON document so field measurements can
be reviewed before they are used by the video pipeline.  This module does not
invent points or fill missing measurements.  A pending template produces a
human-readable report with the exact blockers that remain.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Mapping

import cv2
import numpy as np

from src.calibration.quality_gate import (
    GCP_GROUND_RMSE_LIMIT_M,
    GCP_REPROJECTION_RMSE_LIMIT_PX,
    CalibrationAssessment,
    calibrate_from_ground_control_points,
    validate_ground_control_points,
)


@dataclass(frozen=True)
class GCPReport:
    """Machine-readable result plus the generated Markdown report."""

    payload: dict[str, Any]
    markdown: str


def load_gcp_template(path: str | Path) -> dict[str, Any]:
    """Read one GCP template and raise a useful error for malformed JSON."""

    template_path = Path(path)
    try:
        value = json.loads(template_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"GCP template not found: {template_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid GCP template JSON at {template_path}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise ValueError("GCP template root must be a JSON object.")
    return value


def evaluate_gcp_template(template: Mapping[str, Any]) -> GCPReport:
    """Validate a filled template and, when possible, fit and score its GCPs."""

    errors: list[str] = []
    warnings: list[str] = []
    source_id = str(template.get("source_id") or "unknown")
    raw_surveyed = template.get("surveyed", False)
    surveyed = raw_surveyed is True
    image_size = template.get("image_size")
    if not isinstance(image_size, Mapping):
        errors.append("image_size must contain positive width and height.")
        image_w = image_h = 0
    else:
        image_w = _positive_int(image_size.get("width"), "image_size.width", errors)
        image_h = _positive_int(image_size.get("height"), "image_size.height", errors)

    requirements = template.get("requirements")
    if not isinstance(requirements, Mapping):
        requirements = {}
        warnings.append("requirements block is missing, so built-in quality limits are used.")
    min_fit = max(4, _nonnegative_int(requirements.get("minimum_fit_points", 4), "minimum_fit_points", errors))
    min_validation = max(
        2,
        _nonnegative_int(
            requirements.get("minimum_independent_validation_points", 2),
            "minimum_independent_validation_points",
            errors,
        ),
    )
    ground_limit = min(
        GCP_GROUND_RMSE_LIMIT_M,
        _positive_float(requirements.get("ground_rmse_limit_m", GCP_GROUND_RMSE_LIMIT_M), "ground_rmse_limit_m", errors),
    )
    reprojection_limit = min(
        GCP_REPROJECTION_RMSE_LIMIT_PX,
        _positive_float(
            requirements.get("reprojection_rmse_limit_px", GCP_REPROJECTION_RMSE_LIMIT_PX),
            "reprojection_rmse_limit_px",
            errors,
        ),
    )

    points, point_errors = validate_ground_control_points(
        template.get("ground_control_points", []), image_w, image_h, raw_surveyed
    )
    errors.extend(point_errors)

    fit_points = [point for point in points if point["role"] == "fit"]
    validation_points = [point for point in points if point["role"] == "validation"]
    if len(fit_points) < min_fit:
        errors.append(f"Need at least {min_fit} fit GCPs, found {len(fit_points)}.")
    if len(validation_points) < min_validation:
        errors.append(
            f"Need at least {min_validation} independent validation GCPs, found {len(validation_points)}."
        )
    if not surveyed:
        warnings.append("Document and verify the measurement sources before enabling metric results.")

    assessment: CalibrationAssessment | None = None
    if not errors and image_w and image_h:
        try:
            assessment = calibrate_from_ground_control_points(
                points,
                image_w,
                image_h,
                source_id=source_id,
                location_name=str(template.get("location_name") or "Video tai len"),
                surveyed=surveyed,
            )
        except (ValueError, cv2.error, np.linalg.LinAlgError) as exc:
            errors.append(str(exc))
    if assessment is not None:
        if assessment.ground_rmse_m is not None and assessment.ground_rmse_m > ground_limit:
            errors.append(f"Ground RMSE {assessment.ground_rmse_m:.3f} m exceeds {ground_limit:.3f} m.")
        if assessment.reprojection_rmse_px is not None and assessment.reprojection_rmse_px > reprojection_limit:
            errors.append(
                f"Reprojection RMSE {assessment.reprojection_rmse_px:.3f} px exceeds {reprojection_limit:.3f} px."
            )
        if errors:
            assessment.metric_reliable = False
            assessment.confidence = min(assessment.confidence, 0.25)
        warnings.extend(assessment.warnings)

    if errors:
        status = "pending" if not points or len(fit_points) < min_fit or len(validation_points) < min_validation else "failed"
    elif assessment is None:
        status = "invalid"
    else:
        status = "passed" if assessment.metric_reliable and not errors else "failed"
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "source_id": source_id,
        "status": status,
        "surveyed": surveyed,
        "image_size": {"width": image_w, "height": image_h},
        "point_counts": {"total": len(points), "fit": len(fit_points), "validation": len(validation_points)},
        "requirements": {
            "minimum_fit_points": min_fit,
            "minimum_independent_validation_points": min_validation,
            "ground_rmse_limit_m": ground_limit,
            "reprojection_rmse_limit_px": reprojection_limit,
        },
        "errors": _unique(errors),
        "warnings": _unique(warnings),
    }
    if assessment is not None:
        payload["assessment"] = assessment.to_public_dict()
    return GCPReport(payload=payload, markdown=_markdown(payload))


def evaluate_gcp_file(path: str | Path) -> GCPReport:
    """Load and evaluate one JSON template."""

    return evaluate_gcp_template(load_gcp_template(path))


def write_gcp_report(report: GCPReport, json_path: str | Path, markdown_path: str | Path | None = None) -> None:
    """Write JSON and Markdown outputs, creating parent directories as needed."""

    json_out = Path(json_path)
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(report.payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if markdown_path is not None:
        markdown_out = Path(markdown_path)
        markdown_out.parent.mkdir(parents=True, exist_ok=True)
        markdown_out.write_text(report.markdown + "\n", encoding="utf-8")


def _positive_int(value: Any, label: str, errors: list[str]) -> int:
    if type(value) is not int or value <= 0:
        errors.append(f"{label} must be a positive integer.")
        return 0
    return value


def _nonnegative_int(value: Any, label: str, errors: list[str]) -> int:
    if type(value) is not int or value < 0:
        errors.append(f"{label} must be a non-negative integer.")
        return 0
    return value


def _positive_float(value: Any, label: str, errors: list[str]) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        errors.append(f"{label} must be a positive number.")
        return 0.0
    if not np.isfinite(number) or number <= 0:
        errors.append(f"{label} must be a positive number.")
        return 0.0
    return number


def _markdown(payload: Mapping[str, Any]) -> str:
    counts = payload["point_counts"]
    lines = [
        f"# GCP validation report — {payload['source_id']}",
        "",
        f"- Status: **{str(payload['status']).upper()}**",
        f"- Surveyed: `{payload['surveyed']}`",
        f"- Points: {counts['fit']} fit, {counts['validation']} independent validation, {counts['total']} total",
        "",
    ]
    assessment = payload.get("assessment")
    if assessment:
        lines.extend(
            [
                "## Calibration",
                "",
                f"- Ground RMSE: `{_display(assessment.get('ground_rmse_m'), ' m')}`",
                f"- Reprojection RMSE: `{_display(assessment.get('reprojection_rmse_px'), ' px')}`",
                f"- Metric reliable: `{assessment.get('metric_reliable')}`",
                f"- Confidence: `{assessment.get('confidence')}`",
                "",
            ]
        )
    if payload.get("errors"):
        lines += ["## Blockers", ""] + [f"- {item}" for item in payload["errors"]] + [""]
    if payload.get("warnings"):
        lines += ["## Notes", ""] + [f"- {item}" for item in payload["warnings"]] + [""]
    return "\n".join(lines).rstrip()


def _display(value: Any, suffix: str) -> str:
    return "pending" if value is None else f"{float(value):.3f}{suffix}"


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
