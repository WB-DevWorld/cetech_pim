// The choices of a specification, on the specification's own form (D62).
//
// They are records of their own (PIM Attribute Option), found under Setup, so staff who made a
// Select specification saw no place for its values (24 Dec 2026). Here the form lists them, and a
// PIM Manager adds several at once, one on each line. The server adds them and checks the rights.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Attribute", { refresh: api.refresh });
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.kind_setup.";

	function hasChoices(doc) {
		return doc.data_type === "Select" || doc.data_type === "Multi Select";
	}

	function choicesHtml(rows, esc, translate) {
		if (!rows.length) {
			return "<p>" + esc(translate("No choice yet. Staff cannot answer this until there is one.")) + "</p>";
		}
		return (
			"<p>" +
			rows
				.map(function (row) {
					var name = esc(row.option_label) + (row.enabled ? "" : " (" + esc(translate("switched off")) + ")");
					return '<a href="/desk/pim-attribute-option/' + encodeURIComponent(row.name) + '">' + name + "</a>";
				})
				.join(" · ") +
			"</p>"
		);
	}

	function refresh(frm) {
		if (frm.is_new() || !hasChoices(frm.doc)) return;
		var frappe = root.frappe;
		var name = frm.doc.name;
		frappe.call({ method: METHOD + "read_choices", type: "GET", args: { attribute: name } }).then(function (answer) {
			if (frm.doc.name !== name) return;
			frm.dashboard.add_section(choicesHtml(answer.message || [], frappe.utils.escape_html, root.__), root.__("Choices staff can pick"));
			frm.dashboard.show();
		});
		if (!frappe.user.has_role(["PIM Manager", "System Manager"])) return;
		frm.add_custom_button(root.__("Add choices"), function () {
			var dialog = new frappe.ui.Dialog({
				title: root.__("Add choices"),
				fields: [
					{
						fieldtype: "Small Text",
						fieldname: "labels",
						reqd: 1,
						label: root.__("One on each line, as customers should read it"),
					},
				],
				primary_action_label: root.__("Add"),
				primary_action: function (values) {
					dialog.disable_primary_action();
					frappe.call({ method: METHOD + "add_choices", type: "POST", args: { attribute: name, labels: values.labels } }).then(
						function (answer) {
							var added = (answer.message || {}).added || [];
							dialog.hide();
							frappe.show_alert({
								message: added.length ? root.__("Added: {0}", [frappe.utils.escape_html(added.join(", "))]) : root.__("They were there already"),
								indicator: "green",
							});
							frm.reload_doc();
						},
						function () {
							dialog.enable_primary_action();
						}
					);
				},
			});
			dialog.show();
		});
	}

	return { hasChoices: hasChoices, choicesHtml: choicesHtml, refresh: refresh };
});
