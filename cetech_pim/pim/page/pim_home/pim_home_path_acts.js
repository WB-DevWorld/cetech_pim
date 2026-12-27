// What the buttons of the stages do (D81): go to a stage, go on to the next one, open what a line of
// the to-do list names, add a paper. Included in pim_home.js inside start(), with the open page's
// `view` and `el`. What each stage shows is in pim_home_path.js.

// Show a stage: its first part with something to do is open, and the page stands at its head.
// `did`: what a press just did, where the page that opens is the one that says it.
function pathShow(step, part, did) {
	// Otherwise it is said on the step where it was pressed, and not carried along.
	view.did = did || null;
	view.words_answered = null;
	view.step = step;
	view.open = part || pathFirstPart(view);
	pathAddress();
	pathDrawn();
}

// The step is drawn from its head, so that which product this is stays in sight.
function pathDrawn() {
	redraw();
	pageTop();
	var heading = el.querySelector(".pim-stage-title");
	if (heading) heading.focus({ preventScroll: true });
	var mine = view;
	if (view.step === "words") {
		shopEnter().then(function () {
			if (view === mine && view.step === "words") shopFocusBack();
		});
	}
	if (view.step === "publish") publishEnter();
}

// What a save changed in a step, drawn in place: the to-do list, the sentence under the way on, and
// the strip of steps. The boxes are left alone, so nobody loses what they are typing.
function pathFresh() {
	if (!pathOn(view)) return;
	var list = el.querySelector(".pim-stage .pim-todo");
	if (list) list.outerHTML = pathToDoHtml(view, view.step);
	var top = el.querySelector(".pim-path-top");
	if (top && !top.contains(scope.document.activeElement)) top.innerHTML = wayHtml() + pathStepsHtml(view);
	// The way on follows what is still open. A foot somebody is pressing is left until they are done.
	var foot = el.querySelector(".pim-stage-foot");
	if (foot && !foot.contains(scope.document.activeElement)) foot.outerHTML = oneDark(pathFootHtml(view), mainButton(view));
}

// ---- The address ------------------------------------------------------------------------------

// The step, and in Step 3 the shop, the language and the place, are in the address: a refresh, the
// browser's Back and a link that was kept all open what was on the page. An address only says what
// to show. What a person may do there is decided by the server, as everywhere.
var PATH_SLUGS = { source: "step-1", general: "step-2", words: "step-3", pictures: "step-4", publish: "review" };

function pathRoute() {
	var route = ["pim-home", "product", view.id, PATH_SLUGS[view.step]];
	// Step 4 names the shop alone: its pictures are the same in every market and language.
	if (view.step === "pictures") {
		var mine = picturesShop(view);
		return mine ? route.concat([mine.shop]) : route;
	}
	var at = view.step === "words" ? shopAt(view) : null;
	if (at && (at.shop || at.known)) {
		route.push(at.shop || "-");
		if (at.known) {
			route.push(at.locale);
			if (at.place) route.push(at.place);
		}
	}
	return route;
}

function pathSame(one, other) {
	return one.join("/").toLowerCase() === other.join("/").toLowerCase();
}

// Put what is on the page into the address. `replace`: the address the person came by named no
// step, so it is completed in place and the browser's Back does not stop at it.
function pathAddress(replace) {
	if (!pathOn(view)) return;
	var route = pathRoute();
	if (pathSame(route, frappe.get_route() || [])) return;
	view.settled = route.join("/").toLowerCase();
	if (replace) frappe.route_flags.replace_route = true;
	frappe.set_route.apply(frappe, route);
}

function pathRead(route) {
	var slug = route[3] || "";
	var step = Object.keys(PATH_SLUGS).filter(function (key) {
		return PATH_SLUGS[key] === slug;
	})[0];
	return {
		step: step || "",
		// An older link names a part of the page ("words", "pictures").
		part: step ? "" : slug,
		shop: route[4] && route[4] !== "-" ? route[4] : "",
		every: route[4] === "-",
		locale: route[5] || "",
		place: route[6] || "",
	};
}

// Bring the page to what an address asks for. Resolves when what it needs has been read.
function pathSettle(want) {
	var mine = view;
	mine.step = want.step || pathOpenAt(mine.product, want.part);
	mine.open = want.part && !want.step && mine.product.can_edit ? want.part : pathFirstPart(mine);
	mine.did = null;
	var at = shopAt(mine);
	if (mine.step === "pictures") {
		// The shop the address names, where it is one of this product's and not the one in view already.
		if (want.shop && !(at && at.shop === want.shop)) {
			var named = (mine.product.places || []).filter(function (place) {
				return place.surface === want.shop;
			})[0];
			if (named) {
				mine.local = null;
				mine.market = null;
				mine.dest = { shop: named.surface, shopName: named.label };
			}
		}
		return Promise.resolve();
	}
	if (mine.step !== "words") return Promise.resolve();
	if (!want.shop && !want.every) {
		// "Step 3" alone asks which shop. A link without any step keeps the words it was opened with.
		if (want.step) {
			mine.dest = null;
			mine.local = null;
			mine.market = null;
		}
		return Promise.resolve();
	}
	if (want.locale) {
		if (at && at.known && at.shop === want.shop && at.locale === want.locale && at.place === want.place) return Promise.resolve();
		return call(LOCAL + "text", { product: mine.id, locale: want.locale, place: want.place, shop: want.shop }).then(
			function (words) {
				mine.local = words;
				mine.dest = null;
				mine.market_open = false;
				mine.words_own = null;
			},
			function () {
				// The address names a shop or a market that is not in use: the step asks afresh.
				mine.local = null;
				mine.dest = null;
			}
		);
	}
	if (at && !at.known && at.shop === want.shop) return Promise.resolve();
	mine.local = null;
	mine.market = null;
	mine.dest = { shop: want.shop, shopName: want.shop };
	return call(LOCAL + "choices", { product: mine.id, shop: want.shop }).then(
		function (answer) {
			mine.market = answer;
			var row = answer.shops.filter(function (shop) {
				return shop.value === want.shop;
			})[0];
			if (row) mine.dest.shopName = row.label;
			// Where the shop's market can be known without asking, its words are opened at once.
			var first = shopFirstMarket(answer, want.shop);
			if (!first) return null;
			return call(LOCAL + "text", { product: mine.id, locale: first.locale, place: first.place || "", shop: want.shop }).then(
				function (words) {
					mine.local = words;
					mine.market_open = false;
					mine.words_own = null;
				},
				function () {}
			);
		},
		function () {
			mine.dest = null;
		}
	);
}

// Whether an address is for the product that is open, so that nothing is read again: the page's own
// change of address, or the browser's Back and Forward between the steps of one product.
function pathStays(route) {
	if (!(view.name === "product" && route[1] === "product" && view.id === route[2] && view.product && pathOn(view))) return false;
	var here = route.join("/").toLowerCase();
	var mine = view;
	if (mine.settled === here) {
		mine.settled = null;
		return true;
	}
	mine.settled = null;
	// The same address asked again: the person came back from another page, so it is read afresh.
	if (pathSame(route, pathRoute())) return false;
	allSaved()
		.then(function () {
			return pathSettle(pathRead(route));
		})
		.then(
			function () {
				if (view === mine) pathDrawn();
			},
			function (error) {
				// The page stays where it was, so its address does too.
				if (view === mine && unsaved(mine)) pathAddress();
				notMoved(error);
			}
		);
	return true;
}

function addPaper(input) {
	var file = input.files && input.files[0];
	var kind = el.querySelector("#pim-paper-kind");
	if (!file || !kind) return;
	var mine = view;
	saved(t("Adding the paper…"));
	upload(file, mine.id)
		.then(function (name) {
			return call(PICTURES + "add_product_document", { product_model: mine.id, file: name, media_role: kind.value });
		})
		.then(
			function () {
				if (view !== mine) return null;
				return reload().then(function () {
					saved(t("Saved"));
					askSourceText();
				});
			},
			function (error) {
				saved(t("Not added"), "bad");
				if (error && error.message === "upload") frappe.msgprint(t("The paper was not uploaded. Try again."));
			}
		);
}

// Go to where one thing of a step is done.
function pathTo(key) {
	if (key.indexOf("step:") === 0) return pathShow(key.slice(5));
	if (key === "back") return shopFocusBack(true) || shopFocus("copy");
	if (["dest", "phrases", "copy", "delivery", "check"].indexOf(key) !== -1) return shopFocus(el.querySelector("#pim-s3-" + key) ? key : "dest");
	if (key === "general" || key === "source") {
		var box = el.querySelector(key === "general" ? ".pim-general" : ".pim-source");
		if (!box) return pathShow(pathStepOf(key));
		box.scrollIntoView({ block: "start", behavior: "smooth" });
		if (box.tagName === "DETAILS") box.open = true;
		return null;
	}
	return openPart(key, true);
}

// The first box that has nothing in it yet gets the focus: that is where the person goes on. One that
// is marked as needed comes first. A list to choose from is only stood on, never opened for them.
function pathEmptyBox(key) {
	var body = el.querySelector('.pim-part[data-key="' + key + '"] .pim-part-body') || el.querySelector(key === "general" ? ".pim-general" : "#pim-s3-" + key);
	if (!body) return null;
	// A question answered by pressing one or more of a row of choices: the first one nobody answered.
	var asks = Array.from(body.querySelectorAll(".pim-chips")).filter(function (row) {
		return row.offsetParent && row.querySelector("[aria-pressed]") && !row.querySelector('[aria-pressed="true"]');
	})[0];
	if (asks) return asks.querySelector("[aria-pressed]");
	var empty = Array.from(body.querySelectorAll('button[data-act="pick"], input:not([type]), input[type="text"], input[type="number"], textarea, select, .ql-editor[contenteditable="true"]')).filter(function (one) {
		if (!one.offsetParent) return false;
		if (one.classList.contains("ql-editor")) return one.classList.contains("ql-blank");
		return !(one.dataset.act === "pick" ? one.dataset.value : one.value);
	});
	var needed = empty.filter(function (one) {
		var box = one.closest(".pim-field");
		return box && box.querySelector(".pim-need");
	});
	return needed[0] || empty[0] || null;
}

// On a phone the keyboard would cover the page, so nothing is focused there.
function pathEmpty(key) {
	var box = scope.innerWidth > 700 && pathEmptyBox(key);
	if (!box) return;
	box.scrollIntoView({ block: "center", behavior: "smooth" });
	box.focus({ preventScroll: true });
}

Object.assign(acts, {
	// A stage of the strip, or Back: only what is shown changes.
	"path-go": function (button) {
		var step = button.dataset.step;
		allSaved().then(function () {
			pathShow(step);
		}, notMoved);
	},
	// The way on. While the product is open, how far it has been taken is kept on its record.
	"path-next": function (button) {
		var step = button.dataset.step;
		var mine = view;
		if (button.tagName) busy(button, true);
		allSaved()
			.then(function () {
				if (!mine.product.can_edit) return null;
				return call(PATH + "go_on", { product: mine.id, step: step });
			})
			.then(
				function (answer) {
					if (view !== mine) return;
					if (answer && answer.at) mine.product.path.at = answer.at;
					pathShow(step);
				},
				function (error) {
					if (button.tagName && el.contains(button)) busy(button, false);
					notMoved(error);
				}
			);
	},
	// The next part of the same stage.
	"path-part": function (button) {
		var key = button.dataset.part;
		allSaved().then(function () {
			openPart(key, true);
		}, notMoved);
	},
	// The dark "Next: …" of the foot. A box that was being typed in is saved first, and that may have
	// been the thing asked for: the foot then says what is next, and nothing is pressed for anybody.
	"path-need": function (button) {
		var key = button.dataset.part;
		var mine = view;
		allSaved().then(function () {
			if (view !== mine) return;
			var need = mainNeeds(mine)[0];
			if (need && need.part === key) {
				pathTo(key);
				return pathEmpty(key);
			}
			button.blur();
			pathFresh();
			var on = el.querySelector(".pim-stage-on");
			if (on) on.focus({ preventScroll: true });
		}, notMoved);
	},
	// A line of the to-do list: the page goes to where that is done.
	"path-do": function (button) {
		var key = button.dataset.part;
		allSaved().then(function () {
			pathTo(key);
		}, notMoved);
	},
});

el.addEventListener("change", function (event) {
	if (event.target.dataset && event.target.dataset.act === "paper") addPaper(event.target);
});
