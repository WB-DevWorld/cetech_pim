// Names in other languages, from the record that is named: a specification, a choice, a unit or
// an offer. The button opens the list of that record's names in other languages, where a new
// one starts with the record and French filled in. The server decides who may write one
// (cetech_pim.services.name_translations); this file only offers the way there.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimNameTranslations = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form && !root.pimNameTranslationsBound) {
		root.pimNameTranslationsBound = true;
		api.named.forEach(function (doctype) {
			root.frappe.ui.form.on(doctype, {
				refresh: function (frm) {
					root.pimNameTranslations.mount(frm);
				},
			});
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var DOCTYPE = "PIM Name Translation";
	var LABEL = "Names in other languages";
	var NAMED = ["PIM Attribute", "PIM Attribute Option", "UOM", "PIM Sellable Offer"];

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function desk() {
		var frappe = root.frappe;
		return {
			canRead: function (doctype) {
				return !!(frappe.model && frappe.model.can_read && frappe.model.can_read(doctype));
			},
			setRoute: function () {
				return frappe.set_route.apply(frappe, arguments);
			},
			routeOptions: function (options) {
				frappe.route_options = options;
			},
		};
	}

	function filtersFor(frm) {
		return { record_type: frm.doctype, record_name: frm.doc.name };
	}

	function mount(frm, services) {
		services = services || desk();
		if (!frm || !frm.doc || NAMED.indexOf(frm.doctype) === -1) return false;
		var isNew = typeof frm.is_new === "function" ? frm.is_new() : !!frm.doc.__islocal;
		if (isNew || !services.canRead(DOCTYPE)) return false;
		frm.add_custom_button(translate(LABEL), function () {
			open(frm, services);
		});
		return true;
	}

	function open(frm, services) {
		services = services || desk();
		// The list opens on this record's names; a new one made from it starts with the same record.
		services.routeOptions(filtersFor(frm));
		services.setRoute("List", DOCTYPE);
	}

	return {
		doctype: DOCTYPE,
		label: LABEL,
		named: NAMED,
		filtersFor: filtersFor,
		mount: mount,
		open: open,
		desk: desk,
	};
});
