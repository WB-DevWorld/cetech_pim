// The Value column of a specification line, and of a line under an item's Variant Values, as soon
// as the value is typed.
//
// That column is worked out by the PIM when the record is saved, so until 0.18.1 a line typed in
// its editor showed an empty Value until Save (team 1's pilot, A1 steps 3 and 7, 23 Nov 2026).
// Here the column is filled on the screen while the person types; the PIM still writes it again
// on save, so what is stored is always the PIM's own text. Nothing here saves or checks a value.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		var events = {};
		api.valueFields.forEach(function (fieldname) {
			events[fieldname] = function (frm, cdt, cdn) {
				api.refreshRow(root.frappe, cdt, cdn);
			};
		});
		// The value has its own box in the line's form, which only the pencil opened. Two staff members
		// saved a line without its number, because nothing showed where to type it (D62).
		events.attribute = function (frm, cdt, cdn) {
			api.openLine(frm, root.frappe.get_doc(cdt, cdn));
		};
		root.frappe.ui.form.on("PIM Product Attribute Value", events);
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
	var VALUE_FIELDS = [
		"attribute_data_type",
		"value_text",
		"value_long_text",
		"value_integer",
		"value_decimal",
		"value_boolean",
		"value_date",
		"value_option",
		"measurement_value",
		"measurement_uom",
		"value_link_name",
		"value_url",
	];

	function plainNumber(value) {
		if (value === null || value === undefined || value === "") return "";
		var number = Number(value);
		if (!isFinite(number)) return String(value);
		// 20.000000 reads 20, 0.50 reads 0.5, as the PIM writes it.
		return String(parseFloat(number.toFixed(6)));
	}

	// `names` holds what had to be looked up: the label of a choice and the short form of a unit.
	function shownValue(row, names) {
		names = names || {};
		var kind = row.attribute_data_type;
		if (kind === "Text") return row.value_text || "";
		if (kind === "Long Text") return row.value_long_text || "";
		if (kind === "Integer") return row.value_integer === null || row.value_integer === undefined ? "" : String(row.value_integer);
		if (kind === "Decimal") return plainNumber(row.value_decimal);
		if (kind === "Boolean") return row.value_boolean ? "Yes" : "No";
		if (kind === "Date") return row.value_date || "";
		if (kind === "Select" || kind === "Multi Select") return names.option || row.value_option || "";
		if (kind === "Measurement") {
			var number = plainNumber(row.measurement_value);
			if (number === "" && !row.measurement_uom) return "";
			return (number + " " + (names.unit || row.measurement_uom || "")).trim();
		}
		if (kind === "Link") return row.value_link_name || "";
		if (kind === "URL") return row.value_url || "";
		return "";
	}

	function refreshRow(frappe, cdt, cdn) {
		var row = frappe.get_doc(cdt, cdn);
		if (!row) return;
		var names = {};
		var waiting = [];
		if (row.value_option && (row.attribute_data_type === "Select" || row.attribute_data_type === "Multi Select")) {
			waiting.push(
				frappe.db.get_value("PIM Attribute Option", row.value_option, "option_label").then(function (r) {
					names.option = r && r.message && r.message.option_label;
				})
			);
		}
		if (row.measurement_uom && row.attribute_data_type === "Measurement") {
			waiting.push(
				frappe.db.get_value("UOM", row.measurement_uom, "symbol").then(function (r) {
					names.unit = r && r.message && r.message.symbol;
				})
			);
		}
		var write = function () {
			var text = shownValue(row, names).slice(0, 140);
			if ((row.display_value || "") !== text) {
				frappe.model.set_value(cdt, cdn, "display_value", text);
			}
		};
		if (!waiting.length) {
			write();
			return;
		}
		// A lookup the person may not make leaves the name as it is.
		Promise.all(
			waiting.map(function (promise) {
				return promise.catch(function () {});
			})
		).then(write);
	}

	function openLine(frm, row) {
		if (!row || !row.attribute) return;
		var table = frm.fields_dict[row.parentfield];
		var line = table && table.grid && table.grid.grid_rows_by_docname[row.name];
		if (line && !(line.grid_form && line.wrapper.hasClass("grid-row-open"))) line.toggle_view(true);
	}

	return {
		openLine: openLine,
		valueFields: VALUE_FIELDS,
		plainNumber: plainNumber,
		shownValue: shownValue,
		refreshRow: refreshRow,
	};
});
