// Where a page stands on the whole way of a product, and the steps of one job (D81).
//
// Two things every guided page of the suite shows the same way, whichever app draws it:
//   pimJourney.strip(current)        the whole way, from a customer asking to support after the
//                                    sale, with the person's present job marked "you are here"
//   pimJourney.steps(rows, options)  the named steps of that job: done, here, to do, waiting, blocked,
//                                    each said in words as well as shown
// Both give HTML as text. Neither reads or saves anything. The store app uses them where the PIM is
// installed (`window.pimJourney`), so a buyer, an editor and a packer see one picture of the way.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	root.pimJourney = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	function t(text, values) {
		return root.__ ? root.__(text, values) : text.replace(/\{(\d+)\}/g, function (all, at) {
			return (values || [])[Number(at)];
		});
	}

	function esc(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	var TICK = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';

	// The whole way, in the order the work happens. A key is what a page passes as `current`.
	function stations() {
		return [
			{ key: "request", label: t("Request and buying") },
			{ key: "receiving", label: t("Receiving") },
			{ key: "product", label: t("Prepare product") },
			{ key: "selling", label: t("Selling") },
			{ key: "fulfilment", label: t("Fulfilment") },
			{ key: "support", label: t("Support") },
		];
	}

	function strip(current) {
		return (
			'<ol class="pim-way" aria-label="' +
			esc(t("The whole way, from a request to support after the sale")) +
			'">' +
			stations()
				.map(function (station) {
					return station.key === current
						? '<li class="here" aria-current="step"><strong>' + esc(station.label) + '</strong> <span class="pim-way-here">' + esc(t("you are here")) + "</span></li>"
						: "<li>" + esc(station.label) + "</li>";
				})
				.join("") +
			"</ol>"
		);
	}

	function stateWords(state) {
		return {
			done: t("Done"),
			here: t("You are here"),
			todo: t("To do"),
			open: t("Something is open"),
			waiting: t("Waiting"),
			blocked: t("Blocked"),
		}[state];
	}

	// rows: [{key, label, number (optional), state, shown (whether it is the one on the screen)}]
	// options: {label: what the steps are of, act: the data-act of a step's button; none makes them plain}
	function steps(rows, options) {
		var o = options || {};
		// With none of them on the screen, a phone names them all from the start.
		var one = rows.some(function (row) {
			return row.shown;
		});
		return (
			'<nav class="pim-path' +
			(one ? "" : " named") +
			'" aria-label="' +
			esc(o.label || t("The steps of this job")) +
			'"><ol style="--pim-path-steps:' +
			rows.length +
			'">' +
			rows
				.map(function (row) {
					var inside =
						'<span class="pim-path-dot" aria-hidden="true">' +
						(row.state === "done" ? TICK : esc(row.number || "")) +
						'</span><span class="pim-path-name">' +
						esc(row.label) +
						"<small>" +
						esc(row.note || stateWords(row.state) || "") +
						"</small></span>";
					return (
						'<li class="' +
						esc(row.state || "todo") +
						(row.shown ? " shown" : "") +
						'">' +
						(o.act
							? '<button type="button" data-act="' + esc(o.act) + '" data-step="' + esc(row.key) + '"' + (row.shown ? ' aria-current="step"' : "") + ">" + inside + "</button>"
							: '<span class="pim-path-plain"' + (row.shown ? ' aria-current="step"' : "") + ">" + inside + "</span>") +
						"</li>"
					);
				})
				.join("") +
			"</ol>" +
			// Only a phone shows this: there the marks stand in one row and only one step has its name.
			(one ? '<button type="button" class="pim-path-more" aria-expanded="false">' + esc(t("Show all steps by name")) + "</button>" : "") +
			"</nav>"
		);
	}

	function showNames(button) {
		var open = button.getAttribute("aria-expanded") !== "true";
		button.setAttribute("aria-expanded", String(open));
		button.textContent = open ? t("Show the steps in one row") : t("Show all steps by name");
		button.closest(".pim-path").classList.toggle("named", open);
	}

	if (root.document && root.document.addEventListener) {
		root.document.addEventListener("click", function (event) {
			var button = event.target.closest && event.target.closest(".pim-path-more");
			if (button) showNames(button);
		});
	}

	return { stations: stations, strip: strip, steps: steps, showNames: showNames, stateWords: stateWords };
});
