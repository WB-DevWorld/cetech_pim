// What the buttons do where customers asked for a product (D81 point 17): say that one the PIM has is
// the one they asked for, and go on with a new one. Included in start() of pim_home.js, which holds
// the names used here and says how the page is put together.

// `route` is where the server says the page goes on. The product is there in every case; only when
// the store app could not be told of it does the person have something to do about it.
function askedGoOn(answer) {
	if (!answer.told) {
		frappe.show_alert({ message: esc(t("The product is saved. The request could not be told. Open the request and choose the product there.")), indicator: "orange" }, 12);
	}
	go.apply(null, answer.route);
}

// The stock item customers waited for is there. The page goes on to the next part, away from the card
// that says so, so it is said once more where the person looks.
function askedHasItem(p) {
	if (!p.asked_for || askedNeedsItem(p)) return;
	frappe.show_alert({ message: "<strong>" + esc(p.asked_for.line) + "</strong><br>" + esc(p.asked_for.why), indicator: "green" }, 12);
}

function askedSame(product) {
	var mine = view;
	return call(ASKED + "same", { product: product, key: mine.asked.key }).then(function (answer) {
		if (view === mine) askedGoOn(answer);
	});
}

Object.assign(acts, {
	"asked-same": function (button) {
		busy(button, true);
		askedSame(button.dataset.product).catch(function () {
			busy(button, false);
		});
	},
});
