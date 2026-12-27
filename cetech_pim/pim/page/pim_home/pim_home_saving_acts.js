// Saving as the person goes, and what happens when two people change one box (D63).
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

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
	box.className = "pim-saved bad";
	box.innerHTML = esc(t("Not saved. Check your connection.")) + ' <button class="pim-btn small" data-act="resave">' + esc(t("Try again")) + "</button>";
}

// ---- Nothing typed is left behind ------------------------------------------------------

// What the server has not taken yet: boxes that wait or are on their way, and two versions of one box
// of which nobody has chosen one.
function unsaved(page) {
	return Boolean(page.saving || Object.keys(page.waiting || {}).length || (page.words_waiting || []).length || (page.clashes || []).length);
}

// Before the page goes anywhere, everything typed on it is with the server, a shop's words too. What
// did not arrive before is sent again.
function allSaved() {
	return Promise.all([flush(), sendLocal(view)]);
}

// It could not be: the page stays as it is, with everything on it, and says so.
function notMoved(error) {
	[].forEach.call(el.querySelectorAll("button.busy"), function (button) {
		busy(button, false);
	});
	if (refused(error) || view.name !== "product" || !unsaved(view)) return said(error);
	offerAgain();
	frappe.show_alert({ message: esc(t("Not saved yet, so this page stays open. Nothing you typed is lost. Check your connection, then press Try again.")), indicator: "orange" }, 10);
}

function giveUp(page) {
	page.waiting = {};
	page.seen = {};
	page.words_waiting = [];
	page.clashes = [];
}

// Asked before anything typed is lost, whichever way the person leaves. The dark button keeps it.
function askLeave(leave, stay) {
	var clash = view.clashes.length && !Object.keys(view.waiting).length && !view.words_waiting.length;
	var going = false;
	var dialog = new frappe.ui.Dialog({
		title: t("Not saved yet"),
		fields: [
			{
				fieldtype: "HTML",
				options:
					'<p class="pim-leave-ask">' +
					esc(
						clash
							? t("Someone else changed the same box, and nobody has chosen which one stays. If you leave now, theirs stays and yours is lost.")
							: t("The last thing you typed has not reached the server. If you leave now, it is lost.")
					) +
					"</p>",
			},
		],
		primary_action_label: clash ? t("Stay and choose") : t("Stay and try again"),
		primary_action: function () {
			dialog.hide();
		},
		secondary_action_label: t("Leave without it"),
		secondary_action: function () {
			going = true;
			dialog.hide();
			giveUp(view);
			leave();
		},
	});
	dialog.onhide = function () {
		if (going) return;
		if (stay) stay();
		if (clash) lookAtClashes();
		else allSaved().catch(notMoved);
	};
	dialog.show();
}

// Another page was asked for from the menu, a link or the browser's Back. True: it is dealt with here,
// and the page that was asked for opens once nothing would be lost.
function leavesUnsaved(route) {
	if (view.name !== "product" || !view.product) return false;
	(view.editors || []).forEach(function (editor) {
		editor.save();
	});
	if (!unsaved(view)) return false;
	var mine = view;
	function on() {
		if (view !== mine || !pathSame(route, frappe.get_route() || [])) return;
		if (!unsaved(mine)) return show(route);
		if (route[1] === "product" && route[2] === mine.id) return notMoved();
		askLeave(
			function () {
				show(route);
			},
			function () {
				if (pathOn(mine)) pathAddress();
				else go("product", mine.id);
			}
		);
	}
	allSaved().then(on, on);
	return true;
}

// The line is back: what waited goes by itself.
scope.addEventListener("online", function () {
	if (view.name === "product" && unsaved(view)) allSaved().catch(said);
});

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
	// The product's boxes and a shop's words go on their own: "Saved" is said when both are.
	if (view.saving || view.local_saving) return saved(t("Saving…"));
	if (Object.keys(view.waiting || {}).length || (view.words_waiting || []).length) return offerAgain();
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
	// In steps the panel beside the page is the step's own, and the to-do list says what is left.
	if (pathOn(view)) pathFresh();
	else if (next) next.innerHTML = nextHtml(view);
	// "1,5" was understood as 1.5: the box says so, unless the person is typing in it again.
	product.details.forEach(function (detail) {
		if (!sent || !sent.details || !(detail.attribute in sent.details)) return;
		if (["Integer", "Decimal", "Measurement"].indexOf(detail.kind) === -1 || detail.value === null) return;
		var box = el.querySelector('[data-box="details.' + detail.attribute + '"]');
		if (box && box !== scope.document.activeElement && readNumber(box.value).number === detail.value) box.value = detail.value;
	});
	// A new category may bring the category map's suggestion with it.
	var google = el.querySelector("[data-google-box]");
	if (google) google.innerHTML = pathOn(view) ? oneDark(googleHtml(product), mainButton(view)) : googleHtml(product);
	[].forEach.call(el.querySelectorAll(".pim-advice[data-advice]"), function (box) {
		if (!view.local || pathOn(view)) box.outerHTML = adviceHtml(product.text, box.dataset.advice);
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

Object.assign(acts, {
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
		allSaved().catch(said);
	},
});
