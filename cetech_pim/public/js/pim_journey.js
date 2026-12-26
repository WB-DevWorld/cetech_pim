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
		return (
			'<nav class="pim-path" aria-label="' +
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
			"</ol></nav>"
		);
	}

	return { stations: stations, strip: strip, steps: steps, stateWords: stateWords };
});
