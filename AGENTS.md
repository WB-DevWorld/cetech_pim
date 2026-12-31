# AGENTS.md: CETECH-ERPNext-Pim (Frappe app `cetech_pim`)

Read this, then [`docs/ARCHITECTURE.md`](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/ARCHITECTURE.md) in CETECH-ERPNext. Everything else is found from its [PROJECT_KNOWLEDGE_INDEX.md](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/PROJECT_KNOWLEDGE_INDEX.md). Owner and only approver: Frank.

Before you start: the [guide for agents](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/knowledge/AI_AGENT_GUIDE.md) and the [lessons](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/knowledge/LESSONS_LEARNED.md) of all three repositories say what went wrong before and how to avoid it. A new lesson goes into your pull request under `Learned:`; it is collected from there every day.

Before a design or an answer about the business: [docs/business](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/business/README.md) in CETECH-ERPNext. An approved decision wins over newer code. What you build holds for every company and every shop, or says for which it does not.

## This app owns
Product knowledge: families, attributes, products, items and CT codes, offers, listings, pictures, documents, videos, text and translations, review and approval, the sealed publication snapshot and its contract, AI write-ups, ERPNext Item identity (only through `services/items.py`, off by default), PIM roles. Product decisions (D1 and up) and the standing rules are in `docs/DECISIONS.md`; a new one takes the next free number. The old progress log is kept as it was in `docs/history/`.

## Never here
- Anything that names a store. The PIM never imports the Commerce Bridge.
- Prices, stock, orders, customers, ledger records. Item price, cost or stock (rule 1, `cetech_pim/tests/test_safety_boundary.py`). One exception (D34): the module ItemProduct Pricing (`cetech_pim/itemproduct_pricing/`) works out prices from the landed cost and may write an Item Price when a person asks, or by itself where a pricing policy says so (D71); it imports nothing else of the PIM and nothing else imports it, so it can become its own app.
- Dockerfiles, images, Compose, server scripts, ERPNext set-up. They live in CETECH-ERPNext.
- Credentials of any kind.

## Public surface
`cetech_pim/api.py` (the functions other apps may import) and `cetech_pim/testing.py` (planned; ADR-0005: the functions and test factories other apps may use), the hooks `pim_publication_adapters` and `pim_store_systems`, `pimEveryPage.describe` in the browser (`public/js/pim_every_page.js`), and the snapshot contract (`publication/__init__.py`, `CONTRACT_VERSION`). Changing any of these needs a changelog line under "Public surface"; a breaking change needs an issue in CETECH-ERPNext first (ARCHITECTURE.md §9), and the old snapshot version stays readable for one release.

## Rules
- This repository is public. No server addresses, keys, private emails, staff names or business figures in files, commit messages or pull requests; `scripts/check_public_safe.py` catches the first three in CI.
1. Smallest change; tests, changelog line and guide line with every slice, and every other page the change makes untrue ([which ones](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/knowledge/DOCUMENTATION_MAINTENANCE.md)).
2. On-screen text follows the wording rules (`docs/WORDING.md`).
3. Branch `pim/<topic>`, draft pull request, CI green. Merged automatically when every check is green and no gated path is touched (ARCHITECTURE.md §12); tags follow the changelog. Production and the gates of §12.3 stay with Frank.
4. A release is a tag. The image is built in CETECH-ERPNext.

## Tests
`bench --site <site> run-tests --app cetech_pim`, `node --test cetech_pim/tests/js/*.js`, `ruff check`. A screen change is also looked at as an Editor, Reviewer and Manager, never only as Administrator.

Reports to Frank in plain English: done, next, left.

## Merging
Release tags are made by `.github/workflows/release-tag.yml` (Frank, 21 Dec 2026): when CI passes on `main` and `__version__` names a version that has a `## x.y.z` heading in CHANGELOG.md and no tag yet, it tags that commit `vx.y.z`. So a release is a release pull request that bumps `__version__` and the changelog; nobody makes the tag by hand.

Pull requests from `claude/*`, `pim/*`, `bridge/*` or `suite/*` branches are merged by `.github/workflows/auto-merge.yml` once every check on the last commit has passed, unless they are drafts, carry the label `needs-frank`, or change a gated file listed in that workflow. Gated files, production, keys, shop switches and business decisions stay with Frank.
