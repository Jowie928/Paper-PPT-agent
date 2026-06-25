from pathlib import Path

import pytest

from backend.workflows.paper_ppt.artifacts import ArtifactError, PaperPPTArtifactStore


def test_store_initializes_run_state(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")

    state = store.initialize(total_slides=2)

    assert state["run_id"] == "job-1"
    assert state["total_slides"] == 2
    assert (tmp_path / "agent_artifacts" / "run_state.json").exists()
    assert (tmp_path / "agent_artifacts" / "events.jsonl").exists()


def test_validate_research_requires_at_least_one_finding(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    store.write_json("agent_artifacts/research/findings.json", {"findings": []})

    with pytest.raises(ArtifactError, match="at least one finding"):
        store.validate_research()


def test_validate_research_returns_findings(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    store.write_json(
        "agent_artifacts/research/findings.json",
        {"findings": [{"id": "f1", "summary": "A useful finding"}]},
    )

    findings = store.validate_research()

    assert findings == [{"id": "f1", "summary": "A useful finding"}]


def test_validate_storyboard_requires_expected_slide_count(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=2)
    store.write_json(
        "agent_artifacts/storyboard/deck_plan.json",
        {"title": "Demo", "target_slide_count": 2},
    )
    store.write_json(
        "agent_artifacts/storyboard/slide_specs.json",
        {"slides": [{"slide_id": 1, "title": "Intro"}]},
    )

    with pytest.raises(ArtifactError, match="Expected 2 slide specs"):
        store.validate_storyboard(expected_slides=2)


def test_validate_storyboard_returns_slides(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    store.write_json(
        "agent_artifacts/storyboard/deck_plan.json",
        {"title": "Demo", "target_slide_count": 1},
    )
    store.write_json(
        "agent_artifacts/storyboard/slide_specs.json",
        {"slides": [{"slide_id": 1, "title": "Intro", "key_message": "Start"}]},
    )

    slides = store.validate_storyboard(expected_slides=1)

    assert slides[0]["slide_id"] == 1


def test_write_and_validate_slide_svg(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)

    path = store.write_slide_svg(1, '<svg xmlns="http://www.w3.org/2000/svg"></svg>')

    assert path == tmp_path / "svg_output" / "slide_001.svg"
    assert store.validate_slide_svg(1) == path


def test_validate_slide_svg_rejects_non_svg(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    (tmp_path / "svg_output" / "slide_001.svg").write_text("not svg", encoding="utf-8")

    with pytest.raises(ArtifactError, match="valid SVG"):
        store.validate_slide_svg(1)


def test_validate_review_rejects_failed_review(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    store.write_json(
        "agent_artifacts/reviews/slide_001_round_0.json",
        {"slide_id": 1, "passed": False, "issues": ["too dense"]},
    )

    with pytest.raises(ArtifactError, match="did not pass"):
        store.validate_review(1)
