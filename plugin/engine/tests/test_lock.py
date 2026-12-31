"""Several Study Desk tabs save at the same moment: every result must reach the record log."""
import csv
import subprocess
import sys

import pytest

from vault_learning.lock import Busy, writing


def _record(vault, note):
    return subprocess.Popen([sys.executable, "-m", "vault_learning", "--vault", str(vault), "record", note,
                             "--result", "pass", "--cue", "notation"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def test_records_at_the_same_moment_are_all_logged(vault):
    notes = ["Alpha", "Beta", "Lemma Zeta", "Gamma Theorem"] * 4
    runs = [_record(vault, n) for n in notes]
    errors = [p.communicate()[1] for p in runs]
    assert [p.returncode for p in runs] == [0] * len(runs), errors
    with open(vault / "Courses/_learning/record-log.csv", encoding="utf-8") as f:
        assert sorted(r["note"] for r in csv.DictReader(f)) == sorted(notes)
    assert not list(vault.rglob("*.tmp"))


def test_a_second_writer_gives_up_without_writing(vault):
    with writing(vault):
        with pytest.raises(Busy, match="nothing was written"):
            with writing(vault, wait=0.1):
                pass
    with writing(vault, wait=0.1):      # free again
        pass
