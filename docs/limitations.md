# Current limitations

Last updated on 25 December 2026. The short version is in the README.

## Evidence we do not have

- **Real records from one person only.** One co-owner agreed to show their own bKash records. They show that the readers work on that person's messages and statement. They say nothing about other people. We have also collected records from a few more people, but have not used them, because this person has the most transactions. None of these people runs a small business.
- **No real repayments.** The score has never been compared with loans that were or were not repaid.
- **No lender.** No lender has used Agrogami, and nobody has tested the price.
- **No outside review.** No lawyer has read the terms and privacy pages. No outside expert has checked the security.
- **No public dataset results, by choice.** The three public credit sets come from Taiwan, Germany and the Czech Republic. People there earn and repay differently, so results there would not show that Agrogami is fair to people in Bangladesh. The code to read them, and two document sets, is included, but we have not downloaded or tested any of them.
- **No proof of fairness.** The fairness check has run only on invented group labels.

## The model

- It learned from 2,000 made-up borrowers. We wrote the rule that decides who defaults, so the model can only rediscover our own rule.
- Over five splits its mean AUC is 0.70. Logistic regression does about as well.
- The 300–850 number is our own scale. It is not FICO and not a credit bureau score.
- The reasons show what moved the model. They do not prove a cause.
- A scope label says what a model was trained on. It does not prove that the model is valid.

## Reading records

- SMS readers accept known wording only. A new or changed message goes to review.
- The bKash readers were tried on one person's records. The Nagad-like templates are invented. The M-PESA wording follows examples published by developers and was never compared with real messages.
- SMS alone can miss payments. In the one real case, 35 of 42 outgoing payments had no SMS.
- The code can add statement rows to a ledger, but no web page or API route does it. The "Add evidence" page checks a file and forgets it.
- Reading photos of receipts and notebooks is not switched on. The code is there, but it still needs a trained model. Today photos are checked for size and readability only.
- Agrogami does not check that a message or statement is genuine. It checks that the numbers agree.

## Measures

- Full coverage is stated by a person. The system does not work it out from the records.
- Totals from incomplete records are totals of what was seen. They are not a guess at the rest.
- Balance measures need one daily closing balance for one account. Several accounts are not added together.
- Partial reversals and currency conversion are not supported.
- The limits in the pattern rules and in loan monitoring were chosen by hand and are not proven.

## Access and privacy

- There are no personal accounts, passwords or two-step login. There is one admin code today.
- Borrowers cannot sign in by themselves. Sharing works for made-up applicants only.
- Wrong codes, chat questions and trial sign-ups are limited. Other requests are not.
- Agrogami does not encrypt stored files or the database itself.
- There is no button or schedule for deleting records.
- There is no finished way to collect consent from real people.
- A question in the officer chat goes to Google. On the free tier, Google may keep it and people may read it.

## Running it

- The public site is a demo on one server. There is no uptime promise.
- Backup and recovery have not been tested.
- There are no schema migrations. Plan them before changing a database that is in use.
- A correction and its fresh assessment are two separate saves. A crash between them needs repair by hand.
- The load test was short, with 10 visitors at once. It does not show how the site behaves with many more.
- Local development was tested on Windows with Python 3.14.8 only.
- The Telegram bot has never run on the real Telegram.
