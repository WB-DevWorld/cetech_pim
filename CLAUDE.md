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

Added on 11 Nov from the laptop (Claude Code session):

- Baseline re-run in Docker on the laptop at `e466915`: 184 Python tests pass (154 + 30) on Frappe 16.52.0, ERPNext 16.51.1, Python 3.14.8, MariaDB 11.8.9, Redis 8.6; 54 JS tests pass on Node 24.22 (container) and Node 25.9 (laptop).
- Correction to the staleness line above: up to 0.8.2 the list indicators in `pim_listing_list.js` and `pim_product_model_list.js` were never displayed. The workflows set `override_status = 0`, and Frappe then shows the workflow state in the list Status column and the form header and never calls `get_indicator` (`frappe/public/js/frappe/model/indicator.js`). "Approval Stale" and "Listing approved" existed only in code. Seen on screen and read in the installed source.
- CI on `main` has failed since 30 Oct (`a06cf5c`, `78bf884`, `e466915`): the tests job passes, the Lint and format job fails (3 Ruff errors, 10 files unformatted). Read from GitHub and reproduced with Ruff 0.14.10.
- List bulk actions: the listing list offers the workflow action for all ticked rows only when every ticked row is in the same state. Ticking a mixed selection shows no workflow action and no explanation. With one state ticked, Reopen, Submit for Review, Mark Reviewed and Approve each moved eight listings at once for the right login.
- Select values reach the store text as the option code (`brushless`), not the label (`Brushless`): the snapshot carries only the code. Needs the label in the payload (contract 1.1, step 4).
- ERPNext v16 UOM has a `symbol` field. The snapshot's `unit` is the UOM name.
- Access on 11 Nov: Docker Desktop 4.82 works (Engine 29.6.1, 4 CPUs, 9.7 GB). GitHub: `gh` holds both accounts; `janelove-tech` has admin and push on `janelove-tech/cetech_pim`, `wbdevworld` has admin and push on `WB-DevWorld/cetech_pim`; `main` is unprotected on both and both are at `e466915`. Practice server: `erpnext.benuel.dedyn.io` is 49.13.152.39, port 22 answers, and none of the three likely keys on the laptop (`id_ed25519`, `DevHetznerServer`, `cetech-deploy`) is accepted for `root`; no further keys were tried. No Dokploy address or API token is on the laptop; port 3000 on that host does not answer from here.

## Plan (status: agreed with Frank 11 Nov; decisions as in the table below)

Steps 0–2 need no owner decision. Steps marked D follow the decision table. Step 9 needs Frank's go-ahead for each sub-step, every time.

Status on 11 Nov: steps 0, 1 and 2 are done on branch `pilot/0.9`, committed locally, not pushed. Step 3 is next. A new step 3a (picture entry in one step) is proposed in "Step 1 findings" and waits for Frank (D9).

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

## Step 1 findings (walk of 11 Nov, laptop stack, 0.8.2)

Products 9, 1 (four of its nine variants) and 6 each reached approved listings through the three pilot logins. Screenshots and raw logs: `../Claude outputs/pilot_step1_walk_2026-11-11/` (start with `00_READ_ME_FIRST.md`). Every place a role was stuck or slowed, with the step that should deal with it:

Before anyone can start

1. Nobody among the three roles can create an ERPNext Item, Brand or unit. The Manager opening New Item, New Brand or New UOM gets a form shell with no Save and no message; Item Group gives a raw "No permission for Page" error. Two units the first product needed (Newton Meter, Volt) are not among ERPNext's 239 units. Intended under D1, but staff are not told. → step 8 (masters as import files) and open decision D8.
2. Editor on an empty site: New Product needs a family and none is offered. Opening New Product Family, Attribute, Category or Sales Surface from the sidebar shows a blank form with one tick-box, no Save and no message saying a Manager does this. → step 3.
3. The Editor's home shows the ERPNext tile, and the Stock workspace and Item form open (cost exposure, already known). → step 3 (D5).

Editor entering a product

4. Picture: the biggest blocker. A Media Asset cannot be saved without a file ("Frappe File is required for this asset."), the form has no upload button, and the file box offers nothing. The route that works is not discoverable: attach the picture to the product in the side panel, then make a Media Asset and pick the file, which is listed by a record id such as `3809f522ec` (same-named files are indistinguishable), then make a Product Media record. Three records for one picture. Uploads default to Private. → new step 3a.
5. Variant dimensions are demanded on the product: for the paint, the form blocks readiness until one Volume and one Colour are entered for the whole product, which is wrong for every other variant. → step 4.
6. `variant_label` is free text and a second SKU with the same label on a different Item was accepted. → step 4.
7. Listings and offers are named only by the offer label: four listings all called "1 bucket". Reviewer and Manager cannot tell them apart in the list, the form title, or a link box. → step 4.
8. Each sellable thing is three records on three forms (SKU, offer, listing); four variants were twelve forms. → step 4 for the SKU part; bulk create is deferred.
9. The Editor invents the product code by hand in lowercase-with-underscores. Friction, not a blocker. → step 5 may give this a sensible default.
10. Specification rows are not pre-filled; the unit box offers all 241 units for any measurement, so torque in litres is accepted. → later; note in the staff guide (step 8).
11. "Manufacturer model is missing" stays open as a warning on unbranded goods such as screws. → later.

Review and approval

12. The Manager's home has no count of what is waiting for approval (cards exist for Ready for Review only). The Product Review Queue report has the filter, but nothing points to it; there is no equivalent queue for listings awaiting approval. → step 7.
13. After approval the panel reads "Next step: Actions → Reopen", which reads as an instruction. → step 7.
14. A mixed selection in a list shows no bulk workflow action and does not say why (see Verified). → staff guide (step 8).
15. While a product's approval is stale, the listing form still shows the Local preparation button. → small follow-up with step 7.

Manager preparing the plan

16. "Capture plan for review" answers "depends on a disabled or missing input" when any participating listing has no snapshot. It does not name the listing or say to prepare it; snapshots are prepared one listing at a time. → step 6.
17. Paint plan (product 1): captured but unusable. Three "Variation attribute combination is not unique" blockers, because every option is the offer label "1 bucket", plus warnings that neither dimension varies. → step 4.
18. Screws plan (product 6): "This WooCommerce profile cannot be captured for review." with no reason. The cause is three listings on one Item. → steps 5 and 6.
19. Store text: units were dropped (fixed in step 2), a Select shows its code not its label (step 4), and the store SKU is the Item code (step 5).

What worked without help: the Manager's setup of attributes, families, categories and the sales surface; text, SKU, offer and listing entry; every workflow step for the right login; the Reviewer's workspace counts; the specification row editor; snapshot and plan capture for the simple product.

Proposed order for the rest, changed by this list: 3 Access, then 3a Picture entry in one step (new), 4 Variants (with listing names), 5 Identity, 6 Packs (with plan messages), 7 Approval (with the Manager's queue and the "Reopen" wording), 8 Pilot data and guide. Nothing else moves. Waiting for Frank's yes on adding 3a.

## Engineering notes for the build

- Variant values: reuse the typed child table `PIM Product Attribute Value` on `PIM SKU` (new table field), restricted to attributes the family flags `variant_dimension`. Keep `variant_label` as the composed, read-only label. Material change → bump product revision.
- Contract: add the SKU's variant values to the snapshot payload and raise the contract version; keep 1.0 snapshots readable.
- Store SKU: one function decides it (offer → code); the transform only reads the result from the payload.
- Version this work 0.9.0; one patch per schema change; `after_migrate` stays idempotent.
- Step 2 left `ADAPTER_CONTRACT` at 1.0 although the store text changed. A plan captured earlier reports `plan_changed` when checked, so nothing stale passes. Raise it once, with the step 4 transform change.
- Units: step 2 prints the snapshot's `unit` as it is (the UOM name, "66 Newton Meter"). If Frank chooses short symbols (open decision D7), add the UOM symbol to the payload in contract 1.1 at step 4.
- Both review workflows now set "Don't Override Status" (`override_status = 1`) so the list Status column and form header use the app's indicators. The Editorial State column still shows the workflow state.
- Laptop stack and how to run everything: `dev/laptop/README.md`. Its private env file is `C:\Users\Jane\CETECH-Private\pilot09\stack.env`, outside the project. Stack name `cetech-pilot09`, site `pilot.localhost` at http://localhost:8090, holding the walk data for products 9, 1 and 6. The older `cetech-pim082-rehearsal-local` stack on this laptop belongs to earlier work and was left alone.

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
| D6 | Practice-site deployment route | Frank expects Claude Code on the laptop to have the access it needs (Docker, both GitHub accounts, the server). Check each on day 1 and report what is missing. Having access is not a go-ahead: rule 3 still applies to every change. Checked 11 Nov: Docker and both GitHub accounts work; SSH to the server and any Dokploy access are missing (see Verified). Needed only at step 9. | Frank |

Open, put to Frank on 11 Nov. Each has a default that applies if he does not comment.

| ID | Question | Recommendation and default |
|----|----------|----------------------------|
| D7 | How a unit reads on the store | Use the short symbol from ERPNext's unit record when it is filled ("66 Nm", "18 V"), otherwise the unit's name ("66 Newton Meter"). Staff keep the symbols in ERPNext. Built at step 4. Default: as recommended. |
| D8 | Who adds Items, Brands and units for the pilot | None of the three pilot roles can, and that stays so. Whoever holds ERPNext rights loads them once from the import files of step 8, before staff start. Default: as recommended; no new rights for PIM roles. |
| D9 | Add step 3a, picture entry in one step | Yes: every product needs a picture and the Editor cannot find the route today. Default: add it after step 3. |
| D10 | CI on the pilot branch | Settled 11 Nov, Frank said yes: draft pull request 9 on `origin` (`pilot/0.9` into `main`) is open so each push is tested. It uses GitHub Actions minutes on a private repository. |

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
- 2026-11-11 (Claude Code on the laptop): Steps 0, 1 and 2 done on branch `pilot/0.9`. Nothing pushed. Nothing changed on the practice site; the only contact with its server was three refused SSH logins while checking access.
  - Access: Docker and both GitHub accounts work; SSH and Dokploy access to the practice server are missing (see Verified).
  - Step 0: laptop stack `cetech-pilot09` built from `dev/laptop/` on the CI versions. Baseline at `e466915` re-run there: 184 Python and 54 JS tests pass. The three pilot logins were created on `pilot.localhost` only, one PIM role each, welcome email off, passwords passed through environment variables; each login was confirmed to sign in. The ERPNext setup wizard was completed by script (company "CETECH Pilot", Ghana, GHS). As Administrator I added what no pilot role can: Brands TOTAL and AZAR, units Newton Meter and Volt, and 11 Items for products 9, 1 and 6.
  - Step 1: products 9, 1 (four of nine variants) and 6 walked to approved listings as the three logins; 19 findings recorded above; screenshots in `../Claude outputs/pilot_step1_walk_2026-11-11/`. Placeholder picture used; nothing downloaded from the store.
  - Step 2: units kept in store text; warning and wording for a family with no attributes; listings store and show "Product approval stale"; both workflows leave the list Status and form header to the app's indicators (found during the screen check: they had never been displayed); JS tests added to CI; README and changelog brought up to date; lint and format debt on `main` cleared so CI can go green. Final tree: 196 Python tests pass (160 + 36), 57 JS tests pass, Ruff check and format clean, `test_safety_boundary.py` unchanged. Each fix was looked at on screen as the Editor or Manager.
  - Could not run: CI itself (the branch is not pushed, and CI runs on pull requests and `main` only); a migrate from a real 0.8.2 site with existing listings (the two new patches ran on the laptop sites, which were installed fresh at 0.8.2 and then migrated); anything on the practice site.
  - Left on the laptop: stack `cetech-pilot09` running with the walk data; private env file at `C:\Users\Jane\CETECH-Private\pilot09\stack.env`. Noticed and not touched: `../Claude outputs/CETECH_pilot_logins_2026-11-11.txt` holds the three passwords inside the project folder, against rule 4; Frank to move it to a password manager.
  - Next: Frank's answers on D7–D10 and on pushing `pilot/0.9` to both remotes; then step 3.
  - Later the same day, on Frank's "Yes, push both": `pilot/0.9` pushed to `origin` and to `wbdevworld`, both at `56a1998`, no force, `origin` set as the tracking remote, active account switched back to `janelove-tech`. `main` is untouched on both (`e466915`). No CI run started, because CI runs on pull requests and `main` only; the draft pull request (D10) is not opened yet and waits for Frank's yes. This log line is a local commit that goes out with the next confirmed push.
  - Then, on Frank's "Yes, open draft PR" (D10 settled): draft pull request 9 opened on `origin`, `pilot/0.9` into `main`, https://github.com/janelove-tech/cetech_pim/pull/9. It is not for merging before step 8. CI started on `56a1998`; its result was not in when this line was written, so read it at the start of the next session. No pull request on `WB-DevWorld`: one CI run per push is enough.
