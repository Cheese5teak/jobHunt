from decimal import Decimal

from .schemas import DecoderOutput, Filters

VERSION = "fit-1"
WEIGHTS = {"technical": 25, "relevant_experience": 20, "compensation": 20,
           "stability": 15, "growth": 10, "location": 5, "language": 5}


def weighted(ratings: dict[str, int]) -> Decimal:
    if ratings.keys() != WEIGHTS.keys() or any(
            type(v) is not int or not 0 <= v <= 100 for v in ratings.values()):
        raise ValueError("Invalid dimensions")
    return Decimal(sum(ratings[k] * w for k, w in WEIGHTS.items())) / 100


def band(score):
    if score >= 80:
        return "high_priority"
    if score >= 65:
        return "manual_review"
    return "low_priority" if score >= 50 else "archive"


def score(filters: Filters, output: DecoderOutput):
    if filters.excluded:
        raise ValueError("Excluded posting")
    ratings = {k: filters.checks[k].rating if k in filters.checks else getattr(output, k).rating
               for k in WEIGHTS}
    total = weighted(ratings)
    decision = band(total)
    flags = set(filters.flags)
    mandatory = [r for r in output.requirements if r.kind != "preferred"]
    if any(r.match == "unmet" for r in mandatory):
        flags.add("mandatory_unmet")
        decision = "blocked"
    else:
        if any(r.kind == "eligibility" or r.match != "direct" for r in mandatory):
            flags.add("mandatory_unconfirmed")
        if output.eligibility_uncertainties:
            flags.add("verify_eligibility")
        if not mandatory:
            flags.add("requirements_unconfirmed")
        if output.warnings:
            flags.add("decoder_warning")
        review = any(f.state == "review" for f in filters.checks.values())
        if decision == "high_priority" and (review or flags & {
            "mandatory_unconfirmed", "verify_eligibility", "requirements_unconfirmed",
            "decoder_warning", "location_unknown", "language_unknown"
        }):
            decision = "manual_review"
    return ratings, total, decision, sorted(flags)
