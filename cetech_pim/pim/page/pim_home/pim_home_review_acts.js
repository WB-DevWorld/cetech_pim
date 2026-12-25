// Sending, checking, approving, sending back, stopping and selling again.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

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

Object.assign(acts, {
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
});
