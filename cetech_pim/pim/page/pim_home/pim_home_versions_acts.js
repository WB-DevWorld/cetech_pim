// What the buttons of the versions, packs, sizes and prices do.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// The product's pictures changed with its sizes: draw both again.
function drawn(asked) {
	var mine = view;
	return asked.then(function (product) {
		return call(SIZES + "read", { product: mine.id }).then(function (packs) {
			return [product, packs];
		});
	}).then(function (answers) {
		if (view !== mine) return;
		view.packs = answers[1];
		took_product(answers[0]);
		saved(t("Saved"));
		focus('.pim-part[data-key="packs"] .pim-part-head');
	});
}

function askPacks() {
	var mine = view;
	if (!mine.product.versions.length) return;
	call(SIZES + "read", { product: mine.id }).then(function (packs) {
		if (view !== mine) return;
		view.packs = packs;
		drawWhenFree();
	}, function () {});
}

function askPrices() {
	var mine = view;
	var items = mine.product.versions.map(function (version) {
		return { item_code: version.item, label: version.label || version.item_name || version.item };
	});
	if (!items.length) return;
	call(PRICES + "selling_prices", { items: JSON.stringify(items) }).then(function (answer) {
		if (mine !== view || !answer) return;
		mine.prices = answer;
		if (!el.contains(scope.document.activeElement) || !scope.document.activeElement.matches("input, textarea, select")) redraw();
	}, said);
}

// A stock item that does not look like the product is used only when the person says so.
function sureOf(choice) {
	var p = view.product;
	return new Promise(function (resolve) {
		if (!choice.value || alike([p.product_name, p.brand, p.family_name].join(" "), choice.label)) return resolve();
		frappe.confirm(
			esc(t("“{0}” does not look like “{1}”. Its price and stock would be used for this product. Is it really the same goods?", [choice.label, p.product_name])),
			resolve
		);
	});
}

function savePrice(box) {
	var read = readNumber(box.value);
	if (!read.problem && read.number <= 0) read.problem = t("Write the price in figures, such as 45.00.");
	if (!box.value.trim()) read.problem = t("Write the price in figures, such as 45.00.");
	if (read.problem) {
		saved(t("Not saved"), "bad");
		return frappe.show_alert({ message: esc(read.problem), indicator: "orange" }, 12);
	}
	// The price the box was drawn with, or the last one saved from it.
	sendPrice(box.dataset.price, read.number, box.defaultValue).then(function (answer) {
		if (!answer || !el.contains(box)) return;
		box.defaultValue = answer.price;
		if (box !== scope.document.activeElement) box.value = answer.price;
	}, said);
}

// Gives nothing back when somebody else has set another price: then the person chooses.
function sendPrice(item, price, seen) {
	var mine = view;
	function holds(now) {
		mine.prices.rows.forEach(function (row) {
			if (row.item_code === item) row.price = now;
		});
	}
	saved(t("Saving…"));
	return call(PRICES + "set_selling_price", { item_code: item, price: price, seen: seen }).then(
		function (answer) {
			holds(answer.price);
			var clash = answer.clash;
			var named = mine.prices.rows.filter(function (row) {
				return row.item_code === item;
			})[0];
			if (mine !== view) {
				return clash && tellLeftBehind([Object.assign({ label: t("Selling price"), mine: price }, clash)]);
			}
			if (!clash) {
				arrived(view.product, null);
				savedAll();
				// A price may be what the till was waiting for.
				askTill();
				return answer;
			}
			addClash(
				Object.assign({ key: "price." + item, label: t("Selling price") + ", " + (named ? named.label : item), mine: String(price), theirs: String(answer.price) }, clash, {
					keepMine: function () {
						return sendPrice(item, price, answer.price).then(redraw);
					},
					keepTheirs: redraw,
				})
			);
		},
		function (error) {
			saved(t("Not saved"), "bad");
			throw error;
		}
	);
}

// The same for the size and weight of a pack, which is saved as one form.
function savePack(mine, asked, seen) {
	return call(SIZES + "save", Object.assign({ seen: JSON.stringify(seen) }, asked)).then(function (packs) {
		var clash = packs.clash;
		if (!clash) return packs;
		clash.label = t("Packed size and weight") + ", " + clash.label;
		if (mine !== view) return void tellLeftBehind([clash]);
		var now = {};
		packs.rows.forEach(function (row) {
			now[row.offer] = row;
		});
		addClash(
			Object.assign({ key: "pack." + asked.offer }, clash, {
				keepMine: function () {
					return savePack(mine, asked, now).then(function (answer) {
						if (answer && mine === view) {
							view.packs = answer;
							view.pack = "";
							redraw();
						}
					});
				},
				keepTheirs: function () {
					view.packs = packs;
					redraw();
				},
			})
		);
	});
}

Object.assign(acts, {
	"pack-open": function (button) {
		view.pack = button.dataset.offer;
		redraw();
		focus('form[data-offer="' + view.pack + '"] input');
	},
	"draw-sizes": function (button) {
		busy(button, true);
		drawn(call(DRAWINGS + "make", { product: view.id })).then(null, function () {
			busy(button, false);
		});
	},
	"add-choice": function (button) {
		var attribute = button.dataset.attribute;
		askWords(t("Add a choice: {0}", [button.dataset.label]), t("One on each line, as customers should read it"), t("Add"), function (text) {
			return flush()
				.then(function () {
					return call(KINDS + "add_choices", { attribute: attribute, labels: text });
				})
				.then(function (answer) {
					return call("product", { name: view.id }).then(function (product) {
						took_product(product);
						saved(answer.added.length ? t("Added: {0}", [answer.added.join(", ")]) : t("It was there already"));
					});
				});
		});
	},
	// A kind of product, or a choice of one detail, that only a PIM Manager may add: asked for from
	// where it is missing. The page names who has the note and claims nothing more.
	"ask-manager": function (button) {
		var attribute = button.dataset.attribute || "";
		askWords(
			attribute ? t("Ask for a choice: {0}", [button.dataset.label]) : t("Ask for a kind of product"),
			attribute ? t("Which choice is missing?") : t("What are the goods?"),
			t("Ask"),
			function (words) {
				return call(KINDS + "ask_manager", { words: words, attribute: attribute }).then(function (answer) {
					var names = answer.asked.length > 3 ? answer.asked.slice(0, 2).concat(t("{0} others", [answer.asked.length - 2])) : answer.asked;
					frappe.msgprint({
						title: t("Asked"),
						message: esc(t("{0} will find a note under the bell.", [names.join(t(" and "))])) + " " + esc(attribute ? t("Go on with the rest: the product is kept as it is.") : t("Come back once it is there. What you typed here is not kept.")),
						indicator: "blue",
					});
				});
			},
			undefined,
			attribute ? t("As it is printed on the goods. For example Light blue.") : t("For example electric toothbrushes. One kind stands for all goods that need the same details.")
		);
	},
	"change-item": function (button) {
		pick(button).then(function (choice) {
			if (!choice || !choice.value) return;
			sureOf(choice).then(function () {
				saved(t("Saving…"));
				call("change_item", { name: view.id, sku: button.dataset.sku, erp_item: choice.value }).then(function (product) {
					took_product(product);
					saved(t("Saved"));
					askPrices();
					askPacks();
					askTill();
				}, redraw);
			});
		});
	},
	"remove-version": function (button) {
		frappe.confirm(
			esc(t("Remove {0} from this product? Its stock item stays in ERPNext.", [button.dataset.label])),
			function () {
				call("remove_version", { name: view.id, sku: button.dataset.sku }, { freeze: true }).then(function (product) {
					took_product(product);
					saved(t("Removed"));
					askPrices();
					askPacks();
					askTill();
				}, said);
			}
		);
	},
	adding: function () {
		view.adding = !view.adding;
		view.packing = false;
		view.chosen = {};
		view.items = {};
		redraw();
	},
	packing: function () {
		view.packing = !view.packing;
		redraw();
		focus("#pim-pack-n");
	},
	// D77: the PIM writes the packs ERPNext does not know yet, and the page says what is left.
	"tell-units": function (button) {
		var mine = view;
		busy(button, true);
		call("tell_item_units", { name: view.id }).then(
			function (product) {
				if (view !== mine) return;
				took_product(product);
				saved(t("Saved"));
				focus('.pim-part[data-key="versions"] .pim-part-head');
			},
			function () {
				busy(button, false);
			}
		);
	},
	"version-value": function (button) {
		var attribute = button.dataset.attribute;
		var chosen = view.chosen[attribute] || [];
		var kept = chosen.filter(function (row) {
			return keyOf(row.value) !== button.dataset.value;
		});
		if (kept.length === chosen.length) kept.push({ value: button.dataset.value, label: button.dataset.label });
		view.chosen[attribute] = kept;
		redraw();
		var again = [].filter.call(el.querySelectorAll('[data-act="version-value"]'), function (chip) {
			return chip.dataset.attribute === attribute && chip.dataset.value === button.dataset.value;
		})[0];
		if (again) again.focus({ preventScroll: true });
	},
	typed: function (button) {
		var attribute = button.dataset.attribute;
		var box = el.querySelector('[data-typed="' + attribute + '"]');
		var unit = el.querySelector('[data-typed-unit="' + attribute + '"]');
		var text = box.value.trim();
		if (!text) return box.focus();
		var dimension = view.product.differs_by.filter(function (one) {
			return one.attribute === attribute;
		})[0];
		if (dimension && ["Integer", "Decimal", "Measurement"].indexOf(dimension.kind) !== -1) {
			var read = readNumber(text);
			if (read.problem) return complain(box, read.problem);
			text = String(read.number);
		}
		var value = unit ? { value: text, uom: unit.value } : text;
		var chosen = view.chosen[attribute] || [];
		if (!has(chosen, value)) chosen.push({ value: value, label: unit ? text + " " + unit.value : text });
		view.chosen[attribute] = chosen;
		redraw();
		el.querySelector('[data-typed="' + attribute + '"]').focus();
	},
	"save-versions": function (button) {
		var p = view.product;
		var rows = p.differs_by.length ? newVersions(p.differs_by, view.chosen, p.versions) : [{ values: {}, label: "" }];
		var without = rows.filter(function (row) {
			return !(view.items[row.label] || {}).value;
		});
		if (without.length && !p.makes_items) {
			return complain(button, without[0].label ? t("Choose the stock item for {0}.", [without[0].label]) : t("Choose the stock item first."));
		}
		if (without.length && !(view.item_unit || p.item_unit)) return complain(button, t("Choose what it is counted in first."));
		if (without.length && p.shop_needed) return complain(button, t("Choose the shop or business first."));
		busy(button, true);
		call("add_versions", {
			name: view.id,
			sold_as: view.sold_as,
			item_unit: view.item_unit || view.product.item_unit || "",
			versions: JSON.stringify(versionRows(view)),
		}).then(function (answer) {
			if (!answer.failed.length) {
				view.chosen = {};
				view.items = {};
				view.barcodes = {};
				view.adding = false;
			}
			var next = answer.failed.length ? null : firstNeeded(answer.product, "versions");
			var waited = askedNeedsItem(view.product);
			view.product = answer.product;
			if (waited) askedHasItem(view.product);
			if (next) openPart(next, true);
			else redraw();
			askPrices();
			askPacks();
			askTill();
			if (answer.failed.length) tellFailed(answer.failed);
			else saved(t("Saved"));
		}, function () {
			busy(button, false);
		});
	},
});

Object.assign(forms, {
	size: function (form) {
		var mine = view;
		var at = form.elements;
		var button = form.querySelector('[type="submit"]');
		busy(button, true);
		var seen = {};
		((view.packs_drawn || view.packs).rows || []).forEach(function (row) {
			seen[row.offer] = row;
		});
		var asked = {
			product: view.id,
			offer: form.dataset.offer,
			every_version: at.every && at.every.checked ? 1 : 0,
			values: JSON.stringify(Object.assign(measuredIn(form), { source: at.source.value, fragile: at.fragile.checked ? 1 : 0 })),
		};
		savePack(mine, asked, seen).then(
			function (packs) {
				if (view !== mine || !packs) return busy(button, false);
				view.packs = packs;
				view.pack = "";
				if (packs.drawings) drawn(call("product", { name: mine.id }));
				redraw();
				savedAll();
				focus('.pim-part[data-key="packs"] .pim-part-head');
			},
			function () {
				busy(button, false);
			}
		);
	},
	pack: function (form) {
		var read = readNumber(form.elements.quantity.value || 0);
		if (read.problem) return complain(form, read.problem);
		var many = read.number;
		if (many < 2 || many % 1) return complain(form, t("Write how many are in the pack, 2 or more."));
		var unit = form.elements.pack_unit.value;
		call("add_pack", { name: view.id, label: t("{0} of {1}", [unit, many]), quantity: many, pack_unit: unit, sold_to: form.elements.sold_to.value }).then(function (answer) {
			view.packing = false;
			took_product(answer.product);
			askPacks();
			if (answer.failed.length) tellFailed(answer.failed);
		}, said);
	},
});
