"""python test_triage.py"""
import tempfile
from pathlib import Path

import triage

here = Path(__file__).parent
claims = triage.load(here / "sample_claims.csv")
rules = {cid: {r for r, _ in found} for cid, found in triage.flag(claims).items()}
assert rules == {
    "C003": {"early_claim"},
    "C004": {"duplicate"},
    "C005": {"duplicate"},
    "C006": {"reused_invoice", "shared_account", "shared_phone"},
    "C007": {"reused_invoice", "shared_account", "shared_phone"},
    "C008": {"shared_account", "shared_phone"},
    "C009": {"outside_policy"},
    "C010": {"late_report"},
    "C013": {"frequent_claimant"},
}, rules

with tempfile.TemporaryDirectory() as d:
    header = ",".join(triage.COLUMNS)
    row = "=1+1,<b>,2026-01-01,2026-12-31,2027-01-05,2027-01-06,10,,,,"
    path = Path(d) / "x.csv"
    path.write_text(f"{header}\n{row}\n")
    data = triage.load(path)
    triage.write(triage.worklist(data, triage.flag(data)), 1, d)
    assert "'=1+1" in (Path(d) / "worklist.csv").read_text()
    assert "<b><b>" not in (Path(d) / "report.html").read_text()
    for bad in [row.replace("2027-01-05", "05/01/2027"), row.replace(",10,", ",nan,"), f"{row}\n{row}"]:
        path.write_text(f"{header}\n{bad}\n")
        try:
            triage.load(path)
        except ValueError as error:
            assert str(error).startswith("line ")
        else:
            raise AssertionError(f"accepted: {bad}")
print("ok")
