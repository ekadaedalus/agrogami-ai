# Responsible use

## What Agrogami is for

Agrogami helps a loan officer check wallet records. It shows a score with reasons, or explains why there is no score. **A person makes every loan decision.** No part of the system approves, refuses or pays out a loan.

Do not use it to decide a real loan, to set a price for one, or to compare people or groups.

## Missing evidence

Missing records can have ordinary causes: a new phone, a deleted message, cash sales or a payment that sends no SMS. So missing means unknown. It is never counted as zero, and it never lowers a score. Little activity or changing income does not show that a person cannot or will not repay.

When evidence is weak or under review, the score stays empty and the page says what to add. A missing receipt is never used as proof of a late payment.

## Scores and reasons

- Every model states its scope. A score from made-up training data is always marked `ILLUSTRATIVE`.
- A model trained on a public dataset cannot score an Agrogami applicant.
- `READY` means that a calculation is complete. It does not mean that a lender may rely on it.
- TreeSHAP reasons show what moved the model. They are not causes and not legal reasons for a refusal.
- The 300–850 scale is our own. It is not a credit bureau score.

## Generative AI

Only the officer chat uses a generative model (Gemini). It covers made-up applicants only. It must cite the records it uses, and the server checks each citation and number. It cannot change a record or a score. When there is no usable answer, the chat shows the matching records and says so.

Message reading, money totals, scores, reasons and fairness numbers never use a generative model.

## Fairness

Gender, area and similar details are kept apart, for offline checks only. The model never receives them, and the system never guesses them. Leaving them out does not make a model fair. We ran the fairness tool on invented group labels, which shows only that the tool runs. A real check needs consented data from enough real borrowers in each group.

## Consent and privacy

- Applicants in the public demo are made up.
- One co-owner agreed to show their own bKash records. Names, numbers and transaction IDs are hidden, only the admin code opens them, they get no score, and they never go to an AI service.
- A borrower can choose a lender, the parts to show and the number of days, and can stop at any time. Each lender view is logged. This works for made-up applicants only.
- Logs do not contain message text, phone numbers, amounts or access codes.

Before Agrogami handles real applicants it needs informed consent, a lawful purpose, a deletion process, encryption, personal accounts, a security review and a way for people to appeal.

## Corrections

A correction is added beside the original, with a reviewer alias and a reason. The original record and the old assessment stay. The new assessment has no score until a person assesses again.
