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
5. Changes go to both remotes, same commits, no force-push. Work branches and their draft pull requests may be pushed without asking (D19, 12 Nov); merging into `main`, tags and releases are pushed only on Frank's word. Remotes: `origin` (janelove-tech, the tracking remote) and `wbdevworld` (WB-DevWorld). Switch the GitHub account for the second push, then switch back. Rule text: `../.cursor/rules/push-both-remotes.mdc`.
6. Verify by running. For each change: the real suite in a real bench (`bench --site <site> run-tests --app cetech_pim`), the JS tests (`node --test cetech_pim/tests/js/*.js`), and, where there is a screen, a browser look signed in as an Editor, Reviewer or Manager, never only as Administrator. Write down what ran and what could not run.
7. Check the installed Frappe/ERPNext v16 source before trusting memory.
8. Smallest change that makes the pilot work. Engineering choices are ours to make and report afterwards. Owner decisions (business rules, hard to undo, changes to the deployed site, money) go to Frank with a recommendation and a default.
9. This checkout has eleven linked worktrees on `D:\CETECH-*`. Do not run `git worktree prune` or `git gc --prune`.
10. Every report to Frank says, in plain everyday English, what was done, what is next and what is left. Each time, including short turns such as a push or a CI check. Keep jargon, file names and commit numbers to the little that is needed as evidence. (Frank, 11 Nov.)

11. Work in small finished slices so that whatever exists is usable if the project pauses: continuous development, integration, delivery, testing and deployment. `main` always works; each slice has its tests, its changelog line and its guide line; the route to the practice site is written down and scripted (`docs/DELIVERY.md`). This does not lift rules 3 and 5: pushes on Frank's confirmation, every change to the practice site on his go-ahead, he presses Deploy. (Frank, 12 Nov.)

12. On-screen text is checked against these wording rules before every release, with `dev/wording/list_new_text.py`. They come from the UX reference in the source package (`../CETECH_ERPNext_Project_Package_2026-11-08/07_BUSINESS_AND_UX_REFERENCE_EXPORTS/Menu UI UX Admin and Users Principles.txt`), from rule 10, and from how the app already writes. Frank asked on 12 Nov whether text had been checked against agreed rules; it had not been, as a deliberate pass.
    - Use the words staff use, and one word for one thing, as in the Words table of `docs/PILOT_STAFF_GUIDE.md` (product, item, PIM code, offer, Store SKU, listing).
    - A message says what is wrong and what to do next. "You cannot" alone is not enough.
    - A label does not stand alone where its effect is not obvious: the field has a line under it in plain words.
    - Numbers agree with their words: 1 item, 2 items; 1 was, 2 were.
    - No success is shown before the server has accepted the change. A count is shown only when it was counted.
    - A message does not give away names or records the person may not see.
    - Spelling as the app already has it: colour, catalogue. Short sentences. No jargon, no file or function names on screen.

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

Status on 11 Nov, end of day: steps 0 to 8 (with 3a) are done on branch `pilot/0.9`. Steps 0 to 7 are on both remotes with a passing GitHub check. Step 8, with the version set to 0.9.0, went to both remotes the same night with the tag `v0.9.0`. Step 9 was carried out on 12 Nov on the site Frank named that day, `pim.cetechbpa.com` (see "Step 9 results"): it runs 0.9.0 with the setup data loaded. Left: the pilot itself, by staff, with the guide.

| # | Step | Shows it works |
|---|------|----------------|
| 0 | Laptop stack: Docker bench from the CI recipe (MariaDB 11.8, Redis 8.6), ERPNext + this app, baseline suite green, three users (Editor, Reviewer, Manager). Branch `pilot/0.9`. | 184 + 54 pass; three logins work |
| 1 | Walk one real product from nothing to an approved listing in the browser as the three users. List every place a role is stuck. This list reorders steps 3–8. | Screenshots per role; blocker list in this file |
| 2 | Small fixes: units in store text ("18 V"); empty-family warning and wording; listing indicator and form show "product approval stale"; JS tests in CI; README to current. | New tests; screen check |
| 3 | Access: fix what step 1 found; Item access for PIM roles becomes pick-only (`select`), no cost fields (D5); SKU→Item uniqueness enforced in the database. | Permission tests as each role; probe that cost fields are refused |
| 3a | Picture entry in one step (added 11 Nov under D9's default): the Editor adds a picture to a product in one place and never handles a File record or its id. | Editor adds a primary image on the product in the browser; test as each role |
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

1. Nobody among the three roles can create an ERPNext Item, Brand or unit, and nothing on screen said who does. Two units the first product needed (Newton Meter, Volt) are not among ERPNext's 239 units. Intended under D1. → step 8 (masters as import files), D8; the field help now says whom to ask (step 3, done).
2. Editor on an empty site: New Product needs a family and none is offered, with no hint that a Manager creates it. → step 3, done (wording on the product form).
3. The Editor's home shows the ERPNext tile, and the Stock workspace and Item form open (cost exposure, already known). → step 3 (D5), done for cost; the tile itself remains (see Step 3 results).

Correction made on 11 Nov during step 3: findings 1 and 2 first said that staff met blank forms with no Save button. Those blank forms appeared only because the walk script opened "new record" addresses directly. Checked with real clicks as the Editor: the Family, Attribute, Category and Sales Surface lists have no Add button, and the family box offers no "create new". Staff do not reach the blank forms. The real gap was the missing hint, which is what step 3 fixed.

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

Order for the rest, changed by this list: 3 Access (done), then 3a Picture entry in one step (new, D9 default), 4 Variants (with listing names), 5 Identity, 6 Packs (with plan messages), 7 Approval (with the Manager's queue and the "Reopen" wording), 8 Pilot data and guide. Nothing else moves.

## Step 3 results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step3_access_2026-11-11/` (two probe results and screenshots).

- Item is pick-only for every PIM role (D5). The PIM rule on Item is `select` alone; a site that had granted read loses it on migrate (seen on the laptop pilot site, which held read from 0.8.2).
- Making Item pick-only was not enough, and this was found only by probing over real HTTP as each login. ERPNext gives every desk user `select`, `report`, `export` and `print` on Item without `read`. With that, all three pilot logins could still (a) open the Item print view and read cost and selling rate, because Frappe accepts `print` in place of `read`, and (b) filter, sort or count the Item list on `valuation_rate`, which is enough to work out a cost. First probe: 5 leaks per login.
- Fix: two deny-only hooks in `cetech_pim/permissions.py`, for a user with a PIM role and no Item-reading role only. Their Item lists, counts and searches are empty and nothing but `select` is allowed on an Item document. The SKU form's Item box uses the PIM's own lookup (code and name, no caller filter or sort). Second probe: 29 doors × 3 logins, 87 closed, 0 leaks, and the lookup still finds the Item. A user who also holds a stock role, and any user without a PIM role, is untouched (tested).
- Not closed, because it is not the PIM's to close: on a site with other apps, a desk user with no PIM role can still print an Item and filter the Item list by cost through ERPNext's own rule for every desk user. Open decision D11.
- One active SKU per Item is now enforced by the database (`PIM SKU.active_item_key`, unique). The backfill ran on the laptop pilot site against seven SKUs made under 0.8.2.
- Not done: hiding the ERPNext tile for PIM-only staff. The tile is ERPNext's and is shown to every desk user; behind it a PIM-only user finds an almost empty Stock page and refusals. Setting the user's default app did not change the landing page (tried, reverted). Options for step 9 are a module profile on each pilot user, or leaving it. Not a cost exposure any more.
- Known edge, left alone: if an Item is renamed in ERPNext, `active_item_key` keeps the old name until that SKU is next saved. The application check still stops a second SKU for the renamed Item. Only reusing the old code for a new Item would be wrongly refused.
- A Link-type attribute that points at Item would show an empty box for catalogue staff. None exists in the pilot data.

## Step 3a results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step3a_picture_2026-11-11/`.

- A saved product has a Pictures menu: Add main picture and Add another picture. One upload places the picture. Behind it `services/media.add_product_picture` creates the Media Asset and the Product Media placement in one transaction under the person's own permissions.
- Seen in the browser as the Editor on product `lpg_gas_hose_8mm`: one click and one upload, "Picture added", the "Primary Image is missing" problem went away, blocking problems went from 4 to 3. A second picture was added the same way. Once a main picture exists only Add another picture is offered. The Reviewer has no Pictures menu; the Manager has it.
- Only a JPG, PNG, WebP or GIF attached to that same product is accepted. The file stays private and keeps its owner, as before; the store plan still lists it as needing an export. Making product pictures public is not decided and was not changed.
- The old three-record route still exists and is still needed for documents, videos, web addresses and the other media roles (packaging, in use, technical, and so on).
- Not done: replacing or removing a main picture in one step (today: disable the placement on its Product Media record, then add the new one); showing the picture itself on the product page.

## Step 4 results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step4_variants_2026-11-11/`.

- Variant values are entered on each SKU in a table that offers only the family's variant dimensions. The label is written from them. Seen in the browser as the Editor on the paint: a row entered by hand, label "4 l / Cream".
- The same combination twice on one product is refused with the other item named (step 1 finding 6). A unique column backs it.
- The product is no longer asked for one Volume and one Colour (finding 5). A required variant dimension is asked of every enabled SKU.
- Listings have a title and a Variant column (finding 7). The first version, title only, was not enough: the list column cut the title off and the four paint rows still looked alike. Found on the screenshot, fixed with the Variant column.
- The paint's store plan is usable (finding 17): two selectors (Colour, Volume), four variations each with both choices, Finish as a specification, no blockers and no warnings. The Manager's plan review screen lists each variation.
- Units use ERPNext's symbol when set (D7 default). ERPNext's own symbol for Litre is a lowercase "l", so the paint reads "4 l". Changing that is an ERPNext master-data edit, not code.
- Select values now reach the store as their label ("Cream", "Vinyl matt"), not their code.
- Contract versions: publication 1.1, adapter 1.1. Every snapshot and plan made before is out of date and is prepared again; on the laptop the Manager did that for the four paint listings.
- On an upgrade, products that carry a required variant dimension turn Not Ready until each enabled SKU has its values. That is intended; one patch queues the re-check. On the laptop only the paint was affected and its values were entered.
- Not done: entering many SKUs at once (finding 8); a first-class way to remove the old product-level values (the Editor deletes the two rows by hand while the product is in Enrichment); restricting which units a measurement accepts (finding 10).
- The drill and its listing on the laptop are still "Product approval stale" from the step 2 screen check. Left as they are.

## Step 5 results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step5_codes_2026-11-11/`.

- Every SKU has a permanent PIM code, `CT-000001` and up, in `PIM SKU.sku_code`. Given at the first save, read-only, unique in the database, never changed, never given again after a disable or delete. Code: `services/sku_codes.py`.
- The store SKU is the PIM code. The snapshot carries it (`identity.store_sku`); the plan reads it. The ERPNext Item code stays in the snapshot under `erp_reference` and is no longer what the shop is told. Contract versions stay 1.1 because 0.9.0 is not released; snapshots are judged by their content, so every earlier one is out of date and is prepared again.
- Seen in the browser. Manager: prepared the four paint listings again, captured a plan, and the plan review screen lists each variation with its code (CT-000002 to CT-000005) and no Item code. Editor: the SKU list has a PIM Code column and filter; a new SKU (20 l / Grey) was saved and came back as CT-000010; an attempt to set the code to CT-999999 around the form left CT-000010; typing CT-000003 in the SKU box of an offer finds the right item. Reviewer: sees the code, cannot edit.
- On the laptop the nine existing SKUs received CT-000001 to CT-000009 in the order they were created.
- Two saves at the same instant. MariaDB 11.8 has `innodb_snapshot_isolation` on. A save that had to wait for another is refused with error 1020; Frappe shows "Another transaction is blocking this one. Please try again in a few seconds." This is Frappe's own behaviour for any numbered document on this database, and it happens at Frappe's document number, before our counter. It was found because the first version of the test expected every save to succeed at once. What the tests now prove: saved from eight connections at once, with Save pressed again when told to, every SKU ends with a different code, none is lost, and there are no holes. For the pilot this means two Editors saving a new SKU in the same second may see that message once; nothing is lost and no code is shared.
- Frappe's document name (`PIM-SKU-00001`) is not the permanent code. Frappe gives a document name again after the newest document is deleted. The CT code is never given again.
- A piece and a box of one item in the same variable product still block each other, now with the words "Two variations would use the same store SKU". That is step 6.
- Laptop data after the walk: the paint has a seventh SKU (CT-000010, 20 l / Grey) and its approval is out of date again because an item was added. Plan `PIM-WPLAN-00005` was captured before that.
- GitHub check. The run on the step 4 push (started 15:48 UTC) was stuck at the package download again when read at 16:21, like the three runs before it on the step 3a pushes (from 13:54 UTC). Looked into it instead of running it again: the runner image and the recipe are the same as in the last run that passed (12:58 UTC); the runner cannot look up Ubuntu's three package server names while it reaches packages.microsoft.com; the same names answer from the laptop; GitHub reports no incident. So the fault is in name lookup on GitHub's runners, not in this repository. The recipe now checks the lookup first, prints the runner's resolver settings, and switches the job to public resolvers when its own does not answer. This is untested until it is pushed. If it still fails, the printed settings say why, and the next option is to stop using Ubuntu's servers in the job (the database image already contains the client program).

## Step 6 results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step6_packs_2026-11-11/`.

- Every offer has its own Store SKU, written by the PIM. One unit of an item: the item's code (CT-000007). A pack: the code, a short pack unit and the quantity (CT-000007-CTN1000). Rule in `services/sku_codes.py` (`store_sku_for`, `PACK_UNITS`).
- New optional box Pack Unit on the offer, a fixed list of sixteen names with fixed short codes (Box BX, Carton CTN, Pack PK, Bag BG, Roll RL, Bundle BDL, Set ST, Pair PR, Dozen DZ, Case CS, Drum DR, Bucket BKT, Tin TN, Bottle BTL, Sachet SCH, Pallet PLT). No unit chosen reads PK.
- Fixed once approved (D2): when a listing of the offer is approved, the offer's SKU, quantity and pack unit can no longer change in a way that would change the Store SKU. The message says to create a new offer. The label can still change. This replaces the earlier behaviour, where a quantity change after approval only made the approval out of date; two older tests were adjusted for it (`test_review`, `test_publication`). The safety test is unchanged.
- Store plan: a piece, a half box and a box of one item are now three choices under "Pack size", smallest first, each with its own Store SKU and no blockers. This is the screws plan that could not be captured at all in the first walk (finding 18). It also works together with Colour or Volume, and for a family that has no variant dimension.
- Plan messages (finding 18): a refused capture now names the listings that are not prepared or out of date and says what to do. Two listings that would be the same choice, or the same Store SKU, are named.
- Seen in the browser. Manager: capture of the screws plan refused with the three listings named; prepared them; captured; the plan review screen lists "Pack size: 1 piece (CT-000007)", "Half box (100 pieces) (CT-000007-PK100)", "Box (200 pieces) (CT-000007-PK200)". Editor: the offer list shows the Store SKU; changing the approved box from 200 to 250, or choosing a pack unit for it, is refused in plain words; a new Carton (1,000 pieces) offer came back as CT-000007-CTN1000 and followed a quantity change while not approved; typing "CT-000007-" in a listing's offer box finds the packs. Reviewer: sees it, cannot edit.
- Laptop data: the two screw packs were approved before Pack Unit existed, so they are fixed as PK100 and PK200 although their labels say box. The practice site has no offers, so nothing is fixed there yet.
- Choices made under D2's default, for Frank to change if he wants (see D12): the list of pack names and their letters; PK when no unit is chosen; "Pack size" as the name of the choice (the live store calls its own "Quantity").
- Not done: no check stops two enabled offers of one item from being the same pack under two labels (allowed since 0.2); the store plan refuses them together. A listing does not show the Store SKU itself; the offer and the plan do.
- GitHub check. The run on the step 5 push passed in 8 minutes: 213 + 47 Python tests, JS tests, lint. Its log shows the workaround being used: the runner's own resolver (168.63.129.16) could not look up Ubuntu's servers, the public resolvers could, and the download went through. So the cause was name lookup on GitHub's runner, as found, and the recipe now copes with it.

## Step 7 results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step7_approval_2026-11-11/`.

- D3 is built: whoever sends a product or listing for review cannot also mark it reviewed or approve it. It goes by person, not by role. The submitter and the time are recorded on the record (`submitted_by`, `submitted_on`). Code: `services/review.py`; the switch is PIM Settings, "Submitter Cannot Review or Approve", on by default, changeable by a Manager only.
- The submitter is not shown the Mark Reviewed or Approve button on their own record, and the panel at the top says who has to act ("You sent this for review yourself, so another PIM Manager has to approve it."). A request sent around the menu is refused.
- With the three pilot logins as they are, one role each, nobody can ever be both submitter and reviewer, so staff will not meet the rule in the pilot. It matters as soon as one person is given two roles.
- Finding 12: the home page has two more counts, Products Waiting for Approval and Listings Waiting for Approval. Clicking one opens the list of exactly those records.
- Finding 13: an approved record now reads "This record is approved. Nothing more is needed here. Only if it has to be changed: Actions → Reopen sends it back to Enrichment, and it then needs review and approval again."
- Finding 15: a listing whose product needs approval again no longer shows the Local preparation button.
- Seen in the browser. For the rule, the Manager login was given the Editor role on the laptop site for the length of the check and lost it again afterwards (checked: the three logins are back to one role each). Manager reopened the drill and submitted it, the Reviewer reviewed it, and the Manager then had no Approve button, was told why, and was refused when the request was sent around the menu. The Manager switched the rule off in PIM Settings, approved, and switched it back on (checked: on). Editor and Reviewer can open PIM Settings and cannot change it. Then, with the logins as they are, the paint went Manager reopen, Editor submit, Reviewer review, Manager approve; the Manager's home showed "Products Waiting for Approval 1" in between and the card opened the list with the paint.
- The browser check found what the tests could not: the two new counts were missing from the home page of a site that already had the workspace, because Frappe reloads a workspace file only when its `modified` date is newer. Date moved, seen fixed, and a test now guards it. Without this the practice site would have missed the counts on upgrade.
- Laptop data now: drill and paint are approved and current again; the screws were already. Submitter recorded on drill (Manager login) and paint (Editor login).
- Not done: the reviewer and the approver may still be one person if they hold both roles (D3 bars the submitter only). No rule for who may reopen. Records sent for review before the upgrade have no recorded submitter and are not blocked.
- GitHub check on the step 6 push: passed, 221 + 58 Python tests, JS tests and lint.

## Step 8 results (11 Nov, laptop stack)

Evidence: `../Claude outputs/pilot_step8_rehearsal_2026-11-11/`. Import files and their read-me: `../pilot_data/import/`.

- Import files. `../pilot_data/pilot_masters_proposal.json` is the proposal (units to add, item groups, an Item code base per product, attributes, options, families, categories) for all 18 sample products. `dev/pilot/build_import_files.py` turns it and the product file into nine numbered CSV files; `dev/pilot/load_import_files.sh` loads them with Frappe's own Data Import. They put on a site: 5 units, 13 item groups, 12 brands, 60 Items, 3 attribute groups, 15 attributes, 13 options, 12 families, 18 categories. No price, cost or stock (checked: no Item Price, no Stock Ledger Entry, rates 0). Loading twice changes nothing. The five PIM setup records now accept Data Import; products, SKUs, offers and listings do not.
- Not in the files, on purpose: the external system, instance and sales surface (the Manager fills in three short forms), and every product. Also `optional_uom_symbols.csv` edits five of ERPNext's own unit records (Watt W, Inch in, Millimeter mm, Meter m, Kg kg); it was used in the rehearsal and is optional.
- Clean install. A new site `rehearsal.localhost` (second address http://localhost:8091) got ERPNext and the app from nothing; the review rule was on and the media rule seeded without anyone touching them.
- Rehearsal, as the three logins, on that fresh site after loading the files. Product 9 (TOTAL drill, one item), product 3 (high visibility overall, four items, size and reflector with gaps) and product 6 (bronze screws, one item sold as piece, half box and box). Each went from nothing to approved listings, a prepared snapshot and a captured plan. No login was stuck anywhere. Plans: drill simple with store SKU CT-000001 and "Torque: 66 Nm"; overall variable with Size and Reflector and four variations CT-000002 to CT-000005; screws variable with Pack size and CT-000006, CT-000006-BX100, CT-000006-BX200, specifications "Diameter: 4 mm, Length: 70 mm, Material: Bronze". No blockers, no warnings. Home counts moved as expected (Reviewer saw 3 and 8 ready for review; Manager saw 3 and 8 waiting for approval; all zero at the end). Pictures were the placeholder file; nothing was fetched from the store.
- Upgrade from 0.8.2 in one step. A site was created on the 0.8.2 code in a one-off container and given a small catalogue (approved product, two items, three offers, three approved and prepared listings, one product waiting for review, one in a family with a required variant dimension). `bench migrate` with the current code, then `dev/laptop/upgrade_check/verify_upgrade.py`: all sixteen checks passed (codes oldest first, store SKUs and their fixing, listing titles, approvals kept, old snapshots out of date, rule on, a record submitted before the upgrade can be reviewed, home counts present, Items pick-only, no stock or price written). The product with the variant dimension turned Not Ready once the queued re-check had run, as the changelog says.
- Staff guide: `docs/PILOT_STAFF_GUIDE.md`, about a thousand words: words used, what must be there first, the Editor's eight steps, the Reviewer, the Manager, a table of what can stop you and what to do.
- Version is 0.9.0 in `cetech_pim/__init__.py` and the changelog. The tag `v0.9.0` is not made yet; it goes with the push, on Frank's yes.
- Known and left: a Select's choices read in alphabetical order on a plan ("2XL | L | XL"), not in their sort order. "Manufacturer model is missing" stays as a warning on goods without one (finding 11). The form accepts any unit for a measurement (finding 10; the guide tells staff to check). Entering many SKUs at once is still one form each (finding 8).
- Staff still have to supply what the store pages did not say: pounds in a box of nails, yards in a bundle of hose, manufacturer model numbers, photos.
- Laptop stack now also holds `rehearsal.localhost` and `upgrade082.localhost`. The earlier `pilot.localhost` is unchanged by this step.
- GitHub check on the step 7 push: passed, 231 + 59 Python tests, JS tests and lint.

## Step 9 results (12 Nov, pim.cetechbpa.com)

How it was done, file by file: `dev/practice_site/README.md`. Day by day: the progress log entries of 12 Nov.

- The site. On 12 Nov Frank named `pim.cetechbpa.com` on server 49.12.212.170 as the site for the pilot. It was made with the same image and deployment as the old practice site, and real staff will work on it. The old address in rule 3, `erpnext.benuel.dedyn.io`, is another server; it was not touched and still runs 0.8.2. Rule 3 is applied to the new address as written: looking is fine, every change on Frank's go-ahead, and Deploy in Dokploy is pressed by Frank.
- State now: cetech_pim 0.9.0, the other eleven apps at the versions they had. Running image `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:be2ddcb9f298...` (tag `pim-0.9.0-on-0557b4dd`), private in the registry. Before: `...@sha256:0557b4dd79af...`.
- Backups, on the server in the site's `private/backups` and copied to the laptop outside the project (`CETECH-Private/pilot09/backups/pim.cetechbpa.com/`): `20261112_132221` before anything, `20261112_134603` right before the upgrade (it holds the three pilot logins). The first was restored into a throwaway copy twice, so it is known to restore.
- Upgrade: `bench migrate` took 47 seconds, exit 0. `check_after_upgrade.py`: all checks passed (0.9.0 recorded, thirteen patches, review rule on, eight home counts, Items pick-only for PIM roles, ERPNext's 16 stock entries, 5 invoices and 20 prices unchanged). The web server hands out the 0.9.0 screen files.
- Setup data loaded with `load_import_files.sh`: 60 Items, 12 brands, 13 item groups, 5 units, 3 attribute groups, 15 attributes, 13 options, 12 families, 18 categories. No price, no stock, no cost; the ten demo Items untouched. The optional unit symbols were not loaded (Frank has not said yes), so store text reads "4 Millimeter" there, not "4 mm".
- Logins: the three pilot logins exist, one role each, no email sent. One real person's login holds all four PIM roles; with the rule on, she cannot review or approve what she submits.
- Checked as the three logins without leaving a test product on the staff's site: the whole path (product, picture, text, SKU, two offers, two listings, submit, review, approve, prepare, plan) was run on a throwaway copy of the site made from the second backup, and passed: CT-000001, CT-000001-BX200, "Pack size" as the choice, no blockers. On the live site only read-only checks ran: what each login may create, read and change; all passed. No PIM product exists there; the first item staff enter will be CT-000001.
- Not done, on purpose: I did not sign in to the site's login page with a password, so no screen was looked at on the live site. The on-screen check is for Frank or staff with `docs/PILOT_STAFF_GUIDE.md`. The Manager still has to fill in the three short forms the files do not carry (external system, external instance, sales surface).
- Left on the server: `/root/cetech-pim-image-0.9.0/` (Dockerfile, the 0.9.0 code, the setup files, the check scripts), the laptop key `cetech-deploy` in root's trusted keys (Frank added it; remove the line to end this access), and the two backups. Nothing named `pimrehearse` is left.

## Plan after 0.9.0 (Frank, 12 Nov: "go ahead with all")

Frank was shown a list of what could come next and said to go ahead with all of it. The list is kept here with its state. Work is on branch `feat/0.10-after-pilot`, cut from the tip of `pilot/0.9`. Rules 1 to 10 stay as written; two items on the list would move rule 1 or rule 2 and wait for Frank's explicit word on that (D13, D14).

| # | Item | State |
|---|------|-------|
| 10 | Merge into `main` on both remotes | Done 12 Nov on Frank's "merge.. 0.10.0... proceed": `main` and `pilot/0.9` were moved forward to the 0.10.0 release commit on both remotes, no force. Pull requests 9 and 10 show as merged. Tag `v0.10.0` on both. |
| 11 | Store SKU on each listing | Done on the branch, tested, seen on screen |
| 12 | Choices on a store plan in a sensible order | Done on the branch (contracts 1.2), tested, seen on screen |
| 13 | "Has No Manufacturer Model" | Done on the branch, tested, seen on screen |
| 14 | Units limited per measurement | Done on the branch, tested, seen on screen; the setup proposal lists units for eight measurements |
| 15 | Notice for a mixed selection in a list | Done on the branch, tested, seen on screen |
| 16 | Enter many items of one product in one table, and list all its offers in one step | Done on the branch, tested, seen on screen |
| 17 | Build the suite image on GitHub | Written: `dev/image/Dockerfile` and the workflow `Suite image`, started by hand. The recipe was tried on the laptop's base image. The workflow itself has never run. Its file is on `main` since the 0.10.0 merge; the package still needs D17. The 0.10.0 image was built by hand on the server with the same recipe |
| 18 | Automatic backups of `pim.cetechbpa.com` | D15 decided 12 Nov. The script is written (`dev/practice_site/nightly_backup.sh`). Not installed: a safety check on the assistant's side stopped the install of a scheduled job on the server. Waits for Frank's explicit word, or he runs the three commands himself. The copy off the server waits for his storage |
| 19 | A login of their own for each member of staff | D16 decided: three different people. Waits for their names, email addresses and roles |
| 20 | Record the store's ids against PIM products | After staff have entered products |
| 21 | Send approved plans to a staging store; pictures for the store | D13 decided: staging only, after the pilot. Not started. Rule 2 stays as written until Frank names the staging store |
| 22 | The PIM creates ERPNext Items | D14 decided: wait for the pilot. Not built; rule 1 unchanged |
| 23 | Controlled bulk import of products; a second language; other channels | Later; order to be set after the pilot |

Read on `pim.cetechbpa.com` on 12 Nov for item 18 (reading only): the site makes no backup by itself. No backup job is scheduled, no cron on the server, nothing in Dokploy's volume backups, no S3 backup configured. An hourly Frappe job deletes old backups and keeps the newest three (`backup_limit` 3), so the two backups made by hand are safe only until a fourth is made. Copies of both are on the laptop. Read later the same day in the installed source (`frappe/utils/backups.py`, `delete_temp_backups`): every new backup also first deletes all backups older than 23 hours, unless the site config sets `keep_backups_for_hours`. So a backup made tomorrow removes today's from the server.

## Results on `feat/0.10-after-pilot` (12 Nov, laptop stack)

Evidence: `../Claude outputs/after_pilot_0.10_2026-11-12/` (the `b` files; two `a` files are from a first run that stopped on a fault in the check script).

- Seen in the browser on `pilot.localhost`. Manager: listed Litre as the unit for Volume; ticked four products in two stages and the notice named them. Editor: the unit box for Volume is offered Litre only (241 units for a measurement with no list); Volume in Kg was refused with "Volume is given in Litre. Kg is not one of these units..."; the gas hose was ticked Has No Manufacturer Model and its warning went away; the screws box listing shows Store SKU CT-000007-PK200 and the listing list can be filtered on it. Manager: paint plan prepared again under contract 1.2, choices read "Volume: 4 l | 10 l", smallest pre-selected.
- The updated setup files (`../pilot_data/import_0.10/`) loaded on `rehearsal.localhost` and gave eight measurements their units.
- Many items in one table (item 16), seen in the browser on `rehearsal.localhost` as the Editor (`d` files in the evidence folder): the Azar paint's nine items were entered in one table with "1 bucket" as the offer name. One line repeated another's volume and colour on purpose: eight were saved, that line stayed in the table with the reason, was corrected and saved. Result: CT-000007 to CT-000015, nine offers, then nine listings on the web store from one step, all in Draft. That is two dialogs in place of twenty-seven forms. The Reviewer has no Items menu.
- Found by a test, and kept as it is: a line with a required variant value left empty is saved, exactly as the SKU form saves it, and the product then reports it as incomplete.
- Small thing seen on the screenshot: a Select value filled in by the check script shows the option's code (`colour-cream`); when a person picks it from the box they see its label.
- Ran on the final code after items 16 and 17: 313 Python tests pass (250 + 63), 90 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged.
- Not on the practice site. 0.10 reaches it the way 0.9.0 did: image, Deploy by Frank, migrate, each on his go-ahead. After that the listings there must be prepared again (contract 1.2), and the 0.10 setup files can be loaded to give measurements their units.

## 0.10.0 release (12 Nov)

- Released: `main` on both remotes is at the 0.10.0 release commit, tag `v0.10.0`. The GitHub check passed on that commit (250 + 63 Python tests, 90 JS tests, lint).
- Image, on the server only, not in the registry: `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.10.0-on-0557b4dd` (id `c6f355b03f1c`). Built with `dev/image/Dockerfile` on the same base digest as 0.9.0 (`0557b4dd...`), from the tagged code. Checked in a container with no network: version 0.10.0 on record, and every file of the other eleven apps and of the Python environment has the same path and size as in the base. Build folder on the server: `/root/cetech-pim-image-0.10.0/`.
- Backup before anything: `20261112_151447`, on the server in the site's `private/backups` and copied to the laptop outside the project (`CETECH-Private/pilot09/backups/pim.cetechbpa.com/20261112_151447_before_0.10.0/`, same checksums, 1,267 tables). It is the third backup on the server. Frappe keeps three, so the next one made there removes the oldest (`20261112_132221`); the laptop has a copy of each.
- Rehearsal on a throwaway copy of the site, made from that backup (`dev/practice_site/rehearse_migrate_on_copy.sh`): `bench migrate` with the new image took 47 seconds, exit 0; the count of records was the same before and after; `check_after_migrate.py`: all checks passed (0.10.0 recorded, fourteen patches, review rule as set, eight home counts, Items pick-only, the other eleven apps at their versions). Nothing named `pimrehearse` is left.
- Upgrade of `pim.cetechbpa.com`, the same evening, on Frank's "I have deployed": all six app containers run the rehearsed image (id `c6f355b03f1c`). Backup `20261112_153138` right before, copied to the laptop (`..._just_before_migrate_to_0.10.0`, same checksums). `bench migrate` took 46 seconds, exit 0. Record counts the same before and after. `check_after_migrate.py`: all checks passed (0.10.0 recorded, fourteen patches, review rule as set, eight home counts, Items pick-only, the other eleven apps at their versions). The web server hands out the 0.10.0 screen files. Staff had entered no product, so nothing has to be prepared again.
- Not done on the live site: no screen was looked at (no sign-in there); the 0.10 setup files with the units are not loaded.
- For Frank, in Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment): `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.10.0-on-0557b4dd`, then Deploy. The stack takes the image that is already on the server; it does not download. To go back: the 0.9.0 value, `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:be2ddcb9f29804d19439bf9d1073fed7664b45061f6c86357dc8829ebd4166b0`, and restore the backup.
- Still open after the upgrade, on his word: the 0.10 setup files (`../pilot_data/import_0.10/`), which give eight measurements their units.
- Publishing the image to the registry is not needed for the Deploy. It protects against the image being cleaned off the server. It needs Frank's sign-in on the server with a token that may publish, as for 0.9.0, or D17.

## Plan after 0.10.0 (Frank, 12 Nov: "do all")

Frank was shown what could come next and said "do all", then asked that the work follow rule 11. Work is on branch `feat/0.11-after-pilot`, cut from `main`, one commit for each slice.

| # | Item | State |
|---|------|-------|
| 24 | Push the record commits; load the units for measurements on the practice site | Done 12 Nov. Eight measurements on `pim.cetechbpa.com` list their units (backup `20261112_154549` first, copy on the laptop). Only `06_pim_attribute.csv` was loaded; no unit symbol was changed |
| 25 | Pictures: show them on the product page, replace the main one, remove one, each in one step | Done on the branch, tested, seen on screen as Editor and Reviewer |
| 26 | One enabled offer for each pack of an item | Done on the branch, tested, seen on screen. One older test said the opposite and was changed with the rule |
| 27 | Hide the ERPNext tile for PIM-only staff | Cannot be done from the PIM: the tile is ERPNext's own entry, shown to every desk user (`erpnext.check_app_permission`). Done instead: a user whose only roles are PIM roles gets the PIM as Default App when the user is saved, so signing in lands on the PIM. Tested. Users that already exist get it the next time their user record is saved |
| 28 | Import products from a sheet | Done on the branch, tested, seen on screen as Editor (six sizes of boots from one sheet; a wrong product left out whole). One family per sheet, at most 150 lines, because one request does the whole sheet; a larger import in the background is a later slice |
| 29 | A second language for product text | Needed no code: already built and tested (text per language, a language per listing with no fallback, compulsory languages in PIM Settings). The staff guide now says how. Not translated: names of specifications, choices, units, offers (D20) |
| 30 | Delivery set-up (rule 11) | `docs/DELIVERY.md`; the workflow `Suite image` also runs on a version tag, on the base in `dev/image/BASE_IMAGE`, and ends with a notice while D17's click is missing; `dev/practice_site/upgrade_site.sh`. The workflow change cannot be tried before it is on `main` |
| 31 | Publish the 0.10.0 image to the registry | Done 12 Nov by the workflow `Suite image`, after Frank made D17's setting: `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.10.0-on-0557b4dd`, digest `sha256:153986d3b587a8b8352de12b3738ba1af71a531679f2a1036f49c6eed1259ca7`. It is a second build of the same tagged code on the same base, so its digest is not that of the copy the site runs (id `c6f355b03f1c`, built on the server). The site was not touched and keeps running its own copy |

| 32 | Import demo, part A: made-up lines in the import dialog | Done on branch `feat/0.12-examples`, tested, seen on screen as Editor. Saves nothing |
| 33 | Import demo, part B: example products that load and remove with one click (Frank chose "Example products too" after being shown what it costs) | Done on the branch, tested, seen on screen as Manager. Not on the practice site: needs 0.12.0 there and the four example Items loaded into ERPNext, each on Frank's word |

Evidence for 25, 26 and 28: `../Claude outputs/after_pilot_0.11_2026-11-12/` (`a` files: pictures and packs on `pilot.localhost`; `b` files: the import on `rehearsal.localhost`).

Ran on the final code of the branch: 343 (280 + 63) Python tests, 100 JS tests, Ruff clean, `test_safety_boundary.py` unchanged. No patch and no contract change: an upgrade from 0.10.0 needs `bench migrate` and nothing prepared again.

Known and left:
- The import reads Title and Short description for the main language only, and enters dates, links and several-choices values on the form afterwards (the dialog names them).
- A check reports "already linked to PIM SKU PIM-SKU-000NN" for an Item used twice in one sheet; that number is the one the first line would get.
- Laptop data: `pilot.localhost` gas hose has a replaced main picture and a removed second picture; `rehearsal.localhost` holds the imported boots (CT-000016 to CT-000021).

## Example products (branch `feat/0.12-examples`, 12 Nov)

Evidence: `../Claude outputs/after_pilot_0.12_2026-11-12/`.

- Frank asked for "a import demo functionality that can be clicked to show example data.. and can easily be removed when needed". He was shown two readings, an example sheet that saves nothing and example products in the PIM, with what the second costs, and chose both.
- Engineering choices made for it, told to him afterwards:
  - Example items get codes from their own range, CT-990001 and up, with their own counter (`CETECH-PIM-SKU-CODE-EXAMPLE`). This removes the cost he was warned about: real codes get no gap. D1's format is unchanged. Real codes would only meet the range after 990,000 real items.
  - Rule 1 holds: the PIM creates no Item. The four example Items come in once through Data Import from a file the dialog hands out, and stay when the examples are removed.
  - Every record the load creates is written down (`PIM Example Record`); the removal deletes exactly those plus PIM records built on an example product, item, offer, listing or media asset. It does not follow links from setup records, so a real product placed in the example family or category stops the removal and nothing is removed.
  - Manager only. The products are made through the import from a sheet, so they are made as staff's are.
- Seen in the browser on `rehearsal.localhost` as Manager: the dialog; one click loaded two draft products (items CT-990001 to CT-990004, offers with -PR1 and -BX12, a picture each); the highest real code stayed CT-000021; one click, after a question, removed everything. As Editor: no Example products entry; the import dialog shows two made-up lines and "Download a filled example".
- Ran on the final code: 350 (287 + 63) Python tests, 104 JS tests, Ruff clean, `test_safety_boundary.py` unchanged. One older code test patches the allocation with a function that takes no argument; the call was written so that test stays as it is.
- Seen and left: loading the example Items file with `bench data-import` wrote an error file naming row 2 with an empty message, yet all four Items were created. A console line "400 Bad Request" appeared once when the Manager signed in during the check; not traced.
- Laptop data: `rehearsal.localhost` holds the four example Items; the example products were removed again.

## 0.11.0 release (12 Nov)

- Released on Frank's "Yes, release 0.11.0": `main` on both remotes is at the release commit `10cfbf2`, tag `v0.11.0` on both. Pull request 11 shows as merged. The GitHub check passed on that commit; on the laptop the same commit ran 343 Python tests (280 + 63) and 100 JS tests, Ruff clean, `test_safety_boundary.py` unchanged.
- Image, built and published by GitHub when the tag arrived (workflow `Suite image`, run 43261694956, its first run from a tag, three minutes): `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.11.0-on-0557b4dd`, digest `sha256:394fc003c15513449750867d860d2782a7ddfb7f1f7fb0fbf8b2b09eff5e02c9`. Base as before, `0557b4dd...`, read from `dev/image/BASE_IMAGE`. This is the first release where nothing was built by hand.
- The image was downloaded onto the server with the sign-in Dokploy already has, and checked there in a container with no network: version 0.11.0 on record, and every file of the other eleven apps and of the Python environment has the same path and size as in the base (the same two checksums as for 0.9.0 and 0.10.0).
- Backup before anything: `20261112_164332`, on the server and copied to the laptop (`..._before_0.11.0`, same checksum).
- Rehearsal on a throwaway copy made from that backup, with the published image: `bench migrate` took 31 seconds, exit 0; record counts the same before and after; `check_after_migrate.py`: all checks passed. Nothing named `pimrehearse` is left. Also tried on the laptop site that holds the walk data (`pilot.localhost`): migrate exit 0, counts unchanged.
- Upgrade of `pim.cetechbpa.com`, the same night, on Frank's "Deployed, go on": done with `dev/practice_site/upgrade_site.sh`, its first use. All six app containers run the published image (id `6bda36629cf3`). Backup `20261112_165929` right before, copied to the laptop (`..._just_before_migrate_to_0.11.0`, same checksum). `bench migrate` took 28 seconds, exit 0. Record counts the same before and after. All checks passed. The site hands out the new screen file for the import. The script removed its temporary files from the container.
- Not done on the live site: no screen was looked at (no sign-in there). Staff had still entered no product.
- For Frank, in Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment): `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:394fc003c15513449750867d860d2782a7ddfb7f1f7fb0fbf8b2b09eff5e02c9`, then Deploy. To go back: `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.10.0-on-0557b4dd` (the copy on the server) and restore the backup.
- After his Deploy, on his word: `dev/practice_site/upgrade_site.sh 0.11.0 /root/cetech-pim-image-0.10.0/checks` (backup, migrate, counts, checks).
- Seen on the way: the server holds six backups from today although the limit is three; the hourly clean-up has not removed any yet. Left alone.

## 0.12.0 release (12 Nov)

- Released on Frank's "Yes, release 0.12.0": `main` on both remotes is at the release commit `317f695`, tag `v0.12.0` on both. Pull request 12 shows as merged. The GitHub check passed on that commit; on the laptop the same commit ran 350 Python tests (287 + 63) and 104 JS tests, Ruff clean, `test_safety_boundary.py` unchanged.
- Image, built and published by GitHub from the tag (run 43276254847): `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.12.0-on-0557b4dd`, digest `sha256:586f695d565ec151dfe631f67330fbc3819ae88f84f9cb0feef82a8e4cb3cdc8`. Downloaded onto the server with Dokploy's sign-in and checked there: 0.12.0 on record, the other eleven apps and the Python environment file-for-file as in the base.
- Backup before anything: `20261112_180621`, on the server and copied to the laptop (`..._before_0.12.0`, same checksum).
- Rehearsal on a throwaway copy made from that backup: `bench migrate` 48 seconds, exit 0; record counts the same before and after; all checks passed. Then, on the copy only, the example products: the four example Items came in through Data Import (70 to 74 Items), one call loaded two products, four items with codes CT-990001 to CT-990004, five offers and the example family (27 records written down), one call removed all 27, and everything was as before the load with the real code counter unchanged. So the examples work next to the other eleven apps. Nothing named `pimrehearse` is left.
- Upgrade of `pim.cetechbpa.com`, the same night, on Frank's "Deployed, go on": `upgrade_site.sh`. All six app containers run the published image (id `ff452b2af240`). Backup `20261112_182045` right before, copied to the laptop (`..._just_before_migrate_to_0.12.0`, same checksum). `bench migrate` 46 seconds, exit 0; record counts the same before and after; all checks passed. Read afterwards: the real code counter is 0 and the example counter 990000, as they should be on a site with no item yet; the site hands out the screen file with Example products.
- The four example Items were loaded into the site's ERPNext the same night, on Frank's "Yes, load them", with `dev/practice_site/load_example_items.sh`: backup `20261112_182733` first (copied to the laptop), then Data Import, insert only. Items went from 70 to 74; every other count stayed the same; the four Items have no price, no stock entry, rate 0, and are not stock items. Read as the pilot Manager on the server side: no example Item is missing, examples not loaded. The example products themselves were not loaded: that is the Manager's click on the screen. No screen was looked at on the live site.
- For Frank, in Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment): `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:586f695d565ec151dfe631f67330fbc3819ae88f84f9cb0feef82a8e4cb3cdc8`, then Deploy. To go back: `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:394fc003c15513449750867d860d2782a7ddfb7f1f7fb0fbf8b2b09eff5e02c9` (0.11.0) and restore the backup.
- After his Deploy, on his word: `dev/practice_site/upgrade_site.sh 0.12.0 /root/cetech-pim-image-0.12.0/checks`. Loading the four example Items into the site's ERPNext is a separate change and needs his word of its own; after it a Manager can load the example products from the screen.

## 0.12.1 release (12 Nov): wording

- Released on Frank's "Yes, release 0.12.1": `main` on both remotes is at the release commit `60fd120`, tag `v0.12.1` on both. Pull request 13 shows as merged. The GitHub check passed on that commit; on the laptop the same commit ran 350 Python tests (287 + 63) and 105 JS tests, Ruff clean, `test_safety_boundary.py` unchanged. Wording only; see rule 12 and the changelog.
- Image, built and published by GitHub from the tag (run 43287149567): `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.12.1-on-0557b4dd`, digest `sha256:3ac7d5e0995bbc3fb77b9bee17e12242604fb2e8e898ebdc060d48da2a33ae17`. The workflow's own check passed (other apps as in the base). Downloaded onto the server with Dokploy's sign-in.
- Backup before anything: `20261112_190926`, on the server and copied to the laptop (`..._before_0.12.1`, same checksum).
- That backup shows the example products are loaded on the site: someone used the button between 18:27 and 19:09. Two products, four items (CT-990001 to CT-990004), five offers, 27 records written down. No real product exists yet.
- Rehearsal on a throwaway copy made from that backup: `bench migrate` 32 seconds, exit 0; record counts the same before and after; all checks passed. Then on the copy: the examples as they are on the site were removed (27 records, everything back to the state without them), loaded again (codes CT-990005 to CT-990008, since example codes are not given twice either) and removed again; the real code counter did not move. `try_examples_on_copy.py` now handles a site that has the examples loaded; its first run stopped on exactly that.
- Upgrade of `pim.cetechbpa.com`, the same night, on Frank's "Deployed, go on": `upgrade_site.sh`. All six app containers run the published image (id `6222284a33fe`). Backup `20261112_191913` right before, copied to the laptop (`..._just_before_migrate_to_0.12.1`, same checksum). `bench migrate` 31 seconds, exit 0; record counts the same before and after, the loaded examples included (2 products, 4 items, 5 offers); all checks passed. The site hands out the screen file with the corrected sentences. No screen was looked at on the live site.
- For Frank, in Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment): `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:3ac7d5e0995bbc3fb77b9bee17e12242604fb2e8e898ebdc060d48da2a33ae17`, then Deploy. To go back: `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:586f695d565ec151dfe631f67330fbc3819ae88f84f9cb0feef82a8e4cb3cdc8` (0.12.0); no data change is involved.
- After his Deploy, on his word: `dev/practice_site/upgrade_site.sh 0.12.1 /root/cetech-pim-image-0.12.1/checks`.

## 0.12.2 release (13 Nov): wording of the older text and the staff guide

- Released on Frank's "Yes, release 0.12.2": `main` on both remotes is at the release commit `735ec00`, tag `v0.12.2` on both. Pull request 14 shows as merged. The GitHub check passed on that commit; on the laptop the same commit ran 350 Python tests (287 + 63) and 105 JS tests, Ruff clean, `test_safety_boundary.py` unchanged. Wording only; the changelog lists the kinds of change.
- Image, built and published by GitHub from the tag (run 43409891707): `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.12.2-on-0557b4dd`, digest `sha256:a070b32d8a4f042fd4d2743f08dd209ac6aafc6a6c11aeea2527a447daf929ff`. The workflow's own check passed (other apps as in the base). Downloaded onto the server with Dokploy's sign-in.
- Backup before anything: `20261113_103323`, on the server and copied to the laptop (`..._before_0.12.2`, same checksum). Overnight the site's hourly clean-up had kept the newest three of yesterday's backups, as its limit says; all thirteen backups made so far are on the laptop.
- Rehearsal on a throwaway copy made from that backup: `bench migrate` 39 seconds, exit 0; record counts the same before and after; all checks passed; the example products that are loaded on the site were removed on the copy, loaded again and removed again, all as expected. Nothing named `pimrehearse` is left.
- `pim.cetechbpa.com` itself still runs 0.12.1, with the example products still loaded. The only change made there for 0.12.2 so far is the backup.
- For Frank, in Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment): `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:a070b32d8a4f042fd4d2743f08dd209ac6aafc6a6c11aeea2527a447daf929ff`, then Deploy. To go back: `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:3ac7d5e0995bbc3fb77b9bee17e12242604fb2e8e898ebdc060d48da2a33ae17` (0.12.1); no data change is involved.
- After his Deploy, on his word: `dev/practice_site/upgrade_site.sh 0.12.2 /root/cetech-pim-image-0.12.1/checks`.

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

Put to Frank on 11 Nov. Each has a default that applies if he does not comment. Frank was shown D7, D8 and D9 twice and told step 3 would start on their defaults once CI passed. He chose to wait for CI, then asked for its result, and said nothing about the three decisions. They are therefore in force as defaults, not as explicit answers, and he can change any of them. Nothing built so far depends on D7 or D8; D9 only sets what comes next.

| ID | Question | Recommendation and default |
|----|----------|----------------------------|
| D7 | How a unit reads on the store | Use the short symbol from ERPNext's unit record when it is filled ("66 Nm", "18 V"), otherwise the unit's name ("66 Newton Meter"). Staff keep the symbols in ERPNext. Built at step 4. Default: as recommended. |
| D8 | Who adds Items, Brands and units for the pilot | None of the three pilot roles can, and that stays so. Whoever holds ERPNext rights loads them once from the import files of step 8, before staff start. Default: as recommended; no new rights for PIM roles. |
| D9 | Add step 3a, picture entry in one step | Yes: every product needs a picture and the Editor cannot find the route today. Default: add it after step 3. |
| D11 | ERPNext lets every desk user print an Item and filter the Item list by cost, without read access. The PIM now blocks this for catalogue staff only. Close it for everyone else on the site too? | Yes, before real cost data and non-stock users share a site: in ERPNext's Role Permission Manager, take `print`, `report` and `export` on Item away from the role "Desk User" (keeping `select`), and test that other apps' Item boxes still work. This is a site setting, not PIM code, and on the practice site it needs Frank's go-ahead. Sorting and filtering by cost would still be possible for those users; closing that as well means removing `select`, which other apps may rely on. Default: leave ERPNext's rule as it is for the pilot, since the practice site holds demo Items only. |
| D12 | Words in a pack's Store SKU, and the name of the pack choice on the store (step 6). Once real listings are approved the Store SKU letters are fixed for those offers. | Keep what is built: Box BX, Carton CTN, Pack PK and the rest of the list in "Step 6 results"; PK when no pack unit is chosen; the choice is called "Pack size". Say so before real products are approved if the store should use other words, for example "Quantity" as on the live store. Default: as built. |
| D13 | Sending to a store (item 21). This lifts rule 2, which says nothing is sent to any store. | **Decided 12 Nov** (Frank: "d13-17 use the best recommendations you have"): only to a staging copy of the store, never the live one, and only after the pilot has run. Until Frank names that staging store, rule 2 stays exactly as written and nothing is built that sends. Still needed from him then: where the staging store is; he creates its access keys and enters them himself. |
| D14 | The PIM creates ERPNext Items (item 22). This moves rule 1 and decision D1. | **Decided 12 Nov**, by the recommendation: wait for the pilot, as D1 says, then decide with what staff found. Not built. Rule 1 and the safety test are unchanged. |
| D15 | Where the nightly backup of `pim.cetechbpa.com` goes (item 18) | **Decided 12 Nov**, by the recommendation: a nightly `bench backup --with-files` at 01:30 UTC (the same hour in Ghana), fourteen kept on the server, and a copy to storage away from the server. For the storage the recommendation is a Hetzner Storage Box, reached with a key made on the server whose public half Frank adds to the box, so no password passes through the assistant. To keep fourteen, two settings on the site are needed: site config `keep_backups_for_hours` 360 and System Settings `backup_limit` 14. State: script written, nothing installed, no setting changed (see item 18). Until it runs, backups are made by hand before each change and copied to the laptop. |
| D16 | Staff logins (item 19) | **Decided 12 Nov**, by the recommendation: three different people for Editor, Reviewer and Manager, each with a login of their own, welcome email on so each sets a password nobody else sees. Cannot be done without their names, email addresses and roles from Frank. Until then: the three pilot logins. |
| D17 | Automatic image build (item 17) | **Decided 12 Nov**, by the recommendation: the workflow `Suite image` in `WB-DevWorld/cetech_pim` builds and publishes the image. It stays hand-started until it has run well once; starting it by a version tag comes after that. One click only Frank can make: on GitHub, package `cetech-frappe-suite-pim`, Package settings, Manage Actions access, add repository `cetech_pim` with the role Write. Frank made the setting on 12 Nov. The workflow then ran for the first time, started by hand for `v0.10.0`: all steps passed in three minutes (build, check that only the PIM changed, publish). From 0.11.0 on, the image that is rehearsed is the one the workflow published. |
| D18 | Continuous deployment to the practice site (rule 11 against rule 3) | **Decided 12 Nov** (Frank: "follow your recommendations for the decisions"): everything up to a rehearsed image is automatic or one command; Deploy and the word for each change stay with Frank while real staff work on the site. Look again once D17's click is made and a few releases have gone through cleanly. |
| D19 | Pushing without asking each time (rule 11 against the standing rule on pushes) | **Decided 12 Nov**, by the recommendation: the assistant pushes work branches to both remotes and opens their draft pull requests without asking, so each slice is checked on GitHub as it is made. Merging into `main`, tags and anything on the practice site stay on Frank's word. This replaces "push to both remotes only when I confirm" for work branches only. |
| D20 | Translating names of specifications, choices, units and offers | **Decided 12 Nov**, by the recommendation: after the pilot. Needed from Frank then: which languages, and who translates. Not built; product text per language works today. |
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
  - Then, on Frank's "Yes, open draft PR" (D10 settled): draft pull request 9 opened on `origin`, `pilot/0.9` into `main`, https://github.com/janelove-tech/cetech_pim/pull/9. It is not for merging before step 8. No pull request on `WB-DevWorld`: one CI run per push is enough. CI on `56a1998` then passed all three jobs (Lint and format, JS tests, Install and test: 160 + 36 tests), the first green run since 17 Oct.
- 2026-11-11 (Claude Code on the laptop, later): Step 3 done and committed locally on `pilot/0.9`; not pushed. Nothing changed on the practice site.
  - Item is pick-only for PIM roles. Probing the laptop site over HTTP as each pilot login showed that this alone left cost readable through the print view and workable-out by filtering or sorting the Item list, because of ERPNext's own rule for every desk user. Two deny-only hooks and a PIM lookup for the SKU's Item box closed it for catalogue staff: 29 doors × 3 logins, 87 closed, 0 leaks. Details and what is deliberately not closed are in "Step 3 results"; D11 is new.
  - One active SKU per Item is enforced by a unique column, with a backfill patch that ran against the seven 0.8.2-era SKUs on the laptop pilot site.
  - Wording now tells staff who creates families, brands, units and Items. Step 1 findings 1 and 2 were corrected: the blank forms came from the walk script, not from anything staff can click.
  - A mistake caught by the suite: removing Frappe's fetch from the SKU's three Item fields made `test_safety_boundary.py` fail, because a forged unit was then validated instead of replaced. Fixed in the SKU controller, which now copies the Item's values before Frappe checks links; the safety test is unchanged and passes.
  - Ran: 207 Python tests pass (171 + 36), 62 JS tests pass, Ruff clean; the cost probe; a browser check as Editor and Manager (Item form, list and print refused; SKU created through the new Item box; second SKU for the same Item refused with a plain message).
  - Could not run: CI for step 3 (not pushed); the hooks on a site with other apps installed (the laptop has ERPNext and the PIM only), so their effect next to HR, CRM or Helpdesk users is reasoned, not observed; anything on the practice site.
  - Left on the laptop: Item `TIDLI20668` on `pilot.localhost` carries marker values (valuation 777.77, standard rate 888.88) so the probe can be run again; two extra SKUs (`PIM-SKU-00008`, `-00009`) from the screen checks. Two earlier local commits of log lines also wait for the next push.
  - Next: Frank's yes to push step 3 to both remotes; his view on D11; then step 3a.
  - Frank said "Yes, push both" for step 3 the same day. This line went out in that push, together with the two earlier log commits, so both remotes and the laptop hold the same commits. CI runs on pull request 9 for the pushed head; read its result before starting step 3a.
- 2026-11-11 (Claude Code on the laptop, evening): Step 3a done and committed locally; not pushed. Nothing changed on the practice site.
  - CI on the step 3 push failed twice at the same place, before any test ran: GitHub's machine could not reach the Ubuntu package site to install the database client ("Temporary failure resolving"). Code style and JS tests passed both times. The laptop ran the same version green. Added three tries, half a minute apart, to that step of the CI recipe; whether that is enough is only known after the next push.
  - Step 3a built and checked: 213 Python tests pass (177 + 36), 70 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged, and the browser check as Editor, Reviewer and Manager described in "Step 3a results".
  - One older test (`test_ux_02a_navigation`) failed on my first version of the "missing picture" hint; I narrowed my change so the hint is given only to someone who may create both records, and left that test as it was.
  - Frank asked that every report say what was done, what is next and what is left, in plain English (rule 10).
  - Could not run: CI on step 3a (not pushed); anything on the practice site.
  - Next: Frank's yes to push; then step 4, variants.
  - Frank said "Yes, push both" for step 3a the same evening. This line went out in that push, so both remotes and the laptop hold the same commits. Read the CI result on pull request 9 before starting step 4; it is the first run with the retry in the package step.
- 2026-11-11 (Claude Code on the laptop, night): Step 4 done and committed locally on `pilot/0.9`; not pushed. Nothing changed on the practice site.
  - Built: see "Step 4 results". Files: `services/variants.py`, `PIM SKU.variant_values` and `variant_key`, completeness and guidance changes, `publication/contract.py` (1.1), `publication/woocommerce/transform.py` (1.1), plan review screen, `PIM Listing.listing_title` and `variant_label`, three patches (`backfill_listing_title`, `enqueue_variant_health_refresh`, plus the earlier ones).
  - The session hit the usage limit after the code and tests and before the browser check; it was resumed and the check was then done as Editor, Reviewer and Manager. The check found two things the tests had not: the listing list still could not tell the paint rows apart, and the SKU form's hint was not being drawn. Both fixed and seen fixed.
  - Ran on the final code: 239 Python tests pass (195 + 44), 77 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged.
  - Could not run: CI on step 4 (not pushed). CI on the step 3a push was stuck on GitHub's package download when last read.
  - Docker Desktop stopped by itself once during the session and was started again; the stack and its data were intact. Cause not known.
  - Next: Frank's yes to push; then step 5, identity (CT-000001).
  - Frank said "Yes, push both" for step 4 the same night. This line went out in that push, so both remotes and the laptop hold the same commits. CI on the step 3a push had failed a third time at the package download, after 37 minutes and before any test ran; read the result of this push before starting step 5, and if it fails there again, investigate instead of re-running.
- 2026-11-11 (Claude Code on the laptop, late night): Step 5 done and committed locally on `pilot/0.9`; not pushed. Nothing changed on the practice site.
  - Built: see "Step 5 results". Files: `services/sku_codes.py`, `PIM SKU.sku_code`, patch `backfill_sku_codes`, `publication/contract.py` (`identity`), `publication/woocommerce/transform.py` (store SKU), `tests/test_sku_codes.py`, walk script `dev/walk/steps/21_step5_codes.js`, CI package step.
  - Ran on the final code: 260 Python tests pass (213 + 47), 77 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged. Browser check as Manager, Editor and Reviewer on `pilot.localhost`.
  - The simultaneous-save tests commit to the test database and clean up after themselves. The first versions left quality findings behind for a deleted test product, which broke a later test; found in the full run, fixed, leftovers removed.
  - Could not run: the GitHub check on step 5 (not pushed); the changed CI package step (it only runs on GitHub).
  - Next: Frank's yes to push; read the check; then step 6, packs.
  - Frank said "Yes, push both" for step 5 the same night. This line went out in that push, so both remotes and the laptop hold the same commits. It is the first run of the changed CI package step: read its result before starting step 6. If it stops there again, the step now prints the runner's resolver settings; use them, and consider taking the database client from the MariaDB image instead of Ubuntu's servers.
- 2026-11-11 (Claude Code on the laptop, late night): Step 6 done and committed locally on `pilot/0.9`; not pushed. Nothing changed on the practice site.
  - Built: see "Step 6 results". Files: `services/sku_codes.py` (store SKU rule, pack units), `services/offers.py` (write and fix the Store SKU), `PIM Sellable Offer.pack_unit`, `store_sku`, `store_sku_locked`, `services/review.py` (fix on listing approval), patch `backfill_offer_store_sku`, `publication/contract.py`, `publication/woocommerce/transform.py` (Pack size, messages), `publication/woocommerce/plan_snapshots.py` (refusal says why), `tests/test_offer_store_sku.py`, walk script `dev/walk/steps/22_step6_packs.js`.
  - Ran on the final code: 279 Python tests pass (221 + 58), 77 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged. Browser check as Manager, Editor and Reviewer on `pilot.localhost`.
  - The GitHub check on the step 5 push passed, with the name-lookup workaround seen working in its log.
  - New owner decision put to Frank with its default: D12.
  - Could not run: the GitHub check on step 6 (not pushed).
  - Next: Frank's yes to push; then step 7, approval.
  - Frank said "Yes, push both" for step 6 the same night. This line went out in that push, so both remotes and the laptop hold the same commits. He has not commented on D12; its default stands. Read the check on this push before starting step 7.
- 2026-11-11 (Claude Code on the laptop, late night): Step 7 done and committed locally on `pilot/0.9`; not pushed. Nothing changed on the practice site.
  - Built: see "Step 7 results". Files: `services/review.py` (rule, setting, stamps), `services/workflows.py` (condition on two actions), `PIM Settings.different_person_approval`, `submitted_by` and `submitted_on` on product and listing, `services/form_guidance.py` and `catalogue_guidance.py`, `public/js/pim_form_guidance.js` (wording), `public/js/pim_listing_snapshot.js` (button), two Number Cards and the workspace, `tests/test_different_person.py`, walk scripts 23 and 24.
  - Ran on the final code: 290 Python tests pass (231 + 59), 79 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged. Browser check as Manager, Editor and Reviewer on `pilot.localhost`.
  - Laptop only: the Manager login held the Editor role during one walk and no longer does.
  - Could not run: the GitHub check on step 7 (not pushed).
  - Next: Frank's yes to push; then step 8, pilot data, rehearsal and the staff guide.
  - Frank said "Yes, push both" for step 7 the same night. This line went out in that push, so both remotes and the laptop hold the same commits. Read the check on this push before starting step 8.
- 2026-11-11 (Claude Code on the laptop, late night): Step 8 done and committed locally on `pilot/0.9`, version 0.9.0; not pushed, not tagged. Nothing changed on the practice site.
  - Built: see "Step 8 results". Files: `dev/pilot/` (builder, loader, read-me), `allow_import` on five setup DocTypes, `docs/PILOT_STAFF_GUIDE.md`, `dev/laptop/compose.yml` (second address), `dev/laptop/upgrade_check/`, walk script `dev/walk/steps/30_rehearsal.js`, version and changelog. Outside the repo: `../pilot_data/pilot_masters_proposal.json` and `../pilot_data/import/`.
  - Ran on the final code: 291 Python tests pass (231 + 60), 79 JS tests pass, Ruff clean, `test_safety_boundary.py` unchanged. Rehearsal in the browser as Manager, Editor and Reviewer on a fresh site. Upgrade check from 0.8.2: all checks passed.
  - Could not run: the GitHub check on step 8 (not pushed); anything on the practice site.
  - Next: Frank's yes to push and tag `v0.9.0`. Then step 9, which needs his go-ahead for each part and working access to the server (SSH as root was refused on day 1; no Dokploy address or token).
  - Frank said "Yes, push and tag" for step 8 the same night. This line went out in that push, and the tag `v0.9.0` (the first tag in this repository) points at the commit that carries it, on both remotes. The laptop work is complete. Read the check on this push at the start of the next session. Step 9 waits for access to the practice server and Frank's go-ahead for each part.
- 2026-11-12 (Claude Code on the laptop): Frank named a different server and address for step 9. Nothing was changed anywhere.
  - Frank's words: "the server being used is 49.12.212.170", reached with `ssh -i ~/.ssh/hetzner-FLAIROC root@49.12.212.170`, and "the new URL is pim.cetechbpa.com".
  - Checked by looking only: `pim.cetechbpa.com` points at 49.12.212.170 and answers; its public PIM files are the same size as 0.8.2 and carry nothing of 0.9.0. The address in rule 3, `erpnext.benuel.dedyn.io`, is another server (49.13.152.39) and still answers. Everything under "Verified on 11 Nov" about the practice site was read from that other server and is not yet known for the new one. The store `cetechbpa.com` answers from a different address than this server.
  - Access: the server takes a key or a password. Frank's key has a passphrase, so it cannot be used from here. Asked Frank to add the laptop key `cetech-deploy` (public half) to the server himself.
  - My reading, to be confirmed by Frank: rule 3 applies to `pim.cetechbpa.com` exactly as written (looking is fine, every change on his go-ahead), and rule 2 still means the store and the old ERPNext, not this new address.
  - Open questions for Frank: does the new address replace the old practice site; is it for trial or for real staff work; is there a backup of it.
  - Not pushed: this line is a local commit.
- 2026-11-12 (Claude Code on the laptop, later): access to the new server works; looked, changed nothing.
  - Frank added the laptop key `cetech-deploy` to the server himself. Sign-in as root to 49.12.212.170 works with it. He answered: the new site was made with the same image, settings and deployment as the old practice site; real staff will work on it for the pilot; there is no backup yet.
  - Read on the server (reading only): Ubuntu 24.04, 4 cores, 15 GB memory, 52 GB disk free. It also runs other people's things (three AccessLobby staging stacks, Dokploy itself, Traefik). Anything done there must leave those alone.
  - The CETECH stack is the Dokploy compose `cetecherpnext-erpfrontend-q1zikz` (project "Cetech-Erpnext-PIM"), started from `frappe-suite/docker-compose.yml` of the GitHub repository `WB-DevWorld/cetech-erp` (branch main). Services: db (MariaDB 11.8), two Redis, backend, frontend, websocket, two workers, scheduler. Volumes `..._suite-sites`, `..._suite-db-data`, `..._suite-redis-queue-data`. The image name comes from the Dokploy environment value `FRAPPE_SUITE_IMAGE`; running now: `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:0557b4dd...`, built 3 Nov. The stack had been up 35 minutes when read.
  - One site, `pim.cetechbpa.com`. Apps in the image and installed: frappe 16.52.0, erpnext 16.51.1, hrms, payments, lms, telephony, helpdesk, crm, insights, lending, raven, and cetech_pim 0.8.2 (inside the image, six of its patches run). So 0.9.0 needs a new image, as plan step 9 said.
  - Data: 10 demo Items (SKU001 to SKU010) in "Demo Item Group", 7 item groups, no brands, 239 units, two companies (one of them a demo), ERPNext demo figures (16 stock entries, 5 sales invoices, 20 item prices). No PIM record of any kind. Scheduler on. The backups folder is empty.
  - Logins: Administrator, three ERPNext demo users, and one real person who holds all four PIM roles. The three pilot logins do not exist there. With 0.9.0 one person holding every role cannot review or approve what she submits (D3), so the pilot needs different people for the three roles, or the switch off.
  - A slip to remember: one read was sent with table names in backticks inside nested quotes, and the server's shell tried to run the names as commands. They are not commands, so nothing ran. Since then queries go in as a file on standard input. Do it that way.
  - Next: Frank's go-ahead for the first change, a backup. Then propose the route for the 0.9.0 image.
  - Not pushed: local commit.
- 2026-11-12 (Claude Code on the laptop, afternoon): first two changes on `pim.cetechbpa.com`, both on Frank's go-ahead ("Yes make the backup", "create the various users you need.. you can reuse the same account details", "you can reuse the same products sheets").
  - Backup made with `bench backup --with-files` at 13:22 server time: database (1,267 tables, readable), public files, private files, site config. It sits in the site's `private/backups` folder on the server, and an identical copy (same checksum) is on the laptop outside the project, under `CETECH-Private/pilot09/backups/pim.cetechbpa.com/20261112_132221_before_0.9.0/` in the laptop user's home folder. It holds login data and the site's database password; it must never go into the project folder or the repository.
  - The three pilot logins were created on the site, one PIM role each, welcome email off, passwords set from the environment and checked on the server. No email was queued. The script was sent in for the run and removed afterwards; passwords went in on the input stream, not on a command line on the server. The backup above was taken before these three logins existed.
  - Not yet loaded: the setup files. They were rehearsed on 0.9.0 only, so they go in after the upgrade.
  - Read, for the upgrade route: the PIM sits in the image as a plain folder `apps/cetech_pim`, installed in editable mode, with its screen files linked from that folder. The other apps come from moving branches (`apps.json`), so rebuilding the whole image would also move them; a child image on the running one does not. Dokploy deploys with `docker compose -p cetecherpnext-erpfrontend-q1zikz --env-file frappe-suite/.env -f ./frappe-suite/docker-compose.yml up -d --build`, with no pull, and takes the image name from its Environment value `FRAPPE_SUITE_IMAGE`. Nothing in the stack runs `bench migrate` by itself. The GitHub accounts on the laptop cannot publish packages, so an image cannot be pushed to GHCR from here.
  - Proposed to Frank, waiting for his yes: build the 0.9.0 image on the server from the running image plus the `v0.9.0` code; he puts its name into `FRAPPE_SUITE_IMAGE` in Dokploy and presses Deploy; then migrate, check, load the setup files. The 0.9.0 image would exist only on that server until someone publishes it.
  - Signing in to the site's own login page with a password is not something I do on a real-staff address; checks as each login are done on the server side, and the on-screen check is for Frank or staff with the guide.
  - Not pushed: local commit.
- 2026-11-12 (Claude Code on the laptop, later afternoon): the 0.9.0 image is built on the server and the upgrade was rehearsed on a throwaway copy. Frank's go-ahead: "Yes build it". The live site was not changed and still runs 0.8.2.
  - Image: `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.9.0-on-0557b4dd` (id `f1ed1e8863ce`), on the server only. Built `FROM` the running image by digest; only `apps/cetech_pim` is replaced with the code of tag `v0.9.0` (without `CLAUDE.md`, `.github`, `dev/laptop`, `dev/walk`), and the package record is refreshed. Checked in a container with no network: module and package record say 0.9.0, and every file of the other eleven apps and of the Python environment has the same path and size as in the running image. The build folder is `/root/cetech-pim-image-0.9.0/` on the server (Dockerfile, the code, the setup files, the check script).
  - Rehearsal on the server, on its own network with a temporary MariaDB and Redis, all removed afterwards (checked: nothing named `pimrehearse` is left): an empty site, the backup of `pim.cetechbpa.com` restored into it, `bench migrate` with the new image (49 seconds, exit 0), then `check_after_upgrade.py`: all checks passed, among them 0.9.0 recorded, thirteen PIM patches, review rule on, eight home counts, Items pick-only for PIM roles, ERPNext's own figures unchanged, the other eleven apps at their versions. Then the nine setup files loaded with `load_import_files.sh`, twice: 60 Items, 12 brands, 13 item groups, 5 units, 15 attributes, 13 options, 12 families, 18 categories, no price, no stock, the ten demo Items untouched.
  - Frank asked whether the image will be in the GitHub registry. Not yet: it is only on the server, and the laptop's GitHub accounts cannot publish packages. Proposed: try a push from the server with the access it already has for pulling; if that access is read-only the push is refused and nothing changes.
  - Found while counting: the 0.9.0 changelog said the upgrade from 0.8.2 runs eleven patches. It is seven (thirteen in all). Corrected in a local commit; the tag `v0.9.0` keeps the old sentence.
  - Next, each on Frank's yes: publish the image; he sets `FRAPPE_SUITE_IMAGE` in Dokploy and presses Deploy; then a fresh backup, `bench migrate`, the checks, the setup files, a check as each login on the server side.
  - Not pushed: local commits.
- 2026-11-12 (Claude Code on the laptop, evening): tried to publish the 0.9.0 image, on Frank's "Yes, try to publish". Refused by the registry; nothing changed anywhere.
  - The package `ghcr.io/wb-devworld/cetech-frappe-suite-pim` is private. The server's own root user has no registry sign-in; the sign-in for `ghcr.io` lives inside the Dokploy container. A `docker push` run there answered "permission_denied: The token provided does not match expected scopes": that token can download and cannot publish.
  - To publish, someone has to sign the server in with a GitHub token that has `write:packages`. Frank can do that himself on the server with `docker login ghcr.io -u wbdevworld` and paste the token at the prompt; then the push is one command, and `docker logout ghcr.io` afterwards removes the token again.
  - Publishing is not needed for the switch. Dokploy deploys without a pull, the image is on the server, and the name stays the same once it is published. Until the switch the image is unused, so an image clean-up on the server could remove it; the build folder `/root/cetech-pim-image-0.9.0/` rebuilds it in a minute.
  - Text for Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment): `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.9.0-on-0557b4dd`. To go back: the old value, `ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:0557b4dd79af5ab74687262428addb9186d920c3a9b8a28ca21aa7e9a470897c`, and restore the backup.
  - Not pushed: local commits.
  - Later the same evening Frank said "try publishing again". Tried once more from the Dokploy container: the same refusal. Looked for what had changed (names and times only): no registry sign-in exists for any user on the server, and Dokploy's sign-in file is unchanged since 12:37. Docker on the laptop is signed in to `ghcr.io`, so the sign-in command may have been run on the laptop instead of the server. Gave Frank one command that runs the sign-in on the server from the laptop terminal. Fallback offered: publish from the laptop, which needs the 7 GB base image downloaded here and a rebuild.
- 2026-11-12 (Claude Code on the laptop, evening): the 0.9.0 image is published. Frank signed the server in himself ("Signed in, try again") and the push went through. The live site was not changed and still runs 0.8.2.
  - In the registry: `ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.9.0-on-0557b4dd`, digest `sha256:be2ddcb9f29804d19439bf9d1073fed7664b45061f6c86357dc8829ebd4166b0`. Three small layers were uploaded; the rest was already there. Its config id is `f1ed1e8863ce`, the same image that was checked and rehearsed.
  - Checked: Dokploy's own download-only sign-in can read it by tag and by digest; without a sign-in the registry answers 403, so the package is still private. The server's root user was signed out again (`docker logout ghcr.io`); no token is left there.
  - Text for Dokploy (project Cetech-Erpnext-PIM, service erp-frontend, Environment), pinned by digest like the value it replaces: `FRAPPE_SUITE_IMAGE=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:be2ddcb9f29804d19439bf9d1073fed7664b45061f6c86357dc8829ebd4166b0`. To go back: `...@sha256:0557b4dd79af5ab74687262428addb9186d920c3a9b8a28ca21aa7e9a470897c` and restore the backup.
  - Next: Frank sets that value and presses Deploy; then a fresh backup, `bench --site pim.cetechbpa.com migrate`, `check_after_upgrade.py`, the setup files, a check as each login on the server side.
  - Not pushed: local commits since the `v0.9.0` push (progress log, and the changelog's patch count).
- 2026-11-12 (Claude Code on the laptop, evening): `pim.cetechbpa.com` runs 0.9.0 with the setup data loaded. Frank's go-ahead for this part: "Deployed, go on" (he set the image in Dokploy and pressed Deploy himself), after "create the various users you need" and "you can reuse the same products sheets".
  - Done, in order: confirmed every container runs the published image; fresh backup with a copy to the laptop; `bench migrate` (47 seconds); checks; setup files loaded; the full three-login path on a throwaway copy; read-only checks on the live site; temporary files removed from the container. Details in "Step 9 results".
  - Scripts used are now in `dev/practice_site/`.
  - Could not do: an on-screen look at the live site (see "Step 9 results").
  - Open with Frank: the optional unit symbols; pushing these local commits to both remotes; D7, D11, D12.
  - Next: staff start the pilot with the guide. Bring back every place someone is stuck.
  - Frank said "Yes, push both" the same evening. This line went out in that push, so both remotes and the laptop hold the same commits, including the entries of 12 Nov above that say "not pushed". The tag `v0.9.0` stays where it was; these commits are records, scripts for the practice site and one corrected sentence in the changelog, with no change to the app's code.
- 2026-11-12 (Claude Code on the laptop, night): first batch after 0.9.0, on Frank's "go ahead with all". Committed locally on `feat/0.10-after-pilot`; not pushed. Nothing changed on the practice site (two reads only).
  - Done: items 11 to 15 of "Plan after 0.9.0". Files: `PIM Listing.store_sku` and patch `v0_10.backfill_listing_store_sku`; `publication/contract.py` and `woocommerce/transform.py` (order of choices, contracts 1.2); `PIM Product Model.no_manufacturer_model`; new child DocType `PIM Attribute Unit`, `PIM Attribute.allowed_units`, `services/attributes.py` (`allowed_units`, `unit_query`); screen scripts for the unit box and the list notice; `tests/test_after_pilot.py`; walk script `dev/walk/steps/31_after_pilot.js`; builder and proposal carry units.
  - Not done: the merge into `main` (stopped by a safety check, see item 10); items 16 and 17; everything that waits for D13 to D17.
  - The browser check found two faults in my own check script, not in the app: it looked for the notice in the old place on the page, and it called the unit lookup in a way no screen does. The lookup now also accepts that call.
  - Docker Desktop on the laptop had stopped by itself again and was started; the stack and its data were intact.
  - Two safety checks on the assistant's side stopped commands: the fast-forward of `main`, and a command that would have deleted two leftover screenshots. Neither was worked around.
  - Next: Frank's word on the merge and on D13 to D17; item 16; then 0.10 to the practice site on his go-ahead.
  - Frank said "Yes, push and go on". The branch `feat/0.10-after-pilot` went to both remotes with this line. No GitHub check runs on it yet: checks run on pull requests and on `main`, and this branch has no pull request. `main` is still at 0.8.2 on both remotes (item 10).
- 2026-11-12 (Claude Code on the laptop, late night): items 16 and 17 of "Plan after 0.9.0". Committed locally on `feat/0.10-after-pilot`; not pushed. Nothing changed on the practice site.
  - Built: `services/bulk_items.py` (items in one table, listings in one step), the Items menu in the product form's script, `tests/test_bulk_items.py`, walk script `dev/walk/steps/32_many_items.js`; `dev/image/Dockerfile` and `.github/workflows/suite-image.yml`; guide, README and changelog.
  - Ran: see "Results on `feat/0.10-after-pilot`". The image recipe was built once on the laptop's own base image and the test image removed.
  - Could not run: the GitHub workflow (see item 17); a GitHub check on this branch (no pull request).
  - Next: Frank's yes to push; his word on the merge and on D13 to D17; then version 0.10.0 and the practice site on his go-ahead.
  - Frank said "Yes, push both" for this second batch. This line went out in that push, so both remotes and the laptop hold the same commits on `feat/0.10-after-pilot`. Still open with Frank: the merge into `main` (item 10), a draft pull request for this branch so pushes are checked on GitHub, and D13 to D17.
  - Frank said "Yes, open draft PR". Draft pull request 10 is open on `origin`: `feat/0.10-after-pilot` into `pilot/0.9`, https://github.com/janelove-tech/cetech_pim/pull/10. It points at `pilot/0.9` so that it shows only the work after 0.9.0; point it at `main` once item 10 is done. Not for merging before Frank says so. None on `WB-DevWorld`: one check per push is enough. Local commit, not pushed.
- 2026-11-12 (Claude Code on the laptop, late night): Frank said "merge.. 0.10.0... proceed". Read as three things: merge into `main`, release 0.10.0, and take it to the practice site.
  - The GitHub check on pull request 10 had passed on the pushed work: 250 + 63 Python tests, 90 JS tests, lint.
  - Version set to 0.10.0 (`cetech_pim/__init__.py`, changelog with upgrade notes, staff guide). `dev/practice_site/check_after_migrate.py` added: checks for a migrate on a site in use, and a one-line count of records to take before and after. Ran on this code: 313 Python tests (250 + 63), 90 JS tests, Ruff clean, `test_safety_boundary.py` unchanged.
  - This line goes out with the release push. What followed is in the next entry.
- 2026-11-12 (Claude Code on the laptop, late night, continued): 0.10.0 is released and ready for the practice site. The site still runs 0.9.0.
  - Merge: the GitHub check on the release commit passed. `main` and `pilot/0.9` were moved forward to it on both remotes, no force, and the tag `v0.10.0` was pushed to both. Pull requests 9 and 10 show as merged. The account was switched back afterwards. This time the safety check that had stopped the merge did not stop it.
  - Practice site, under Frank's "proceed": one change, a backup (`20261112_151447`, copied to the laptop). Everything else was reading, or happened in a throwaway copy that was removed.
  - Image built on the server and the upgrade rehearsed on a copy: see "0.10.0 release".
  - New script: `dev/practice_site/rehearse_migrate_on_copy.sh`.
  - Not done: the image is not in the registry; the workflow `Suite image` was not started, because a second build under the same tag would not be the image that was rehearsed; the live site is not upgraded.
  - Next: Frank sets the image in Dokploy and presses Deploy, then says so. Open with him: D13 to D17, the unit symbols, D7, D11, D12.
  - This entry is a local commit on `main`, made after the release push. It goes out with the next confirmed push.
  - Frank said "Yes, push both". This line went out in that push, so `main` on both remotes and the laptop hold the same commits. The tag `v0.10.0` stays on the release commit; what came after it is records and one script, with no change to the app. The practice site still runs 0.9.0 and waits for his Deploy.
- 2026-11-12 (Claude Code on the laptop, late night, after the Deploy): `pim.cetechbpa.com` runs 0.10.0. Frank's words: "I have deployed ... d13-17 use the best recommendations you have".
  - Upgrade: checked that every app container runs the rehearsed image; backup `20261112_153138` with a copy on the laptop; `bench migrate` (46 seconds); record counts unchanged; all checks passed. Details in "0.10.0 release". Temporary files of mine were removed from the container.
  - D13 to D17 are recorded as decided by their recommendations (see the decision table). D13 and D14 change nothing now: rule 2 and rule 1 stay as written. D16 and D17 each wait for one thing only Frank can give (names; one click on GitHub).
  - D15, nightly backups: read the installed source first and found that every new backup deletes all backups older than 23 hours, so "fourteen kept" needs two settings on the site as well as a nightly job. Wrote `dev/practice_site/nightly_backup.sh`. The install (two settings, the script and a cron line on the server, one run by hand) was stopped by a safety check on the assistant's side, as an unapproved scheduled job on a server. Not worked around. Checked afterwards: nothing was installed and no setting was changed.
  - Because of that 23-hour rule, the next backup made on the server on another day removes today's four from the server. Each has a copy on the laptop (`CETECH-Private/pilot09/backups/pim.cetechbpa.com/`).
  - The GitHub check on `main` after the records push passed.
  - Not done: nightly backups; the copy off the server; staff logins; the units for measurements on the site; publishing the 0.10.0 image; an on-screen look at the live site.
  - Next: staff try 0.10.0 with the guide. From Frank: his word on installing the nightly backup, the storage, the staff names, the click for D17, and whether to load the units.
  - Local commit on `main`, not pushed.
  - Asked whether to install the nightly backup on the server, Frank answered "Not now". Nothing is installed and no setting is changed. Until he says otherwise: backups by hand before each change, each copied to the laptop. Do not raise it again unless he does, or before the next change to the site. Local commit, not pushed.
- 2026-11-12 (Claude Code on the laptop, night): asked what could be done next, Frank was shown a list (rough spots from the walks; controlled bulk import; a second language; and three small things: push the record commits, load the units on the practice site, publish the 0.10.0 image) and said "do all". This line and the two record commits before it went out in the push that followed.
- 2026-11-12 (Claude Code on the laptop, night, after "do all"): items 24 to 30 of "Plan after 0.10.0". Committed locally on `feat/0.11-after-pilot`; not pushed. One change on the practice site: the units file, after a backup.
  - While the work was under way Frank sent five principles (continuous development, integration, delivery, testing, deployment) and asked that the project be set up so that whatever is done can be used if it pauses. Recorded as rule 11; the work was cut into slices with one commit each; `docs/DELIVERY.md` written. Where the principles meet his standing rules, the rules hold and the question is put to him as D18 and D19.
  - Practice site: backup `20261112_154549`, then `06_pim_attribute.csv` from the 0.10 setup files through Data Import. Before: 15 attributes, no unit rows. After: 15 attributes, 13 unit rows on eight measurements, 70 Items and 244 units unchanged. The backup was copied to the laptop.
  - Built: see the table. Files: `services/media.py` (replace, remove, list pictures), `services/offers.py` (`_reject_same_pack`), `permissions.py` and `hooks.py` (Default App for PIM-only users), `services/product_import.py`, `public/js/pim_product_import.js`, the product page and list scripts, `tests/test_polish_011.py`, `tests/test_product_import.py`, two JS test files, walk scripts 33 and 34, `docs/DELIVERY.md`, `dev/image/BASE_IMAGE`, `.github/workflows/suite-image.yml`, `dev/practice_site/upgrade_site.sh`, changelog, staff guide.
  - Looked at first, in the installed source: how the apps screen decides which tiles to show, and what a new backup deletes.
  - Could not run: the GitHub check (not pushed); the changed image workflow (needs `main` and D17's click); `upgrade_site.sh` on the site (it is for the next upgrade; its steps are the ones done by hand for 0.10.0).
  - Next: Frank's yes to push; the check on GitHub; then merge, version 0.11.0, tag, image, rehearsal, his Deploy. From Frank: D15 storage and his word on the nightly backup, D16 names, D17 click, D18, D19, D20.
  - Frank said "Yes, push and open PR... follow your recommendations for the decisions" and asked where the GitHub click for D17 is. D18, D19 and D20 are recorded as decided; rule 5 now says what may be pushed without asking. This line went out with the push of `feat/0.11-after-pilot` to both remotes; the draft pull request into `main` was opened on `origin` right after.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Yes, turn on" (Auto-fix for pull request 11) and "also done d17".
  - Auto-fix is on for pull request 11: the app wakes the session on a failed check, a merge conflict or a review comment.
  - D17 tried at once: the workflow `Suite image` on `WB-DevWorld/cetech_pim`, started by hand for `v0.10.0` on base `0557b4dd`, run 43257863924. Every step passed, 16:22 to 16:25 UTC. Published digest `sha256:153986d3b587...` under the tag `pim-0.10.0-on-0557b4dd`. This is the version of the workflow that is on `main`; the version that also runs on a tag is on the 0.11 branch.
  - Not checked: that the server's download sign-in can read the new digest. Right after the run the server stopped accepting SSH from the laptop (port 22 times out, twice, about 16:30 UTC) while the site itself answers. Cause not known; many connections were made from the laptop today, so a block on the server's side is possible. Not retried further. Nothing on the server was being changed at the time.
  - Next: the check on pull request 11; Frank's word to merge and release 0.11.0. For the rehearsal and the upgrade the SSH access has to work again.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Yes, release 0.11.0". 0.11.0 is released and ready for the practice site, which still runs 0.10.0. Details in "0.11.0 release".
  - SSH from the laptop to the server did not work for about twenty minutes. The laptop had lost its connection and come back on a phone hotspot; from there the server's port 22 did not answer while other hosts' did. Back on the Wi-Fi it worked at once. So the server lets SSH in from the Wi-Fi's address and not from the hotspot's; why (an address list or a block) was not looked into. Nothing was changed on the server for it. A first reading of mine, that outgoing SSH was blocked everywhere, was wrong: the test had printed nothing for either host.
  - While SSH was out: version, suite, GitHub check, merge, tag and the image build went ahead, since none needs the server.
  - To wait for the check on the release commit and for the image build, one bounded `gh run watch` each was used.
  - Next: Frank sets the image in Dokploy and presses Deploy, then says so; then `upgrade_site.sh`.
  - This entry is a local commit on `main`, made after the release push.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Deployed, go on". `pim.cetechbpa.com` runs 0.11.0. See "0.11.0 release".
  - From the tag to the running site, the only steps done by a person were Frank's: setting the image in Dokploy, pressing Deploy, and giving the word. Everything else was one workflow and two scripts.
  - Open with Frank: pushing the two record commits on `main`; D15 storage and the nightly backup; D16 staff names.
  - Next: staff try 0.11.0 with the guide (pictures on the page, import from a sheet). Next slices when asked: import of more than 150 lines in the background; whatever the pilot brings back.
  - Local commit on `main`, not pushed.
  - Frank said "Yes, push both". This line went out in that push, so `main` on both remotes and the laptop hold the same commits. The tag `v0.11.0` stays on the release commit; what came after it is records only.
- 2026-11-12 (Claude Code on the laptop, night): the GitHub check on `main` after the records push passed. Frank asked for an import demo that can be removed; shown the two readings, he chose "Example products too". Built on `feat/0.12-examples`: see "Example products". Pushed to both remotes with a draft pull request, without asking, as D19 allows. Nothing changed on the practice site.
  - Next: the GitHub check; Frank's word to release 0.12.0 and, on the practice site, to load the four example Items and deploy.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Yes, release 0.12.0". Released and rehearsed; see "0.12.0 release". The practice site still runs 0.11.0.
  - `dev/practice_site/rehearse_migrate_on_copy.sh` can now also try the example products on the copy (`examples`), with `try_examples_on_copy.py`.
  - A first try at changing that script from a shell here-document failed on an escaped line and changed nothing; done from a script file instead.
  - Next: Frank's Deploy; then the upgrade; then, on his word, the example Items.
  - Local commit on `main`, made after the release push, not pushed.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Deployed, go on". `pim.cetechbpa.com` runs 0.12.0; see "0.12.0 release".
  - The same slip as on 12 Nov morning, once: a read was sent with a table name in backticks inside nested quotes. This time the laptop's own shell tried to run the name as a command; it is not one, so nothing ran, here or on the server. The other reads in that command worked. Queries go in as a file on standard input.
  - Open with Frank: loading the four example Items into the site's ERPNext; pushing the record commits on `main`; D15, D16.
  - Local commit on `main`, not pushed.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Yes, load them". The four example Items are in ERPNext on `pim.cetechbpa.com`; see "0.12.0 release". Data Import's closing line counts every record it has ever imported on the site ("170 out of 170"); the Item count, 70 to 74, is the real measure.
  - Open with Frank: pushing the record commits on `main`; D15, D16.
  - Next: a Manager tries Example products on the site; staff try 0.12.0 with the guide.
  - Local commit on `main`, not pushed.
  - Frank said "Yes, push both". This line went out in that push, so `main` on both remotes and the laptop hold the same commits. The tag `v0.12.0` stays on the release commit; what came after it is records and scripts for the practice site, with no change to the app.
- 2026-11-12 (Claude Code on the laptop, night): Frank sent two screenshots from `pim.cetechbpa.com`, signed in as the login that holds all PIM roles and many others: the Helpdesk app's home (`/helpdesk/home`), and the Helpdesk workspace of the desk (`/desk/helpdesk`) reached "when I try going to Frappe Desk as an admin", and asked what had been broken. Looked, reading only; nothing was changed.
  - Found: no user record has changed since 13:23, before the first upgrade; no login has a Default App and the site has none, so the landing rule added in 0.11 has not touched anyone. Computed on the server, a fresh sign-in for that login, and for Administrator, lands on `/apps`, the screen with all nine tiles including the PIM.
  - The link in the second screenshot is Helpdesk's own: its app menu has an entry "Desk" whose address is `/desk/helpdesk` (`helpdesk/desk/src/composables/useApps.ts`, dated 19 Oct). That file and Frappe's `apps.py` have the same checksum in the image the site ran before any upgrade and in the containers now. Every release also checked that the other eleven apps are file-for-file as in that image.
  - So this is how Helpdesk 1.31 and Frappe 16 behave on this site, not something an upgrade changed. In Frappe 16 the desk shows one app at a time; other apps are reached from the app name at the top of the sidebar or from `/apps`.
  - Not known: how the browser came to be on `/helpdesk/home`. No screen was looked at.
  - Local commit on `main`, not pushed.
  - Frank then sent a third screenshot: the button is the entry "Desk" in Helpdesk's own Apps menu, which confirms the finding. He was told to use "CETECH PIM" in the same menu, or `/apps`. He asked for the check on `main` (green on the last push) and said "push both"; this line went out in that push.
- 2026-11-12 (Claude Code on the laptop, night): Frank asked "have you crosschecked the grammar and language according to any of our preagreed rules?". The honest answer was no, not as a deliberate pass: text had been written in the style of rule 10 and of the app's older messages.
  - Looked for the agreed rules: rule 10 here (reports), and wording principles in the UX reference export of the source package. No style guide for the app's own text existed in the repository. They are now rule 12.
  - Listed the 154 pieces of on-screen text added since 0.9.0 and read each against them. Found and fixed, on branch `fix/0.12-wording`: wrong number agreement in five sentences ("1 items added", "1 were already there", "1 with problems were left out. Nothing of them was saved", "1 listings added", "(1 new, 1 items, 1 offers)"); about twenty messages that said what was wrong and not what to do; "In order" as a status; "the SKU" where the guide says item. Checked and left: field descriptions are present on the new fields; successes are shown only after the server answers; counts come from the server; spelling is consistent.
  - Not checked in this pass: text written before 0.9.0; the staff guide, changelog and README beyond a read of the parts added today; reports to Frank.
  - Ran: 350 Python tests (287 + 63), 105 JS tests, Ruff clean, `test_safety_boundary.py` unchanged. Tests that quoted the old sentences were changed with them. Pushed to both remotes with a draft pull request, as D19 allows. Not released, not on the practice site.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Yes, release 0.12.1". Released and rehearsed; see "0.12.1 release". The practice site still runs 0.12.0.
  - Next: Frank's Deploy; then the upgrade.
  - Local commit on `main`, made after the release push, not pushed.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "Deployed, go on". `pim.cetechbpa.com` runs 0.12.1; see "0.12.1 release". The example products are still loaded there, as he left them.
  - Open with Frank: pushing the record commits on `main`; whether to extend the wording check to text from before 0.9.0 and to the staff guide; D15, D16.
  - Local commit on `main`, not pushed.
  - Frank said "Yes, push both". This line went out in that push, so `main` on both remotes and the laptop hold the same commits. The tag `v0.12.1` stays on the release commit; what came after it is records and one practice-site script, with no change to the app.
- 2026-11-12 (Claude Code on the laptop, night): Frank said "I want the wording check extended to the older text and the guide." Done on branch `fix/0.12-wording-older`; pushed to both remotes with a draft pull request, as D19 allows. Not released, not on the practice site.
  - Listed all on-screen text in the app (973 pieces), took away what was checked the day's earlier pass, and read the remaining 654 sentences and 162 short labels against rule 12. 85 places changed; the changelog lists the kinds.
  - Staff guide read in full: "sales channel" in the word list against "sales surface" everywhere else; the Topology box; a line for "Your login may not ...". Three places changed.
  - Left on purpose, and why: descriptions of the record types themselves (shown to developers, not staff); the sentences about review state, approval and local preparation, which earlier acceptance reviews asked to be exact; "X is required." where X is the field's own label; "Localized" inside record names, which cannot be reworded without renaming records.
  - Found on the way: Frappe brings a changed line under a field to an existing site on `bench migrate` without a date change in the file (read back from the database on the laptop test site). Workspaces still need the date, as found on 11 Nov.
  - Ran: 350 Python tests (287 + 63), 105 JS tests, Ruff clean, `test_safety_boundary.py` unchanged. Four tests that quoted old sentences were changed with them. Not looked at in a browser.
- 2026-11-13 (Claude Code on the laptop): Frank said "Yes, release 0.12.2". Released and rehearsed; see "0.12.2 release". The practice site still runs 0.12.1.
  - Next: Frank's Deploy; then the upgrade.
  - Local commit on `main`, made after the release push, not pushed.

