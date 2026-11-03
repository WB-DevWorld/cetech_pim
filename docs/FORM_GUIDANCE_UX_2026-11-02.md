# Concise PIM form guidance

## Problem and resulting behaviour

On the deployed 0.8.1 Product Model form, one blue introduction contains specification rules, saving explanations, the next workflow action, and every unavailable action. It pushes the product fields below a wall of text. Listing uses the same introduction mechanism.

The 0.8.2 candidate places a short next-step panel above the fields. Detailed review explanations are closed initially and can be opened with a keyboard or pointer. Specification requirements and entry help sit immediately before the specification table. If the framework locks editing, the panel explains the active workflow's editing role; it does not unlock the form. The native workflow notice remains visible.

New or unsaved work receives a saving instruction. Saved stale approval is still identified. Failed and partial reads remain explicit. An open help section survives a same-record panel refresh without carrying its state or summary focus to a different record or family. Older cached metadata receives a compact fallback until the browser reloads the updated metadata.

## Scope

- Starting source: `78bf8843e1678575bffbe36a2d0ec71b57f9391b`, tree `bc4a6c23cf4cbf00cc4a91f98521738427b9afb9`.
- Candidate app version: `0.8.2`.
- Product Model gains two HTML fields; Listing gains one HTML field. These hold presentation only. Existing field types, required flags, links, DocPerms, workflow definitions and data validation remain the same.
- The read-only guidance endpoint adds structured state/action/currentness values and retains its existing `lines` response. Saved-document reads still require permission. Actions are guidance derived from session roles; Frappe remains responsible for authorizing actual transitions.
- No installation, role assignment, test fixture, product edit, channel transmission or migration is performed by opening the guidance.
- Other product sections, catalogue-health findings, sidebar navigation and existing actions are retained. This is the first targeted form cleanup, not a redesign of every screen.

## Validation completed outside Frappe

On the prepared patch, Node 24.22.1 ran all JavaScript tests: **54 passed, 0 failed, 0 skipped**. The read-only presentation and endpoint contract tests ran under Python 3.12: **18 passed**. JavaScript syntax and patch whitespace checks passed.

Coverage includes delayed family/row responses, incomplete specification assessment, zero/false values, role-specific action guidance, unreadable saved records, dirty Listings, markup escaping, compact fallback, and disclosure state/focus. The Python contract tests isolate the actual endpoint function with fake Frappe services; they are not database or HTTP tests.

No real Frappe browser session, full Bench suite, metadata migration, image build or live deployment was run for 0.8.2 in that environment. These unit results do not establish staff acceptance or permission correctness in a real site.

## Complete validation on an isolated candidate

1. Keep the existing practice site and review/recovery projects intact. Create a separate candidate project and fresh volumes using the platform's current twelve-app image recipe. Preserve the exact eleven non-PIM apps and their existing base; change only the pinned PIM source to the eventual published 0.8.2 commit. Do not run `bench update` or upgrade moving upstream branches.
2. Run installation/metadata migration on that isolated candidate. Run the full PIM Bench suite there with the image's Python 3.14, plus the JavaScript tests. Do not enable tests or install fixtures on the public practice site.
3. Use the candidate's site-name URL so authenticated Socket.IO has matching Host and Origin. Keep Origin validation enabled. Reload the browser after metadata and asset refresh.
4. Check a new Product Model before and after selecting a family. Product identity fields should appear near the top. Missing specifications should be by the table. Expand/collapse help with mouse, Tab, Enter and Space. Check narrow and wide browser sizes and the Desk theme.
5. On a saved product, test Editor, Reviewer, Manager and a read-only account at their relevant workflow stages. Verify both allowed and denied actions. A Manager role must not silently become an Editor. Editing fields must still follow native permissions and workflow state.
6. Change family, answer/remove a specification, and navigate away while a response is pending. Confirm current guidance, unchanged input values, no invented placeholder rows, and no stale response replacing the new form. Check saved/dirty Listing guidance and a stale Approved record too.
7. Confirm JS/CSS responses, browser console, login, mounted assets, restart, one controlled worker job and authenticated realtime. Record results and any staff feedback. Publish only the image actually tested, then record its immutable registry digest and matching amd64 config id.

## Publication and deployment boundary

Application changes are confirmed only when the same accepted source commit is on both `janelove-tech/cetech_pim` and `WB-DevWorld/cetech_pim`. This patch was prepared without writing either repository because the current connector cannot read the personal mirror. Apply and publish it from the owner's canonical Windows checkout after checking the current refs and local work.

The deployed 0.8.1 image stays:

```text
ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:a2e5c3a21cacb92dc2ed7dd5fb9503c2dd189ceac8903f7654a61ca581909e0b
```

No 0.8.2 image digest exists in this change. Prepare a new reviewed deployment procedure for the new digest and version. The older cutover helper pins the previous image and app version; it is not an updater for this candidate. Do not copy JavaScript into running containers as a substitute for an image release.

The latest owner-run 0.8.1 live checker passed app versions, services, maintenance, scheduler flags, role configuration and one short-queue job. It reported zero enabled non-Administrator staff assignments for each PIM role. Authenticated live-browser realtime and staff workflow remain separate checks. This UI patch neither grants staff roles nor closes those acceptance items.
