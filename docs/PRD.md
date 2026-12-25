# Agrogami AI

Traceable underwriting from financial records traditional credit systems ignore

## The need

Many small businesses in Bangladesh have no credit file. Their money history is in wallet messages, statements, receipts and notebooks. A lender needs a way to check those records and to see where each number came from.

## Users

- **Loan officer:** checks evidence, asks questions and decides.
- **Borrower:** sees their own records in plain words and chooses what to share.
- **Lender:** sees only what a borrower shared.

Agrogami is not a lender and does not decide loans.

## What the product must do

1. Read wallet messages and statements with fixed rules, and keep the source of every value.
2. Count each payment once. Cancel reversed payments. Leave out transfers between a person's own accounts.
3. Send unclear records to a person.
4. Treat missing records as unknown, never as zero.
5. Give a score with reasons only when the evidence is good enough. Otherwise give no score and say what to add.
6. Keep every original record. Add corrections beside it.
7. Let a borrower share chosen parts for a limited time, log every view and stop at any time.
8. Never let a generative model work out money, scores or fairness.
9. Work in Bangla and English, and on a small phone.

## Where it stands

The web app, API, Prism, sharing, passports, officer tools and officer chat work with made-up applicants. The public demo is at https://agrogami.jmmn.tech. One co-owner's masked bKash records can be opened with the admin code only, and get no score.

Not done yet:

- a test against real repayments, which needs a lender's past loans and consent
- a first lender
- sign-in for borrowers and personal accounts for staff
- trained models for photos, notebooks and Bangla handwriting
- encryption, deletion, tested backups, and outside legal and security reviews

See `docs/limitations.md` for the full list and `docs/claims-register.md` for the evidence behind each claim.
