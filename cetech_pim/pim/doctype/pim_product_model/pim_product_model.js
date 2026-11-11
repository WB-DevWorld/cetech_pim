// Add a picture to a product in one step.
// The buttons upload the file as an attachment of this product and then ask the PIM to
// create the Media Asset and the placement. The person never handles a File record.
// Nothing here publishes anything, and nothing changes the file's privacy.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Model", {
			refresh: function (frm) {
				api.mount(frm, api.desk(root));
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var ADD_METHOD = "cetech_pim.services.media.add_product_picture";
	var GROUP = "Pictures";
	var MAIN = "primary_image";
	var OTHER = "alternate_image";
	var MAIN_LABEL = "Add main picture";
	var OTHER_LABEL = "Add another picture";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function desk(scope) {
		var frappe = scope.frappe;
		return {
			canCreate: function (doctype) {
				return !!(frappe.model && frappe.model.can_create && frappe.model.can_create(doctype));
			},
			count: function (doctype, filters) {
				return frappe.db.count(doctype, { filters: filters });
			},
			upload: function (options) {
				return new frappe.ui.FileUploader(options);
			},
			call: function (options) {
				return frappe.call(options);
			},
			alert: function (message) {
				frappe.show_alert({ message: message, indicator: "green" });
			},
			message: function (message) {
				frappe.msgprint(message);
			},
		};
	}

	function canShow(frm, services) {
		if (!frm || !frm.doc || !frm.doc.name) return false;
		if (typeof frm.is_new === "function" && frm.is_new()) return false;
		return services.canCreate("PIM Product Media") && services.canCreate("PIM Media Asset");
	}

	function addPicture(frm, services, role) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the picture."));
			return;
		}
		var product = frm.doc.name;
		services.upload({
			doctype: frm.doctype,
			docname: product,
			allow_multiple: false,
			restrictions: { allowed_file_types: ["image/*"] },
			on_success: function (file) {
				if (!file || !file.name) return;
				services.call({
					method: ADD_METHOD,
					args: { product_model: product, file: file.name, media_role: role },
					freeze: true,
					callback: function (response) {
						if (!response || !response.message) return;
						services.alert(translate("Picture added"));
						if (typeof frm.reload_doc === "function") frm.reload_doc();
					},
				});
			},
		});
	}

	function mount(frm, services) {
		if (!canShow(frm, services)) return;
		var product = frm.doc.name;
		frm.add_custom_button(
			translate(OTHER_LABEL),
			function () {
				addPicture(frm, services, OTHER);
			},
			translate(GROUP)
		);
		// The main picture is single: offer it only while the product has none.
		Promise.resolve(
			services.count("PIM Product Media", { product_model: product, media_role: MAIN, enabled: 1 })
		).then(function (count) {
			if (!frm.doc || frm.doc.name !== product || count) return;
			frm.add_custom_button(
				translate(MAIN_LABEL),
				function () {
					addPicture(frm, services, MAIN);
				},
				translate(GROUP)
			);
		});
	}

	return {
		addMethod: ADD_METHOD,
		group: GROUP,
		mainRole: MAIN,
		otherRole: OTHER,
		mainLabel: MAIN_LABEL,
		otherLabel: OTHER_LABEL,
		desk: desk,
		canShow: canShow,
		addPicture: addPicture,
		mount: mount,
	};
});
