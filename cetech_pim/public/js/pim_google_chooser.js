// Choosing a Google category (D58): suggestions, a search in English or French, and Google's list one
// level at a time. Only an end category, one with none below it, is chosen by pressing it; one with
// others below it opens. Where none fits, a person says why, and a PIM Manager looks at it.
//
//   pimGoogleChooser.open({ product: "PIM-PM-00001", exceptions: true, note: "" }).then(function (choice) {
//       choice is null when the person closed it, else
//       { category, path, reason, note, none_fits }
//   });
//
// Used by the simple product page, the full product form and the category map. The server decides
// (cetech_pim.services.google_categories); this only helps to find one.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	root.pimGoogleChooser = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.google_chooser.";
	// The same words as google_categories.REASONS; a test compares them.
	var REASONS = ["Google has no category for this kind of thing", "A set of several kinds, with no category for the set"];
	var LONGEST_NOTE = 200;

	function t(text, values) {
		var out = typeof root.__ === "function" ? root.__(text) : text;
		(values || []).forEach(function (value, index) {
			out = out.split("{" + index + "}").join(value);
		});
		return out;
	}

	function esc(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	// ---- What is drawn ------------------------------------------------------------------------

	function rowHtml(row, place) {
		var html = '<button type="button" class="pim-gc-row" data-id="' + esc(row.id) + '" data-opens="' + (row.opens ? 1 : 0) + '">';
		html += '<span class="pim-gc-words"><strong>' + esc(row.name) + (row.opens ? " (" + row.count + ")" : "") + "</strong>";
		if (place !== "level" && row.above) html += "<span>" + esc(row.above) + "</span>";
		if (row.path_fr) html += '<span lang="fr">' + esc(place === "level" ? row.path_fr.split(" > ").pop() : row.path_fr) + "</span>";
		if ((row.from || []).length) html += '<span class="pim-gc-from">' + esc(row.from.join(". ")) + "</span>";
		if ((row.examples || []).length) html += "<span>" + esc(t("Such as {0}", [row.examples.join(", ")])) + "</span>";
		html += "</span>";
		return html + (row.opens ? '<span class="pim-gc-open" aria-hidden="true">›</span>' : '<span class="pim-gc-use">' + esc(t("Use this one")) + "</span>") + "</button>";
	}

	function rowsHtml(rows, place) {
		return rows
			.map(function (row) {
				return rowHtml(row, place);
			})
			.join("");
	}

	function noneButton(state) {
		if (!state.exceptions) return "";
		return '<button type="button" class="btn btn-default pim-gc-wide" data-step="none">' + esc(t("None of these fits")) + "</button>";
	}

	function startHtml(state) {
		var html = "";
		if (state.note) html += '<p class="pim-gc-note"><strong>' + esc(t("A PIM Manager asks for another one:")) + "</strong> " + esc(state.note) + "</p>";
		if (state.suggestions.length) html += "<h3>" + esc(t("Suggested")) + "</h3>" + rowsHtml(state.suggestions);
		html += '<button type="button" class="btn btn-default pim-gc-wide" data-step="list">' + esc(t("Look through the list")) + "</button>";
		return html + noneButton(state);
	}

	function foundHtml(state) {
		var found = state.found;
		if (!found.rows.length && !found.headings.length) {
			return '<p class="pim-gc-help">' + esc(t("Nothing found. Try another word for it, or look through the list.")) + "</p>" + startHtml(Object.assign({}, state, { suggestions: [], note: "" }));
		}
		var html = "";
		if (found.loose) html += '<p class="pim-gc-help">' + esc(t("Google has nothing with all these words. These have some of them.")) + "</p>";
		if (found.headings.length) html += "<h3>" + esc(t("Look inside")) + "</h3>" + rowsHtml(found.headings);
		if (found.rows.length) html += "<h3>" + esc(t("Categories")) + "</h3>" + rowsHtml(found.rows);
		if (found.more) html += '<p class="pim-gc-help">' + esc(t("There are more. Type another word to find the right one.")) + "</p>";
		return html + noneButton(state);
	}

	function levelHtml(state) {
		var level = state.level;
		var html = '<button type="button" class="btn btn-default btn-sm" data-step="up">' + esc(t("Back")) + "</button>";
		html += '<h3 class="pim-gc-here">' + esc(level.parent ? level.parent.path : t("Google's whole list")) + "</h3>";
		if (level.parent && level.parent.path_fr) html += '<p class="pim-gc-help" lang="fr">' + esc(level.parent.path_fr) + "</p>";
		return html + rowsHtml(level.rows, "level") + noneButton(state);
	}

	// Inside a category that may be used although it is broad, the person first says which of the two it is.
	function broader(state) {
		var parent = state.mode === "level" || state.from === "level" ? state.level && state.level.parent : null;
		return parent && parent.may_be_exception ? parent : null;
	}

	function noneHtml(state) {
		var parent = broader(state);
		var html = '<form class="pim-gc-none"><button type="button" class="btn btn-default btn-sm" data-step="return">' + esc(t("Back")) + "</button>";
		html += '<h3 class="pim-gc-here">' + esc(t("None of these fits")) + "</h3>";
		if (parent) {
			html += "<fieldset><legend>" + esc(t("What is true?")) + "</legend>";
			html += '<label><input type="radio" name="answer" value="broader" checked> <span>' + esc(t("It belongs under {0}, but in none of the categories below it", [parent.path])) + "</span></label>";
			html += '<label><input type="radio" name="answer" value="none"> <span>' + esc(t("Nothing in Google's list fits")) + "</span></label></fieldset>";
			html += '<label class="pim-gc-reason">' + esc(t("Why?")) + '<select class="form-control" name="reason">';
			REASONS.forEach(function (reason) {
				html += '<option value="' + esc(reason) + '">' + esc(t(reason)) + "</option>";
			});
			html += "</select></label>";
		} else {
			html += "<p>" + esc(t("This says that nothing in Google's list fits. If it belongs under a broad heading, go back and open that heading in the list first.")) + "</p>";
		}
		html += "<label>" + esc(t("What is it, in a few words?")) + '<input class="form-control" name="note" maxlength="' + LONGEST_NOTE + '" autocomplete="off"></label>';
		html += '<p class="pim-gc-error" role="alert" hidden></p>';
		html += '<button type="submit" class="btn btn-primary pim-gc-wide">' + esc(t("Save")) + "</button>";
		return html + '<p class="pim-gc-help">' + esc(parent ? t("A PIM Manager checks a broad category. You can carry on with the product meanwhile.") : t("You can carry on with the product.")) + "</p></form>";
	}

	function bodyHtml(state) {
		if (state.mode === "wait") return '<p class="pim-gc-help" role="status">' + esc(t("Opening…")) + "</p>";
		if (state.mode === "failed") return '<p class="pim-gc-error" role="alert">' + esc(t("The list could not be opened. Check your connection and try again.")) + "</p>";
		if (state.mode === "none") return noneHtml(state);
		if (state.mode === "level") return levelHtml(state);
		if (state.mode === "found") return foundHtml(state);
		return startHtml(state);
	}

	// What the "none of these" form says, as the server takes it. A string is what is wrong with it.
	function noneChoice(state, answer) {
		var note = String(answer.note || "").trim();
		if (!note) return t("Say in a few words what the product is.");
		var parent = broader(state);
		if (parent && answer.answer !== "none") {
			return { category: parent.id, path: parent.path, reason: answer.reason, note: note, none_fits: 0 };
		}
		return { category: "", path: "", reason: "", note: note, none_fits: 1 };
	}

	// ---- The window ---------------------------------------------------------------------------

	function desk() {
		return {
			document: root.document,
			call: function (method, args) {
				return new Promise(function (resolve, reject) {
					root.frappe.call({
						method: METHOD + method,
						type: "GET",
						args: args,
						callback: function (response) {
							resolve(response.message);
						},
						error: reject,
					});
				});
			},
		};
	}

	function open(options, services) {
		services = services || desk();
		var doc = services.document;
		var before = doc.activeElement;
		var state = { mode: "wait", from: "start", exceptions: !!options.exceptions, note: options.note || "", suggestions: [], found: null, level: null };
		return new Promise(function (resolve) {
			var sheet = doc.createElement("dialog");
			sheet.className = "pim-gc";
			sheet.setAttribute("aria-label", t("Google's category"));
			sheet.innerHTML =
				'<div class="pim-gc-head"><h2>' +
				esc(t("Google's category")) +
				'</h2><button type="button" class="btn btn-default btn-sm" data-step="close">' +
				esc(t("Close")) +
				'</button></div><input type="search" class="form-control pim-gc-search" autocomplete="off" aria-label="' +
				esc(t("Search in English or French")) +
				'" placeholder="' +
				esc(t("Search in English or French, such as drill or perceuse")) +
				'"><div class="pim-gc-body" aria-live="polite"></div>';
			doc.body.appendChild(sheet);
			var body = sheet.querySelector(".pim-gc-body");
			var box = sheet.querySelector(".pim-gc-search");
			var turn = 0;

			function draw(focus) {
				box.hidden = state.mode === "none";
				body.innerHTML = bodyHtml(state);
				body.scrollTop = 0;
				if (!focus) return;
				var at = body.querySelector(focus);
				if (!at) return;
				if (/^H\d$/.test(at.tagName)) at.tabIndex = -1;
				at.focus({ preventScroll: true });
			}

			function finish(choice) {
				sheet.close();
				sheet.remove();
				if (before && before.isConnected && before.focus) before.focus();
				resolve(choice);
			}

			// Only the newest question is answered: an earlier one may come back later.
			function ask(method, args, work) {
				var mine = ++turn;
				services.call(method, args).then(
					function (answer) {
						if (mine === turn && sheet.isConnected) work(answer);
					},
					function () {
						if (mine !== turn || !sheet.isConnected) return;
						state.mode = "failed";
						draw();
					}
				);
			}

			function openLevel(id) {
				ask("browse", { parent: id || "" }, function (level) {
					state.level = level;
					state.mode = "level";
					draw("h3");
				});
			}

			function goBack() {
				state.mode = state.found ? "found" : "start";
				draw("h3, button");
			}

			var steps = {
				close: function () {
					finish(null);
				},
				list: function () {
					openLevel("");
				},
				up: function () {
					var parent = state.level.parent;
					if (parent) openLevel(parent.up);
					else goBack();
				},
				none: function () {
					state.from = state.mode;
					state.mode = "none";
					draw("input[name=answer], input[name=note]");
				},
				"return": function () {
					state.mode = state.from;
					draw("h3, button");
				},
			};

			var pause;
			box.addEventListener("input", function () {
				clearTimeout(pause);
				pause = setTimeout(function () {
					if (box.value.trim().length < 2) {
						turn++;
						state.found = null;
						state.mode = "start";
						return draw();
					}
					ask("search", { text: box.value }, function (found) {
						state.found = found;
						state.mode = "found";
						draw();
					});
				}, 250);
			});
			box.addEventListener("keydown", function (event) {
				// Enter would press the first button of a form around it.
				if (event.key === "Enter") event.preventDefault();
			});
			sheet.addEventListener("click", function (event) {
				if (event.target === sheet) return finish(null);
				var button = event.target.closest("button");
				if (!button) return;
				if (button.dataset.step) return steps[button.dataset.step]();
				if (!button.dataset.id) return;
				if (button.dataset.opens === "1") return openLevel(button.dataset.id);
				var all = state.suggestions.concat(state.found ? state.found.rows : [], state.level ? state.level.rows : []);
				var row = all.filter(function (one) {
					return one.id === button.dataset.id;
				})[0];
				finish({ category: row.id, path: row.path, reason: "", note: "", none_fits: 0 });
			});
			sheet.addEventListener("change", function (event) {
				if (event.target.name === "answer") sheet.querySelector(".pim-gc-reason").hidden = event.target.value === "none";
			});
			sheet.addEventListener("submit", function (event) {
				event.preventDefault();
				var fields = event.target.elements;
				var choice = noneChoice(state, {
					answer: fields.answer ? fields.answer.value : "none",
					reason: fields.reason ? fields.reason.value : "",
					note: fields.note.value,
				});
				if (typeof choice !== "string") return finish(choice);
				var wrong = sheet.querySelector(".pim-gc-error");
				wrong.hidden = false;
				wrong.textContent = choice;
				fields.note.focus();
			});
			sheet.addEventListener("cancel", function (event) {
				event.preventDefault();
				finish(null);
			});
			sheet.showModal();
			draw();
			if (options.product) {
				ask("suggestions", { product: options.product }, function (rows) {
					state.suggestions = rows;
					state.mode = "start";
					draw();
				});
			} else {
				state.mode = "start";
				draw();
			}
			// On a phone the keyboard would cover the suggestions, so only a wide screen starts in the box.
			if ((root.innerWidth || 0) > 700) box.focus();
		});
	}

	return { open: open, bodyHtml: bodyHtml, noneChoice: noneChoice, reasons: REASONS };
});
