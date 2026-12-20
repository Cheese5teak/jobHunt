"""Local, offline integrity check for planning scaffold (not an application test)."""
import json
from pathlib import Path
root = Path(__file__).resolve().parents[1]
for name in ("AGENTS.md", "PROJECT_SPEC.md", "ROADMAP.md", "STATUS.md", "README.md", ".gitignore", ".env.example", "requirements.txt"):
    assert (root / name).is_file(), name
profile = json.loads((root / "candidate/profile.json").read_text(encoding="utf-8"))
prefs = json.loads((root / "candidate/preferences.json").read_text(encoding="utf-8"))
assert len({f["id"] for f in profile["facts"]}) == len(profile["facts"])
assert all(f["source"] and f["text"] for f in profile["facts"])
assert prefs["compensation"]["target_minimum_base_salary"] == 80000
assert prefs["languages"]["default"] == "fr-CA"
assert set(prefs["languages"]["supported"]) == {"fr-CA", "en-CA"}
assert prefs["budget"]["preferred_monthly_cost"] <= prefs["budget"]["maximum_monthly_cost"]
assert prefs["automation"]["require_submission_approval"]
assert prefs["automation"]["require_outreach_approval"]
assert not prefs["automation"]["allow_automated_submission"]
for name in ("shared_system", "career_strategist", "posting_decoder", "resume_tailor", "application_tracker", "cover_letter_engine", "warm_outreach_kit", "interview_simulator", "salary_talk_script"):
    assert len((root / "prompts" / f"{name}.txt").read_text(encoding="utf-8")) > 100, name
assert "candidate/*" in (root / ".gitignore").read_text()
assert "ENABLE_PAID_AI=false" in (root / ".env.example").read_text()
print("Bootstrap validation passed: required files, candidate JSON, nine prompts, approval settings.")
