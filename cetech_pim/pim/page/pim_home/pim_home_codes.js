// General details are done, the company SKU of each company that sells a version, and whether the
// till can sell it (D73). Included in pim_home.js, which holds the names used here and says how the
// page is put together.

// ---- The versions the press would save ----------------------------------------------------

// What the person has put in under the versions and not saved yet. Empty while that form is not on
// the page, while a choice is still missing, and where no stock item has been chosen and the PIM
// makes none.
function pendingVersions(view) {
	var p = view.product;
	if (!p.can_add_items || (p.versions.length && !view.adding)) return [];
	if (missingDimensions(p.differs_by, view.chosen || {}).length) return [];
	var rows = versionRows(view);
	var chosen = rows.some(function (row) {
		return row.erp_item;
	});
	return p.makes_items || chosen ? rows : [];
}

// What has to be given before a new stock item can be made for them: the server asks for the same.
function versionsLack(view) {
	var p = view.product;
	var makes = versionRows(view).some(function (row) {
		return !row.erp_item;
	});
	if (!makes) return [];
	return [p.makes_items ? "" : "item", view.item_unit || p.item_unit ? "" : "unit", p.shop_needed ? "shop" : ""].filter(Boolean);
}

// ---- The company SKUs of a version --------------------------------------------------------

function companySkusHtml(p, version) {
	var rows = ((p.general || {}).company_skus || {})[version.sku] || [];
	if (!rows.length) return "";
	var codes = rows.map(function (row) {
		return t("{0} for {1}", [row.code, row.company]);
	});
	return '<span class="pim-muted pim-company-skus">' + esc(t("Company SKU: {0}", [codes.join(" · ")])) + "</span>";
}

// Who sells the product and under which codes, one company after the other: the owner of the goods
// first, as the server sorts them. Shown once there is a code, or somebody who can give one.
function sellersHtml(view) {
	var p = view.product;
	var general = p.general || {};
	var companies = [];
	var codes = {};
	p.versions.forEach(function (version) {
		((general.company_skus || {})[version.sku] || []).forEach(function (row) {
			if (!codes[row.company]) {
				companies.push(row.company);
				codes[row.company] = {};
			}
			// Its packs follow, each with the company's own code for it.
			codes[row.company][version.sku] = [row.code]
				.concat((row.packs || []).map(function (pack) {
					return t("{0}: {1}", [pack.label, pack.code]);
				}))
				.join(" · ");
		});
	});
	var add = general.can_add_company && p.versions.length > 0;
	if (!companies.length && !add) return "";
	var named = p.versions.length > 1;
	var html = "<h3>" + esc(t("Who sells it, and under which code")) + "</h3>";
	if (companies.length) {
		html +=
			'<ul class="pim-lines pim-sellers">' +
			companies
				.map(function (company) {
					var not = p.versions.filter(function (version) {
						return !codes[company][version.sku];
					});
					return (
						"<li><span><strong>" +
						esc(company) +
						"</strong>" +
						p.versions
							.map(function (version) {
								var code = codes[company][version.sku];
								if (!code) return "";
								return '<span class="pim-muted">' + esc(named ? t("{0}: {1}", [versionName(version), code]) : code) + "</span>";
							})
							.join("") +
						(not.length ? '<span class="pim-muted">' + esc(t("Does not sell: {0}", [not.map(versionName).join(", ")])) + "</span>" : "") +
						"</span></li>"
					);
				})
				.join("") +
			"</ul>";
	}
	if (view.seller_said) html += '<p class="pim-help" role="status">' + esc(view.seller_said) + "</p>";
	if (add) {
		return html + '<div class="pim-actions"><button type="button" class="pim-btn" data-act="add-company">' + esc(t("Add a company that sells this")) + "</button></div>";
	}
	return html + (general.can_press ? '<p class="pim-help">' + esc(t("A PIM Manager adds any other company that sells it.")) + "</p>" : "");
}

function versionName(version) {
	return version.label || version.item_name || version.item || version.code;
}

// ---- General details are done -------------------------------------------------------------

// Shown to whoever may press, and to everyone once somebody has.
function generalHtml(view) {
	var general = view.product.general;
	if (!general || (!general.done && !general.can_press)) return "";
	// A product that is no longer a draft may never have had the press: its sellers still show.
	var body = general.done ? generalDoneHtml(view) : generalToDoHtml(view) + (view.product.can_add_items ? "" : sellersHtml(view));
	// In stages the press is the way on at the foot of Stage 2, so this holds only what it asks or gave.
	var staged = pathOn(view);
	if (staged && !body) return "";
	return (
		'<section class="pim-part pim-read pim-general" data-key="general"><h2>' +
		esc(!staged ? t("General details") : general.done ? t("Its codes, and the shop counter") : t("Before you go on")) +
		"</h2>" +
		body +
		"</section>"
	);
}

function generalToDoHtml(view) {
	var p = view.product;
	var general = p.general;
	var staged = pathOn(view);
	var html = staged
		? ""
		: "<p>" +
			esc(t("Press the button when the name, the kind of product, the category, the details marked as needed and the stock item are in. Each version then has its codes, and the shop counter does not have to wait for the pictures and the words.")) +
			"</p>";
	if (general.owner_needed || (general.owner_open && view.owner_asked)) {
		html +=
			'<div class="pim-field pim-owner"><span class="pim-label" tabindex="-1">' +
			esc(t("Which business owns the goods?")) +
			"</span>" +
			(general.companies.length
				? '<div class="pim-chips">' +
					general.companies
						.map(function (name) {
							var now = !general.owner_needed && name === general.owner;
							return '<button type="button" class="pim-chip" data-act="owner" data-value="' + esc(name) + '" aria-pressed="' + (now ? "true" : "false") + '">' + esc(name) + "</button>";
						})
						.join("") +
					"</div>"
				: '<p class="pim-muted">' + esc(t("No company is set up in ERPNext yet. Ask whoever looks after ERPNext.")) + "</p>") +
			'<p class="pim-help">' +
			esc(t("It gets the first company SKU. A PIM Manager adds any other company that sells it.")) +
			"</p></div>";
	} else if (general.owner) {
		html += '<p class="pim-help">' + esc(t("The goods belong to {0}. It gets the first company SKU.", [general.owner]));
		// Until the press gives the codes a wrong answer is put right here.
		if (general.owner_open) html += ' <button type="button" class="pim-btn link" data-act="owner-ask">' + esc(t("Change")) + "</button>";
		html += "</p>";
	}
	html += stillNeededHtml(view) + batchAdviceHtml(p);
	var pending = pendingVersions(view);
	var making = pending.filter(function (row) {
		return !row.erp_item;
	}).length;
	if (pending.length && !p.differs_by.length) {
		html += '<p class="pim-help">' + esc(making ? t("The press also has the PIM make its stock item in ERPNext, as Save and continue does.") : t("The press also saves the stock item you have chosen.")) + "</p>";
	} else if (pending.length) {
		html +=
			'<p class="pim-help">' +
			esc(t("The press also saves the {0} you have put in.", [count(pending.length, "version", "versions")])) +
			(making ? " " + esc(t("The PIM makes {0} in ERPNext for them.", [count(making, "new stock item", "new stock items")])) : "") +
			"</p>";
	}
	// In stages the button stands at the foot of the stage (pim_home_path.js).
	if (staged) return html;
	return html + '<div class="pim-actions"><button class="pim-btn primary" data-act="details-done">' + esc(t("General details are done")) + "</button></div>";
}

// Goods that expire (D70): what is still to tick on the stock item, and who can. Only where a PIM
// Manager has switched it on, and only for whoever may press.
function batchAdvice(p) {
	return (p.general || {}).batches || [];
}

// It stands with what is still to do and is no part of it: the press never waits for it. The first
// line says why, as in the note at the top of the page; the others what to do, each with who can.
function batchAdviceHtml(p) {
	var rows = batchAdvice(p);
	if (!rows.length) return "";
	return (
		'<div class="pim-note" data-key="batch-advice"><strong>' +
		esc(rows[0].text) +
		"</strong>" +
		(p.general.done ? "" : "<p>" + esc(t("This is advice. It does not stop the press.")) + "</p>") +
		(rows.length > 1
			? '<ul class="pim-batch-advice">' +
				rows
					.slice(1)
					.map(function (row) {
						return "<li>" + esc(row.text) + (row.who ? ' <span class="pim-muted">' + esc(row.who) + "</span>" : "") + "</li>";
					})
					.join("") +
				"</ul>"
			: "") +
		"</div>"
	);
}

// What the server still asked for at the last press, each with the part it is filled in on.
function stillNeededHtml(view) {
	var rows = view.general_left || [];
	if (!rows.length) return "";
	var general = view.product.general;
	var titles = {};
	parts(view.product, null).forEach(function (part) {
		titles[part.key] = part.title;
	});
	return (
		'<div class="pim-note" role="alert"><strong>' +
		esc(t("Not done yet. When you pressed, this was still needed:")) +
		'</strong><ul class="pim-needs">' +
		rows
			.map(function (row) {
				if (row.part === "general") {
					return "<li>" + esc(general.owner_needed ? t("{0}, just above", [row.text]) : t("{0}, on the full form", [row.text])) + "</li>";
				}
				return (
					'<li><button class="pim-btn link" data-act="open" data-part="' +
					esc(row.part) +
					'">' +
					esc(row.text) +
					"</button>" +
					(titles[row.part] ? ' <span class="pim-muted">' + esc(t("under {0}", [titles[row.part]])) + "</span>" : "") +
					"</li>"
				);
			})
			.join("") +
		"</ul></div>"
	);
}

function generalDoneHtml(view) {
	var general = view.product.general;
	var html =
		'<p><span class="pim-pill pim-green">' +
		esc(t("Done")) +
		'</span> <span class="pim-muted">' +
		esc([general.done.by, general.done.on].filter(Boolean).join(", ")) +
		"</span></p>";
	if ((view.general_said || []).length) {
		html +=
			'<ul class="pim-said" role="status">' +
			view.general_said
				.map(function (line) {
					return "<li>" + esc(line) + "</li>";
				})
				.join("") +
			"</ul>";
	}
	if (general.can_press && general.without_code) {
		html +=
			'<div class="pim-note"><p>' +
			esc(general.without_code === 1 ? t("1 version has no company SKU yet.") : t("{0} versions have no company SKU yet.", [general.without_code])) +
			'</p><button class="pim-btn small" data-act="details-done">' +
			esc(t("Give the missing company SKUs")) +
			"</button></div>";
	}
	return html + stillNeededHtml(view) + batchAdviceHtml(view.product) + sellersHtml(view) + "<div data-till>" + tillHtml(view) + "</div>";
}

// ---- Can the till sell it? ----------------------------------------------------------------

function tillPill(yes) {
	return '<span class="pim-pill ' + (yes ? "pim-green" : "pim-orange") + '">' + esc(yes ? t("Yes") : t("Not yet")) + "</span>";
}

// Yes or no for each version, what is missing and who usually does it. Never a price or a count.
function tillHtml(view) {
	var till = view.till;
	if (!till) return "";
	var html = "<h3>" + esc(t("Can the till sell it?")) + "</h3>";
	if (till.none) {
		html += "<p>" + tillPill(false) + " " + esc(till.none.text) + '</p><p class="pim-help">' + esc(till.none.who) + "</p>";
	} else {
		html += '<ul class="pim-lines pim-till">';
		till.rows.forEach(function (row) {
			var at = row.tills
				.filter(function (one) {
					return one.can;
				})
				.map(function (one) {
					return one.till;
				})
				.filter(function (name, index, all) {
					return all.indexOf(name) === index;
				});
			html +=
				"<li><span><strong>" +
				esc(row.label) +
				'</strong><span class="pim-muted">' +
				esc([row.code, row.answer && at.length ? t("at {0}", [at.join(", ")]) : ""].filter(Boolean).join(" · ")) +
				"</span></span>" +
				tillPill(row.answer);
			if (row.missing.length) {
				html +=
					'<ul class="pim-till-missing">' +
					row.missing
						.map(function (line) {
							return "<li>" + esc(line.text) + ' <span class="pim-muted">' + esc(line.who) + "</span></li>";
						})
						.join("") +
					"</ul>";
			}
			html += "</li>";
		});
		html += "</ul>";
	}
	return (
		html +
		'<p class="pim-help">' +
		esc(t("Read from ERPNext. The PIM sets no price and books no stock by itself.")) +
		'</p><button class="pim-btn small" data-act="ask-till">' +
		esc(t("Look again")) +
		"</button>"
	);
}
