# Changelog

## Unreleased

**Write-ups by AI, from evidence** (branch `feat/lane4-ai-writeups`, 28 November 2026). Not released.

Frank's rule (28 November 2026): evidence, then what was read from it, then a proposal, then a person's approval, then publication. AI is never the authority for a product fact; an unknown stays empty and is listed as a question. Upgrading: `bench migrate`, which adds eight record types and fills PIM AI Settings with its defaults, switched off. No patch, no contract change. An ERPNext Item is still written only in `services/items.py`, and `tests/test_safety_boundary.py` is unchanged. `tests/test_app.py` changed on Frank's permission: exactly one module, `services/ai/caller.py`, may make an outside call, and every other still may not.

- **PIM AI Settings**, a record of its own (PIM Settings was open on another branch): switched off until a PIM Manager switches it on; Anthropic or OpenAI; the model (suggested: the low-cost `claude-haiku-5-5` and `gpt-6-luna`, both US$0.10 in and US$0.50 out per million tokens on the providers' pages on 28 November); the key in a password field; the two prices; a spending limit per calendar month and a limit per run; the longest answer; the size of cleaned pictures. A System Manager or a PIM Manager changes it; it cannot be switched on without a key, prices and limits. **Spent This Month** is counted from the runs.
- **Evidence on a product** (PIM Product Evidence): the product's pictures and documents, the shop's present text, typed notes; each row can be left out of a run. Other code calls `cetech_pim.services.evidence.add_evidence(product, kind, *, text=None, file_url=None, source=None)`; the same evidence added twice is one row. A file must be one of the product's own; nothing is fetched from the web. Evidence a proposal names cannot be deleted.
- **The one outside call** (`services/ai/caller.py`, plain HTTP with `requests`, each provider's own structured output): only while switched on, and only with a permit that has checked both limits and held the most the call can cost on the run's log. Pictures go as image data, re-written as JPEG of at most 1568 pixels without their camera data; PDFs as documents. The request holds only the ticked evidence, a few words of context and what may be proposed; a test plants a cost, a price, a customer and an unticked note and finds none of them in either provider's request.
- **A proposal per product** (PIM AI Proposal): title, short and long description, search title and description, specifications of the family (a number with a unit the specification allows, one of its choices), the Google category when the PIM holds Google's categories (read at run time, so this works before and after lane 5; the provider chooses from a short list of candidates found by the product's words, and an accepted one becomes lane 5's proposal, which a person then confirms on the product), and the French title and descriptions. Each value names its evidence; a value naming none, or evidence not sent, is not offered and becomes a question, as does a value that does not fit its specification. The prompt is named and versioned in code (`product_write_up` `2026-11-28.1`).
- **For a specialist:** electrical ratings, chemicals, safety, certificates and approvals are marked by the provider and again by the PIM itself (by the specification's name and unit, and by what a text says, "18 V" included). An Editor cannot accept such a value; a PIM Manager accepts it with a note. An Editor may refuse it.
- **The screen:** the proposal shows each value, what the product holds now and the evidence, with Accept, Change and Refuse. An accepted value becomes ordinary draft content (the product's text in its language, a specification line) and goes through review and approval as any change does. The locks hold and are said on screen: no text while the product waits for review or approval, specifications only in Draft or Enrichment. A Reviewer reads proposals and cannot decide.
- **Many products at once:** **Actions > Write proposals** in the product list, up to 100, in the background on the long queue. Before each product the month and the run are counted; a run stops cleanly, and says so, before a limit would be passed.
- **A log of every run** (PIM AI Run): prompt name and version, provider, model, who started it and when, tokens in and out, cost, and the result of each product with the provider's reference. Written by the PIM only.
- **Cleaned copies of pictures** (PIM Picture Copy): made on the site with Pillow (trimmed, set on a white square, resized to 1200 pixels by default, at least 800), offered beside the original and used only when accepted; the original is kept. The background is not removed, and the screen says so. Marked Background Removed: no, Made by AI: no. Accepted only in Draft or Enrichment, as the media lock of 0.18.3 has it.
- Older tests changed with the rules: three JS tests read the product form's and list's scripts in `hooks.py` as one name each, and now accept a list (`test_pim_form_guidance`, `test_pim_product_quality`, `test_pim_product_import`); `tests/test_app.py` as said above.
- Taken from the reviews of 7 and 8 November as defaults Frank may overrule: no fixed word counts, no blog post, no logo on the main picture, Ghana English spelling, units in full where they matter for buying.
- **No money amount leaves the site, and English stays English** (found in the real trial of 30 November 2026, prompt `2026-11-30.1`). A note on the boots said "Size 42 is priced differently on the store (250 against 195)" and was sent to both providers: the request kept out structured cost and price fields but not amounts in free text. Now the module that builds the request takes every money amount out of every text it sends (a number with a currency word or sign such as GHS, GH₵, ₵, cedis, USD, $ or €, and, in a sentence about a price or a cost, every number that is not a measurement) and writes "[amount removed]" in its place; the run's line for the product says how many were taken out. Pictures and PDFs are sent as they are, so a price tag in a photo is not caught: such pictures are left unticked. OpenAI wrote its questions in French: the prompt now says every value except the three French fields, and every question, is in Ghana English. An English value that comes back in French is refused (not offered, asked about instead); a question in French is kept and marked as written in French. `make_trial_products.py` leaves out any sentence of the sample's notes that holds an amount.
- **For the real trial with each provider (30 November 2026)**, three scripts in `dev/ai_writeups/`, for a laptop or test site: `make_trial_products.py` makes pilot products with their items and evidence (the shop's text and the sample's notes as the pilot file holds them, never its prices; no picture fetched); `set_key_from_env.py` puts one provider's key into PIM AI Settings from the environment variable `CETECH_AI_KEY` of that one command, sets the suggested model, its prices, US$10 a month and US$2 a run, and switches write-ups on, printing only the key's length; `trial_run.py` starts a run for named products as an Editor login and prints, per product, the result, tokens, cost, values, values for a specialist and questions, with a summary (`--dry-run` answers with a stand-in and removes what it made). A certificate that cannot be checked (an antivirus or a proxy reading web traffic) now says so in plain words, is not tried again, and sends nothing; the check stays on.

On branch `feat/lane3-take-in-as-imported` (28 November 2026, lane 3: the shop's catalogue into the PIM). Upgrading: `bench migrate`, which adds three read-only fields to the product. No patch, no contract change. `tests/test_safety_boundary.py` is unchanged and passes.

- **Products taken in from a store carry a mark: Imported, not yet refined.** A store app that takes a store's products in as they are (the store app's Take in as imported) marks each product with the store and the time. The mark is read-only and can be filtered on in the product list (Imported). It becomes **Refined after import** when the product is first sent for review, and is not set back after that. It makes no new revision and cannot be typed or cleared from a form or a sheet (`services/imported.py`).
- **An imported item is linked to the ERPNext Item that already has its code.** `take_in_item` tries the store's codes for an item in order (its SKU, then its number at the store). The first that is exactly an ERPNext Item's code links the item to that Item, and nothing is written to the Item. A code that differs only in capitals or spaces is not taken for the Item, and an Item that is already another product's item is not linked twice: each is refused with a sentence that says which. Only where no Item has any of the codes does the PIM make the Item, through `services/items.py`, when PIM Settings allows it (D14).
- **An undo of an import removes an Item the PIM made, and never one it linked to.** `remove_imported_item` takes away the item; its ERPNext Item goes with it only when the PIM made it (`services/items.remove_item_made_by_pim`), and not while the Item has a price, a stock record or variants: ERPNext deletes an Item's prices and stock records with it without asking, so such an Item is left, with a sentence saying why.
- **The store's present text can be kept as evidence** for the AI write-ups, where this PIM has them (`services/evidence.add_evidence`, from the AI write-ups branch). It is looked for when it is needed, so this branch works with or without it.

- **The rebuild of the PIM site from production's backup is scripted** (`dev/rebuild/`, no change to the app): fetch the newest backup from storage (database and public files only), rehearse on a throwaway copy with everything that reaches outside switched off first, and carry the PIM's own records across a catch-up. `dev/rebuild/README.md` gives the order and how PIM work survives a catch-up. Rehearsed on the laptop and on the PIM server with the site's own backup on 28 November 2026: all checks passed, nothing sent.
- **Four messages say who does what, in staff words** (found by the checker on 28 November 2026). A second store id for the same store, kind of record and language is refused with what to do ("Change the store id it already has instead of adding a second one"), not with the form's words "external id" and "instance". The lock on a product's text and the lock on its pictures, documents and videos now say to ask the Reviewer or PIM Manager to send the product back with Actions > Request Changes, since an Editor has no such step. Prepare catalogue snapshots with nothing ticked reads "First tick the approved listings you want to prepare."

**Google categories and French**, on branch `feat/lane5-google-categories-french` (28 November 2026). Not released.

Upgrading: `bench migrate`, which adds two record types (PIM Google Category, PIM Name Translation), six fields on the product and one on the category, and loads Google's list of 5,595 categories (a few seconds, once). No patch. The publication contract is 1.4, so every catalogue snapshot made before is out of date and its listing is prepared again. Nothing here publishes or sends, the PIM calls nothing outside, an ERPNext Item is still written only in `services/items.py`, and `tests/test_safety_boundary.py` is unchanged.

- **Google's product categories are in the PIM.** Google's own list of 5,595 product categories, version 2021-09-21, in English and in French, as Google publishes it in two text files. They were fetched once and are kept in the app (`cetech_pim/data/google_product_taxonomy/`); the PIM calls nothing outside. The new record type PIM Google Category holds each one by Google's number, with its path and its last part in both languages, the category above it and its level. Catalogue staff can look the list up under Setup > Google Category and nobody can change it. The install and every migrate load it, and do nothing when the version and the count already match; a later version of Google's list would add what is new, correct what changed, and keep a category Google took out (with In Google's Current List unticked), so that a product that has it keeps it.
- **A Google category on each product, proposed and then confirmed by a person.** Under **Google Category** a product has its Google category, its status (Proposed or Confirmed), where the proposal came from (Category map, AI proposal, or Chosen by a person), who confirmed it and when; the status and the names are written by the PIM only. A proposal comes from the **category map**, a new box Google Category on each PIM Category: a new product, or one whose primary category changes, is given its category's Google category as a proposal, and when a Manager changes the map, the products that only the map spoke for follow it. The AI write-up proposes through `services.google_categories.propose(product, category_id, source)`; a proposal never replaces what a person confirmed and is no change of the product (no new revision, an approval holds). A PIM Editor or Manager confirms it with **Confirm Google category** on the product, or for up to 100 ticked products with **Actions > Confirm Google categories** in the product list (each on its own, the left-out ones named with the reason); choosing a category in the box on the form confirms it in that person's name. A Reviewer cannot confirm. Confirming, or changing a confirmed category, is a change of the product like its brand: it needs the product in Draft or Enrichment and moves its revision, so an approval goes out of date. The product list's menu has **Propose Google categories from the category map**, for every product that has none yet. **Catalogue Health** has two new columns, a filter Google Category (Not chosen, Proposed, Confirmed) and two counts above the rows: products without a Google category, and products whose Google category is proposed but not confirmed. An older test (`test_review`) reads the report's counts as well now.
- **The catalogue snapshot carries the confirmed Google category: publication contract 1.4.** The product part of the sealed copy has `google_product_category`, `{"id": 1167, "path": "Hardware > Tools", "path_fr": "Quincaillerie > Outils"}`, once a person has confirmed it, and `null` while there is none or it is only proposed; the store app's Google feed reads it there. Nothing was removed or renamed. Snapshots made under contracts 1.0 to 1.3 stay readable: they are read as having no Google category, and as out of date, so each listing is prepared again; `publication.contract.google_product_category(payload)` reads the key from a payload of any version. The README's section Publication contract now lists every version. Older tests that named 1.3 (`test_publication`, `test_variants`) name 1.4; three tests in the store app that name 1.3 must follow when the two branches meet.
- **French is a language of the PIM, beside Ghana English.** The install and every migrate make sure Frappe's language `fr` (Français) is there and switched on; where a site had it switched off, it is switched on once and that is remembered, so a System Manager who switches it off later on purpose is not overruled. English stays the only required language (PIM Settings is not changed). Product text in French is written under the product's Content, reviewed and approved with the product as English is, and reaches a listing in French and its catalogue snapshot; a French listing without French text still says what is missing. Tested from end to end as an Editor, a Reviewer and a Manager.
- **Names of specifications, choices, units and offers in another language (decision D20).** A new record type, PIM Name Translation, holds the name of one specification, choice, unit or offer in one language other than English, under **Setup > Name in Another Language** and from a button **Names in other languages** on those four records. A Manager writes the names of specifications, choices and units, as for their English names; an Editor or a Manager those of offers. `services.name_translations.translated_name(record_type, record_name, language)` gives the name in a language and falls back to English, and says when it did. The catalogue snapshot of a listing in French carries the French names where they exist (`attribute_name`, `option_label`, `display_label`, and a new `unit_name` beside `unit`), and a new part `names` lists the ones that fell back to English (contract 1.4, documented in the README). A new French name of an offer makes the approval of the offer's French listings out of date; the other names reach the next snapshot without a new approval, as their English names do. A record that is deleted takes its names with it. Older tests that pin the product form's scripts (`test_pim_form_guidance.js`, `test_pim_product_quality.js`, `test_pim_product_import.js`) accept the list of scripts now, and the envelope test in `test_publication` expects `names`.

## 0.19.0 — 2026-11-28

Released on Frank's standing go-ahead of 28 November 2026 (merging into `main` once GitHub's check is green, and version tags). Everything since 0.18.2 in one release: nine pieces from the pilot teams' results (merged into `main` on 25 November), the lock on pictures, documents and videos during review (pull request 34, built as 0.18.3) and the family's item group for Items the PIM makes (pull request 26).

Upgrading from 0.18.2: `bench migrate`. It adds three fields to the product and to the listing, a field to the product family, changes five labels, and runs one patch (`v0_18.family_item_groups`), which fills each family's item group once. No contract change, nothing prepared again. Nothing here publishes or sends; an ERPNext Item is still written only in `services/items.py`.

The first four below were built on branch `feat/after-pilot-followups`, the five after them on `feat/pending-items`.

Four things from the two pilot teams' results (23 to 25 November 2026) and from writing their testing kits, built on branch `feat/after-pilot-followups`. None was a fault that stopped anyone; each cost a team time or left a record half done. Not released. The media lock of `fix/0.18.3-media-lock` is a separate branch and is not in here; both branches write at the top of this file, and whichever is merged second joins the two parts by hand.

Upgrading from 0.18.2: `bench migrate`, which adds three fields to the product and to the listing. No patch, no contract change, nothing prepared again. Nothing here publishes or sends; an ERPNext Item is still written only in `services/items.py`, and `tests/test_safety_boundary.py` is unchanged.

- **Request Changes asks what has to change, and the record carries the answer.** The staff guide has said since 0.9 that a record goes back to the Editor "with the reason", but the step asked for none and there was nowhere to read one. On a product or a listing, **Actions > Request Changes** now opens a question, **What has to change**, before the record goes back. The panel at the top of the record then says who sent it back, when, and what they wrote ("Sent back for changes by Juan, 24-11-2026 15:27. What has to change: ..."), for everyone who opens it, until it is sent for review again. Closing the question without an answer leaves the record where it is. The same step taken from a list for several records asks nothing; the record then says who sent it back and that no reason was written. Three new read-only fields under Review record on both record types: Changes Asked For By, Changes Asked For On, What Has To Change. They are audit fields: a value sent from a form is replaced by the stored one. Reopen, on an approved record, is not a request for changes and asks nothing.
- **Sealed copies for several listings in one step.** A store plan needs the sealed copy (catalogue snapshot) of every listing in it, and each was prepared on its own page. Team 2 prepared one of the hammer's three and could not capture its plan; the paint's plan was refused until six had been prepared one by one. In the Listing list a PIM Manager now ticks the listings and chooses **Actions > Prepare catalogue snapshots**. Each is done on its own, with the same checks and the same log lines as the button on the listing; one that cannot be prepared is left out with its reason and does not stop the others. The answer counts what was prepared, what already had a sealed copy that is still current, and names what was left out. At most 100 listings in one step.
- **A product's page counts its listings that still wait.** Twice in team 2's test a Reviewer marked a product reviewed and left its listing in Ready for Review, so the listing could not be approved and no plan could be made, and nothing on the product said so. The panel at the top of a product now says "1 listing of this product is waiting for review." or "2 listings of this product are waiting for approval.", at every stage of the product, with a link that opens exactly those listings. Listings that are switched off, or still drafts, are not counted.
- **Fixed: a sheet changed the text of a reviewed or approved product.** With **Also change products that are already in the PIM** ticked, a sheet that changed a product's brand, model, category or specifications was refused once the product was reviewed or approved, as promised. A sheet that changed only its Title or Short description went through, because the text is a record of its own with no stage lock, and left an approved product with an approval that was out of date. The sheet now leaves such a product out with the same message, "Reopen this record to Enrichment before changing reviewed information." Found while the testing kit was written, on 23 November; no tester met it.
- **A product's text keeps still while the product waits for review or for approval.** The product's own fields lock once it is sent for review; its text is a record of its own and did not, so an Editor could change a title while the Reviewer was reading the product, or after it was marked reviewed, and the approval then covered words nobody had reviewed. It is the text's side of the gap team 2 found for pictures. While the product is in Ready for Review or Reviewed, a change to its text, a new text in another language and the deletion of a text are refused: "This product is at the stage Ready for Review, so its text cannot be changed now: someone is reading it for review or approval. It is sent back with Actions > Request Changes on the product, and its text can be changed again once it is in Enrichment." A save that changes none of the words is not refused. **After approval nothing changes:** a change to the text still goes through and makes the approval out of date, as it always has, so the product is reviewed again. Whether text should also be closed after approval, as `fix/0.18.3-media-lock` closes pictures, is left for Frank: seven older tests here and tests in the store app are built on today's behaviour.
- **The two approval messages say what to do.** "Product approval is missing or stale." and "Listing approval is missing or stale." said what was wrong and nothing more. They now read "The product is not approved, or it was changed after it was approved. Have the product reviewed and approved first." and "This listing is not approved, or it was changed after it was approved. Send it for review and have it approved first." They are shown when a catalogue snapshot is refused, on the listing's panel, and in the answer of **Prepare catalogue snapshots**.
- **One word, Language.** The box was labelled Locale on a listing, on product text, in the list of required languages, on a sealed copy and on a store id, while the dialog for listings and the staff guide say language. All five are labelled Language now, the Listing Readiness report's column too, and six messages that said "locale" say "language" and what to do ("This product already has text in the language en-GH. Open that text and change it there; a product has one text for each language."). The two boxes in PIM Settings keep their names, Primary Locale and Required Locales, because that record is open on another branch.
- The answer of **Prepare catalogue snapshots** says "catalogue snapshot", the words of the button, where it said "sealed copy".
- **Fixed: a category written in other capitals was read as a change.** With **Also change products that are already in the PIM** ticked, a product whose category has a code and a name that differ in nothing but capitals (code `paint`, name Paint) was reported as changed by every sheet, its own untouched download included: "Category: Paint (was Paint)". The category is now compared by its own code as the record has it. Found by looking at the sheet on screen on 25 November.
- Older tests changed with the rules: `test_catalogue_guidance` (the listing's Review record now ends with the three new fields; the reworded approval sentence) and `test_review_guidance_contract` (the panel's answer is built with two more read-outs). In `test_team1_fixes_0181` the class that needs Frappe 16.60 now skips itself before it writes anything: on an older Frappe its skip left test data behind and the next five tests could not start. On 16.60, which the site and GitHub's check run, nothing changes.

Found in team 2's pilot on 24 November 2026 (Wisdom, W1 step 20) and built on Frank's "Yes, build 0.18.3". The account: `../Claude outputs/pilot_team2_results_2026-11-25/00_READ_ME_FIRST.md`.

Upgrading from 0.18.2: `bench migrate` as usual. No patch, no record changed, nothing prepared again.

- **A product's pictures, documents and videos lock with its fields.** Once a product was sent for review its fields could not be changed, but the Pictures and the Documents and videos menus were still offered to the Editor and the server took the change, so a Reviewer or an approver could pass pictures nobody had looked at. Adding, replacing or removing a picture, document or video is now refused outside Draft and Enrichment, with what to do ("This product is at the stage Ready for Review, so its pictures, documents and videos cannot be changed now. They can be changed while the product is in Draft or Enrichment: while it waits for review or approval it is sent back with Actions > Request Changes, and once approved a PIM Manager reopens it with Actions > Reopen."), and the product page offers neither menu nor **Remove** then. The pictures and documents are still shown. Checked in one place, where the product is held for the change (`services/media.py`, `_hold_product`), so every one-step route is covered. A change made on a Product Media form, the older route, is not stopped by this, as before; after approval such a change still makes the approval out of date.

An Item the PIM makes goes in the ERPNext item group of its product's family. Asked for on 19 November 2026 ("can't the item be placed in the correct group by default?"); the site's item groups are already one for each family. Not released; it was written for 0.18.0, which was released on 23 November without it, as were 0.18.1 and 0.18.2 on 24 November.

Upgrading from 0.18.2: `bench migrate` and nothing else. One patch fills the new box on each family once (it keeps the name `v0_18.family_item_groups` it was written under); nothing is prepared again.

- **Each family has an ERPNext item group.** New box **ERPNext Item Group** on the product family. When the PIM makes the ERPNext Item for a new item, the Item goes in the group of the item's product's family. A group asked for by the caller comes first (the store app's `item_group`); PIM Settings' group is used only for a family that has none, and is now called **Item Group When the Family Has None** and is no longer required. If no group is found, saving is refused with what to do, and nothing is made.
- **Filled in on the upgrade.** Patch `v0_18.family_item_groups` gives each family with an empty box the item group of exactly its name, where that group has no groups under it. On the practice site that is all twelve families (Emulsion Paint, Screws, Safety Footwear and the rest). A family that already has a group, or whose name matches no such group, is left alone. A Manager can change any of them.
- **Only groups an Item can go in.** Both boxes offer only item groups with no groups under them, and a group with groups under it is refused with what to choose instead. ERPNext puts no Item in such a group.
- The SKU form says which group the new Item will go in, for the product chosen, or that the product's family has no group yet.

## 0.18.2 — 2026-11-24

Found on the practice site on 24 November 2026, looked into on Frank's word ("Yes, look into them") and put right on his "Yes, build the fix", and released on his "Yes, release 0.18.2". The account: `../Claude outputs/release_0.18.1_and_store_app_0.10.0_2026-11-24/06_not_a_valid_workflow_action.md`.

Upgrading from 0.18.1: `bench migrate` as usual. No patch, no record changed, nothing prepared again.

- **A step chosen from a list is not offered twice.** After Begin Enrichment, Submit for Review or another step chosen from the Actions menu of the product or listing list, Frappe did not load the list again: the rows still showed the old stage, stayed ticked, and the menu still offered the step just taken. Staff pressed it a second time, which Frappe refused and wrote to the Error Log as "Not a valid Workflow Action" (nine times on 24 November; nothing was lost). The PIM's lists now untick the rows and load the list again when such a step has ended, whether it worked or not (`pim_form_guidance.js`, `reloadAfterSteps`). Only Frappe's call for a step on a PIM record type is watched; other lists and other calls are left as they are.

## 0.18.1 — 2026-11-24

What team 1's pilot of 23 and 24 November 2026 found, put right on Frank's word ("Yes, build 0.18.1") and released on his "Yes, release 0.18.1". The account of every finding and its cause: `../Claude outputs/pilot_team1_results_2026-11-24/00_READ_ME_FIRST.md`.

Upgrading from 0.18.0: `bench migrate`. One small patch fills the new Store box of each sales surface (`v0_18.backfill_surface_store_name`). No contract change, nothing prepared again. Nothing here publishes or sends, and an ERPNext Item is still written in one place only, `services/items.py`; `tests/test_safety_boundary.py` is unchanged.

- **An approved listing or product is refused before Frappe offers "Delete All".** Since Frappe 16.60 (on the practice site since 19 November) the Delete button first asks which records are linked and offers "Delete All Documents"; the PIM's refusal (D27) came only when a record was actually deleted, so a Manager pressing Delete on an approved listing was shown a box offering to delete it with its store plan, sealed copy and log (J3). The PIM now gives its refusal at that first question, for the record itself and for an approved listing or product among the records that would be deleted with another (an offer, a family). Frappe's two routes are replaced through `override_whitelisted_methods` by `services/deleting.py`; everything else goes on to Frappe unchanged. A System Manager is not held back, as before.
- **One product of a name in a family.** A second product with the same name in the same family is refused, naming the first one ("There is already a product called High Visibility Safety Overall in the family Protective Workwear (PIM-PM-00003). Open that one and work on it, or give this product another name."). Capitals and spaces at the ends do not make a different name. Asked only when a product is made or its name or family changes, so two made before this rule can each still be saved while one is cleared away. The overall had been entered twice in the pilot, and its items were then refused on the second copy.
- **Items with no offer are said to have none, and get one in one step.** **Items > Add several items** with the offer name left empty saved the items without offers and said only "4 items added"; such items cannot be listed. It now says so and what to do. **Items > Add an offer to each item** (new) gives every enabled item of the product that has no offer for one unit such an offer, with the name given; items that have one are left as they are, so running it twice adds nothing. "Add listings for all offers" on a product without offers says the same, or, with no items at all, to add the items first.
- **"Not ready" says what is missing.** A product or listing refused at Submit for Review, Mark Reviewed or Approve because it is not ready now lists what is still needed ("Still needed: Primary Category is missing.") and where the list is. It said only "This product is not base-catalogue ready, so it cannot move forward in review."; in the pilot the overall was missing its category.
- **The panel at the top of a product says when it is not ready, and that it has warnings.** The lines of what is missing, and the warnings such as "Manufacturer model is missing.", are under Catalogue Health, low on the page; the panel at the top offered "Next step: Actions → Submit for Review" whether the product was ready or not, and team 1 did not see the manufacturer-model warning. The panel now adds, for a saved product that is not approved, "Not ready for review yet: 6 things are still needed. They are listed under Catalogue Health, lower on this page, with where to enter each." and "2 warnings are listed under Catalogue Health, lower on this page. They do not stop the product.", counted at the last save.
- **A specification line shows its value while it is typed.** The Value column of a specification line, and of a line under an item's Variant Values, was worked out on save and stayed empty until then. It is now filled on the screen as the value and unit are typed (`public/js/pim_value_row.js`); the PIM still writes it again on save.
- **The offer's name is called Offer Name.** The box was labelled Display Label; staff, the guide and the Add several items window call it the offer name.
- **A sales surface shows its store.** A new read-only **Store** box on the sales surface, copied from its store, is shown beside the sales surface wherever one is chosen, so Retail (on the online shop) and Retail (staging) are told apart. In the pilot the drill's listing was made on Retail where Retail (staging) was meant, and the staging shop's store profile then could not offer it.
- Older tests changed with the rules: `test_bulk_items` (a product with no items is told to add items first) and `js/test_pim_form_guidance.js` (two scripts for every page, not one).

## 0.18.0 — 2026-11-23

Released on Frank's word of 23 November 2026 ("Yes, release it"), so that staff can test the pilot. Since 0.13 a picture could not be added in one step to a product made on the form or from a sheet (see "Fixed" below, found on 20 November), and a product without a main picture cannot be sent for review. This release holds everything merged into `main` since 0.17.0, in the four rounds below.

Upgrading from 0.17.0: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again. A sheet of more than 150 lines needs the background worker for the `long` queue, which the suite image runs.

Five finishes to entering products, none of which changes what a product, a listing or a plan is. No patch, no contract change, nothing prepared again: `bench migrate` and nothing else. Nothing here publishes or sends. An ERPNext Item is still written in one place only, `services/items.py`, and `tests/test_safety_boundary.py` is unchanged.

- **Several items at once without picking an ERPNext Item.** 0.16.0 let a PIM Manager save one new SKU without an Item and have the PIM make it, and left out the two ways of entering many. In **Items > Add several items**, where PIM Settings has **The PIM Makes ERPNext Items** ticked, a PIM Manager can now leave ERPNext Item empty on a line and fill only what the item differs by; the PIM makes the Item for that line, with the stock unit from PIM Settings, which the dialog names. A line that is refused takes its Item and its PIM code back with it. For a PIM Editor, and with the box unticked, the table is as before: a line needs its Item.
- **A sheet of products without Item codes.** The same in **Import products from a sheet**: for a PIM Manager on such a site the ERPNext Item cell can stay empty. Two lines of one product that differ in nothing but how the item is sold (1 piece, Box of 10) are one item, so a sheet needs no code to tie them together; an item the product already has with those values is used as it is, so importing a sheet twice adds nothing. A check makes the Items and takes them back with everything else. A line that does not say which of several items it means is refused with what to fill in. The notes and the made-up lines the dialog hands out say what applies to the person who downloads them.
- **The sheet takes a date, a long text, a web address and several choices.** These four kinds of specification were left out of the sheet and entered on the form afterwards. A date is written year-month-day (an Excel date cell is read too); several choices go in one cell with a semicolon between them. A wrong value is refused with the column's name and what to write. A link to another record was still entered on the form on that day; it has its column since 20 November, below.
- **A manual, a datasheet or a certificate in one step.** A product has a **Documents** menu, **Add a document**: choose the kind, then the PDF, and the PIM makes the Media Asset and the placement, as it has done for pictures since 0.9. The kinds offered are the media kinds that take a document (datasheet, manual, safety data sheet, certificate, installation guide, flyer, and any a PIM Manager adds). The product's documents are listed under its pictures, each with **Remove**, which takes the document off the product and keeps the record and the file. Only a PDF attached to this same product is accepted; the file stays private and keeps its owner. A PIM Reviewer sees the list and cannot change it. The older three-record route stays for videos, web addresses and for one document placed on several products.
- **A missing document points at the Documents menu.** Where a family asks for a datasheet, a manual or another document and a product has none, the problem's link now reads "Use Documents, Add a document, at the top of this product" for someone who may add one, as the missing main picture has pointed at the Pictures menu since 0.9. Other kinds of media still open the Product Media form.
- **Plain words when a value is wrong.** Seventeen older messages on the product and item forms named an attribute by its record code and used the words of the data model: "Attribute pi_volume requires a Measurement value.", "Option colour-cream is disabled and cannot be assigned to a new product value.", "Attribute pi_page requires a valid http or https URL.". They now name the attribute and the choice as the form shows them and say what to do: "Volume needs both a number and a unit. Enter them, or remove its line.", "Cream is switched off as a choice for Colour, so it cannot be newly chosen. Pick another, or ask a PIM Manager to switch it on.", "Maker Page: example.com/oak is not a web address. Write it in full, starting with https://.". What is refused has not changed, only the words. The earlier wording passes (0.12.1, 0.12.2) had not reached these.
- In the **Add a document** dialog the kind starts empty, so none is taken without being chosen.
- One older test changed with the rule: `test_product_import` used a date as its example of a value the sheet leaves out; it now uses a link to another record.

Four more, 20 November, on the same terms (no patch, no contract change, `bench migrate` and nothing else; nothing here publishes, sends or writes an ERPNext Item):

- **Download a family's products as a sheet.** The Product Model list's menu has **Download products as a sheet** for everyone who may read products, a Reviewer too. Choose the family: the sheet has one line for each way an item is sold, with the same headings as the import sheet (`services/product_export.py`). A product without items has one line, and so has an item that is not offered yet. The product's name is on every line, so a sheet sorted in Excel still keeps its products whole; its other details are on its first line. Products, items and offers that are switched off are left out. The sheet can go back in: a product is found by its name, an item by its ERPNext Item, a pack by its quantity and pack unit, so a check of a downloaded sheet adds nothing, and lines added to it add only themselves. Nothing here reads a price. A sheet longer than an import takes (150 lines) says so.
- **The sheet takes a link to another record.** The last kind of specification that was left to the form. The cell holds the record's name as its own list shows it, or its title when exactly one record has that title; a name that is not there, or is there twice, is refused with the column's name and what to write. The sheet now leaves nothing out.
- **A document already in the PIM on one more product.** One manual often belongs to several products. **Documents > Use a document already in the PIM**: choose the kind, pick the document, and it is placed on this product as well. Nothing is uploaded again; both products show the same file. A placement that was removed from the product earlier is switched on again, not doubled. Until now this took a Product Media record made by hand.
- **Two messages name things as staff see them.** An ERPNext Item that is already used was reported with a record number ("already linked to active PIM SKU PIM-SKU-00012"); it now reads "ERPNext Item PI-4-CREAM is already item CT-000012 of the product Matt Paint. Use that item, or choose another ERPNext Item." In a sheet, one Item under two products is refused by line and product name ("... is on line 2 of this sheet too, under the product Matt Paint. An Item belongs to one product: correct one of the two lines."), where it used to give a number that only the check had handed out. In **Add several items**, a refused line without an Item is named by its place in the table as it stands once the saved lines have left it, not by the place it was sent from.
- In the import dialog, the line that explains ITEM-CODE-1 shows only where the made-up lines have an Item code. Where the PIM makes Items they have none.
- Older tests changed with the rules: `test_product_import` (the sheet now has a column for its link attribute and leaves nothing out), `test_bulk_items` (the reworded message), the JS test of the list menu (a Reviewer now has one entry, the download), and the JS test of the product page's Documents menu (it has two entries now).

Four more and two faults put right, later on 20 November, on the same terms (no patch, no contract change, `bench migrate` and nothing else; nothing here publishes or sends; an ERPNext Item is still written only in `services/items.py`, and `tests/test_safety_boundary.py` is unchanged). Both faults were found by looking at the new work on screen:

- **Sheets are Excel files.** The sheet for a family, its filled example and **Download products as a sheet** now give an Excel file (`.xlsx`) made by the server (`services/sheet_files.py`), where they gave a text file (CSV). Every cell is text, and so is every column for what staff type under it, so Excel leaves values as they are: 000123 stays 000123, a size written 10-12 does not become a date, and a text that begins with = is not run as a formula. The sheet for filling in has a second sheet, **How to fill it**, with the notes of the dialog. The import reads the sheet called Products, whichever sheet was open when the file was saved. A CSV file is still taken in, and so is an Excel file made elsewhere.
- **A long sheet is checked and imported in the background.** A sheet held 150 lines at most, because one request did all of it; a longer one had to be split by hand. A sheet may now have 2000 lines. Up to 150 it is done at once, as before. A longer one is handed to the server's background worker (`services/long_sheets.py`): the dialog says so, shows how many products are done, and shows the report when it is finished. The window can be closed meanwhile; the work goes on, and the report is shown the next time that person opens the import, with the **Import** button for that same sheet. One person has one long sheet going at a time. In the background each product is settled on its own, saved for good or left out whole, so the counter of the PIM codes is never held for minutes. If the work stops before the end, the page says so in plain words, and checking the sheet again adds only what is missing. A sheet with wrong headings is answered at once, however long it is.
- **A long report lists what needs attention.** With more than 20 products in a sheet, the report lists the products that were left out or have a remark, and says how many were ready (or saved) without one. A shorter report lists every product, as before.
- **Several pictures in one go.** **Pictures > Add more pictures** (it was **Add another picture**) lets several files be chosen at once. They are placed one after the other, and the page says how many were added ("3 pictures added") and reloads once. The main picture is still one file.
- **Fixed: a picture or a document on a product whose code the PIM gave.** Since 0.13 a new product gets its record code from the PIM (PIM-PM-00002). The picture's own code was built from that code as it stands, capitals and hyphens included, and was refused: "Asset Code must be small letters, digits and underscores, starting with a letter, such as hammer_primary." So **Add main picture**, **Add more pictures**, **Replace main picture** and **Add a document** did not work on any product made since 0.13; only products with a hand-typed code from before took them. The code is now written in the letters it may have (`pim_pm_00002_main`). The older tests all used hand-typed product codes, which is why none caught it; two new ones make a product the way the form does.
- **Fixed: pictures placed at the same moment.** Three placements on one product sent together collided on the server ("Deadlock Occurred"), and only one picture got on. The page now places them one after the other, and the server keeps the product to one such request at a time (`media._hold_product`), which also covers two people adding to the same product at the same moment.
- **The same-values message names the other item by its PIM code.** "PIM-SKU-00011 (CT-000016) of this product already has 4 L / Cream" began with a record number. It now reads "Item CT-000016 of this product already has 4 L / Cream. ...", with the ERPNext Item added where its code is another one.
- For whoever runs a site: a long sheet needs a background worker for the `long` queue, which the suite image runs. Where a long sheet stands is kept in the site's cache for six hours and is kept through a clearing of the cache (`persistent_cache_keys` in `hooks.py`).
- Older tests changed with the rules: `test_product_import` (the sheet's file names are no longer in `import_template`; the limit is 2000), `test_product_export` (the lines are read from `family_sheet`; `export_sheet` gives the file), `test_variants` (the reworded message), and the JS tests of the import dialog and of the picture buttons (Excel files from the server; **Add more pictures**; one placement at a time).

Four more, in the evening of 20 November, on the same terms (no patch, no contract change, `bench migrate` and nothing else; nothing here publishes or sends; an ERPNext Item is still written only in `services/items.py`, and `tests/test_safety_boundary.py` is unchanged):

- **A sheet changes products the PIM already has, when that is ticked.** Until now a sheet left a product it found as it was and only added items to it, so a wrong brand or a new title on fifty products was fifty forms. The import dialog has a box, **Also change products that are already in the PIM**, off unless ticked. With it, Brand, Manufacturer model, Category, Title, Short description and the product's specifications are taken from the sheet wherever their cell is filled (`services/product_changes.py`). An empty cell changes nothing, so a sheet never clears a value. A product's name is how it is found and is not changed, and neither are its items. The check lists every change with what the value was before ("Finish: Silk (was Matt)"), and the import says the same of what it changed. The usual way is: **Download products as a sheet**, correct cells in Excel, upload, tick, check, import; a download that was not touched changes nothing. The changes are saved through the product's own record under the person's own rights, so a product that has been reviewed or approved is refused with "Reopen this record to Enrichment before changing reviewed information." and the other products of the sheet are still changed. A long sheet carries the tick into the background.
- **A video on a product in one step.** A video took three records made by hand. **Documents and videos > Add a video** (the menu was **Documents**) asks for the video's web address, and the PIM makes the Media Asset and the placement. Nothing is uploaded and nothing is fetched: the PIM keeps the address. The video is listed with the product's documents, as a link, with **Remove**. The same address on another product uses the same record. An address that does not start with http:// or https:// is refused in plain words.
- **Pictures of another kind in one step.** The packaging, the product in use, a drawing with measurements, a technical picture and a colour swatch also took three records by hand. **Pictures > Add pictures of another kind** asks what the pictures show and then takes one file or several, as **Add more pictures** does. Under such a picture the page says what it shows. The kinds offered are the media kinds that take a picture and nothing else, so one a PIM Manager adds is offered too and one that is switched off is not. With this and the video, the Media Asset and Product Media forms are no longer needed for anything staff do every day; they stay for looking a record up.
- **A check no longer shows codes it gives back.** A check does the real work and takes it back, PIM codes included. Its report showed the code a made Item got during the check, which the import then need not give again. The report of a check now shows no code for a new product, a made Item or a new pack.
- In the import report, a product that is refused as a whole says why once; it used to add "not saved" for each of its lines.
- **A missing video or picture points at its one step.** Where a family asks for a video, another picture, or a picture of another kind, and a product has none, the problem's link now names the entry that adds it ("Use Documents and videos, Add a video, at the top of this product", "Use Pictures, Add pictures of another kind, ..."), for someone who may add one. It used to open an empty Product Media form. The link for a missing document names the menu as it now reads.
- Older tests changed with the rules: `test_product_import` (a check's report has no record code for a new product, and counts the products changed), `test_items_made_in_bulk` (a check shows no code for a made Item), `test_product_document` and the JS test of the documents (the menu and the section are **Documents and videos**; a missing video or picture of another kind is sent to its one step, where it was sent to the Product Media form).

## 0.17.0 — 2026-11-19

Frappe and the other apps move up. Frank's word of 19 November 2026 ("Now, after the checks"), after a trial on a copy of the site. Built on a new base made from nothing (`dev/full-base`), not on the October image. Released together with the store app's 0.4.1, which changes only its base.

Upgrading from 0.16.0: `bench migrate`, which this time also runs the other apps' own upgrade steps (Frappe's, ERPNext's, and those of CRM, Helpdesk, Learning and Insights, which move to new major releases). No PIM patch, no contract change, nothing prepared again. Rehearsed on a copy of the site: 96 seconds, record counts the same before and after, every check passed. Take a backup first: going back needs the old image and that backup, because the other apps' upgrade steps change their records.

| App | Before | Now |
| --- | --- | --- |
| Frappe | 16.52.0 | 16.60.2 |
| ERPNext | 16.53.0 | 16.60.0 |
| HR | 16.51.0 | 16.60.0 |
| CRM | 1.88.0 | 16.0.4 |
| Helpdesk | 1.31.0 | 16.1.0 |
| Learning | 2.66.0 | 16.2.0 |
| Insights | 3.15.0 | 3.50.1 |
| Lending | 16.6.2 | 16.8.1 |
| Raven | 3.1.0 | 3.2.0 |
| Payments, Telephony | as before | as before |

- **Why the others move with Frappe.** CRM, Learning and Insights build their screens with an interface library that ships inside Frappe. CRM 1.88.0 does not build on any Frappe after 16.52.0, so each such app moves to its release for Frappe 16.
- **A new base, built from nothing.** `dev/full-base`: Frappe and every app taken at a commit written down in `APPS`, built with Frappe's own build images (`TOOLS`), and compared with the base before it (`check.sh`: starts the same way, same start scripts, same layout, each app at its version). The workflow `Full base` builds, compares and publishes it. `dev/image/BASE_IMAGE` now names it. The PIM image recipe makes the PIM's screen-file link and `apps.txt` line when the base has none.
- **What staff may notice.** On a narrow screen Frappe shows a bar at the bottom (Home, Search, Notifications, Profile), and a list's Actions menu opens from the bottom. Everyone may have to sign in again once (Frappe now stores sign-in sessions differently).
- **MCP switched off (D30).** Frappe 16.53.0 and later switch on, for every site, a route at which an AI tool signed in as a user can read and change records as that user. The PIM's install and migrate switch it off once, the first time the setting exists, and remember that: a System Manager who switches it on later keeps it on. On a Frappe without the setting nothing happens.

## 0.16.0 — 2026-11-18

The PIM can make the ERPNext Item for a new item. Frank's decision of 18 November 2026, which moves D14 and rule 1 ("Yes, decide it now", after "i thought eventually PIM is meant to be able to create ERPNext Items"). It is off until a PIM Manager switches it on. With it off, nothing changes. Released together with the store app's 0.4.0.

Upgrading from 0.15.0: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again. Four new boxes on PIM Settings and one on PIM SKU; the switch starts unticked.

- **The PIM makes the ERPNext Item, when PIM Settings says so.** New section **ERPNext Items** in PIM Settings: **The PIM Makes ERPNext Items** (unticked), **Item Group for New Items**, **Stock Unit for New Items** (both needed once the box is ticked) and **New Items Are Stock Items** (ticked). With the box ticked, a PIM Manager can save a new SKU without choosing an ERPNext Item, and the PIM makes the Item in the same save: its Item code is the item's PIM code (`CT-000123`, D21), its name is the product's name and the item's variant label ("Azartex Paint 4 l / Cream"), with the item group and stock unit from PIM Settings (a stock unit chosen on the SKU comes first) and the product's brand when it has one. Nothing else is written in ERPNext: no Item Price, no valuation or standard rate, no opening stock, no Bin, no stock or ledger entry. The SKU shows **ERPNext Item Made by the PIM**, ticked by the PIM only. The Item and the SKU are one change: if the SKU is refused for any reason, the Item and the PIM code go back with it. A code that someone already used for an Item made by hand in ERPNext is stepped over, never taken over. An Item that already exists is never changed.
- **New Items Are Stock Items starts ticked on an upgraded site too.** Frappe gives a settings box with nothing stored as unticked, also to the form, so a first save of PIM Settings after the upgrade would have stored it unticked without anyone choosing that. Install and migrate now store it ticked where nothing is stored; a site that unticked it keeps that. Found by the store app's session on 18 November.
- **Who may.** Catalogue roles still cannot make Items in ERPNext's own screens (D8). The PIM makes the Item for a PIM Manager (and a System Manager). A PIM Editor who leaves the Item empty is told "Only a PIM Manager can have the PIM make the ERPNext Item. Pick an existing ERPNext Item, or ask a PIM Manager to add this item." and still picks Items as before. On the SKU form the ERPNext Item box says, for someone who may leave it empty, what will happen.
- **For the store app: `cetech_pim.services.items.create_sku_with_item`.** Takes a product in as new: one PIM SKU and its ERPNext Item, all or nothing. The `PIM Product Model` must exist first. Arguments: `product_model` (its name), `variant_values=None` (`{attribute: value}` for the family's variant dimensions: the option's name for a Select, `{"value": number, "uom": unit}` for a Measurement, the plain value otherwise; as `services.bulk_items.create_items`), `stock_uom=None` and `item_group=None` (PIM Settings' when left out), `variant_label=None` (only for a family with no variant dimensions), `enabled=1`. Runs under the signed-in person's own permissions: create on PIM SKU, and a role in `ITEM_MAKER_ROLES`. Returns `{"sku": "PIM-SKU-00042", "sku_code": "CT-000123", "erp_item": "CT-000123"}`. Raises `frappe.ValidationError` while PIM Settings has the box unticked, and `frappe.PermissionError` for a person who may not; on any refusal nothing is left behind. It is a Python call, not a web address. `services.items.may_make_items(user=None)` says beforehand whether the call will be allowed.
- **The safety test was changed on purpose.** `tests/test_safety_boundary.py` now allows exactly this Item and still fails on anything else: with the box unticked, no PIM operation creates or changes an Item; with it ticked, only the Item for a SKU saved without one is made, under the SKU's code, with every cost field empty, and no price, stock, ledger, item group, warehouse or unit record is written; and no code in the app other than `services/items.py` writes an Item, and no code at all writes a price, stock or ledger record. Shown failing on a deliberate break (a cost on the new Item, an Item Price, an Item written from another module), then passing.
- Not in this slice: **Items > Add several items** still needs an ERPNext Item on each line; the sheet import likewise. The PIM never changes an Item after making it, so a product renamed later keeps the Item's first name in ERPNext.

## 0.15.0 — 2026-11-18

Two of the owner's decisions of 18 November (D27, D28). Released together with the store app's 0.3.3, which offers WooCommerce as a kind of store. No change to what a product, a listing or a plan is. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.14.4: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again. Existing set-up records keep their codes.

- **An approved product or listing is retired, not deleted (D27).** Until now a PIM Manager could delete a product or a listing after it had been approved, and with it the record of who sent, reviewed and approved it. Once a product or listing has been approved, deleting it is now refused with what to do instead: Reopen it, then set a product's Lifecycle Status to Discontinued or Archived, or untick a listing's Enabled. A record reopened after approval is still covered. What was never approved can be deleted as before. **Remove example products** still takes example records away whatever their state, and a System Manager is not held back.
- **A product with open findings can be deleted.** Found while building the above: a product that was never approved but had a check finding open could not be deleted at all ("is linked with PIM Quality Issue"). Its findings are now removed with it, as a listing's already were.
- **The set-up forms ask for no typed code (D28).** A new External Instance (the store) and Sales Surface are given a plain code by the PIM, `PIM-STORE-00001` and `PIM-SURFACE-00001` and up, and the Manager types only their names. A code that is sent, as scripts and the tests do, is kept. On a new External System, System Code is a choice from the kinds of store the installed apps declare (hook `pim_store_systems`); the PIM declares none, the store app declares WooCommerce, and choosing it fills in System Name if it is empty. A saved record keeps its code. Rename stays off these forms, as before.
- Staff guide: the three set-up forms and how to take an approved product or listing out of use.

## 0.14.4 — 2026-11-18

One fix, found on 18 November. Released together with the store app's 0.3.2, which changes only its base. No change to what a product, a listing or a plan is. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.14.3: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again. The migrate clears the site's cache, which is what puts the three guards in place.

- **Catalogue staff cannot reach an item's cost or stock through ERPNext's routes.** Found on 18 November by calling ERPNext's routes as a PIM Editor: three of them ask only whether the person may pick an Item, which catalogue staff may (D5), and answered with the item's cost (`erpnext.stock.utils.get_incoming_rate`, and the stock entry's `get_warehouse_details`) or its stock (`erpnext.stock.get_item_details.get_bin_details`). They are the same in ERPNext 16.60.0, so no update of ERPNext closes them. The PIM now answers those three routes itself (`override_whitelisted_methods`): a login whose only roles are PIM roles is refused with "An item's cost and stock are not shown to catalogue staff. If you need them, ask someone who works with stock or accounts."; everyone else is handed to ERPNext's route unchanged. ERPNext's own code calls its functions directly and is not affected. The other ERPNext routes that touch a cost or a stock figure were tried the same way and refuse catalogue staff already. `check_after_migrate.py` checks the three on the site.

## 0.14.3 — 2026-11-18

One fix, found on the practice site on 14 November. Released together with the store app's 0.3.1, which holds the other half. No change to what a product, a listing or a plan is. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.14.2: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again.

- **Remove example products works when store plans were made on them.** Found on the practice site on 14 November: after the example products had been taken to approved listings, snapshots and store plans, **Remove example products** refused ("PIM-SNAP-00005 is linked with PIM WooCommerce Plan Snapshot PIM-WPLAN-00002") and changed nothing. The removal followed what is built on an example product, item, offer, listing or picture, and not what is built on those in turn. It now follows the whole chain from an example record: a snapshot, and whatever another app built on the snapshot. Setup records (the example family, attributes, category) are still not followed, so a real product placed in one still stops the removal with its name, and nothing is removed. Every record the removal deletes is marked as deleted by it (`services/examples.REMOVAL_FLAG`), so a record type that refuses to be deleted by hand can let itself go here and nowhere else. Needs the store app's 0.3.1 beside it for its captured plans, which refuse to be deleted otherwise.
- Staff guide: the line on removing example products names the store profiles and plans.

## 0.14.2 — 2026-11-14

Fixes from the first walk of the live site that saved records, 13 and 14 November 2026: an Editor, a Reviewer and a Manager took the two example products to approved listings and store plans, and every step of the staff guide worked. No change to what a product, a listing or a plan is. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.14.1: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again.

- **Signing in lands on the PIM.** A catalogue login had the PIM as its starting app and still landed on Helpdesk's Tickets page after the sign-in page. Frappe's sign-in sends a desk login to the site's home page, which Helpdesk sets for everyone, and does not look at the starting app. A login whose starting app is the PIM is now sent to the PIM. Everyone else, and the site's own setting, are left as they are.
- **A list offers only the steps the person may take.** In the product and listing lists, the Actions menu could show every step (Mark Reviewed, Approve, Reopen) to someone who may take one of them. Frappe puts all steps into that menu and takes the wrong ones out when the server has answered for the ticked rows; the menu that opens is a copy made at that moment, so one opened in the first moment after ticking showed them all. The server refused the others, so nothing wrong could be done; the menu said otherwise. The steps are now hidden the moment the ticks change and come back only when the server has named them. A menu opened too early shows no step, not all of them; opened again, it shows the right one.
- **The three set-up forms say what their code is.** Under System Code, Instance Code and Surface Code: what the code may hold, and that it cannot be changed after the first save. "Stable identity such as woocommerce." and "Metadata only." are gone.
- **A product's record code cannot be retyped.** Rename is off the product form's menu. Since 0.13 the PIM gives that code and staff type none. The product's name is an ordinary box and can be changed as before.
- Staff guide: the Manager's step reads **Local preparation > Prepare catalogue snapshot**, as the menu does, and says where the menu is.
- Not changed, and why: the three set-up forms still ask the Manager to type a code, and a Manager may delete an approved listing or product. Both are the owner's to decide. The store app's own fixes from the same walk are in its changelog (0.1.2).

## 0.14.1 — 2026-11-13

Fixes from the first look at the live site, as an Editor, a Reviewer and a Manager. No change to what a product, a listing or a plan is. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.14.0: `bench migrate` and nothing else. No patch, no contract change, nothing prepared again. The migrate sets the starting language of two boxes (below) from PIM Settings.

- **A new listing starts in the catalogue's language.** The Language box on a new listing, and on new product text, was filled with the language of the person's own screen (English) where the catalogue's text is in English (Ghana). A listing saved that way was in a language with no text and read Not Ready. Both boxes now start at the Primary Locale of PIM Settings and follow it when a Manager changes it. A language the person chooses is kept. "Add listings for all offers" never had this fault.
- **Nobody is sent to have a working login checked.** Where a person has no step at the current stage, the panel said "No review action is available to this account... Check your PIM role" and "Ask a PIM Manager to check which role your login has", also to the PIM Manager. It now says whose turn it is: "This record is still a draft. A PIM Editor starts the work on it with Begin Enrichment. Nothing is needed from you at this stage.", and so on for each stage. Under it: "At this stage the record can be changed by: PIM Editor."
- **Landing on the PIM.** A login with only PIM roles lands on the PIM, as since 0.11, also on a site where the Learning app gives every login its student role by itself. That role no longer counts as a role the person was given. Logins that exist already get this the next time their user record is saved. No tile is hidden: every app's tile stays on the apps screen.
- The help under **Store SKU Is Fixed** on an offer says what 0.13 made true: the item and the quantity cannot change after approval; the name and the pack unit can.
- The **Series** box is off the new item and new listing forms. It had one choice and asked nothing.
- The empty **Sales Surface** page, and the two forms before it, say the order: first an External System, then an External Instance, then the Sales Surface.
- The **Example products** box names the two products by their names, not by their record codes.
- Two lines of help that the screen code wrote over the corrected ones are corrected too: under a listing's Language box, and for the product's record code.
- Not changed, by the owner's choice: which tiles a catalogue login sees. All stay visible; what a login can do behind another app's tile is that app's to say.

## 0.14.0 — 2026-11-13

The PIM names no store. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.13.0: this version goes onto a site together with the store app, `cetech_commerce_bridge` 0.1.0, in one image. On the site: `bench --site <site> install-app cetech_commerce_bridge`, then `bench --site <site> migrate`. Every WooCommerce profile and captured plan is kept. Without the store app the PIM works up to the approved listing and its prepared snapshot, and the plan screens are not there. No patch, no contract change, nothing prepared again.

- **The WooCommerce part moved to the store app** (decision D24): the plan builder, the record types `PIM WooCommerce Publication Profile`, `PIM WooCommerce Profile Listing`, `PIM WooCommerce Plan Snapshot` and `PIM WooCommerce Plan Snapshot Source`, the Capture button, the plan review screen and their tests. They are unchanged there.
- For a Manager: plans are made under **CETECH Commerce Bridge** on the apps screen, no longer under Channels in the PIM menu. Channels keeps the sales surface, the external system and instance, and the store ids.
- `publication/adapter.py` fills its registry from the hook `pim_publication_adapters`, which a store app sets. The PIM itself registers no adapter.
- The read checks for a snapshot are in `publication/access.py` (`snapshot_permission_row`, `snapshot_metadata_readable`), for the PIM and for store apps.
- The three indexes of the moved record types are created by the store app. On a site that has them they stay as they are.
- Tests: 49 moved with the code. One walk was split: the PIM's half ends at the sealed snapshot, the store app's half at the plan. A new test holds that the PIM registers no store adapter.

## 0.13.0 — 2026-11-13

Codes that say nothing, words that say everything. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.12.2: `bench migrate` runs one patch, which gives every pack made before a plain code of its own and copies it onto the pack's listings. Publication and adapter contracts are 1.3, so every listing prepared before has to be prepared again and every captured plan captured again. PIM codes of items, approvals and everything staff typed are untouched. The patch also rewrites the Store SKU of a pack that was already fixed by an approval; no site had a real approved listing when this was released, and nothing has ever been sent to a store.

- **A pack has a plain code of its own.** Up to 0.12 the Store SKU of a pack spelt the pack after the item's code: `CT-000007-BX200`. Now one unit of an item carries the item's PIM code, `CT-000007`, and any other quantity is a pack that gets the next code from the same counter, `CT-000008`. No code says what is in the pack; the offer does. The letters for pack units (BX, CTN, PK and the rest) are gone, and the Pack Unit box is a word for staff only. One unit is the item itself whatever it is called: "1 pair" carries the item's code.
- Once a listing of an offer is approved, the offer's item and quantity are fixed, as before. Its name and its pack unit can still change, because neither is part of the code any more.
- One enabled offer for each pack of an item, as since 0.11. Two offers are the same pack when they hold the same quantity under the same pack unit.
- **Staff type no code.** A product is given its record code when it is saved (`PIM-PM-00001` and up), and so is an offer (`PIM-OFFER-00001` and up). Both boxes are off the forms. A product is found by its name, an offer by its name and its Store SKU. A code sent by an older sheet or script is kept.
- The sheet for **Import products from a sheet** has no Product code column any more. A product that is already in the PIM is found by its name, in the family of the sheet; the same name in another family stops that product with the reason. A sheet made before, with the column, is still read.
- **Units in full where the customer chooses.** A choice or a specification on a store plan reads `4 Litre`, not `4 L`. Inside the PIM, an item's label and a listing's title keep the short form. The full word is the unit's name in ERPNext.
- **Items > Add listings for all offers** takes several sales surfaces at once: one listing for each offer in each place chosen, where it has none yet. With no audience chosen, each listing takes the audiences of its own place.
- Publication contract `1.3`: `identity.pack_code` is gone and `identity.single_unit` says whether the offer is one stock unit. Adapter contract `1.3`.
- Example products: the box of 12 pairs takes the fifth example code, `CT-990005`. The real codes are still not touched.
- Not changed, and why: an ERPNext Item keeps the code it was given in ERPNext. One number for the Item and the PIM item needs the PIM to create the Item, which waits for the pilot (decision D14). The 60 Items of the setup files keep their descriptive codes.

## 0.12.2 — 2026-11-13

Wording only, for text written before 0.9.0 and for the staff guide. No change to what the app does, no patch, no contract change. `bench migrate` brings in the changed lines under fields.

- All 654 older sentences and the staff guide were read against the wording rules (`CLAUDE.md`, rule 12). 85 places changed.
- Lines under fields no longer use the PIM's inner words: "SQL NULL", "Nested Set", "File.is_private", "Item.weight_per_unit", "UOM Conversion Detail row", "idempotency key", "V1", "Desk language", "Python expression". They say what the field is for.
- "Your login may not ... Ask a PIM Manager if it should." in place of "Not permitted to ..." and "You cannot read ..." (sixteen messages). "Ask a PIM Manager to check which role your login has." in place of "Ask your PIM administrator ...".
- Codes: a refused code now says what a code may contain ("small letters, digits and underscores, starting with a letter") in place of "a stable lowercase identifier".
- Findings and review say what to do: "This product has no item yet. Add an item (SKU) ...", "An item of this product has no offer. Add an offer ...", "The product is not ready yet. Open it and clear its blocking findings."
- Store plan: "A Simple product has exactly one listing ...", "The prepared listings do not all belong to the same store.", "The store plan would now be different from this capture." in place of sentences about topology, targets and provider plans.
- Numbers agree: "1 private media file will need an export"; no more "file(s)" or "placement(s)".
- Spelling: Fulfilment Class.
- Staff guide: "sales surface" everywhere, with its own line in the word list; where the Topology box is; what "Your login may not ..." means.
- Left as they are, on purpose: descriptions of the record types themselves, which staff do not see; the careful sentences about review and local preparation that earlier reviews asked for; "is required" messages that name their field; the word Localized in the names of records.

## 0.12.1 — 2026-11-12

Wording only. No change to what the app does, no patch, no contract change.

- A check of all on-screen text added since 0.9.0 against the project's wording principles (`CLAUDE.md`, rule 12). About thirty messages changed.
- Numbers now agree with their words: "1 item added", "1 was already there", "1 product has a problem and was left out" (before: "1 items added", "1 were already there", "1 with problems were left out. Nothing of them was saved").
- Messages that only said what was wrong now also say what to do: an empty sheet, a missing or repeated heading, a line without an Item or an Offer name, a value that is not a number, an unknown category or unit, a picture that is no longer there.
- "Your login may not ... Ask a PIM Manager if it should." in place of "You cannot ...".
- In the import report, "Ready to import" and "Ready" in place of "In order"; "Left out. Correct the lines marked below, then check the sheet again." in place of "Not saved: ...".
- "the item's SKU form" where a message said only "the SKU", to match the staff guide's word list.
- `dev/wording/list_new_text.py` lists the text added between two versions, for the same check before each release.

## 0.12.0 — 2026-11-12

Upgrading from 0.11.0: `bench migrate` creates one new record type (PIM Example Record) and the counter for example codes. No patch, no contract change, nothing prepared again.

- **Example products**, for showing or trying the PIM. Product Model list > menu > Example products, for a PIM Manager. **Load example products** creates two draft products with their own family, three sizes, items, offers (a pair, a box of 12 pairs), text and a picture. **Remove example products** deletes exactly what was loaded and everything made from it afterwards (listings, snapshots, plans, findings); it is all or nothing, and a real product that uses the example family or category stops it with its name. Code: `services/examples.py`; every created record is written down in PIM Example Record.
- Example items take their codes from a range of their own, CT-990001 and up, with their own counter. Loading and removing examples leaves no gap in the real codes.
- The PIM still creates no Item. The four example Items (`EXAMPLE-GLOVE-S`, `-M`, `-L`, `EXAMPLE-HD-GLOVE-L`) are loaded once into ERPNext through Data Import from a file the dialog hands out, and stay there when the examples are removed.
- The import dialog shows two made-up lines under the family's own headings, so staff see how a filled sheet looks, and offers **Download a filled example**. Showing them saves nothing.

## 0.11.0 — 2026-11-12

Built in slices that each stand alone (see `docs/DELIVERY.md`). Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.10.0: `bench migrate` and nothing else. There is no patch and no contract change, so nothing has to be prepared again. Users that exist already get the PIM as Default App the next time their user record is saved; nothing is changed for them by the upgrade itself.

- Pictures are shown on the product page, main picture first, to everyone who may read the product. Whoever may change them gets Remove under each picture and **Pictures > Replace main picture**: one upload puts the new main picture in the place of the old one. A removed or replaced picture is taken off the product (its placement is disabled); its record and file stay.
- One enabled offer for each pack of an item. A second enabled offer of the same item with the same Store SKU (the same quantity and pack unit under another name) is refused, and the message names the first. Up to 0.10 this was allowed and only the store plan refused the pair. Checked when an offer is created, enabled, or changed in item, quantity, pack unit or ERP unit; pairs made earlier can still be opened and corrected one at a time.
- A user whose only roles are PIM roles lands on the PIM after signing in: their Default App is set to the PIM when the user is saved and the box is empty. Users with a role from another app, and users whose Default App is already chosen, are left as they are. The ERPNext tile is ERPNext's own and is shown to every desk user; the PIM cannot hide it.
- **Product Model list > menu > Import products from a sheet**, for an Editor or Manager. One sheet holds the products of one family; the dialog gives the sheet with that family's columns (name and classification, the family's specifications, ERPNext Item, what its items differ by, offer name, quantity, pack unit). One line is one way of selling one item. **Check the sheet** does everything an import does under every rule of the forms and then undoes it, PIM codes included, and reports what would happen. **Import** is offered only after a check; it saves each product whose lines are all in order, as a draft, and leaves out whole each product with a problem, naming the line and the reason. Importing a sheet again adds nothing. A product that already exists keeps its own details and gets the new items. CSV or Excel, at most 150 lines a sheet. Code: `services/product_import.py`. It reads no price and writes no Item.
- A second language for product text needed no new code: text per language, a language per listing with no fallback to English, and compulsory languages in PIM Settings were already built and tested in earlier versions. The staff guide now says how to use them. Names of specifications, choices, units and offers are still one language.
- Delivery: `docs/DELIVERY.md` describes the route from a change to the practice site. The workflow `Suite image` also runs on a version tag, on the base named in `dev/image/BASE_IMAGE`, and ends with a notice instead of an error while the repository may not use the package. `dev/practice_site/upgrade_site.sh` does the upgrade after a Deploy in one command.

## 0.10.0 — 2026-11-12

Rough spots found in the pilot walks. Nothing here publishes or sends, and nothing writes an Item.

Upgrading from 0.9.0: `bench migrate` runs one patch, which copies each offer's Store SKU onto its listings. Publication and adapter contracts are 1.2, so every listing prepared under 0.9.0 has to be prepared again and every captured plan captured again; nothing else has to be re-entered. Approvals, PIM codes and Store SKUs are untouched.

- A listing shows the Store SKU of its offer (`PIM Listing.store_sku`, read-only, searchable, a list filter). It follows the offer until the offer's Store SKU is fixed. One patch fills existing listings.
- Choices on a store plan read in a sensible order. A Select follows the order given to its options (L, XL, 2XL), a number reads by size (4 L before 10 L), packs stay smallest first, and the pre-selected choice is the first of each. Before, every choice read as text, so 10 L came before 4 L. Publication contract `1.2` (each Select entry carries `option_sort_order`) and adapter contract `1.2`; snapshots and plans made before are out of date and are prepared again.
- A product can be ticked Has No Manufacturer Model, for goods the maker gives no model number. The warning about a missing model is then not raised. A model number and the tick together are refused. The tick does not change the product's revision.
- A Measurement attribute can list its Allowed Units. The unit box on a product and on a SKU then offers only those, and another unit is refused with the list named. A unit that was accepted earlier stays when the list is tightened later; only a new or changed unit is asked. With no list, every unit is offered, as before.
- Ticking rows in different stages in the product or listing list shows a notice naming the stages. Frappe offers a workflow action only for rows in one stage and said nothing otherwise.
- Items > Add several items on a saved product: one table with a line for each item, its ERPNext Item and the values the product's items differ by, and optionally a one-unit offer for each. Every SKU and offer is created the ordinary way under the person's own rights. A line that breaks a rule is not saved, costs no PIM code, and stays in the table with its reason; the other lines are saved. Dates, links and multi-selects are still entered on the SKU form.
- Items > Add listings for all offers: one listing on a chosen sales surface for every enabled offer of the product that has none there. Each listing starts in Draft and goes through review like any other.
- `dev/image/Dockerfile` and the workflow `Suite image` build the suite image with a tagged version of this app on a base image named by digest, check that nothing but the app changed, and publish it. Started by hand; it does not deploy.

## 0.9.0 — 2026-11-11 (pilot)

The pilot build. Three logins (Editor, Reviewer, Manager) take a real product from nothing to an approved listing and a store plan without a developer beside them. Nothing here publishes or sends, and the PIM still never writes an ERPNext Item, stock, price or ledger record. Built on branch `pilot/0.9` in the steps below.

Upgrading from 0.8.2: `bench migrate` runs seven small patches. Every PIM SKU receives a permanent code and every offer a Store SKU; listings get titles; snapshots and plans made before are out of date and are prepared again; PIM roles lose read access to ERPNext Items and keep the right to pick one. A product in a family that requires a variant dimension turns Not Ready until each of its SKUs has its values, once the queued catalogue re-check has run. Checked on a site seeded at 0.8.2 and migrated in one step (`dev/laptop/upgrade_check/`).

Pilot data and guide (plan step 8).

- The five setup records (PIM Attribute Group, PIM Attribute, PIM Attribute Option, PIM Product Family, PIM Category) can be loaded with Frappe's Data Import. Products, SKUs, offers and listings cannot.
- `dev/pilot/build_import_files.py` turns a product file and a setup proposal into numbered CSV files for ERPNext (units, item groups, brands, Items) and the PIM (attribute groups, attributes, options, families, categories). `dev/pilot/load_import_files.sh` loads them in order with `bench data-import`; loading twice changes nothing. No price, cost or stock is in the files.
- `docs/PILOT_STAFF_GUIDE.md`: two pages for the Editor, the Reviewer and the Manager.
- The laptop stack has a second address for a fresh rehearsal site. A rehearsal on it took three real products from an empty site to approved listings and plans.

Small fixes found while three test logins walked real products to an approved listing (plan steps 1 and 2).

- Store text keeps the unit of a measurement. A specification or variation option built from a measurement reads `18 V` or `4.5 Litre` instead of `18` or `4.500000`. The unit is the ERPNext UOM name already stored in the snapshot, so the publication contract stays `1.0`. A plan captured before this change reports as not current when it is checked.
- A product in a family that lists no attributes gets a non-blocking warning, `family_without_attributes`. The product form says the family has no attributes and whom to ask, where it used to say that no required specification is unanswered. Saving a family with no attributes shows a notice. One patch seeds the rule and queues a catalogue rebuild.
- A listing stores `product_approval_current`. When the listing's own approval is current and the product needs approval again, the list shows Product approval stale and the form names that as the reason preparation is blocked. The listing's own approval and revision are untouched. One patch fills the flag for existing listings.
- The list Status column and the form header now use the app's own indicators. Both review workflows set "Don't Override Status", because with it off Frappe showed the workflow state there and never called the indicators, so Approval Stale and Listing approved were written but never displayed. The Editorial State column still shows the workflow state.
- CI runs the JS tests. `dev/laptop/` holds a Docker stack on the CI versions for local runs and browser checks.

Access (plan step 3). Nothing here publishes or sends, and nothing writes an Item.

- Catalogue staff can pick an ERPNext Item and can no longer read one. The PIM rule on Item is `select` only, and a site that granted read loses it on migrate. Cost and price were readable by every PIM role before this.
- Two deny-only hooks close what ERPNext leaves open to every desk user: the Item print view and PDF, and filtering, sorting, or counting the Item list on a cost field. They apply only to a user with a PIM role and no Item-reading role.
- The ERPNext Item box on a PIM SKU uses a PIM lookup that returns code and name. The SKU form shows the Item's code, name, and stock unit as soon as it is picked. The three fields no longer use Frappe's client fetch, which staff can no longer be given; the server still replaces any submitted value for them before it checks links, as before.
- The database refuses a second enabled PIM SKU for one Item through the unique column `active_item_key`. One patch fills it and stops with the SKU names if a site already holds a conflict.
- Field help says who creates families, brands, units, and Items where staff meet an empty box.

Picture entry in one step (plan step 3a). Nothing here publishes or sends.

- A saved product has a Pictures menu with Add main picture and Add another picture, for anyone who may create media. One upload places the picture: the PIM creates the Media Asset and the Product Media placement in a single transaction, under the person's own permissions. The person never picks a File record by its id.
- Only a picture file attached to that same product is accepted, so the step cannot adopt a file that belongs to another record or person. The file's privacy and owner are not changed.
- Add main picture is offered only while the product has none. A second main picture is refused in plain words and leaves no half-made record.
- The finding for a missing primary image points at the menu. Media Asset and Product Media forms are unchanged and remain the route for documents, videos, external addresses, and the other media roles.

Variants (plan step 4). Nothing here publishes or sends, and nothing writes an Item.

- Variant values are entered on each PIM SKU, in a Variant Values table that offers only the family's variant dimensions. The label is written from them, for example `4 L / Cream`, and is typed by hand only where the family has no variant dimension.
- One product cannot hold the same combination on two enabled SKUs. The message names the other SKU and its Item and says what to do. A unique column, `variant_key`, makes the database refuse it when two saves race.
- A required variant dimension is asked of every enabled SKU and is no longer asked of the product. The product form does not offer variant dimensions and says where they are entered. A value left on a product from before is kept and ignored for this purpose. One patch queues a catalogue rebuild so stored readiness follows the new rule.
- Publication contract `1.1`: the payload gains `variant` (the SKU's label and typed values), and every attribute entry gains `unit_symbol` and `option_label`. Nothing was removed or renamed. Snapshots made under `1.0` are no longer current and are prepared again.
- WooCommerce adapter contract `1.1`: a variable product gets one selector for every variant dimension that differs between its items, each variation carries all of them, and the pre-selected choice is a combination that exists. A value every item shares becomes a specification. An item with no value for a differing dimension blocks and is named. Store text uses the unit's ERPNext symbol when it has one, and a Select option's label instead of its code. A product without SKU variant values plans as before.
- The plan review screen lists each variation by what the customer chooses and the Item behind it.
- Listings have a title, written from the product name, the item's variant and the offer, and a Variant column in the list. Locale and Enabled left the list columns and stay as filters. One patch fills both on existing listings.
- Measurements read without trailing zeros everywhere they are shown: `4 L`, not `4.0 Litre`.

Identity (plan step 5). Nothing here publishes or sends, and nothing writes an Item.

- Every PIM SKU has a permanent PIM code in the read-only field `sku_code`: `CT-` and six digits, `CT-000001` and up. The PIM gives it at the first save. A value sent with a new SKU is ignored, a later change is undone, and a duplicated SKU gets a code of its own. The code is in the SKU list and form, and a SKU can be found by it in any SKU box.
- The number comes from one counter row that only moves up, so a code is not given again after its SKU is disabled or deleted. A refused save takes no number. The column is unique in the database, and a number already on a SKU is stepped over if the counter was ever set back.
- Two saves at the same instant never share a code. The second waits for the first; on MariaDB 11.8 it can instead be refused with Frappe's usual "Another transaction is blocking this one. Please try again in a few seconds", and gets the next code when saved again. Frappe's own document numbering behaves the same way there.
- One patch gives existing SKUs their codes, oldest first. Install and migrate create the counter and never lower it.
- The publication payload gains `identity` (`sku_code` and `store_sku`), still under contract `1.1`, which has not been released. Snapshots made before are no longer current and are prepared again.
- The WooCommerce plan uses `identity.store_sku` as the SKU of a product or variation, where it used the ERPNext Item code. The Item code stays in the snapshot under `erp_reference`. A snapshot without `identity` plans with the Item code, as before.
- Two listings of one SKU in one variable product still block, now with "Two variations would use the same store SKU". Pack offers get their own store SKU in plan step 6.
- The ERPNext Item is as it was: created in ERPNext, linked on the SKU, never written by the PIM.

Packs (plan step 6). Nothing here publishes or sends, and nothing writes an Item.

- Every offer has a Store SKU, written by the PIM on save (`PIM Sellable Offer.store_sku`, read-only). One stock unit of an item carries the item's PIM code. Any other pack carries the code, a short pack unit and the quantity: `CT-000123-BX50` is a box of 50, `CT-000123-CTN500` a carton of 500.
- New optional field Pack Unit on the offer, a fixed list (Box, Carton, Pack, Bag, Roll, and so on), each with a fixed short code. It names the pack in the Store SKU only and claims no ERPNext conversion. With none chosen, an offer mapped to an ERP UOM uses that unit's name, and any other pack reads `PK`.
- The Store SKU is fixed once a listing of the offer is approved (`store_sku_locked`). After that the offer's SKU, quantity and pack unit cannot change in a way that would change it; the message says to create a new offer. The label, the limits and Enabled can still change. Before 0.9 a quantity could be changed on an approved listing's offer and only made the approval stale.
- One patch gives existing offers their Store SKU and fixes it where a listing was already approved.
- The publication payload's `identity` gains `pack_unit` and `pack_code`, and `store_sku` is now the offer's stored value. Still contract `1.1`. Snapshots made before are no longer current and are prepared again.
- WooCommerce plan: when the participating listings are not all the same pack, the pack is a choice for the customer, named Pack size, with the offers' labels as options, smallest pack first. It combines with variant dimensions (Colour and Pack size). A family without a variant dimension can now be a variable product when its listings are different packs of one item. A piece, a box and a carton of one Item plan as three variations with three Store SKUs. A plan whose snapshots carry no pack code is built as before.
- Plan messages say which listings and what to do. Two listings that would be the same choice, or would use the same Store SKU, are named. A capture that is refused names the listings that are not prepared or are out of date and says how to prepare them, where it said only that the profile cannot be captured.

Approval (plan step 7). Nothing here publishes or sends, and nothing writes an Item.

- The person who sends a product or listing for review cannot also mark it reviewed or approve it. The rule looks at the person, not the role, so someone holding two roles cannot pass their own work. `submitted_by` and `submitted_on` are written when a record goes to Ready for Review and cannot be sent from the form.
- The rule is enforced when the record is saved (`services/review.py`). The two workflow actions also carry a condition, so the submitter is not offered Mark Reviewed or Approve, in the form or as a bulk action. Request Changes and Reopen are not affected.
- PIM Settings has the switch, Submitter Cannot Review or Approve, on by default. Install and migrate store it as on where it was never saved and leave a stored choice alone. Only a PIM Manager or System Manager can change it.
- A record that was sent for review before this release has no recorded submitter and is not blocked.
- The form's guidance panel says who has to act when the signed-in person sent the record in. On an approved record it no longer reads "Next step: Actions → Reopen": it says the record is approved and that Reopen is only for changing it.
- The workspace has two more counts, Products Waiting for Approval and Listings Waiting for Approval (state Reviewed). Each opens the list with that filter.
- A listing whose own approval is current while its product needs approval again no longer shows the Local preparation button, which would only have been refused.

### 0.8.2 candidate — concise form guidance

- Product and Listing forms show a compact next-step panel. Review explanations stay available in an expandable section; specification requirements and entry help sit beside the specification table.
- Native workflow locks remain visible. The panel explains the role required by the active workflow state without changing access or performing a transition.
- Read-only review guidance includes structured action labels from session roles. Existing lines remain available for older clients. Unsaved work, partial reads and failed reads are not presented as approved or assessed.
- Two presentation-only HTML fields on Product Model and one on Listing need metadata sync in a newly built/tested candidate. No business data, DocPerm, workflow definition, operational record or channel transport is changed.
- These source changes need a newly built and accepted image before they appear on the practice site.

Child-table guidance follows Frappe's row events. This does not publish or send.

- Adding or removing a specification row schedules guidance from the attribute-row DocType, which is where Frappe sends those events. Removing the last answered row no longer leaves the previous complete-specification sentence in place.

Guidance stays with the open form. This does not publish or send.

- Specification guidance follows the family and the values currently on the product, including a family chosen before the first save and a change to a multi-select option. An older response cannot replace newer guidance, and a failed response is not described as a complete specification. Rows are still not inserted or cleared.
- Review sentences name only the workflow actions the signed-in roles hold in the current state. Draft offers Begin Enrichment to a PIM Editor. Submit for Review stays an Enrichment action. A PIM Manager is not treated as an editor. A listing does not receive the product lifecycle explanation, and approval currentness is stated only from a stored flag.
- Listing audiences sit in their own working section, outside the collapsible review record.

Everyday catalogue entry and search. This does not publish or send.

- A new attribute row can only pick an enabled attribute from the selected family. Rows already stored stay on the form when the family changes, and the server still rejects an attribute the family does not include. Required specifications that have no answered row are listed. They are not added automatically, because a stored row is an answer and there is no safe blank for any current type.
- Review text follows the current transitions. A reviewer at Ready for Review is told to Request Changes, not to Reopen. Reopen stays a PIM Manager action on an Approved record. Lifecycle Draft and editorial Draft are named as different fields. A normal save remains the working copy.
- A listing list row with a current listing approval says Listing approved. The form states listing readiness, product freshness, and combined preparation separately. An empty readiness summary is not a publication claim.
- Product name, manufacturer model, item code, localized title, and offer label can be indexed. Listing search includes the cached product and item code without turning that cache into a Link. List search, Link search, and the Awesomebar remain separate checks.
- Review revisions, snapshot hashes and payloads, sync-log hashes, and media file metadata sit in collapsible sections. The fields stay on the form.

Quality findings, corrections and history stay inside the reader's permissions. This does not publish or send.

- PIM Quality Issue Detail reads with the permission-aware list API and drops a row when the reader cannot open that finding or its product or listing. A failed or unfinished read is not described as an empty catalogue. The grouped summary is unchanged.
- A correction that creates localized content, Product Media or another allowed record uses Frappe's new-document action, which fills the parent, locale or media role on the new form. Opening a product still does not recalculate quality.
- Listing history is counted from the snapshot and sync-log Link field `listing`. The generic New and Add actions stay off that history. Prepare catalogue snapshot is unchanged.

Everyday catalogue navigation. This does not publish or send.

- The PIM module ships a Sidebar named PIM. Daily work, review, setup, channels, and history are sections. No row is hidden: Frappe 16.52.0 applies one hidden flag to every user, and every PIM role can already read these records. Search and direct access stay available.
- The Product Information Management workspace opens on products, needs-attention reports, review, and listings. Setup, channels, and history stay in the sidebar. Commercial Intent and the Publication card are gone. The listing action sits under Local preparation.
- Product, SKU, and offer Connections add the missing stock, logistics, and listing links. Snapshot and sync-log history on a listing do not offer a generic New action. Prepare catalogue snapshot is unchanged.
- A saved product shows open quality findings with a correction route. Opening the product does not recalculate them. Quality Issue Summary stays grouped. Quality Issue Detail lists the message and the entity. Listing Readiness includes the stored readiness summary.
- The visible base-readiness label is Base Catalogue Readiness. The fieldname and the Ready / Not Ready values are unchanged.

WooCommerce plan snapshot for review. This is not approval and not publication.

- PIM WooCommerce Plan Snapshot stores one sealed provider plan and the material inputs that produced it. PIM Publication Snapshot is unchanged and still means the approved catalogue bytes.
- The capture contract is `1.0`. `provider_document_hash` stays the adapter plan hash. `material_input_hash` is a separate hash of the allowlisted input manifest. The same inputs return the same capture. A later material change inserts a new row and leaves the old row untouched.
- The row is captured for review. It is not approved, published, remotely verified, or cleared to send. Unresolved remote mappings stay visible. Unconfigured, untransformable, or stale catalogue inputs create no row.
- Currentness is computed on read. It does not store a current flag and it does not write a capture, a sync log, or a catalogue document.
- A reader must be allowed to read the profile and every source snapshot that capture or currentness actually selects. Native profile read, including a linked-field permission that applies only to the publication profile, is required before collection and for list and export. A later snapshot for the same listing is authorized before its payload is read. Native link restrictions, including a sellable-offer permission that applies only to publication snapshots, hide the capture from read, list, and export.
- A disabled family, a disabled consumed variant attribute, a disabled target, or a stale source snapshot cannot be captured and cannot be reported as current. Stored target URLs must be canonical http or https values with a hostname and a valid port. Credential userinfo, query, fragment, and malformed values are rejected before hashing and are not stored.
- Desk can show the stored Plan Snapshot in a review section and run Check currentness. That action only calls the existing currentness method, does not save the result, and does not capture, approve, or send anything. Hashes and the stored JSON stay in Technical capture. An unreadable capture or source is “Unable to check”, not a request for a new capture. A changed plan still says “Needs a new capture”. Refreshing the form cancels an in-flight check. Native Desk delivery of the script is a later gate.

Not in this slice: final-plan approval, WooCommerce REST, webhooks, credentials, media upload, price sync, stock sync, and a new app version.

## 0.8.1 — 2026-10-20

Apps-screen launcher for the existing Product Information Management workspace.

- The desk apps screen can show one CETECH PIM entry. Its route and `app_home` are `/desk/product-information-management`. The workspace, its cards, and its reports are unchanged.
- The logo is a local SVG at `cetech_pim/public/images/cetech-pim-logo.svg`. It is an app mark for the launcher, not an approved brand lockup.
- The launcher follows the workspace. A System User who can see that workspace, including Administrator and System Manager, gets the entry. Guest, Website Users, users without a workspace role, and users who have blocked the PIM module do not get a usable route. No DocPerm, workflow, or schema change is included.

Not in this release: a new preview image, WooCommerce REST, webhooks, credentials, media upload, price sync, stock sync, order sync, customer sync, POS integration, Google Merchant, Meta, Jumia, Amazon, legacy migration, deployment, and Ghana payroll.

## 0.8.0 — 2026-10-17

Offline WooCommerce provider model. A snapshot becomes a desired catalogue plan. Nothing is sent.

- Publication media uses the same placement rules as catalogue health. A disabled placement, disabled asset, disabled media role, incompatible kind, or unusable file stays in history and stays out of the canonical payload.
- Secret checks reject forbidden credential keys. Product copy may contain the word password. Sync log summaries are still scrubbed separately.
- PIM WooCommerce Publication Profile stores Simple, Variable, or Unconfigured for one product, surface, and locale. Existing listings are not classified on migrate. Product, SKU, offer, and listing gain no WooCommerce id fields.
- The WooCommerce adapter contract is `1.0`. It reads approved snapshots and local mappings and returns a deterministic plan with its own hash. The plan is computed, not stored. Status is draft and catalog visibility is hidden. Price and stock are omitted.
- A missing category or private-media mapping leaves the snapshot valid and the plan not transportable. Live mode still does not open a connection.
- Rank Math, WPML, B2BKing, Woodmart, and CETECH plugin meta stay deferred pending the staging source audit.

Not in this release: WooCommerce REST, webhooks, credentials, media upload, remote category creation, price sync, stock sync, order sync, customer sync, POS integration, Google Merchant, Meta, Jumia, Amazon, legacy migration, deployment, HRMS, and Ghana payroll.

## 0.7.0 — 2026-10-17

Canonical publication contract, immutable snapshots, and a local sync ledger.

- Publication contract `1.0` is channel-independent. It describes one eligible Listing: target, product, offer, locale content, taxonomy, typed attributes, media metadata, PIM logistics, and an ERP item reference. The app version is not the contract version.
- The catalogue lane stays separate from ERPNext price, stock, valuation, tax, and accounting. Those values are not in the snapshot, so operational changes do not change the catalogue hash.
- PIM Publication Snapshot stores the canonical JSON, its SHA-256, the contract version, and the product and listing revisions that were approved. The server builds the payload. The row is not editable. The same approval and the same bytes return the existing snapshot. A later approval of the same bytes is a new snapshot with the same hash and the same transport idempotency key.
- Training and production are different instances and surfaces, so they do not share a payload hash or an idempotency key. External ids stay instance-scoped. A missing mapping does not block a snapshot.
- Preflight and dry run are local. Dry run prepares or reuses a snapshot and writes PIM Sync Log rows. It does not open a connection, upload media, or record an external id. Log statuses do not say Published.
- PIM External Instance `outbound_mode` defaults to Disabled, including Production. Dry Run and Live are stored labels. Setting Live does not transmit. The 0.7.0 patch fills a blank mode with Disabled and does not rebuild catalogue health or listing readiness.
- The workspace gains a Publication section for the snapshot and the sync log, after commercial intent and before integration configuration. Review stays first. Snapshot currentness is computed. There is no separate publication report.

Not in this release: WooCommerce REST, webhooks, WPML, B2BKing, a publication worker, provider adapters, remote media upload, category creation, price sync, stock sync, order sync, customer sync, POS integration, Google Merchant, Meta, Jumia, Amazon, legacy migration, deployment, HRMS, and Ghana payroll.

## 0.6.0 — 2026-10-17

Editorial review, approval freshness, and the Product Information Management workspace.

- PIM Reviewer reads the catalogue and can mark a product or listing reviewed or request changes. PIM Editor enriches and submits. PIM Manager approves, sends reviewed work back, and reopens. Reviewer is not an integration administrator and receives no stock, accounting, or Item write permission.
- PIM Product Model and PIM Listing each have a Frappe Workflow: Draft, Enrichment, Ready for Review, Reviewed, Approved. Nothing is published. Submit, review, and approve re-check readiness on the server. Listing approval also requires a current product approval.
- `editorial_revision` advances for material enrichment. `approval_current` stays true only when the state is Approved, the approved revision matches, and readiness is still Ready. A later edit leaves the state Approved and makes the approval stale. Health refresh and quality timestamps do not advance the revision. There is no button that refreshes an approval.
- `evaluate_publication_eligibility` reports whether a listing is internally eligible. It does not call a channel, and a missing external mapping does not by itself make the answer false.
- The Product Information Management workspace, its number cards, four donut charts, and the Catalogue Health, Product Review Queue, Listing Readiness, and Quality Issue Summary reports are part of the app. Queues filter stored fields. Ordinary migrate does not rebuild catalogue health or listing readiness. A small patch fills blank editorial defaults only.

Not in this release: WooCommerce REST, webhooks, WPML, B2BKing, a publication worker, external media upload, price sync, stock sync, order sync, customer sync, POS integration, legacy migration, deployment, HRMS, and Ghana payroll.

## 0.5.0 — 2026-10-16

External systems, instances, sales surfaces, audiences, listings, and instance-scoped mappings.

- A media role whose maximum is exactly 1 now has a nullable unique `single_slot_key`. The patch backfills it and stops if a product already has two enabled placements. It does not rebuild catalogue health.
- PIM External System is a platform family. PIM External Instance is one Development, Staging, or Production deployment. A base URL, when set, is http or https and cannot contain credentials. Saving an instance does not open a connection.
- PIM Audience is who a listing is for. Install seeds retail, b2b, dealer, contractor, corporate, and internal POS. Those rows can be disabled or deleted while unused.
- PIM Sales Surface belongs to one instance. An enabled surface needs at least one audience. B2C and B2B are two surfaces on one instance, not two instances.
- PIM Listing is one sellable offer on one surface in one locale. Audiences are rows on that listing. Derived product, SKU, and item fields are overwritten from the offer. The listing stores no price and no stock.
- Listing readiness is separate from product completeness. An optional locale becomes required only for a listing that targets it. A surface can require an ERP UOM mapping without PIM creating that conversion.
- Listing findings use the existing quality-issue table. A product does not become incomplete because it has no listing.
- PIM External Entity Mapping stores an opaque external id inside one instance. The same text may exist on another instance. It may not identify two internal records on one instance.

Not in this release: WooCommerce REST, webhooks, WPML, B2BKing, publication, category sync, media upload, price sync, stock sync, orders, customers, POS integration, Google Merchant, Meta, Jumia, Amazon, migration, and deployment. `training.cetechbpa.com` and `cetechbpa.com/gh` are not connected.

## 0.4.0 — 2026-10-16

Product media, SKU and offer logistics, and concurrency-safe slugs.

- A non-blank localized slug is unique per locale in the database. Blank slugs stay SQL NULL, so many products can omit one. Latin accents transliterate to ASCII.
- PIM Media Asset references a Frappe File or an http(s) URL. PIM Product Media places that asset on a product in a PIM Media Role. Frappe File remains the binary, and its privacy is not changed.
- Global and family media requirements feed a Media completeness dimension. V1 requires one primary image. A missing manual or SDS can be required by the family without blocking save.
- PIM SKU Logistics stores physical dimensions and a read-only copy of Item weight. PIM Offer Logistics stores carton size and gross packaged weight. Neither writes the Item.
- A new patch queues one catalogue health rebuild for the media rules. Ordinary migrate still does not rebuild the catalogue.

Not in this release: sales surfaces, listings, WooCommerce, WPML, external media ids, and dynamic shipping.

## 0.3.0 — 2026-10-16

Internal taxonomy, localized product content, and two Phase 3 follow-ups.

- A one-shot patch queues a catalogue health rebuild for the sellable-offer rule. Ordinary migrate still does not resave products.
- Offer quantity respects `UOM.must_be_whole_number` on the stock unit.
- PIM Category is a nested catalogue tree. PIM Application is a separate use vocabulary. Neither writes an ERPNext Item Group.
- PIM Localized Content stores one locale of copy per product. en-GH is the required locale. Optional translations do not change completeness.
- Content completeness covers primary category, localized title, short description, and long description. SEO gaps are warnings.

Not in this release: WooCommerce, WPML, listings, sales surfaces, media, search aliases, and external taxonomy maps.

## 0.2.0 — 2026-10-16

Sellable offers, and a migrate path that does not resave the catalogue.

- `bench migrate` ensures roles, permissions, indexes, and built-in rules. It does not recalculate every product.
- Catalogue rebuilds page by `name > last_name`. `enqueue_catalogue_health_refresh` is the explicit request a future patch uses.
- PIM Sellable Offer expresses a package of one PIM SKU. It reads ERPNext stock UOM and UOM Conversion Detail and does not write them.
- A non-blocking warning notes an active SKU with no enabled offer. Base catalogue readiness does not require an offer.

Not in this release: WooCommerce, listings, sales surfaces, variants, automatic Item creation, and pricing rules.

## 0.1.0 — 2026-10-16

Completeness, quality, and base catalogue readiness.

- A missing required family attribute no longer rejects a Product Model save. It is incomplete.
- Server-side completeness scoring for Identity and Technical requirements.
- PIM Quality Rule and PIM Quality Issue, with a fixed evaluator registry and idempotent issue sync.
- Base publication readiness from completeness plus open blocking findings. This is not channel readiness.
- Cached health fields on PIM Product Model, refreshed for one product on save and for a family in the background.
- `bench execute` entry points: `cetech_pim.services.health.refresh_product`, `refresh_family`, and `refresh_all`.

Not in this release: media, localized content, SEO, sales-surface, WooCommerce, B2B, or Google Merchant readiness. No external publishing.

## 0.0.1 — 2026-10-16

Phase 1 catalogue foundation.

- Frappe application `cetech_pim` depending on ERPNext only.
- PIM Attribute Group, Attribute, Attribute Option, Product Family, Family Attribute, Product Model, typed Product Attribute Value, and PIM SKU.
- Server-side validation, PIM Viewer / Editor / Manager roles, and catalogue indexes.
- Automated tests, including a regression test that ordinary PIM saves do not post stock or accounting entries.

Not in this release: WooCommerce, sellable offers, migration, POS, variant generation, and production deployment.
