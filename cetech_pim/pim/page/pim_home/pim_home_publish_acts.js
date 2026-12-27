// What the buttons of Step 4's shop line and of "Review and publish" do (D81). Included in
// pim_home.js inside start(), with the open page's `view` and `el`. What they show is in
// pim_home_publish.js; sending, checking, approving and sending back are in pim_home_review_acts.js.

// Arriving at "Review and publish": the texts written for each shop are read, so that each can say
// how far it is. Their card is drawn, and the question of the step where nobody stands in it.
function publishEnter() {
	var mine = view;
	return askDestinations().then(function () {
		if (view !== mine || mine.step !== "publish") return;
		// The words of each shop may be the next thing to do: the question is drawn again with them,
		// unless somebody stands in it already.
		var ask = el.querySelector("#pim-publish-act");
		if (ask && !(ask.contains(ask.ownerDocument.activeElement) && /BUTTON|INPUT/.test(ask.ownerDocument.activeElement.tagName))) ask.outerHTML = publishActHtml(mine);
		var card = el.querySelector("#pim-publish-words");
		var html = publishWordsHtml(mine);
		if (card) card.outerHTML = html || "";
		else if (html) {
			var shops = el.querySelector("#pim-publish-shops");
			var stage = el.querySelector(".pim-stage");
			(shops || stage).insertAdjacentHTML("afterend", html);
		}
	});
}

// Open a step at the place where one thing is done: a part of the page, a card of Step 3, or the
// press at the end of Step 1 or Step 2.
function publishGo(step, part) {
	if (!part) return pathShow(step);
	if (["dest", "phrases", "copy", "delivery"].indexOf(part) !== -1) {
		pathShow("words");
		return shopFocus(el.querySelector("#pim-s3-" + part) ? part : "dest");
	}
	if (part === "general" || part === "source") {
		pathShow(step);
		var box = el.querySelector(part === "general" ? ".pim-general" : ".pim-source");
		if (box) box.scrollIntoView({ block: "center" });
		return null;
	}
	if (!view.product.can_edit) return pathShow(step);
	return openPart(part, true);
}

Object.assign(acts, {
	// From Step 4 back to the question "which shop?" of Step 3.
	"pictures-shop-other": function () {
		var mine = view;
		Promise.all([flush(), mine.local_saving]).then(function () {
			if (view !== mine) return;
			mine.dest = null;
			mine.local = null;
			mine.market = null;
			mine.market_open = false;
			pathShow("words");
		}, said);
	},
	"publish-open": function (button) {
		var to = button.dataset;
		flush().then(function () {
			publishGo(to.step, to.part);
		}, said);
	},
	// The words of one shop and market, opened in Step 3.
	"publish-words": function (button) {
		var to = button.dataset;
		var mine = view;
		busy(button, true);
		Promise.all([flush(), mine.local_saving]).then(function () {
			if (view !== mine) return null;
			mine.step = "words";
			mine.open = null;
			mine.did = null;
			mine.dest = { shop: to.shop, shopName: to.label };
			mine.market = null;
			return shopOpenMarket(to.place, to.locale);
		}, said);
	},
	"publish-words-send": function (button) {
		var to = button.dataset;
		var mine = view;
		busy(button, true);
		call(LOCAL + "send", { product: mine.id, locale: to.locale, place: to.place, shop: to.shop }).then(
			function () {
				if (view !== mine) return;
				frappe.show_alert({ message: esc(t("The words for {0} were sent for checking", [to.label])), indicator: "green" });
				mine.words_refused = null;
				button.blur();
				// The text on the page of Step 3, if it is this one, is read again when it is next opened.
				if (mine.local && mine.local.shop === to.shop && (mine.local.place || "") === (to.place || "") && mine.local.locale === to.locale) mine.local = null;
				publishEnter();
			},
			function () {
				// ERPNext's window said why. The next press opens the words instead of sending them again.
				if (view !== mine) return;
				mine.words_refused = publishWordsWhere({ shop: { value: to.shop, label: to.label }, text: { place: to.place, locale: to.locale } });
				button.blur();
				publishEnter();
			}
		);
	},
	// The store app's own "Try again" for one shop: asked first, then the page reads the product anew.
	"publish-retry": function (button) {
		var mine = view;
		var row = (mine.product.in_shops || []).filter(function (one) {
			return one.shop === button.dataset.shop;
		})[0];
		if (!row || !row.retry) return;
		function go() {
			busy(button, true);
			call(row.retry.method, row.retry.args || {}).then(
				function () {
					if (view !== mine) return null;
					// Kept on the page until the next press.
					mine.did = { again: t("It goes to {0} again with the next round. Nothing else is sent.", [button.dataset.label || row.title]) };
					mine.after = undefined;
					return reload().then(publishEnter);
				},
				function () {
					if (el.contains(button)) busy(button, false);
				}
			);
		}
		if (row.retry.confirm) frappe.confirm(esc(row.retry.confirm), go);
		else go();
	},
});

// What a person folded open stays open when the page is drawn again.
el.addEventListener(
	"toggle",
	function (event) {
		var box = event.target;
		if (!box.dataset || !box.dataset.keep || view.name !== "product") return;
		view.kept = view.kept || {};
		view.kept[box.dataset.keep] = box.open;
	},
	true
);

// After a press of "Review and publish" was confirmed: the page stands at the answer, with the
// focus on what it now says, and the address names the step.
function publishDrawn() {
	if (view.step !== "publish") {
		view.step = "publish";
		view.open = null;
		redraw();
	}
	pathAddress();
	var ask = el.querySelector(".pim-publish-did, .pim-publish-ask");
	if (ask) {
		ask.tabIndex = -1;
		ask.focus({ preventScroll: true });
	}
	publishEnter();
}
