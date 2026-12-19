"""#911: the decision page, its exit codes and the gate source say the same thing."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "assurance" / "FOUR-DECISION-VALUES.md"
DECISION = ROOT / "docs" / "assurance" / "DECISION-RECEIPT.md"
GATE = ROOT / "uibc_core" / "gate.py"


def test_page_states_all_four_decisions_and_their_exit_codes():
    text = PAGE.read_text(encoding="utf-8")
    for row in (
        "| `ALLOW` | 0 |",
        "| `ALLOW_DISPUTED` | 0 |",
        "| `DENY` | 2 |",
        "| `HOLD` | 3 |",
    ):
        assert row in text
    assert "--coverage-max-age` takes **seconds**" in text
    assert "no key set and no key epoch" in text
    assert "UNVERIFIABLE" in text


def test_gate_source_has_the_same_four_exit_codes():
    source = GATE.read_text(encoding="utf-8")
    assert '"exit_code": {"ALLOW": 0, "ALLOW_DISPUTED": 0, "DENY": 2, "HOLD": 3}[decision]' in source
    assert "ALLOW_DISPUTED  -> 0" in source


def test_withdrawn_competitor_claim_is_not_restated_as_ours():
    text = DECISION.read_text(encoding="utf-8")
    assert "only capability here that a competitor does not have at all" not in text
    assert "对手完全没有的那条能力" not in text
    assert "FOUR-DECISION-VALUES.md" in text
