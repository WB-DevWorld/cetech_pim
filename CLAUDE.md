# CETECH PIM — working rules and progress log

One file for every session, in Claude Code or Cowork. Read it first, update the progress log last.
Owner and sole approver: Frank. Background: `../CETECH_Project_Understanding_2026-11-10.md` and `../CETECH_PIM_KICKOFF_PROMPT.md` (one folder up from this repo). Do not re-read the source package unless you need exact wording.

## Goal

A pilot build of `cetech_pim` in about one week (started 11 Nov 2026). Pass test: a named Editor, Reviewer and Manager take 10–20 real CETECH products from nothing to an approved Listing on the deployed practice site, with no developer beside them.

## Rules that do not bend

1. The PIM never writes ERPNext Item, stock, price or ledger records. `cetech_pim/tests/test_safety_boundary.py` must keep passing unchanged. Only Frank can move this boundary (decision D1).
2. No transport, no bridge. Nothing is sent to any store. Never touch cetechbpa.com, the old ERPNext, or the CETECH Delivery Engine plugin.
3. Practice site https://erpnext.benuel.dedyn.io: looking is fine. Any change (deploy, migrate, role assignment, data) needs Frank's go-ahead each time. Never press Deploy in Dokploy; it rebuilds all twelve apps. There is no backup of its current state.
4. No credential in the repo, in the project folder, or in a commit.
5. Confirmed changes go to both remotes, same commits, no force-push: `origin` (janelove-tech, the tracking remote) and `wbdevworld` (WB-DevWorld). Switch the GitHub account for the second push, then switch back. Rule text: `../.cursor/rules/push-both-remotes.mdc`.
6. Verify by running. For each change: the real suite in a real bench (`bench --site <site> run-tests --app cetech_pim`), the JS tests (`node --test cetech_pim/tests/js/*.js`), and, where there is a screen, a browser look signed in as an Editor, Reviewer or Manager, never only as Administrator. Write down what ran and what could not run.
7. Check the installed Frappe/ERPNext v16 source before trusting memory.
8. Smallest change that makes the pilot work. Engineering choices are ours to make and report afterwards. Owner decisions (business rules, hard to undo, changes to the deployed site, money) go to Frank with a recommendation and a default.
9. This checkout has eleven linked worktrees on `D:\CETECH-*`. Do not run `git worktree prune` or `git gc --prune`.

## Verified on 11 Nov 2026 (and how)

- Baseline at `e466915` (main, 0.8.2): 184 Python tests pass (154 + 30) on Frappe 16.52.0, ERPNext 16.51.1, Python 3.14; 54 JS tests pass on Node 24. Ran in a native bench in the Cowork cloud workspace on MariaDB 10.11, not 11.8 and not Docker. Re-run in Docker on the laptop before changing anything.
- Practice site runs `cetech_pim` 0.8.2, not 0.8.1. Four deployed JS/CSS assets are byte-identical to `e466915`. Not known: whether 0.8.2 is in the image or was patched into the running container (a restart would then fall back to 0.8.1).
- Practice site data: 10 demo Items (SKU001–SKU010), 7 Item Groups (defaults plus one demo), 1 Brand, 239 UOMs, 2 Companies; 2 families with no attributes, 0 PIM Attributes, 1 Product Model, no SKUs, offers or listings; nobody holds a PIM role; scheduler enabled.
- Cost exposure, ran as real users: a user holding only PIM Editor, Reviewer or Manager can read `valuation_rate` and `standard_rate` on any Item (list and form). They cannot read Item Price, Bin or Stock Ledger Entry. On screen, an Editor can open the whole ERPNext Item form (Accounting, Inventory, Purchasing and Sales tabs) and the Stock workspace. Cause: `install.ensure_catalogue_read_permissions` grants read/report/print on Item.
- First look as a non-Administrator (headless Chromium against the cloud bench, signed in as a PIM Editor): the app tile, PIM sidebar, workspace, Product Model list and form, New SKU form and Listing list all open without error. Not yet done: a full product walked through by three roles (step 1).
- Variants: `PIM SKU.variant_label` is read by nothing (not the snapshot, not the transform). The snapshot's attributes come from the Product Model only, so every listing of one model carries the same values and `_split_dimensions` never finds a varying one. Every variable plan today is one axis named after the first variant dimension, with offer display labels as the options.
- Units: `contract._typed_value` returns the unit separately; `transform._option_text` ignores it. Confirmed.
- Packs: simple and variation documents both take `sku` from `erp_reference.item_code`. Confirmed. `PIM Sellable Offer.offer_code` is already unique.
- Self-approval: Frappe's check is `user == "Administrator" or transition.allow_self_approval or user != doc.owner` (`frappe/model/workflow.py`). It only compares against the record's creator. Setting the flag to 0 on every transition would stop an editor submitting their own product, and would not stop one person reviewing and approving. A different-person rule needs code in `services/review.py`.
- Staleness is event-driven: `bump_product_revision` / `bump_listing_revision` recompute `approval_current` whenever material content changes, on any related save. No scheduler is needed for that. The real gap: a Listing's flag and list indicator look only at the Listing; they do not turn when its product goes stale (`evaluate_publication_eligibility` does check both).
- Empty family: a model in a family with no attributes scored 37.5%, Incomplete, Not Ready with 5 blocking issues. It does not pass readiness; the fault is the message and the missing warning.
- SKU→Item uniqueness is app code plus a non-unique index (`pim_sku_item_enabled`). Confirmed by reading.
- No `scheduler_events`; CI runs only the Python suite; README describes 0.8.0. Confirmed by reading.

## Plan (status: agreed with Frank 11 Nov; decisions as in the table below)

Steps 0–2 need no owner decision. Steps marked D follow the decision table. Step 9 needs Frank's go-ahead for each sub-step, every time.

| # | Step | Shows it works |
|---|------|----------------|
| 0 | Laptop stack: Docker bench from the CI recipe (MariaDB 11.8, Redis 8.6), ERPNext + this app, baseline suite green, three users (Editor, Reviewer, Manager). Branch `pilot/0.9`. | 184 + 54 pass; three logins work |
| 1 | Walk one real product from nothing to an approved listing in the browser as the three users. List every place a role is stuck. This list reorders steps 3–8. | Screenshots per role; blocker list in this file |
| 2 | Small fixes: units in store text ("18 V"); empty-family warning and wording; listing indicator and form show "product approval stale"; JS tests in CI; README to current. | New tests; screen check |
| 3 | Access: fix what step 1 found; Item access for PIM roles becomes pick-only (`select`), no cost fields (D5); SKU→Item uniqueness enforced in the database. | Permission tests as each role; probe that cost fields are refused |
| 4 | Variants: typed variant values on the SKU for the family's variant dimensions, unique combination per model, label composed from the values; snapshot carries them (contract 1.1); transform emits every dimension. | Tests with a size × colour and a length × diameter product; plan review screen |
| 5 | Identity (D1): PIM-issued permanent code on each SKU (CT-000001: `CT-` plus six digits, database-unique, never reused). Item still linked, not created. Store SKU reads the PIM code. | Allocation test incl. concurrent inserts; safety test untouched |
| 6 | Packs (D2): each offer gets its own store SKU; planner stops blocking piece + box. | Plan for one Item sold by piece, box and carton |
| 7 | Approval (D3): approver must differ from the person who submitted, enforced in `review.py`, switch in PIM Settings. | Tests as three users; screen message |
| 8 | Pilot data: ERPNext masters (Item Groups, Brands, Items) and families/attributes for the sample products in `../pilot_data/` as import files; rehearsal of 3 real products end to end locally; two-page staff guide. Tag 0.9.0, push both remotes. | Rehearsal screenshots; clean install + migrate from 0.8.2 |
| 9 | Practice site (each sub-step on Frank's go-ahead): backup, child image on the current pinned digest, cutover, migrate, the three pilot users and roles, masters loaded, smoke test as each role. | Version on site; the three logins complete one product |

Deferred until after the pilot: WooCommerce import of the ~5,000 existing products; bulk editing beyond Frappe's own list actions and Data Import; new fields for GTIN/barcode, related products and fact provenance (warranty and country of origin are entered as family attributes during the pilot); AI refinement steps; Google Product Taxonomy mapping; markets; PIM-created Items; company-owned GitHub organisation and image base; realtime.

## Engineering notes for the build

- Variant values: reuse the typed child table `PIM Product Attribute Value` on `PIM SKU` (new table field), restricted to attributes the family flags `variant_dimension`. Keep `variant_label` as the composed, read-only label. Material change → bump product revision.
- Contract: add the SKU's variant values to the snapshot payload and raise the contract version; keep 1.0 snapshots readable.
- Store SKU: one function decides it (offer → code); the transform only reads the result from the payload.
- Version this work 0.9.0; one patch per schema change; `after_migrate` stays idempotent.

## Bench recipe gotchas (learned 11 Nov)

- `bench` refuses to run as root; use a normal user.
- `bench init` needs `crontab` installed.
- Where the GitHub API is unreachable, `bench get-app erpnext` fails; use `bench get-app https://github.com/frappe/erpnext --branch v16.51.1`.
- CI recipe is in `.github/workflows/ci.yml` (Frappe v16.52.0, ERPNext v16.51.1, Python 3.14, Node 24).

## Decisions

Frank replied on 11 Nov. Where he did not comment, the recommendation stands as the default he was told it would be.

| ID | Question | In force | Source |
|----|----------|----------|--------|
| D1 | Who issues SKU codes; who creates Items | The PIM issues a permanent neutral code per SKU, format **CT-000001** (`CT-` plus six digits). Items are still made in ERPNext first and linked; the safety test is untouched. PIM-created Items wait for pilot evidence. Store SKU = the PIM code. | Frank confirmed the code and its length. The rest is the default. |
| D2 | Store SKU for a pack | Piece offer uses the SKU code; each pack offer is code + suffix from unit and quantity (CT-000123-BX50), locked once approved. | Default |
| D3 | Different-person approval | On: whoever submits for review cannot review or approve the same record. Switch in PIM Settings, default on. | Default |
| D4 | Pilot staff and products | Three test logins stand in for staff (see Pilot inputs). Products: the sample set in `../pilot_data/`. Real staff names come later. | Frank |
| D5 | May catalogue staff see cost and standard rate | No. | Default |
| D6 | Practice-site deployment route | Frank expects Claude Code on the laptop to have the access it needs (Docker, both GitHub accounts, the server). Check each on day 1 and report what is missing. Having access is not a go-ahead: rule 3 still applies to every change. | Frank |

## Pilot inputs

- **Logins.** Three test accounts: `pilot.editor@cetech-pilot.test` (PIM Editor), `pilot.reviewer@cetech-pilot.test` (PIM Reviewer), `pilot.manager@cetech-pilot.test` (PIM Manager). Frank holds the passwords and gives them in the session prompt. Never write a password into this file, the repo, the project folder or a commit; pass them to scripts through environment variables. Create the accounts with the welcome email off. On the practice site they are created only on Frank's go-ahead.
- **Products.** `../pilot_data/pilot_products_2026-11-11.json` (full detail) and `.csv` (one row per offer, for people). 18 real products read from public pages of cetechbpa.com/gh on 11 Nov: 10 core, 8 extended; 60 SKUs and 70 offers in all (core: 33 and 42). Everything marked proposed (family, stock unit, working name, brand read from a title) is for staff to confirm. Prices in the file are a recognition aid only and must not be loaded into the PIM. Do not download images from the live store without Frank's go-ahead.
- **What the sample teaches** (design input for steps 4–6):
  - The store's SKU field holds Woo ids, slugs, free text and "N/A". It is not an identity.
  - Packs are a variation attribute called Quantity on the store (piece / half box of 100 / box of 200). In the PIM they are offers on one SKU. Products 2, 6, 7 and 16 cover this.
  - Two dimensions with gaps: the safety overall has 4 of 6 size × reflector combinations.
  - Duplicate combination in live data: the TOTAL rotary hammer has two variations with the same values. The unique-combination rule must refuse it with a message staff can act on.
  - Variation values are slugs without units (`1200watts`, `4-liters`). The PIM needs value plus unit.
  - Brand is empty on the store for 9 of the 18. Weight and dimensions are placeholders.

## Progress log

- 2026-11-11 (Cowork): Orientation. Baseline suite run in a cloud bench (see Verified). Practice site inspected read-only as Administrator through the browser. No code changed, nothing committed, nothing changed on the practice site. This file written to the working tree, uncommitted. Left behind: `../_claude_transfer/cetech_pim_main.bundle` (a copy of `main` used to move the code; safe to delete). Next: Frank's reply to the kickoff message, then step 0 in Claude Code.
- 2026-11-11 (Cowork, second pass): Frank answered. CT-000001 confirmed; test logins and a sample product set stand in for staff and products; Claude Code is expected to have laptop, GitHub and server access. Decision table updated. Sample set written to `../pilot_data/` after reading 18 public product pages on cetechbpa.com/gh in the browser (read only; the store's API and scripted fetches are refused with 403, so pages were opened one at a time). Still no code changed and nothing committed. Next: step 0 in Claude Code.
