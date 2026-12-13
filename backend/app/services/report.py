"""Shareable evaluation report for one repository.

Combines the judge (M5), red-team challenges (M6), improvements (M7) and the
deterministic architecture graph (M7.1) into a single Markdown document.

Rendering is pure (no I/O, no LLM) so it is trivial to test. ``build_report``
runs each LLM stage exactly once and feeds the results forward, so building a
report costs one judge pass + one challenge pass + one improvement pass — not
the four-plus passes you would get by calling the endpoints independently.

Evidence labels (``E1``, ``E2`` …) are assigned per stage, so each section
carries its own evidence list instead of one merged (ambiguous) index.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, Optional

from ..config import Settings
from ..models.schemas import (
    ArchitectureResult,
    ChallengeResult,
    Citation,
    ImprovementResult,
    JudgeResult,
    ReportResult,
)
from . import architecture as architecture_service
from . import challenges as challenges_service
from . import improvements as improvements_service
from . import judge as judge_service

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
_PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _val(x) -> str:
    """Enum-or-string → plain string."""
    return str(getattr(x, "value", x))


def _label(name: str) -> str:
    return name.replace("_", " ").title()


def _evidence_block(citations: Iterable[Citation]) -> list[str]:
    cites = list(citations)
    if not cites:
        return ["_Evidence: none retrieved._", ""]
    lines = ["<details><summary>Evidence for this section</summary>", ""]
    for c in cites:
        lines.append(f"- **{c.id}** — `{c.file_path}:{c.start_line}-{c.end_line}`")
    lines += ["", "</details>", ""]
    return lines


def render_markdown(
    judge: JudgeResult,
    challenges: ChallengeResult,
    improvements: ImprovementResult,
    architecture: Optional[ArchitectureResult] = None,
    *,
    generated_at: Optional[str] = None,
) -> str:
    """Render the full report. Pure function of its inputs."""
    repo_id = judge.repo_id
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out: list[str] = []

    out += [
        f"# Provenance report — {repo_id}",
        "",
        f"_Generated {stamp}. LLMs reason; evidence determines what can be claimed — "
        "`[E#]` markers refer to the evidence list at the end of each section._",
        "",
    ]

    # --- Summary / judge ---------------------------------------------------
    out += [
        "## Summary",
        "",
        f"**Overall score: {judge.overall_score}/100**",
        "",
        "| Dimension | Score (0-10) |",
        "|---|---|",
    ]
    for d in judge.dimensions:
        out.append(f"| {_label(d.name)} | {d.score:g} |")
    out.append("")

    if judge.total_claims:
        integrity = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in judge.claim_integrity_summary.items())
        out += [f"Claim integrity ({judge.total_claims} README claims checked) — {integrity}.", ""]

    for d in judge.dimensions:
        out += [f"**{_label(d.name)}** — {d.explanation}", ""]

    if judge.strengths:
        out += ["### Strengths", ""] + [f"- {s}" for s in judge.strengths] + [""]
    if judge.weaknesses:
        out += ["### Weaknesses", ""] + [f"- {w}" for w in judge.weaknesses] + [""]
    out += _evidence_block(judge.evidence_citations)

    # --- Challenges --------------------------------------------------------
    out += [
        "## Red-team challenges",
        "",
        f"{challenges.total_challenges} found — "
        f"{challenges.high_severity} high, {challenges.medium_severity} medium, {challenges.low_severity} low.",
        "",
    ]
    ordered = sorted(challenges.challenges, key=lambda c: _SEVERITY_ORDER.get(_val(c.severity), 9))
    for i, c in enumerate(ordered, 1):
        out += [
            f"### {i}. [{_val(c.severity).upper()}] {_label(_val(c.category))}",
            "",
            f"- **Claim / observation:** {c.claim}",
            f"- **Challenge:** {c.challenge}",
            f"- **Why:** {c.explanation}",
            f"- **Confidence:** {_val(c.confidence)}"
            + (f" · **Evidence:** {', '.join(c.evidence_ids)}" if c.evidence_ids else ""),
            "",
        ]
    out += _evidence_block(challenges.evidence_citations)

    # --- Improvements ------------------------------------------------------
    out += [
        "## Recommended improvements",
        "",
        f"{improvements.total_improvements} recommendations — "
        f"{improvements.critical_count} critical, {improvements.high_count} high, "
        f"{improvements.medium_count} medium, {improvements.low_count} low.",
        "",
    ]
    ranked = sorted(improvements.improvements, key=lambda m: _PRIORITY_ORDER.get(_val(m.priority), 9))
    for i, m in enumerate(ranked, 1):
        out += [
            f"### {i}. [{_val(m.priority).upper()}] {m.title}",
            "",
            f"- **Problem:** {m.problem}",
            f"- **Recommendation:** {m.recommendation}",
            f"- **Rationale:** {m.rationale}",
        ]
        if m.affected_files:
            out.append("- **Affected files:** " + ", ".join(f"`{f}`" for f in m.affected_files))
        out += [f"- **Confidence:** {_val(m.confidence)}", ""]
    out += _evidence_block(improvements.evidence_citations)

    # --- Architecture ------------------------------------------------------
    if architecture is not None:
        out += ["## Architecture overview", ""]
        if architecture.summary:
            out += [architecture.summary, ""]
        out.append(f"{architecture.total_nodes} components, {architecture.total_edges} relationships (derived deterministically from the file inventory).")
        out.append("")
        if architecture.mermaid:
            out += ["```mermaid", architecture.mermaid.rstrip(), "```", ""]

    return "\n".join(out).rstrip() + "\n"


def build_report(
    repo_id: str,
    *,
    settings: Settings,
    top_k: Optional[int] = None,
    include_architecture: bool = True,
    llm=None,
) -> ReportResult:
    """Run judge → challenges → improvements once each and assemble the report.

    Raises the same ``RepoNotIndexedError`` / ``Ollama*Error`` as the stages.
    """
    judge = judge_service.judge_repository(repo_id=repo_id, settings=settings, top_k=top_k, llm=llm)
    challenges = challenges_service.generate_challenges(repo_id=repo_id, settings=settings, top_k=top_k, llm=llm)
    # Reuse the two results above instead of letting M7 recompute them.
    improvements = improvements_service.generate_improvements(
        repo_id=repo_id,
        settings=settings,
        top_k=top_k,
        llm=llm,
        judge_fn=lambda **_kw: judge,
        challenges_fn=lambda **_kw: challenges,
    )
    architecture = (
        architecture_service.build_architecture_graph(repo_id=repo_id, settings=settings)
        if include_architecture
        else None
    )
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return ReportResult(
        repo_id=repo_id,
        generated_at=generated_at,
        overall_score=judge.overall_score,
        markdown=render_markdown(judge, challenges, improvements, architecture, generated_at=generated_at),
        judge=judge,
        challenges=challenges,
        improvements=improvements,
        architecture=architecture,
    )
