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


## A product's page in steps (D81)

These names are the owner's (26 Dec 2026). They are written the same way on every screen, in every message and in the guides, and no other word stands for them.

- **The whole way of a product**, in this order: Request and buying, Receiving, Prepare product, Selling, Fulfilment, Support.
- **A numbered step** is written "Step n of 4" where its number matters, and "Step n: title" where it is named in a sentence or on a button. Never "phase", "tab" or "part 2". "Stage" keeps its older meaning, where a product stands in its review (Draft, Being checked, Approved), and is never written for a step.
- **The five titles**: Check photos and documents (Step 1), Set up the product for sale (Step 2), Prepare a shop and market (Step 3), Choose and check pictures (Step 4), and Review and publish, which has no number and is never called Step 5.
- **Above the title** of a step: "Prepare product · Step n of 4".
- **The way back** names the step it goes to: "Back to Step 1: Check photos and documents". **The way out** is a different control and names the list the person came from: "Return to My Work", "Return to All products", or one group of My Work by its heading: "Return to “Sent back to you”". "Back" alone, "Cancel" and "Close" are not used for either.
- **A button names its outcome**, not the act of pressing: "Continue to general details", "Finish general details", "Continue to pictures", "Sell it at" with the shop's name. "Next", "OK", "Submit" and "Done" alone say nothing: "Next:" is followed by the thing itself, in the words of the step's list. A step has one dark button, and it is the next thing to do; none only while something is being read.
- **A button that is out of sight** is named at the foot of the screen: "Next, further down: Finish general details". A press there leads to it and does nothing else; where the button only opens something, its own words stand there and it opens. While the bar names a button, that button is light: one of the two is dark.
- **"Next: …"** is said by the dark button alone. A light button that opens another part of the same step says "Also in this step: Pictures in each shop".
- **A way past a question** says what it leaves out: "Continue without a checked text", "Go to pictures without choosing a shop". It is never the dark button.
- **Advised is never written as needed.** What stops nothing is called advice in its own sentence ("that is advice, and you can go on with fewer"), its line in a step's list says "advised", and it carries no "needed", "required" or "must". Search phrases are advice (D74). A line that applies only to some products says "if it applies".
- **A page that does not open for a login** says so with the page's name ("Products does not open for your login"), then for whom it is, in kinds of work first and roles between brackets, then whom to ask. Never "permission", "access denied" or the name of a record type. Its button names the page it leads to.
- **What customers asked for** is written in their own words between quotation marks, with how many wait and never who they are. "The goods are not here yet" is said only of a product without a stock item: nobody can have received it.
- **Unknown is said as unknown.** "Asking the till…", "The till could not be asked just now", "How this shop delivers is not known here": never "ready", "yes" or a green mark for something nobody has answered.
- **The state of a step is said in words** beside its number: Done, The product is here, Something is still open, Still to look at (filled in, and nobody has been there yet), Not started. Colour alone says nothing.
