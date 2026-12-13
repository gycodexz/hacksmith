"""Tests for the shareable report (render + assembly + API + CLI)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.models.schemas import (
    ArchitectureResult,
    Challenge,
    ChallengeResult,
    Citation,
    DimensionScore,
    Improvement,
    ImprovementResult,
    JudgeResult,
)
from app.services import report as report_service
from app.services.report import render_markdown


def _cite(i: str, path: str, a: int, b: int) -> Citation:
    return Citation(id=i, file_path=path, start_line=a, end_line=b)


def _judge() -> JudgeResult:
    return JudgeResult(
        repo_id="acme/widget",
        overall_score=62,
        dimensions=[
            DimensionScore(name="architecture", score=7.0, explanation="Clear layering [E1].", evidence_ids=["E1"]),
            DimensionScore(name="completeness", score=5.5, explanation="Missing tests [E2].", evidence_ids=["E2"]),
        ],
        strengths=["Well-structured modules [E1]"],
        weaknesses=["No integration tests [E2]"],
        recommendations=["Add tests"],
        claim_integrity_summary={"supported": 3, "contradicted": 1},
        total_claims=4,
        evidence_citations=[_cite("E1", "src/app.py", 1, 40), _cite("E2", "README.md", 1, 20)],
    )


def _challenge(cid: str, severity: str) -> Challenge:
    return Challenge(
        id=cid, claim=f"claim {cid}", challenge=f"challenge {cid}", severity=severity,
        category="testing", explanation="because [E1]", evidence_ids=["E1"],
        repo_id="acme/widget", confidence="medium",
    )


def _challenges() -> ChallengeResult:
    return ChallengeResult(
        repo_id="acme/widget",
        challenges=[_challenge("challenge_1", "low"), _challenge("challenge_2", "high")],
        total_challenges=2, high_severity=1, medium_severity=0, low_severity=1,
        evidence_citations=[_cite("E1", "src/auth.py", 5, 30)],
    )


def _improvement(iid: str, title: str, priority: str) -> Improvement:
    return Improvement(
        id=iid, title=title, problem="problem [E1]", recommendation="do it [E1]",
        priority=priority, category="testing", rationale="matters [E1]", evidence_ids=["E1"],
        related_challenge_ids=["challenge_2"], affected_files=["src/auth.py"], confidence="high",
    )


def _improvements() -> ImprovementResult:
    return ImprovementResult(
        repo_id="acme/widget",
        improvements=[_improvement("improvement_1", "Polish docs", "low"), _improvement("improvement_2", "Add auth tests", "critical")],
        total_improvements=2, critical_count=1, high_count=0, medium_count=0, low_count=1,
        evidence_citations=[_cite("E1", "src/auth.py", 5, 30)],
    )


def _architecture() -> ArchitectureResult:
    return ArchitectureResult(
        repo_id="acme/widget", root="project", total_nodes=3, total_edges=2,
        summary="Small layered service.", mermaid="flowchart TD\n  project-->src",
    )


class TestRenderMarkdown:
    def test_contains_all_sections_and_title(self):
        md = render_markdown(_judge(), _challenges(), _improvements(), _architecture(), generated_at="2026-12-13 00:00 UTC")
        assert md.startswith("# Provenance report — acme/widget")
        for heading in ("## Summary", "## Red-team challenges", "## Recommended improvements", "## Architecture overview"):
            assert heading in md
        assert "Overall score: 62/100" in md
        assert "| Architecture | 7 |" in md
        assert "2026-12-13 00:00 UTC" in md

    def test_challenges_sorted_high_severity_first(self):
        md = render_markdown(_judge(), _challenges(), _improvements())
        assert md.index("[HIGH]") < md.index("[LOW]")

    def test_improvements_sorted_by_priority(self):
        md = render_markdown(_judge(), _challenges(), _improvements())
        assert md.index("[CRITICAL] Add auth tests") < md.index("[LOW] Polish docs")

    def test_evidence_lists_are_per_section_and_not_merged(self):
        md = render_markdown(_judge(), _challenges(), _improvements())
        # judge E1 and challenge E1 are different chunks — both must appear.
        assert "`src/app.py:1-40`" in md
        assert "`src/auth.py:5-30`" in md
        assert md.count("Evidence for this section") == 3

    def test_architecture_optional_and_mermaid_fenced(self):
        without = render_markdown(_judge(), _challenges(), _improvements(), None)
        assert "## Architecture overview" not in without
        with_arch = render_markdown(_judge(), _challenges(), _improvements(), _architecture())
        assert "```mermaid\nflowchart TD" in with_arch

    def test_empty_results_render_without_crashing(self):
        j = _judge().model_copy(update={"strengths": [], "weaknesses": [], "evidence_citations": [], "total_claims": 0})
        c = ChallengeResult(repo_id="acme/widget", challenges=[], total_challenges=0, high_severity=0,
                            medium_severity=0, low_severity=0, evidence_citations=[])
        i = ImprovementResult(repo_id="acme/widget", improvements=[], total_improvements=0, critical_count=0,
                              high_count=0, medium_count=0, low_count=0, evidence_citations=[])
        md = render_markdown(j, c, i)
        assert "0 found" in md
        assert "_Evidence: none retrieved._" in md


class TestBuildReport:
    def test_each_llm_stage_runs_once_and_is_reused(self, monkeypatch):
        calls = {"judge": 0, "challenges": 0}

        def fake_judge(**kw):
            calls["judge"] += 1
            return _judge()

        def fake_challenges(**kw):
            calls["challenges"] += 1
            return _challenges()

        seen = {}

        def fake_improvements(repo_id, *, judge_fn, challenges_fn, **kw):
            # M7 must receive the already-computed results, not recompute them.
            seen["judge"] = judge_fn(repo_id=repo_id)
            seen["challenges"] = challenges_fn(repo_id=repo_id)
            return _improvements()

        monkeypatch.setattr("app.services.judge.judge_repository", fake_judge)
        monkeypatch.setattr("app.services.challenges.generate_challenges", fake_challenges)
        monkeypatch.setattr("app.services.improvements.generate_improvements", fake_improvements)
        monkeypatch.setattr("app.services.architecture.build_architecture_graph", lambda **kw: _architecture())

        result = report_service.build_report("acme/widget", settings=get_settings())
        assert calls == {"judge": 1, "challenges": 1}
        assert seen["judge"].overall_score == 62
        assert result.overall_score == 62
        assert result.architecture is not None
        assert "## Summary" in result.markdown

    def test_architecture_can_be_skipped(self, monkeypatch):
        monkeypatch.setattr("app.services.judge.judge_repository", lambda **kw: _judge())
        monkeypatch.setattr("app.services.challenges.generate_challenges", lambda **kw: _challenges())
        monkeypatch.setattr("app.services.improvements.generate_improvements", lambda *a, **kw: _improvements())

        def boom(**kw):
            raise AssertionError("architecture should not be built")

        monkeypatch.setattr("app.services.architecture.build_architecture_graph", boom)
        result = report_service.build_report("acme/widget", settings=get_settings(), include_architecture=False)
        assert result.architecture is None
        assert "## Architecture overview" not in result.markdown


def _fake_ingested_repo():
    settings = get_settings()
    repo_dir = settings.storage_root / "acme" / "widget"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / settings.manifest_filename).write_text('{"id": "acme/widget"}')


@pytest.fixture()
def stub_build(monkeypatch):
    from app.models.schemas import ReportResult

    result = ReportResult(
        repo_id="acme/widget", generated_at="2026-12-13 00:00 UTC", overall_score=62,
        markdown="# Provenance report — acme/widget\n", judge=_judge(), challenges=_challenges(),
        improvements=_improvements(), architecture=_architecture(),
    )
    monkeypatch.setattr("app.services.report.build_report", lambda *a, **kw: result)
    return result


class TestReportApi:
    def test_markdown_by_default(self, stub_build):
        _fake_ingested_repo()
        resp = TestClient(app).get("/api/v1/repos/acme/widget/report")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/markdown")
        assert resp.text.startswith("# Provenance report")

    def test_json_format(self, stub_build):
        _fake_ingested_repo()
        resp = TestClient(app).get("/api/v1/repos/acme/widget/report?format=json")
        assert resp.status_code == 200
        body = resp.json()
        assert body["overall_score"] == 62
        assert body["judge"]["repo_id"] == "acme/widget"

    def test_not_ingested_is_404(self):
        resp = TestClient(app).get("/api/v1/repos/acme/never-ingested/report")
        assert resp.status_code == 404

    def test_invalid_slug_is_400(self):
        resp = TestClient(app).get("/api/v1/repos/ac%20me/widget/report")
        assert resp.status_code == 400


class TestCorsConfig:
    def test_default_allows_any_origin_without_credentials(self, monkeypatch):
        from app.main import _cors_origins

        monkeypatch.delenv("PROVENANCE_CORS_ORIGINS", raising=False)
        assert _cors_origins() == ["*"]

    def test_env_overrides_origins(self, monkeypatch):
        from app.main import _cors_origins

        monkeypatch.setenv("PROVENANCE_CORS_ORIGINS", "http://localhost:5173, https://app.example.com")
        assert _cors_origins() == ["http://localhost:5173", "https://app.example.com"]


class TestReportCli:
    def test_writes_markdown_file(self, stub_build, tmp_path, capsys):
        from app.cli import main

        _fake_ingested_repo()
        out = tmp_path / "report.md"
        assert main(["report", "acme/widget", "-o", str(out)]) == 0
        assert out.read_text(encoding="utf-8").startswith("# Provenance report")
        assert "report written to" in capsys.readouterr().out

    def test_prints_markdown_to_stdout(self, stub_build, capsys):
        from app.cli import main

        _fake_ingested_repo()
        assert main(["report", "acme/widget"]) == 0
        assert "# Provenance report" in capsys.readouterr().out

    def test_not_ingested_fails_with_exit_1(self, capsys):
        from app.cli import main

        assert main(["report", "acme/never-ingested"]) == 1
        assert "not been ingested" in capsys.readouterr().err
