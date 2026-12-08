# Claim Triage

A case study: which insurance claims should a person look at first, and why?

Claim Triage reads a CSV of claims and writes a ranked review list with a plain reason for every flag.
It uses only the Python standard library and runs on your own computer.

```bash
python triage.py sample_claims.csv out
python test_triage.py
```

## Why rules on the insurer's own records

I first tried to find Medicare fraud in public annual provider summaries
([medicare-fraud-detector](https://github.com/Jrudani21/medicare-fraud-detector/pull/1)). It gave only weak leads:
those files have no claim IDs or dates. An insurer holds both, so simple checks become possible.

## Checks

| Rule | Flags | Weight |
|---|---|---|
| `outside_policy` | Loss date outside the policy period | 5 |
| `reused_invoice` | One provider invoice number on more than one claim | 5 |
| `duplicate` | Same claimant, loss date and amount | 4 |
| `shared_account` | One bank account used by different claimants | 4 |
| `frequent_claimant` | 3 or more claims within a year | 2 |
| `shared_phone` | One phone number used by 3 or more claimants | 2 |
| `early_claim` | Loss less than 30 days after cover began | 2 |
| `late_report` | Reported more than 60 days after the loss | 1 |

A claim's score is the sum of its weights. Ties are ordered by amount.

## Input

Columns: `claim_id, claimant_id, policy_start, policy_end, loss_date, report_date, amount, provider_id,
invoice_no, bank_account, phone`. Dates are `YYYY-MM-DD`. A row that cannot be read stops the run with its
line number, so no claim is skipped silently.

## Sample result

On the 14 made-up claims in `sample_claims.csv`, 9 are flagged. The cases were written to trigger the rules,
so this shows that the code works, not how well it finds fraud.

## Limits

- Never run on real claims.
- Thresholds and weights are starting guesses, not industry standards.
- Shared phones and accounts can be innocent, for example in one household.
- A flag is a reason to look, never proof of fraud.
