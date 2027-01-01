"""The company runs without a key: personas, board, plan, and a full pass with a stand-in model."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "vendor"))
sys.path.insert(0, str(REPO))

from firebull import registry  # noqa: E402

from company import personas  # noqa: E402
from company.board import Board, Card  # noqa: E402
from company.planner import plan  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def engine():
    registry.boot()
    return registry


def test_six_workers():
    assert set(personas.PERSONAS) == {"Researcher", "GTM", "Product manager", "Engineer", "Customer success", "Finance"}


def test_persona_tools_exist():
    for role, persona in personas.PERSONAS.items():
        missing = [t for t in persona["tools"] if t not in registry.TOOLS]
        assert not missing, f"{role} lists tools the engine does not have: {missing}"


def test_brief_carries_persona_and_rules():
    text = personas.brief_for("Finance", "Card: audit the costs")
    assert "Simran" in text and "never move money" in text and "audit the costs" in text


def test_board_roundtrip(tmp_path):
    board = Board(tmp_path / "board.json")
    ids = board.add([Card(title="a", for_role="Researcher", goal="g", done_when=["d"])])
    assert board.pending()[0].id == ids[0]
    board.claim(ids[0], "Karan")
    board.finish(ids[0], True, "found it")
    assert board.all()[0].status == "done" and board.all()[0].worker == "Karan"


def test_plan_fallback_keeps_words():
    cards = plan("make tea", lambda *a: "not json at all")
    assert cards[0].goal == "make tea"


PLAN = {"cards": [
    {"for_role": "Researcher", "title": "Market scan", "goal": "scan", "done_when": ["three sources"], "deadline": ""},
    {"for_role": "Engineer", "title": "Patch", "goal": "patch", "done_when": ["tests pass"], "deadline": ""},
    {"for_role": "Wizard", "title": "magic", "goal": "x", "done_when": [], "deadline": ""},  # bad role -> PM fallback
]}


class StubChat:
    def __init__(self):
        self.calls = 0

    def __call__(self, system, user):
        self.calls += 1
        return json.dumps(PLAN)


def test_full_pass_offline(tmp_path, monkeypatch):
    from company import runner
    from company.runner import run_company

    monkeypatch.setattr(runner, "engine_chat", StubChat)
    monkeypatch.setattr(runner, "Board", lambda: Board(tmp_path / "board.json"))
    monkeypatch.setattr(runner, "STANDUP_DIR", tmp_path / "standups")
    ran = []

    def fake_engine(task, max_steps=0, allow=None, **kw):
        ran.append((allow or [])[:3])
        return "done: " + task.splitlines()[0]

    from company import bridge
    monkeypatch.setattr(bridge.engine_loop, "run", fake_engine)

    report = _sync(run_company("launch the blog"))
    assert len(ran) == 3 and "browser" in ran[0] and "shell" in ran[1]
    assert "launch the blog" in report or "standup" in report.lower()
    board = Board(tmp_path / "board.json")
    assert all(c.status == "done" for c in board.all())
    assert (tmp_path / "standups").exists()


def _sync(awaitable):
    import asyncio
    return asyncio.run(awaitable)


def test_roles_cover_the_card_schema():
    # read the source: the card schema (manager/card.py) builds its enum straight from ROLES
    source = (REPO / "agent/agents/manager/prompts.py").read_text(encoding="utf-8")
    import re
    block = re.search(r"ROLES = \{(.*?)\}", source, re.DOTALL).group(1)
    named = set(re.findall(r'"([A-Za-z ]+)":', block))
    assert set(personas.PERSONAS) <= named


def test_manager_adds_followup_for_blocked(tmp_path):
    from company.manager import review

    board = Board(tmp_path / "board.json")
    ids = board.add([Card(title="research", for_role="Researcher", goal="g", done_when=["d"])])
    board.claim(ids[0], "Karan")
    board.finish(ids[0], False, "Blocked: yes. the browser failed")

    def chat(system, user):
        assert "whiteboard" in system and "blocked" in user
        return json.dumps({"new_cards": [{"for_role": "Researcher", "title": "retry research",
                                          "goal": "try another source", "done_when": ["source cited"], "deadline": ""}],
                           "notes": "one retry"})

    extra = review("ship it", chat, board)
    assert len(extra) == 1 and extra[0].for_role == "Researcher" and extra[0].status == "open"


def test_manager_bad_answer_adds_nothing(tmp_path):
    from company.manager import review

    board = Board(tmp_path / "board.json")
    board.add([Card(title="a", for_role="Researcher", goal="g", done_when=["d"])])
    assert review("ship it", lambda system, user: "no cards needed", board) == []
    assert review("", lambda system, user: "not json at all", board) == []


def test_manager_empty_board_adds_nothing():
    from company.manager import review

    assert review("ship it", lambda system, user: json.dumps({"new_cards": []}), Board()) == []


def test_voice_writes_audio_or_says_no(tmp_path):
    from company.voice import speak

    out = speak("# Standup\n\nsab theek hai, ek card done.", tmp_path / "s.mp3")
    if out is None:
        pytest.skip("no speech engine on this machine")
    assert Path(out).exists() and Path(out).stat().st_size > 0
