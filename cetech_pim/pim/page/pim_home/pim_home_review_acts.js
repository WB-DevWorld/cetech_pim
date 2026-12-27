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
			var html = pathOn(view) ? (view.step === "publish" ? publishShopsHtml(view) : "") : inShopsHtml(view.product);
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
				return call("send_for_check", { name: view.id, group: view.from_group || "", following: JSON.stringify(view.following || []) });
			})
			.then(
				function (answer) {
					// In steps the page itself says what happened and who has it now, and keeps saying it.
					view.did = "sent";
					// Nothing else open: the way back stands there already.
					view.after = answer.next || undefined;
					took_product(answer.product);
					pageTop();
					if (pathOn(view)) publishDrawn();
					else frappe.show_alert({ message: esc(t("Sent for checking")), indicator: "green" });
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
				if (!pathOn(view)) frappe.show_alert({ message: esc(ready ? t("Approved, and ready for the shops") : approved ? t("Approved") : t("Passed on for approval")), indicator: "green" });
				tellProblems(answer.problems);
				view.after = answer.next || null;
				view.did = ready ? "approved_ready" : approved ? "approved" : "passed";
				took_product(answer.product);
				pageTop();
				if (pathOn(view)) publishDrawn();
				if (approved) askShops(view.id, [5000, 15000, 40000, 60000]);
			},
			function () {
				busy(button, false);
			}
		);
	},
	back: function () {
		var own = Boolean(view.product.own_submission);
		askReason(function (reason, step) {
			return call("send_back", { name: view.id, reason: reason, step: step || "" }).then(function (answer) {
				if (!pathOn(view)) frappe.show_alert({ message: esc(t("Sent back")), indicator: "green" });
				view.after = own ? undefined : answer.next || null;
				view.did = own ? "taken_back" : "sent_back";
				took_product(answer.product);
				pageTop();
				if (pathOn(view)) publishDrawn();
			});
		}, {
			label: t("Which step is it about?"),
			help: t("The product then opens at that step for whoever puts it right."),
			options: reasonSteps(view),
		});
	},
	reopen: function () {
		frappe.confirm(t("Open this product for changes? It is checked and approved again afterwards."), function () {
			call("make_changes", { name: view.id }, { freeze: true }).then(function (product) {
				if (product.path && view.step) {
					// In steps the person stays where they are and chooses the step to change.
					view.did = "reopened";
					took_product(product);
					return publishDrawn();
				}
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
				view.did = "ready";
				took_product(answer.product);
				tellProblems(answer.problems);
				if (pathOn(view)) publishDrawn();
				askShops(view.id, [5000, 15000, 40000, 60000]);
			},
			function () {
				busy(button, false);
			}
		);
	},
});
