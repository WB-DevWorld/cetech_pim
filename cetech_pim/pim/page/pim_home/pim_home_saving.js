// What the boxes hold: numbers as people type them, and two people at one box (D63).
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// ---- Numbers, and two people at one box (D63) ----------------------------------------------

// A number as a person typed it: the same rules as services/number_reader.py, and held to the same
// table (tests/number_ways.json). `problem` says what to write instead.
function readNumber(value) {
	var typed = String(value === null || value === undefined ? "" : value).trim();
	var text = typed.replace(/[\s'\u2019]/g, " ").replace(/\u2212/g, "-");
	var sign = text.charAt(0) === "-" ? -1 : 1;
	if (/^[-+]/.test(text)) text = text.slice(1).trim();
	var bad = { number: null, problem: t("{0} is not a number. Write figures only, such as 4 or 2.5.", [typed]) };
	function grouped(part, mark) {
		return (mark === "," ? /^[0-9]{1,3}(,[0-9]{3})+$/ : /^[0-9]{1,3}(\.[0-9]{3})+$/).test(part);
	}
	if (/^[1-9][0-9]{0,2},[0-9]{3}$/.test(text)) {
		return {
			number: null,
			problem: t("{0} can be read in two ways, as {1} or as {2}. Write the one you mean, without a comma.", [
				typed,
				sign * Number(text.replace(",", "")),
				sign * Number(text.replace(",", ".")),
			]),
		};
	}
	var point = text.lastIndexOf(".");
	var comma = text.lastIndexOf(",");
	if (text.indexOf(" ") !== -1) {
		if (!/^[0-9]{1,3}( [0-9]{3})+([.,][0-9]+)?$/.test(text)) return bad;
		text = text.replace(/ /g, "").replace(",", ".");
	} else if (point >= 0 && comma >= 0) {
		var decimal = point > comma ? "." : ",";
		var group = decimal === "." ? "," : ".";
		var first = text.indexOf(decimal);
		if (!grouped(text.slice(0, first), group)) return bad;
		text = text.slice(0, first).split(group).join("") + "." + text.slice(first + 1);
	} else {
		var mark = comma >= 0 ? "," : ".";
		if (text.split(mark).length > 2) {
			if (!grouped(text, mark)) return bad;
			text = text.split(mark).join("");
		} else text = text.replace(",", ".");
	}
	if (!/^([0-9]+(\.[0-9]+)?|\.[0-9]+)$/.test(text)) return bad;
	var number = Number(text);
	if (number >= 1e12) return { number: null, problem: t("{0} is too large. Count the figures again.", [typed]) };
	return { number: number ? sign * number : 0, problem: "" };
}

// What each box of the product holds, as the server gave it. It goes back with a save, so that the
// server can tell whether somebody else has changed the box since.
function boxValues(p) {
	var details = {};
	(p.details || []).forEach(function (detail) {
		var empty = detail.value === null || detail.value === undefined;
		details[detail.attribute] = detail.kind === "Measurement" && !empty ? { value: detail.value, uom: detail.unit } : empty ? "" : detail.value;
	});
	return {
		product: {
			product_name: p.product_name,
			product_family: p.product_family,
			primary_category: p.primary_category,
			brand: p.brand,
			manufacturer_model: p.manufacturer_model,
			shop_cost_centre: "",
		},
		text: Object.assign({}, p.text),
		details: details,
	};
}

// What the next save takes: every box that waits, or one of them after a save of several was refused.
function takeBoxes(waiting, seen, apart) {
	var groups = ["product", "text", "details"];
	var count = groups.reduce(function (sum, group) {
		return sum + Object.keys(waiting[group] || {}).length;
	}, 0);
	if (!apart || count < 2) return { sending: waiting, seen: seen, waiting: {}, waiting_seen: {}, count: count };
	var group = groups.filter(function (one) {
		return Object.keys(waiting[one] || {}).length;
	})[0];
	var box = Object.keys(waiting[group])[0];
	var taken = { sending: {}, seen: {}, waiting: Object.assign({}, waiting), waiting_seen: Object.assign({}, seen), count: 1 };
	function move(from, to, rest) {
		if (!from[group] || !(box in from[group])) return;
		to[group] = {};
		to[group][box] = from[group][box];
		rest[group] = Object.assign({}, from[group]);
		delete rest[group][box];
		if (!Object.keys(rest[group]).length) delete rest[group];
	}
	move(waiting, taken.sending, taken.waiting);
	move(seen, taken.seen, taken.waiting_seen);
	if (box === "product_family" && waiting.lose_details) {
		taken.sending.lose_details = waiting.lose_details;
		delete taken.waiting.lose_details;
	}
	return taken;
}

// While the mouse is down on a button, nothing the server answers is drawn. Leaving a box saves it, and the
// answer can come before the person lets go: the page grew above the button, the button was no longer
// under the mouse, and the press did nothing. What waited runs right after the press.
function pressWaits(later) {
	var waiting = null;
	return {
		down: function () {
			waiting = waiting || [];
		},
		up: function () {
			if (!waiting) return;
			later(function () {
				var works = waiting || [];
				waiting = null;
				works.forEach(function (work) {
					work();
				});
			});
		},
		then: function (work) {
			if (waiting) waiting.push(work);
			else work();
		},
	};
}

// Refused by the server, with its reason, and not lost on the way. Frappe gives the answer itself
// for a refusal (417) and the request for the rest.
function refused(error) {
	return Boolean(error && (error.exc_type || error._server_messages || (error.status >= 400 && error.status < 500)));
}

function clashesHtml(clashes) {
	function words(text) {
		return text ? '<div class="pim-clash-words">' + esc(text) + "</div>" : '<p class="pim-muted">' + esc(t("Nothing: the box was emptied")) + "</p>";
	}
	return (clashes || [])
		.map(function (row) {
			var who = row.by
				? t("{0} changed this on {1}, after you opened the page. Your change is not saved yet. Which one should stay?", [row.by, row.when])
				: t("This was changed after you opened the page. Your change is not saved yet. Which one should stay?");
			return (
				'<div class="pim-note pim-clash" role="alert"><strong>' + esc(row.label) + "</strong><p>" + esc(who) + '</p><div class="pim-clash-two"><div><span class="pim-label">' +
				esc(row.by ? t("What {0} wrote", [row.by]) : t("What it says now")) +
				"</span>" + words(row.theirs) +
				'<button type="button" class="pim-btn" data-act="clash" data-keep="theirs" data-key="' + esc(row.key) + '">' + esc(t("Keep this one")) +
				'</button></div><div><span class="pim-label">' + esc(t("What you wrote")) + "</span>" + words(row.mine) +
				'<button type="button" class="pim-btn" data-act="clash" data-keep="mine" data-key="' + esc(row.key) + '">' + esc(t("Use mine")) + "</button></div></div></div>"
			);
		})
		.join("");
}

// Refused by Frappe itself, because the login lost its role while the page was open. Frappe hands
// over no reason, names a record type, and leaves the page when its message is closed: whatever
// was typed would go with it. Our own refusals come with their own words and are left alone.
function turnedAway(answer, frappe) {
	if (!answer || !answer._error_message || !frappe.msg_dialog) return answer;
	frappe.msg_dialog.custom_onhide = null;
	frappe.hide_msgprint(true);
	frappe.msgprint({
		title: t("Your login may not do this any more"),
		message: esc(t("Nothing was changed by it. What you typed stays on this page, so you can copy it. If this is still your work, ask a System Manager for the role you had.")),
		indicator: "orange",
	});
	return answer;
}
