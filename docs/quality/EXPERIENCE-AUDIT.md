# PIM experience audit (living record)

Standard: `STANDARD.md`. Severity: **S1** stops the job, or misleads about money, stock or what is published. **S2** a common task is hard or unclear. **S3** an occasional task, or a workaround exists. **S4** polish.

Status: `open`, `recheck` (an older finding that must be re-tested on the current version), `fixed (tested)`, `fixed (accepted)` (a real staff member did it unaided), `won't fix` (with the reason).

The first entries (21 Dec 2026) come from the Chameleon review records on Frank's machine (audit row "CETECH PIM", tested on older versions, so they are `recheck`) and from reading the code at `main` a3d352a (PIM 0.23.0). None has been tested on 0.23.0 yet.

## Reference journeys

| ID | Journey | Roles | Where tested |
| --- | --- | --- | --- |
| J1 | New product, from draft to approved to visible in the shop (with the Bridge) | Editor, Reviewer, Manager | PIM part to approved and sealed: test site, 22 Dec 2026 (scripted). Shop part: not yet |
| J2 | Bulk import of a sheet, interrupted halfway, then finished by a second person | Manager | not yet |
| J3 | Correcting a published product, and seeing the correction in the store | Editor, Reviewer | not yet |
| J4 | Why a listing is "Not ready", and what to do about it | Editor | not yet |
| J5 | Floor price shown on an Item, and a price below the floor refused or approved (ItemProduct Pricing, once merged) | Price editor, Pricing Approver | not yet |

## Findings

| ID | Sev | Journey | Finding | Evidence | Status |
| --- | --- | --- | --- | --- | --- |
| EA-001 | S2 | J4 | The list said "Not ready" with no reason, and the form folded the reasons away. Both now show them. In the list the column needs a wide screen or a scroll to the side; the form has the full text. | Walked as Manager, 23 Dec; `test_pim_guidance_panels.js` | fixed (tested) |
| EA-002 | S2 | J1 | Editor and approval flow has not been watched with a real editor and a second-person reviewer, unaided. Four-eyes rule exists in code. | Audit row APP10 (D04) | open |
| EA-003 | S2 | J2 | An import that stops half way keeps the products it finished, each whole. A second person who has the same sheet checks it, sees which products are there already, and imports the rest; nothing is doubled. The report of the broken run itself is shown only to the person who started it. | `test_a_second_person_finishes_a_long_import_that_broke_half_way` | closed (tested) |
| EA-004 | S1 | J3 | "Approved" in the PIM does not prove what the shopper sees. The corrected listing must be read back at the destination (with Bridge EA-003). | Audit row APP10; Bridge `docs/SENDING_PRODUCTS.md` | open |
| EA-005 | S2 | J1 | Keyboard only. On the simple page, opening a product or a form, and saving, dropped the focus to the top of the window (on a phone in every form). Fixed: it goes to the heading, form or part. The variant and attribute rows of the full form (`pim_value_row.js`) are still not checked. | Walked with Tab and Enter only, phone and desktop, 23 Dec | simple page fixed (tested); full form open |
| EA-006 | S2 | all | axe-core (WCAG 2.2 A and AA) finds nothing in the PIM's own simple pages, phone and desktop. What it finds around them is Frappe's own (menu buttons without a name, grey text at 4.2 to 1, no zoom on a phone). Nobody has used the pages with a screen reader yet. | axe-core on ten screens, 23 Dec | open: needs a person with a screen reader |
| EA-007 | S4 | all | About 47 KB of PIM script and style load on every Desk page. Measured on the ToDo list: 1.2 ms of 3.8 s of script time, and 1% of the bytes of the page's scripts and styles. Not worth changing. | Chromium profile, test site, 23 Dec | closed (measured) |
| EA-008 | S1 | J1 | Home had no way to add a product and spoke in counters: one draft showed as "Open Blocking Quality Issues 36". | `pim-home`; D36 | fixed (tested) |
| EA-009 | S1 | J1 | One product was spread over six record types and forms. A simple product took 39 presses, 7 typed boxes and 6 forms; now 15 to 16 presses, 4 typed boxes and one page. | Scripted walk, 22 Dec, test site | fixed (tested) |
| EA-010 | S1 | J1 | Each listing was sent, reviewed and approved on its own: a paint in 4 versions and 2 places took 36 workflow steps. Now one press for each person. | `test_simple_pages` | fixed (tested) |
| EA-011 | S2 | all | The menu listed the database: 33 links, 15 or more open for an Editor, in terms such as Sellable Offer and Localized Content. | `pim.json`; staff words under Full Records | fixed (tested) |
| EA-012 | S2 | J1 | On a phone the saved product was 5.2 screens long with 45 or more controls under 32 pixels high. The simple page has none under 32. | Playwright, 390 x 844 | fixed (tested) |
| EA-013 | S2 | J1 | A product cannot be sold without an ERPNext Item, and an Editor could not make one. PIM Settings now has **Editors Too** (Frank, 22 Dec: yes), off by default; without it the page says who to ask. | `test_erp_items_016`; tried on a phone | fixed (tested) |
| EA-014 | S2 | J1 | Prices needed a second visit to ERPNext. Now on the page for whoever ERPNext lets change Item Prices; catalogue-only staff still cannot set them. | `simple_price.py` | fixed (tested) |
| EA-015 | S2 | J1 | The simple page has not been used by a real staff member or a first-time teenager. Watch five tasks, unaided. | No person tested yet | open |
| EA-019 | S1 | J1 | The simple page did not show the stock unit of an item the PIM makes, so goods sold by the metre silently got the default unit. | `test_simple_pages`, `test_pim_home.js` | fixed (tested) |
| EA-016 | S3 | all | The full product form is long (4 to 5 phone screens). Eleven long forms are now split into tabs, with the usual things on the first one, and their help texts are shorter. On a phone the product form went from 3.9 screens to about 1.5 and from 475 words to about 200. | `test_form_tabs`; every tab walked as Editor on a phone and as Reviewer on a desktop, 23 Dec | fixed (tested); not yet watched with real staff |
| EA-017 | S1 | J1 | The AI write-up could be reached only on the full form, so staff on the simple page never saw it, and nothing guided photos of the pack. Now photos can start a product, and each suggestion stands beside its box with where it was read. | `test_check_in`; walked on a phone, 22 Dec, with a stand-in AI (3 photos, then a product, in 7 presses) | fixed (tested); not yet tried with a real AI provider or real goods |
| EA-018 | S1 | J1 | One product had one text for each language, for the whole world. Now a place, a shop, or both can have their own words, checked on their own. | `test_local_text`; walked as Editor (phone, tablet), Manager (desktop) and Viewer (tablet), 22 Dec | fixed in the PIM (tested); the shops do not show them yet |
| EA-020 | S2 | J1 | When the AI provider was busy or out of credit, the reading of photos or the suggestions failed, and staff had to notice and start again. Now the page says it is waiting and why, and it carries on by itself. | `test_ai_from_matlao`, `test_check_in` | fixed (tested); not yet met with a real provider |
| EA-026 | S2 | J1 | Photos could be added for one product at a time only, so the photos of a delivery taken together had to be sorted out by hand first. Now they are chosen together and divided on the page. Off until switched on; not used by real staff yet. | `test_check_in_many`; walked as Editor on a phone and a desktop with a stand-in AI, 23 Dec | fixed (tested) |
| EA-035 | S1 | J1 | The simple page took the full description as plain text, so headings, lists and tables pasted from Word were lost on saving, and nothing said how long a text should be. Now it has a small text editor, a counter and advice. | `test_descriptions`, `test_pim_text_editor.js`; walked as Editor on a phone and a desktop, Reviewer and Manager on a desktop, 24 Dec | fixed (tested); not yet looked at in a real shop or with a screen reader |
| EA-025 | S3 | J1 | A picture could not be described for people who cannot see it. Each picture now takes one sentence. The shops do not show it yet. | `test_product_picture` | fixed in the PIM (tested) |
| EA-028 | S2 | J1 | Goods that were here already were found only after photographing them and, without AI, not by barcode at all; the pack had to be fetched again to measure it. The barcode now comes first and the size is taken with the photos. Off until switched on; not used by real staff yet. | `test_check_in_measures`, `test_check_in_measures.js`; walked as Editor on a phone and a desktop, 25 Dec | fixed (tested) |
| EA-023 | S1 | J1 | The weight of a pack was refused in Kg on every site with ERPNext's own units, and sizes could be entered only on the full form. | `test_pack_sizes`; walked as Editor on a phone and a desktop, 23 Dec | fixed (tested) |
| EA-022 | S1 | J1 | Items already in ERPNext could enter the PIM only one by one or by a sheet, so thousands of them had no product. Now up to 30 become drafts in one press. | `test_from_items`; walked as Editor on a phone and a desktop, 23 Dec | fixed (tested) |
| EA-021 | S2 | all | A Manager who entered the AI key could not tell whether it worked until somebody's work failed. AI Settings now has Check the key and says what is wrong. | `test_ai_from_matlao`; walked as Manager, 23 Dec, with a stand-in AI | fixed (tested) |
| EA-026 | S2 | all | After approval nobody could see in the PIM whether a product had reached a shop, or what stopped it. The product page now says it for each shop. | `test_in_shops`, `test_pim_home.js`; drawn on a phone with stand-in answers, 23 Dec | fixed in the PIM (tested); waits for the Bridge's answers |
| EA-027 | S2 | all | Reports opened with codes, up to eight filters, and 1 or 0 for yes and no; lists showed columns of ticks and no word on what they were for. | `test_pim_reports.js`; walked as Manager, Editor and Reviewer on a phone and a desktop, 23 Dec | fixed (tested); not yet watched with real staff |
