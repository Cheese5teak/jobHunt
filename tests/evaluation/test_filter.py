import pytest

from app.discovery.normalization import normalize
from app.discovery.schemas import RawJobPosting
from app.evaluation.prefilter import evaluate_filters
from app.evaluation.scoring import WEIGHTS, band, weighted
from app.settings import load_candidate
from .conftest import read


def checks(settings, **changes):
    raw = RawJobPosting(**(read("job") | changes))
    job = dict(normalize(raw).fields, company=raw.company_name)
    return evaluate_filters(job, *load_candidate(settings)).checks


@pytest.mark.parametrize("values,state,rating", [
    (dict(salary_min=1, salary_max=79999), "incompatible", 0),
    (dict(salary_min=70000, salary_max=80000), "review", 50),
    (dict(salary_min=None, salary_max=None), "unknown", 50),
    (dict(salary_min=80000), "compatible", 100),
    (dict(salary_period="hour", salary_min=10, salary_max=20), "review", 50),
    (dict(salary_currency="USD"), "review", 50),
    (dict(salary_period="year", description="Annual total compensation"), "review", 50),
    (dict(salary_period="year", description="Base salary 82000 to 98000 CAD"), "compatible", 100),
])
def test_compensation(settings, values, state, rating):
    item = checks(settings, **values)["compensation"]
    assert (item.state, item.rating) == (state, rating)


def test_metadata(settings):
    baseline = checks(settings)
    assert "seniority" not in baseline
    assert all(baseline[k].rating == 100 for k in ("stability", "language", "location"))
    assert checks(settings, employment_type="full-time")["stability"].state == "unknown"
    assert checks(settings, employment_type="contract")["stability"].state == "potential"
    assert checks(settings, location=None)["location"].state == "unknown"
    assert checks(settings, location=None, work_arrangement="remote")["location"].state == "review"
    assert checks(settings, description="Ontario residents only")["location"].state == "review"
    assert checks(settings, description="Cote de sécurité")["eligibility"].state == "review"
    assert checks(settings, title="Senior")["seniority"].state == "review"


@pytest.mark.parametrize("minimum,expected", [(0,"archive"), (49.99,"archive"), (50,"low_priority"),
                                              (64.99,"low_priority"), (65,"manual_review"),
                                              (79.99,"manual_review"), (80,"high_priority"),
                                              (100,"high_priority")])
def test_bands(minimum, expected):
    assert band(minimum) == expected


def test_weights():
    assert sum(WEIGHTS.values()) == 100
    assert weighted(dict.fromkeys(WEIGHTS, 50) | {"technical": 100}) == 62.5
    for invalid in (-1, 101, True, 20.3):
        with pytest.raises(ValueError):
            weighted(dict.fromkeys(WEIGHTS, invalid))
    with pytest.raises(ValueError):
        weighted({"technical": 10})
