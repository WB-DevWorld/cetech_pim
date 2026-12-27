// The same help on every page of the PIM and of the apps beside it (Frank, 23 Dec 2026).
//
// An app names its record types and reports here, in words staff use, and each of their pages gets:
//   a list:   its title, one sentence on what it is for, and staff words when it is empty;
//   a form:   long help cut to its first sentence, with More; and, where the screen is too narrow for
//             Frappe to show the form's own buttons, those buttons at the top and not behind "...";
//   a report: its title and its sentence.
//
//   pimEveryPage.describe("PIM Sales Surface", {
//       title: "Places We Sell",          over the list and in the browser tab
//       about: "Each shop, till ...",     one sentence under the title
//       empty: "No place yet",            in place of "No PIM Sales Surface created"
//       none: "No place found",           the same when a filter hides them all (else `empty`)
//       add: "Add a place",               on the Add button of the empty list and over it
//       keep: ["send_prices"],            fields whose help is always shown whole: money, warnings
//       first: ["Send now"],              buttons to show first on a phone, by their label
//   });
//
// A page of an app ("pim-home") is described with `who` (whose work it is, "whoever prepares products")
// and, for a first page, `home` (its name on a button). A login that may not open it then reads that,
// with the way to a first page of its own, in place of Frappe's refusal over an empty screen.
//
// A page nobody described is left exactly as Frappe draws it. Only words and places change: every
// button shown here presses Frappe's own button.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimEveryPage = api;
	if (root.jQuery && root.document) {
		root.jQuery(root.document).on("page-change", api.onPage).on("form-refresh", function (event, frm) {
			api.dressForm(frm);
		});
		if (root.frappe && root.frappe.views && root.frappe.views.pageview) api.explainRefusals(root.frappe.views.pageview);
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var pages = {};
	var LONG_HELP = 110;
	var SHORT_SENTENCE = 40;
	var MOST_BUTTONS = 3;
	// How long a list or report may take to be made after its page opens: 50 looks, 100 ms apart.
	var LOOKS = 50;

	function translate(text, args, context) {
		if (typeof root.__ === "function") return root.__(text, args, context);
		return String(text).replace(/\{(\d+)\}/g, function (all, index) {
			return args && args[index] !== undefined ? args[index] : all;
		});
	}

	function describe(name, words) {
		pages[name] = Object.assign(pages[name] || {}, words);
	}

	function escapeText(value) {
		return String(value == null ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;");
	}

	// Pages a login may not open
	// --------------------------

	function mayOpen(name) {
		return Boolean(root.frappe.boot.page_info[name]);
	}

	// The first pages of the apps that this login may open: [{name, label}].
	function homes() {
		return Object.keys(pages)
			.filter(function (name) {
				return pages[name].home && mayOpen(name);
			})
			.map(function (name) {
				return { name: name, label: translate(pages[name].home) };
			});
	}

	function refusal(name) {
		var words = pages[name];
		var to = homes()[0];
		return (
			'<div class="pim-refused"><h2>' +
			escapeText(translate("{0} does not open for your login", [translate(words.title || name)])) +
			"</h2><p>" +
			escapeText(translate("It is for {0}. If that is your work too, ask a System Manager for the role.", [translate(words.who)])) +
			"</p>" +
			(to ? '<a class="btn btn-primary" href="/desk/' + to.name + '">' + escapeText(translate("Go to {0}", [to.label])) + "</a>" : "") +
			"</div>"
		);
	}

	// Frappe asks the server for the page and shows its refusal ("does not have doctype access ...") over an
	// empty screen. It knows the pages of this login already, so the answer is given before it asks.
	// In an address with the menu's name in front (pim/pim-home/...), Frappe takes the menu's name for the
	// page where the login may not open the page itself.
	function explainRefusals(pageview) {
		var show = pageview.show;
		pageview.show = function (name) {
			if (!root.frappe.boot.page_info) return show.apply(this, arguments);
			var asked = [name].concat(mayOpen(name) ? [] : (root.frappe.get_route() || []).slice(1, 2)).find(function (one) {
				return pages[one] && pages[one].who;
			});
			if (!asked || mayOpen(asked)) return show.apply(this, arguments);
			root.frappe.show_message_page({ page_name: asked, message: refusal(asked) });
		};
	}

	// Lists and reports
	// -----------------

	function onPage() {
		easierForAll();
		var route = root.frappe.get_route ? root.frappe.get_route() : [];
		if (!pages[route[1]]) return;
		if (route[0] === "List") {
			when(function () {
				var list = root.cur_list;
				return list && list.doctype === route[1] && list.page && list.meta ? list : null;
			}, dressList);
		} else if (route[0] === "query-report") {
			when(function () {
				var report = root.frappe.query_report;
				return report && report.report_name === route[1] && report.page ? report : null;
			}, dressReport);
		}
	}

	// Two things Frappe's own frame leaves out, on every page: a phone may zoom in, and the small
	// arrows of the side menu have a name for people who hear the page.
	function easierForAll() {
		var doc = root.document;
		if (!doc || !doc.querySelector) return;
		var view = doc.querySelector('meta[name="viewport"]');
		var words = view ? view.getAttribute("content") : "";
		if (/user-scalable|maximum-scale/.test(words)) view.setAttribute("content", zoomable(words));
		// The menu is drawn a moment after the page.
		when(function () {
			var arrows = doc.querySelectorAll("button.drop-icon:not([aria-label])");
			return arrows.length ? arrows : null;
		}, nameArrows);
	}

	function zoomable(content) {
		return content
			.split(",")
			.map(function (part) {
				return part.trim();
			})
			.filter(function (part) {
				return !/^(user-scalable|maximum-scale)\s*=/.test(part);
			})
			.join(", ");
	}

	function nameArrows(arrows) {
		Array.prototype.forEach.call(arrows, function (arrow) {
			var item = arrow.closest(".sidebar-item-container, .item-anchor");
			var label = item && item.querySelector(".sidebar-item-label");
			var name = label ? label.textContent.trim() : "";
			arrow.setAttribute(
				"aria-label",
				name ? translate("Open or close {0}", [translate(name)]) : translate("Open or close this part of the menu")
			);
		});
	}

	function when(find, work, looks) {
		var found = find();
		if (found) return work(found);
		if ((looks || 0) < LOOKS) {
			root.setTimeout(function () {
				when(find, work, (looks || 0) + 1);
			}, 100);
		}
	}

	function dressList(list) {
		var words = pages[list.doctype];
		if (!list.__pim_every_page) {
			list.__pim_every_page = true;
			var message = list.get_no_result_message;
			list.get_no_result_message = function () {
				return retitle(message.apply(this, arguments), list.doctype, words, this.meta && this.meta.description);
			};
			var action = list.set_primary_action;
			list.set_primary_action = function () {
				var out = action.apply(this, arguments);
				relabelAdd(this, words);
				return out;
			};
			if (words.title) {
				list.page_title = translate(words.title);
				if (typeof list.set_breadcrumbs === "function") list.set_breadcrumbs();
				if (typeof list.set_title === "function") list.set_title();
			}
			// Drawn before this ran: the empty list once more, in staff words.
			var empty = list.$no_result;
			if (empty && empty.find && empty.children().length) empty.html(list.get_no_result_message());
			if (list.$frappe_list) list.$frappe_list.addClass("pim-list");
			sayAbout(list.page, words);
		}
		relabelAdd(list, words);
	}

	// Frappe writes the title of an empty list as the whole text of one element.
	// The record type's own description under it would say again what the sentence over the list says.
	function retitle(html, doctype, words, description) {
		if (typeof html !== "string" || !words.empty) return html;
		if (words.about && description) {
			html = html.split(">" + escapeText(translate(description)) + "<").join("><");
		}
		[
			[translate("No {0} created", [translate(doctype)]), words.empty],
			[translate("No {0} found", [translate(doctype)]), words.none || words.empty],
		].forEach(function (pair) {
			html = html.split(">" + escapeText(pair[0]) + "<").join(">" + escapeText(translate(pair[1])) + "<");
		});
		return html;
	}

	function relabelAdd(list, words) {
		var button = list.page && list.page.btn_primary;
		if (!words.add || !button || typeof button.find !== "function") return;
		var theirs = translate("Add {0}", [translate(list.doctype)], "Primary action in list view");
		button.find("*").each(function () {
			if (!this.children.length && String(this.textContent).trim() === theirs) {
				this.textContent = translate(words.add);
			}
		});
	}

	function dressReport(report) {
		var words = pages[report.report_name];
		if (words.title) {
			report.page_title = translate(words.title);
			report.page.set_title(report.page_title);
		}
		sayAbout(report.page, words);
	}

	function sayAbout(page, words) {
		var main = page.wrapper && page.wrapper.find(".layout-main-section").first();
		if (!main || !main.length) return;
		main.children(".pim-about").remove();
		if (!words.about) return;
		var line = root.document.createElement("p");
		line.className = "pim-about";
		line.textContent = translate(words.about);
		main.prepend(line);
	}

	// Forms
	// -----

	function dressForm(frm) {
		var words = frm && pages[frm.doctype];
		if (!words || !frm.wrapper) return;
		(frm.wrapper.classList ? frm.wrapper : frm.wrapper[0]).classList.add("pim-form");
		watchButtons(frm, words);
		// Frappe writes the help while it refreshes the fields, which is after this event.
		[0, 400].forEach(function (wait) {
			root.setTimeout(function () {
				shortenHelp(frm, words);
			}, wait);
		});
	}

	// The first sentence and the rest; no rest when the help is short, or has only one sentence. A few
	// words alone ("Off by default.") say too little, so the next sentence goes with them.
	function split(text) {
		text = String(text || "").trim();
		if (text.length <= LONG_HELP) return [text, ""];
		var end = /[.!?]\s+(?=[A-Z"“(])/g;
		var match;
		while ((match = end.exec(text))) {
			if (match.index >= SHORT_SENTENCE) {
				return [text.slice(0, match.index + 1), text.slice(end.lastIndex)];
			}
		}
		return [text, ""];
	}

	function shortenHelp(frm, words) {
		var keep = words.keep || [];
		var form = frm.wrapper.querySelectorAll ? frm.wrapper : frm.wrapper[0];
		form.querySelectorAll(".help-box, .form-section-description").forEach(function (box) {
			// Help with a link or other markup in it is left as it was written.
			if (box.children.length) return;
			var field = box.closest(".frappe-control, .form-section");
			if (field && keep.indexOf(field.getAttribute("data-fieldname")) !== -1) return;
			var parts = split(box.textContent);
			if (!parts[1]) return;
			var rest = root.document.createElement("span");
			rest.hidden = true;
			rest.textContent = " " + parts[1] + " ";
			var more = root.document.createElement("button");
			more.type = "button";
			more.className = "pim-more";
			more.textContent = translate("More");
			more.setAttribute("aria-expanded", "false");
			more.addEventListener("click", function () {
				rest.hidden = !rest.hidden;
				more.textContent = translate(rest.hidden ? "More" : "Less");
				more.setAttribute("aria-expanded", String(!rest.hidden));
			});
			box.textContent = parts[0] + " ";
			box.append(rest, more);
		});
	}

	// Buttons may come after the form is drawn, when the server has answered: each one asks for the row
	// to be drawn again.
	function watchButtons(frm, words) {
		if (!frm.__pim_every_page) {
			frm.__pim_every_page = true;
			["add_custom_button", "remove_custom_button", "clear_custom_buttons"].forEach(function (name) {
				var theirs = frm[name];
				if (typeof theirs !== "function") return;
				frm[name] = function () {
					var out = theirs.apply(this, arguments);
					soon(frm, words);
					return out;
				};
			});
		}
		soon(frm, words);
	}

	function soon(frm, words) {
		root.clearTimeout(frm.__pim_buttons_soon);
		frm.__pim_buttons_soon = root.setTimeout(function () {
			drawButtons(frm, words);
		}, 0);
	}

	function buttonLabels(frm, words) {
		var first = (words.first || []).map(function (label) {
			return translate(label);
		});
		var all = Object.keys(frm.custom_buttons || {}).filter(function (label) {
			return frm.custom_buttons[label];
		});
		return first
			.filter(function (label) {
				return all.indexOf(label) !== -1;
			})
			.concat(
				all.filter(function (label) {
					return first.indexOf(label) === -1;
				})
			);
	}

	function drawButtons(frm, words) {
		var form = frm.wrapper.querySelectorAll ? frm.wrapper : frm.wrapper[0];
		form.querySelectorAll(".pim-buttons").forEach(function (row) {
			row.remove();
		});
		var labels = buttonLabels(frm, words);
		var layout = form.querySelector(".form-layout");
		if (!labels.length || !layout) return;
		// Only a button its app put first is drawn as the main one: the next one may delete something.
		var chief = (words.first || []).map(function (label) {
			return translate(label);
		})[0];
		var row = root.document.createElement("div");
		row.className = "pim-buttons";
		labels.slice(0, MOST_BUTTONS).forEach(function (label) {
			var button = root.document.createElement("button");
			button.type = "button";
			button.className = "btn btn-sm " + (label === chief ? "btn-primary" : "btn-default");
			button.textContent = label;
			button.addEventListener("click", function () {
				var theirs = frm.custom_buttons[label];
				if (theirs) theirs.trigger("click");
			});
			row.append(button);
		});
		if (labels.length > MOST_BUTTONS) {
			var note = root.document.createElement("span");
			note.className = "pim-buttons-note";
			note.textContent = translate("More under ... above");
			row.append(note);
		}
		// Under the line that says what to do, over the first box.
		var line = layout.querySelector(".form-message-container");
		if (line) line.after(row);
		else layout.prepend(row);
	}

	// Whether a photo says it was made or changed with AI. Google asks for that mark to stay in the
	// file, and a browser that makes a photo smaller drops it, so such a photo is sent as it is.
	// The mark stands near the beginning of the file.
	function saysAI(file) {
		var start = file && file.slice ? file.slice(0, 1048576) : null;
		if (!start || !start.text) return Promise.resolve(false);
		return start.text().then(
			function (text) {
				return /digitalsourcetype[^<]{0,200}(algorithmicMedia|compositeSynthetic)/i.test(text);
			},
			function () {
				return false;
			}
		);
	}

	// Frappe draws the page first and puts its menu beside it afterwards, which pushed everything to
	// the right by the width of the menu (0.164 as Google counts it, where 0.1 is good). On the PIM's
	// own pages the space is kept free until the menu stands in it (css/pim_every_page.css).
	function keepMenuSpace(path, folded, body) {
		if (folded || !/^\/(desk|app)\/([^/]+\/)?pim-(home|many-photos)(\/|$)/.test(path)) return false;
		body.classList.add("pim-menu-comes");
		return true;
	}

	// Only while the desk opens: afterwards a page without a menu has its whole width, as before.
	function openWithMenuSpace() {
		var body = root.document && root.document.body;
		if (!body || !root.location) return;
		var folded = false;
		try {
			folded = root.localStorage.getItem("desk-sidebar-collapsed") === "1";
		} catch (error) {
			// Without storage Frappe opens the menu whole.
		}
		if (!keepMenuSpace(root.location.pathname, folded, body)) return;
		var looks = 0;
		var timer = root.setInterval(function () {
			var menu = body.querySelector(":scope > .body-sidebar-container");
			looks += 1;
			if (looks < 200 && !(menu && menu.offsetWidth)) return;
			root.clearInterval(timer);
			body.classList.remove("pim-menu-comes");
		}, 100);
	}

	openWithMenuSpace();

	return {
		keepMenuSpace: keepMenuSpace,
		saysAI: saysAI,
		describe: describe,
		pages: pages,
		onPage: onPage,
		homes: homes,
		refusal: refusal,
		explainRefusals: explainRefusals,
		dressList: dressList,
		dressReport: dressReport,
		dressForm: dressForm,
		retitle: retitle,
		zoomable: zoomable,
		nameArrows: nameArrows,
		split: split,
		buttonLabels: buttonLabels,
	};
});
