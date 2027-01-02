// What the press General details are done, the company SKUs and the till panel do (D73).
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

function sells(general, version, company) {
	return ((general.company_skus || {})[version.sku] || []).some(function (row) {
		return row.company === company;
	});
}

function lookAtGeneral() {
	var section = el.querySelector(".pim-general");
	if (!section) return;
	section.scrollIntoView({ block: "start", behavior: "smooth" });
	var heading = section.querySelector("h2");
	heading.tabIndex = -1;
	heading.focus({ preventScroll: true });
}

// Read from ERPNext apart from the product, as the prices and the packed sizes are. Only its own
// box is drawn again, so nobody is taken out of what they are typing.
function askTill() {
	var mine = view;
	if (!(mine.product.general || {}).done) return null;
	return call(TILL + "read", { product: mine.id }).then(
		function (answer) {
			if (view !== mine) return;
			mine.till = answer;
			mine.till_failed = false;
			var box = el.querySelector("[data-till]");
			if (box) box.innerHTML = tillHtml(mine);
			var line = el.querySelector("[data-till-line]");
			if (line) line.innerHTML = pathTillLine(mine);
		},
		function () {
			// Not known is said as not known (pim_home_path.js), never as "cannot".
			if (view !== mine) return;
			mine.till_failed = true;
			var line = el.querySelector("[data-till-line]");
			if (line) line.innerHTML = pathTillLine(mine);
		}
	);
}

// A stock item in ERPNext is hard to take back, and this button is not beside the versions.
function sureOfNewItems(rows) {
	var making = rows.filter(function (row) {
		return !row.erp_item;
	}).length;
	var shop = view.product.shop_chosen;
	return new Promise(function (resolve, reject) {
		if (!making) return resolve();
		frappe.confirm(
			(shop ? "<p>" + esc(t("Sold by: {0}.", [shop.label])) + "</p>" : "") + esc(t("The PIM will make {0} in ERPNext for what you have put in. A stock item is hard to take back. Go on?", [count(making, "new stock item", "new stock items")])),
			resolve,
			reject
		);
	});
}

Object.assign(acts, {
	"details-done": function (button) {
		var mine = view;
		// One press at a time. The page may be drawn again while the first is on its way, which gives
		// a fresh button: a second press on it starts nothing more.
		if (mine.finishing) return;
		mine.finishing = true;
		// The product was read again while the press was on its way: it is said, never dropped in silence.
		var readAgain = function () {
			if (view !== mine && view.name === "product" && view.id === mine.id) saved(t("Not finished: the page was read again meanwhile. Press it once more."), "bad");
			return null;
		};
		// After the first press the versions have their own button again: this one only gives what is missing.
		var rows = mine.product.general.done ? [] : pendingVersions(mine);
		var sent = { name: mine.id, versions: JSON.stringify(rows), item_unit: mine.item_unit || mine.product.item_unit || "" };
		busy(button, true);
		flush()
			.then(function () {
				return call(DETAILS + "still_needed", sent);
			})
			.then(function (left) {
				if (view !== mine) return readAgain();
				if (left.length) {
					mine.finishing = false;
					mine.general_left = left;
					mine.general_said = null;
					redraw();
					saved(t("Not done yet"), "bad");
					lookAtGeneral();
					return null;
				}
				return sureOfNewItems(rows).then(function () {
					return call(DETAILS + "press", Object.assign({ sold_as: mine.sold_as }, sent), { freeze: true });
				});
			})
			.then(function (answer) {
				mine.finishing = false;
				if (answer && view !== mine) return readAgain();
				if (!answer || view !== mine) return;
				if (rows.length) {
					mine.chosen = {};
					mine.items = {};
					mine.barcodes = {};
					mine.adding = false;
				}
				mine.general_left = null;
				mine.general_said = answer.did;
				mine.till = null;
				took_product(answer.product);
				saved(t("Saved"));
				askPrices();
				askPacks();
				askTill();
				// In stages, the press is the way from Stage 2 into Stage 3.
				if (pathOn(mine) && mine.step === "general" && mine.product.general.done) pathShow("words");
				else lookAtGeneral();
			})
			.then(null, function () {
				// Refused by the server, or the question about new stock items was answered with No.
				// The server's own words are in a box already; the page says that nothing was finished.
				mine.finishing = false;
				if (view !== mine) return;
				var now = el.querySelector('.pim-stage-on[data-act="details-done"]');
				if (now) busy(now, false);
				if (el.contains(button)) busy(button, false);
				saved(t("Not finished"), "bad");
			});
	},
	// The question about the owner again, with the present answer marked.
	"owner-ask": function () {
		view.owner_asked = true;
		redraw();
		var label = el.querySelector(".pim-owner .pim-label");
		if (label) label.focus({ preventScroll: true });
	},
	owner: function (button) {
		var mine = view;
		busy(button, true);
		change("product.owning_business", button.dataset.value).then(
			function () {
				if (view !== mine) return;
				mine.general_left = null;
				mine.owner_asked = false;
				redraw();
				lookAtGeneral();
			},
			function () {
				if (view === mine) redraw();
			}
		);
	},
	"add-company": function () {
		var mine = view;
		var general = mine.product.general;
		var versions = mine.product.versions;
		// The companies that do not sell every version yet.
		var free = general.companies.filter(function (name) {
			return versions.some(function (version) {
				return !sells(general, version, name);
			});
		});
		if (!free.length) {
			return frappe.msgprint({
				title: t("Add a company that sells this"),
				message: esc(
					general.companies_limited
						? t("Every company that your login may choose sells this product already. For another company, ask a System Manager.")
						: t("Every company has a company SKU for this product already.")
				),
			});
		}
		var fields = [
			{
				fieldtype: "Select",
				fieldname: "company",
				label: t("Company"),
				options: [""].concat(free),
				reqd: 1,
				description: esc(
					t("It gets company SKUs of its own. The stock item and its code stay as they are.") +
						(general.companies_limited ? " " + t("Your login may choose only these companies. For another one, ask a System Manager.") : "")
				),
			},
		];
		if (versions.length > 1) {
			fields.push({
				fieldtype: "MultiCheck",
				fieldname: "versions",
				label: t("What it sells"),
				columns: 1,
				options: versions.map(function (version) {
					return { label: esc(versionName(version)), value: version.sku, checked: 1 };
				}),
			});
		}
		var dialog = new frappe.ui.Dialog({
			title: t("Add a company that sells this"),
			fields: fields,
			primary_action_label: t("Add"),
			primary_action: function (values) {
				var chosen = versions.length > 1 ? values.versions || [] : [versions[0].sku];
				if (!chosen.length) return frappe.show_alert({ message: esc(t("Tick what the company sells.")), indicator: "orange" });
				dialog.disable_primary_action();
				call(COMPANY_SKUS + "add_company", { product: mine.id, sku: JSON.stringify(chosen), company: values.company }).then(
					function (answer) {
						dialog.hide();
						if (view !== mine) return;
						mine.seller_said = t("{0} sells it now. The till says below what it still needs there. Choose its shop in Step 3.", [values.company]);
						took_product(answer.product);
						saved(t("Saved"));
						askTill();
					},
					function () {
						dialog.enable_primary_action();
					}
				);
			},
		});
		dialog.show();
	},
	"ask-till": function (button) {
		var asked = askTill();
		if (!asked) return;
		busy(button, true);
		asked.then(function () {
			saved(t("Read again"));
			var again = el.querySelector('[data-act="ask-till"]');
			if (again) again.focus({ preventScroll: true });
		});
	},
});
