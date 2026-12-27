// One product on one page: its parts, category, details, places and what goes well with it.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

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
		// In steps a part leads on inside its own step only, also to one that stands higher on the page:
		// the stock item is done first when customers wait for it. The step itself leads on at its foot.
		if (product.path) {
			list = list.filter(function (part) {
				return pathStepOf(part.key) === pathStepOf(after);
			});
		}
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

// ---- What the AI suggests, beside the box it is for ---------------------------------------

function tipHtml(tip) {
	var html = '<div class="pim-tip"><span class="pim-tip-head">' + esc(tip.head) + "</span>";
	html += tip.html ? '<div class="pim-formatted">' + tip.html + "</div>" : "<p>" + esc(tip.value).replace(/\n/g, "<br>") + "</p>";
	if (tip.risk) html += '<p class="pim-help">' + esc(tip.may_use ? t("Check this one with care: {0}. You will be asked where you read it.", [tip.risk]) : t("A PIM Manager decides on this one: {0}.", [tip.risk])) + "</p>";
	if (tip.not_found) html += '<p class="pim-help pim-not-found">' + esc(t("Not found in the source: check it yourself.")) + "</p>";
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
		"</button>" +
		howHtml(ai.prompts, "write", view) +
		"</div>"
	);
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

// The boxes of the main text: what every shop shows that has no words of its own.
function mainWordsBoxes(view) {
	var p = view.product;
	return (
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

function partBody(view, key) {
	var p = view.product;
	if (key === "pictures") {
		var extra = p.documents.length
			? '<p class="pim-help">' + esc(count(p.documents.length, "document or video", "documents and videos")) + "</p>"
			: "";
		return pictureStrip(p) + (p.can_edit ? '<p class="pim-help">' + esc(t("The main picture is the first one customers see. Under Words, say in one sentence what a picture shows: people who cannot see it hear it, and Google reads it.")) + "</p>" : "") +
			(p.can_edit && (p.picture_versions || []).length ? '<p class="pim-help">' + esc(t("Under Version, say which one a picture shows, so that a shop shows it when a customer chooses that one.")) + "</p>" : "") + whiteHtml(p) + refineHtml(view) + extra;
	}
	// The two parts that exist only where the page is shown in steps (pim_home_path.js).
	if (key === "photos") return photosBody(view);
	if (key === "name") {
		return field(t("Name staff see"), input("pim-name", "product.product_name", p.product_name, "text", 'maxlength="140"'), {
			id: "pim-name",
			help: t("The name your colleagues find it by. The title customers see is written in Step 3."),
		});
	}
	if (key === "words" && view.local) return wordsForHtml(view) + localHtml(view);
	if (key === "words") {
		return (
			wordsForHtml(view) +
			// In steps, the name staff see is given in Step 2.
			(pathOn(view) ? "" : field(t("Name staff see"), input("pim-name", "product.product_name", p.product_name, "text", 'maxlength="140"'), { id: "pim-name" })) +
			mainWordsBoxes(view)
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
	if (key === "shops") {
		// In Step 4 the shop that was chosen in Step 3 comes first.
		var mine = pathOn(view) && view.step === "pictures" ? picturesShop(view) : null;
		return shopsHtml(p, mine ? mine.shop : "", (view.kept || {})["other-shops"]);
	}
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
	// One step at a time, unless PIM Settings has the old page switched on (D81).
	if (pathOn(view)) return stagedHtml(view);
	var p = view.product;
	var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-act="leave">' + esc(leaveWords(view)) + "</button>";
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
	html += askedCardHtml(p);
	html += batchesHtml(p);
	html += inShopsHtml(p);
	html += p.can_edit ? editHtml(view) : sourceTextHtml(view) + readHtml(view);
	html += generalHtml(view);
	return html + '</div><aside class="pim-next">' + nextHtml(view) + "</aside></div>";
}

function editHtml(view) {
	return aiBanner(view) + sourceTextHtml(view) + parts(view.product, view.prices, view.ai, view.packs)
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
