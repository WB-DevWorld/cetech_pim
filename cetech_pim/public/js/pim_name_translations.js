// Names in other languages, from the record that is named: a specification, a choice, a unit or
// an offer. The button opens the list of that record's names in other languages, where a new
// one starts with the record and French filled in. The server decides who may write one
// (cetech_pim.services.name_translations); this file only offers the way there.
//
// On the name's own form and list, Name Of shows staff words (specification, choice, unit,
// offer) for the record types it stores, and the form says before saving that an offer's
// approved listings in that language will need approval again (checker's W28 and W29, 30 Nov 2026).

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
		root.frappe.ui.form.on(api.doctype, {
			refresh: function (frm) {
				root.pimNameTranslations.dressForm(frm);
			},
			record_type: function (frm) {
				root.pimNameTranslations.dressForm(frm);
			},
		});
	}
	if (root.frappe && root.frappe.listview_settings) {
		root.frappe.listview_settings[api.doctype] = api.listSettings;
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var DOCTYPE = "PIM Name Translation";
	var LABEL = "Names in other languages";
	var NAMED = ["PIM Attribute", "PIM Attribute Option", "UOM", "PIM Sellable Offer"];
	var OFFER = "PIM Sellable Offer";
	// The words of the staff guide for what Name Of stores.
	var KIND_WORDS = {
		"PIM Attribute": "Specification",
		"PIM Attribute Option": "Choice",
		UOM: "Unit",
		"PIM Sellable Offer": "Offer",
	};
	var OFFER_LINE =
		"This offer's approved listings in this language show this name: they need review and approval again after you save.";
	var OUT_OF_DATE_KEY = "listings_out_of_date";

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
			baseDescription: function (fieldname) {
				var meta = frappe.get_meta && frappe.get_meta(DOCTYPE);
				var fields = (meta && meta.fields) || [];
				for (var i = 0; i < fields.length; i++) {
					if (fields[i].fieldname === fieldname) return fields[i].description || "";
				}
				return "";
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

	// What Name Of stores stays the record type; what is shown is the staff word.
	function kindOptions() {
		return NAMED.map(function (doctype) {
			return { value: doctype, label: translate(KIND_WORDS[doctype]) };
		});
	}

	function kindWord(value) {
		return KIND_WORDS[value] ? translate(KIND_WORDS[value]) : value || "";
	}

	function dressForm(frm, services) {
		services = services || desk();
		if (!frm || !frm.doc || typeof frm.set_df_property !== "function") return false;
		frm.set_df_property("record_type", "options", kindOptions());
		var base = services.baseDescription("translated_name");
		var line = frm.doc.record_type === OFFER ? translate(OFFER_LINE) : "";
		frm.set_df_property("translated_name", "description", [base, line].filter(Boolean).join(" "));
		showOutOfDate(frm);
		return true;
	}

	// After a save that put approved listings out of date, the server sends which ones, in words
	// (cetech_pim.services.name_translations.listings_out_of_date_message, already escaped). It
	// comes with that save only; a fresh load of the record does not carry it.
	function showOutOfDate(frm) {
		if (typeof frm.set_intro !== "function") return false;
		var onload = frm.doc && frm.doc.__onload;
		var said = onload && typeof onload[OUT_OF_DATE_KEY] === "string" ? onload[OUT_OF_DATE_KEY] : "";
		if (said) {
			frm.set_intro(said, "orange");
			frm._pimOutOfDateShown = true;
			return true;
		}
		if (frm._pimOutOfDateShown) {
			frm.set_intro();
			frm._pimOutOfDateShown = false;
		}
		return false;
	}

	function escapeHtml(value) {
		return String(value === null || value === undefined ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	// The list's Name Of filter: the same words as the form. The chosen value is kept as it was.
	function dressFilter(listview) {
		var field = listview && listview.page && listview.page.fields_dict && listview.page.fields_dict.record_type;
		if (!field || !field.df || typeof field.set_options !== "function") return false;
		field.df.options = [{ value: "", label: "" }].concat(kindOptions());
		field.set_options();
		return true;
	}

	// The list: the Name Of column and its filter in the same words as the form.
	var listSettings = {
		formatters: {
			record_type: function (value) {
				return escapeHtml(kindWord(value));
			},
		},
		onload: dressFilter,
		refresh: dressFilter,
	};

	return {
		doctype: DOCTYPE,
		label: LABEL,
		named: NAMED,
		offerLine: OFFER_LINE,
		kindOptions: kindOptions,
		kindWord: kindWord,
		dressForm: dressForm,
		showOutOfDate: showOutOfDate,
		dressFilter: dressFilter,
		listSettings: listSettings,
		filtersFor: filtersFor,
		mount: mount,
		open: open,
		desk: desk,
	};
});
