# Agent and contributor guide

Read [Main line](#main-line) first. Write code, pull requests, commits, issues and docs in **English**.

**Production here**: this repository has no deploy path yet. Any future one counts.

## Production reservation

The single definition of the production reservation. Other tiers, skills and gates point here.

- **Only a production change returns to the owner.** A production change alters what production runs or stores (deploy, promote or apply to production; production secret write; manual production data write or deletion; production DNS, route or host change; unrecallable release; or scheduled unapproved production code). This repository has no deploy path yet, and any future one counts. A path can be a merge or a release-checkout pull.
- **Approval:** the owner approves the exact commit SHA or release tag of each production change, and is present when it runs. A "deploy" reply covers only the release that it names. Immediately before a production dispatch, get a live reply from the owner.
- **Self-guard:** an edit that removes, narrows or redefines the production reservation needs the owner's approval of its head SHA. This includes an edit that makes fewer production runs wait for the owner (deploy-path approval check, production job classification, or production environment settings). It also covers removing or weakening a pin of this section, its pin test, or the required check that runs the test.
- **Everything else is the agent's:** in any repository the owner owns, every non-production change, staging and canary deploy, release tag, rule text, skill, gate/release code, and required-check edit. Before merging gate or release code, an independent read-only reviewer inspects the head SHA and states whether the gate gets stricter, equal or looser. A looser edit in the self-guard follows the self-guard.
- **Every other hold is a defect:** a rule, skill, label or gate holding non-production work for the owner is a defect. Do the work, then fix the hold.

## Main line

**Files in, reports out.** A user uploads statements and reads right reports. Work that does not move this waits. The top-level design is [vision.md](vision.md), and it is fixed: a fault becomes an issue, and a reason to change the design is talked over with the owner first.

The pipeline runs one way, in four steps. A step reads the step before it and writes only its own records. No step changes an earlier one.

1. **Raw rows.** Every line of every file is one row with its own ID. A row is added, never merged and never edited.
2. **Resolution.** All rows of all accounts are read together: which rows are one event, which two are a transfer between own accounts. The answer and its reason are records of their own, and can be taken back.
3. **Accounts.** An event gets a category and is booked as a transaction, which keeps its identity and its history from one working out to the next. A payer is judged once, not once per row, and a person's answer wins: what a person says of a transaction, a split, a merge or a remark among it, is a record of its own and holds at the next working out. What a row does not say is marked `to confirm`; what no record says is booked as unexplained.
4. **Reports.** They add up the events. They guess nothing.

**Four numbers** say whether a pipeline change is good. The pull request states them before and after. The first three come from real public files; the command that measures them arrives with the reports.

- difference between the reports and the owner's own;
- own transfers booked as income or spending;
- share of the money that has a real category;
- lines of code between reading a file and the reports.

They are shown, and they block nothing.

## What the code may refuse

Only these. Everything else is booked, marked `to confirm`, and shown to the person:

1. An amount held as `float`: use `Decimal`.
2. A journal entry whose debits and credits differ.
3. Data of another user.
4. A file that cannot be read at all, and a request that is malformed or names something that does not exist.

A new guard, lock, fallback, retry or exception class names in its pull request the real file or the real incident that needs it. One that cannot name it is not added, and one found in the code without it is deleted.

## How to work

- **Delete first.** A pull request that adds a path removes the one it replaces, or names the one that will. Do not add a rule to old code to protect old code.
- **Test through the product.** Upload files and read reports over the API. Do not test private functions, and do not write a test for a checker. A test that only fails because the inside changed is deleted with the inside. One kind of test goes around the API: `tests/replies` reads replies of a model that a person wrote by hand and books them in memory, to show what a wrong reply puts in the books. A fault of reading or booking a reply is shown there.
- **One pass.** A corner found on the way becomes an issue. It is fixed now only when a real file hits it on the main line. Product code gets no extra review rounds: CI decides.
- **Docs say what the product does**, in the `readme.md` of the package. They do not list cases, locks or history.
- **Pages speak English and Chinese.** A sentence of a page is in `frontend/src/i18n/messages`, in both; the type check holds the two to the same keys. What the server writes itself is English.
- This repository is public: no secret, no real financial data, no personal data. Test data is invented.
- Every dependency carries a permissive licence: no GPL, no AGPL.
- Before `git push`, run `make check`: it needs no container. CI runs the journeys.

## Merge

- No direct commits to `main`. A pull request merges when the `finish` check is green and what section `Production reservation` asks for it is done: the independent review of gate or release code, and the owner's approval for a change that the self-guard names.
- A merge that reaches **production** is a production change (section `Production reservation`). Only a production change waits for the user.
