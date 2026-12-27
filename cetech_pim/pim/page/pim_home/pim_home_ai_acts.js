// What the buttons of "How should it be done?" and of the source text do (D72).
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// What was chosen and typed beside one button: sent with the start of its run.
function howNow(key) {
	return wishes((view.how || {})[key]);
}

// A run that started has taken the words: the next one begins "As usual" again.
function howUsed(key) {
	if (view.how) delete view.how[key];
}

// Whatever draws the page again keeps what was chosen, what was typed, and what was open.
el.addEventListener("change", function (event) {
	var box = event.target;
	if (box.dataset.how) {
		view.how = view.how || {};
		var now = (view.how[box.dataset.how] = view.how[box.dataset.how] || {});
		now[box.dataset.howPart] = box.value;
		var note = box.dataset.howPart === "prompt" && box.parentElement.querySelector("[data-how-note]");
		if (note) note.textContent = howNote(howPrompts(box.dataset.how), box.value);
	} else if (box.dataset.act === "source-tick") {
		view.source_ticked = view.source_ticked || {};
		if (box.checked) view.source_ticked[box.dataset.evidence] = true;
		else delete view.source_ticked[box.dataset.evidence];
	}
});

el.addEventListener(
	"toggle",
	function (event) {
		var part = event.target;
		if (!part.dataset || !part.dataset.keepOpen) return;
		view.opened = view.opened || {};
		view.opened[part.dataset.keepOpen] = part.open;
	},
	true
);

function howPrompts(key) {
	if (key === "photos") return (view.page || {}).prompts;
	if (key === "source") return (view.source || {}).prompts;
	if (key.indexOf("refine") === 0) return ((view.product || {}).refine || {}).prompts;
	return (view.ai || {}).prompts;
}

// ---- What the pack and papers say ---------------------------------------------------------

function askSourceText() {
	var mine = view;
	call(SOURCE + "view", { product: mine.id }).then(function (page) {
		if (mine !== view || !page) return;
		tookSourceText(page, 0);
		// In steps the text has a place of its own on the page whether or not there is one yet.
		if (sourceShown(view) || pathOn(view)) drawWhenFree();
	}, said);
}

// While pictures and papers are being read the page asks now and then, as it does for suggestions.
function tookSourceText(page, times) {
	var mine = view;
	mine.source = page;
	if (page.reading.state !== "reading" || times >= ASK_TIMES) return;
	scope.setTimeout(function () {
		if (mine !== view) return;
		call(SOURCE + "view", { product: mine.id }).then(function (next) {
			if (mine !== view || !next) return;
			var changed = JSON.stringify(next) !== JSON.stringify(mine.source);
			tookSourceText(next, times + 1);
			if (changed) drawWhenFree();
		}, said);
	}, ASK_EVERY);
}

function drawSourceText(page) {
	view.opened = view.opened || {};
	view.opened.source = true;
	tookSourceText(page, 0);
	redraw();
	var head = el.querySelector(".pim-source > summary");
	if (head) head.focus({ preventScroll: true });
}

function stepSource(method, button, args, done) {
	var mine = view;
	busy(button, true);
	return call(SOURCE + method, Object.assign({ product: mine.id }, args || {})).then(
		function (page) {
			if (mine !== view) return page;
			drawSourceText(page);
			if (page.message) frappe.show_alert({ message: esc(page.message), indicator: "blue" });
			else if (done) saved(done);
			return page;
		},
		function (error) {
			busy(button, false);
			throw error;
		}
	);
}

// The text in a window of its own, with the editor of the descriptions. Nothing is kept until Save.
// ``typed``: what a person typed before, when they closed the window and went on typing after all.
function editSourceText(typed) {
	var mine = view;
	var s = mine.source;
	if (!editors()) return frappe.msgprint(t("The text box could not be opened. Reload the page and try again."));
	var editor;
	var dirty = Boolean(typed);
	var dialog = new frappe.ui.Dialog({
		title: t("What the pack and papers say"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "words" }],
		primary_action_label: t("Save"),
		primary_action: function () {
			dialog.disable_primary_action();
			call(SOURCE + "save", { product: mine.id, html: editor.get(), seen: s.seen }).then(
				function (page) {
					dirty = false;
					dialog.hide();
					if (mine !== view) return;
					drawSourceText(page);
					saved(t("Saved"));
				},
				function () {
					dialog.enable_primary_action();
				}
			);
		},
	});
	// Closed by the cross, by Escape or by a press beside the window: what was typed is not lost
	// before the person says so.
	dialog.onhide = function () {
		if (dirty && editor.size()) askTypedText(mine, editor.get());
	};
	// Once the window stands the box has the cursor: before that, showing it takes the cursor away.
	dialog.on_page_show = function () {
		editor.focus();
	};
	var box = dialog.fields_dict.words.$wrapper.get(0);
	var help = s.checked
		? t("This text is checked. If you change its words, it has to be checked again.")
		: s.name || s.notes
			? t("Correct what was read wrongly and take out what does not belong to this product. Then press Save.")
			: t("Type what is printed on the pack, the label and the papers: what it is, the brand, the size or contents, what it is made of, how it is used and any warning. Leave prices out. Then press Save, read it once more and press “I have checked this text”.");
	box.innerHTML = '<p class="pim-help">' + esc(help) + "</p><div></div>";
	dialog.show();
	editor = editors().mount(box.lastElementChild, {
		kind: "long",
		id: "pim-source-words",
		label: t("What the pack and papers say"),
		html: typed || s.html,
		most: s.most,
		onDirty: function () {
			dirty = true;
		},
	});
}

function askTypedText(mine, typed) {
	var leave = false;
	var dialog = new frappe.ui.Dialog({
		title: t("Not saved yet"),
		fields: [{ fieldtype: "HTML", options: '<p class="pim-leave-ask">' + esc(t("You closed the window before pressing Save. What you typed is still here.")) + "</p>" }],
		primary_action_label: t("Go on with the text"),
		primary_action: function () {
			dialog.hide();
		},
		secondary_action_label: t("Throw it away"),
		secondary_action: function () {
			leave = true;
			dialog.hide();
		},
	});
	dialog.onhide = function () {
		if (!leave && mine === view) editSourceText(typed);
	};
	dialog.show();
}

Object.assign(acts, {
	"source-together": function (button) {
		stepSource("put_together", button, null, t("Put together")).catch(said);
	},
	"source-again": function (button) {
		var again = function () {
			stepSource("put_together", button, { start_again: 1 }, t("Put together")).catch(said);
		};
		if (!view.source.theirs && !view.source.checked) return again();
		frappe.confirm(esc(t("This puts the text together again from what was read. What somebody corrected in it, and its check, are lost. Start again?")), again);
	},
	"source-edit": function () {
		editSourceText();
	},
	"source-check": function (button) {
		var mine = view;
		stepSource("check", button, { seen: view.source.seen }, t("Checked"))
			.then(function (page) {
				// In steps, checking the text is what finishes Step 1: the page goes on to Step 2.
				if (view !== mine || !pathOn(mine) || mine.step !== "source" || !page || !page.checked) return;
				mine.arrived = t("Text checked. It stays beside you from here on.");
				acts["path-next"]({ dataset: { step: "general" } });
			})
			.catch(said);
	},
	"source-choose": function (button) {
		view.source_choosing = true;
		view.source_ticked = {};
		stepSource("sources", button, null, "").catch(said);
	},
	"source-read": function (button) {
		var ticked = Object.keys(view.source_ticked || {});
		if (!ticked.length) return frappe.show_alert({ message: esc(t("Tick the pictures and papers to read.")), indicator: "orange" });
		var mine = view;
		busy(button, true);
		call(SOURCE + "read", Object.assign({ product: mine.id, evidence: JSON.stringify(ticked) }, howNow("source"))).then(
			function (page) {
				if (mine !== view) return;
				view.source_choosing = false;
				view.source_ticked = {};
				howUsed("source");
				drawSourceText(page);
				saved(t("The AI is reading"));
			},
			function () {
				busy(button, false);
			}
		);
	},
});
