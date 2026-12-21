# PIM experience audit (living record)

Standard: `STANDARD.md`. Severity: **S1** stops the job, or misleads about money, stock or what is published. **S2** a common task is hard or unclear. **S3** an occasional task, or a workaround exists. **S4** polish.

Status: `open`, `recheck` (an older finding that must be re-tested on the current version), `fixed (tested)`, `fixed (accepted)` (a real staff member did it unaided), `won't fix` (with the reason).

The first entries (21 Dec 2026) come from the Chameleon review records on Frank's machine (audit row "CETECH PIM", tested on older versions, so they are `recheck`) and from reading the code at `main` a3d352a (PIM 0.23.0). None has been tested on 0.23.0 yet.

## Reference journeys

| ID | Journey | Roles | Where tested |
| --- | --- | --- | --- |
| J1 | New product, from draft to approved to visible in the shop (with the Bridge) | Editor, Reviewer, Manager | not yet |
| J2 | Bulk import of a sheet, interrupted halfway, then finished by a second person | Manager | not yet |
| J3 | Correcting a published product, and seeing the correction in the store | Editor, Reviewer | not yet |
| J4 | Why a listing is "Not ready", and what to do about it | Editor | not yet |
| J5 | Floor price shown on an Item, and a price below the floor refused or approved (ItemProduct Pricing, once merged) | Price editor, Pricing Approver | not yet |

## Findings

| ID | Sev | Journey | Finding | Evidence | Status |
| --- | --- | --- | --- | --- | --- |
| EA-001 | S2 | J4 | The reason a listing is "Not ready" should be visible on the list and form, per sales surface. Earlier source supported it; not re-tested since D33 (where a product may not be sold). | Chameleon audit row APP10 (B38); `pim_listing_list.js` | recheck |
| EA-002 | S2 | J1 | Editor and approval flow has not been watched with a real editor and a second-person reviewer, unaided. Four-eyes rule exists in code. | Audit row APP10 (D04) | open |
| EA-003 | S2 | J2 | Recovery from an interrupted bulk update or import has not been reproduced: can a second person see what was done and finish it? | Audit row APP10 | open |
| EA-004 | S1 | J3 | "Approved" in the PIM does not prove what the shopper sees. The corrected listing must be read back at the destination (with Bridge EA-003). | Audit row APP10; Bridge `docs/SENDING_PRODUCTS.md` | open |
| EA-005 | S2 | J1 | Keyboard-only use of the variant and attribute editor (`pim_value_row.js`) not checked; focus after saves (`pim_save_waits.js`) not checked. | Audit row APP10; code reading | open |
| EA-006 | S2 | all | No manual accessibility check (keyboard, focus, screen reader, contrast) has been done on PIM forms. Automated tools alone do not count. | Constitution rule 6 | open |
| EA-007 | S4 | all | About 47 KB of PIM script and style load on every Desk page (`app_include_js`/`app_include_css`), including the till and invoices. The handlers act only on PIM forms, so the cost is likely small, but it has not been measured. | `hooks.py`; file sizes at a3d352a | open |
