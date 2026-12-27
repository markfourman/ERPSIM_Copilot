"""AI plumbing without calling Google: model fallback, and the reference-guide carbon names."""
import pytest

from copilot.agent import GEMINI_FALLBACKS, gemini_generate
from copilot.schema import carbon_activity


class FakeModels:
    def __init__(self, bad):
        self.bad, self.calls = bad, []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if model in self.bad:
            raise RuntimeError(self.bad[model])
        return f"answer from {model}"


class FakeClient:
    def __init__(self, bad):
        self.models = FakeModels(bad)


def test_falls_back_when_model_missing_or_not_free():
    c = FakeClient({"gemini-4-argon": "429 RESOURCE_EXHAUSTED quota ... limit: 0",
                    "gemini-3.5-flash-lite": "404 NOT_FOUND models/gemini-3.5-flash-lite is not found"})
    resp, used = gemini_generate(c, "gemini-4-argon", "hi", None)
    assert used == "gemini-3.8-flash" and resp == "answer from gemini-3.8-flash"


def test_key_errors_are_not_retried():
    c = FakeClient({"gemini-3.5-flash-lite": "401 UNAUTHENTICATED ACCESS_TOKEN_TYPE_UNSUPPORTED"})
    with pytest.raises(RuntimeError):
        gemini_generate(c, "gemini-3.5-flash-lite", "hi", None)
    assert c.models.calls == ["gemini-3.5-flash-lite"]


def test_paid_only_model_not_in_fallbacks():
    assert "gemini-4-argon" not in GEMINI_FALLBACKS


@pytest.mark.parametrize("t,s,o,want", [
    ("Goods Movement", "Deliveries", "03", "Sales from main warehouse (03)"),
    ("Goods Movement", "Deliveries", "03W", "Sales from regional warehouses"),
    ("Goods Movement", "Goods Receipt", "V08", "Goods receipt from supplier (V08)"),
    ("Products Purchased", "Upstream CO2e per supplier", "V04", "Products purchased (V04)"),
    ("Overhead", "Other", None, "Overhead - other"),
    ("Overstock", "CO2e from additional storage", float("nan"), "Overstocking (extra storage)"),
])
def test_carbon_activity_names(t, s, o, want):
    assert carbon_activity(t, s, o) == want
