// What the buttons of the lists do.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

function took(answer, afresh) {
	view.rows = afresh ? answer.rows : view.rows.concat(answer.rows);
	view.more = answer.more;
	draw(productsHtml(view));
}

function ask(from) {
	var mine = ++asked;
	call("products", { search: view.search, stage: view.stage, start: from }).then(function (answer) {
		if (mine === asked) {
			took(answer, !from);
		}
	}, said);
}

Object.assign(acts, {
	stage: function (button) {
		view.stage = button.dataset.stage;
		ask(0);
	},
	more: function () {
		ask(view.rows.length);
	},
});

Object.assign(forms, {
	search: function (form) {
		var text = form.elements.search.value.trim();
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
