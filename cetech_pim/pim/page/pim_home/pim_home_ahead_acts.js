// The bar that names the next thing while it is out of sight: showing it, and its press.
// Included in pim_home.js, inside start(). What it says is in pim_home_ahead.js.

// It stands beside the page and not in it: the page is drawn anew after every answer.
var ahead = scope.document.createElement("div");
ahead.className = "pim-ahead";
el.after(ahead);
var aheadDue = 0;

function aheadMain() {
	if (view.name !== "product" || !view.product || !pathOn(view)) return null;
	return Array.from(el.querySelectorAll(".pim-btn.primary")).filter(function (one) {
		return one.offsetParent && !one.disabled;
	})[0];
}

// The bar of the desk covers the top of the page.
function aheadSide(box) {
	return aheadWhere(box.getBoundingClientRect(), { top: 48, bottom: scope.innerHeight });
}

// "Next: …" leads to a box to fill in. Whoever has that box in front of them is where it leads.
function aheadInSight(main) {
	if (main.dataset.act !== "path-need") return false;
	var box = pathEmptyBox(main.dataset.part);
	return Boolean(box && box.offsetParent && !aheadSide(box));
}

function aheadLook() {
	aheadDue = 0;
	var main = aheadMain();
	var where = main && !aheadInSight(main) ? aheadSide(main) : "";
	var html = where ? aheadHtml(main.innerText.trim(), main.dataset.act, where) : "";
	// Only one of the two is dark: the bar while it stands there, else the button itself.
	[].forEach.call(el.querySelectorAll(".pim-named-below"), function (one) {
		if (one !== main || !where) one.classList.remove("pim-named-below");
	});
	// Written once: every writing of a class wakes the observer below, and it would never rest.
	if (where && !main.classList.contains("pim-named-below")) main.classList.add("pim-named-below");
	if (ahead.said === html) return;
	ahead.said = html;
	ahead.innerHTML = html;
}

function aheadSoon() {
	if (!aheadDue) aheadDue = scope.requestAnimationFrame(aheadLook);
}

new scope.MutationObserver(aheadSoon).observe(el, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden", "open", "disabled"] });
scope.document.addEventListener("scroll", aheadSoon, { capture: true, passive: true });
scope.addEventListener("resize", aheadSoon);

ahead.addEventListener("click", function (event) {
	var button = event.target.closest("[data-ahead]");
	var main = button && aheadMain();
	if (!main) return;
	if (button.dataset.ahead === "press") return main.click();
	main.scrollIntoView({ block: "center", behavior: "smooth" });
	main.focus({ preventScroll: true });
});
