// PIM Search Phrase list: paste many phrases at once, as a sheet or Google's keyword tools give them.

frappe.listview_settings["PIM Search Phrase"] = {
	onload(listview) {
		if (!frappe.model.can_create("PIM Search Phrase")) return;
		listview.page.add_inner_button(__("Paste many"), () => {
			const dialog = new frappe.ui.Dialog({
				title: __("Paste many phrases"),
				fields: [
					{ fieldname: "language", fieldtype: "Link", label: __("Language"), options: "Language", reqd: 1 },
					{ fieldname: "country", fieldtype: "Link", label: __("Country"), options: "Country", description: __("Leave it empty when the phrases are for every country.") },
					{ fieldname: "source", fieldtype: "Data", label: __("Where They Were Read"), reqd: 1, description: __("Such as Google Keyword Planner or the shop's own search box.") },
					{ fieldname: "read_on", fieldtype: "Date", label: __("Read On"), reqd: 1, default: frappe.datetime.get_today() },
					{ fieldname: "lines", fieldtype: "Small Text", label: __("Phrases"), reqd: 1, description: __("One on each line. Copied from a sheet, the phrase comes first and the searches a month after it.") },
				],
				primary_action_label: __("Add"),
				primary_action(values) {
					frappe.call({
						method: "cetech_pim.services.search_phrases.add_many",
						args: values,
						btn: dialog.get_primary_btn(),
						callback({ message }) {
							dialog.hide();
							let said = __("{0} added, {1} brought up to date.", [message.added, message.changed]);
							if (message.skipped) said += " " + __("Lines left out because they hold no phrase or are too long: {0}.", [message.skipped]);
							frappe.show_alert({ message: said, indicator: message.skipped ? "orange" : "green" }, 8);
							listview.refresh();
						},
					});
				},
			});
			dialog.show();
		});
	},
};
