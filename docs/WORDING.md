# Wording rules for on-screen text

Rule 12 of the PIM, moved from `CLAUDE.md` on 16 Dec 2026. Every release is checked against it with `dev/wording/list_new_text.py`.

On-screen text is checked against these wording rules before every release, with `dev/wording/list_new_text.py`. They come from the UX reference in the source package (`../CETECH_ERPNext_Project_Package_2026-11-08/07_BUSINESS_AND_UX_REFERENCE_EXPORTS/Menu UI UX Admin and Users Principles.txt`), from rule 10, and from how the app already writes. Frank asked on 12 Nov whether text had been checked against agreed rules; it had not been, as a deliberate pass.
    - Use the words staff use, and one word for one thing, as in the Words table of `docs/PILOT_STAFF_GUIDE.md` (product, item, PIM code, offer, Store SKU, listing).
    - A message says what is wrong and what to do next. "You cannot" alone is not enough.
    - A label does not stand alone where its effect is not obvious: the field has a line under it in plain words.
    - Numbers agree with their words: 1 item, 2 items; 1 was, 2 were.
    - No success is shown before the server has accepted the change. A count is shown only when it was counted.
    - A message does not give away names or records the person may not see.
    - Spelling as the app already has it: colour, catalogue. Short sentences. No jargon, no file or function names on screen.

