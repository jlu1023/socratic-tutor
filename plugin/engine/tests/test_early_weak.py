"""Extra practice before the review date, and the `weak` flag."""
import datetime as dt

from vault_learning.history import weak
from vault_learning.state import State, apply_result

D = dt.date


def st(level="secure", since=D(2026, 12, 1), review=D(2027, 1, 10), rung=21):
    return State(mastery=level, mastery_since=since, last_quizzed=D(2026, 12, 20), review=review, review_interval=rung)


def test_an_early_pass_keeps_the_rung_and_restarts_the_wait():
    n = apply_result(st(), True, D(2026, 12, 30))
    assert (n.review_interval, n.review) == (21, D(2027, 1, 20))


def test_daily_extra_passes_never_climb():
    s = st(rung=3, review=D(2026, 12, 31))
    for i in range(5):
        s = apply_result(s, True, D(2026, 12, 30) + dt.timedelta(days=i))
        if i == 0:
            assert s.review == D(2027, 1, 2)
    assert s.review_interval == 3


def test_a_pass_on_the_day_climbs():
    assert apply_result(st(rung=7, review=D(2026, 12, 30)), True, D(2026, 12, 30)).review_interval == 21


def test_levels_still_move_early():
    a = apply_result(st("learning", D(2026, 12, 27), rung=3, review=D(2027, 1, 1)), True, D(2026, 12, 30))
    assert (a.mastery, a.review_interval) == ("secure", 3)
    assert apply_result(st(), True, D(2026, 12, 30), exam=True).mastery == "mastered"


def test_an_early_fail_still_comes_back_tomorrow():
    n = apply_result(st(), False, D(2026, 12, 30))
    assert (n.review_interval, n.review, n.mastery) == (1, D(2026, 12, 31), "secure")


def row(result, confidence="", source="cli", note="A", kind="node"):
    return {"note": note, "kind": kind, "result": result, "confidence": confidence, "source": source}


def test_weak():
    ok = row("pass")
    assert weak([ok, row("slip")]) == {"A": "slip"}
    assert weak([row("fail"), ok]) == {"A": "fail"}
    assert weak([row("slip"), row("pass", source="piece")]) == {"A": "slip"}
    assert weak([ok, row("pass", "2")]) == {"A": "unsure"}
    assert weak([row("fail"), ok, ok]) == {}
    assert weak([row("fail", kind="proof")]) == {}


def test_an_exam_question_masters_through_the_command(vault, capsys):
    import json
    from vault_learning.cli import main
    def run(day, *extra):
        assert main(["--vault", str(vault), "--date", day, "record", "Alpha", "--result", "pass", *extra]) == 0
        return json.loads(capsys.readouterr().out)
    run("2026-01-01"), run("2026-01-05")
    assert "can_master" in run("2026-02-10")
    assert main(["--vault", str(vault), "--date", "2026-02-11", "show", "Alpha"]) == 0
    assert json.loads(capsys.readouterr().out)["can_master"] is True
    assert run("2026-02-11", "--exam")["after"]["mastery"] == "mastered"
