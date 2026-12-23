from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import logging
import time
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.exceptions import ApplicationError
from app.models import Report, Run, User
from app.schemas.reports import ReportMetricsResponse, ReportResponse
from app.services.fallback import build_fallback_report
from app.services.metrics import compute_run_metrics
from app.services.report_validation import validate_fallback_content
from app.services.run_quality import assess_run_quality


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReportSaveResult:
    report: Report
    run: Run
    created: bool
    is_analyzable: bool


def _not_found() -> ApplicationError:
    return ApplicationError(
        code="NOT_FOUND",
        message="리포트를 찾을 수 없습니다.",
        status_code=404,
    )


def _owned_run(
    db: Session,
    user: User,
    run_id: UUID,
    *,
    for_update: bool = False,
) -> Run:
    statement = select(Run).where(Run.id == run_id, Run.user_id == user.id)
    if for_update:
        statement = statement.with_for_update()
    run = db.scalar(statement)
    if run is None:
        raise _not_found()
    return run


def _constraint_name(exc: IntegrityError) -> str | None:
    return getattr(getattr(exc.orig, "diag", None), "constraint_name", None)


def _log_persistence_failure(run: Run, started_at: float) -> None:
    """저장 실패를 JSON 한 줄로 남긴다. 예외 원문은 싣지 않는다 — DB 세부가 섞일 수 있다."""
    fields = {
        "event": "report_persistence_failure",
        "run_id": str(run.id),
        "stage": "persistence",
        "elapsed_ms": round(max(0.0, time.monotonic() - started_at) * 1000, 1),
    }
    logger.error(json.dumps(fields, ensure_ascii=False, separators=(",", ":"), sort_keys=True))


def create_report(
    db: Session,
    user: User,
    run_id: UUID,
) -> ReportSaveResult:
    run = _owned_run(db, user, run_id, for_update=True)
    if run.source == "MANUAL":
        raise ApplicationError(
            code="VALIDATION_ERROR",
            message="수기 러닝에는 리포트를 생성할 수 없습니다.",
            status_code=422,
        )
    existing = db.scalar(select(Report).where(Report.run_id == run.id))
    quality = assess_run_quality(run)
    if existing is not None:
        return ReportSaveResult(existing, run, False, quality.is_analyzable)

    metrics = compute_run_metrics(run, quality)
    try:
        fallback = build_fallback_report(run, quality, metrics)
        validate_fallback_content(fallback)
    except ValueError:
        raise ApplicationError(
            code="VALIDATION_ERROR",
            message="러닝의 목표 범위를 확인할 수 없습니다.",
            status_code=422,
        ) from None
    # 리포트는 언제나 규칙 기반이다 — 외부 모델을 부르지 않는다.
    values = asdict(fallback)
    values["evidence"] = list(fallback.evidence)
    report = Report(run_id=run.id, **values)
    db.add(report)
    persistence_started_at = time.monotonic()
    try:
        db.commit()
        db.refresh(report)
        return ReportSaveResult(report, run, True, quality.is_analyzable)
    except IntegrityError as exc:
        db.rollback()
        if _constraint_name(exc) == "uq_reports_run_id":
            existing = db.scalar(select(Report).where(Report.run_id == run.id))
            if existing is not None:
                return ReportSaveResult(existing, run, False, quality.is_analyzable)
        _log_persistence_failure(run, persistence_started_at)
        raise
    except SQLAlchemyError:
        db.rollback()
        _log_persistence_failure(run, persistence_started_at)
        raise


def get_report(db: Session, user: User, run_id: UUID) -> tuple[Report, Run]:
    run = _owned_run(db, user, run_id)
    report = db.scalar(select(Report).where(Report.run_id == run.id))
    if report is None:
        raise _not_found()
    return report, run


def report_response(report: Report, run: Run) -> ReportResponse:
    quality = assess_run_quality(run)
    metrics = compute_run_metrics(run, quality)
    return ReportResponse(
        id=report.id,
        run_id=report.run_id,
        verdict=report.verdict,
        evidence=report.evidence,
        hypothesis=report.hypothesis,
        prescription=report.prescription,
        next_goal_text=report.next_goal_text,
        next_target_min=report.next_target_min,
        next_target_max=report.next_target_max,
        recovery_note=report.recovery_note,
        limitation=report.limitation,
        metrics=ReportMetricsResponse(
            rhythm_score=run.rhythm_score,
            late_drop_rate=run.late_drop_rate,
            fatigue_index=run.fatigue_index,
            in_range_sec=metrics.in_range_sec,
        ),
        is_fallback=report.is_fallback,
        model=report.model,
        created_at=report.created_at,
    )
