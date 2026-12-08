"""Rank insurance claims for human review, with a reason for every flag.

    python triage.py claims.csv [output_folder]

Writes worklist.csv and report.html. Python standard library only; nothing leaves the computer.
Dates are YYYY-MM-DD. provider_id, invoice_no, bank_account and phone may be blank.
A flag means "look at this", never "this is fraud".
"""
import csv
import html
import math
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

COLUMNS = ["claim_id", "claimant_id", "policy_start", "policy_end", "loss_date", "report_date",
           "amount", "provider_id", "invoice_no", "bank_account", "phone"]
# Starting values, not industry standards: each insurer should tune them on its own outcomes.
EARLY_DAYS = 30
LATE_REPORT_DAYS = 60
FREQUENT_CLAIMS = 3
SHARED_PHONE_CLAIMANTS = 3
WEIGHTS = {"outside_policy": 5, "reused_invoice": 5, "duplicate": 4, "shared_account": 4,
           "frequent_claimant": 2, "shared_phone": 2, "early_claim": 2, "late_report": 1}


def key(text):
    return "".join(c for c in text.upper() if c.isalnum())


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"missing columns: {', '.join(missing)}")
        claims, seen = [], set()
        for number, row in enumerate(reader, start=2):
            try:
                c = {k: (row[k] or "").strip() for k in COLUMNS}
                for k in ("policy_start", "policy_end", "loss_date", "report_date"):
                    c[k] = date.fromisoformat(c[k])
                c["amount"] = float(c["amount"].replace(",", "").lstrip("$"))
                if not c["claim_id"] or not c["claimant_id"] or not math.isfinite(c["amount"]):
                    raise ValueError("claim_id, claimant_id and amount are required")
                if c["claim_id"] in seen:
                    raise ValueError(f"claim_id {c['claim_id']} appears twice")
            except ValueError as error:
                raise ValueError(f"line {number}: {error}") from None
            seen.add(c["claim_id"])
            claims.append(c)
    return claims


def group(claims, make_key):
    groups = defaultdict(list)
    for c in claims:
        k = make_key(c)
        if k:
            groups[k].append(c)
    return groups.values()


def flag(claims):
    """Return {claim_id: [(rule, reason), ...]}."""
    flags = defaultdict(list)

    def add(c, rule, reason):
        flags[c["claim_id"]].append((rule, reason))

    def others(c, members):
        ids = [m["claim_id"] for m in members if m is not c]
        return ", ".join(ids[:5]) + (f" and {len(ids) - 5} more" if len(ids) > 5 else "")

    for c in claims:
        if not c["policy_start"] <= c["loss_date"] <= c["policy_end"]:
            add(c, "outside_policy", "loss date is outside the policy period")
        elif (c["loss_date"] - c["policy_start"]).days < EARLY_DAYS:
            add(c, "early_claim", f"loss {(c['loss_date'] - c['policy_start']).days} days after cover began")
        delay = (c["report_date"] - c["loss_date"]).days
        if delay > LATE_REPORT_DAYS:
            add(c, "late_report", f"reported {delay} days after the loss")

    for members in group(claims, lambda c: (c["claimant_id"], c["loss_date"], c["amount"])):
        if len(members) > 1:
            for c in members:
                add(c, "duplicate", f"same claimant, date and amount as {others(c, members)}")

    for members in group(claims, lambda c: key(c["invoice_no"]) and key(c["provider_id"])
                         and (key(c["provider_id"]), key(c["invoice_no"]))):
        if len(members) > 1:
            for c in members:
                add(c, "reused_invoice", f"invoice also used on {others(c, members)}")

    for column, rule, minimum, label in [
            ("bank_account", "shared_account", 2, "bank account"),
            ("phone", "shared_phone", SHARED_PHONE_CLAIMANTS, "phone number")]:
        for members in group(claims, lambda c: key(c[column])):
            people = len({c["claimant_id"] for c in members})
            if people >= minimum:
                for c in members:
                    add(c, rule, f"{label} shared by {people} claimants")

    window = timedelta(days=365)
    for members in group(claims, lambda c: c["claimant_id"]):
        for c in members:
            recent = [m for m in members if c["loss_date"] - window < m["loss_date"] <= c["loss_date"]]
            if len(recent) >= FREQUENT_CLAIMS:
                add(c, "frequent_claimant", f"{len(recent)} claims by this claimant within a year")
    return flags


def worklist(claims, flags):
    rows = [{"claim_id": c["claim_id"], "claimant_id": c["claimant_id"], "amount": c["amount"],
             "score": sum(WEIGHTS[rule] for rule, _ in flags[c["claim_id"]]),
             "reasons": "; ".join(reason for _, reason in flags[c["claim_id"]])}
            for c in claims if c["claim_id"] in flags]
    return sorted(rows, key=lambda r: (-r["score"], -r["amount"], r["claim_id"]))


def safe_cell(value):
    # stop spreadsheet programs running text from the input file as a formula
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def write(rows, total, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    fields = ["claim_id", "claimant_id", "amount", "score", "reasons"]
    with open(folder / "worklist.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, fields)
        out.writeheader()
        out.writerows({k: safe_cell(v) for k, v in r.items()} for r in rows)

    def e(value):
        return html.escape(str(value))

    cards = "".join(
        f"<li><b>{e(r['claim_id'])}</b> &middot; ${r['amount']:,.2f} &middot; score {r['score']}"
        f"<br>{'<br>'.join(e(x) for x in r['reasons'].split('; '))}</li>" for r in rows)
    value = sum(r["amount"] for r in rows)
    (folder / "report.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Claims to review</title>"
        "<style>body{font:16px system-ui;max-width:40em;margin:auto;padding:1em}"
        "li{margin:0 0 1em}</style>"
        f"<h1>Claims to review</h1><p>{len(rows)} of {total} claims flagged, "
        f"${value:,.2f} claimed. A flag is a reason to look, not proof of fraud.</p>"
        f"<ol>{cards}</ol></html>", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        data = load(sys.argv[1])
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot read claims: {error}")
    result = worklist(data, flag(data))
    folder = sys.argv[2] if len(sys.argv) > 2 else "out"
    write(result, len(data), folder)
    print(f"{len(result)} of {len(data)} claims flagged. See {folder}/report.html")
