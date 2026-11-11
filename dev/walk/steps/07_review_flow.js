// Product then listing through Editor -> Reviewer -> Manager.
const w = require("../lib");
const MODEL = process.env.WALK_MODEL || "total_tidli20668";
const LISTING = process.env.WALK_LISTING || "PIM-LIST-00001";
const TAG = process.env.WALK_TAG || "p9";
const VIS = ".page-container:not([style*='display: none'])";

async function guidance(page) {
	return page.evaluate(() => {
		const el = document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='pim_working_guidance']");
		return el ? el.innerText.trim().replace(/\s+/g, " ").slice(0, 500) : null;
	});
}

async function act(page, route, action, label) {
	await w.go(page, route);
	let st = await w.formState(page);
	w.note(page.role, `${label}: state=${st.state} canWrite=${st.canWrite} actions=${JSON.stringify(st.workflowActions)} guidance="${await guidance(page)}"`);
	await w.shot(page, `${TAG}_${label}_before_${action.replace(/\s+/g, "_").toLowerCase()}`);
	const ok = await w.clickWorkflow(page, action);
	const msgs = await w.messages(page, false);
	st = await w.formState(page);
	await w.shot(page, `${TAG}_${label}_after_${action.replace(/\s+/g, "_").toLowerCase()}`);
	await w.messages(page);
	w.note(page.role, `${label}: pressed "${action}" -> ${ok ? "state=" + st.state : "NOT AVAILABLE"}${msgs.length ? " messages=" + JSON.stringify(msgs) : ""}`);
	if (!ok) w.note(page.role, `STUCK ${label}: cannot ${action}`);
	return ok;
}

async function queues(page, tag) {
	await w.go(page, "/desk/product-information-management");
	const cards = await page.evaluate(() => [...document.querySelectorAll(".number-widget-box, .widget.number-widget-box")].map((c) => c.innerText.trim().replace(/\s+/g, " ")));
	w.note(page.role, "workspace cards: " + JSON.stringify(cards));
	await w.shot(page, `${TAG}_${tag}_workspace`);
}

(async () => {
	const productRoute = `/desk/pim-product-model/${MODEL}`;
	const listingRoute = `/desk/pim-listing/${LISTING}`;

	// ---- Editor
	let s = await w.open("editor");
	await act(s.page, productRoute, "Begin Enrichment", "product");
	await act(s.page, productRoute, "Submit for Review", "product");
	await w.go(s.page, listingRoute);
	w.note("editor", "listing readiness now: " + JSON.stringify(await s.page.evaluate(() => ({ readiness: cur_frm.doc.listing_readiness, blocking: cur_frm.doc.blocking_issue_count, summary: cur_frm.doc.readiness_summary }))));
	await act(s.page, listingRoute, "Begin Enrichment", "listing");
	await act(s.page, listingRoute, "Submit for Review", "listing");
	// can the editor still change the product while it waits for review?
	await w.go(s.page, productRoute);
	const edSt = await w.formState(s.page);
	w.note("editor", `product while Ready for Review: canWrite=${edSt.canWrite} readOnlyForm=${await s.page.evaluate(() => cur_frm.is_form_read_only ? cur_frm.is_form_read_only() : null)} actions=${JSON.stringify(edSt.workflowActions)}`);
	await s.browser.close();

	// ---- Reviewer
	s = await w.open("reviewer");
	await queues(s.page, "reviewer");
	await w.go(s.page, "/desk/query-report/Product Review Queue");
	await w.settle(s.page, 1500);
	await w.shot(s.page, `${TAG}_reviewer_product_review_queue`);
	const rows = await s.page.evaluate(() => [...document.querySelectorAll(".dt-row:not(.dt-row-header) .dt-cell__content")].map((c) => c.innerText.trim()).filter(Boolean).slice(0, 30));
	w.note("reviewer", "product review queue rows: " + JSON.stringify(rows));
	await w.go(s.page, "/desk/pim-listing");
	await w.shot(s.page, `${TAG}_reviewer_listing_list`);
	await act(s.page, productRoute, "Mark Reviewed", "product");
	await act(s.page, listingRoute, "Mark Reviewed", "listing");
	await s.browser.close();

	// ---- Manager
	s = await w.open("manager");
	await queues(s.page, "manager");
	await act(s.page, productRoute, "Approve", "product");
	await act(s.page, listingRoute, "Approve", "listing");
	await w.go(s.page, productRoute);
	w.note("manager", "product after approval: " + JSON.stringify(await s.page.evaluate(() => ({ state: cur_frm.doc.editorial_state, approval_current: cur_frm.doc.approval_current, approved_by: cur_frm.doc.approved_by, reviewed_by: cur_frm.doc.reviewed_by, revision: cur_frm.doc.editorial_revision, approved_revision: cur_frm.doc.approved_revision }))));
	await w.go(s.page, listingRoute);
	w.note("manager", "listing after approval: " + JSON.stringify(await s.page.evaluate(() => ({ state: cur_frm.doc.editorial_state, approval_current: cur_frm.doc.approval_current, approved_by: cur_frm.doc.approved_by, reviewed_by: cur_frm.doc.reviewed_by, readiness: cur_frm.doc.listing_readiness, summary: cur_frm.doc.readiness_summary }))) + ` guidance="${await guidance(s.page)}"`);
	await w.shot(s.page, `${TAG}_manager_listing_approved`);
	const buttons = await s.page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .page-actions button, .page-container:not([style*='display: none']) .form-inner-toolbar button")].filter((b) => b.offsetParent).map((b) => b.innerText.trim()).filter(Boolean));
	w.note("manager", "listing form buttons: " + JSON.stringify(buttons));
	await w.go(s.page, "/desk/pim-listing");
	await w.shot(s.page, `${TAG}_manager_listing_list`);
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
