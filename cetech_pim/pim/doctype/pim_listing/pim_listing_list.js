frappe.listview_settings["PIM Listing"] = {
	get_indicator(doc) {
		if (doc.editorial_state === "Approved" && !cint(doc.approval_current)) {
			return [__("Approval Stale"), "orange", "editorial_state,=,Approved|approval_current,=,0"];
		}
		if (cint(doc.approval_current)) {
			return [__("Approved"), "green", "approval_current,=,1"];
		}
		if (doc.listing_readiness !== "Ready") {
			return [__("Not Ready"), "red", "listing_readiness,=,Not Ready"];
		}
		return [__("Ready"), "green", "listing_readiness,=,Ready"];
	},
};
