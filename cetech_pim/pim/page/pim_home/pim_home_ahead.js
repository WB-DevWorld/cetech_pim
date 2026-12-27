// The next thing to do, when it is further down the page than the screen shows (D81 point 21).
// Included in pim_home.js, which holds the names used here and says how the page is put together.
//
// A step has one dark button (pim_home_main.js), and it stands where the work is done: under the
// photos, or at the foot of the step. On a long step nobody saw it without looking for it. While it
// is out of sight a bar at the foot of the screen names it, and goes away once it is in sight. While
// only a strip of it shows beside the bar, the strip is light (`pim-named-below`), so two dark buttons
// are never on the screen together.

// What may be pressed from the bar itself: a press that only opens something or shows the next
// thing. Every other one saves, sends or approves what stands above it, so the bar leads there and
// the person presses it with that in front of them.
var AHEAD_OPENS = ["path-need", "path-go", "publish-open", "source-edit", "source-choose"];

// Where a button stands for somebody who looks at the screen: "down", "up", or "" while they see it.
// A strip of it at the edge of the screen is not seeing it: most of it has to show.
function aheadWhere(box, screen) {
	if (!box || !(box.bottom > box.top)) return "";
	var most = (box.bottom - box.top) * 0.75;
	return box.top + most > screen.bottom ? "down" : box.bottom - most < screen.top ? "up" : "";
}

function aheadHtml(label, act, where) {
	var opens = AHEAD_OPENS.indexOf(act) !== -1;
	return (
		'<button type="button" class="pim-btn primary big" data-ahead="' +
		(opens ? "press" : "show") +
		'">' +
		esc(opens ? label : where === "up" ? t("Next, further up: {0}", [label]) : t("Next, further down: {0}", [label])) +
		icon(opens ? "right" : where) +
		"</button>"
	);
}
