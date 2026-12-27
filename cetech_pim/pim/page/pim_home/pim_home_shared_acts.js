// Windows, messages and the place of the person on the page.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

function focus(selector) {
	var box = el.querySelector(selector);
	if (!box) return;
	// On a phone the keyboard would cover the page before it has been read, so the form itself
	// gets the focus there: the next step is still its first box.
	if (scope.innerWidth <= 700 && box.matches("input, textarea, select")) {
		var form = box.closest("form") || box.parentElement;
		form.tabIndex = -1;
		form.focus({ preventScroll: true });
	} else {
		box.focus();
		if (box.setSelectionRange && box.value) box.setSelectionRange(box.value.length, box.value.length);
	}
}

function complain(near, text) {
	var box = (near.closest("form, .pim-sub, .pim-bring") || el).querySelector(".pim-error");
	if (!box) return frappe.show_alert({ message: esc(text), indicator: "orange" });
	box.hidden = false;
	box.textContent = text;
}

function said(error) {
	// Frappe has already shown the server's own words in a dialog.
	void error;
}

// ---- The pick box: one way to choose a category, a brand, a kind or a stock item ------

function pick(button) {
	var kind = button.dataset.kind;
	var titles = {
		family: t("Kind of product"),
		category: t("Category"),
		brand: t("Brand"),
		item: t("Stock item"),
		shop: t("Shop or business"),
		unit: t("Unit"),
		person: t("Give it to someone"),
		product: button.dataset.asked === undefined ? t("Goes well with") : t("The product they asked for"),
	};
	return new Promise(function (resolve) {
		var sheet = scope.document.createElement("dialog");
		sheet.className = "pim-sheet";
		sheet.setAttribute("aria-label", titles[kind]);
		sheet.innerHTML =
			'<div class="pim-sheet-head"><h2>' +
			esc(titles[kind]) +
			'</h2><button class="pim-btn small" data-close aria-label="' +
			esc(t("Close")) +
			'">' +
			icon("close") +
			'</button></div><div class="pim-search">' +
			icon("search") +
			'<input type="search" aria-label="' +
			esc(t("Search")) +
			'" placeholder="' +
			esc(t("Type to search")) +
			'"></div><div class="pim-options" role="listbox"></div>';
		el.appendChild(sheet);
		var list = sheet.querySelector(".pim-options");
		var box = sheet.querySelector("input");
		var turn = 0;
		function finish(choice) {
			sheet.close();
			sheet.remove();
			button.focus();
			resolve(choice);
		}
		function load() {
			var mine = ++turn;
			var asking =
				kind === "person"
					? call("people").then(function (rows) {
							return rows.filter(function (row) {
								return row.label.toLowerCase().indexOf(box.value.toLowerCase()) !== -1;
							});
						})
					: call("choices", { kind: kind, search: box.value, attribute: button.dataset.unitOf || "", product: kind === "shop" || kind === "item" ? view.id : "", version: button.dataset.version || "" });
			asking.then(function (rows) {
				if (mine !== turn) return;
				// The product itself, and what is on its list already, are not offered again.
				if (kind === "product" && view.product) {
					var there = goesWithOrder(view.product.goes_with, view.id, "on");
					rows = rows.filter(function (row) {
						return there.indexOf(row.value) === -1;
					});
				}
				var html = "";
				if (button.dataset.value && (kind === "brand" || kind === "item")) {
					html += '<button role="option" data-clear>' + esc(kind === "brand" ? t("No brand") : t("None of these")) + "</button>";
				}
				rows.forEach(function (row, index) {
					html +=
						'<button role="option" data-index="' +
						index +
						'"' +
						(row.disabled ? " disabled" : "") +
						' aria-selected="' +
						(row.value === button.dataset.value) +
						'"><strong>' +
						esc(row.label) +
						"</strong>" +
						(row.hint ? '<span class="pim-muted">' + esc(row.hint) + "</span>" : "") +
						"</button>";
				});
				list.innerHTML = html || '<p class="pim-muted pim-none">' + esc(t("Nothing found. Try fewer letters.")) + "</p>";
				list.onclick = function (event) {
					var hit = event.target.closest("button");
					if (!hit || hit.disabled) return;
					finish("clear" in hit.dataset ? { value: "", label: "" } : rows[Number(hit.dataset.index)]);
				};
			}, said);
		}
		var pause;
		box.addEventListener("input", function () {
			clearTimeout(pause);
			pause = setTimeout(load, 200);
		});
		sheet.addEventListener("cancel", function (event) {
			event.preventDefault();
			finish(null);
		});
		sheet.addEventListener("click", function (event) {
			if (event.target === sheet || event.target.closest("[data-close]")) finish(null);
		});
		sheet.showModal();
		box.focus();
		load();
	});
}

// Why something is sent back. The window stays open, with the words, when sending fails.
// `about`: what the reason can be about, as { label, help, options } (reasonSteps). The person answers
// it, if only with "I am not sure"; the step chosen is handed on with the reason, or "" for that.
function askReason(send, about) {
	askWords(t("What has to change?"), t("Say what is wrong and what you expect"), t("Send back"), send, undefined, "", about);
}

function askWords(title, label, press, send, now, help, about) {
	var fields = [
		{
			fieldtype: "Small Text",
			fieldname: "reason",
			label: label,
			description: help || "",
			default: now || "",
		},
	];
	var needed = now === undefined;
	if (about && about.options.length) {
		fields.push({ fieldtype: "Select", fieldname: "about", label: about.label, description: about.help, options: about.options, default: "" });
	}
	var dialog = new frappe.ui.Dialog({
		title: title,
		fields: fields,
		primary_action_label: press,
		primary_action: function (values) {
			// Asked for here, under its own box: ERPNext's own window says "Missing Values Required".
			if (needed && !String(values.reason || "").trim()) {
				dialog.set_df_property("reason", "description", '<span class="pim-ask-empty" role="alert">' + esc(t("Write this first. It is what the other person reads.")) + "</span>");
				dialog.fields_dict.reason.set_focus();
				return;
			}
			if (dialog.fields_dict.about && !values.about) {
				dialog.set_df_property("about", "description", '<span class="pim-ask-empty" role="alert">' + esc(t("Choose the step first, or say that you are not sure.")) + "</span>");
				dialog.fields_dict.about.set_focus();
				return;
			}
			dialog.disable_primary_action();
			send(values.reason, values.about === REASON_UNSURE ? "" : values.about || "").then(
				function () {
					dialog.hide();
				},
				function () {
					dialog.enable_primary_action();
				}
			);
		},
	});
	dialog.show();
}

// Before words that say the same as another shop's are sent: a strong warning that refuses
// nothing. The dark button changes them first; the other one sends them as they are.
function askSameWords(same, send) {
	var dialog = new frappe.ui.Dialog({
		title: t("The same words as {0}", [same.shop]),
		fields: [{ fieldtype: "HTML", options: '<p class="pim-same-ask">' + esc(sameAsWords(same)) + "</p>" }],
		primary_action_label: t("Change them first"),
		primary_action: function () {
			dialog.hide();
		},
		secondary_action_label: t("Send them as they are"),
		secondary_action: function () {
			dialog.hide();
			send();
		},
	});
	dialog.show();
}

function busy(button, on) {
	button.disabled = on;
	button.classList.toggle("busy", on);
}

function tellFailed(rows) {
	tellProblems(
		rows.map(function (row) {
			return row.label + ": " + row.message;
		})
	);
}

function tellProblems(problems) {
	if (!problems || !problems.length) return;
	frappe.msgprint({
		title: t("Not everything went through"),
		message: "<ul>" + problems.map(function (problem) { return "<li>" + esc(problem) + "</li>"; }).join("") + "</ul>",
		indicator: "orange",
	});
}

// After a change that draws the page again, the person is back at the box they changed.
function keepFocus(box, work) {
	var act = box.dataset.act;
	var same = ["surface", "group", "file"];
	work.then(function () {
		var found = [].filter.call(el.querySelectorAll('[data-act="' + act + '"]'), function (at) {
			return same.every(function (key) {
				return at.dataset[key] === box.dataset[key];
			});
		})[0];
		if (found) found.focus({ preventScroll: true });
	});
}

// Draw again without taking the person out of the box they are in.
function keepPlace(work) {
	var at = scope.document.activeElement;
	var id = el.contains(at) ? at.id : "";
	var typed = id ? at.value : "";
	work();
	var box = id ? el.querySelector("#" + id) : null;
	if (box) {
		box.value = typed;
		box.focus({ preventScroll: true });
	}
}

Object.assign(acts, {
	menu: function (button) {
		var list = button.nextElementSibling;
		list.hidden = !list.hidden;
		button.setAttribute("aria-expanded", String(!list.hidden));
	},
});
