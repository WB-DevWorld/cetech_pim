// The versions of a product with their stock items, packs, sizes and prices.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// ---- Versions: what the person ticked, as the versions it makes ---------------------------

// Every combination of the chosen values: two sizes and three colours are six versions.
function combinations(dimensions, chosen) {
	var used = (dimensions || []).filter(function (dimension) {
		return ((chosen || {})[dimension.attribute] || []).length;
	});
	if (!used.length) return [];
	return used.reduce(
		function (rows, dimension) {
			var next = [];
			rows.forEach(function (row) {
				chosen[dimension.attribute].forEach(function (value) {
					var values = Object.assign({}, row.values);
					values[dimension.attribute] = value.value;
					next.push({ values: values, label: row.label ? row.label + " / " + value.label : value.label });
				});
			});
			return next;
		},
		[{ values: {}, label: "" }]
	);
}

// The combinations the product does not have yet.
function newVersions(dimensions, chosen, versions) {
	var have = {};
	(versions || []).forEach(function (version) {
		have[(version.label || "").toLowerCase()] = true;
	});
	return combinations(dimensions, chosen).filter(function (row) {
		return !have[row.label.toLowerCase()];
	});
}

// A required difference with nothing chosen: said before the server has to.
function missingDimensions(dimensions, chosen) {
	return (dimensions || [])
		.filter(function (dimension) {
			return dimension.required && !((chosen || {})[dimension.attribute] || []).length;
		})
		.map(function (dimension) {
			return dimension.label;
		});
}

function filledPacks(packs) {
	return packs.rows.filter(function (row) {
		return row.sizes[0] && row.weight;
	}).length;
}

function unpriced(prices) {
	return prices.rows.filter(function (row) {
		return !row.price;
	}).length;
}

// D70. What the server says of goods that need a batch number: the first sentence why, then what to do.
// Someone who cannot change a stock item gets the short advice of the press instead (pim_home_codes.js),
// so that the page says it from the moment the product is added.
function batchesHtml(p) {
	var lines = p.batches || [];
	if (!lines.length) {
		lines = batchAdvice(p).map(function (row) {
			return [row.text, row.who].filter(Boolean).join(" ");
		});
	}
	if (!lines.length) return "";
	return '<div class="pim-note" data-key="batches"><strong>' + esc(lines[0]) + "</strong>" + lines.slice(1).map((line) => "<p>" + esc(line) + "</p>").join("") + "</div>";
}

// D77, while a PIM Manager has switched it on: the packs ERPNext does not hold as the PIM does, in the
// server's words, and the button that has the PIM write the ones it may.
function itemUnitsHtml(p) {
	var units = p.item_units;
	if (!units || !units.lines.length) return "";
	return (
		'<div class="pim-note" data-key="item-units"><strong>' +
		esc(t("Packs that ERPNext does not have as they are here")) +
		"</strong>" +
		units.lines.map((line) => "<p>" + esc(line) + "</p>").join("") +
		(units.can_tell ? '<button class="pim-btn" data-act="tell-units">' + esc(t("Tell ERPNext about these packs")) + '</button><p class="pim-help">' + esc(t("It adds each pack to the units of its stock item. No price and no stock is changed, and a number ERPNext already has stays.")) + "</p>" : "") +
		"</div>"
	);
}

// The versions put in and not saved yet, as the server takes them: for their own button and for the
// press General details are done (D73), so that both save the same.
function versionRows(view) {
	var p = view.product;
	var rows = p.differs_by.length ? newVersions(p.differs_by, view.chosen, p.versions) : [{ values: {}, label: "" }];
	return rows.map(function (row) {
		var item = (view.items[row.label] || {}).value || "";
		return { values: row.values, label: row.label, erp_item: item, barcode: !item && p.item_barcode ? itemBarcode(view, row.label, rows.length) : "" };
	});
}

function versionsHtml(view) {
	var p = view.product;
	var html = "";
	if (p.versions.length) {
		html += '<ul class="pim-lines">';
		p.versions.forEach(function (version) {
			var company = companyButton(p, version);
			html +=
				"<li><span><strong>" +
				esc(version.label || version.item_name || version.item) +
				'</strong><span class="pim-muted">' +
				esc([version.item ? t("Stock item: {0}", [version.item]) : "", version.code !== version.item ? version.code : ""].filter(Boolean).join(" · ")) +
				"</span>" +
				companySkusHtml(p, version) +
				"</span><span>" +
				version.sold_as
					.map(function (offer) {
						// Who it is for is said only where it is not for everyone (D77).
						return '<span class="pim-tag">' + esc(offer.label) + (offer.sold_to ? " · " + esc(offer.sold_to) : "") + "</span>";
					})
					.join("") +
				"</span>" +
				(p.can_add_items
					? '<span class="pim-version-acts">' +
						(version.made_here ? "" : '<button class="pim-btn small" data-act="change-item" data-kind="item" data-sku="' + esc(version.sku) + '" data-value="">' + esc(t("Change stock item")) + "</button>") +
						'<button class="pim-btn small" data-act="remove-version" data-sku="' + esc(version.sku) + '" data-label="' + esc(version.label || version.item_name || version.item) + '">' + esc(t("Remove")) + "</button>" + company + "</span>"
					: company
						? '<span class="pim-version-acts">' + company + "</span>"
						: "") +
				"</li>";
		});
		html += "</ul>";
		if (p.can_add_items) html += '<p class="pim-help">' + esc(t("Price and stock come from the stock item, so it must be the same goods.")) + "</p>";
		html += itemUnitsHtml(p);
	}
	if (!p.can_add_items) return html || '<p class="pim-muted">' + esc(t("No stock item yet.")) + "</p>";
	if (p.versions.length && !view.adding) {
		html += '<div class="pim-actions">';
		if (p.differs_by.length) html += '<button class="pim-btn" data-act="adding">' + esc(t("Add another version")) + "</button>";
		html += '<button class="pim-btn" data-act="packing">' + esc(t("Also sell in packs")) + '</button></div><p class="pim-help">' +
			(p.differs_by.length ? esc(t("Another version is other goods, such as another colour or size, with its own stock.")) + " " : "") +
			esc(t("A pack is the same goods sold several at once, such as a box of 12, from the same stock.")) + "</p>";
		if (view.packing) {
			html +=
				'<form data-form="pack" class="pim-sub"><div class="pim-two">' +
				field(t("How many in a pack?"), '<input id="pim-pack-n" name="quantity" inputmode="numeric">', { id: "pim-pack-n" }) +
				field(
					t("What is the pack?"),
					'<select id="pim-pack-u" name="pack_unit">' +
						PACK_UNITS.map(function (unit) {
							return "<option>" + esc(t(unit)) + "</option>";
						}).join("") +
						"</select>",
					{ id: "pim-pack-u" }
				) +
				"</div>" +
				field(
					t("Who is the pack sold to?"),
					'<select id="pim-pack-for" name="sold_to">' +
						SOLD_TO.map(function (who) {
							return '<option value="' + esc(who) + '">' + esc(t(who)) + "</option>";
						}).join("") +
						"</select>",
					{ id: "pim-pack-for", help: t("Trade customers are businesses that buy to sell again or to use at work. It is a note for staff for now: no shop reads it yet.") }
				) +
				'<div class="pim-error" role="alert" hidden></div><button class="pim-btn primary" data-main="pack">' +
				esc(t("Add this pack to every version")) +
				"</button></form>";
		}
		return html;
	}
	return html + addVersionsHtml(view);
}

function addVersionsHtml(view) {
	var p = view.product;
	var html = '<div class="pim-sub">';
	var wide = p.differs_by.filter(function (dimension) {
		return !dimension.has_box;
	});
	if (wide.length) {
		return (
			html +
			"<p>" +
			esc(t("{0} is filled in on the full form for this kind of product.", [wide[0].label])) +
			'</p><a class="pim-btn" href="/desk/pim-sku/new?product_model=' +
			encodeURIComponent(p.name) +
			'">' +
			esc(t("Open the full form")) +
			"</a></div>"
		);
	}
	p.differs_by.forEach(function (dimension) {
		var chosen = view.chosen[dimension.attribute] || [];
		var control = '<div class="pim-chips">';
		if (dimension.options.length) {
			dimension.options.forEach(function (option) {
				control += versionChip(dimension, option, has(chosen, option.value));
			});
			control += missingChoice(dimension.attribute, dimension.label, p);
		} else if (dimension.kind === "Boolean") {
			control += versionChip(dimension, { value: 1, label: t("Yes") }, has(chosen, 1));
			control += versionChip(dimension, { value: 0, label: t("No") }, has(chosen, 0));
		} else {
			chosen.forEach(function (option) {
				control += versionChip(dimension, option, true);
			});
			control +=
				'<span class="pim-typed"><input data-typed="' +
				esc(dimension.attribute) +
				'" aria-label="' +
				esc(dimension.label) +
				'" placeholder="' +
				esc(t("Type one, then Add")) +
				'">' +
				(dimension.kind === "Measurement" && dimension.units.length
					? '<select data-typed-unit="' +
						esc(dimension.attribute) +
						'" aria-label="' +
						esc(t("Unit")) +
						'">' +
						dimension.units
							.map(function (unit) {
								return "<option>" + esc(unit) + "</option>";
							})
							.join("") +
						"</select>"
					: "") +
				'<button type="button" class="pim-btn" data-act="typed" data-attribute="' +
				esc(dimension.attribute) +
				'">' +
				esc(t("Add")) +
				"</button></span>";
		}
		html +=
			'<div class="pim-field"><span class="pim-label">' +
			esc(t("Which {0}?", [dimension.label.toLowerCase()])) +
			' <span class="pim-muted">' +
			esc(t("tap all you sell")) +
			"</span></span>" +
			control +
			"</div></div>";
	});
	var rows = p.differs_by.length ? newVersions(p.differs_by, view.chosen, p.versions) : [{ values: {}, label: "" }];
	var missing = missingDimensions(p.differs_by, view.chosen);
	if (rows.length && !missing.length) {
		html += '<ul class="pim-lines pim-new">';
		rows.forEach(function (row, index) {
			var item = view.items[row.label] || {};
			html +=
				"<li>" +
				(row.label ? "<strong>" + esc(row.label) + "</strong>" : "") +
				pickHtml(
					"item",
					item.value,
					item.label,
					p.makes_items ? t("A new stock item is made. Press to use one ERPNext has") : t("Choose its stock item"),
					"",
					' data-version="' + esc(row.label) + '"'
				) +
				(p.makes_items && p.item_barcode && !item.value ? newItemBarcode(view, row, rows.length, index) : "") +
				"</li>";
		});
		html += "</ul>";
		var makes = p.makes_items && rows.some(function (row) { return !(view.items[row.label] || {}).value; });
		if (makes) {
			var unit = view.item_unit || p.item_unit;
			html += field(t("What is it counted in?"), pickHtml("unit", unit, unit, t("Choose the unit"), "", " data-item-unit"), {
				needed: true,
				help: t("The unit for stock, such as Nos for single pieces or Meter for cable. It is hard to change later."),
			});
		}
		// Once chosen it stays on the page until the stock item is made, so that a wrong press can be put right.
		var shop = p.shop_chosen;
		if (makes && (p.shop_needed || shop)) {
			html += field(
				t("Which shop or business sells it?"),
				pickHtml("shop", shop && shop.value, shop && shop.label, t("Choose the shop"), "product.shop_cost_centre"),
				{
					needed: true,
					help: shop
						? t("Is this right? It can be changed here only until the stock item is made.")
						: t("A new stock item needs this. You choose it once for the product."),
				}
			);
			if (shop && shop.goods_of) {
				html +=
					'<p class="pim-note" role="status">' +
					esc(t("The goods belong to {0}, and this shop is of {1}. Keep it only if {1} sells them.", [shop.goods_of, shop.business])) +
					"</p>";
			}
		}
		if (!p.makes_items) {
			html += '<p class="pim-help">' + esc(t("Not in the list? Ask whoever looks after stock to add it in ERPNext first.")) + "</p>";
		}
		html += field(t("Sold by the"), '<input id="pim-sold-as" data-act="sold-as" value="' + esc(view.sold_as) + '">', {
			id: "pim-sold-as",
			help: t("What the customer buys, for example 1 piece, 1 bucket or 1 metre."),
		});
	}
	html += '<div class="pim-error" role="alert" hidden></div>';
	if (rows.length && !missing.length) {
		html +=
			'<button class="pim-btn primary" data-act="save-versions">' +
			esc(p.differs_by.length ? t("Add {0}", [count(rows.length, "version", "versions")]) : t("Save and continue")) +
			"</button>";
	} else if (view.chosen && Object.keys(view.chosen).length && missing.length) {
		html += '<p class="pim-help">' + esc(t("Now choose: {0}.", [missing.join(", ")])) + "</p>";
	}
	if (view.adding) html += ' <button class="pim-btn link" data-act="adding">' + esc(t("Cancel")) + "</button>";
	return html + "</div>";
}

// D57. The barcode read at check-in is offered only for a product with one version: with more, the
// PIM cannot know whose it is.
function newItemBarcode(view, row, many, index) {
	var id = "pim-item-barcode-" + index;
	return field(t("Barcode on its pack"), barcodeBox(id, itemBarcode(view, row.label, many), ' data-act="item-barcode" data-label="' + esc(row.label) + '"'), {
		id: id,
		help: t("Leave it empty if there is none."),
	});
}

function itemBarcode(view, label, many) {
	var typed = (view.barcodes || {})[label];
	if (typed !== undefined) return typed;
	var p = view.product;
	return many === 1 && !p.versions.length && p.item_barcode ? p.item_barcode.from_check_in : "";
}

function keyOf(value) {
	return typeof value === "object" && value ? value.value + " " + value.uom : String(value);
}

function versionChip(dimension, option, on) {
	return (
		'<button type="button" class="pim-chip" data-act="version-value" data-attribute="' +
		esc(dimension.attribute) +
		'" data-value="' +
		esc(keyOf(option.value)) +
		'" data-label="' +
		esc(option.label) +
		'" aria-pressed="' +
		!!on +
		'">' +
		esc(option.label) +
		"</button>"
	);
}

// ---- Packed size and weight (D40) ---------------------------------------------------------

// The words the record keeps, and what they are called on the page.
function sources() {
	return [
		["Measured", t("I measured it")],
		["From Supplier", t("From the label or the supplier")],
		["Estimated", t("Estimated")],
	];
}

function packWords(row) {
	return [row.sizes[0] ? row.sizes.join(" × ") + " " + row.size_unit : "", row.weight ? row.weight + " " + row.weight_unit : ""].filter(Boolean).join(" · ");
}

function packsHtml(view) {
	var packs = view.packs;
	var html = '<p class="pim-help">' + esc(t("One pack, as it leaves the shop, with its wrapping.")) + "</p>";
	if (packs.can_edit && packs.photos.length) {
		html += '<div class="pim-pictures">';
		packs.photos.forEach(function (url) {
			html += '<a class="pim-picture" href="' + esc(url) + '" target="_blank" rel="noopener"><img loading="lazy" alt="' + esc(t("Photo beside a ruler or tape")) + '" src="' + esc(url) + '"></a>';
		});
		html += "</div>";
	}
	packs.rows.forEach(function (row, index) {
		var known = packWords(row);
		var opened = view.pack === row.offer || (packs.can_edit && packs.rows.length === 1);
		if (!opened) {
			html +=
				'<div class="pim-pack-row"><span><strong>' +
				esc(row.label) +
				'</strong><span class="pim-muted">' +
				esc([known || (row.waiting ? t("Measured at check-in, not saved here yet") : t("Not filled in yet")), row.fragile ? t("Breaks easily") : ""].filter(Boolean).join(" · ")) +
				"</span></span>" +
				(packs.can_edit
					? '<button class="pim-btn small" data-act="pack-open" data-offer="' + esc(row.offer) + '" aria-label="' + esc(t("Size and weight of {0}", [row.label])) + '">' + esc(known ? t("Change") : t("Fill in")) + "</button>"
					: "") +
				"</div>";
			return;
		}
		html += packForm(packs, row, "pim-k" + index, pathOn(view));
	});
	return html + drawingHtml(packs);
}

// D45, while a PIM Manager has switched it on. Measured sizes only.
function drawingHtml(packs) {
	var drawings = packs.drawings;
	if (!drawings || !packs.can_edit || !drawings.may_add) return "";
	if (!drawings.possible) return '<p class="pim-help">' + esc(t("Measure the length, width and height, and the PIM can draw them for customers.")) + "</p>";
	if (!drawings.missing) return '<p class="pim-help">' + esc(t("The drawing with these sizes is among the pictures.")) + "</p>";
	return '<div class="pim-sub"><p>' + esc(t("Customers like to see the size. The PIM can draw it from what was measured.")) + '</p><button class="pim-btn" data-act="draw-sizes">' + esc(t("Make a drawing with these sizes")) + "</button></div>";
}

// Length, width, height and weight, each with its unit. Used at check-in too.
function measureBoxes(units, row, id) {
	function unit(name, all, chosen, label) {
		return (
			'<select name="' + name + '" aria-label="' + esc(label) + '">' +
			all
				.map(function (one) {
					return "<option" + (one === chosen ? " selected" : "") + ">" + esc(one) + "</option>";
				})
				.join("") +
			"</select>"
		);
	}
	var html = '<div class="pim-sizes">';
	[t("Length"), t("Width"), t("Height")].forEach(function (name, at) {
		html += field(name, '<input id="' + id + at + '" name="s' + at + '" inputmode="decimal" autocomplete="off" value="' + esc(row.sizes[at] || "") + '">', { id: id + at });
	});
	html += field(t("Unit"), unit("size_unit", units.size_units, row.size_unit, t("Unit of the size"))) + '</div><div class="pim-two">';
	html += field(t("Weight"), '<input id="' + id + 'w" name="weight" inputmode="decimal" autocomplete="off" value="' + esc(row.weight || "") + '">', { id: id + "w" });
	return html + field(t("Unit"), unit("weight_unit", units.weight_units, row.weight_unit, t("Unit of the weight"))) + "</div>";
}

function measuredIn(form) {
	var at = form.elements;
	return { sizes: [at.s0.value, at.s1.value, at.s2.value], size_unit: at.size_unit.value, weight: at.weight.value, weight_unit: at.weight_unit.value };
}

// `plain`: on a page in steps, where the one dark button is the step's own.
function packForm(packs, row, id, plain) {
	var waiting = row.waiting;
	var html = '<form class="pim-sub" data-form="size" data-offer="' + esc(row.offer) + '">' + (packs.rows.length > 1 ? "<strong>" + esc(row.label) + "</strong>" : "");
	if (waiting) html += '<p class="pim-note">' + esc(t("Filled in from check-in. {0}. Look at it, then save.", [waiting.measured])) + "</p>";
	html += measureBoxes(packs, waiting || row, id);
	html += '<fieldset class="pim-field"><legend class="pim-label">' + esc(t("How do you know?")) + "</legend>";
	sources().forEach(function (source) {
		html += '<label class="pim-switch"><input type="radio" name="source" value="' + esc(source[0]) + '"' + ((waiting ? "Measured" : row.source) === source[0] ? " checked" : "") + "><span>" + esc(source[1]) + "</span></label>";
	});
	html += "</fieldset>";
	if (row.measured) html += '<p class="pim-help">' + esc(row.measured) + "</p>";
	html += '<label class="pim-switch"><input type="checkbox" name="fragile"' + (row.fragile ? " checked" : "") + "><span>" + esc(t("It breaks easily, such as glass or tiles")) + "</span></label>";
	var alike = packs.rows.filter(function (other) {
		return other.sold_as === row.sold_as;
	}).length;
	if (alike > 1) {
		html += '<label class="pim-switch"><input type="checkbox" name="every"><span>' + esc(t("The same for every version sold as {0}", [row.sold_as])) + "</span></label>";
	}
	return html + '<div class="pim-error" role="alert" hidden></div><button class="pim-btn' + (plain ? "" : " primary") + '" type="submit">' + esc(t("Save size and weight")) + "</button></form>";
}

function pricesHtml(view) {
	var html = '<ul class="pim-lines pim-prices">';
	view.prices.rows.forEach(function (row, index) {
		html +=
			'<li><label for="pim-price-' +
			index +
			'"><strong>' +
			esc(row.label) +
			'</strong><span class="pim-muted">' +
			esc(row.item_code) +
			'</span></label><span class="pim-money"><span>' +
			esc(view.prices.currency) +
			'</span><input id="pim-price-' +
			index +
			'" inputmode="decimal" data-price="' +
			esc(row.item_code) +
			'" value="' +
			esc(row.price || "") +
			'"' +
			(view.prices.may_set ? "" : " disabled") +
			"></span></li>";
	});
	return html + '</ul><p class="pim-help">' + esc(t("Price list: {0}. The price is kept in ERPNext.", [view.prices.price_list])) + "</p>";
}
