// Product form helpers: add a picture in one step, add several items in one table,
// and list all of the product's offers on a sales surface in one step.
//
// Pictures:
// The buttons upload the file as an attachment of this product and then ask the PIM to
// create the Media Asset and the placement. The person never handles a File record.
// The product's pictures are shown in a strip at the top of the page; whoever may change
// them can remove one there, and replace the main picture from the Pictures menu.
// Documents (a manual, a datasheet, a safety data sheet, a certificate) are added the same
// way from the Documents menu, as a PDF, and are listed under the pictures.
// Nothing here publishes anything, and nothing changes the file's privacy.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Model", {
			// Frappe runs `setup` once for the form, before the page is first drawn.
			setup: function (frm) {
				api.guardAttachments(frm);
			},
			refresh: function (frm) {
				api.mount(frm, api.desk(root));
				api.mountPictures(frm, api.desk(root));
				api.mountDocuments(frm, api.desk(root));
				api.mountItems(frm, api.desk(root));
				api.lockAttachments(frm);
				// The same product on one page, in fewer and plainer boxes (D36).
				if (!frm.is_new()) {
					frm.add_custom_button(root.__("Open the simple page"), function () {
						root.frappe.set_route("pim-home", "product", frm.doc.name);
					});
				}
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var ADD_METHOD = "cetech_pim.services.media.add_product_picture";
	var GROUP = "Pictures";
	var MAIN = "primary_image";
	var OTHER = "alternate_image";
	var MAIN_LABEL = "Add main picture";
	var OTHER_LABEL = "Add more pictures";
	var KIND_LABEL = "Add pictures of another kind";
	var REPLACE_LABEL = "Replace main picture";
	var REPLACE_METHOD = "cetech_pim.services.media.replace_main_picture";
	var REMOVE_METHOD = "cetech_pim.services.media.remove_product_picture";
	var PICTURES_METHOD = "cetech_pim.services.media.product_pictures";
	var DOCUMENTS_GROUP = "Documents and videos";
	var VIDEO_LABEL = "Add a video";
	// Proof that customers never see (services/private_papers.py).
	var PAPERS_LABEL = "Private papers";
	var PRIVATE_PAPER = "PIM Private Paper";
	var ADD_VIDEO_METHOD = "cetech_pim.services.media.add_product_video";
	var DOCUMENT_LABEL = "Add a document";
	var DOCUMENTS_METHOD = "cetech_pim.services.media.product_documents";
	var ADD_DOCUMENT_METHOD = "cetech_pim.services.media.add_product_document";
	var REMOVE_DOCUMENT_METHOD = "cetech_pim.services.media.remove_product_document";
	var USE_DOCUMENT_LABEL = "Use a document already in the PIM";
	var USE_DOCUMENT_METHOD = "cetech_pim.services.media.use_product_document";
	var TABLE_METHOD = "cetech_pim.services.bulk_items.read_item_table";
	var ITEMS_METHOD = "cetech_pim.services.bulk_items.create_items";
	var LISTINGS_METHOD = "cetech_pim.services.bulk_items.create_listings";
	var ITEM_QUERY = "cetech_pim.services.sku.item_link_query";
	var UNIT_QUERY = "cetech_pim.services.attributes.unit_query";
	var ITEMS_GROUP = "Items";
	var ITEMS_LABEL = "Add several items";
	var LISTINGS_LABEL = "Add listings for all offers";
	var OFFERS_METHOD = "cetech_pim.services.bulk_items.create_offers";
	var OFFERS_LABEL = "Add an offer to each item";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	// Send each picture as it is. Frappe's uploader marks every picture over 200 KB to be shrunk to
	// at most 1024 by 768 (FileUploader.vue, `optimize`), and the site then keeps only the small
	// file: a 3000 by 4000 photo was kept as 576 by 768, too small for a shop or for Google.
	// The uploader has no option for this, so the mark is taken off as the upload starts.
	function keepOriginals(uploader) {
		var send = uploader.upload_files;
		uploader.upload_files = function () {
			((uploader.uploader && uploader.uploader.files) || []).forEach(function (file) {
				file.optimize = false;
			});
			return send.apply(uploader, arguments);
		};
		return uploader;
	}

	function desk(scope) {
		var frappe = scope.frappe;
		return {
			canCreate: function (doctype) {
				return !!(frappe.model && frappe.model.can_create && frappe.model.can_create(doctype));
			},
			canRead: function (doctype) {
				return !!(frappe.model && frappe.model.can_read && frappe.model.can_read(doctype));
			},
			// The list of a record type, for this product alone. What is added there is this product's.
			openList: function (doctype, product) {
				frappe.route_options = { product_model: product };
				frappe.set_route("List", doctype);
			},
			count: function (doctype, filters) {
				return frappe.db.count(doctype, { filters: filters });
			},
			upload: function (options) {
				return keepOriginals(new frappe.ui.FileUploader(options));
			},
			call: function (options) {
				return frappe.call(options);
			},
			// Green for something done; "blue" for a plain notice where nothing was changed.
			alert: function (message, indicator) {
				frappe.show_alert({ message: message, indicator: indicator || "green" });
			},
			message: function (message) {
				frappe.msgprint(message);
			},
			dialog: function (options) {
				return new frappe.ui.Dialog(options);
			},
			confirm: function (message, yes) {
				frappe.confirm(message, yes);
			},
			// The records a person may pick, for a box that takes several.
			linkOptions: function (doctype, text) {
				return frappe.db.get_link_options(doctype, text || "");
			},
			// A section at the top of the form. Frappe removes it on every refresh. `key` names the
			// section: one drawn before under the same key is taken away first, so it is never there twice.
			section: function (frm, html, label, key) {
				if (!frm.dashboard || typeof frm.dashboard.add_section !== "function") return null;
				var parent = frm.dashboard.parent;
				if (key && parent && typeof parent.find === "function") parent.find("." + key).remove();
				var body = frm.dashboard.add_section(html, label);
				if (key && body && typeof body.parent === "function") body.parent().addClass(key);
				if (typeof frm.dashboard.show === "function") frm.dashboard.show();
				return body;
			},
		};
	}

	function escapeHtml(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;");
	}

	// ---- Several items in one table -------------------------------------------------------

	// One column for the ERPNext Item, then one for each thing the product's items differ by.
	// A measurement takes two: the number and its unit. `mayMake`: the PIM makes the Item of a
	// line that leaves it empty (PIM Settings, and only for someone it does that for).
	function itemColumns(dimensions, mayMake) {
		var columns = [
			{
				fieldname: "erp_item",
				fieldtype: "Link",
				options: "Item",
				label: translate("ERPNext Item"),
				reqd: mayMake ? 0 : 1,
				in_list_view: 1,
				columns: 3,
				get_query: function () {
					return { query: ITEM_QUERY };
				},
			},
		];
		(dimensions || []).forEach(function (dimension) {
			if (!dimension || !dimension.in_table) return;
			var column = {
				fieldname: "v_" + dimension.attribute,
				label: dimension.attribute_name,
				in_list_view: 1,
				columns: 2,
			};
			if (dimension.data_type === "Select") {
				column.fieldtype = "Link";
				column.options = "PIM Attribute Option";
				column.get_query = function () {
					return { filters: { attribute: dimension.attribute, enabled: 1 } };
				};
			} else if (dimension.data_type === "Measurement") {
				column.fieldtype = "Float";
				column.columns = 1;
			} else if (dimension.data_type === "Integer") {
				column.fieldtype = "Int";
				column.columns = 1;
			} else if (dimension.data_type === "Decimal") {
				column.fieldtype = "Float";
				column.columns = 1;
			} else if (dimension.data_type === "Boolean") {
				column.fieldtype = "Check";
				column.columns = 1;
			} else {
				column.fieldtype = "Data";
			}
			columns.push(column);
			if (dimension.data_type === "Measurement") {
				columns.push({
					fieldname: "u_" + dimension.attribute,
					fieldtype: "Link",
					options: "UOM",
					label: dimension.attribute_name + " " + translate("unit"),
					in_list_view: 1,
					columns: 1,
					default: (dimension.units && dimension.units[0]) || "",
					get_query: function () {
						return { query: UNIT_QUERY, filters: { attribute: dimension.attribute } };
					},
				});
			}
		});
		return columns;
	}

	// A line counts when it names an ERPNext Item. Where the PIM makes Items it also counts
	// when anything else is filled in; a tick box left unticked is not something filled in.
	function isFilled(row, dimensions, mayMake) {
		if (!row) return false;
		if (row.erp_item) return true;
		if (!mayMake) return false;
		return (dimensions || []).some(function (dimension) {
			if (!dimension || !dimension.in_table) return false;
			var value = row["v_" + dimension.attribute];
			if (dimension.data_type === "Boolean") return !!value;
			return !(value === undefined || value === null || value === "");
		});
	}

	// What is sent for each filled line: the Item and its values by attribute.
	function itemPayload(rows, dimensions, mayMake) {
		return (rows || [])
			.filter(function (row) {
				return isFilled(row, dimensions, mayMake);
			})
			.map(function (row) {
				var values = {};
				(dimensions || []).forEach(function (dimension) {
					if (!dimension || !dimension.in_table) return;
					var value = row["v_" + dimension.attribute];
					var empty = value === undefined || value === null || value === "";
					if (dimension.data_type === "Boolean") {
						values[dimension.attribute] = value ? 1 : 0;
					} else if (dimension.data_type === "Measurement") {
						if (!empty) {
							var unit = row["u_" + dimension.attribute] || (dimension.units && dimension.units[0]) || "";
							values[dimension.attribute] = { value: value, uom: unit };
						}
					} else if (!empty) {
						values[dimension.attribute] = value;
					}
				});
				return { erp_item: row.erp_item || "", values: values };
			});
	}

	// The lines that were not saved, so the person can correct just those.
	function failedSource(rows, results, dimensions, mayMake) {
		var filled = (rows || []).filter(function (row) {
			return isFilled(row, dimensions, mayMake);
		});
		var failed = {};
		(results || []).forEach(function (result) {
			if (result && !result.ok) failed[result.row] = true;
		});
		return filled.filter(function (row, index) {
			return failed[index + 1];
		});
	}

	// A refused line without an Item is named by its place in the table as it now stands:
	// the lines that were saved have left it, so the place it was sent from says nothing.
	function relabelled(outcome, kept) {
		var position = 0;
		var rows = ((outcome && outcome.rows) || []).map(function (row) {
			if (!row || row.ok) return row;
			var line = (kept || [])[position];
			position += 1;
			if (!line || line.erp_item) return row;
			return Object.assign({}, row, { label: translate("Line") + " " + position });
		});
		return Object.assign({}, outcome, { rows: rows });
	}

	function resultHtml(outcome, noun) {
		var rows = (outcome && outcome.rows) || [];
		var parts = [];
		var created = (outcome && outcome.created) || 0;
		var skipped = (outcome && outcome.skipped) || 0;
		var failed = (outcome && outcome.failed) || 0;
		// `noun` is the plural: "items", "listings". One of them is written without its last letter.
		var one = String(noun).replace(/s$/, "");
		var summary = created + " " + translate(created === 1 ? one : noun) + " " + translate("added") + ".";
		if (skipped) {
			summary += " " + skipped + " " + translate(skipped === 1 ? "was already there" : "were already there") + ".";
		}
		if (failed) {
			summary +=
				" " +
				failed +
				" " +
				translate(failed === 1 ? "was not added; the reason is below" : "were not added; the reasons are below") +
				".";
		}
		parts.push("<p><strong>" + escapeHtml(summary) + "</strong></p>");
		var problems = rows.filter(function (row) {
			return row && !row.ok;
		});
		if (problems.length) {
			parts.push("<ul>");
			problems.forEach(function (row) {
				parts.push("<li><strong>" + escapeHtml(row.label || translate("Line") + " " + row.row) + ":</strong> " + escapeHtml(row.message) + "</li>");
			});
			parts.push("</ul>");
		}
		return parts.join("");
	}

	function introHtml(info) {
		var dimensions = (info && info.dimensions) || [];
		var inside = dimensions
			.filter(function (dimension) {
				return dimension.in_table;
			})
			.map(function (dimension) {
				return dimension.attribute_name;
			});
		var outside = dimensions
			.filter(function (dimension) {
				return !dimension.in_table;
			})
			.map(function (dimension) {
				return dimension.attribute_name;
			});
		var text = translate("One line for each item. Pick its ERPNext Item");
		text += inside.length ? " " + translate("and enter its") + " " + inside.join(", ") + "." : ".";
		if (info && info.may_make_items && inside.length) {
			text += " " + translate("Leave ERPNext Item empty on a line and the PIM makes the Item for it");
			text += info.new_item_stock_uom
				? ", " + translate("with the stock unit") + " " + info.new_item_stock_uom + "."
				: ".";
		}
		if (outside.length) {
			text += " " + outside.join(", ") + " " + translate("cannot be entered here; enter it on each item's SKU form afterwards.");
		}
		text += " " + translate("A line that breaks a rule is not saved and stays here with the reason.");
		return '<p class="text-muted">' + escapeHtml(text) + "</p>";
	}

	function openItems(frm, services) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add its items."));
			return;
		}
		var product = frm.doc.name;
		services.call({
			method: TABLE_METHOD,
			args: { product_model: product },
			callback: function (response) {
				var info = response && response.message;
				if (!info) return;
				var dimensions = info.dimensions || [];
				var mayMake = !!info.may_make_items;
				var data = [];
				var dialog = services.dialog({
					title: translate(ITEMS_LABEL),
					size: "extra-large",
					fields: [
						{ fieldtype: "HTML", fieldname: "intro", options: introHtml(info) },
						{
							fieldtype: "Table",
							fieldname: "items",
							label: translate("Items"),
							cannot_add_rows: false,
							in_place_edit: true,
							data: data,
							get_data: function () {
								return data;
							},
							fields: itemColumns(dimensions, mayMake),
						},
						{
							fieldtype: "Data",
							fieldname: "offer_label",
							label: translate("Also add an offer for one unit of each item, called"),
							description: translate("For example 1 piece or 1 bucket. Leave empty to add no offers."),
							hidden: info.can_create_offers ? 0 : 1,
						},
						{ fieldtype: "HTML", fieldname: "result" },
					],
					primary_action_label: translate("Create items"),
					primary_action: function (values) {
						var source = (values && values.items) || data;
						var rows = itemPayload(source, dimensions, mayMake);
						if (!rows.length) {
							services.message(
								translate(
									mayMake
										? "Add at least one line. Pick its ERPNext Item, or leave that box empty and fill the other columns: the PIM then makes the Item."
										: "Add at least one line with an ERPNext Item."
								)
							);
							return;
						}
						services.call({
							method: ITEMS_METHOD,
							args: { product_model: product, rows: rows, offer_label: (values && values.offer_label) || "" },
							freeze: true,
							callback: function (answer) {
								var outcome = answer && answer.message;
								if (!outcome) return;
								if (!outcome.failed) {
									dialog.hide();
									if (outcome.without_offer) {
										services.message(withoutOfferText(outcome.created, outcome.without_offer));
									} else {
										services.alert(
											outcome.created + " " + translate(outcome.created === 1 ? "item added" : "items added")
										);
									}
									if (typeof frm.reload_doc === "function") frm.reload_doc();
									return;
								}
								var kept = failedSource(source, outcome.rows, dimensions, mayMake);
								data.length = 0;
								kept.forEach(function (row) {
									data.push(row);
								});
								var grid = dialog.fields_dict && dialog.fields_dict.items && dialog.fields_dict.items.grid;
								if (grid && typeof grid.refresh === "function") grid.refresh();
								var result = dialog.fields_dict && dialog.fields_dict.result;
								if (result && result.$wrapper) {
									result.$wrapper.html(resultHtml(relabelled(outcome, kept), "items"));
								}
								if (outcome.created && typeof frm.reload_doc === "function") frm.reload_doc();
							},
						});
					},
				});
				dialog.show();
			},
		});
	}

	// Items saved with the offer box left empty cannot be listed until they have an offer.
	function withoutOfferText(created, withoutOffer) {
		var text = created + " " + translate(created === 1 ? "item added" : "items added") + ". ";
		if (withoutOffer === created) {
			text += translate(
				created === 1
					? "It has no offer yet, so it cannot be listed."
					: "They have no offer yet, so they cannot be listed."
			);
		} else {
			text +=
				withoutOffer +
				" " +
				translate(
					withoutOffer === 1
						? "of them has no offer yet, so it cannot be listed."
						: "of them have no offer yet, so they cannot be listed."
				);
		}
		return (
			text +
			" " +
			translate(
				withoutOffer === 1
					? "Give it one with Items > Add an offer to each item."
					: "Give them one with Items > Add an offer to each item."
			)
		);
	}

	function openOffers(frm, services) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the offers."));
			return;
		}
		var product = frm.doc.name;
		var dialog = services.dialog({
			title: translate(OFFERS_LABEL),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "intro",
					options:
						'<p class="text-muted">' +
						escapeHtml(translate("Every item of this product that has no offer for one unit gets one, with the name you give here. Items that already have one are left as they are.")) +
						"</p>",
				},
				{
					fieldtype: "Data",
					fieldname: "offer_label",
					label: translate("Offer name"),
					reqd: 1,
					description: translate("For example 1 piece or 1 bucket. Customers see this name."),
				},
				{ fieldtype: "HTML", fieldname: "result" },
			],
			primary_action_label: translate("Add offers"),
			primary_action: function (values) {
				var label = ((values && values.offer_label) || "").trim();
				if (!label) {
					services.message(translate("Give the offer a name, for example 1 piece or 1 bucket."));
					return;
				}
				services.call({
					method: OFFERS_METHOD,
					args: { product_model: product, offer_label: label },
					freeze: true,
					callback: function (answer) {
						var outcome = answer && answer.message;
						if (!outcome) return;
						if (outcome.failed) {
							var result = dialog.fields_dict && dialog.fields_dict.result;
							if (result && result.$wrapper) result.$wrapper.html(resultHtml(outcome, "offers"));
						} else if (!outcome.created && outcome.skipped) {
							// Nothing was done, so no green tick of success.
							dialog.hide();
							services.alert(translate("No offer added: every item already has one for one unit."), "blue");
						} else {
							dialog.hide();
							var text = outcome.created + " " + translate(outcome.created === 1 ? "offer added" : "offers added");
							if (outcome.skipped) {
								text +=
									", " +
									outcome.skipped +
									" " +
									translate(outcome.skipped === 1 ? "item already had one" : "items already had one");
							}
							services.alert(text);
						}
						if (outcome.created && typeof frm.reload_doc === "function") frm.reload_doc();
					},
				});
			},
		});
		dialog.show();
	}

	function openListings(frm, services) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add its listings."));
			return;
		}
		var product = frm.doc.name;
		var dialog = services.dialog({
			title: translate(LISTINGS_LABEL),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "intro",
					options:
						'<p class="text-muted">' +
						escapeHtml(translate("Adds one listing for every enabled offer of this product on each sales surface you choose, where it has none yet. Each listing still goes through review on its own.")) +
						"</p>",
				},
				{
					fieldtype: "MultiSelectList",
					fieldname: "sales_surfaces",
					label: translate("Sales Surfaces"),
					reqd: 1,
					description: translate("Choose every place these offers are sold, for example the web store and the shop counter."),
					get_data: function (text) {
						return services.linkOptions("PIM Sales Surface", text);
					},
				},
				{
					fieldtype: "Link",
					fieldname: "locale",
					options: "Language",
					label: translate("Language"),
					description: translate("Leave empty for the catalogue's main language."),
				},
			],
			primary_action_label: translate("Create listings"),
			primary_action: function (values) {
				var surfaces = ((values && values.sales_surfaces) || []).filter(Boolean);
				if (!surfaces.length) {
					services.message(translate("Choose at least one sales surface."));
					return;
				}
				services.call({
					method: LISTINGS_METHOD,
					args: { product_model: product, sales_surfaces: surfaces, locale: values.locale || "" },
					freeze: true,
					callback: function (answer) {
						var outcome = answer && answer.message;
						if (!outcome) return;
						dialog.hide();
						if (outcome.failed) services.message(resultHtml(outcome, "listings"));
						else {
							var text =
								outcome.created + " " + translate(outcome.created === 1 ? "listing added" : "listings added");
							if (outcome.skipped) {
								text +=
									", " +
									outcome.skipped +
									" " +
									translate(outcome.skipped === 1 ? "was already there" : "were already there");
							}
							services.alert(text);
						}
						if (typeof frm.reload_doc === "function") frm.reload_doc();
					},
				});
			},
		});
		dialog.show();
	}

	function mountItems(frm, services) {
		if (!frm || !frm.doc || !frm.doc.name) return;
		if (typeof frm.is_new === "function" && frm.is_new()) return;
		if (services.canCreate("PIM SKU")) {
			frm.add_custom_button(
				translate(ITEMS_LABEL),
				function () {
					openItems(frm, services);
				},
				translate(ITEMS_GROUP)
			);
		}
		if (services.canCreate("PIM Sellable Offer")) {
			frm.add_custom_button(
				translate(OFFERS_LABEL),
				function () {
					openOffers(frm, services);
				},
				translate(ITEMS_GROUP)
			);
		}
		if (services.canCreate("PIM Listing")) {
			frm.add_custom_button(
				translate(LISTINGS_LABEL),
				function () {
					openListings(frm, services);
				},
				translate(ITEMS_GROUP)
			);
		}
	}

	// Pictures, documents and videos change only while the product is open for work, as its
	// fields do: in Draft or Enrichment. The server refuses the rest (0.18.3).
	var OPEN_STATES = ["", "Draft", "Enrichment"];

	function isOpen(frm) {
		return OPEN_STATES.indexOf((frm && frm.doc && frm.doc.editorial_state) || "") !== -1;
	}

	// The remove mark and the "+" from the very first drawing of the list (remove mark: checker, live
	// site, 4 and 5 Dec 2026; "+": seen when both lock branches were tried together, 5 Dec 2026).
	// Each time Frappe draws the page it makes a new side panel and a new list of attachments
	// (`render_form`: `new Sidebar(...).make()`, whose `make_attachments` sets `frm.attachments`) and
	// draws the list at once, before any `refresh` of this page runs: the list's own `refresh` shows
	// the "+" and asks for each file's remove mark, both on the right to change the record. The
	// page's refresh waits for the server calls of the scripts before it, so on a locked product the
	// mark, and then the "+", stood for a moment before `lockAttachments` below took them away. From
	// `setup`, which Frappe runs once for the form before the page is first drawn, each new list gets
	// the lock the moment Frappe hands it to the form, so neither is drawn while the product is locked.
	function guardAttachments(frm) {
		if (!frm || frm.__pim_attachments_guard) return false;
		var current = frm.attachments;
		Object.defineProperty(frm, "attachments", {
			configurable: true,
			enumerable: true,
			get: function () {
				return current;
			},
			set: function (attachments) {
				current = attachments;
				lockList(frm, attachments);
			},
		});
		frm.__pim_attachments_guard = true;
		lockList(frm, current);
		return true;
	}

	// The list of attachments in the side panel offers a remove mark on each file to whoever may
	// change the record (Frappe's `can_delete_attachment`, in `form/sidebar/attachments.js`). A
	// workflow stage that locks the product does not take that right away, so the mark stayed on its
	// picture files after it was sent for review (checker, 4 Dec 2026). The mark now follows the same
	// lock as the Pictures and Documents menus; the server refuses the rest (0.20.2).
	// The "+" that adds a file is shown by Frappe on the same right, in the list's `refresh`. It is
	// taken away after each of those refreshes while the product is not open; a file dropped on the
	// page, or a "+" left on a page opened before the product was sent, is refused by the server.
	// Each list gets the lock once, from `setup` (above) or from the page's refresh, whichever comes
	// first.
	function lockList(frm, attachments) {
		if (!attachments || typeof attachments.can_delete_attachment !== "function") return false;
		if (!attachments.__pim_lock) {
			var frappeRule = attachments.can_delete_attachment;
			attachments.can_delete_attachment = function () {
				return isOpen(frm) && !!frappeRule.apply(this, arguments);
			};
			var frappeRefresh = attachments.refresh;
			if (typeof frappeRefresh === "function") {
				attachments.refresh = function () {
					var result = frappeRefresh.apply(this, arguments);
					hideAddButton(this, frm);
					return result;
				};
			}
			attachments.__pim_lock = true;
		}
		return true;
	}

	function lockAttachments(frm) {
		var attachments = frm && frm.attachments;
		if (!lockList(frm, attachments)) return false;
		if (typeof attachments.refresh === "function") attachments.refresh();
		return true;
	}

	function hideAddButton(attachments, frm) {
		if (isOpen(frm)) return;
		var wrapper = attachments && attachments.add_attachment_wrapper;
		if (!wrapper || typeof wrapper.find !== "function") return;
		var button = wrapper.find(".add-attachment-btn");
		if (button && typeof button.toggle === "function") button.toggle(false);
	}

	function canShow(frm, services) {
		if (!frm || !frm.doc || !frm.doc.name) return false;
		if (typeof frm.is_new === "function" && frm.is_new()) return false;
		if (!isOpen(frm)) return false;
		return services.canCreate("PIM Product Media") && services.canCreate("PIM Media Asset");
	}

	function addPicture(frm, services, role) {
		// The main picture is one file. Other pictures can be chosen several at a time.
		uploadPicture(frm, services, ADD_METHOD, { media_role: role }, "Picture added", role !== MAIN);
	}

	// The packaging, the product in use, a drawing with measurements: ask which, then take the files.
	function addPictureOfKind(frm, services, kinds) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the picture."));
			return;
		}
		var dialog = services.dialog({
			title: translate(KIND_LABEL),
			fields: [
				{
					fieldtype: "Select",
					fieldname: "media_role",
					label: translate("What the pictures show"),
					reqd: 1,
					// An empty first line, so that no kind is taken without being chosen.
					options: [{ label: "", value: "" }].concat(
						(kinds || []).map(function (kind) {
							return { label: kind.name, value: kind.media_role };
						})
					),
					description: translate(
						"Choose the kind, then choose the files. Several files can be chosen at once; all of them get this kind."
					),
				},
			],
			primary_action_label: translate("Choose the files"),
			primary_action: function (values) {
				var role = values && values.media_role;
				if (!role) return;
				dialog.hide();
				addPicture(frm, services, role);
			},
		});
		dialog.show();
	}

	function replaceMainPicture(frm, services) {
		uploadPicture(frm, services, REPLACE_METHOD, {}, "Main picture replaced", false);
	}

	function uploadPicture(frm, services, method, extra, done, several) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the picture."));
			return;
		}
		var product = frm.doc.name;
		// Files are placed one after the other: two placements on one product at the same
		// moment get in each other's way on the server. The page says how many were added,
		// and reloads, once none is left.
		var arrived = [];
		var busy = false;
		var added = 0;
		function placeNext() {
			if (busy) return;
			var file = arrived.shift();
			if (!file) {
				if (!added) return;
				services.alert(added === 1 ? translate(done) : added + " " + translate("pictures added"));
				added = 0;
				if (typeof frm.reload_doc === "function") frm.reload_doc();
				return;
			}
			var args = { product_model: product, file: file };
			Object.keys(extra || {}).forEach(function (key) {
				args[key] = extra[key];
			});
			busy = true;
			services.call({
				method: method,
				args: args,
				freeze: true,
				callback: function (response) {
					if (response && response.message) added += 1;
				},
				// Runs after the answer, also when the picture was refused.
				always: function () {
					busy = false;
					placeNext();
				},
			});
		}
		services.upload({
			doctype: frm.doctype,
			docname: product,
			allow_multiple: !!several,
			// No "Optimize" box: a picture is kept as it was given (keepOriginals).
			allow_toggle_optimize: false,
			restrictions: { allowed_file_types: ["image/*"] },
			on_success: function (file) {
				if (!file || !file.name) return;
				arrived.push(file.name);
				placeNext();
			},
		});
	}

	// ---- The pictures shown on the page ---------------------------------------------------

	function picturesHtml(pictures, canChange) {
		var html = '<div class="pim-pictures" style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end">';
		(pictures || []).forEach(function (picture) {
			// A picture of another kind says what it shows: its kind is a name the PIM holds.
			var caption = picture.is_main ? translate("Main picture") : picture.kind || translate("Picture");
			html +=
				'<div class="pim-picture" style="text-align:center">' +
				'<a href="' +
				escapeHtml(picture.url) +
				'" target="_blank" rel="noopener">' +
				'<img src="' +
				escapeHtml(picture.url) +
				'" alt="' +
				escapeHtml(picture.label) +
				'" style="height:' +
				(picture.is_main ? 120 : 88) +
				'px;max-width:180px;object-fit:contain;border:1px solid var(--border-color);border-radius:6px;background:var(--card-bg)">' +
				"</a>" +
				'<div class="small text-muted">' +
				escapeHtml(caption) +
				"</div>";
			if (canChange) {
				html +=
					'<a href="#" class="small pim-picture-remove" data-placement="' +
					escapeHtml(picture.product_media) +
					'" data-main="' +
					(picture.is_main ? "1" : "0") +
					'">' +
					escapeHtml(translate("Remove")) +
					"</a>";
			}
			html += "</div>";
		});
		return html + "</div>";
	}

	function removePicture(frm, services, placement, isMain) {
		var question = isMain
			? translate(
					"Remove the main picture from this product? The product will then need a main picture again."
				)
			: translate("Remove this picture from this product?");
		services.confirm(question, function () {
			services.call({
				method: REMOVE_METHOD,
				args: { product_media: placement },
				freeze: true,
				callback: function (response) {
					if (!response || !response.message) return;
					services.alert(translate("Picture removed"));
					if (typeof frm.reload_doc === "function") frm.reload_doc();
				},
			});
		});
	}

	// The strip showed twice right after Actions > Submit for Review (checker, live site, 4 Dec 2026).
	// Frappe clears the top of the page at each refresh, but the pictures arrive later, from the
	// server: when the page is refreshed twice in quick succession (the step's own refresh, then
	// one when the site tells the page the product changed), both answers arrived after the second
	// clearing and both were drawn. Only the answer to the newest asking is drawn now, and a strip
	// already there is taken away first. The documents below do the same.
	var PICTURES_KEY = "pim-pictures-strip";
	var DOCUMENTS_KEY = "pim-documents-strip";

	function ask(frm, counter) {
		frm[counter] = (frm[counter] || 0) + 1;
		var asked = frm[counter];
		return function () {
			return asked === frm[counter];
		};
	}

	function mountPictures(frm, services) {
		if (!frm || !frm.doc || (typeof frm.is_new === "function" && frm.is_new())) return;
		var product = frm.doc.name;
		var newest = ask(frm, "_pimPicturesAsked");
		services.call({
			method: PICTURES_METHOD,
			args: { product_model: product },
			callback: function (response) {
				var info = response && response.message;
				if (!info || !newest() || !frm.doc || frm.doc.name !== product) return;
				var kinds = info.kinds || [];
				if (canShow(frm, services) && kinds.length) {
					frm.add_custom_button(
						translate(KIND_LABEL),
						function () {
							addPictureOfKind(frm, services, kinds);
						},
						translate(GROUP)
					);
				}
				if (!info.pictures || !info.pictures.length) return;
				var body = services.section(
					frm,
					picturesHtml(info.pictures, !!info.can_change),
					translate(GROUP),
					PICTURES_KEY
				);
				if (!body || !info.can_change || typeof body.on !== "function") return;
				body.on("click", ".pim-picture-remove", function (event) {
					if (event && typeof event.preventDefault === "function") event.preventDefault();
					var link = event.currentTarget;
					removePicture(
						frm,
						services,
						link.getAttribute("data-placement"),
						link.getAttribute("data-main") === "1"
					);
				});
			},
		});
	}

	// ---- Documents: a manual, a datasheet, a certificate. And videos, by their address -----

	function documentsHtml(documents, canChange) {
		var html = '<ul class="pim-documents list-unstyled" style="margin:0">';
		(documents || []).forEach(function (document) {
			html +=
				'<li class="pim-document">' +
				escapeHtml(document.kind) +
				': <a href="' +
				escapeHtml(document.url) +
				'" target="_blank" rel="noopener">' +
				escapeHtml(document.label) +
				"</a>";
			if (canChange) {
				html +=
					' <a href="#" class="small text-muted pim-document-remove" data-placement="' +
					escapeHtml(document.product_media) +
					'" data-video="' +
					(document.is_video ? "1" : "0") +
					'">' +
					escapeHtml(translate("Remove")) +
					"</a>";
			}
			html += "</li>";
		});
		return html + "</ul>";
	}

	function removeDocument(frm, services, placement, isVideo) {
		var question = isVideo
			? translate("Remove this video from this product? The video itself stays where it is.")
			: translate("Remove this document from this product? The file itself is kept.");
		services.confirm(question, function () {
			services.call({
				method: REMOVE_DOCUMENT_METHOD,
				args: { product_media: placement },
				freeze: true,
				callback: function (response) {
					if (!response || !response.message) return;
					services.alert(isVideo ? translate("Video removed") : translate("Document removed"));
					if (typeof frm.reload_doc === "function") frm.reload_doc();
				},
			});
		});
	}

	// A video is not uploaded. Its web address is given, and the PIM keeps the address.
	function addVideo(frm, services) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the video."));
			return;
		}
		var product = frm.doc.name;
		var dialog = services.dialog({
			title: translate(VIDEO_LABEL),
			fields: [
				{
					fieldtype: "Data",
					fieldname: "web_address",
					label: translate("Web address of the video"),
					reqd: 1,
					description: translate(
						"Open the video in your browser and copy its address from the address bar. It starts with https://. The PIM keeps the address; the video stays where it is."
					),
				},
			],
			primary_action_label: translate("Add to this product"),
			primary_action: function (values) {
				var address = values && values.web_address;
				if (!address) return;
				services.call({
					method: ADD_VIDEO_METHOD,
					args: { product_model: product, web_address: address },
					freeze: true,
					callback: function (response) {
						if (!response || !response.message) return;
						dialog.hide();
						services.alert(translate("Video added"));
						if (typeof frm.reload_doc === "function") frm.reload_doc();
					},
				});
			},
		});
		dialog.show();
	}

	// Ask what kind of document it is, then take the PDF and place it.
	function addDocument(frm, services, kinds) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the document."));
			return;
		}
		var product = frm.doc.name;
		var dialog = services.dialog({
			title: translate(DOCUMENT_LABEL),
			fields: [
				{
					fieldtype: "Select",
					fieldname: "media_role",
					label: translate("Kind of document"),
					reqd: 1,
					// An empty first line, so that no kind is taken without being chosen.
					options: [{ label: "", value: "" }].concat(
						(kinds || []).map(function (kind) {
							return { label: kind.name, value: kind.media_role };
						})
					),
					description: translate("The file has to be a PDF. Customers can see all of it, also hidden details such as the author's name. An invoice, a brand's permission or other proof goes under Private papers."),
				},
			],
			primary_action_label: translate("Choose the file"),
			primary_action: function (values) {
				var role = values && values.media_role;
				if (!role) return;
				dialog.hide();
				services.upload({
					doctype: frm.doctype,
					docname: product,
					allow_multiple: false,
					restrictions: { allowed_file_types: [".pdf"] },
					on_success: function (file) {
						if (!file || !file.name) return;
						services.call({
							method: ADD_DOCUMENT_METHOD,
							args: { product_model: product, file: file.name, media_role: role },
							freeze: true,
							callback: function (response) {
								if (!response || !response.message) return;
								services.alert(translate("Document added"));
								if (typeof frm.reload_doc === "function") frm.reload_doc();
							},
						});
					},
				});
			},
		});
		dialog.show();
	}

	// One manual often belongs to several products: pick it, and it is placed here as well.
	function useDocument(frm, services, kinds) {
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.message(translate("Save the product first, then add the document."));
			return;
		}
		var product = frm.doc.name;
		var dialog = services.dialog({
			title: translate(USE_DOCUMENT_LABEL),
			fields: [
				{
					fieldtype: "Select",
					fieldname: "media_role",
					label: translate("Kind of document"),
					reqd: 1,
					options: [{ label: "", value: "" }].concat(
						(kinds || []).map(function (kind) {
							return { label: kind.name, value: kind.media_role };
						})
					),
				},
				{
					fieldtype: "Link",
					fieldname: "media_asset",
					options: "PIM Media Asset",
					label: translate("Document"),
					reqd: 1,
					// Pick only: a new document is added with Add a document, not made here.
					only_select: 1,
					description: translate(
						"A document that was added to another product. It is not uploaded again: both products show the same file."
					),
					get_query: function () {
						return { filters: { asset_kind: "Document", enabled: 1 } };
					},
				},
			],
			primary_action_label: translate("Add to this product"),
			primary_action: function (values) {
				if (!values || !values.media_role || !values.media_asset) return;
				services.call({
					method: USE_DOCUMENT_METHOD,
					args: { product_model: product, media_asset: values.media_asset, media_role: values.media_role },
					freeze: true,
					callback: function (response) {
						if (!response || !response.message) return;
						dialog.hide();
						services.alert(translate("Document added"));
						if (typeof frm.reload_doc === "function") frm.reload_doc();
					},
				});
			},
		});
		dialog.show();
	}

	// The Documents and videos menu for whoever may add one, and what the product has, on the page.
	function mountDocuments(frm, services) {
		if (!frm || !frm.doc || (typeof frm.is_new === "function" && frm.is_new())) return;
		var product = frm.doc.name;
		var newest = ask(frm, "_pimDocumentsAsked");
		services.call({
			method: DOCUMENTS_METHOD,
			args: { product_model: product },
			callback: function (response) {
				var answer = response && response.message;
				if (!answer || !newest() || !frm.doc || frm.doc.name !== product) return;
				var kinds = answer.kinds || [];
				if (canShow(frm, services) && kinds.length) {
					frm.add_custom_button(
						translate(DOCUMENT_LABEL),
						function () {
							addDocument(frm, services, kinds);
						},
						translate(DOCUMENTS_GROUP)
					);
					frm.add_custom_button(
						translate(USE_DOCUMENT_LABEL),
						function () {
							useDocument(frm, services, kinds);
						},
						translate(DOCUMENTS_GROUP)
					);
				}
				if (canShow(frm, services) && answer.can_add_video) {
					frm.add_custom_button(
						translate(VIDEO_LABEL),
						function () {
							addVideo(frm, services);
						},
						translate(DOCUMENTS_GROUP)
					);
				}
				if (services.canRead && services.canRead(PRIVATE_PAPER)) {
					frm.add_custom_button(
						translate(PAPERS_LABEL),
						function () {
							services.openList(PRIVATE_PAPER, product);
						},
						translate(DOCUMENTS_GROUP)
					);
				}
				var documents = answer.documents || [];
				if (!documents.length) return;
				var body = services.section(
					frm,
					documentsHtml(documents, !!answer.can_change),
					translate(DOCUMENTS_GROUP),
					DOCUMENTS_KEY
				);
				if (!body || !answer.can_change || typeof body.on !== "function") return;
				body.on("click", ".pim-document-remove", function (event) {
					if (event && typeof event.preventDefault === "function") event.preventDefault();
					var link = event && event.currentTarget;
					var placement = link && link.getAttribute && link.getAttribute("data-placement");
					if (placement) {
						removeDocument(frm, services, placement, link.getAttribute("data-video") === "1");
					}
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
		// The main picture is single: add one while the product has none, replace it once it has.
		Promise.resolve(
			services.count("PIM Product Media", { product_model: product, media_role: MAIN, enabled: 1 })
		).then(function (count) {
			if (!frm.doc || frm.doc.name !== product) return;
			frm.add_custom_button(
				translate(count ? REPLACE_LABEL : MAIN_LABEL),
				function () {
					if (count) replaceMainPicture(frm, services);
					else addPicture(frm, services, MAIN);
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
		kindLabel: KIND_LABEL,
		addPictureOfKind: addPictureOfKind,
		videoLabel: VIDEO_LABEL,
		addVideoMethod: ADD_VIDEO_METHOD,
		addVideo: addVideo,
		replaceLabel: REPLACE_LABEL,
		replaceMethod: REPLACE_METHOD,
		removeMethod: REMOVE_METHOD,
		picturesMethod: PICTURES_METHOD,
		picturesHtml: picturesHtml,
		removePicture: removePicture,
		replaceMainPicture: replaceMainPicture,
		mountPictures: mountPictures,
		documentsGroup: DOCUMENTS_GROUP,
		documentLabel: DOCUMENT_LABEL,
		documentsMethod: DOCUMENTS_METHOD,
		addDocumentMethod: ADD_DOCUMENT_METHOD,
		removeDocumentMethod: REMOVE_DOCUMENT_METHOD,
		useDocumentLabel: USE_DOCUMENT_LABEL,
		useDocumentMethod: USE_DOCUMENT_METHOD,
		useDocument: useDocument,
		relabelled: relabelled,
		documentsHtml: documentsHtml,
		addDocument: addDocument,
		removeDocument: removeDocument,
		mountDocuments: mountDocuments,
		itemsGroup: ITEMS_GROUP,
		itemsLabel: ITEMS_LABEL,
		listingsLabel: LISTINGS_LABEL,
		tableMethod: TABLE_METHOD,
		itemsMethod: ITEMS_METHOD,
		listingsMethod: LISTINGS_METHOD,
		itemColumns: itemColumns,
		isFilled: isFilled,
		itemPayload: itemPayload,
		failedSource: failedSource,
		resultHtml: resultHtml,
		introHtml: introHtml,
		openItems: openItems,
		openListings: openListings,
		offersLabel: OFFERS_LABEL,
		offersMethod: OFFERS_METHOD,
		openOffers: openOffers,
		withoutOfferText: withoutOfferText,
		mountItems: mountItems,
		desk: desk,
		canShow: canShow,
		isOpen: isOpen,
		guardAttachments: guardAttachments,
		picturesKey: PICTURES_KEY,
		documentsKey: DOCUMENTS_KEY,
		lockAttachments: lockAttachments,
		addPicture: addPicture,
		mount: mount,
	};
});
