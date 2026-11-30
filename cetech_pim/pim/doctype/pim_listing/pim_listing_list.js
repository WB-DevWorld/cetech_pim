frappe.listview_settings["PIM Listing"] = {
	onload(listview) {
		// Says why no action is offered when the ticked rows are in different stages.
		if (window.pimFormGuidance) window.pimFormGuidance.watchSelection(listview);
		// Keeps a step out of the Actions menu until the server has said the person may take it.
		if (window.pimFormGuidance) window.pimFormGuidance.guardStepMenu(listview);
		// A PIM Manager prepares the sealed copies of the ticked listings in one step.
		if (window.pimListingPrepare) window.pimListingPrepare.mount(listview);
	},
	add_fields: ["editorial_state", "approval_current", "product_approval_current", "listing_readiness"],
	get_indicator(doc) {
		if (doc.editorial_state === "Approved" && !cint(doc.approval_current)) {
			return [__("Approved, then changed"), "orange", "editorial_state,=,Approved|approval_current,=,0"];
		}
		if (cint(doc.approval_current) && !cint(doc.product_approval_current)) {
			return [
				__("Product approval stale"),
				"orange",
				"approval_current,=,1|product_approval_current,=,0",
			];
		}
		if (cint(doc.approval_current)) {
			return [__("Listing approved"), "green", "approval_current,=,1"];
		}
		if (doc.listing_readiness !== "Ready") {
			return [__("Listing not ready"), "red", "listing_readiness,=,Not Ready"];
		}
		return [__("Listing checks passed"), "blue", "listing_readiness,=,Ready"];
	},
};
