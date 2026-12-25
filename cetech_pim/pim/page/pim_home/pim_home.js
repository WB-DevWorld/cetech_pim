// The simple product pages (D36): the person's own work, adding a product, one product on one
// page, and checking it. Everything is read and saved through services/simple.py, which works on
// the ordinary records with the person's own rights. The full forms stay where they are.
//
// Addresses: pim-home (my work), pim-home/add, pim-home/photos, pim-home/photos/<check-in>,
// pim-home/products, pim-home/product/<name>, pim-home/google (a PIM Manager's list, D58).

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	if (root.frappe && root.frappe.pages && root.frappe.pages["pim-home"]) {
		root.frappe.pages["pim-home"].on_page_load = function (wrapper) {
			root.frappe.ui.make_app_page({ parent: wrapper, title: root.__("Products"), single_column: true });
			wrapper.pim_view = api.start(wrapper, root);
		};
		root.frappe.pages["pim-home"].on_page_show = function (wrapper) {
			if (wrapper.pim_view) wrapper.pim_view.show(root.frappe.get_route());
		};
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.simple.";
	var PRICES = "cetech_pim.itemproduct_pricing.simple_price.";
	var PICTURES = "cetech_pim.services.media.";
	var LOCAL = "cetech_pim.services.local_text.";
	var CHECK_IN = "cetech_pim.services.check_in.";
	var AI = "cetech_pim.services.ai.page.";
	var SIZES = "cetech_pim.services.pack_sizes.";
	var MEASURES = "cetech_pim.services.check_in_measures.";
	var VOICE = "cetech_pim.services.voice_notes.";
	var WHITE = "cetech_pim.services.picture_copies.";
	var DRAWINGS = "cetech_pim.services.size_drawings.";
	var ITEMS = "cetech_pim.services.from_items.";
	var KINDS = "cetech_pim.services.kind_setup.";
	var SHOPS = "cetech_pim.services.shop_media.";
	var GOES_WITH = "cetech_pim.services.goes_with.";
	var GOOGLE = "cetech_pim.services.google_categories.";
	var CHOOSER = "cetech_pim.services.google_chooser.";
	var SELLING = "cetech_pim.services.stop_selling.";
	var VERSION_PICTURES = "cetech_pim.services.version_pictures.";
	// How often the page asks whether the AI has finished, and when it stops asking.
	var ASK_EVERY = 3000;
	var ASK_TIMES = 60;
	// A photo from a phone is made smaller before it is sent: staff often work on mobile data.
	var LONGEST_SIDE = 2000;
	var PACK_UNITS = ["Box", "Carton", "Pack", "Bag", "Roll", "Bundle", "Set", "Pair", "Dozen"];

	function t(text, values) {
		var out = typeof root.__ === "function" ? root.__(text) : text;
		(values || []).forEach(function (value, index) {
			out = out.split("{" + index + "}").join(value);
		});
		return out;
	}

	function esc(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	// "Lome" finds "Lomé".
	function plainLetters(text) {
		return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
	}

	function count(number, one, many) {
		return number + " " + t(number === 1 ? one : many);
	}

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

	// ---- The parts of a product's page --------------------------------------------------------

	function parts(product, prices, ai, packs) {
		var list = [
			{ key: "pictures", title: t("Pictures") },
			{ key: "words", title: t("Name and description") },
			{ key: "basics", title: t("Category and brand") },
		];
		if (product.details.length) list.push({ key: "details", title: t("Details") });
		list.push({ key: "versions", title: product.differs_by.length ? t("Sizes, colours and stock") : t("Stock item") });
		if (product.places.length) list.push({ key: "places", title: t("Where it is sold") });
		if (product.shops && product.shops.rows.length && product.shops.files.length) list.push({ key: "shops", title: t("Pictures in each shop") });
		if (product.goes_with) list.push({ key: "goes_with", title: t("Goes well with") });
		if (packs && packs.rows.length) list.push({ key: "packs", title: t("Packed size and weight") });
		if (prices && prices.rows.length) list.push({ key: "prices", title: t("Selling price") });
		return list.map(function (part) {
			part.left = needs(product.left, part.key);
			part.later = needs(product.later, part.key);
			if (part.key === "prices" && unpriced(prices)) part.later = [{ part: "prices" }];
			if (part.key === "packs" && filledPacks(packs) < packs.rows.length) part.later = [{ part: "packs" }];
			part.tips = tipsIn({ ai: ai }, part.key).length;
			part.summary = summary(product, part.key, prices, packs);
			return part;
		});
	}

	// What is missing, in the order of the page, so that "Next" always goes down it.
	function inOrder(product, rows) {
		return parts(product, null)
			.reduce(function (list, part) {
				return list.concat(needs(rows, part.key));
			}, [])
			.concat(needs(rows, "more"));
	}

	function needs(rows, key) {
		return (rows || []).filter(function (row) {
			return row.part === key;
		});
	}

	function summary(product, key, prices, packs) {
		if (key === "packs") {
			var known = filledPacks(packs);
			if (!known && packs.rows.some((row) => row.waiting)) return t("Measured at check-in. Look at it, then save.");
			if (!known) return t("Not filled in yet. Delivery is priced by it.");
			return known === packs.rows.length ? packWords(packs.rows[0]) + (known > 1 ? " …" : "") : t("{0} of {1} filled in", [known, packs.rows.length]);
		}
		if (key === "pictures") {
			return product.pictures.length ? count(product.pictures.length, "picture", "pictures") : t("None yet");
		}
		if (key === "words") return product.text.short_description || product.text.title || t("Nothing written yet");
		if (key === "basics") {
			return [product.category_name, product.brand].filter(Boolean).join(" · ") || t("Not chosen yet");
		}
		if (key === "details") {
			var filled = product.details.filter(function (detail) {
				return hasValue(detail);
			});
			return filled.length
				? filled
						.slice(0, 3)
						.map(function (detail) {
							return detail.label + ": " + detail.shown;
						})
						.join(" · ")
				: t("Nothing filled in yet");
		}
		if (key === "versions") {
			if (!product.versions.length) return t("None yet");
			return product.versions.length === 1 && !product.versions[0].label
				? product.versions[0].item_name || product.versions[0].item
				: count(product.versions.length, "version", "versions");
		}
		if (key === "places") {
			var on = product.places
				.filter(function (place) {
					return place.on;
				})
				.map(function (place) {
					return place.label;
				});
			return on.length ? on.join(" · ") : t("Nowhere yet");
		}
		if (key === "shops") return shopsSummary(product.shops);
		if (key === "goes_with") {
			return product.goes_with.rows.length
				? product.goes_with.rows
						.map(function (row) {
							return row.product_name;
						})
						.join(" · ")
				: t("Nothing chosen. You can leave it empty.");
		}
		if (key === "prices") {
			var priced = prices.rows.filter(function (row) {
				return row.price;
			}).length;
			return priced === prices.rows.length ? t("Set") : t("{0} of {1} set", [priced, prices.rows.length]);
		}
		return "";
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

	function hasValue(detail) {
		var value = detail.value;
		if (Array.isArray(value)) return value.length > 0;
		return !(value === null || value === undefined || value === "");
	}

	// The part to open first: the first with something needed, else none.
	function firstNeeded(product, after) {
		var list = parts(product, null).filter(function (part) {
			return part.left.length || part.later.length;
		});
		if (!list.length) return null;
		if (after) {
			var order = parts(product, null).map(function (part) {
				return part.key;
			});
			var next = list.filter(function (part) {
				return order.indexOf(part.key) > order.indexOf(after);
			});
			if (next.length) return next[0].key;
			list = list.filter(function (part) {
				return part.key !== after;
			});
		}
		return list.length ? list[0].key : null;
	}

	// ---- Pieces of the page -------------------------------------------------------------------

	function pill(stage) {
		return '<span class="pim-pill pim-' + esc(stage.tone) + '">' + esc(stage.label) + "</span>";
	}

	function thumb(url, big) {
		return url
			? '<img class="pim-thumb' + (big ? " big" : "") + '" loading="lazy" alt="" src="' + esc(url) + '">'
			: '<span class="pim-thumb empty' + (big ? " big" : "") + '" aria-hidden="true">' + icon("picture") + "</span>";
	}

	var ICONS = {
		picture: '<path d="M4 5h16v14H4z"/><path d="m4 16 5-5 4 4 3-3 4 4"/><circle cx="15.5" cy="9" r="1.2"/>',
		plus: '<path d="M12 5v14M5 12h14"/>',
		tick: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
		down: '<path d="m6 9 6 6 6-6"/>',
		right: '<path d="m9 6 6 6-6 6"/>',
		search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
		close: '<path d="M6 6l12 12M18 6 6 18"/>',
	};

	function icon(name) {
		return (
			'<svg class="pim-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
			ICONS[name] +
			"</svg>"
		);
	}

	function rowHtml(row) {
		var hint = [row.brand, row.kind].filter(Boolean).join(" · ");
		return (
			'<a class="pim-row" href="/desk/pim-home/product/' +
			encodeURIComponent(row.name) +
			'" data-go="product" data-name="' +
			esc(row.name) +
			'"' +
			(row.words_for ? ' data-words="' + esc(JSON.stringify(row.words_for)) + '"' : "") +
			">" +
			thumb(row.picture) +
			'<span class="pim-row-main"><span class="pim-row-name">' +
			esc(row.product_name) +
			'</span><span class="pim-muted">' +
			esc(hint) +
			'</span></span><span class="pim-row-end">' +
			pill(row.stage) +
			(row.left ? '<span class="pim-muted">' + esc(t("{0} left to do", [row.left])) + "</span>" : "") +
			"</span></a>"
		);
	}

	// What to do on a page with nothing on it, for somebody's first day.
	function firstStep(data) {
		if (data.can_add) return t("To start, press Add a product, or find a product below to go on with it.");
		if (data.checks) return t("When somebody sends a product for checking, it stands here and you get a note under the bell.");
		return t("Find a product below to read it.");
	}

	function homeHtml(data) {
		var html = '<div class="pim-top"><div><h1>' + esc(data.first_name ? t("Hello {0}", [data.first_name]) : t("Hello")) + "</h1>";
		html +=
			'<p class="pim-muted">' +
			esc(data.groups.length || (data.photos || []).length ? t("Here is what needs you, first things first.") : t("Nothing is waiting for you.") + " " + firstStep(data)) +
			"</p></div>";
		if (data.can_add) {
			html +=
				'<button class="pim-btn primary big" data-go="add">' + icon("plus") + esc(t("Add a product")) + "</button>";
		}
		html += "</div>" + searchHtml("", t("Find a product by name, brand or code"));
		data.groups.forEach(function (group) {
			html += '<section class="pim-card"><h2>' + esc(group.title) + ' <span class="pim-count">' + group.count + "</span></h2>";
			html += group.rows.map(rowHtml).join("");
			if (group.opens) {
				html += '<button class="pim-btn" data-go="' + esc(group.opens) + '">' + esc(t("Read the reasons and decide")) + "</button>";
			} else if (group.count > group.rows.length) {
				html += '<button class="pim-btn link" data-go="products">' + esc(t("See all products")) + "</button>";
			}
			html += "</section>";
		});
		if ((data.photos || []).length) {
			html += '<section class="pim-card"><h2>' + esc(t("Photos waiting to become products")) + ' <span class="pim-count">' + data.photos.length + "</span></h2>";
			data.photos.slice(0, 6).forEach(function (row) {
				html +=
					'<a class="pim-row" href="/desk/pim-home/photos/' +
					encodeURIComponent(row.name) +
					'" data-go="photos" data-name="' +
					esc(row.name) +
					'">' +
					thumb(row.picture) +
					'<span class="pim-row-main"><span class="pim-row-name">' +
					esc(row.title) +
					'</span><span class="pim-muted">' +
					esc(count(row.count, "photo", "photos") + " · " + row.by) +
					"</span></span></a>";
			});
			html += "</section>";
		}
		var stages = [
			["draft", t("Drafts"), data.counts.drafts],
			["waiting", t("Being checked"), data.counts.waiting],
			["approved", t("Approved"), data.counts.approved],
		];
		html += '<section class="pim-stages" aria-label="' + esc(t("All products by stage")) + '">';
		stages.forEach(function (stage) {
			html +=
				'<button data-go="products" data-stage="' + stage[0] + '"><strong>' + stage[2] + "</strong>" + esc(stage[1]) + "</button>";
		});
		return html + "</section>";
	}

	// ---- Google's category (D58) --------------------------------------------------------------

	function googleHtml(p) {
		var g = p.google;
		if (!g) return "";
		var html = "<p>" + (g.path ? esc(g.path) + " " : "") + pill(g.mark) + "</p>";
		if (g.path_fr) html += '<p class="pim-help" lang="fr">' + esc(g.path_fr) + "</p>";
		if (g.reason) html += '<p class="pim-help">' + esc(g.reason) + "</p>";
		if (g.note) html += "<p>" + (g.sent_back ? "<strong>" + esc(t("A PIM Manager asks for another one:")) + "</strong> " : "") + esc(g.note) + "</p>";
		if (g.waiting && !g.can_decide) html += '<p class="pim-help">' + esc(t("A PIM Manager will check this. You can carry on with the product.")) + "</p>";
		var buttons = "";
		if (g.can_decide) {
			buttons += '<button type="button" class="pim-btn primary" data-act="google-confirm">' + esc(t("Confirm")) + "</button>";
			buttons += '<button type="button" class="pim-btn" data-act="google-back">' + esc(t("Send back")) + "</button>";
		} else if (g.can_confirm) buttons += '<button type="button" class="pim-btn primary" data-act="google-confirm">' + esc(t("Yes, use it")) + "</button>";
		if (g.can_choose) buttons += '<button type="button" class="pim-btn" data-act="google-choose">' + esc(g.path ? t("Choose another one") : t("Choose")) + "</button>";
		return html + (buttons ? '<div class="pim-actions">' + buttons + "</div>" : "");
	}

	// The PIM Manager's list: broad categories to decide on, then what is worth a look.
	function googleListHtml(data) {
		var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-go="home">' + esc(t("Back")) + '</button></div><div class="pim-top"><h1>' + esc(t("Google categories to decide on")) + "</h1></div>";
		html += '<p class="pim-muted">' + esc(t("Each of these has a category with more exact ones below it, and a reason. A broad category is not sent to Google. The product can be checked and sold meanwhile.")) + "</p>";
		if (!data.waiting.length) html += '<section class="pim-card"><p>' + esc(t("Nothing is waiting for you.")) + "</p></section>";
		data.waiting.forEach(function (row) {
			var data_name = ' data-name="' + esc(row.name) + '"';
			html += '<section class="pim-card" data-google="' + esc(row.name) + '">' + googleRowHtml(row);
			html += '<div class="pim-actions"><button type="button" class="pim-btn primary" data-act="google-confirm"' + data_name + ">" + esc(t("Confirm")) + "</button>";
			html += '<button type="button" class="pim-btn" data-act="google-choose"' + data_name + ">" + esc(t("Choose a better one")) + "</button>";
			html += '<button type="button" class="pim-btn" data-act="google-back"' + data_name + ">" + esc(t("Send back")) + "</button></div></section>";
		});
		data.look.forEach(function (group) {
			html += '<details class="pim-look"><summary>' + esc(group.title) + " (" + group.rows.length + ")</summary>";
			html += group.rows.map(function (row) {
				return '<div class="pim-google-row">' + googleRowHtml(row) + "</div>";
			}).join("") + "</details>";
		});
		return html;
	}

	function googleRowHtml(row) {
		var html = '<h2><a href="/desk/pim-home/product/' + encodeURIComponent(row.name) + '" data-go="product" data-name="' + esc(row.name) + '">' + esc(row.product_name) + "</a></h2>";
		if (row.path) html += "<p>" + esc(row.path) + "</p>";
		var why = [row.reason, row.note].filter(Boolean).join(": ");
		if (why) html += '<p class="pim-muted">' + esc(why) + "</p>";
		if (row.alone) html += '<p class="pim-help">' + esc(t("Chosen and confirmed by {0}. Nobody else has looked.", [row.by])) + "</p>";
		else {
			if (row.by) html += '<p class="pim-help">' + esc(t("Asked for by {0}", [row.by])) + "</p>";
			if (row.confirmed_by) html += '<p class="pim-help">' + esc(t("Confirmed by {0}", [row.confirmed_by])) + "</p>";
		}
		return html;
	}

	function searchHtml(value, label) {
		return (
			'<form class="pim-search" data-form="search" role="search">' +
			icon("search") +
			'<input type="search" name="search" aria-label="' +
			esc(label) +
			'" placeholder="' +
			esc(label) +
			'" value="' +
			esc(value) +
			'"></form>'
		);
	}

	function productsHtml(view) {
		var chips = [
			["", t("All")],
			["draft", t("Drafts")],
			["waiting", t("Being checked")],
			["approved", t("Approved")],
		];
		var html = '<div class="pim-top"><h1>' + esc(t("Products")) + "</h1>";
		if (view.can_add) {
			html += '<button class="pim-btn primary" data-go="add">' + icon("plus") + esc(t("Add a product")) + "</button>";
		}
		html += "</div>" + searchHtml(view.search, t("Find a product by name, brand or code"));
		html += '<div class="pim-chips">';
		chips.forEach(function (chip) {
			html +=
				'<button class="pim-chip" aria-pressed="' +
				(view.stage === chip[0]) +
				'" data-act="stage" data-stage="' +
				chip[0] +
				'">' +
				esc(chip[1]) +
				"</button>";
		});
		html += '</div><section class="pim-card pim-list">';
		if (view.rows.length) html += view.rows.map(rowHtml).join("");
		else {
			html += '<div class="pim-empty"><p>' + esc(view.search ? t("No product matches “{0}”.", [view.search]) : t("No products here yet.")) + "</p></div>";
		}
		html += "</section>";
		if (view.more) html += '<button class="pim-btn wide" data-act="more">' + esc(t("Show more")) + "</button>";
		return (
			html +
			'<p class="pim-foot"><a href="/desk/pim-product-model">' +
			esc(t("Change many at once, import or download a sheet")) +
			"</a></p>"
		);
	}

	function addHtml(view) {
		var few = view.families.length <= 12;
		var html =
			'<div class="pim-narrow"><button class="pim-btn link back" data-go="home">' +
			esc(t("Back")) +
			"</button><h1>" +
			esc(t("Add a product")) +
			'</h1><p class="pim-muted">' +
			esc(t("What do you have in front of you?")) +
			'</p><button class="pim-btn wide pim-from-photos" data-go="photos">' +
			icon("picture") +
			esc(t("The goods: start from photos")) +
			'</button><button class="pim-btn wide pim-from-photos" data-go="items">' +
			icon("search") +
			esc(t("A stock item in ERPNext: bring in stock items")) +
			'</button><button class="pim-btn wide pim-from-photos" data-act="by-name" aria-controls="pim-by-name" aria-expanded="' +
			!!view.by_name +
			'">' +
			icon("plus") +
			esc(t("Only its name: type it in")) +
			'</button><form data-form="add" class="pim-card" id="pim-by-name"' +
			(view.by_name ? "" : " hidden") +
			'><p class="pim-muted">' +
			esc(t("Two answers start it. You can add the rest now or come back later.")) +
			"</p>";
		html +=
			'<div class="pim-field"><label for="pim-new-name">' +
			esc(t("What is it called?")) +
			'</label><input id="pim-new-name" name="product_name" autocomplete="off" maxlength="140" placeholder="' +
			esc(t("For example Claw Hammer 16oz")) +
			'"></div>';
		html += '<div class="pim-field"><span class="pim-label" id="pim-kind-label">' + esc(t("What kind of product is it?")) + "</span>";
		if (!view.families.length) {
			html += '<p class="pim-muted">' + esc(t("No kinds of product are set up yet. Ask a PIM Manager to add one.")) + "</p>";
		} else if (few) {
			html += '<div class="pim-chips" role="group" aria-labelledby="pim-kind-label">';
			view.families.forEach(function (family) {
				html +=
					'<button type="button" class="pim-chip" data-act="family" data-value="' +
					esc(family.value) +
					'" aria-pressed="' +
					(view.family === family.value) +
					'">' +
					esc(family.label) +
					"</button>";
			});
			html += "</div>";
		} else html += pickHtml("family", view.family, view.family_label, t("Choose the kind of product"));
		html +=
			kindHelp() +
			'</div><div class="pim-field"><span class="pim-label">' +
			esc(t("Pictures")) +
			' <span class="pim-muted">' +
			esc(t("you can add them later")) +
			'</span></span><div class="pim-pictures">' +
			view.files
				.map(function (file) {
					return '<span class="pim-picture"><img alt="" src="' + esc(file.preview) + '"></span>';
				})
				.join("") +
			addPictureHtml() +
			"</div></div>";
		return (
			html +
			'<div class="pim-error" role="alert" hidden></div><button class="pim-btn primary big wide" type="submit">' +
			esc(t("Save and continue")) +
			"</button></form></div>"
		);
	}

	// Whether the person may add kinds and choices themselves, or has to ask.
	function manages() {
		var roles = (root.frappe && root.frappe.user_roles) || [];
		return roles.indexOf("PIM Manager") !== -1 || roles.indexOf("System Manager") !== -1;
	}

	// Under every box that asks the kind: what to do when none fits.
	function kindHelp() {
		return (
			'<p class="pim-help">' +
			esc(t("The kind decides which details are asked for.")) +
			" " +
			(manages()
				? esc(t("None fits?")) + ' <a href="/desk/pim-product-family">' + esc(t("Add a kind, or take a ready-made one")) + "</a>"
				: esc(t("None fits? Do not take a wrong one: ask a PIM Manager to add it."))) +
			"</p>"
		);
	}

	// Two names with no word in common are probably not the same goods.
	function alike(product, item) {
		function words(text) {
			return plainLetters(text)
				.split(/[^a-z0-9]+/)
				.filter(function (word) {
					return word.length > 2 && /[a-z]/.test(word);
				});
		}
		var mine = words(product);
		var theirs = words(item);
		return !mine.length || !theirs.length || mine.some(function (word) {
			return theirs.some(function (other) {
				return other.indexOf(word) === 0 || word.indexOf(other) === 0;
			});
		});
	}

	// The one kind that every ticked item points to, or null.
	function kindOf(chosen) {
		var kinds = Object.keys(chosen).map(function (code) {
			return chosen[code];
		});
		return kinds.length && kinds[0].value && kinds.every(function (kind) {
			return kind.value === kinds[0].value;
		}) ? kinds[0] : null;
	}

	// ---- Bringing in ERPNext's stock items ----------------------------------------------------

	function itemsHtml(view) {
		var chosen = Object.keys(view.chosen).length;
		var html =
			'<button class="pim-btn link back" data-go="add">' +
			esc(t("Back")) +
			"</button><h1>" +
			esc(t("Bring in stock items")) +
			'</h1><p class="pim-muted">' +
			esc(t("ERPNext has these and the PIM does not yet. Choose some that are the same kind of product. Each becomes a draft, with its name, brand and picture from ERPNext. Nothing goes to a shop.")) +
			"</p>";
		if (view.result) html += broughtInHtml(view.result);
		// What was asked is done: the next step is the product, not an empty form.
		if (view.result && view.result.made.length && !view.result.failed.length && !view.again_items) {
			return html + '<button class="pim-btn wide" data-act="more-goods">' + esc(t("Bring in more stock items")) + "</button>";
		}
		if (!view.groups.length) {
			return html + '<div class="pim-card">' + esc(t("Every stock item is in the PIM already.")) + "</div>";
		}
		html += searchHtml(view.search, t("Find a stock item by name or code"));
		html += '<div class="pim-field"><label for="pim-item-group">' + esc(t("Item group in ERPNext")) + '</label><select id="pim-item-group" data-act="item-group"><option value="">' + esc(t("All of them")) + "</option>";
		view.groups.forEach(function (group) {
			html += '<option value="' + esc(group.name) + '"' + (group.name === view.group ? " selected" : "") + ">" + esc(group.name + " (" + group.items + ")") + "</option>";
		});
		html += '</select></div><section class="pim-card" aria-label="' + esc(t("Stock items")) + '">';
		if (!view.rows.length) html += '<p class="pim-muted">' + esc(t("Nothing found. Try another word or another group.")) + "</p>";
		view.rows.forEach(function (row) {
			html +=
				'<label class="pim-row pim-tick"><input type="checkbox" data-act="tick" data-code="' +
				esc(row.code) +
				'"' +
				(view.chosen[row.code] ? " checked" : "") +
				">" +
				thumb(row.picture) +
				'<span class="pim-row-main"><span class="pim-row-name">' +
				esc(row.name) +
				'</span><span class="pim-muted">' +
				esc([row.name === row.code ? "" : row.code, row.brand, view.group ? "" : row.item_group, row.versions ? count(row.versions, "version", "versions") : ""].filter(Boolean).join(" · ")) +
				"</span></span></label>";
		});
		html += "</section>";
		if (view.more) html += '<button class="pim-btn wide" data-act="more-items">' + esc(t("Show more")) + "</button>";
		return (
			html +
			'<div class="pim-card pim-bring"><div class="pim-field"><span class="pim-label">' +
			esc(t("What kind of product are they?")) +
			"</span><div data-kind-box>" +
			itemsKindHtml(view) +
			'</div></div><div class="pim-error" role="alert" hidden></div><button class="pim-btn primary big wide" data-act="bring"' +
			(chosen ? "" : " disabled") +
			">" +
			esc(bringWords(chosen)) +
			"</button></div>"
		);
	}

	function itemsKindHtml(view) {
		return (
			pickHtml("family", view.family, view.family_label, t("Choose the kind of product")) +
			(view.family && view.family_offered ? '<p class="pim-help"><strong>' + esc(t("Suggested from the item group in ERPNext. Change it if it is wrong.")) + "</strong></p>" : "") +
			kindHelp()
		);
	}

	function bringWords(chosen) {
		if (!chosen) return t("Tick the stock items first");
		return chosen === 1 ? t("Start 1 product") : t("Start {0} products", [chosen]);
	}

	function broughtInHtml(result) {
		var html = '<section class="pim-card pim-brought" role="status">';
		if (result.made.length === 1) {
			var one = result.made[0];
			html +=
				"<h2>" + esc(t("1 draft product started")) + "</h2><p>" + esc(one.product_name) + (one.picture ? "" : ' <span class="pim-muted">' + esc(t("needs a picture")) + "</span>") +
				'</p><button class="pim-btn primary big wide" data-go="product" data-name="' + esc(one.name) + '">' + esc(t("Open it and fill in the rest")) + "</button>";
		} else if (result.made.length) {
			html += "<h2>" + esc(t("{0} draft products started", [result.made.length])) + '</h2><p class="pim-muted">' + esc(t("Open each one and fill in the rest.")) + '</p><ul class="pim-lines">';
			result.made.forEach(function (row) {
				html +=
					'<li><a href="/desk/pim-home/product/' +
					encodeURIComponent(row.name) +
					'" data-go="product" data-name="' +
					esc(row.name) +
					'">' +
					esc(row.product_name) +
					"</a>" +
					(row.picture ? "" : '<span class="pim-muted">' + esc(t("needs a picture")) + "</span>") +
					"</li>";
			});
			html += "</ul>";
		}
		if (result.failed.length) {
			html += "<h2>" + esc(result.failed.length === 1 ? t("1 was not started") : t("{0} were not started", [result.failed.length])) + '</h2><ul class="pim-lines">';
			result.failed.forEach(function (row) {
				html += "<li><span><strong>" + esc(row.label) + '</strong><span class="pim-muted">' + esc(row.message) + "</span></span>" + (row.set_up ? '<button class="pim-btn small" data-act="set-up" data-code="' + esc(row.code) + '">' + esc(t("Set up this kind for it")) + "</button>" : "") + "</li>";
			});
			html += "</ul>";
		}
		return html + "</section>";
	}

	// ---- Starting from photos (D37) -----------------------------------------------------------

	function photosHtml(view) {
		var page = view.page;
		var html =
			'<div class="pim-narrow pim-check-in"><div class="pim-bar-top"><button class="pim-btn link back" data-go="add">' +
			esc(t("Back")) +
			'</button><span class="pim-saved" role="status" aria-live="polite"></span></div><h1>' +
			esc(t("Start from photos")) +
			'</h1><p class="pim-muted">' +
			esc(page.taken_by ? t("{0} took these photos.", [page.taken_by]) : t("Take the ones that apply. Good light, no flash on shiny labels, one product at a time.")) +
			"</p>" +
			(page.many_at_once ? '<a class="pim-btn wide" href="/desk/pim-many-photos">' + esc(t("Photos of many products at once")) + "</a>" : "");
		var photos = barcodeHtml(view);
		[
			["pack", t("1. In its pack, still closed")],
			["item", t("2. The product, out of its pack")],
		].forEach(function (group) {
			photos += '<section class="pim-card"><h2>' + esc(group[1]) + '</h2><div class="pim-pictures">';
			page.slots.forEach(function (slot) {
				if (slot.group !== group[0]) return;
				var taken = page.photos.filter(function (photo) {
					return photo.slot === slot.slot;
				});
				taken.forEach(function (photo) {
					photos += photoHtml(photo);
				});
				if (!taken.length || page.many.indexOf(slot.slot) !== -1) photos += slotHtml(slot);
			});
			photos += "</div></section>";
		});
		photos += measuresHtml(view) + voiceHtml(view);
		var step = '<div class="pim-photo-step">' + photoStepHtml(view) + "</div>";
		// Once there is something to answer, it comes first and the photos follow.
		return html + (asksWhat(view) ? step + photos : photos + step) + "</div>";
	}

	// D57, while a PIM Manager has switched it on: the barcode, read by the phone or typed. It comes
	// before the photos, because goods that are here already need none.
	function barcodeHtml(view) {
		var measures = view.page.measures;
		if (!measures) return "";
		var html = '<section class="pim-card pim-barcode"><h2>' + esc(t("Barcode")) + '</h2><form data-form="barcode">';
		html += field(t("The digits under the barcode"), barcodeBox("pim-pack-barcode", measures.barcode, ' name="barcode"'), {
			id: "pim-pack-barcode",
			help: t("Leave it empty if the pack has none."),
		});
		html += '<div class="pim-error" role="alert" hidden></div></form>';
		// With photos, the same list stands beside the name (makeHtml).
		if (!view.page.photos.length && measures.barcode && view.known) {
			html += view.known.length ? sameHtml(view.known, true) : '<p class="pim-help" role="status">' + esc(t("No goods here have this barcode yet. Take the photos.")) + "</p>";
		}
		return html + "</section>";
	}

	function barcodeBox(id, value, extra) {
		return (
			'<span class="pim-typed"><input id="' + id + '" inputmode="numeric" autocomplete="off" maxlength="20" value="' + esc(value || "") + '"' + (extra || "") + ">" +
			(canScan() ? '<button type="button" class="pim-btn" data-act="scan" data-into="' + id + '">' + esc(t("Scan")) + "</button>" : "") +
			"</span>"
		);
	}

	function canScan() {
		return Boolean(root.frappe && root.frappe.ui && root.frappe.ui.Scanner && root.navigator && root.navigator.mediaDevices);
	}

	// A scanner gives a short UPC-E code as its 8 digits; the number the maker was given has 12.
	function wholeBarcode(text, format) {
		var code = String(text || "").trim();
		if (format !== "UPC_E" || !/^[01]\d{7}$/.test(code)) return code;
		var d = code.slice(1, 7);
		var last = d.charAt(5);
		var body = last <= "2" ? d.slice(0, 2) + last + "0000" + d.slice(2, 5) : last === "3" ? d.slice(0, 3) + "00000" + d.slice(3, 5) : last === "4" ? d.slice(0, 4) + "00000" + d.charAt(4) : d.slice(0, 5) + "0000" + last;
		return code.charAt(0) + body + code.charAt(7);
	}

	// D57: the size and weight, measured while the pack is in hand.
	function measuresHtml(view) {
		var measures = view.page.measures;
		if (!measures || !view.page.photos.length) return "";
		return (
			'<section class="pim-card pim-measures"><h2>' + esc(t("Size and weight of the pack")) + '</h2><p class="pim-help">' +
			esc(t("Measure it closed, and weigh it, if you have a tape and a scale here. Whoever finishes the product finds it filled in.")) +
			'</p><form data-form="measures">' + measureBoxes(measures, measures, "pim-m") +
			(measures.measured ? '<p class="pim-help">' + esc(measures.measured) + "</p>" : "") +
			'<div class="pim-error" role="alert" hidden></div><button class="pim-btn wide" type="submit">' + esc(t("Save size and weight")) + "</button></form></section>"
		);
	}

	// D47, while a PIM Manager has switched it on: say what the photos do not show.
	function voiceHtml(view) {
		var voice = view.page.voice;
		if (!voice || !view.page.photos.length) return "";
		var html = '<section class="pim-card pim-voice"><h2>' + esc(t("Voice note")) + "</h2>";
		if (view.recording) {
			html += '<p role="status">' + esc(t("Recording. Say what it is, how many came, and what is in the box.")) + '</p><button class="pim-btn primary big wide" data-act="voice-stop">' + esc(t("Stop")) + ' <span class="pim-voice-time" aria-hidden="true">' + clock(view.recording.seconds) + "</span></button>";
		} else if (view.sending_voice) {
			html += '<p role="status">' + esc(t("Keeping the recording…")) + "</p>";
		} else if (!voice.url && !voice.words) {
			html += '<p class="pim-help">' + esc(t("Say what the photos do not show, in up to {0} minutes. Leave out names and phone numbers of people.", [Math.round(voice.most_seconds / 60)]) + (voice.writes ? " " + t("OpenAI writes it down.") : "")) + "</p>";
			html += canRecord()
				? '<button class="pim-btn wide" data-act="voice-start">' + esc(t("Record a voice note")) + "</button>"
				: '<label class="pim-btn wide">' + esc(t("Add a recording")) + '<input class="pim-file" type="file" accept="audio/*" data-act="voice-file"></label>';
		} else {
			if (voice.url) html += '<audio controls preload="metadata" src="' + esc(voice.url) + '" aria-label="' + esc(t("The voice note")) + '"></audio>';
			if (voice.state === "Writing") html += '<p role="status">' + esc(voice.message || t("Writing it down… You need not wait for it.")) + "</p>";
			if (voice.state === "Could not write") html += '<div class="pim-note"><strong>' + esc(t("It could not be written down.")) + "</strong><p>" + esc(voice.message) + "</p></div>";
			html += field(t("What was said"), '<textarea id="pim-voice-words" rows="4" maxlength="4000" data-act="voice-words">' + esc(voice.words) + "</textarea>", {
				id: "pim-voice-words",
				help: voice.state === "Written" ? t("Correct what was heard wrong. It is kept with the product, and the recording is then removed.") : t("Listen and write it here. It is kept with the product, and the recording is then removed."),
			});
			if (voice.url && voice.writes && voice.state !== "Writing" && voice.state !== "Written") html += '<button class="pim-btn" data-act="voice-write">' + esc(t("Write it down for me")) + "</button> ";
			html += '<button class="pim-btn link" data-act="voice-remove">' + esc(t("Remove the voice note")) + "</button>";
		}
		return html + "</section>";
	}

	function clock(seconds) {
		return Math.floor(seconds / 60) + ":" + ("0" + (seconds % 60)).slice(-2);
	}

	function canRecord() {
		return Boolean(root.MediaRecorder && root.navigator && root.navigator.mediaDevices);
	}

	function slotHtml(slot) {
		return (
			'<label class="pim-picture add">' +
			icon("plus") +
			"<span>" +
			esc(slot.label) +
			'</span><input type="file" accept="image/jpeg,image/png,image/webp,image/gif" data-act="photo" data-slot="' +
			esc(slot.slot) +
			'"></label>'
		);
	}

	function photoHtml(photo) {
		return (
			'<span class="pim-picture' +
			(photo.take_again ? " again" : "") +
			'"><img alt="' +
			esc(photo.label) +
			'" src="' +
			esc(photo.url) +
			'"><span class="pim-photo-label">' +
			esc(photo.label) +
			'</span><button class="pim-btn small" data-act="remove-photo" data-photo="' +
			esc(photo.photo) +
			'">' +
			esc(photo.take_again ? t("Take again") : t("Remove")) +
			"</button>" +
			(photo.take_again ? '<span class="pim-help">' + esc(photo.take_again) + "</span>" : "") +
			"</span>"
		);
	}

	function asksWhat(view) {
		var page = view.page;
		if (!page.photos.length || page.read_state === "Reading") return false;
		return !page.reads || page.read_state !== "Not read" || !!view.typing;
	}

	// The step after the photos: read them, or say what it is. The next product can be photographed at any time.
	function photoStepHtml(view) {
		var page = view.page;
		if (!page.photos.length) return '<p class="pim-muted">' + esc(t("The first photo starts it.")) + "</p>";
		var next = '<button class="pim-btn wide" data-act="next-photos">' + esc(t("Photograph the next product")) + '</button><p class="pim-help">' + esc(t("These photos stay under My Work until someone finishes them.")) + "</p>";
		if (page.read_state === "Reading") {
			return '<div class="pim-card" role="status"><h2>' + esc(t("Reading the photos…")) + "</h2><p>" + esc(page.read_message || t("This takes about a minute. You need not wait for it.")) + "</p>" + next + '<button class="pim-btn link" data-act="type-it">' + esc(t("Type it yourself instead")) + "</button></div>";
		}
		if (!asksWhat(view)) {
			return '<div class="pim-card"><button class="pim-btn primary big wide" data-act="read-photos">' + esc(t("Read the photos")) + '</button><p class="pim-help">' + esc(t("The AI reads the name, brand and details from them. You check what it read.")) + "</p>" + next + '<button class="pim-btn link" data-act="type-it">' + esc(t("Type it yourself instead")) + "</button></div>";
		}
		return makeHtml(view) + '<div class="pim-check-in-end">' + next + '<button class="pim-btn link" data-act="throw-away">' + esc(t("Remove these photos")) + "</button></div>";
	}

	// Goods that look the same. Before there are photos there is nothing to put with them, so it opens them.
	function sameHtml(rows, open, chosen) {
		var html = '<div class="pim-note"><strong>' + esc(t("It may be here already:")) + '</strong><ul class="pim-lines">';
		rows.forEach(function (row) {
			var why = row.product ? row.why : open ? t("{0}. ERPNext has it, the PIM does not yet. Take the photos, then choose it here.", [row.why]) : t("{0}. ERPNext has it, the PIM does not yet.", [row.why]);
			html += "<li><span><strong>" + esc(row.label) + '</strong><span class="pim-muted">' + esc(why) + "</span></span>";
			if (row.product) {
				html += open
					? '<button type="button" class="pim-btn small" data-go="product" data-name="' + esc(row.product) + '">' + esc(t("Open it")) + "</button>"
					: '<button type="button" class="pim-btn small" data-act="same-goods" data-product="' + esc(row.product) + '">' + esc(t("It is this one")) + "</button>";
			}
			else if (!open) {
				html += '<button type="button" class="pim-btn small" data-act="same-item" data-item="' + esc(row.item) + '" aria-pressed="' + (chosen === row.item) + '">' + esc(chosen === row.item ? t("Chosen. Undo") : t("Bring in this item")) + "</button>";
			}
			html += "</li>";
		});
		return html + "</ul>" + (chosen ? "<p>" + esc(t("The photos and this stock item become one product when you save.")) + "</p>" : "") + "</div>";
	}

	function makeHtml(view) {
		var page = view.page;
		var form = view.form;
		var read = page.read_state === "Read";
		var html = '<form data-form="make" class="pim-card"><h2>' + esc(read ? t("Is this right?") : t("What is it?")) + "</h2>";
		if (page.read_state === "Could not read") {
			html += '<div class="pim-note"><strong>' + esc(t("The photos could not be read.")) + "</strong><p>" + esc(page.read_message) + "</p></div>";
		}
		if (page.same.length) {
			html += sameHtml(page.same, false, form.erp_item);
		}
		html += field(t("What is it called?"), '<input id="pim-new-name" name="product_name" autocomplete="off" maxlength="140" value="' + esc(form.product_name) + '">', {
			id: "pim-new-name",
			needed: true,
			help: t("Size first if it has one, then the brand and what it is, such as 20mm Total Drill Bit. No quantity."),
		});
		html += field(t("What kind of product is it?"), pickHtml("family", form.family, form.family_label, t("Choose the kind of product")) + kindHelp(), { needed: true });
		html += field(t("Brand"), pickHtml("brand", form.brand, form.brand, t("Choose a brand, or leave empty")), {
			help: page.read.brand_as_printed ? t("The pack says “{0}”, which is not in the list. Check the spelling, or ask a PIM Manager to add it.", [page.read.brand_as_printed]) : "",
		});
		html += field(t("Maker's model number"), '<input id="pim-new-model" name="manufacturer_model" value="' + esc(form.manufacturer_model) + '">', { id: "pim-new-model" });
		if (page.read.quantity) html += '<p class="pim-help">' + esc(t("One pack holds {0}. This is kept with the product.", [page.read.quantity])) + "</p>";
		if (page.read.versions.length) html += '<p class="pim-help">' + esc(t("Seen in the photos: {0}. You add these versions on the next page.", [page.read.versions.join(", ")])) + "</p>";
		var printed = page.photos.filter(function (photo) {
			return photo.text;
		});
		if (printed.length) {
			html += '<details class="pim-more"><summary>' + esc(t("See every word that was read")) + "</summary>";
			printed.forEach(function (photo) {
				html += "<p><strong>" + esc(photo.label) + "</strong><br>" + esc(photo.text).replace(/\n/g, "<br>") + "</p>";
			});
			html += "</details>";
		}
		return html + '<div class="pim-error" role="alert" hidden></div><button class="pim-btn primary big wide" type="submit">' + esc(t("Save and continue")) + "</button></form>";
	}

	// ---- What the AI suggests, beside the box it is for ---------------------------------------

	function tipHtml(tip) {
		var html = '<div class="pim-tip"><span class="pim-tip-head">' + esc(tip.head) + "</span>";
		html += tip.html ? '<div class="pim-formatted">' + tip.html + "</div>" : "<p>" + esc(tip.value).replace(/\n/g, "<br>") + "</p>";
		if (tip.risk) html += '<p class="pim-help">' + esc(tip.may_use ? t("Check this one with care: {0}. You will be asked where you read it.", [tip.risk]) : t("A PIM Manager decides on this one: {0}.", [tip.risk])) + "</p>";
		(tip.read_from || []).forEach(function (source) {
			html += source.picture
				? '<a class="pim-from" href="' + esc(source.picture) + '" target="_blank" rel="noopener"><img alt="" src="' + esc(source.picture) + '">' + esc(source.label) + "</a>"
				: '<span class="pim-from">' + esc(source.label) + "</span>";
		});
		html += '<div class="pim-actions">';
		if (tip.may_use) html += '<button type="button" class="pim-btn small primary" ' + tip.data + ' data-use="1">' + esc(t("Use")) + "</button>";
		return html + '<button type="button" class="pim-btn small" ' + tip.data + ' data-use="0">' + esc(t("Leave out")) + "</button></div></div>";
	}

	function tipsIn(view, part) {
		return ((view.ai && view.ai.rows) || []).filter(function (row) {
			return row.part === part;
		});
	}

	function tipFor(view, box) {
		return ((view.ai && view.ai.rows) || [])
			.filter(function (row) {
				return row.box === box;
			})
			.map(function (row) {
				return aiTip(row, t("Suggested"));
			})
			.join("");
	}

	function aiTip(row, head) {
		return tipHtml(Object.assign({}, row, { head: head, data: 'data-act="answer" data-row="' + esc(row.row) + '"' }));
	}

	// Suggestions this page has no box for: the search text, French, the Google category.
	function otherTips(view, part) {
		var rows = tipsIn(view, part).filter(function (row) {
			return !row.box;
		});
		if (!rows.length) return "";
		return (
			'<details class="pim-more"><summary>' +
			esc(t("{0} for search engines and other languages", [count(rows.length, "suggestion", "suggestions")])) +
			"</summary>" +
			rows
				.map(function (row) {
					return aiTip(row, row.label);
				})
				.join("") +
			"</details>"
		);
	}

	function aiBanner(view) {
		var ai = view.ai;
		if (!ai) return "";
		if (ai.writing) return '<div class="pim-ai" role="status">' + esc(ai.waits || t("The AI is writing suggestions from the photos. You can go on meanwhile.")) + "</div>";
		if (ai.rows.length) {
			var html = '<div class="pim-ai">' + esc(t("{0} from the AI to look at, beside the boxes. Nothing is used until you press Use.", [count(ai.rows.length, "suggestion", "suggestions")]));
			if (ai.questions.length) {
				html += '<details class="pim-more"><summary>' + esc(t("{0} it could not answer", [count(ai.questions.length, "thing", "things")])) + "</summary><ul>";
				ai.questions.forEach(function (question) {
					html += "<li>" + esc(question) + "</li>";
				});
				html += "</ul></details>";
			}
			return html + "</div>";
		}
		if (!ai.can_ask || !(view.product.pictures.length || view.product.documents.length)) return "";
		return (
			'<div class="pim-ai">' +
			(ai.message ? "<p>" + esc(ai.message) + "</p>" : "") +
			'<button class="pim-btn small" data-act="ask-ai">' +
			esc(t("Suggest words and details from the pictures")) +
			"</button></div>"
		);
	}

	function addPictureHtml() {
		return (
			'<label class="pim-picture add">' +
			icon("plus") +
			"<span>" +
			esc(t("Add pictures")) +
			'</span><input type="file" accept="image/jpeg,image/png,image/webp,image/gif" multiple data-act="files"></label>'
		);
	}

	function pickHtml(kind, value, label, empty, box, extra) {
		return (
			'<button type="button" class="pim-pick" data-act="pick" data-kind="' +
			esc(kind) +
			'" data-value="' +
			esc(value || "") +
			'"' +
			(box ? ' data-box="' + esc(box) + '"' : "") +
			(extra || "") +
			"><span" +
			(value ? "" : ' class="pim-muted"') +
			">" +
			esc(value ? label || value : empty) +
			"</span>" +
			icon("down") +
			"</button>"
		);
	}

	function field(label, control, options) {
		var o = options || {};
		return (
			'<div class="pim-field"><label' +
			(o.id ? ' for="' + esc(o.id) + '"' : "") +
			">" +
			esc(label) +
			(o.needed ? ' <span class="pim-need">' + esc(t("needed")) + "</span>" : "") +
			"</label>" +
			control +
			(o.help ? '<p class="pim-help">' + esc(o.help) + "</p>" : "") +
			"</div>"
		);
	}

	function input(id, box, value, type, extra) {
		return (
			'<input id="' + esc(id) + '" data-box="' + esc(box) + '" type="' + (type || "text") + '" value="' + esc(value) + '" ' + (extra || "") + ">"
		);
	}

	// Under choices: how one that is missing gets there.
	function missingChoice(attribute, label, p) {
		if (!p) return "";
		return p.can_add_choices
			? '<button type="button" class="pim-btn link small" data-act="add-choice" data-attribute="' + esc(attribute) + '" data-label="' + esc(label) + '">' + esc(t("Not here? Add a choice")) + "</button>"
			: '<p class="pim-help">' + esc(t("Not here? Ask a PIM Manager to add it.")) + "</p>";
	}

	function detailHtml(detail, p) {
		var id = "pim-d-" + detail.attribute;
		var box = "details." + detail.attribute;
		var options = { id: id, needed: detail.required, help: detail.help };
		var value = detail.value;
		var control;
		if (!detail.has_box) {
			control = '<p class="pim-muted">' + esc(detail.shown || t("Filled in on the full form.")) + "</p>";
		} else if (detail.kind === "Select" || detail.kind === "Multi Select") {
			var chosen = detail.kind === "Select" ? (value ? [value] : []) : value || [];
			if (detail.kind === "Select" && detail.options.length > 8) {
				control = '<select id="' + esc(id) + '" data-box="' + esc(box) + '"><option value=""></option>';
				detail.options.forEach(function (option) {
					control +=
						'<option value="' + esc(option.value) + '"' + (value === option.value ? " selected" : "") + ">" + esc(option.label) + "</option>";
				});
				control += "</select>";
			} else {
				control = '<div class="pim-chips" id="' + esc(id) + '" role="group" aria-label="' + esc(detail.label) + '">';
				detail.options.forEach(function (option) {
					control +=
						'<button type="button" class="pim-chip" data-act="option" data-many="' +
						(detail.kind === "Multi Select" ? 1 : 0) +
						'" data-attribute="' +
						esc(detail.attribute) +
						'" data-value="' +
						esc(option.value) +
						'" aria-pressed="' +
						(chosen.indexOf(option.value) !== -1) +
						'">' +
						esc(option.label) +
						"</button>";
				});
				control += "</div>";
			}
			control += missingChoice(detail.attribute, detail.label, p);
		} else if (detail.kind === "Boolean") {
			control = '<div class="pim-chips" id="' + esc(id) + '" role="group" aria-label="' + esc(detail.label) + '">';
			[
				[1, t("Yes")],
				[0, t("No")],
			].forEach(function (answer) {
				control +=
					'<button type="button" class="pim-chip" data-act="option" data-many="0" data-attribute="' +
					esc(detail.attribute) +
					'" data-value="' +
					answer[0] +
					'" aria-pressed="' +
					(value !== null && value !== undefined && Number(value) === answer[0]) +
					'">' +
					esc(answer[1]) +
					"</button>";
			});
			control += "</div>";
		} else if (detail.kind === "Measurement") {
			control = '<div class="pim-two">' + input(id, box, value === null ? "" : value, "text", 'inputmode="decimal" data-measure="1"');
			if (detail.units.length) {
				control += '<select data-unit-of="' + esc(detail.attribute) + '" aria-label="' + esc(t("Unit")) + '">';
				detail.units.forEach(function (unit) {
					control += "<option" + (unit === detail.unit ? " selected" : "") + ">" + esc(unit) + "</option>";
				});
				control += "</select>";
			} else {
				control += pickHtml("unit", detail.unit, detail.unit, t("Unit"), "", ' data-unit-of="' + esc(detail.attribute) + '"');
			}
			control += "</div>";
		} else if (detail.kind === "Long Text") {
			control = '<textarea id="' + esc(id) + '" rows="3" data-box="' + esc(box) + '">' + esc(value) + "</textarea>";
		} else {
			var kinds = { Date: "date", URL: "url" };
			var number = detail.kind === "Integer" || detail.kind === "Decimal";
			control = input(id, box, value === null ? "" : value, kinds[detail.kind] || "text", number ? 'inputmode="decimal"' : "");
		}
		return field(detail.label, control + saidBy(detail.said_by), options);
	}

	// Who or what said a detail, for whoever checks the product (D68).
	function saidBy(words) {
		return words ? '<p class="pim-help">' + esc(words) + "</p>" : "";
	}

	function versionsHtml(view) {
		var p = view.product;
		var html = "";
		if (p.versions.length) {
			html += '<ul class="pim-lines">';
			p.versions.forEach(function (version) {
				html +=
					"<li><span><strong>" +
					esc(version.label || version.item_name || version.item) +
					'</strong><span class="pim-muted">' +
					esc([version.item, version.code !== version.item ? version.code : ""].filter(Boolean).join(" · ")) +
					"</span></span><span>" +
					version.sold_as
						.map(function (offer) {
							return '<span class="pim-tag">' + esc(offer.label) + "</span>";
						})
						.join("") +
					"</span>" +
					(p.can_add_items
						? '<span class="pim-version-acts">' +
							(version.made_here ? "" : '<button class="pim-btn small" data-act="change-item" data-kind="item" data-sku="' + esc(version.sku) + '" data-value="">' + esc(t("Change stock item")) + "</button>") +
							'<button class="pim-btn small" data-act="remove-version" data-sku="' + esc(version.sku) + '" data-label="' + esc(version.label || version.item_name || version.item) + '">' + esc(t("Remove")) + "</button></span>"
						: "") +
					"</li>";
			});
			html += "</ul>";
			if (p.can_add_items) html += '<p class="pim-help">' + esc(t("Price and stock come from the stock item, so it must be the same goods.")) + "</p>";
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
					'</div><div class="pim-error" role="alert" hidden></div><button class="pim-btn primary">' +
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
			if (makes && p.shop_needed) {
				html += field(t("Which shop or business sells it?"), pickHtml("shop", "", "", t("Choose the shop"), "product.shop_cost_centre"), {
					needed: true,
					help: t("A new stock item needs this. You choose it once for the product."),
				});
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

	function has(chosen, value) {
		return chosen.some(function (row) {
			return keyOf(row.value) === keyOf(value);
		});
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

	function placesHtml(p) {
		if (!p.versions.length) {
			return '<p class="pim-muted">' + esc(t("First link the product to its stock item, above. Then choose the places here.")) + "</p>";
		}
		var html = '<ul class="pim-lines">';
		p.places.forEach(function (place) {
			var locked = !p.can_edit || (place.on && place.fixed) || (!place.on && place.not_here);
			html +=
				'<li><label class="pim-switch"><input type="checkbox" data-act="place" data-surface="' +
				esc(place.surface) +
				'"' +
				(place.on ? " checked" : "") +
				(locked ? " disabled" : "") +
				"><span><strong>" +
				esc(place.label) +
				'</strong><span class="pim-muted">' +
				esc(place.not_here || place.hint) +
				"</span></span></label></li>";
		});
		return html + "</ul>";
	}

	// ---- Is it in the shop? ------------------------------------------------------------------

	// What the store apps say (services/in_shops.py). A draft that no shop has yet needs no such line.
	function inShopsHtml(p) {
		var rows = p.in_shops || [];
		var reached = rows.some(function (row) {
			return row.tone !== "gray" && row.key !== "not_listed" && row.key !== "not_sent";
		});
		var stopped = p.selling && (p.selling.stopped || p.selling.retired);
		if (!rows.length || (p.can_edit && !reached && !stopped)) return "";
		return (
			'<section class="pim-part pim-read" data-key="in-shops"><h2>' +
			esc(t("Is it in the shop?")) +
			'</h2><ul class="pim-lines pim-in-shops">' +
			rows
				.map(function (row) {
					return (
						"<li><strong>" + esc(row.title) + "</strong> " + pill(row) +
						(row.note ? '<p class="pim-muted">' + esc(row.note) + "</p>" : "") + "</li>"
					);
				})
				.join("") +
			"</ul></section>"
		);
	}

	// ---- Stop selling this (D64) --------------------------------------------------------------

	function stoppedHtml(p) {
		var selling = p.selling || {};
		if (!selling.stopped && !selling.retired) return "";
		var html = '<div class="pim-note" data-key="stopped"><strong>';
		if (selling.stopped) {
			html += esc(selling.by ? t("Not sold online. {0} stopped it on {1}.", [selling.by, selling.on]) : t("Not sold online.")) + "</strong>";
			if (selling.reason) html += "<p>" + esc(selling.reason).replace(/\n/g, "<br>") + "</p>";
		} else html += esc(t("Not sold online.")) + "</strong>";
		if (selling.retired) {
			html +=
				"<p>" +
				esc(t("Its Lifecycle Status is {0}. To sell it online again, a PIM Manager opens it for changes and sets Lifecycle Status to Active on the full form.", [t(selling.retired)])) +
				"</p>";
		}
		html += '<p class="pim-muted">' + esc(t("The shop till can still sell it.")) + "</p>";
		if (selling.can_sell_again) html += '<button class="pim-btn" data-act="sell-again">' + esc(t("Sell it again")) + "</button>";
		return html + "</div>";
	}

	function stopHtml(p) {
		return p.selling && p.selling.can_stop ? '<button class="pim-btn wide" data-act="stop-selling">' + esc(t("Stop selling this")) + "</button>" : "";
	}

	// ---- What each shop shows (D42) -----------------------------------------------------------

	var USUAL = "Shop's Usual";
	var OWN = "Own Choice";
	var KEPT = "Kept in the Shop";

	function modeWords(mode) {
		return { Shared: t("The shared ones"), "Own Choice": t("Its own choice"), "Kept in the Shop": t("Left as the shop has them") }[mode] || mode;
	}

	function shopsSummary(shops) {
		var other = shops.rows.filter(function (row) {
			return row.now.pictures !== "Shared" || row.now.videos_and_documents !== "Shared";
		});
		if (!other.length) return t("The same in every shop");
		return t("Different in: {0}", [
			other
				.map(function (row) {
					return row.label;
				})
				.join(", "),
		]);
	}

	// One picture, video or document, with its tick. `at` is its place in the shop, from 0.
	function shopFile(file, tick, at) {
		var name = file.label + (file.kind ? " (" + file.kind + ")" : "");
		var box = tick
			? '<input type="checkbox" data-act="' +
				tick.act +
				'" data-file="' +
				esc(file.id) +
				'"' +
				(tick.surface ? ' data-surface="' + esc(tick.surface) + '"' : "") +
				' aria-label="' +
				esc(name) +
				'"' +
				(tick.on ? " checked" : "") +
				(tick.locked ? " disabled" : "") +
				">"
			: "";
		var html = '<span class="pim-shop-file' + (tick && !tick.on ? " off" : "") + (file.group === "pictures" ? "" : " wide") + '"><label>';
		html += file.group === "pictures" ? '<img alt="' + esc(name) + '" src="' + esc(file.url) + '">' : '<span class="pim-shop-name">' + esc(name) + "</span>";
		html += box + "</label>";
		if (file.group === "pictures" && at === 0) html += '<span class="pim-main">' + esc(t("Main")) + "</span>";
		if (tick && tick.on && tick.surface && at > 0) {
			html +=
				'<button class="pim-btn small" data-act="shop-earlier" data-surface="' +
				esc(tick.surface) +
				'" data-file="' +
				esc(file.id) +
				'" aria-label="' +
				esc(t("Show {0} earlier", [name])) +
				'">' +
				esc(t("Earlier")) +
				"</button>";
		}
		return html + "</span>";
	}

	// The files of one group for one shop: chosen first, in the shop's order, then the others.
	function shopFiles(shops, row, group) {
		var mine = shops.files.filter(function (file) {
			return file.group === group;
		});
		var shown = row.shown[group];
		var own = row.now[group] === OWN;
		var ordered = shown
			.map(function (id) {
				return mine.filter(function (file) {
					return file.id === id;
				})[0];
			})
			.filter(Boolean);
		if (row.now[group] === KEPT) {
			return '<p class="pim-muted">' + esc(t("Nothing is sent. What the shop's own staff put there stays.")) + "</p>";
		}
		if (own && shops.can_choose) {
			ordered = ordered.concat(
				mine.filter(function (file) {
					return shown.indexOf(file.id) === -1;
				})
			);
		}
		if (!ordered.length) return '<p class="pim-muted">' + esc(t("None.")) + "</p>";
		return (
			'<div class="pim-shop-files">' +
			ordered
				.map(function (file) {
					var at = shown.indexOf(file.id);
					var last = group === "pictures" && shown.length === 1 && at === 0;
					return shopFile(file, own && shops.can_choose ? { act: "shop-file", surface: row.surface, on: at !== -1, locked: last } : null, at);
				})
				.join("") +
			"</div>"
		);
	}

	function shopChoice(shops, row, group, label) {
		if (!shops.can_choose) return '<p class="pim-shop-mode"><span class="pim-muted">' + esc(label) + ":</span> " + esc(modeWords(row.now[group])) + "</p>";
		var id = "pim-shop-" + group + "-" + String(row.surface).replace(/[^A-Za-z0-9_-]/g, "_");
		var modes = [USUAL, "Shared", OWN];
		if (row.may_keep || row.picked[group] === KEPT) modes.push(KEPT);
		return (
			'<div class="pim-field"><label for="' +
			id +
			'">' +
			esc(label) +
			'</label><select id="' +
			id +
			'" class="form-control" data-act="shop-mode" data-surface="' +
			esc(row.surface) +
			'" data-group="' +
			group +
			'">' +
			modes
				.map(function (mode) {
					var words = mode === USUAL ? t("As usual for this shop: {0}", [modeWords(row.usual[group]).toLowerCase()]) : modeWords(mode);
					return '<option value="' + esc(mode) + '"' + (row.picked[group] === mode ? " selected" : "") + ">" + esc(words) + "</option>";
				})
				.join("") +
			"</select></div>"
		);
	}

	function shopsHtml(p) {
		var shops = p.shops;
		var others = shops.files.some(function (file) {
			return file.group !== "pictures";
		});
		var html = '<p class="pim-help">' + esc(t("Every shop shows the shared ones, unless you choose otherwise for it here. A picture is kept once and never copied, whatever you choose.")) + "</p>";
		html += '<div class="pim-shop"><h3>' + esc(t("The shared ones")) + "</h3>";
		if (shops.can_share) html += '<p class="pim-muted">' + esc(t("Untick one to keep it for the shops that choose it. The main picture is always shared.")) + "</p>";
		html += '<div class="pim-shop-files">';
		shops.files.forEach(function (file) {
			if (!shops.can_share && !file.shared) return;
			html += shopFile(file, shops.can_share ? { act: "share-file", on: file.shared, locked: file.is_main } : null, file.is_main ? 0 : -1);
		});
		html += "</div></div>";
		shops.rows.forEach(function (row) {
			html += '<div class="pim-shop" data-shop="' + esc(row.surface) + '"><h3>' + esc(row.label) + (row.sold ? "" : ' <span class="pim-pill pim-gray">' + esc(t("Not sold here yet")) + "</span>") + "</h3>";
			html += shopChoice(shops, row, "pictures", t("Pictures")) + shopFiles(shops, row, "pictures");
			if (others) html += shopChoice(shops, row, "videos_and_documents", t("Videos and documents")) + shopFiles(shops, row, "videos_and_documents");
			html += "</div>";
		});
		return html + '<p class="pim-help">' + esc(t("ERPNext's own screens and the till show one picture for each item: the one of its own version, or else the shared main one, where the store app is set to put it there.")) + "</p>";
	}

	// The shop's files after one is ticked, unticked or moved one place earlier.
	function shopOrder(shops, surface, id, how) {
		var row = shops.rows.filter(function (row) {
			return row.surface === surface;
		})[0];
		var order = [];
		["pictures", "videos_and_documents"].forEach(function (group) {
			var list = row.shown[group].slice();
			var at = list.indexOf(id);
			var mine = shops.files.some(function (file) {
				return file.id === id && file.group === group;
			});
			if (mine && how === "on" && at === -1) list.push(id);
			if (at !== -1 && how === "off") list.splice(at, 1);
			if (at > 0 && how === "earlier") {
				list.splice(at, 1);
				list.splice(at - 1, 0, id);
			}
			// What a shop shows without a choice of its own is not its choice.
			if (row.now[group] === OWN) order = order.concat(list);
		});
		return order;
	}

	// ---- Goes well with (D51) -----------------------------------------------------------------

	function goesWithHtml(p) {
		var goes = p.goes_with;
		var html = '<p class="pim-help">' + esc(t("Other products a customer may also need, such as a hose and clips for a gas regulator. A shop shows the ones it sells, in this order.")) + "</p>";
		if (goes.rows.length) html += '<ul class="pim-lines">';
		goes.rows.forEach(function (row, at) {
			var data = ' data-product="' + esc(row.name) + '" aria-label="';
			html +=
				'<li class="pim-goes">' +
				thumb(row.picture) +
				'<span class="pim-row-main"><strong>' +
				esc(row.product_name) +
				'</strong><span class="pim-muted">' +
				esc(row.in_use ? row.brand : t("No longer sold, so shops do not show it. Choose another.")) +
				"</span></span>";
			if (goes.can_choose) {
				html += '<span class="pim-goes-acts">';
				if (at) html += '<button class="pim-btn small" data-act="goes-earlier"' + data + esc(t("Earlier: {0}", [row.product_name])) + '">' + esc(t("Earlier")) + "</button>";
				html += '<button class="pim-btn small" data-act="goes-off"' + data + esc(t("Remove {0}", [row.product_name])) + '">' + esc(t("Remove")) + "</button></span>";
			}
			html += "</li>";
		});
		if (goes.rows.length) html += "</ul>";
		else if (!goes.can_choose) html += '<p class="pim-muted">' + esc(t("Nothing chosen.")) + "</p>";
		if (!goes.can_choose) return html;
		return html + (goes.full ? '<p class="pim-muted">' + esc(t("The list is full. Remove one to add another.")) + "</p>" : pickHtml("product", "", "", t("Add a product"), "", " data-goes"));
	}

	// The whole list after one is added, taken off or moved one place earlier.
	function goesWithOrder(goes, name, how) {
		var list = goes.rows.map(function (row) {
			return row.name;
		});
		var at = list.indexOf(name);
		if (how === "on" && at === -1) list.push(name);
		if (how === "off" && at !== -1) list.splice(at, 1);
		if (how === "earlier" && at > 0) {
			list.splice(at, 1);
			list.splice(at - 1, 0, name);
		}
		return list;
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
			html += packForm(packs, row, "pim-k" + index);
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

	function packForm(packs, row, id) {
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
		return html + '<div class="pim-error" role="alert" hidden></div><button class="pim-btn primary" type="submit">' + esc(t("Save size and weight")) + "</button></form>";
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

	function shownVersions(picture) {
		return picture.versions
			.map(function (row) {
				return row.label;
			})
			.join(", ");
	}

	// The page's pictures with one of them a place earlier; the main one stays first.
	function pictureOrder(pictures, id) {
		var order = pictures.map(function (picture) {
			return picture.product_media;
		});
		var at = order.indexOf(id);
		if (at > 1) order.splice(at - 1, 0, order.splice(at, 1)[0]);
		return order;
	}

	// D46, while a PIM Manager has switched it on: each clean copy beside its photo, to choose from.
	function whiteHtml(p) {
		var white = p.white_backgrounds;
		if (!white || !white.may || !p.can_edit || !p.pictures.length) return "";
		var html = "";
		white.copies.forEach(function (copy) {
			html +=
				'<div class="pim-sub pim-white"><div class="pim-two"><img alt="' + esc(t("The photo as it is")) + '" src="' + esc(copy.original_url) + '"><img alt="' + esc(t("The copy with a white background")) + '" src="' + esc(copy.copy_url) + '"></div><p>' +
				esc(t("Look at the edges. Is the whole product there?")) +
				'</p><button class="pim-btn primary" data-act="white-choose" data-copy="' + esc(copy.name) + '" data-decision="accept">' + esc(t("Use the white one")) +
				'</button> <button class="pim-btn" data-act="white-choose" data-copy="' + esc(copy.name) + '" data-decision="refuse">' + esc(t("Keep the photo")) + "</button></div>";
		});
		return html || '<div class="pim-sub"><button class="pim-btn" data-act="white">' + esc(t("Make the backgrounds white")) + '</button><div class="pim-error" role="alert" hidden></div></div>';
	}

	function pictureStrip(p) {
		var html = '<div class="pim-pictures">';
		p.pictures.forEach(function (picture, at) {
			html +=
				'<span class="pim-picture"><img alt="' +
				esc(picture.alt_text || picture.label) +
				'" src="' +
				esc(picture.url) +
				'">' +
				(picture.is_main ? '<span class="pim-main">' + esc(t("Main")) + "</span>" : "");
			if ((picture.versions || []).length) html += '<span class="pim-picture-shows">' + esc(t("Shows {0}", [shownVersions(picture)])) + "</span>";
			if (p.can_edit) {
				html += '<span class="pim-picture-tools">';
				if (!picture.is_main) {
					html += '<button class="pim-btn small" data-act="main" data-placement="' + esc(picture.product_media) + '">' + esc(t("Make main")) + "</button>";
				}
				// The main picture is always the first, so the one after it cannot go earlier.
				if (at > 1) {
					html +=
						'<button class="pim-btn small" data-act="earlier" data-placement="' +
						esc(picture.product_media) +
						'" aria-label="' +
						esc(t("Show {0} earlier", [picture.alt_text || picture.label])) +
						'">' +
						esc(t("Earlier")) +
						"</button>";
				}
				if ((p.picture_versions || []).length) {
					html +=
						'<button class="pim-btn small" data-act="picture-versions" data-placement="' +
						esc(picture.product_media) +
						'" aria-label="' +
						esc(t("Say which version {0} shows", [picture.alt_text || picture.label])) +
						'">' +
						esc(t("Version")) +
						"</button>";
				}
				html +=
					'<button class="pim-btn small" data-act="describe" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(picture.alt_text ? t("Described: {0}. Change it", [picture.alt_text]) : t("Say what this picture shows")) +
					'">' +
					(picture.alt_text ? icon("tick") : "") +
					esc(t("Words")) +
					"</button>" +
					'<button class="pim-btn small" data-act="remove-picture" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(t("Remove this picture")) +
					'">' +
					icon("close") +
					"</button></span>";
			}
			html += "</span>";
		});
		if (p.can_edit) html += addPictureHtml();
		return html + "</div>";
	}

	// ---- The text editors, their counters and the Google result (D59) ---------------------------

	function editors() {
		return root.pimTextEditor;
	}

	// The place of a text editor. It is put there once the page is drawn (`putEditors`).
	function editorHtml(id, kind, attribute, box) {
		return '<div class="pim-editor pim-editor-' + kind + '" data-editor="' + esc(id) + '" data-kind="' + kind + '" data-' + attribute + '-html="' + esc(box) + '"></div>';
	}

	// A long text with something the editor cannot hold is shown as it is, and changed only on purpose.
	function longHtml(view, words, id, attribute, box) {
		var lost = editors() && !view.edit_anyway ? editors().wouldLose(words.long_html) : [];
		if (!lost.length) return editorHtml(id, "long", attribute, box);
		return (
			'<div class="pim-formatted">' +
			words.long_html +
			'</div><p class="pim-help">' +
			esc(t("This text holds {0}. Changing it here takes that out and keeps the words.", [lost.join(", ")])) +
			'</p><button class="pim-btn" data-act="edit-anyway">' +
			esc(t("Change the description")) +
			"</button>"
		);
	}

	function adviceHtml(words, box) {
		return (
			'<div class="pim-advice" data-advice="' +
			esc(box) +
			'">' +
			((words && words.advice) || [])
				.filter(function (row) {
					return row.box === box;
				})
				.map(function (row) {
					return "<p>" + esc(row.text) + "</p>";
				})
				.join("") +
			"</div>"
		);
	}

	function lengthHtml(value, most) {
		if (!editors() || !most) return "";
		var now = editors().counter(editors().count(value), 0, most);
		return '<p class="pim-length ' + now.tone + '" data-most="' + most + '">' + esc(now.text) + "</p>";
	}

	function googlePreviewHtml(text, name) {
		return (
			'<span class="pim-muted">' +
			esc(t("In Google")) +
			"</span><strong>" +
			esc(text.seo_title || text.title || name) +
			"</strong><span>" +
			esc(text.meta_description || text.short_description) +
			"</span>"
		);
	}

	function inGoogleHtml(view) {
		var p = view.product;
		var most = p.text.limits || {};
		var tips = tipFor(view, "text.seo_title") + tipFor(view, "text.meta_description");
		return (
			'<details class="pim-more"' +
			(p.text.seo_title || p.text.meta_description || tips || view.searchOpen ? " open" : "") +
			"><summary>" +
			esc(t("How Google shows it")) +
			'</summary><div class="pim-google">' +
			googlePreviewHtml(p.text, p.product_name) +
			"</div>" +
			field(t("Title in Google"), input("pim-seo-title", "text.seo_title", p.text.seo_title, "text", 'maxlength="140"') + lengthHtml(p.text.seo_title, most.search_title), {
				id: "pim-seo-title",
				help: t("Leave it empty to use the title customers see."),
			}) +
			tipFor(view, "text.seo_title") +
			field(
				t("Description in Google"),
				'<textarea id="pim-seo-words" rows="2" data-box="text.meta_description">' + esc(p.text.meta_description) + "</textarea>" + lengthHtml(p.text.meta_description, most.search_description),
				{ id: "pim-seo-words", help: t("One or two sentences that make somebody open the page. Google may choose other words.") }
			) +
			tipFor(view, "text.meta_description") +
			"</details>"
		);
	}

	// ---- Words for one language, place or shop (D37) ------------------------------------------

	function wordsForHtml(view) {
		var words = view.local;
		return (
			'<div class="pim-field pim-words-for"><span class="pim-label">' +
			esc(t("Words for")) +
			'</span><button type="button" class="pim-pick" data-act="words-for"><span>' +
			esc(words ? words.label : t("Everywhere, main text")) +
			"</span>" +
			icon("down") +
			"</button></div>"
		);
	}

	// What an empty box shows, so nobody copies the same words into every place.
	function insteadHtml(words, box) {
		var row = words.instead[box];
		if (!row || words.boxes[box]) return "";
		if (!row.value) return words.place || words.shop ? t("Nothing is written in this language yet.") : "";
		var short = row.value.length > 160 ? row.value.slice(0, 157) + "…" : row.value;
		return t("Empty, so customers see {0}: “{1}”", [row.source, short]);
	}

	function localHtml(view) {
		var words = view.local;
		var html = "";
		if (words.sent_back_reason) {
			html += '<div class="pim-note"><strong>' + esc(t("Sent back:")) + "</strong><p>" + esc(words.sent_back_reason) + "</p></div>";
		}
		if (words.look_again) {
			html += '<div class="pim-note">' + esc(t("The main text has changed since this was approved. Read it again and check that it is still right.")) + "</div>";
		}
		if (words.can_edit && words.place) {
			html += '<p class="pim-help pim-top-help">' + esc(t("Write only what is different for customers in {0}. Leave the rest empty.", [words.place_name])) + "</p>";
			if (words.areas.length || words.local_words.length) {
				html += '<details class="pim-more"><summary>' + esc(t("What to know about {0}", [words.place_name])) + "</summary>";
				if (words.areas.length) html += "<p><strong>" + esc(t("Popular areas")) + "</strong> " + esc(words.areas.join(", ")) + "</p>";
				if (words.local_words.length) html += "<p><strong>" + esc(t("What customers say")) + "</strong> " + esc(words.local_words.join(", ")) + "</p>";
				html += "</details>";
			}
		}
		if (words.can_edit) html += localAskHtml(words);
		html += words.can_edit ? localBoxes(view, words) : localRead(words);
		return html + '<div class="pim-local-step">' + localStepHtml(words) + "</div>";
	}

	function localAskHtml(words) {
		if (!words.suggest_state) return "";
		if (words.suggest_state === "writing") return '<div class="pim-ai" role="status">' + esc(words.suggest_note || t("The AI is writing suggestions. You can go on meanwhile.")) + "</div>";
		return (
			'<div class="pim-ai">' +
			(words.suggest_note ? "<p>" + esc(words.suggest_note) + "</p>" : "") +
			'<button class="pim-btn small" data-act="local-suggest">' +
			esc(words.suggest_state === "ask" ? t("Suggest words for {0}", [words.place_name]) : t("Suggest again")) +
			"</button></div>"
		);
	}

	function localTip(words, box) {
		if (!words.suggested || !words.suggested[box]) return "";
		return tipHtml({ head: t("Suggested"), value: words.suggested[box], may_use: true, data: 'data-act="local-answer" data-for="' + box + '"' });
	}

	function localBoxes(view, words) {
		function area(id, box, rows) {
			return '<textarea id="' + id + '" rows="' + rows + '" data-local="' + box + '">' + esc(words.boxes[box]) + "</textarea>";
		}
		return (
			field(t("Title customers see"), '<input id="pim-l-title" type="text" maxlength="140" data-local="title" value="' + esc(words.boxes.title) + '">', {
				id: "pim-l-title",
				help: insteadHtml(words, "title"),
			}) +
			localTip(words, "title") +
			field(
				t("Short description"),
				words.short_formatted
					? editorHtml("pim-l-short", "short", "local", "short_html")
					: area("pim-l-short", "short_description", 2) + lengthHtml(words.boxes.short_description, words.limits && words.limits.short),
				{ id: "pim-l-short", help: insteadHtml(words, "short_description") }
			) +
			localTip(words, "short_description") +
			field(
				t("Full description"),
				longHtml(view, words, "pim-l-long", "local", "long_html"),
				{ id: "pim-l-long", help: insteadHtml(words, "long_description") }
			) +
			localTip(words, "long_description") +
			(words.place || words.shop
				? field(t("Words customers search for"), area("pim-l-search", "search_words", 2), {
						id: "pim-l-search",
						help: t("One on each line, from Ahrefs or heard in the shop. They help whoever writes; customers do not see them."),
					})
				: "")
		);
	}

	function localRead(words) {
		var html = "";
		[
			["title", t("Title customers see")],
			["short_description", t("Short description")],
			["long_description", t("Full description")],
		].forEach(function (row) {
			var own = row[0] === "long_description" ? words.long_html : (row[0] === "short_description" && words.short_html) || esc(words.boxes[row[0]]);
			html += '<div class="pim-field"><span class="pim-label">' + esc(row[1]) + "</span>";
			html += own ? '<div class="pim-formatted">' + own + "</div>" : '<p class="pim-help">' + esc(insteadHtml(words, row[0]) || t("Nothing written")) + "</p>";
			html += "</div>";
		});
		return html;
	}

	function localValues(words) {
		return Object.assign({ long_html: words.long_html, short_html: words.short_html }, words.boxes);
	}

	// Where this text stands and the one step to take with it.
	function localStepHtml(words) {
		if (!words.place && !words.shop) return '<p class="pim-help">' + esc(t("Checked together with the product.")) + "</p>";
		var html = pill(words.stage);
		if (words.live) html += ' <span class="pim-muted">' + esc(t("The shops keep the approved words until these are approved.")) + "</span>";
		if (words.can_send) html += '<button class="pim-btn primary wide" data-act="local-send">' + esc(t("Send these words for checking")) + "</button>";
		if (words.can_approve) {
			html +=
				'<p class="pim-help">' +
				esc(t("Sent by {0}. Is every word true for customers there?", [words.sent_by])) +
				'</p><div class="pim-pair"><button class="pim-btn primary" data-act="local-approve">' +
				esc(t("Approve these words")) +
				'</button><button class="pim-btn" data-act="local-back">' +
				esc(t("Send back")) +
				"</button></div>";
		} else if (words.own) {
			html += '<p class="pim-help">' + esc(t("A PIM Manager reads it next.")) + '</p><button class="pim-btn" data-act="local-back">' + esc(t("Take it back")) + "</button>";
		}
		return html;
	}

	function partBody(view, key) {
		var p = view.product;
		if (key === "pictures") {
			var extra = p.documents.length
				? '<p class="pim-help">' + esc(count(p.documents.length, "document or video", "documents and videos")) + "</p>"
				: "";
			return pictureStrip(p) + (p.can_edit ? '<p class="pim-help">' + esc(t("The main picture is the first one customers see. Under Words, say in one sentence what a picture shows: people who cannot see it hear it, and Google reads it.")) + "</p>" : "") +
				(p.can_edit && (p.picture_versions || []).length ? '<p class="pim-help">' + esc(t("Under Version, say which one a picture shows, so that a shop shows it when a customer chooses that one.")) + "</p>" : "") + whiteHtml(p) + extra;
		}
		if (key === "words" && view.local) return wordsForHtml(view) + localHtml(view);
		if (key === "words") {
			return (
				wordsForHtml(view) +
				field(t("Name staff see"), input("pim-name", "product.product_name", p.product_name, "text", 'maxlength="140"'), { id: "pim-name" }) +
				field(t("Title customers see"), input("pim-title", "text.title", p.text.title, "text", 'maxlength="140"'), {
					id: "pim-title",
					needed: true,
				}) +
				tipFor(view, "text.title") +
				field(
					t("Short description"),
					editorHtml("pim-short", "short", "box", "text.short_html"),
					{ id: "pim-short", needed: true, help: t("One or two sentences: what it is and what it is for.") }
				) +
				adviceHtml(p.text, "short_description") +
				tipFor(view, "text.short_description") +
				field(t("Key features"), '<textarea id="pim-features" rows="4" data-box="text.features">' + esc((p.text.features || []).join("\n")) + "</textarea>", {
					id: "pim-features",
					help: t("One on each line, three to six of them: what makes a customer choose it. Shops show them as a short list."),
				}) +
				adviceHtml(p.text, "features") +
				field(
					t("Full description"),
					longHtml(view, p.text, "pim-long", "box", "text.long_html"),
					{ id: "pim-long", needed: true, help: t("What a customer asks in the shop: how to use it, what it fits, what is in the box.") }
				) +
				adviceHtml(p.text, "long_description") +
				tipFor(view, "text.long_description") +
				inGoogleHtml(view) +
				adviceHtml(p.text, "seo_title") +
				adviceHtml(p.text, "meta_description") +
				otherTips(view, "words")
			);
		}
		if (key === "basics") {
			return (
				field(t("Category"), pickHtml("category", p.primary_category, p.category_name, t("Choose a category"), "product.primary_category"), {
					needed: true,
					help: t("Where customers find it in our shops. It is the PIM's own: ERPNext's item group stays as it is."),
				}) +
				(p.category_idea
					? '<div class="pim-note"><strong>' + esc(t("Is it {0}?", [p.category_idea.label])) + "</strong><p>" + esc(p.category_idea.why) + '</p><button class="pim-btn small" data-act="use-category" data-value="' + esc(p.category_idea.value) + '">' + esc(t("Use {0}", [p.category_idea.label])) + "</button></div>"
					: "") +
				(p.google
					? '<div class="pim-field"><span class="pim-label">' + esc(t("Google's category")) + '</span><div data-google-box>' + googleHtml(p) + '</div><p class="pim-help">' + esc(t("Where Google Shopping shows it: the most exact one in Google's own list.")) + "</p></div>"
					: "") +
				field(t("Brand"), pickHtml("brand", p.brand, p.brand, t("Choose a brand, or leave empty"), "product.brand")) +
				field(t("Kind of product"), pickHtml("family", p.product_family, p.family_name, "", "product.product_family"), {
					help: t("This decides which details are asked for. A category does not change them."),
				}) +
				field(t("Maker's model number"), input("pim-model", "product.manufacturer_model", p.manufacturer_model), {
					id: "pim-model",
					help: t("Printed on the product or its box. Leave empty if there is none."),
				}) +
				tipsIn(view, "basics")
					.map(function (row) {
						return aiTip(row, row.label);
					})
					.join("")
			);
		}
		if (key === "details") {
			var shown = function (detail) {
				return detail.required || hasValue(detail) || !!tipFor(view, "details." + detail.attribute);
			};
			var withTip = function (detail) {
				return detailHtml(detail, p) + tipFor(view, "details." + detail.attribute);
			};
			var first = p.details.filter(shown);
			var rest = p.details.filter(function (detail) {
				return !shown(detail);
			});
			if (!first.length) {
				first = rest;
				rest = [];
			}
			return (
				first.map(withTip).join("") +
				(rest.length
					? '<details class="pim-more"' +
						(view.moreOpen ? " open" : "") +
						"><summary>" +
						esc(t("{0} you can also fill in", [count(rest.length, "detail", "details")])) +
						"</summary>" +
						rest.map(function (detail) {
							return detailHtml(detail, p);
						}).join("") +
						"</details>"
					: "")
			);
		}
		if (key === "versions") return versionsHtml(view);
		if (key === "places") return placesHtml(p);
		if (key === "shops") return shopsHtml(p);
		if (key === "goes_with") return goesWithHtml(p);
		if (key === "packs") return packsHtml(view);
		if (key === "prices") return pricesHtml(view);
		return "";
	}

	function headHtml(p) {
		var main = p.pictures.filter(function (picture) {
			return picture.is_main;
		})[0];
		return (
			thumb(main && main.url, true) +
			'<div class="pim-head-main"><h1>' +
			esc(p.product_name) +
			"</h1>" +
			pill(p.stage) +
			(p.given_to.length ? ' <span class="pim-muted">' + esc(t("Given to {0}", [p.given_to.join(", ")])) + "</span>" : "") +
			"</div>"
		);
	}

	// The one thing to do next, on the side on a wide screen and at the foot on a phone.
	function nextHtml(view) {
		return stepHtml(view) + afterHtml(view) + stopHtml(view.product);
	}

	// After a check: straight on to the next one waiting.
	function afterHtml(view) {
		if (view.after === undefined) return "";
		return view.after
			? '<button class="pim-btn primary wide" data-go="product" data-name="' +
					esc(view.after.name) +
					'">' +
					esc(t("Next to check: {0}", [view.after.product_name])) +
					"</button>"
			: '<button class="pim-btn wide" data-go="home">' + esc(t("Nothing else is waiting. Back to your work")) + "</button>";
	}

	function stepHtml(view) {
		var p = view.product;
		var html = "";
		if (p.can_edit || p.can_send) {
			if (p.left.length) {
				html += "<h2>" + esc(p.left.length === 1 ? t("1 thing left") : t("{0} things left", [p.left.length])) + "</h2>" + needList(inOrder(p, p.left));
			} else if (p.later.length) {
				html += "<h2>" + esc(t("Nearly done")) + '</h2><p class="pim-muted">' + esc(t("It cannot be sold until this is done too:")) + "</p>" + needList(inOrder(p, p.later));
			} else html += "<h2>" + esc(t("Everything is filled in")) + "</h2>";
			if ((p.worth || []).length && !p.left.length) {
				html += '<p class="pim-muted">' + esc(t("Easier now than after the check. It holds nothing up:")) + "</p>" + needList(p.worth);
			}
			if (p.can_send) {
				var todo = inOrder(p, p.left)[0] || inOrder(p, p.later)[0];
				if (todo) html += '<button class="pim-btn primary big wide" data-act="next">' + esc(t("Next: {0}", [todo.text])) + "</button>";
				if (!p.left.length) {
					html +=
						'<button class="pim-btn big wide' +
						(todo ? "" : " primary") +
						'" data-act="send">' +
						esc(todo ? t("Send for checking now") : t("Send for checking")) +
						'</button><p class="pim-help">' +
						esc(t("Somebody else checks it: {0}.", [whoChecks(p, "check")])) +
						"</p>";
				}
			} else html += '<p class="pim-muted">' + esc(t("A PIM Editor sends it for checking.")) + "</p>";
		} else if (p.can_pass) {
			html +=
				"<h2>" +
				esc(p.passes_to === "Approved" ? t("Is it right?") : t("Would you buy from this page?")) +
				'</h2><p class="pim-muted">' +
				esc(t("Look at the pictures, the words, the details and the versions.")) +
				"</p>" +
				worthHtml(p) +
				'<div class="pim-pair"><button class="pim-btn primary big" data-act="pass">' +
				esc(p.passes_to === "Approved" ? t("Approve") : t("Looks right")) +
				"</button>" +
				(p.can_send_back ? '<button class="pim-btn big" data-act="back">' + esc(t("Send back")) + "</button>" : "") +
				"</div>" +
				(p.passes_to === "Approved" && p.approving_readies
					? '<p class="pim-help">' + esc(t("Approving also makes it ready for the shops.")) + "</p>"
					: "");
		} else if (p.own_submission) {
			html += "<h2>" + esc(p.stage.label) + '</h2><p class="pim-muted">' + esc(t("You sent this one yourself, so someone else checks it: {0}.", [whoChecks(p, p.stage.key)])) + "</p>";
			if (p.can_send_back) html += '<button class="pim-btn wide" data-act="back">' + esc(t("Take it back")) + "</button>";
		} else if (p.stage.key === "check" || p.stage.key === "approve") {
			html +=
				"<h2>" +
				esc(p.stage.label) +
				'</h2><p class="pim-muted">' +
				esc(p.stage.key === "check" ? t("It is with {0}. Nothing for you to do.", [whoChecks(p, "check")]) : t("It is with {0} for approval. Nothing for you to do.", [whoChecks(p, "approve")])) +
				"</p>";
			if (p.can_send_back) html += '<button class="pim-btn wide" data-act="back">' + esc(t("Send back")) + "</button>";
		} else {
			html += "<h2>" + esc(p.stage.label) + "</h2>";
			if (p.shop_copies && p.shop_copies.approved > p.shop_copies.ready) {
				html +=
					'<p class="pim-muted">' +
					esc(t("The shops have not got this approved version yet.")) +
					"</p>" +
					whyHtml(p.shop_copies.why) +
					'<button class="pim-btn primary big wide" data-act="shops">' +
					esc(t("Make it ready for the shops")) +
					"</button>";
			} else if (p.shop_copies && p.shop_copies.approved) {
				html += '<p class="pim-muted">' + esc(t("It is ready for the shops to take.")) + "</p>";
			} else if (p.shop_copies) {
				html += '<p class="pim-muted">' + esc(t("It is not offered in any place yet.")) + "</p>";
			}
			if (p.can_reopen) html += '<button class="pim-btn wide" data-act="reopen">' + esc(t("Make changes")) + "</button>";
			else if (p.stage.key === "sent_back" || p.stage.key === "draft") {
				html += '<p class="pim-muted">' + esc(t("A PIM Editor finishes it and sends it for checking.")) + "</p>";
			} else if (!p.shop_copies) html += '<p class="pim-muted">' + esc(t("To change it, ask a PIM Manager to open it again.")) + "</p>";
		}
		return html;
	}

	// For the person who checks: what is empty but stops nothing. The product is closed, so these are words, not links.
	function worthHtml(p) {
		if (!(p.worth || []).length) return "";
		return '<p class="pim-muted">' + esc(t("Not filled in. It stops nothing; send it back if it should be there:")) + "</p>" + wordList(p.worth.map((row) => row.text));
	}

	// Why an approved product could not be made ready for the shops.
	function whyHtml(reasons) {
		return (reasons || []).length ? "<p>" + esc(t("What stands in the way:")) + "</p>" + wordList(reasons) : "";
	}

	function wordList(rows) {
		return "<ul>" + rows.map((row) => "<li>" + esc(row) + "</li>").join("") + "</ul>";
	}

	function whoChecks(p, stage) {
		var names = p.checkers || [];
		return names.length ? names.join(t(" or ")) : stage === "approve" ? t("a PIM Manager") : t("a PIM Reviewer");
	}

	function needList(rows) {
		return (
			'<ul class="pim-needs">' +
			rows
				.map(function (row) {
					return '<li><button class="pim-btn link" data-act="open" data-part="' + esc(row.part) + '">' + esc(row.text) + "</button></li>";
				})
				.join("") +
			"</ul>"
		);
	}

	function partHead(part, open) {
		var mark = part.left.length
			? '<span class="pim-pill pim-orange">' + esc(t("Needed")) + "</span>"
			: part.later.length
				? '<span class="pim-pill pim-gray">' + esc(t("To do")) + "</span>"
				: '<span class="pim-done" title="' + esc(t("Done")) + '">' + icon("tick") + "</span>";
		return (
			'<button class="pim-part-head" data-act="toggle" data-part="' +
			esc(part.key) +
			'" aria-expanded="' +
			!!open +
			'"><span class="pim-part-title"><strong>' +
			esc(part.title) +
			'</strong><span class="pim-muted">' +
			esc(part.summary) +
			"</span></span>" +
			(part.tips ? '<span class="pim-pill pim-blue">' + esc(t("{0} suggested", [part.tips])) + "</span>" : "") +
			mark +
			icon("down") +
			"</button>"
		);
	}

	function productHtml(view) {
		var p = view.product;
		var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-act="leave">' + esc(t("Back")) + "</button>";
		html += '<span class="pim-saved" role="status" aria-live="polite"></span>';
		html += '<div class="pim-menu"><button class="pim-btn" data-act="menu" aria-haspopup="true" aria-expanded="false">' + esc(t("More")) + icon("down") + '</button><div class="pim-menu-list" hidden>';
		if (p.can_give) html += '<button data-act="give">' + esc(t("Give it to someone")) + "</button>";
		html += '<a href="/desk/pim-product-model/' + encodeURIComponent(p.name) + '">' + esc(t("Open the full form")) + "</a></div></div></div>";
		html += '<div class="pim-product"><header class="pim-head">' + headHtml(p) + "</header>";
		html += '<div class="pim-parts">';
		if (p.sent_back) {
			html +=
				'<div class="pim-note"><strong>' +
				esc(t("{0} sent it back:", [p.sent_back.by])) +
				"</strong><p>" +
				esc(p.sent_back.reason).replace(/\n/g, "<br>") +
				"</p></div>";
		}
		html += "<div data-clashes>" + clashesHtml(view.clashes) + "</div>";
		html += stoppedHtml(p);
		html += inShopsHtml(p);
		html += p.can_edit ? editHtml(view) : readHtml(view);
		return html + '</div><aside class="pim-next">' + nextHtml(view) + "</aside></div>";
	}

	function editHtml(view) {
		return aiBanner(view) + parts(view.product, view.prices, view.ai, view.packs)
			.map(function (part) {
				var open = view.open === part.key;
				return (
					'<section class="pim-part" data-key="' +
					part.key +
					'">' +
					partHead(part, open) +
					'<div class="pim-part-body"' +
					(open ? "" : " hidden") +
					">" +
					(open ? partBody(view, part.key) + doneHtml(view, part.key) : "") +
					"</div></section>"
				);
			})
			.join("");
	}

	function doneHtml(view, key) {
		// Choosing the first stock item has its own Save, which goes on by itself.
		if (key === "versions" && !view.product.versions.length && view.product.can_add_items) return "";
		return firstNeeded(view.product, key)
			? '<div class="pim-part-foot"><button class="pim-btn" data-act="onward" data-part="' + esc(key) + '">' + esc(t("Next")) + icon("right") + "</button></div>"
			: "";
	}

	// For whoever checks, approves or only looks: the product as a customer reads it, all at once.
	function readHtml(view) {
		var p = view.product;
		var html = '<section class="pim-part pim-read">' + (p.pictures.length ? pictureStrip(p) : '<p class="pim-muted">' + esc(t("No pictures.")) + "</p>");
		html += "<h2>" + esc(p.text.title || p.product_name) + '</h2><div class="pim-lead">' + (p.text.short_html || "<p>" + esc(p.text.short_description) + "</p>") + "</div>";
		if ((p.text.features || []).length) {
			html += '<ul class="pim-features">';
			p.text.features.forEach(function (feature) {
				html += "<li>" + esc(feature) + "</li>";
			});
			html += "</ul>";
		}
		html += '<div class="pim-formatted">' + p.text.long_html + "</div></section>";
		html += '<section class="pim-part pim-read" data-key="words"><h2>' + esc(t("Words for other languages and places")) + "</h2>" + wordsForHtml(view) + (view.local ? localHtml(view) : "") + "</section>";
		var facts = [
			[t("Category"), p.category_name],
			[t("Brand"), p.brand],
			[t("Kind of product"), p.family_name],
			[t("Maker's model number"), p.manufacturer_model],
		].concat(
			p.details.map(function (detail) {
				return [detail.label, detail.shown, detail.said_by];
			})
		);
		html += '<section class="pim-part pim-read"><h2>' + esc(t("Details")) + '</h2><dl class="pim-facts">';
		facts.forEach(function (fact) {
			if (fact[1]) html += "<div><dt>" + esc(fact[0]) + "</dt><dd>" + esc(fact[1]) + saidBy(fact[2]) + "</dd></div>";
		});
		if (p.google && (p.google.path || p.google.note)) html += "<div><dt>" + esc(t("Google's category")) + "</dt><dd>" + googleHtml(p) + "</dd></div>";
		html += '</dl></section><section class="pim-part pim-read"><h2>' + esc(p.differs_by.length ? t("Sizes, colours and stock") : t("Stock item")) + "</h2>" + versionsHtml(view) + "</section>";
		var on = p.places.filter(function (place) {
			return place.on;
		});
		html += '<section class="pim-part pim-read"><h2>' + esc(t("Where it is sold")) + "</h2><p>";
		html += on.length
			? on
					.map(function (place) {
						return '<span class="pim-tag">' + esc(place.label) + "</span>";
					})
					.join("")
			: '<span class="pim-muted">' + esc(t("Nowhere yet")) + "</span>";
		html += "</p></section>";
		if (p.shops && p.shops.rows.length && p.shops.files.length) {
			html += '<section class="pim-part pim-read" data-key="shops"><h2>' + esc(t("Pictures in each shop")) + "</h2>" + shopsHtml(p) + "</section>";
		}
		if (p.goes_with && (p.goes_with.rows.length || p.goes_with.can_choose)) {
			html += '<section class="pim-part pim-read" data-key="goes_with"><h2>' + esc(t("Goes well with")) + "</h2>" + goesWithHtml(p) + "</section>";
		}
		if (view.packs && view.packs.rows.length) {
			html += '<section class="pim-part pim-read"><h2>' + esc(t("Packed size and weight")) + "</h2>" + packsHtml(view) + "</section>";
		}
		if (view.prices && view.prices.rows.length) {
			html += '<section class="pim-part pim-read"><h2>' + esc(t("Selling price")) + "</h2>" + pricesHtml(view) + "</section>";
		}
		return html;
	}

	// ---- Numbers, and two people at one box (D63) ----------------------------------------------

	// A number as a person typed it: the same rules as services/number_reader.py, and held to the same
	// table (tests/number_ways.json). `problem` says what to write instead.
	function readNumber(value) {
		var typed = String(value === null || value === undefined ? "" : value).trim();
		var text = typed.replace(/[\s'\u2019]/g, " ").replace(/\u2212/g, "-");
		var sign = text.charAt(0) === "-" ? -1 : 1;
		if (/^[-+]/.test(text)) text = text.slice(1).trim();
		var bad = { number: null, problem: t("{0} is not a number. Write figures only, such as 4 or 2.5.", [typed]) };
		function grouped(part, mark) {
			return (mark === "," ? /^[0-9]{1,3}(,[0-9]{3})+$/ : /^[0-9]{1,3}(\.[0-9]{3})+$/).test(part);
		}
		if (/^[1-9][0-9]{0,2},[0-9]{3}$/.test(text)) {
			return {
				number: null,
				problem: t("{0} can be read in two ways, as {1} or as {2}. Write the one you mean, without a comma.", [
					typed,
					sign * Number(text.replace(",", "")),
					sign * Number(text.replace(",", ".")),
				]),
			};
		}
		var point = text.lastIndexOf(".");
		var comma = text.lastIndexOf(",");
		if (text.indexOf(" ") !== -1) {
			if (!/^[0-9]{1,3}( [0-9]{3})+([.,][0-9]+)?$/.test(text)) return bad;
			text = text.replace(/ /g, "").replace(",", ".");
		} else if (point >= 0 && comma >= 0) {
			var decimal = point > comma ? "." : ",";
			var group = decimal === "." ? "," : ".";
			var first = text.indexOf(decimal);
			if (!grouped(text.slice(0, first), group)) return bad;
			text = text.slice(0, first).split(group).join("") + "." + text.slice(first + 1);
		} else {
			var mark = comma >= 0 ? "," : ".";
			if (text.split(mark).length > 2) {
				if (!grouped(text, mark)) return bad;
				text = text.split(mark).join("");
			} else text = text.replace(",", ".");
		}
		if (!/^([0-9]+(\.[0-9]+)?|\.[0-9]+)$/.test(text)) return bad;
		var number = Number(text);
		if (number >= 1e12) return { number: null, problem: t("{0} is too large. Count the figures again.", [typed]) };
		return { number: number ? sign * number : 0, problem: "" };
	}

	// What each box of the product holds, as the server gave it. It goes back with a save, so that the
	// server can tell whether somebody else has changed the box since.
	function boxValues(p) {
		var details = {};
		(p.details || []).forEach(function (detail) {
			var empty = detail.value === null || detail.value === undefined;
			details[detail.attribute] = detail.kind === "Measurement" && !empty ? { value: detail.value, uom: detail.unit } : empty ? "" : detail.value;
		});
		return {
			product: {
				product_name: p.product_name,
				product_family: p.product_family,
				primary_category: p.primary_category,
				brand: p.brand,
				manufacturer_model: p.manufacturer_model,
				shop_cost_centre: "",
			},
			text: Object.assign({}, p.text),
			details: details,
		};
	}

	// What the next save takes: every box that waits, or one of them after a save of several was refused.
	function takeBoxes(waiting, seen, apart) {
		var groups = ["product", "text", "details"];
		var count = groups.reduce(function (sum, group) {
			return sum + Object.keys(waiting[group] || {}).length;
		}, 0);
		if (!apart || count < 2) return { sending: waiting, seen: seen, waiting: {}, waiting_seen: {}, count: count };
		var group = groups.filter(function (one) {
			return Object.keys(waiting[one] || {}).length;
		})[0];
		var box = Object.keys(waiting[group])[0];
		var taken = { sending: {}, seen: {}, waiting: Object.assign({}, waiting), waiting_seen: Object.assign({}, seen), count: 1 };
		function move(from, to, rest) {
			if (!from[group] || !(box in from[group])) return;
			to[group] = {};
			to[group][box] = from[group][box];
			rest[group] = Object.assign({}, from[group]);
			delete rest[group][box];
			if (!Object.keys(rest[group]).length) delete rest[group];
		}
		move(waiting, taken.sending, taken.waiting);
		move(seen, taken.seen, taken.waiting_seen);
		if (box === "product_family" && waiting.lose_details) {
			taken.sending.lose_details = waiting.lose_details;
			delete taken.waiting.lose_details;
		}
		return taken;
	}

	// Refused by the server, with its reason, and not lost on the way. Frappe gives the answer itself
	// for a refusal (417) and the request for the rest.
	function refused(error) {
		return Boolean(error && (error.exc_type || error._server_messages || (error.status >= 400 && error.status < 500)));
	}

	function clashesHtml(clashes) {
		function words(text) {
			return text ? '<div class="pim-clash-words">' + esc(text) + "</div>" : '<p class="pim-muted">' + esc(t("Nothing: the box was emptied")) + "</p>";
		}
		return (clashes || [])
			.map(function (row) {
				var who = row.by
					? t("{0} changed this on {1}, after you opened the page. Your change is not saved yet. Which one should stay?", [row.by, row.when])
					: t("This was changed after you opened the page. Your change is not saved yet. Which one should stay?");
				return (
					'<div class="pim-note pim-clash" role="alert"><strong>' + esc(row.label) + "</strong><p>" + esc(who) + '</p><div class="pim-clash-two"><div><span class="pim-label">' +
					esc(row.by ? t("What {0} wrote", [row.by]) : t("What it says now")) +
					"</span>" + words(row.theirs) +
					'<button type="button" class="pim-btn" data-act="clash" data-keep="theirs" data-key="' + esc(row.key) + '">' + esc(t("Keep this one")) +
					'</button></div><div><span class="pim-label">' + esc(t("What you wrote")) + "</span>" + words(row.mine) +
					'<button type="button" class="pim-btn" data-act="clash" data-keep="mine" data-key="' + esc(row.key) + '">' + esc(t("Use mine")) + "</button></div></div></div>"
				);
			})
			.join("");
	}

	// ---- The page itself ----------------------------------------------------------------------

	function start(wrapper, scope) {
		var frappe = scope.frappe;
		var $ = scope.$;
		var el = scope.document.createElement("div");
		el.className = "pim-simple";
		$(wrapper).find(".layout-main-section").empty().append(el);
		var view = { name: "" };
		var asked = 0;

		function call(method, args, options) {
			return new Promise(function (resolve, reject) {
				frappe.call(
					Object.assign(
						{
							method: method.indexOf(".") === -1 ? METHOD + method : method,
							args: args || {},
							callback: function (response) {
								resolve(response.message);
							},
							error: reject,
						},
						options || {}
					)
				);
			});
		}

		function go() {
			frappe.set_route.apply(frappe, ["pim-home"].concat([].slice.call(arguments)));
		}

		// Drawing removes what had the focus. Without a new place for it, somebody on a keyboard or a
		// screen reader starts again from the top of the menu, so it goes to the page's heading.
		var lost = false;
		function draw(html) {
			var at = scope.document.activeElement;
			lost = lost || Boolean(at && at !== el && el.contains(at));
			// What is still in an editor is saved before the editor goes.
			(view.editors || []).forEach(function (editor) {
				editor.save();
			});
			view.editors = [];
			el.innerHTML = html;
			// What the boxes on the page now hold: a later save says so (D63).
			if (view.name === "product" && view.product) {
				view.drawn = boxValues(view.product);
				view.packs_drawn = view.packs;
				if (view.local) view.local.had = localValues(view.local);
			}
			putEditors();
			var heading = lost && el.querySelector("h1, h2");
			if (!heading) return;
			lost = false;
			heading.tabIndex = -1;
			heading.focus({ preventScroll: true });
		}

		function putEditors() {
			if (!editors() || view.name !== "product") return;
			[].forEach.call(el.querySelectorAll("[data-editor]"), function (box) {
				var local = box.dataset.localHtml;
				var words = local ? view.local : view.product.text;
				var short = box.dataset.kind === "short";
				var most = words.limits || {};
				view.editors.push(
					editors().mount(box, {
						kind: box.dataset.kind,
						id: box.dataset.editor,
						label: short ? t("Short description") : t("Full description"),
						html: short ? words.short_html : words.long_html,
						most: short ? most.short : most.long,
						least: short ? most.short_at_least : most.long_at_least,
						onSave: function (value) {
							if (!local) return change(box.dataset.boxHtml, value).catch(said);
							words[short ? "short_html" : "long_html"] = value;
							saveLocal(local, value);
						},
					})
				);
			});
		}

		function wait() {
			draw('<div class="pim-wait" role="status">' + esc(t("Opening…")) + "</div>");
		}

		function failed(again) {
			draw(
				'<div class="pim-empty"><p>' +
					esc(t("This page could not be opened. Check your connection and try again.")) +
					'</p><button class="pim-btn primary" data-act="again">' +
					esc(t("Try again")) +
					"</button></div>"
			);
			view.again = again;
		}

		function show(route) {
			var where = route[1] || "home";
			var ticket = ++asked;
			function fresh(work) {
				return function (answer) {
					if (ticket === asked) work(answer);
				};
			}
			function open(promise, work) {
				promise.then(fresh(work), fresh(function () {
					failed(function () {
						show(route);
					});
				}));
			}
			wait();
			if (where === "add") {
				view = { name: "add", files: [], family: "", family_label: "", families: [] };
				open(call("choices", { kind: "family" }), function (families) {
					view.families = families;
					if (families.length === 1) view.family = families[0].value;
					draw(addHtml(view));
				});
			} else if (where === "photos") {
				view = { name: "photos", form: {}, typing: false };
				open(call(CHECK_IN + "state", { check_in: route[2] || "" }), function (page) {
					if (page.product) return go("product", page.product);
					tookPhotos(page);
					if (page.read_state === "Reading") waitForReading(0);
					if (page.voice && page.voice.state === "Writing") waitForVoice(0);
				});
			} else if (where === "items") {
				view = { name: "items", rows: [], groups: [], group: "", search: "", chosen: {}, family: "", family_label: "", more: false, most: 0, result: null };
				open(Promise.all([call(ITEMS + "waiting"), call(ITEMS + "groups")]), function (answers) {
					view.groups = answers[1];
					tookItems(answers[0], true);
				});
			} else if (where === "products") {
				var options = frappe.route_options || {};
				frappe.route_options = null;
				view = { name: "products", rows: [], search: options.pim_search || "", stage: options.pim_stage || "", more: false };
				open(Promise.all([call("products", { search: view.search, stage: view.stage }), call("home")]), function (answers) {
					view.can_add = answers[1].can_add;
					took(answers[0], true);
					if (view.search) focus(".pim-search input");
				});
			} else if (where === "product" && route[2]) {
				view = blank(route[2]);
				// Frappe puts route options in the address, so an object comes back as its text.
				var wanted = (frappe.route_options || {}).pim_words;
				if (typeof wanted === "string") wanted = wanted ? JSON.parse(wanted) : null;
				frappe.route_options = null;
				open(
					Promise.all([call("product", { name: route[2] }), wanted ? call(LOCAL + "text", Object.assign({ product: route[2] }, wanted)) : null]),
					function (answers) {
						var product = answers[0];
						view.product = product;
						view.local = answers[1];
						view.open = product.can_edit ? (wanted || route[3] === "words" ? "words" : firstNeeded(product) || "pictures") : null;
						draw(productHtml(view));
						if (wanted) lookAt("words");
						askPrices();
						askPacks();
						if (product.can_edit) askSuggestions(0);
					}
				);
			} else if (where === "google") {
				view = { name: "google" };
				open(call(CHOOSER + "exceptions", {}, { type: "GET" }), function (data) {
					view.data = data;
					draw(googleListHtml(data));
				});
			} else {
				view = { name: "home" };
				open(call("home"), function (data) {
					draw(homeHtml(data));
				});
			}
		}

		function blank(id) {
			return { name: "product", id: id, chosen: {}, items: {}, sold_as: t("1 piece"), waiting: {}, seen: {}, drawn: null, clashes: [], saving: null, prices: null, packs: null, pack: "", ai: null, local: null, local_saving: null };
		}

		function lookAt(key) {
			var section = el.querySelector('.pim-part[data-key="' + key + '"]');
			if (section) section.scrollIntoView({ block: "start" });
		}

		function took(answer, afresh) {
			view.rows = afresh ? answer.rows : view.rows.concat(answer.rows);
			view.more = answer.more;
			draw(productsHtml(view));
		}

		function focus(selector) {
			var box = el.querySelector(selector);
			if (!box) return;
			// On a phone the keyboard would cover the page before it has been read, so the form itself
			// gets the focus there: the next step is still its first box.
			if (scope.innerWidth <= 700 && box.matches("input, textarea, select")) {
				var form = box.closest("form") || box.parentElement;
				form.tabIndex = -1;
				form.focus({ preventScroll: true });
			} else {
				box.focus();
				if (box.setSelectionRange && box.value) box.setSelectionRange(box.value.length, box.value.length);
			}
		}

		function complain(near, text) {
			var box = (near.closest("form, .pim-sub, .pim-bring") || el).querySelector(".pim-error");
			if (!box) return frappe.show_alert({ message: esc(text), indicator: "orange" });
			box.hidden = false;
			box.textContent = text;
		}

		function said(error) {
			// Frappe has already shown the server's own words in a dialog.
			void error;
		}

		// ---- Saving as the person goes --------------------------------------------------------

		function saved(text, tone) {
			var box = el.querySelector(".pim-saved");
			if (!box) return;
			box.textContent = text;
			box.className = "pim-saved" + (tone ? " " + tone : "");
		}

		function change(box, value) {
			var at = box.indexOf(".");
			var group = box.slice(0, at);
			var key = box.slice(at + 1);
			view.waiting[group] = view.waiting[group] || {};
			view.waiting[group][key] = value;
			view.seen[group] = view.seen[group] || {};
			if (!(key in view.seen[group]) && view.drawn && key in (view.drawn[group] || {})) view.seen[group][key] = view.drawn[group][key];
			return flush();
		}

		// One save at a time, each with everything changed since the last.
		function flush() {
			var mine = view;
			if (mine.saving) return mine.saving;
			if (!Object.keys(mine.waiting).length) return Promise.resolve();
			var taken = takeBoxes(mine.waiting, mine.seen, mine.apart);
			var sending = taken.sending;
			var seen = taken.seen;
			mine.waiting = taken.waiting;
			mine.seen = taken.waiting_seen;
			saved(t("Saving…"));
			mine.saving = call("save", { name: mine.id, changes: JSON.stringify(sending), seen: JSON.stringify(seen) }).then(
				function (product) {
					mine.saving = null;
					if (mine !== view) return tellLeftBehind(product.clashes);
					var clashes = product.clashes || [];
					delete product.clashes;
					nowHolds(product, sending, clashes);
					arrived(product, sending);
					tookClashes(clashes, sending);
					if (Object.keys(mine.waiting).length) return flush();
					mine.apart = false;
					savedAll();
				},
				function (error) {
					mine.saving = null;
					// The server refused what was typed and said why. Sending it again would not help, so that one
					// box is given up. After a refusal of several, they are sent one by one to find it.
					var no = refused(error);
					// What else was not saved stays waiting, under anything newer.
					if (!no || taken.count > 1) Object.keys(sending).forEach(function (group) {
						mine.waiting[group] = Object.assign({}, sending[group], mine.waiting[group] || {});
						mine.seen[group] = Object.assign({}, mine.seen[group] || {}, seen[group] || {});
					});
					saved(t("Not saved"), "bad");
					if (no) {
						mine.apart = Object.keys(mine.waiting).length > 0;
						if (mine === view && mine.apart) {
							return flush().then(function () {
								if (mine === view) saved(t("Not saved"), "bad");
								throw error;
							});
						}
					} else if (mine === view) {
						offerAgain();
					}
					throw error;
				}
			);
			mine.saving.catch(function () {});
			return mine.saving;
		}

		function offerAgain() {
			var box = el.querySelector(".pim-saved");
			if (!box) return;
			box.innerHTML = esc(t("Not saved. Check your connection.")) + ' <button class="pim-btn small" data-act="resave">' + esc(t("Try again")) + "</button>";
		}

		// ---- Two people at one box (D63) -------------------------------------------------------

		// The person's own save moved these boxes on. A newer change of the same box, still waiting, is
		// measured against that, so nobody is ever stopped by a save of their own.
		function nowHolds(product, sent, clashes) {
			var values = boxValues(product);
			["product", "text", "details"].forEach(function (group) {
				Object.keys(sent[group] || {}).forEach(function (box) {
					var clashed = clashes.some(function (row) {
						return row.group === group && row.box === box;
					});
					if (clashed || !(box in values[group])) return;
					view.drawn[group][box] = values[group][box];
					if (view.seen[group] && box in view.seen[group]) view.seen[group][box] = values[group][box];
				});
			});
		}

		function savedAll() {
			if (view.clashes && view.clashes.length) return saved(t("Not all saved. Someone else changed the same box."), "bad");
			saved(t("Saved"));
		}

		// Kept on the page until the person has chosen: nothing is lost without a word.
		function addClash(row) {
			view.clashes = view.clashes
				.filter(function (other) {
					return other.key !== row.key;
				})
				.concat([row]);
			drawClashes();
			savedAll();
			frappe.show_alert({ message: esc(t("{0}: someone else changed this too. Choose which one stays, at the top of the page.", [row.label])), indicator: "orange" }, 12);
			var at = scope.document.activeElement;
			if (!(el.contains(at) && at.matches("input, textarea, select, .ql-editor"))) lookAtClashes();
		}

		function drawClashes() {
			var box = el.querySelector("[data-clashes]");
			if (box) box.innerHTML = clashesHtml(view.clashes);
		}

		function lookAtClashes() {
			var box = el.querySelector("[data-clashes]");
			if (box) box.scrollIntoView({ block: "center" });
		}

		// The person went to another page before the answer came.
		function tellLeftBehind(clashes) {
			tellProblems(
				(clashes || []).map(function (row) {
					return t("{0}: {1} changed this too, so yours was not saved. You wrote: {2}", [row.label, row.by || t("Someone"), row.mine]);
				})
			);
		}

		function tookClashes(clashes, sent) {
			clashes.forEach(function (row) {
				var typed = sent[row.group][row.box];
				addClash(
					Object.assign({ key: row.group + "." + row.box }, row, {
						keepMine: function () {
							if (view.seen[row.group]) delete view.seen[row.group][row.box];
							view.drawn[row.group][row.box] = row.now;
							if (row.box === "product_family") return changeKind({ value: typed, label: row.mine });
							return change(row.group + "." + row.box, typed).then(redraw);
						},
						keepTheirs: redraw,
					})
				);
			});
		}

		// The answer to a save: the marks and the next step are drawn again, the boxes are left alone.
		function arrived(product, sent) {
			var before = view.product;
			view.product = product;
			var structure = sent && sent.product && ("product_family" in sent.product || "shop_cost_centre" in sent.product);
			if (structure || before.can_edit !== product.can_edit) return redraw();
			var head = el.querySelector(".pim-head");
			if (head) head.innerHTML = headHtml(product);
			var next = el.querySelector(".pim-next");
			if (next) next.innerHTML = nextHtml(view);
			// "1,5" was understood as 1.5: the box says so, unless the person is typing in it again.
			product.details.forEach(function (detail) {
				if (!sent || !sent.details || !(detail.attribute in sent.details)) return;
				if (["Integer", "Decimal", "Measurement"].indexOf(detail.kind) === -1 || detail.value === null) return;
				var box = el.querySelector('[data-box="details.' + detail.attribute + '"]');
				if (box && box !== scope.document.activeElement && readNumber(box.value).number === detail.value) box.value = detail.value;
			});
			// A new category may bring the category map's suggestion with it.
			var google = el.querySelector("[data-google-box]");
			if (google) google.innerHTML = googleHtml(product);
			[].forEach.call(el.querySelectorAll(".pim-advice"), function (box) {
				if (!view.local) box.outerHTML = adviceHtml(product.text, box.dataset.advice);
			});
			var preview = el.querySelector(".pim-google");
			if (preview) preview.innerHTML = googlePreviewHtml(product.text, product.product_name);
			parts(product, view.prices, view.ai, view.packs).forEach(function (part) {
				var section = el.querySelector('.pim-part[data-key="' + part.key + '"]');
				if (!section) return;
				var old = section.querySelector(".pim-part-head");
				var focused = scope.document.activeElement === old;
				old.outerHTML = partHead(part, view.open === part.key);
				if (focused) section.querySelector(".pim-part-head").focus();
			});
		}

		function redraw() {
			var note = el.querySelector(".pim-saved");
			var text = note ? note.textContent : "";
			var tone = note && note.classList.contains("bad") ? "bad" : "";
			draw(productHtml(view));
			if (text) saved(text, tone);
		}

		function took_product(product) {
			view.product = product;
			redraw();
		}

		// One step on a Google category, from the product's page or from the Manager's list.
		function googleStep(button, method, args, done) {
			var listed = button.dataset.name;
			busy(button, true);
			return flush()
				.then(function () {
					return call(GOOGLE + method, Object.assign({ product: listed || view.id }, args));
				})
				.then(function () {
					return listed ? call(CHOOSER + "exceptions", {}, { type: "GET" }) : call("product", { name: view.id });
				})
				.then(
					function (answer) {
						if (listed) {
							view.data = answer;
							draw(googleListHtml(answer));
							frappe.show_alert({ message: esc(done), indicator: "green" });
							return;
						}
						took_product(answer);
						saved(done);
						var again = el.querySelector('[data-act="google-choose"]');
						if (again) again.focus({ preventScroll: true });
					},
					function (error) {
						busy(button, false);
						throw error;
					}
				);
		}

		function chooseForShop(surface, change) {
			saved(t("Saving…"));
			return call(SHOPS + "choose", Object.assign({ name: view.id, surface: surface }, change)).then(
				function (product) {
					took_product(product);
					saved(t("Saved"));
				},
				redraw
			);
		}

		function chooseGoesWith(name, how) {
			saved(t("Saving…"));
			return flush()
				.then(function () {
					return call(GOES_WITH + "choose", { name: view.id, products: JSON.stringify(goesWithOrder(view.product.goes_with, name, how)) });
				})
				.then(function (product) {
					took_product(product);
					saved(t("Saved"));
					// The button pressed is drawn again or gone: the person stays at this list.
					var mine = '.pim-part[data-key="goes_with"] ';
					var at = how === "earlier" && el.querySelector(mine + '[data-act="goes-earlier"][data-product="' + scope.CSS.escape(name) + '"]');
					at = at || el.querySelector(mine + "[data-goes]") || el.querySelector(mine + "[data-act]");
					if (at) at.focus({ preventScroll: true });
				}, redraw);
		}

		function openPart(key, move) {
			view.open = key;
			redraw();
			var section = el.querySelector('.pim-part[data-key="' + key + '"]');
			if (section && move) {
				section.scrollIntoView({ block: "start", behavior: "smooth" });
				section.querySelector(".pim-part-head").focus({ preventScroll: true });
			}
		}

		// ---- Starting from photos -------------------------------------------------------------

		// What was read fills the form once; what the person typed since is kept.
		function tookPhotos(page) {
			var read = page.read || { versions: [] };
			page.read = read;
			page.same = page.same || [];
			view.page = page;
			["product_name", "manufacturer_model", "brand"].forEach(function (box) {
				if (!view.form[box]) view.form[box] = read[box] || "";
			});
			if (!view.form.family) {
				view.form.family = read.family || "";
				view.form.family_label = read.family_label || "";
			}
			// Figures typed and not saved yet stay when a photo or the reading draws the page again.
			var form = el.querySelector('[data-form="measures"]');
			if (form && !view.measured) Object.assign(page.measures, measuredIn(form));
			view.measured = false;
			draw(photosHtml(view));
		}

		// Figures typed without pressing Save are saved before the page moves on, so none are lost.
		function saveFigures() {
			var mine = view;
			if (!mine.figures) return Promise.resolve();
			return call(MEASURES + "save_sizes", { check_in: mine.page.name, values: JSON.stringify(mine.figures) }).then(function (page) {
				mine.figures = null;
				return page;
			});
		}

		// ---- The barcode at check-in (D57) ----------------------------------------------------

		function keepBarcode(box) {
			var mine = view;
			var code = box.value.trim();
			if (code === (mine.page.measures.barcode || "") || code === mine.asking) return;
			mine.asking = code;
			function answered() {
				mine.asking = undefined;
			}
			function keep() {
				mine.adding = (mine.adding || Promise.resolve())
					.catch(function () {})
					.then(function () {
						return call(MEASURES + "save_barcode", { check_in: mine.page.name, barcode: code });
					});
				return mine.adding.then(function (page) {
					answered();
					if (mine !== view) return;
					tookPhotos(page);
					saved(t("Saved"));
				}, answered);
			}
			if (mine.page.name) return keep();
			// Nothing is kept before the first photo, so that looking a barcode up makes nothing.
			if (!code) {
				answered();
				mine.page.measures.barcode = "";
				mine.known = null;
				return draw(photosHtml(mine));
			}
			call(MEASURES + "look_up", { barcode: code }).then(function (answer) {
				answered();
				if (mine !== view) return;
				if (mine.page.name) return keep();
				mine.page.measures.barcode = answer.barcode;
				mine.known = answer.same;
				keepPlace(function () {
					draw(photosHtml(mine));
				});
				var own = el.querySelector("#pim-pack-barcode");
				if (own) own.value = answer.barcode;
			}, answered);
		}

		// ---- The voice note. Only its own card is drawn again: somebody may be typing beside it.

		function drawVoice(page) {
			if (page) view.page.voice = page.voice;
			var card = el.querySelector(".pim-voice");
			if (!card) return;
			var had = card.contains(scope.document.activeElement);
			card.outerHTML = voiceHtml(view);
			if (had) focus(".pim-voice button, .pim-voice textarea");
			if (page && page.voice.state === "Writing") waitForVoice(0);
		}

		function waitForVoice(times) {
			var mine = view;
			scope.setTimeout(function () {
				if (mine !== view || times > ASK_TIMES || !mine.page.voice || mine.page.voice.state !== "Writing") return;
				call(CHECK_IN + "state", { check_in: mine.page.name }).then(function (page) {
					if (mine !== view || !page.voice) return;
					var typing = scope.document.activeElement && scope.document.activeElement.id === "pim-voice-words";
					if (typing || (page.voice.state === "Writing" && page.voice.message === mine.page.voice.message)) return waitForVoice(times + 1);
					drawVoice(page);
				}, said);
			}, ASK_EVERY);
		}

		function record() {
			var mine = view;
			scope.navigator.mediaDevices.getUserMedia({ audio: true }).then(
				function (stream) {
					if (mine !== view) return hush(stream);
					var kind = ["audio/webm", "audio/mp4", "audio/ogg"].filter(function (type) {
						return scope.MediaRecorder.isTypeSupported(type);
					})[0];
					var recorder = new scope.MediaRecorder(stream, { mimeType: kind, audioBitsPerSecond: 32000 });
					var parts = [];
					var recording = { seconds: 0, stop: function () { recorder.stop(); } };
					var began = Date.now();
					var tick = scope.setInterval(function () {
						// Whoever leaves the page is no longer recorded.
						if (mine !== view) return recorder.state !== "inactive" && recorder.stop();
						recording.seconds = Math.round((Date.now() - began) / 1000);
						var time = el.querySelector(".pim-voice-time");
						if (time) time.textContent = clock(recording.seconds);
						if (recording.seconds >= mine.page.voice.most_seconds && recorder.state !== "inactive") recorder.stop();
					}, 500);
					recorder.ondataavailable = function (event) {
						if (event.data.size) parts.push(event.data);
					};
					recorder.onstop = function () {
						scope.clearInterval(tick);
						hush(stream);
						mine.recording = null;
						if (mine !== view) return;
						var type = (kind || recorder.mimeType || "audio/webm").split(";")[0];
						sendVoice(new scope.File(parts, "voice-note." + type.split("/")[1], { type: type }), Math.max(1, recording.seconds));
					};
					mine.recording = recording;
					recorder.start();
					drawVoice();
				},
				function () {
					frappe.show_alert({ message: esc(t("The microphone is not allowed for this site. Allow it in the browser's settings, or type the words.")), indicator: "orange" });
				}
			);
		}

		function hush(stream) {
			stream.getTracks().forEach(function (track) {
				track.stop();
			});
		}

		function sendVoice(file, seconds) {
			var mine = view;
			mine.sending_voice = true;
			drawVoice();
			upload(file, mine.page.name, "PIM Check In")
				.then(function (uploaded) {
					return call(VOICE + "add", { check_in: mine.page.name, file: uploaded, seconds: seconds });
				})
				.then(
					function (page) {
						mine.sending_voice = false;
						if (mine !== view) return;
						drawVoice(page);
						saved(t("Saved"));
						focus("#pim-voice-words");
					},
					function () {
						mine.sending_voice = false;
						if (mine !== view) return;
						drawVoice();
						saved(t("The recording was not kept. Check your connection and record it again."), "bad");
					}
				);
		}

		function sendPhoto(file, slot) {
			var mine = view;
			saved(t("Adding the photo…"));
			mine.adding = (mine.adding || Promise.resolve())
				.catch(function () {})
				.then(function () {
					return mine.page.name ? mine.page.name : call(CHECK_IN + "start").then(function (page) {
						mine.page.name = page.name;
						// The address now names these photos, so a reload finds them again.
						scope.history.replaceState(scope.history.state, "", "/desk/pim-home/photos/" + encodeURIComponent(page.name));
						// A barcode looked up before the first photo is kept with it.
						var code = mine.page.measures && mine.page.measures.barcode;
						if (!code) return page.name;
						return call(MEASURES + "save_barcode", { check_in: page.name, barcode: code }).then(function () {
							return page.name;
						});
					});
				})
				.then(function (name) {
					return upload(file, name, "PIM Check In").then(function (uploaded) {
						return call(CHECK_IN + "add_photo", { check_in: name, slot: slot, file: uploaded });
					});
				});
			mine.adding.then(
				function (page) {
					if (mine !== view) return;
					tookPhotos(page);
					saved(t("Saved"));
				},
				function () {
					saved(t("The photo was not added. Check your connection and take it again."), "bad");
				}
			);
		}

		function waitForReading(times) {
			var mine = view;
			scope.setTimeout(function () {
				if (mine !== view || times > ASK_TIMES) return;
				call(CHECK_IN + "state", { check_in: mine.page.name }).then(function (page) {
					if (mine !== view) return;
					if (page.read_state === "Reading") {
						// The provider is busy: say so, and look again now and then.
						if (page.read_message !== mine.page.read_message) tookPhotos(page);
						return waitForReading(times + 1);
					}
					tookPhotos(page);
					var form = el.querySelector('[data-form="make"]');
					if (form) form.scrollIntoView({ block: "start" });
				}, said);
			}, ASK_EVERY);
		}

		// ---- What the AI suggests -------------------------------------------------------------

		function askSuggestions(times) {
			var mine = view;
			call(AI + "suggestions", { product: mine.id }).then(function (ai) {
				if (mine !== view || !ai) return;
				tookSuggestions(ai, times);
			}, said);
		}

		function tookSuggestions(ai, times) {
			var mine = view;
			mine.ai = ai;
			drawWhenFree();
			if (ai.writing && times < ASK_TIMES) {
				scope.setTimeout(function () {
					if (mine === view) askSuggestions(times + 1);
				}, ASK_EVERY);
			}
		}

		// Never while someone is typing: the page is drawn again when they leave the box.
		function drawWhenFree() {
			var at = scope.document.activeElement;
			if (el.contains(at) && at.matches("input, textarea, select, .ql-editor")) {
				at.addEventListener("blur", function () {
					scope.setTimeout(function () {
						if (view.name === "product") flush().then(drawWhenFree, said);
					}, 150);
				}, { once: true });
				return;
			}
			redraw();
		}

		function waitForWords(times) {
			var mine = view.local;
			scope.setTimeout(function () {
				if (mine !== view.local || times > ASK_TIMES) return;
				call(LOCAL + "text", wordsAt()).then(function (words) {
					if (mine !== view.local) return;
					if (words.suggest_state === "writing" && words.suggest_note === mine.suggest_note) return waitForWords(times + 1);
					// The boxes may stay as they are for a while, so they keep what they were drawn with.
					words.had = mine.had;
					if (words.suggest_state === "writing") {
						view.local = words;
						drawWhenFree();
						return waitForWords(times + 1);
					}
					view.local = words;
					drawWhenFree();
				}, said);
			}, ASK_EVERY);
		}

		// ---- Words for a language, a place or a shop ------------------------------------------

		function wordsAt() {
			return { product: view.id, locale: view.local.locale, place: view.local.place, shop: view.local.shop };
		}

		// One save after the other, each box as it is left. The boxes themselves are not drawn again.
		function saveLocal(box, value) {
			var mine = view.local;
			var at = wordsAt();
			var changes = {};
			changes[box] = value;
			mine.boxes[box] = value;
			mine.had = mine.had || {};
			saved(t("Saving…"));
			view.local_saving = (view.local_saving || Promise.resolve())
				.catch(function () {})
				.then(function () {
					var seen = {};
					if (box in mine.had) seen[box] = mine.had[box];
					return call(LOCAL + "save", Object.assign({ changes: JSON.stringify(changes), seen: JSON.stringify(seen) }, at));
				})
				.then(function (words) {
					if (words.clashes) tookLocalClash(words, at, box, value);
					else mine.had[box] = localValues(words)[box];
					return words;
				});
			view.local_saving.then(
				function (words) {
					if (view.local !== mine) return;
					["stage", "can_send", "live", "name", "look_again"].forEach(function (key) {
						mine[key] = words[key];
					});
					var step = el.querySelector(".pim-local-step");
					if (step) step.innerHTML = localStepHtml(mine);
					savedAll();
				},
				function () {
					saved(t("Not saved"), "bad");
				}
			);
		}

		function tookLocalClash(words, at, box, typed) {
			if (view.name !== "product" || view.id !== at.product) return tellLeftBehind(words.clashes);
			function here(answer) {
				if (view.local && ["locale", "place", "shop"].every(function (key) { return (view.local[key] || "") === (at[key] || ""); })) view.local = answer;
				redraw();
			}
			words.clashes.forEach(function (row) {
				addClash(
					Object.assign({ key: ["local", at.locale, at.place, at.shop, row.box].join(".") }, row, {
						label: row.label + ", " + words.label,
						keepMine: function () {
							var changes = {};
							var seen = {};
							changes[box] = typed;
							seen[box] = row.now;
							return call(LOCAL + "save", Object.assign({ changes: JSON.stringify(changes), seen: JSON.stringify(seen) }, at)).then(function (answer) {
								if (answer.clashes) return tookLocalClash(answer, at, box, typed);
								here(answer);
							});
						},
						keepTheirs: function () {
							return call(LOCAL + "text", at).then(here);
						},
					})
				);
			});
		}

		function stepLocal(method, button, args, done) {
			busy(button, true);
			return (view.local_saving || Promise.resolve())
				.then(function () {
					return call(LOCAL + method, Object.assign(wordsAt(), args || {}));
				})
				.then(
					function (words) {
						view.local = words;
						redraw();
						frappe.show_alert({ message: esc(done), indicator: "green" });
						return words;
					},
					function (error) {
						busy(button, false);
						throw error;
					}
				);
		}

		// The one picker: every language and place, and the shops that need words of their own.
		function pickWords(shop, shopName) {
			call(LOCAL + "choices", { product: view.id, shop: shop || "" }).then(function (answer) {
				var sheet = scope.document.createElement("dialog");
				var heading = shop ? t("Only in {0}", [shopName]) : t("Words for");
				sheet.className = "pim-sheet";
				sheet.setAttribute("aria-label", heading);
				sheet.innerHTML =
					'<div class="pim-sheet-head"><h2>' +
					esc(heading) +
					'</h2><button class="pim-btn small" data-close aria-label="' +
					esc(t("Close")) +
					'">' +
					icon("close") +
					'</button></div><div class="pim-search">' +
					icon("search") +
					'<input type="search" aria-label="' +
					esc(t("Search")) +
					'" placeholder="' +
					esc(t("Type a country, a city or a language")) +
					'"></div><div class="pim-options"></div>';
				el.appendChild(sheet);
				var box = sheet.querySelector("input");
				var list = sheet.querySelector(".pim-options");
				function fill() {
					var find = plainLetters(box.value);
					function matches(label) {
						return plainLetters(label).indexOf(find) !== -1;
					}
					var html = "";
					if (!shop && matches(answer.main_label)) html += "<button data-main><strong>" + esc(answer.main_label) + "</strong></button>";
					answer.rows.forEach(function (row, index) {
						if (!matches(row.label)) return;
						html += '<button data-index="' + index + '"><strong>' + esc(row.label) + "</strong>" + (row.stage.key === "none" ? '<span class="pim-muted">' + esc(row.stage.label) + "</span>" : pill(row.stage)) + "</button>";
					});
					var shops = shop ? [] : answer.shops.filter(function (row) { return matches(row.label); });
					if (shops.length) {
						html += '<p class="pim-options-head">' + esc(t("True in one shop only, such as its own branch?")) + "</p>";
						shops.forEach(function (row) {
							html += '<button data-shop="' + esc(row.value) + '" data-label="' + esc(row.label) + '"><strong>' + esc(t("Only in {0}", [row.label])) + "</strong>" + (row.written ? '<span class="pim-muted">' + esc(count(row.written, "text", "texts")) + "</span>" : "") + "</button>";
						});
					}
					list.innerHTML = html || '<p class="pim-muted pim-none">' + esc(t("Nothing found. A PIM Manager adds a place under Places.")) + "</p>";
				}
				function finish() {
					sheet.close();
					sheet.remove();
				}
				box.addEventListener("input", fill);
				sheet.addEventListener("cancel", function (event) {
					event.preventDefault();
					finish();
				});
				sheet.addEventListener("click", function (event) {
					var hit = event.target.closest("button");
					if (event.target === sheet || (hit && "close" in hit.dataset)) return finish();
					if (!hit) return;
					finish();
					if (hit.dataset.shop) return pickWords(hit.dataset.shop, hit.dataset.label);
					if ("main" in hit.dataset) {
						view.local = null;
						return redraw();
					}
					var row = answer.rows[Number(hit.dataset.index)];
					call(LOCAL + "text", { product: view.id, locale: row.locale, place: row.place, shop: shop || "" }).then(function (words) {
						view.local = words;
						redraw();
						var button = el.querySelector('[data-act="words-for"]');
						if (button) button.focus();
					}, said);
				});
				sheet.showModal();
				fill();
			}, said);
		}

		function tookItems(answer, afresh) {
			view.rows = afresh ? answer.rows : view.rows.concat(answer.rows);
			view.more = answer.more;
			view.most = answer.most;
			keepPlace(function () {
				draw(itemsHtml(view));
			});
		}

		function askItems(from) {
			var mine = ++asked;
			return call(ITEMS + "waiting", { search: view.search, item_group: view.group, start: from }).then(function (answer) {
				if (mine === asked) tookItems(answer, !from);
			}, said);
		}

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

		// ---- Pictures -------------------------------------------------------------------------

		// A photo marked as made with AI is not made smaller: that would drop the mark.
		function smaller(file) {
			if (!scope.pimEveryPage || !scope.pimEveryPage.saysAI) return shrunk(file);
			return scope.pimEveryPage.saysAI(file).then(function (yes) {
				return yes ? file : shrunk(file);
			});
		}

		function shrunk(file) {
			return new Promise(function (resolve) {
				if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size < 600000) return resolve(file);
				var image = new scope.Image();
				var url = scope.URL.createObjectURL(file);
				image.onerror = function () {
					resolve(file);
				};
				image.onload = function () {
					scope.URL.revokeObjectURL(url);
					var scale = Math.min(1, LONGEST_SIDE / Math.max(image.width, image.height));
					var canvas = scope.document.createElement("canvas");
					canvas.width = Math.round(image.width * scale);
					canvas.height = Math.round(image.height * scale);
					canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
					canvas.toBlob(
						function (blob) {
							if (!blob || blob.size >= file.size) return resolve(file);
							resolve(new scope.File([blob], file.name, { type: file.type }));
						},
						file.type,
						0.86
					);
				};
				image.src = url;
			});
		}

		function upload(file, name, doctype) {
			return smaller(file).then(function (ready) {
				var form = new scope.FormData();
				form.append("file", ready, ready.name);
				form.append("doctype", doctype || "PIM Product Model");
				form.append("docname", name);
				form.append("is_private", "1");
				return scope
					.fetch("/api/method/upload_file", {
						method: "POST",
						headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
						body: form,
					})
					.then(function (response) {
						if (!response.ok) throw new Error("upload");
						return response.json();
					})
					.then(function (answer) {
						return answer.message.name;
					});
			});
		}

		// One after the other: two pictures placed on one product at once get in each other's way.
		function addPictures(files, product, hasMain, tell) {
			var problems = [];
			return files
				.reduce(function (before, file, index) {
					return before.then(function () {
						if (tell) tell(index + 1, files.length);
						return upload(file, product)
							.then(function (name) {
								var role = hasMain ? "alternate_image" : "primary_image";
								return call(PICTURES + "add_product_picture", { product_model: product, file: name, media_role: role });
							})
							.then(
								function () {
									hasMain = true;
								},
								function () {
									problems.push(file.name);
								}
							);
					});
				}, Promise.resolve())
				.then(function () {
					if (problems.length) {
						frappe.msgprint(esc(t("Not added: {0}. Choose a JPG, PNG, WebP or GIF picture and try again.", [problems.join(", ")])));
					}
				});
		}

		function hasMain(product) {
			return product.pictures.some(function (picture) {
				return picture.is_main;
			});
		}

		// ---- The pick box: one way to choose a category, a brand, a kind or a stock item ------

		function pick(button) {
			var kind = button.dataset.kind;
			var titles = {
				family: t("Kind of product"),
				category: t("Category"),
				brand: t("Brand"),
				item: t("Stock item"),
				shop: t("Shop or business"),
				unit: t("Unit"),
				person: t("Give it to someone"),
				product: t("Goes well with"),
			};
			return new Promise(function (resolve) {
				var sheet = scope.document.createElement("dialog");
				sheet.className = "pim-sheet";
				sheet.setAttribute("aria-label", titles[kind]);
				sheet.innerHTML =
					'<div class="pim-sheet-head"><h2>' +
					esc(titles[kind]) +
					'</h2><button class="pim-btn small" data-close aria-label="' +
					esc(t("Close")) +
					'">' +
					icon("close") +
					'</button></div><div class="pim-search">' +
					icon("search") +
					'<input type="search" aria-label="' +
					esc(t("Search")) +
					'" placeholder="' +
					esc(t("Type to search")) +
					'"></div><div class="pim-options" role="listbox"></div>';
				el.appendChild(sheet);
				var list = sheet.querySelector(".pim-options");
				var box = sheet.querySelector("input");
				var turn = 0;
				function finish(choice) {
					sheet.close();
					sheet.remove();
					button.focus();
					resolve(choice);
				}
				function load() {
					var mine = ++turn;
					var asking =
						kind === "person"
							? call("people").then(function (rows) {
									return rows.filter(function (row) {
										return row.label.toLowerCase().indexOf(box.value.toLowerCase()) !== -1;
									});
								})
							: call("choices", { kind: kind, search: box.value, attribute: button.dataset.unitOf || "" });
					asking.then(function (rows) {
						if (mine !== turn) return;
						// The product itself, and what is on its list already, are not offered again.
						if (kind === "product") {
							var there = goesWithOrder(view.product.goes_with, view.id, "on");
							rows = rows.filter(function (row) {
								return there.indexOf(row.value) === -1;
							});
						}
						var html = "";
						if (button.dataset.value && (kind === "brand" || kind === "item")) {
							html += '<button role="option" data-clear>' + esc(kind === "brand" ? t("No brand") : t("None of these")) + "</button>";
						}
						rows.forEach(function (row, index) {
							html +=
								'<button role="option" data-index="' +
								index +
								'"' +
								(row.disabled ? " disabled" : "") +
								' aria-selected="' +
								(row.value === button.dataset.value) +
								'"><strong>' +
								esc(row.label) +
								"</strong>" +
								(row.hint ? '<span class="pim-muted">' + esc(row.hint) + "</span>" : "") +
								"</button>";
						});
						list.innerHTML = html || '<p class="pim-muted pim-none">' + esc(t("Nothing found. Try fewer letters.")) + "</p>";
						list.onclick = function (event) {
							var hit = event.target.closest("button");
							if (!hit || hit.disabled) return;
							finish("clear" in hit.dataset ? { value: "", label: "" } : rows[Number(hit.dataset.index)]);
						};
					}, said);
				}
				var pause;
				box.addEventListener("input", function () {
					clearTimeout(pause);
					pause = setTimeout(load, 200);
				});
				sheet.addEventListener("cancel", function (event) {
					event.preventDefault();
					finish(null);
				});
				sheet.addEventListener("click", function (event) {
					if (event.target === sheet || event.target.closest("[data-close]")) finish(null);
				});
				sheet.showModal();
				box.focus();
				load();
			});
		}

		// Why something is sent back. The window stays open, with the words, when sending fails.
		function askReason(send) {
			askWords(t("What has to change?"), t("Say what is wrong and what you expect"), t("Send back"), send);
		}

		function askWords(title, label, press, send, now, help) {
			var dialog = new frappe.ui.Dialog({
				title: title,
				fields: [
					{
						fieldtype: "Small Text",
						fieldname: "reason",
						label: label,
						description: help || "",
						default: now || "",
						reqd: now === undefined ? 1 : 0,
					},
				],
				primary_action_label: press,
				primary_action: function (values) {
					dialog.disable_primary_action();
					send(values.reason).then(
						function () {
							dialog.hide();
						},
						function () {
							dialog.enable_primary_action();
						}
					);
				},
			});
			dialog.show();
		}

		// Which colour, size or other version a picture shows. Nothing ticked: every version.
		function askVersions(picture) {
			var boxes = [];
			var fields = [{ fieldtype: "HTML", options: '<p class="text-muted">' + esc(t("Tick what it shows. A shop then shows it when a customer chooses that. Tick nothing if it stands for every version.")) + "</p>" }];
			view.product.picture_versions.forEach(function (kind) {
				fields.push({ fieldtype: "Section Break", label: esc(kind.label) });
				kind.values.forEach(function (value) {
					var name = "v" + boxes.length;
					boxes.push({ name: name, attribute: kind.attribute, key: value.key });
					fields.push({
						fieldtype: "Check",
						fieldname: name,
						label: esc(value.label),
						default: picture.versions.some(function (row) {
							return row.attribute === kind.attribute && row.key === value.key;
						})
							? 1
							: 0,
					});
				});
			});
			var dialog = new frappe.ui.Dialog({
				title: t("Which version does this picture show?"),
				fields: fields,
				primary_action_label: t("Save"),
				primary_action: function (values) {
					dialog.disable_primary_action();
					call(VERSION_PICTURES + "mark", {
						product_media: picture.product_media,
						versions: JSON.stringify(
							boxes
								.filter(function (box) {
									return values[box.name];
								})
								.map(function (box) {
									return { attribute: box.attribute, key: box.key };
								})
						),
					}).then(
						function (product) {
							dialog.hide();
							took_product(product);
							saved(t("Saved"));
						},
						function () {
							dialog.enable_primary_action();
						}
					);
				},
			});
			dialog.show();
		}

		// Another kind asks for other details. What would be lost is said first, and lost only on a yes.
		function changeKind(choice) {
			if (choice.value === view.product.product_family) return redraw();
			return flush()
				.then(function () {
					return call("kind_change", { name: view.id, product_family: choice.value }, { type: "GET" });
				})
				.then(function (answer) {
					function go_on(lose) {
						if (lose) view.waiting.lose_details = { yes: 1 };
						return change("product.product_family", choice.value).catch(redraw);
					}
					if (answer.refused) {
						redraw();
						return frappe.msgprint(esc(answer.refused));
					}
					if (!answer.lost.length) return go_on(false);
					frappe.confirm(
						"<p>" +
							esc(t("{0} does not ask for these details, so they are taken away:", [choice.label])) +
							"</p><ul>" +
							answer.lost
								.map(function (row) {
									return "<li>" + esc(row.label + ": " + row.value) + "</li>";
								})
								.join("") +
							"</ul>",
						function () {
							go_on(true);
						},
						redraw
					);
				}, redraw);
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

		function bringIn(codes, family) {
			var mine = view;
			return call(ITEMS + "make", { codes: JSON.stringify(codes), product_family: family }).then(function (result) {
				return call(ITEMS + "groups")
					.then(function (groups) {
						mine.groups = groups;
						// A group whose last item was just brought in is not in the list any more.
						if (!groups.some(function (group) { return group.name === mine.group; })) mine.group = "";
						return call(ITEMS + "waiting", { search: mine.search, item_group: mine.group });
					})
					.then(function (answer) {
						if (view !== mine) return;
						mine.result = result;
						mine.asked_family = family;
						mine.again_items = false;
						mine.chosen = {};
						tookItems(answer, true);
						el.scrollIntoView({ block: "start" });
					});
			});
		}

		// ---- What each button does ------------------------------------------------------------

		var acts = {
			again: function () {
				if (view.again) view.again();
			},
			leave: function () {
				flush().then(goBack, goBack);
			},
			stage: function (button) {
				view.stage = button.dataset.stage;
				ask(0);
			},
			more: function () {
				ask(view.rows.length);
			},
			"pack-open": function (button) {
				view.pack = button.dataset.offer;
				redraw();
				focus('form[data-offer="' + view.pack + '"] input');
			},
			white: function (button) {
				var mine = view;
				busy(button, true);
				call(WHITE + "make_white_backgrounds", { product: view.id }).then(
					function (answer) {
						if (view !== mine) return;
						took_product(answer.product);
						if (answer.made) return focus(".pim-white button");
						var again = el.querySelector('[data-act="white"]');
						if (!again) return;
						again.focus({ preventScroll: true });
						var why = answer.not_cleared.map(function (row) {
							return row.why;
						});
						complain(again, why.join(" ") || t("Every picture has a clean copy already, or could not be opened."));
						again.scrollIntoView({ block: "center" });
					},
					function () {
						busy(button, false);
					}
				);
			},
			"white-choose": function (button) {
				var mine = view;
				busy(button, true);
				call(WHITE + "choose_white_background", { copy: button.dataset.copy, decision: button.dataset.decision }).then(
					function (product) {
						if (view !== mine) return;
						took_product(product);
						saved(t("Saved"));
						focus(product.white_backgrounds && product.white_backgrounds.copies.length ? ".pim-white button" : '.pim-part[data-key="pictures"] .pim-part-head');
					},
					function () {
						busy(button, false);
					}
				);
			},
			"draw-sizes": function (button) {
				busy(button, true);
				drawn(call(DRAWINGS + "make", { product: view.id })).then(null, function () {
					busy(button, false);
				});
			},
			"more-items": function () {
				askItems(view.rows.length);
			},
			"more-goods": function () {
				view.again_items = true;
				view.result = null;
				draw(itemsHtml(view));
				el.scrollIntoView({ block: "start" });
			},
			"set-up": function (button) {
				var code = button.dataset.code;
				var family = view.asked_family;
				call(KINDS + "plan_versions", { code: code, product_family: family }, { type: "GET" }).then(function (plan) {
					var words = "<ul><li>" + plan.lines.map(esc).join("</li><li>") + "</li></ul>";
					if (!plan.possible) return frappe.msgprint(words);
					frappe.confirm("<p>" + esc(t("Set up the kind {0} for these versions?", [plan.kind])) + "</p>" + words, function () {
						busy(button, true);
						call(KINDS + "set_up_versions", { code: code, product_family: family }).then(
							function () {
								return bringIn([code], family);
							}
						).catch(function () {
							busy(button, false);
						});
					});
				}, said);
			},
			"same-item": function (button) {
				var row = view.page.same.filter(function (same) {
					return same.item === button.dataset.item;
				})[0];
				var off = view.form.erp_item === row.item;
				view.form.product_name = (el.querySelector("#pim-new-name").value || "").trim() || (off ? "" : row.label);
				view.form.manufacturer_model = (el.querySelector("#pim-new-model").value || "").trim();
				view.form.erp_item = off ? "" : row.item;
				if (!off && !view.form.family && row.kind) {
					view.form.family = row.kind.value;
					view.form.family_label = row.kind.label;
				}
				keepPlace(function () {
					draw(photosHtml(view));
				});
			},
			"use-category": function (button) {
				change("product.primary_category", button.dataset.value).then(redraw, said);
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
						}, said);
					}
				);
			},
			bring: function (button) {
				var codes = Object.keys(view.chosen);
				var card = button.closest(".pim-bring");
				if (!view.family) return complain(card, t("Choose what kind of product they are."));
				if (codes.length > view.most) return complain(card, t("That is {0} products. Start at most {1} at a time.", [codes.length, view.most]));
				busy(button, true);
				button.textContent = t("Starting…");
				bringIn(codes, view.family).catch(function () {
					busy(button, false);
					button.textContent = bringWords(codes.length);
				});
			},
			family: function (button) {
				view.family = button.dataset.value;
				el.querySelectorAll('[data-act="family"]').forEach(function (chip) {
					chip.setAttribute("aria-pressed", String(chip === button));
				});
			},
			pick: function (button) {
				pick(button).then(function (choice) {
					if (!choice) return;
					if (button.dataset.version !== undefined) {
						return sureOf(choice).then(function () {
							view.items[button.dataset.version] = choice.value ? choice : {};
							redraw();
						});
					}
					if (button.dataset.goes !== undefined) return chooseGoesWith(choice.value, "on");
					if (button.dataset.itemUnit !== undefined) {
						view.item_unit = choice.value;
						return redraw();
					}
					button.dataset.value = choice.value;
					var words = button.querySelector("span");
					words.textContent = choice.value ? choice.label : t("Not chosen");
					words.className = choice.value ? "" : "pim-muted";
					if (button.dataset.unitOf) return measure(button.dataset.unitOf);
					if (view.name === "photos") {
						view.form[button.dataset.kind] = choice.value;
						if (button.dataset.kind === "family") view.form.family_label = choice.label;
						return;
					}
					if (view.name === "add" || view.name === "items") {
						view.family = choice.value;
						view.family_label = choice.label;
						view.family_offered = false;
						return;
					}
					if (button.dataset.box === "product.product_family") return changeKind(choice);
					change(button.dataset.box, choice.value).catch(function () {
						// Refused: show again what the product really has.
						redraw();
					});
				});
			},
			toggle: function (button) {
				var key = button.dataset.part;
				flush().catch(said);
				if (view.open === key) {
					view.open = null;
					redraw();
				} else openPart(key, false);
				var head = el.querySelector('.pim-part[data-key="' + key + '"] .pim-part-head');
				if (head) head.focus({ preventScroll: true });
			},
			open: function (button) {
				var key = button.dataset.part;
				if (el.querySelector('.pim-part[data-key="' + key + '"]')) openPart(key, true);
				else scope.location.href = "/desk/pim-product-model/" + encodeURIComponent(view.id);
			},
			next: function () {
				var todo = inOrder(view.product, view.product.left)[0] || inOrder(view.product, view.product.later)[0];
				if (todo) acts.open({ dataset: { part: todo.part } });
			},
			onward: function (button) {
				var here = button.dataset.part;
				flush().then(function () {
					var next = firstNeeded(view.product, here);
					if (next) openPart(next, true);
					else {
						view.open = null;
						redraw();
					}
				}, said);
			},
			clash: function (button) {
				var row = view.clashes.filter(function (one) {
					return one.key === button.dataset.key;
				})[0];
				if (!row) return;
				busy(button, true);
				view.clashes = view.clashes.filter(function (one) {
					return one !== row;
				});
				Promise.resolve(button.dataset.keep === "mine" ? row.keepMine() : row.keepTheirs()).then(
					function () {
						drawClashes();
						savedAll();
					},
					function () {
						// Refused or not sent: the choice stays on the page.
						view.clashes = view.clashes.concat([row]);
						drawClashes();
						savedAll();
					}
				);
			},
			resave: function () {
				flush().catch(said);
			},
			option: function (button) {
				var many = button.dataset.many === "1";
				var on = button.getAttribute("aria-pressed") !== "true";
				var group = button.parentElement.querySelectorAll(".pim-chip");
				if (!many) {
					group.forEach(function (chip) {
						chip.setAttribute("aria-pressed", "false");
					});
				}
				button.setAttribute("aria-pressed", String(on));
				var chosen = [].filter
					.call(group, function (chip) {
						return chip.getAttribute("aria-pressed") === "true";
					})
					.map(function (chip) {
						return chip.dataset.value;
					});
				change("details." + button.dataset.attribute, many ? chosen : chosen[0] === undefined ? "" : chosen[0]).catch(said);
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
					versions: JSON.stringify(
						rows.map(function (row) {
							var item = (view.items[row.label] || {}).value || "";
							return { values: row.values, label: row.label, erp_item: item, barcode: !item && p.item_barcode ? itemBarcode(view, row.label, rows.length) : "" };
						})
					),
				}).then(function (answer) {
					if (!answer.failed.length) {
						view.chosen = {};
						view.items = {};
						view.barcodes = {};
						view.adding = false;
					}
					var next = answer.failed.length ? null : firstNeeded(answer.product, "versions");
					view.product = answer.product;
					if (next) openPart(next, true);
					else redraw();
					askPrices();
					askPacks();
					if (answer.failed.length) tellFailed(answer.failed);
					else saved(t("Saved"));
				}, function () {
					busy(button, false);
				});
			},
			main: function (button) {
				call("make_main_picture", { product_media: button.dataset.placement }, { freeze: true }).then(took_product, said);
			},
			earlier: function (button) {
				var id = button.dataset.placement;
				saved(t("Saving…"));
				call(VERSION_PICTURES + "arrange", { name: view.id, order: JSON.stringify(pictureOrder(view.product.pictures, id)) }).then(function (product) {
					took_product(product);
					saved(t("Saved"));
					var again = [].filter.call(el.querySelectorAll('[data-act="earlier"], [data-act="main"]'), function (at) {
						return at.dataset.placement === id;
					}).pop();
					if (again) again.focus({ preventScroll: true });
				}, said);
			},
			"picture-versions": function (button) {
				var picture = view.product.pictures.filter(function (row) {
					return row.product_media === button.dataset.placement;
				})[0];
				askVersions(picture);
			},
			describe: function (button) {
				var picture = view.product.pictures.filter(function (row) {
					return row.product_media === button.dataset.placement;
				})[0];
				askWords(
					t("What does this picture show?"),
					t("One sentence, for example: Red claw hammer with a wooden handle"),
					t("Save"),
					function (text) {
						return call(PICTURES + "describe_picture", { product_media: picture.product_media, text: text || "" }).then(function (answer) {
							picture.alt_text = answer.alt_text;
							redraw();
							saved(t("Saved"));
						});
					},
					picture.alt_text
				);
			},
			"goes-earlier": function (button) {
				chooseGoesWith(button.dataset.product, "earlier");
			},
			"goes-off": function (button) {
				chooseGoesWith(button.dataset.product, "off");
			},
			"shop-earlier": function (button) {
				var surface = button.dataset.surface;
				var file = button.dataset.file;
				chooseForShop(surface, { chosen: JSON.stringify(shopOrder(view.product.shops, surface, file, "earlier")) }).then(function () {
					var again = [].filter.call(el.querySelectorAll('[data-act="shop-earlier"], [data-act="shop-file"]'), function (at) {
						return at.dataset.surface === surface && at.dataset.file === file;
					});
					if (again.length) again[again.length - 1].focus({ preventScroll: true });
				});
			},
			"remove-picture": function (button) {
				frappe.confirm(t("Remove this picture?"), function () {
					call(PICTURES + "remove_product_picture", { product_media: button.dataset.placement }, { freeze: true })
						.then(reload, said);
				});
			},
			"edit-anyway": function () {
				view.edit_anyway = true;
				redraw();
				focus(".pim-editor-long .ql-editor");
			},
			scan: function (button) {
				var mine = view;
				new frappe.ui.Scanner({
					dialog: true,
					multiple: false,
					allow_keep_open: false,
					on_scan: function (found) {
						var result = found && found.result;
						var box = el.querySelector("#" + button.dataset.into);
						if (mine !== view || !box || !result || !result.text) return;
						box.value = wholeBarcode(result.text, result.format && result.format.formatName);
						box.dispatchEvent(new scope.Event("change", { bubbles: true }));
					},
				});
			},
			"next-photos": function () {
				// Read while the next product is photographed, so nobody waits for it.
				var page = view.page;
				saveFigures().then(function () {
					if (view.page !== page) return;
					if (page.reads && page.read_state === "Not read") call(CHECK_IN + "read", { check_in: page.name }).catch(said);
					frappe.show_alert({ message: esc(t("Kept under My Work")), indicator: "green" });
					if (frappe.get_route()[2]) go("photos");
					else show(["pim-home", "photos"]);
					scope.history.replaceState(scope.history.state, "", "/desk/pim-home/photos");
					el.scrollIntoView({ block: "start" });
				}, said);
			},
			"read-photos": function (button) {
				busy(button, true);
				call(CHECK_IN + "read", { check_in: view.page.name }).then(
					function (page) {
						tookPhotos(page);
						if (page.read_state === "Reading") waitForReading(0);
					},
					function () {
						busy(button, false);
					}
				);
			},
			"voice-start": record,
			"voice-stop": function () {
				if (view.recording) view.recording.stop();
			},
			"voice-write": function (button) {
				busy(button, true);
				call(VOICE + "write_down", { check_in: view.page.name }).then(drawVoice, function () {
					busy(button, false);
				});
			},
			"voice-remove": function () {
				frappe.confirm(t("Remove the voice note? It cannot be brought back."), function () {
					call(VOICE + "remove", { check_in: view.page.name }).then(drawVoice, said);
				});
			},
			"type-it": function () {
				view.typing = true;
				if (view.page.read_state === "Reading") view.page.read_state = "Not read";
				draw(photosHtml(view));
				focus("#pim-new-name");
			},
			"remove-photo": function (button) {
				call(CHECK_IN + "remove_photo", { check_in: view.page.name, photo: button.dataset.photo }).then(tookPhotos, said);
			},
			"throw-away": function () {
				frappe.confirm(t("Remove these photos? They cannot be brought back."), function () {
					call(CHECK_IN + "throw_away", { check_in: view.page.name }).then(function () {
						go();
					}, said);
				});
			},
			"same-goods": function (button) {
				busy(button, true);
				call(CHECK_IN + "use_known_product", { check_in: view.page.name, product: button.dataset.product }).then(
					function (made) {
						go("product", made.name);
					},
					function () {
						busy(button, false);
					}
				);
			},
			"ask-ai": function (button) {
				busy(button, true);
				call(AI + "ask", { product: view.id }).then(
					function (ai) {
						tookSuggestions(ai, 0);
					},
					function () {
						busy(button, false);
					}
				);
			},
			"google-choose": function (button) {
				var g = view.product && view.product.google;
				root.pimGoogleChooser
					.open({ product: button.dataset.name || view.id, exceptions: true, note: g && g.sent_back ? g.note : "" })
					.then(function (choice) {
						if (!choice) return;
						var args = { category: choice.category, reason: choice.reason, note: choice.note, none_fits: choice.none_fits };
						googleStep(button, "choose_google_category", args, t("Saved")).catch(said);
					});
			},
			"google-confirm": function (button) {
				googleStep(button, "confirm_google_category", {}, t("Confirmed")).catch(said);
			},
			"google-back": function (button) {
				askWords(t("What should be chosen instead?"), t("In a few words, such as: look under Hammers"), t("Send back"), function (note) {
					return googleStep(button, "send_back_google_category", { note: note }, t("Sent back"));
				});
			},
			answer: function (button) {
				var row = view.ai.rows.filter(function (tip) {
					return tip.row === button.dataset.row;
				})[0];
				var use = button.dataset.use === "1";
				function send(note) {
					busy(button, true);
					return flush()
						.then(function () {
							return call(AI + "answer", { product: view.id, proposal: view.ai.proposal, row: row.row, use: use ? 1 : 0, note: note || "" });
						})
						.then(
							function (answer) {
								view.ai = answer.suggestions;
								took_product(answer.product);
								saved(use ? t("Saved") : "");
							},
							function (error) {
								busy(button, false);
								throw error;
							}
						);
				}
				if (use && row.needs_note) {
					return askWords(t("Where did you read it?"), t("For example: on the label, or in the manual on page 3"), t("Use"), send);
				}
				send().catch(said);
			},
			"local-suggest": function (button) {
				busy(button, true);
				stepLocal("suggest", button, null, t("The AI is writing")).then(function (words) {
					if (words.suggest_state === "writing") waitForWords(0);
				}, said);
			},
			"local-answer": function (button) {
				var use = button.dataset.use === "1";
				stepLocal("answer", button, { box: button.dataset.for, use: use ? 1 : 0 }, use ? t("Saved") : t("Left out")).catch(said);
			},
			"words-for": function () {
				Promise.all([flush(), view.local_saving]).then(function () {
					pickWords();
				}, said);
			},
			"local-send": function (button) {
				stepLocal("send", button, null, t("Sent for checking")).catch(said);
			},
			"local-approve": function (button) {
				stepLocal("approve", button, null, t("Approved")).catch(said);
			},
			"local-back": function (button) {
				if (view.local.own) return stepLocal("send_back", button, null, t("Taken back")).catch(said);
				askReason(function (reason) {
					return stepLocal("send_back", button, { reason: reason }, t("Sent back"));
				});
			},
			menu: function (button) {
				var list = button.nextElementSibling;
				list.hidden = !list.hidden;
				button.setAttribute("aria-expanded", String(!list.hidden));
			},
			give: function (button) {
				button.dataset.kind = "person";
				pick(button).then(function (choice) {
					if (!choice || !choice.value) return;
					call("give_to", { name: view.id, user: choice.value }).then(function (product) {
						took_product(product);
						frappe.show_alert({ message: esc(t("Given to {0}", [choice.label])), indicator: "green" });
					}, said);
				});
			},
			send: function (button) {
				busy(button, true);
				if (view.clashes.length) {
					busy(button, false);
					savedAll();
					return lookAtClashes();
				}
				flush()
					.then(function () {
						// Found while saving the last box: the person chooses first.
						if (view.clashes.length) throw new Error("clash");
						return call("send_for_check", { name: view.id });
					})
					.then(
						function (answer) {
							took_product(answer.product);
							el.scrollIntoView({ block: "start" });
							frappe.show_alert({ message: esc(t("Sent for checking")), indicator: "green" });
							tellProblems(answer.problems);
						},
						function () {
							busy(button, false);
						}
					);
			},
			pass: function (button) {
				busy(button, true);
				call("pass_product", { name: view.id }).then(
					function (answer) {
						var approved = answer.product.stage.key === "approved";
						var copies = answer.product.shop_copies;
						var ready = approved && copies && copies.approved && copies.ready === copies.approved;
						frappe.show_alert({ message: esc(ready ? t("Approved, and ready for the shops") : approved ? t("Approved") : t("Passed on for approval")), indicator: "green" });
						tellProblems(answer.problems);
						view.after = answer.next || null;
						took_product(answer.product);
						el.scrollIntoView({ block: "start" });
					},
					function () {
						busy(button, false);
					}
				);
			},
			"by-name": function (button) {
				var form = el.querySelector("#pim-by-name");
				view.by_name = form.hidden;
				form.hidden = !view.by_name;
				button.setAttribute("aria-expanded", String(view.by_name));
				if (view.by_name) focus("#pim-new-name");
			},
			back: function () {
				askReason(function (reason) {
					return call("send_back", { name: view.id, reason: reason }).then(function (answer) {
						frappe.show_alert({ message: esc(t("Sent back")), indicator: "green" });
						view.after = answer.next || null;
						took_product(answer.product);
						el.scrollIntoView({ block: "start" });
					});
				});
			},
			reopen: function () {
				frappe.confirm(t("Open this product for changes? It is checked and approved again afterwards."), function () {
					call("make_changes", { name: view.id }, { freeze: true }).then(function (product) {
						took_product(product);
						openPart("words", false);
					}, said);
				});
			},
			"stop-selling": function () {
				askWords(
					t("Stop selling this?"),
					t("Why?"),
					t("Stop selling this"),
					function (reason) {
						return switchSelling("stop_selling", reason, t("Stopped. The shops are being told."));
					},
					undefined,
					t("It comes off sale online. The shop till can still sell it. Its approval stays, so you can sell it again later.")
				);
			},
			"sell-again": function () {
				askWords(
					t("Sell it again?"),
					t("Why?"),
					t("Sell it again"),
					function (reason) {
						return switchSelling("sell_again", reason, t("Saved. The shops are being told."));
					},
					undefined,
					t("It is sold online where it was before. Look under Is it in the shop?: some shops need a person to put it back.")
				);
			},
			shops: function (button) {
				busy(button, true);
				call("make_ready_for_shops", { name: view.id }).then(
					function (answer) {
						took_product(answer.product);
						tellProblems(answer.problems);
					},
					function () {
						busy(button, false);
					}
				);
			},
		};

		function switchSelling(method, reason, message) {
			// A box that could not be saved does not hold a stop up.
			return flush()
				.catch(function () {})
				.then(function () {
					return call(SELLING + method, { name: view.id, reason: reason });
				})
				.then(function (product) {
					took_product(product);
					frappe.show_alert({ message: esc(message), indicator: "green" });
					askShops(view.id, [5000, 15000, 40000, 60000]);
				});
		}

		// The shops hear of it after the page has its answer, so the page asks a few times again.
		function askShops(id, waits) {
			if (!waits.length) return;
			scope.setTimeout(function () {
				if (view.name !== "product" || view.id !== id) return;
				call(SELLING + "shops_now", { name: id }).then(function (rows) {
					if (view.name !== "product" || view.id !== id) return;
					view.product.in_shops = rows || [];
					var part = el.querySelector('[data-key="in-shops"]');
					var html = inShopsHtml(view.product);
					if (part && html) part.outerHTML = html;
					askShops(id, waits.slice(1));
				});
			}, waits[0]);
		}

		function goBack() {
			if (Object.keys(view.waiting || {}).length) return;
			if ((view.clashes || []).length) return lookAtClashes();
			if (scope.history.length > 1 && view.name === "product" && /pim-home\/products/.test(String(frappe.route_history && (frappe.route_history.slice(-2)[0] || []).join("/")))) {
				return scope.history.back();
			}
			go();
		}

		function busy(button, on) {
			button.disabled = on;
			button.classList.toggle("busy", on);
		}

		function reload() {
			return call("product", { name: view.id }).then(took_product, said);
		}

		function tellFailed(rows) {
			tellProblems(
				rows.map(function (row) {
					return row.label + ": " + row.message;
				})
			);
		}

		function tellProblems(problems) {
			if (!problems || !problems.length) return;
			frappe.msgprint({
				title: t("Not everything went through"),
				message: "<ul>" + problems.map(function (problem) { return "<li>" + esc(problem) + "</li>"; }).join("") + "</ul>",
				indicator: "orange",
			});
		}

		function ask(from) {
			var mine = ++asked;
			call("products", { search: view.search, stage: view.stage, start: from }).then(function (answer) {
				if (mine === asked) {
					took(answer, !from);
				}
			}, said);
		}

		function measure(attribute) {
			var box = el.querySelector('[data-box="details.' + attribute + '"]');
			var unit = el.querySelector('[data-unit-of="' + attribute + '"]');
			var uom = unit.tagName === "SELECT" ? unit.value : unit.dataset.value;
			if (box.value.trim() && !uom) return frappe.show_alert({ message: esc(t("Now choose the unit.")), indicator: "blue" });
			change("details." + attribute, { value: box.value.trim(), uom: uom }).catch(said);
		}

		var forms = {
			search: function (form) {
				var text = form.elements.search.value.trim();
				if (view.name === "products") {
					view.search = text;
					return ask(0);
				}
				if (view.name === "items") {
					view.search = text;
					return askItems(0);
				}
				frappe.route_options = { pim_search: text };
				go("products");
			},
			add: function (form) {
				var name = form.elements.product_name.value.trim();
				if (!name) {
					complain(form, t("Write the product's name first."));
					return form.elements.product_name.focus();
				}
				if (!view.family) return complain(form, t("Choose what kind of product it is."));
				var button = form.querySelector('[type="submit"]');
				busy(button, true);
				call("add_product", { product_name: name, product_family: view.family }).then(
					function (made) {
						var files = view.files.map(function (row) {
							return row.file;
						});
						return addPictures(files, made.name, false, function (at, all) {
							button.textContent = t("Adding picture {0} of {1}…", [at, all]);
						}).then(function () {
							go("product", made.name);
						});
					},
					function () {
						busy(button, false);
					}
				);
			},
			make: function (form) {
				var name = form.elements.product_name.value.trim();
				if (!name) {
					complain(form, t("Write the product's name first."));
					return form.elements.product_name.focus();
				}
				if (!view.form.family) return complain(form, t("Choose what kind of product it is."));
				var button = form.querySelector('[type="submit"]');
				busy(button, true);
				var asked = {
					check_in: view.page.name,
					product_name: name,
					product_family: view.form.family,
					brand: view.form.brand,
					manufacturer_model: form.elements.manufacturer_model.value.trim(),
					erp_item: view.form.erp_item || "",
				};
				// The words of the voice note and the figures are saved first, so that they go to the product too.
				Promise.resolve(view.wording).then(saveFigures).then(function () {
					return call(CHECK_IN + "make_product", asked);
				}).then(
					function (made) {
						go("product", made.name);
						if (made.note) frappe.show_alert({ message: esc(made.note), indicator: "orange" }, 12);
					},
					function () {
						busy(button, false);
					}
				);
			},
			barcode: function (form) {
				keepBarcode(form.elements.barcode);
			},
			measures: function (form) {
				var mine = view;
				var button = form.querySelector('[type="submit"]');
				busy(button, true);
				view.figures = measuredIn(form);
				saveFigures().then(
					function (page) {
						if (view !== mine) return;
						mine.measured = true;
						tookPhotos(page);
						saved(t("Saved"));
						focus('[data-form="measures"] [type="submit"]');
					},
					function () {
						busy(button, false);
					}
				);
			},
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
				call("add_pack", { name: view.id, label: t("{0} of {1}", [unit, many]), quantity: many, pack_unit: unit }).then(function (answer) {
					view.packing = false;
					took_product(answer.product);
					askPacks();
					if (answer.failed.length) tellFailed(answer.failed);
				}, said);
			},
		};

		el.addEventListener("click", function (event) {
			var link = event.target.closest("[data-go]");
			if (link) {
				if (event.metaKey || event.ctrlKey || event.button) return;
				event.preventDefault();
				if (link.dataset.go === "home") return go();
				if (link.dataset.go === "product") {
					if (link.dataset.words) frappe.route_options = { pim_words: link.dataset.words };
					return go("product", link.dataset.name);
				}
				if (link.dataset.go === "photos" && link.dataset.name) return go("photos", link.dataset.name);
				if (link.dataset.stage) frappe.route_options = { pim_stage: link.dataset.stage };
				return go(link.dataset.go);
			}
			var button = event.target.closest("button[data-act]");
			if (button && acts[button.dataset.act]) {
				event.preventDefault();
				acts[button.dataset.act](button);
			}
			var menu = el.querySelector(".pim-menu-list:not([hidden])");
			if (menu && !event.target.closest(".pim-menu")) menu.hidden = true;
		});

		el.addEventListener("submit", function (event) {
			event.preventDefault();
			if (forms[event.target.dataset.form]) forms[event.target.dataset.form](event.target);
		});

		el.addEventListener("change", function (event) {
			var box = event.target;
			if (box.dataset.act === "tick") {
				if (box.checked) {
					view.chosen[box.dataset.code] =
						view.rows.filter(function (row) {
							return row.code === box.dataset.code;
						})[0].kind || {};
				} else delete view.chosen[box.dataset.code];
				var bring = el.querySelector('[data-act="bring"]');
				var ticked = Object.keys(view.chosen).length;
				bring.disabled = !ticked;
				bring.textContent = bringWords(ticked);
				// A kind the person chose stays. Only an empty box, or an earlier offer, follows the ticks.
				if (!view.family || view.family_offered) {
					var offer = kindOf(view.chosen);
					view.family = offer ? offer.value : "";
					view.family_label = offer ? offer.label : "";
					view.family_offered = !!offer;
					el.querySelector("[data-kind-box]").innerHTML = itemsKindHtml(view);
				}
				return;
			}
			if (box.dataset.act === "item-group") {
				view.group = box.value;
				view.chosen = {};
				var group = view.groups.filter(function (row) {
					return row.name === box.value;
				})[0];
				// The kind of product whose items ERPNext keeps in this group.
				view.family = (group && group.family) || "";
				view.family_label = (group && group.family_name) || "";
				view.family_offered = !!view.family;
				askItems(0);
				return;
			}
			if (box.dataset.act === "photo") {
				if (box.files && box.files[0]) sendPhoto(box.files[0], box.dataset.slot);
				return;
			}
			if (box.id === "pim-pack-barcode") return void keepBarcode(box);
			if (box.closest('[data-form="measures"]')) {
				view.figures = measuredIn(box.form);
				Object.assign(view.page.measures, view.figures);
				return;
			}
			if (box.dataset.act === "item-barcode") {
				view.barcodes = view.barcodes || {};
				view.barcodes[box.dataset.label] = box.value.trim();
				return;
			}
			if (box.dataset.act === "voice-file") {
				if (box.files && box.files[0]) sendVoice(box.files[0], view.page.voice.most_seconds);
				return;
			}
			if (box.dataset.act === "voice-words") {
				view.page.voice.words = box.value;
				view.wording = call(VOICE + "save_words", { check_in: view.page.name, words: box.value }).then(function () {
					saved(t("Saved"));
				}, said);
				return;
			}
			if (view.name === "photos" && (box.name === "product_name" || box.name === "manufacturer_model")) {
				view.form[box.name] = box.value.trim();
				call(CHECK_IN + "same", {
					product_name: view.form.product_name,
					manufacturer_model: view.form.manufacturer_model,
					barcode: (view.page.measures && view.page.measures.barcode) || view.page.read.barcode || "",
				}).then(function (rows) {
					if (view.name !== "photos" || JSON.stringify(rows) === JSON.stringify(view.page.same)) return;
					view.page.same = rows;
					// Drawing the page again would close a list somebody has just opened; choosing from it draws the page.
					if (el.querySelector("dialog[open]")) return;
					keepPlace(function () {
						draw(photosHtml(view));
					});
				}, said);
				return;
			}
			if (box.dataset.act === "files") {
				var files = [].slice.call(box.files || []);
				if (!files.length) return;
				if (view.name === "add") {
					view.files = view.files.concat(
						files.map(function (file) {
							return { file: file, preview: scope.URL.createObjectURL(file) };
						})
					);
					var name = el.querySelector("#pim-new-name").value;
					draw(addHtml(view));
					el.querySelector("#pim-new-name").value = name;
					return;
				}
				saved(t("Adding pictures…"));
				return void addPictures(files, view.id, hasMain(view.product), function (at, all) {
					saved(t("Adding picture {0} of {1}…", [at, all]));
				})
					.then(reload)
					.then(function () {
						saved(t("Saved"));
					});
			}
			if (box.dataset.act === "shop-mode") {
				var modes = {};
				modes[box.dataset.group] = box.value;
				keepFocus(box, chooseForShop(box.dataset.surface, modes));
			} else if (box.dataset.act === "shop-file") {
				keepFocus(box, chooseForShop(box.dataset.surface, { chosen: JSON.stringify(shopOrder(view.product.shops, box.dataset.surface, box.dataset.file, box.checked ? "on" : "off")) }));
			} else if (box.dataset.act === "share-file") {
				saved(t("Saving…"));
				keepFocus(
					box,
					call(SHOPS + "set_shared", { product_media: box.dataset.file, shared: box.checked ? 1 : 0 }).then(function (product) {
						took_product(product);
						saved(t("Saved"));
					}, redraw)
				);
			} else if (box.dataset.act === "sold-as") {
				view.sold_as = box.value;
			} else if (box.dataset.act === "place") {
				box.disabled = true;
				call("set_place", { name: view.id, surface: box.dataset.surface, on: box.checked ? 1 : 0 }).then(
					function (product) {
						took_product(product);
						saved(t("Saved"));
					},
					redraw
				);
			} else if (box.dataset.price) {
				savePrice(box);
			} else if (box.dataset.measure) {
				measure(box.dataset.box.split(".")[1]);
			} else if (box.dataset.unitOf) {
				measure(box.dataset.unitOf);
			} else if (box.dataset.local) {
				saveLocal(box.dataset.local, box.value);
			} else if (box.dataset.box) {
				change(box.dataset.box, box.value).catch(said);
			}
		});

		// The count under a box follows the typing.
		el.addEventListener("input", function (event) {
			var under = event.target.nextElementSibling;
			if (!under || !under.dataset || !under.dataset.most) return;
			var now = editors().counter(editors().count(event.target.value), 0, Number(under.dataset.most));
			under.textContent = now.text;
			under.className = "pim-length " + now.tone;
		});

		// After a change that draws the page again, the person is back at the box they changed.
		function keepFocus(box, work) {
			var act = box.dataset.act;
			var same = ["surface", "group", "file"];
			work.then(function () {
				var found = [].filter.call(el.querySelectorAll('[data-act="' + act + '"]'), function (at) {
					return same.every(function (key) {
						return at.dataset[key] === box.dataset[key];
					});
				})[0];
				if (found) found.focus({ preventScroll: true });
			});
		}

		// Draw again without taking the person out of the box they are in.
		function keepPlace(work) {
			var at = scope.document.activeElement;
			var id = el.contains(at) ? at.id : "";
			var typed = id ? at.value : "";
			work();
			var box = id ? el.querySelector("#" + id) : null;
			if (box) {
				box.value = typed;
				box.focus({ preventScroll: true });
			}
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

		el.addEventListener("keydown", function (event) {
			if (event.key === "Enter" && event.target.dataset.typed) {
				event.preventDefault();
				acts.typed({ dataset: { attribute: event.target.dataset.typed } });
			}
			if (event.key === "Escape") {
				var menu = el.querySelector(".pim-menu-list:not([hidden])");
				if (menu) {
					menu.hidden = true;
					menu.previousElementSibling.focus();
				}
			}
		});

		scope.addEventListener("beforeunload", function (event) {
			if (view.name === "product" && (view.saving || Object.keys(view.waiting).length || view.clashes.length)) event.preventDefault();
		});

		return { show: show };
	}

	return {
		start: start,
		esc: esc,
		readNumber: readNumber,
		boxValues: boxValues,
		clashesHtml: clashesHtml,
		takeBoxes: takeBoxes,
		refused: refused,
		combinations: combinations,
		shopOrder: shopOrder,
		goesWithOrder: goesWithOrder,
		newVersions: newVersions,
		missingDimensions: missingDimensions,
		parts: parts,
		firstNeeded: firstNeeded,
		homeHtml: homeHtml,
		productsHtml: productsHtml,
		addHtml: addHtml,
		partBody: partBody,
		productHtml: productHtml,
		googleHtml: googleHtml,
		googleListHtml: googleListHtml,
		nextHtml: nextHtml,
		detailHtml: detailHtml,
		localHtml: localHtml,
		itemsHtml: itemsHtml,
		packsHtml: packsHtml,
		drawingHtml: drawingHtml,
		whiteHtml: whiteHtml,
		voiceHtml: voiceHtml,
		pictureStrip: pictureStrip,
		pictureOrder: pictureOrder,
		photosHtml: photosHtml,
		wholeBarcode: wholeBarcode,
		addVersionsHtml: addVersionsHtml,
		versionsHtml: versionsHtml,
		alike: alike,
		kindOf: kindOf,
		plainLetters: plainLetters,
	};
});
