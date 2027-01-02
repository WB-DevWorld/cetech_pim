// What the buttons of the lists do.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

function took(answer, afresh) {
	view.rows = afresh ? answer.rows : view.rows.concat(answer.rows);
	view.more = answer.more;
	draw(productsHtml(view));
}

// One group of My Work with all its rows.
function tookGroup(group) {
	view.data = group;
	draw(waitingHtml(group));
}

// Coming back from a product: as many rows as were shown before, then the product's own row.
function showAsFarAs(shown, id) {
	if (!view.more || view.rows.length >= shown) return backAtRow(id);
	var mine = ++asked;
	call("products", { search: view.search, stage: view.stage, start: view.rows.length }).then(function (answer) {
		if (mine !== asked || view.name !== "products") return;
		took(answer, false);
		if (answer.rows.length) showAsFarAs(shown, id);
		else backAtRow(id);
	}, said);
}

function ask(from) {
	var mine = ++asked;
	call("products", { search: view.search, stage: view.stage, start: from }).then(function (answer) {
		if (mine === asked) {
			took(answer, !from);
		}
	}, said);
}

// The lists answer while a person types: Enter is not needed, and still works. Only the rows are
// drawn again, so the box keeps the focus and what is being typed. On My Work what is found stands
// under the box, and My Work stays.
function searchTyped(text) {
	var mine = ++asked;
	var here = view;
	view.search = text;
	if (view.name === "home" && !text) {
		var gone = el.querySelector(".pim-found");
		if (gone) gone.remove();
		return Promise.resolve();
	}
	if (view.name === "items") {
		return call(ITEMS + "waiting", { search: text, item_group: view.group, start: 0 }).then(function (answer) {
			if (mine !== asked || view !== here) return;
			keepItems(answer, true);
			var items = el.querySelector(".pim-item-rows");
			if (items) items.outerHTML = itemRowsHtml(view);
		}, said);
	}
	return call("products", { search: text, stage: view.stage || "" }).then(function (answer) {
		if (mine !== asked || view !== here) return;
		if (view.name === "products") {
			view.rows = answer.rows;
			view.more = answer.more;
			var rows = el.querySelector(".pim-list-rows");
			if (rows) rows.outerHTML = listRowsHtml(view);
			return;
		}
		var found = el.querySelector(".pim-found");
		if (found) found.outerHTML = foundHtml(text, answer);
		else el.querySelector(".pim-search").insertAdjacentHTML("afterend", foundHtml(text, answer));
	}, said);
}

var typed = null;
var ANSWER_WHILE_TYPING = ["home", "products", "items"];
el.addEventListener("input", function (event) {
	var box = event.target;
	if (!box.closest || !box.closest(".pim-search")) return;
	if (ANSWER_WHILE_TYPING.indexOf(view.name) < 0) return;
	scope.clearTimeout(typed);
	typed = scope.setTimeout(function () {
		if (ANSWER_WHILE_TYPING.indexOf(view.name) >= 0 && el.contains(box)) searchTyped(box.value.trim());
	}, 300);
});

Object.assign(acts, {
	stage: function (button) {
		view.stage = button.dataset.stage;
		ask(0);
	},
	// The browser's kept copy of this page is dropped, so that the reload reads the new one
	// (see the top of pim_home.js).
	"reload-page": function () {
		try {
			scope.localStorage.removeItem("_page:pim-home");
		} catch (error) {
			// Nothing kept: the reload is enough.
		}
		scope.location.reload();
	},
	// From what My Work found to the whole list of it.
	"found-all": function () {
		frappe.route_options = { pim_search: view.search || "" };
		go("products");
	},
	more: function () {
		ask(view.rows.length);
	},
	// The whole group is read again and not only what follows: what somebody did meanwhile has gone
	// from the front, and rows further on would be passed over.
	"more-waiting": function () {
		var mine = ++asked;
		call("group", { key: view.group, most: view.data.rows.length + view.data.step }).then(function (group) {
			if (mine === asked) tookGroup(group);
		}, said);
	},
});

Object.assign(forms, {
	search: function (form) {
		var text = form.elements.search.value.trim();
		scope.clearTimeout(typed);
		if (view.name === "products") {
			view.search = text;
			return ask(0);
		}
		if (view.name === "items") {
			view.search = text;
			return askItems(0);
		}
		frappe.route_options = { pim_search: text };
		go("products");
	},
});
