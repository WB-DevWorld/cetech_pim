frappe.listview_settings["PIM Product Model"] = {
	onload(listview) {
		// The title, the empty list and its Add button in staff words (public/js/pim_list_words.js).
		if (window.pimListWords) window.pimListWords.dress(listview);
		// Says why no action is offered when the ticked rows are in different stages.
		if (window.pimFormGuidance) window.pimFormGuidance.watchSelection(listview);
		// Keeps a step out of the Actions menu until the server has said the person may take it.
		if (window.pimFormGuidance) window.pimFormGuidance.guardStepMenu(listview);
		// Menu: Import products from a sheet (public/js/pim_product_import.js, loaded by a hook).
		if (window.pimProductImport) window.pimProductImport.mount(listview);
		// Actions: Confirm Google categories; menu: Propose Google categories from the category map.
		if (window.pimGoogleCategory) window.pimGoogleCategory.mountList(listview);
		// Actions: Pictures in a shop (public/js/pim_shop_media_list.js).
		if (window.pimShopMediaList) window.pimShopMediaList.mount(listview);
		// Actions: Words for a place (public/js/pim_local_words_list.js).
		if (window.pimLocalWordsList) window.pimLocalWordsList.mount(listview);
		// Actions: Write proposals for the ticked products (public/js/pim_ai_writeup_list.js).
		if (window.pimAiWriteupList) window.pimAiWriteupList.mount(listview);
	},
	formatters: {
		// A bare number under a name says nothing.
		open_quality_issue_count(value) {
			return cint(value) ? __("{0} to look at", [cint(value)]) : __("Nothing to look at");
		},
	},
	add_fields: ["enabled", "editorial_state", "approval_current", "base_publication_readiness"],
	get_indicator(doc) {
		// Said here and not in a column of its own: a column of ticks says nothing on a phone.
		if (doc.enabled !== undefined && !cint(doc.enabled)) {
			return [__("Not in use"), "gray", "enabled,=,0"];
		}
		if (doc.editorial_state === "Approved" && !cint(doc.approval_current)) {
			return [__("Approved, then changed"), "orange", "editorial_state,=,Approved|approval_current,=,0"];
		}
		if (cint(doc.approval_current)) {
			return [__("Approved"), "green", "approval_current,=,1"];
		}
		const editorial = {
			Draft: [__("Draft"), "gray", "editorial_state,=,Draft"],
			Enrichment: [__("Enrichment"), "blue", "editorial_state,=,Enrichment"],
			"Ready for Review": [__("Ready for Review"), "orange", "editorial_state,=,Ready for Review"],
			Reviewed: [__("Reviewed"), "blue", "editorial_state,=,Reviewed"],
			Approved: [__("Approved"), "green", "editorial_state,=,Approved"],
		};
		if (editorial[doc.editorial_state]) {
			return editorial[doc.editorial_state];
		}
		if (doc.base_publication_readiness === "Ready") {
			return [__("Base catalogue ready"), "green", "base_publication_readiness,=,Ready"];
		}
		return [__("Incomplete"), "red", "base_publication_readiness,=,Not Ready"];
	},
};
