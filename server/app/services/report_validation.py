"""규칙 기반 리포트가 응답 계약을 지키는지 저장 전에 확인한다.

리포트는 `fallback.build_fallback_report`가 만든다(외부 모델 호출 없음).
여기서는 그 결과가 `ReportResponse`에 실릴 수 있는 모양인지, 그리고
보호 값(다음 목표 범위·한계 문구)이 만들어진 그대로인지만 본다.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.services.fallback import FallbackReportContent


NonEmptyText = Annotated[str, Field(min_length=1)]


class ReportContent(BaseModel):
    """저장되는 리포트 본문의 최소 계약 — 빈 문장과 근거 개수(1~3)를 막는다."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    verdict: NonEmptyText
    evidence: list[NonEmptyText] = Field(min_length=1, max_length=3)
    hypothesis: NonEmptyText | None
    prescription: NonEmptyText | None
    next_goal_text: NonEmptyText
    next_target_min: int
    next_target_max: int
    recovery_note: NonEmptyText | None
    limitation: NonEmptyText | None


def validate_fallback_content(fallback: FallbackReportContent) -> None:
    """계약을 어기면 `ValueError`(pydantic `ValidationError` 포함)를 던진다."""
    values = {field: getattr(fallback, field) for field in ReportContent.model_fields}
    content = ReportContent.model_validate(values)
    if (
        content.next_target_min != fallback.next_target_min
        or content.next_target_max != fallback.next_target_max
        or content.limitation != fallback.limitation
    ):
        raise ValueError("fallback protected values changed")
