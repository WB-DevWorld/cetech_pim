// What the buttons of Step 3 do (D81): choose the shop, choose its market and language, open
// another destination, and ask the store app how the shop delivers. Included in pim_home.js inside
// start(), with the open page's `view` and `el`. What the step shows is in pim_home_shop.js.

// The shops and their texts, read again. Nothing is drawn here.
function askDestinations() {
	var mine = view;
	return call(PATH + "destinations", { product: mine.id }).then(
		function (data) {
			mine.shops = data;
			mine.shops_failed = false;
		},
		function () {
			mine.shops_failed = true;
		}
	);
}

// Arriving in Step 3: the list of shops is read, and delivery for the shop in view is asked.
// Where there is one shop only, it is the one being prepared.
function shopEnter() {
	var mine = view;
	return askDestinations().then(function () {
		if (view !== mine || mine.step !== "words") return null;
		var at = shopAt(mine);
		var only = mine.shops && mine.shops.shops.length === 1 ? mine.shops.shops[0] : null;
		if (!at && only && !only.not_here && shopMayWrite(mine)) return shopPick(only.value, only.label);
		// A shop came along from Step 4 or the address without its market: found here, or asked.
		if (at && !at.known && !mine.market) return shopPick(at.shop, at.shopName, null, true);
		// Only the question and its answers are drawn again: no box loses what is typed in it.
		var block = el.querySelector("#pim-s3-dest");
		if (block && !block.contains(scope.document.activeElement)) block.outerHTML = oneDark(shopChoiceHtml(mine), mainButton(mine));
		else if (!block) drawWhenFree();
		pathFresh();
		if (at && at.shop) askDelivery(at.shop, at.place);
		return null;
	});
}

// The market a shop's words begin in, where that can be known without asking: the one text it has,
// or the country and language a PIM Manager gave the shop. Else nothing, and the page asks.
function shopFirstMarket(answer, shop) {
	var written = answer.rows.filter(function (row) {
		return row.stage.key !== "none";
	});
	if (written.length === 1) return written[0];
	if (written.length > 1) return null;
	var mine = wordsRowsFor(answer, { shop: shop });
	var near = mine.rows.map(function (item) {
		return item.row;
	});
	if (near.length === 1) return near[0];
	if (!mine.narrowed) return null;
	var whole = near.filter(function (row) {
		return row.hint;
	});
	return whole.length === 1 ? whole[0] : null;
}

function shopFocus(part) {
	var card = el.querySelector("#pim-s3-" + part);
	if (!card) return;
	card.scrollIntoView({ block: "start", behavior: "smooth" });
	var box = card.querySelector("textarea, input:not([type=hidden]), .ql-editor");
	if (box && scope.innerWidth > 700) return box.focus({ preventScroll: true });
	var heading = card.querySelector("h3");
	if (heading) heading.focus({ preventScroll: true });
}

// Words that came back open where the reason points: at the box it is about, with the reason right
// above it, or at the reason itself where no box was named. False where there is nothing like that.
// `again`: a person asked for it, so it is opened also where the box was changed already.
function shopFocusBack(again) {
	var words = view.local;
	if (!wordsCameBack(words) || !words.back || (words.back.right && !again)) return false;
	var place = el.querySelector('[data-back-for="' + words.back.box + '"]');
	var note = place && place.querySelector(".pim-back");
	if (!note) return false;
	note.scrollIntoView({ block: "start" });
	note.id = "pim-back-note";
	var box = words.back.box && place.nextElementSibling ? place.nextElementSibling.querySelector('textarea, input:not([type=hidden]), .ql-editor[contenteditable="true"]') : null;
	// On a phone the keyboard would cover the reason before it is read.
	if (!box || scope.innerWidth <= 700) note.focus({ preventScroll: true });
	else {
		box.setAttribute("aria-describedby", note.id);
		box.focus({ preventScroll: true });
	}
	return true;
}

// One shop is chosen. A shop the product is prepared for the first time gets it on its list (a
// draft there, sent nowhere until the product is approved); then its market is found or asked.
// `quiet`: the shop was not chosen by a press just now, so nothing is put on any list.
function shopPick(shop, label, market, quiet) {
	var mine = view;
	return Promise.all([flush(), mine.local_saving])
		.then(function () {
			mine.dest = { shop: shop, shopName: label };
			mine.local = null;
			mine.market = null;
			mine.market_open = false;
			mine.market_all = false;
			mine.words_own = null;
			redraw();
			var row = shopRow(mine, shop);
			// A product without a stock item cannot be on a shop's list yet (the server would refuse
			// it with a message box): its words are written all the same, and the line of the shop
			// offers "Sell it at …" once it can be.
			if (quiet || !(row && !row.on && !row.texts.length && mine.product.can_edit && shopCanList(mine.product))) return null;
			return call("set_place", { name: mine.id, surface: shop, on: 1 }).then(
				function (product) {
					mine.product = product;
					row.on = true;
					row.added = true;
				},
				// The server said why in its own words. Its words can still be written.
				function () {}
			);
		})
		.then(function () {
			return call(LOCAL + "choices", { product: mine.id, shop: shop });
		})
		.then(
			function (answer) {
				if (view !== mine || !mine.dest || mine.dest.shop !== shop) return null;
				mine.market = answer;
				var first = market || shopFirstMarket(answer, shop);
				if (first) return shopOpenMarket(first.place, first.locale);
				pathAddress();
				redraw();
				shopFocus("dest");
				return null;
			},
			function (error) {
				if (view === mine) {
					mine.dest = null;
					redraw();
				}
				said(error);
			}
		);
}

// The text of one destination is opened: from here on the page is about it.
function shopOpenMarket(place, locale) {
	var mine = view;
	var shop = mine.dest ? mine.dest.shop : (shopAt(mine) || {}).shop || "";
	return call(LOCAL + "text", { product: mine.id, locale: locale, place: place || "", shop: shop }).then(function (words) {
		if (view !== mine) return;
		mine.local = words;
		mine.market_open = false;
		mine.words_own = null;
		pathAddress();
		redraw();
		askDelivery(words.shop, words.place);
		if (!shopFocusBack()) shopFocus(shopIsMain(mine) ? "copy" : "phrases");
	}, said);
}

// What the store app says about delivery at a shop, for the market being prepared: the place of
// the words in view, or none for every country the shop sells in. Asked again when the market
// changes. Only its card and the to-do list are drawn again, so nobody loses the box they are
// typing in.
function askDelivery(shop, place) {
	var mine = view;
	if (!shop) return;
	place = place || "";
	function same(delivery) {
		return delivery && delivery.shop === shop && (delivery.place || "") === place;
	}
	if (same(mine.delivery) && (mine.delivery.answer || mine.delivery.asking)) return;
	var asking = { shop: shop, place: place, asking: true };
	mine.delivery = asking;
	function took(delivery) {
		// An answer that comes after the person moved on to another shop or market is dropped.
		if (view !== mine || mine.delivery !== asking) return;
		mine.delivery = delivery;
		var card = el.querySelector("#pim-s3-delivery");
		if (card) card.outerHTML = shopDeliveryHtml(mine);
		pathFresh();
	}
	call(PATH + "delivery", { product: mine.id, surface: shop, place: place }).then(
		function (answer) {
			took({ shop: shop, place: place, answer: answer });
		},
		function () {
			took({ shop: shop, place: place, failed: true });
		}
	);
}

// After the words on the page changed to another destination by a window of the old page (a copy).
function shopArrived() {
	if (!pathOn(view) || view.step !== "words") return;
	view.dest = null;
	view.market_open = false;
	view.words_own = null;
	pathAddress();
	if (view.local) askDelivery(view.local.shop, view.local.place);
	askDestinations().then(drawWhenFree);
}

Object.assign(acts, {
	"shop-pick": function (button) {
		busy(button, true);
		shopPick(button.dataset.shop, button.dataset.label);
	},
	"shops-again": function () {
		view.shops_failed = false;
		redraw();
		shopEnter();
	},
	// Back to the question "which shop?". What was written for the shop in view is saved first.
	"shop-other": function () {
		var mine = view;
		Promise.all([flush(), mine.local_saving])
			.then(askDestinations)
			.then(function () {
				if (view !== mine) return;
				mine.dest = null;
				mine.local = null;
				mine.market = null;
				mine.market_open = false;
				pathAddress();
				redraw();
				var ask = el.querySelector(".pim-shop-ask");
				if (ask) ask.focus({ preventScroll: true });
			}, said);
	},
	"market-pick": function (button) {
		var row = view.market && view.market.rows[Number(button.dataset.index)];
		if (!row) return;
		busy(button, true);
		Promise.all([flush(), view.local_saving]).then(function () {
			if (!view.dest) {
				var at = shopAt(view);
				view.dest = { shop: at.shop, shopName: at.shopName };
			}
			return shopOpenMarket(row.place, row.locale);
		}, said);
	},
	"market-all": function () {
		view.market_all = true;
		redraw();
		var first = el.querySelector(".pim-market-rows button");
		if (first) first.focus({ preventScroll: true });
	},
	// The market of the shop in view is asked again; its words stay until another is chosen.
	"market-change": function () {
		var mine = view;
		var at = shopAt(mine);
		Promise.all([flush(), mine.local_saving])
			.then(function () {
				return call(LOCAL + "choices", { product: mine.id, shop: at.shop });
			})
			.then(function (answer) {
				if (view !== mine) return;
				mine.dest = { shop: at.shop, shopName: at.shopName };
				mine.market = answer;
				mine.market_all = true;
				mine.market_open = true;
				redraw();
				var ask = el.querySelector(".pim-shop-ask");
				if (ask) ask.focus({ preventScroll: true });
			}, said);
	},
	// Another destination of this product, from the list under the answers.
	"dest-go": function (button) {
		var to = button.dataset;
		var mine = view;
		Promise.all([flush(), mine.local_saving]).then(function () {
			mine.dest = { shop: to.shop, shopName: to.label };
			mine.market = null;
			return shopOpenMarket(to.place, to.locale);
		}, said);
	},
	// The product's main words, or words for this shop alone: which boxes the page shows.
	// The product's main words, opened by themselves.
	"shop-main": function (button) {
		var mine = view;
		busy(button, true);
		Promise.all([flush(), mine.local_saving]).then(function () {
			if (view !== mine) return null;
			mine.dest = null;
			mine.local = null;
			return shopOpenMarket("", mine.product.words.main_locale);
		}, said);
	},
	"words-own": function (button) {
		var mine = view;
		Promise.all([flush(), mine.local_saving]).then(function () {
			if (view !== mine) return;
			mine.words_own = button.dataset.own === "1";
			redraw();
			shopFocus("copy");
		}, said);
	},
	"shop-sell": function (button) {
		var mine = view;
		busy(button, true);
		call("set_place", { name: mine.id, surface: button.dataset.shop, on: 1 }).then(function (product) {
			if (view !== mine) return;
			mine.product = product;
			var row = shopRow(mine, button.dataset.shop);
			if (row) row.on = true;
			redraw();
		}, function () {
			if (el.contains(button)) busy(button, false);
		});
	},
});
