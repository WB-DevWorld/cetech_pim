# CETECH PIM: notes for Claude sessions

Read `AGENTS.md` first: it holds the working rules, and where anything here or in the history says otherwise, `AGENTS.md` wins. The architecture, the repositories and the release route are in CETECH-ERPNext's `docs/` (ARCHITECTURE.md, MIGRATION.md, adr/). Owner and only approver: Frank.

- Decisions (D1 and up) and the standing rules: `docs/DECISIONS.md`.
- Wording rules for on-screen text (rule 12): `docs/WORDING.md`.
- Everything this file said up to 16 Dec 2026 (verified facts, step results, every release, the full progress log): `docs/history/CLAUDE_2026-11-11_to_2026-12-16.md`, kept word for word. Search it rather than reading it whole.
- Site scripts, image recipes and the ERPNext set-up now live in CETECH-ERPNext (`sites/`, `image/`, `base/`, `erpnext/`); the copies under `dev/` here are removed once staging has run from there.

## Progress log

One short entry per session, newest last: date, who, what was done, what is next. Long accounts go in a file under `docs/history/` or the project files, and the entry points to it.

- 2026-12-16 (Claude, architecture thread): this file was 373 KB. Split into `docs/DECISIONS.md`, `docs/WORDING.md` and `docs/history/`, word for word; nothing was dropped.
- 2026-12-22 (Claude, "Make the PIM easy to use"): D36, the simple staff pages (`pim/page/pim_home`, `services/simple.py`), shorter menu, price on the page. Editors may have the PIM make the stock item where Editors Too is ticked. Next: watch real staff use the page (EA-015).
- 2026-12-22 (Claude, "Build AI product check-in and local-market content"): D37, start from photos (`services/check_in.py`), suggestions on the simple page (`services/ai/page.py`), text for a place or shop (`services/places.py`, `services/local_text.py`). Next: the Bridge sends `approved_local_texts` to the shops; sizes on the simple page; dimension drawings.
- 2026-12-23 (Claude, "Build AI product check-in and local-market content"): D38, what was learned from Matlao's AI: runs that wait and carry on (`services/ai/waiting.py`), the key check, spending by use, search phrases (`services/search_phrases.py`), `api.written_with_ai`. Next: the Bridge marks AI-written text in Google's file; try a real key and real photos.
- 2026-12-23 (Claude, "Finish remaining PIM work"): D39 products from ERPNext Items (`services/from_items.py`), D40 packed sizes (`services/pack_sizes.py`), D41 picture words (`api.picture_descriptions`), audit findings EA-001, 003, 005 and 007. Merged under Unreleased; the launch stays on 0.28.0. Next: a release after the launch; the Bridge sends sizes and picture words to the shops; remove the moved scripts under `dev/` after the launch (compare first: several under `dev/practice_site` have no copy in CETECH-ERPNext).
- 2026-12-23 (Claude, "One shared media store"): D42, which pictures, videos and documents each shop shows (`services/shop_media.py`, `api.media_for_shop`, `media_choice` in the sealed copy). Unreleased. Next: release it together with the Bridge that follows it (its PR 60).
- 2026-12-23 (Claude, "One shared media store"): D43, which version a picture shows and the order of the shared pictures (`services/version_pictures.py`, `variant.pictures`, `api.first_version_pictures`). Unreleased. Next: the Bridge's half, after its PR 60.
- 2026-12-23 (Claude, "Improve PIM and Commerce Bridge"): D44, the shared layout of every page and `public/js/pim_every_page.js`. Next: describe the PIM's own lists, forms and reports in it (thread "Make the PIM easy to use").
- 2026-12-23 (Claude, "Build AI product check-in and local-market content"): D48, photos of many products at once (`services/check_in_many.py`, page `pim-many-photos`), off by default. Next: switch it on on staging and try it with the photos of a real delivery.
- 2026-12-24 (Claude, "Make the PIM easy to use"): every PIM page made plainer (PR 85: tabs, reports, lists, "Is it in the shop?"), then the report Prices Below Floor. New pages: describe them in `public/js/pim_pages.js` and use `pimReports.settings` for a report. Unreleased. Next: look again on staging; real staff try the pages (EA-015).
- 2026-12-24 (Claude, "Finish remaining PIM work"): D45 drawings from measured sizes (`services/size_drawings.py`), D46 white backgrounds (`services/cut_out.py`), D47 voice notes at check-in (`services/voice_notes.py`, `services/ai/voice.py`). Each has a switch in PIM Settings that starts off. Next: try voice notes with a real OpenAI key, and all three with real goods on staging.
- 2026-12-24 (Claude, "Get CETECH shop ready to open"): D49, Can It Be Sent Abroad? on the family and the pack (`services/logistics.py`, `api.sent_abroad`). Next: a person answers it for each family; the Bridge sends it with its PR 83.
- 2026-12-24 (Claude, "Build the complete project knowledge base"): README shortened, its detail moved to `docs/HOW_IT_WORKS.md`; `docs/DELIVERY.md` written for the present route. Everything is found from `PROJECT_KNOWLEDGE_INDEX.md` in CETECH-ERPNext; keep pages true with its `DOCUMENTATION_MAINTENANCE.md`.
- 2026-12-24 (Claude, "Finish remaining PIM work"): for the CETECH shop's product page: D50 `api.specification_groups` (`services/attributes.py`), D51 "Goes well with" (`services/goes_with.py`, `api.goes_with`). Unreleased. Next: the Bridge sends both; staff pick the products and check the groups.
