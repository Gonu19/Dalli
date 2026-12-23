from dataclasses import replace

import pytest

from app.services.fallback import build_fallback_report
from app.services.metrics import compute_run_metrics
from app.services.report_validation import validate_fallback_content
from app.services.run_quality import assess_run_quality
from tests.test_reports import app_run, user


def fallback_for_default_run():
    run = app_run(user())
    quality = assess_run_quality(run)
    return build_fallback_report(run, quality, compute_run_metrics(run, quality))


def test_deterministic_fallback_satisfies_report_content_contract() -> None:
    fallback = fallback_for_default_run()
    validate_fallback_content(fallback)
    assert fallback.is_fallback is True and fallback.model is None


@pytest.mark.parametrize(
    "changes",
    [
        {"verdict": ""},
        {"evidence": ()},
        {"evidence": ("하나", "둘", "셋", "넷")},
        {"next_goal_text": "   "},
    ],
)
def test_contract_violations_are_rejected_as_value_error(changes) -> None:
    broken = replace(fallback_for_default_run(), **changes)
    with pytest.raises(ValueError):
        validate_fallback_content(broken)
