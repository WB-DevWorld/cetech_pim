// What the buttons of the pictures refined by AI do (D78).
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// A picture takes the AI longer than words do, so the page asks less often and for longer.
var REFINE_ASK_EVERY = 2 * ASK_EVERY;
var REFINE_ASK_TIMES = 2 * ASK_TIMES;

// While pictures are being refined the page asks now and then, as it does for the pack and papers.
function tookRefine(refine, times) {
	var mine = view;
	if (!mine.product) return;
	mine.product.refine = refine || undefined;
	if (!times) mine.refine_turn = (mine.refine_turn || 0) + 1;
	var turn = mine.refine_turn;
	if (!refine || !refine.working || times >= REFINE_ASK_TIMES) return;
	scope.setTimeout(function () {
		if (mine !== view || turn !== mine.refine_turn) return;
		call(REFINE + "state", { product: mine.id }).then(function (next) {
			if (mine !== view || turn !== mine.refine_turn) return;
			// Nothing comes back once it is switched off: the part then goes from the page.
			var changed = JSON.stringify(next || null) !== JSON.stringify(mine.product.refine || null);
			tookRefine(next, times + 1);
			if (changed) drawWhenFree();
		}, said);
	}, REFINE_ASK_EVERY);
}

// The page was opened, or the server gave the whole product back: go on asking if the AI is at work.
function askRefine() {
	if (view.product && view.product.refine) tookRefine(view.product.refine, 0);
}

function drawRefine(refine) {
	tookRefine(refine, 0);
	redraw();
}

// Whatever draws the page again keeps what was ticked.
el.addEventListener("change", function (event) {
	var box = event.target;
	if (box.dataset.act !== "refine-tick") return;
	view.refine_ticked = view.refine_ticked || {};
	if (box.checked) view.refine_ticked[box.dataset.picture] = true;
	else delete view.refine_ticked[box.dataset.picture];
});

Object.assign(acts, {
	"refine-choose": function () {
		view.refine_choosing = true;
		view.refine_ticked = {};
		redraw();
		focus(".pim-refine-start input:not([disabled])");
	},
	"refine-close": function () {
		view.refine_choosing = false;
		view.refine_ticked = {};
		redraw();
		focus('[data-act="refine-choose"]');
	},
	"refine-start": function (button) {
		var ticked = refineTicked(view);
		if (!ticked.length) return complain(button, t("Tick the pictures to refine."));
		if (ticked.length > view.product.refine.most) return complain(button, t("Tick at most {0} pictures at a time.", [view.product.refine.most]));
		var mine = view;
		busy(button, true);
		call(REFINE + "start", Object.assign({ product: mine.id, pictures: JSON.stringify(ticked) }, howNow("refine"))).then(
			function (refine) {
				if (mine !== view) return;
				view.refine_choosing = false;
				view.refine_ticked = {};
				howUsed("refine");
				drawRefine(refine);
				saved(t("The AI is refining"));
			},
			function () {
				busy(button, false);
			}
		);
	},
	"refine-decide": function (button) {
		var mine = view;
		busy(button, true);
		call(REFINE + "decide", { copy: button.dataset.copy, decision: button.dataset.decision, shops: button.dataset.shops || "" }).then(
			function (product) {
				if (mine !== view) return;
				view.product = product;
				drawRefine(product.refine);
				if (button.dataset.decision !== "keep") return saved(t("Not kept"));
				saved(t("Kept"));
				frappe.show_alert({
					message: esc(
						button.dataset.shops === "chosen"
							? t("It is now a picture of the product, kept for the shops that choose it. Choose them under Pictures in each shop. The photo stays as it was.")
							: t("It is now a picture of the product, after its photo, and every shop that shows the shared pictures shows it. The photo stays as it was. To show the new one first, press Make main on it.")
					),
					indicator: "green",
				});
				focus('.pim-part[data-key="pictures"] .pim-part-head');
			},
			function () {
				busy(button, false);
			}
		);
	},
	"refine-again-open": function (button) {
		view.refine_again = button.dataset.copy;
		view.opened = view.opened || {};
		view.opened["how-refine-again"] = true;
		redraw();
		focus(".pim-refine-again select, .pim-refine-again textarea");
	},
	"refine-again-close": function () {
		var copy = view.refine_again;
		view.refine_again = "";
		howUsed("refine-again");
		redraw();
		var again = [].filter.call(el.querySelectorAll('[data-act="refine-again-open"]'), function (at) {
			return at.dataset.copy === copy;
		})[0];
		if (again) again.focus({ preventScroll: true });
	},
	"refine-again": function (button) {
		var mine = view;
		busy(button, true);
		call(REFINE + "again", Object.assign({ copy: button.dataset.copy }, howNow("refine-again"))).then(
			function (refine) {
				if (mine !== view) return;
				view.refine_again = "";
				howUsed("refine-again");
				drawRefine(refine);
				saved(t("The AI is refining"));
			},
			function () {
				busy(button, false);
			}
		);
	},
});
