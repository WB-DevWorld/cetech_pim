// What the buttons on a product's page do, and the AI's suggestions.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// One step on a Google category, from the product's page or from the Manager's list.
function googleStep(button, method, args, done) {
	var listed = button.dataset.name;
	busy(button, true);
	return flush()
		.then(function () {
			return call(GOOGLE + method, Object.assign({ product: listed || view.id }, args));
		})
		.then(function () {
			return listed ? call(CHOOSER + "exceptions", {}, { type: "GET" }) : call("product", { name: view.id });
		})
		.then(
			function (answer) {
				if (listed) {
					view.data = answer;
					draw(googleListHtml(answer));
					frappe.show_alert({ message: esc(done), indicator: "green" });
					return;
				}
				took_product(answer);
				saved(done);
				var again = el.querySelector('[data-act="google-choose"]');
				if (again) again.focus({ preventScroll: true });
			},
			function (error) {
				busy(button, false);
				throw error;
			}
		);
}

function chooseGoesWith(name, how) {
	saved(t("Saving…"));
	return flush()
		.then(function () {
			return call(GOES_WITH + "choose", { name: view.id, products: JSON.stringify(goesWithOrder(view.product.goes_with, name, how)) });
		})
		.then(function (product) {
			took_product(product);
			saved(t("Saved"));
			// The button pressed is drawn again or gone: the person stays at this list.
			var mine = '.pim-part[data-key="goes_with"] ';
			var at = how === "earlier" && el.querySelector(mine + '[data-act="goes-earlier"][data-product="' + scope.CSS.escape(name) + '"]');
			at = at || el.querySelector(mine + "[data-goes]") || el.querySelector(mine + "[data-act]");
			if (at) at.focus({ preventScroll: true });
		}, redraw);
}

function openPart(key, move) {
	view.open = key;
	// In stages, a part is shown in its own stage, so the page goes there first.
	if (pathOn(view) && pathStepOf(key)) {
		if (view.step !== pathStepOf(key)) {
			view.step = pathStepOf(key);
			pathAddress();
			if (view.step === "words") shopEnter();
		}
		if (key === "words") {
			redraw();
			return shopFocus(el.querySelector("#pim-s3-copy") ? "copy" : "dest");
		}
	}
	redraw();
	var section = el.querySelector('.pim-part[data-key="' + key + '"]');
	if (section && move) {
		section.scrollIntoView({ block: "start", behavior: "smooth" });
		section.querySelector(".pim-part-head").focus({ preventScroll: true });
	}
}

// ---- What the AI suggests -------------------------------------------------------------

function askSuggestions(times) {
	var mine = view;
	call(AI + "suggestions", { product: mine.id }).then(function (ai) {
		if (mine !== view || !ai) return;
		tookSuggestions(ai, times);
	}, said);
}

function tookSuggestions(ai, times) {
	var mine = view;
	mine.ai = ai;
	drawWhenFree();
	if (ai.writing && times < ASK_TIMES) {
		scope.setTimeout(function () {
			if (mine === view) askSuggestions(times + 1);
		}, ASK_EVERY);
	}
}

// Never while someone is typing: the page is drawn again when they leave the box.
function drawWhenFree() {
	var at = scope.document.activeElement;
	if (el.contains(at) && at.matches("input, textarea, select, .ql-editor")) {
		at.addEventListener("blur", function () {
			scope.setTimeout(function () {
				if (view.name === "product") allSaved().then(drawWhenFree, said);
			}, 150);
		}, { once: true });
		return;
	}
	redraw();
}

// The AI is writing for the words on the page: they are asked for until its answer is there, also
// when the person comes back to a market where it was still writing. An answer for a market that is
// no longer on the page is dropped here; it waits with that market's words.
function waitForWords(times) {
	var mine = view.local;
	mine.awaited = true;
	scope.setTimeout(function () {
		if (mine !== view.local || times > ASK_TIMES) return;
		function again() {
			waitForWords(times + 1);
		}
		// What was typed meanwhile is with the server first, so that its answer holds it too.
		sendLocal(view)
			.then(function () {
				return mine === view.local ? call(LOCAL + "text", wordsAt()) : null;
			})
			.then(function (words) {
				if (mine !== view.local) return;
				if (words.suggest_state === "writing" && words.suggest_note === mine.suggest_note) return again();
				// The boxes may stay as they are for a while, so they keep what they were drawn with.
				words.had = mine.had;
				view.local = words;
				if (words.suggest_state === "writing") again();
				drawWhenFree();
			})
			.catch(function () {
				if (mine === view.local) again();
			});
	}, ASK_EVERY);
}

// Another kind asks for other details. What would be lost is said first, and lost only on a yes.
function changeKind(choice) {
	if (choice.value === view.product.product_family) return redraw();
	return flush()
		.then(function () {
			return call("kind_change", { name: view.id, product_family: choice.value }, { type: "GET" });
		})
		.then(function (answer) {
			function go_on(lose) {
				if (lose) view.waiting.lose_details = { yes: 1 };
				return change("product.product_family", choice.value).catch(redraw);
			}
			if (answer.refused) {
				redraw();
				return frappe.msgprint(esc(answer.refused));
			}
			if (!answer.lost.length) return go_on(false);
			frappe.confirm(
				"<p>" +
					esc(t("{0} does not ask for these details, so they are taken away:", [choice.label])) +
					"</p><ul>" +
					answer.lost
						.map(function (row) {
							return "<li>" + esc(row.label + ": " + row.value) + "</li>";
						})
						.join("") +
					"</ul>",
				function () {
					go_on(true);
				},
				redraw
			);
		}, redraw);
}

function measure(attribute) {
	var box = el.querySelector('[data-box="details.' + attribute + '"]');
	var unit = el.querySelector('[data-unit-of="' + attribute + '"]');
	var uom = unit.tagName === "SELECT" ? unit.value : unit.dataset.value;
	if (box.value.trim() && !uom) return frappe.show_alert({ message: esc(t("Now choose the unit.")), indicator: "blue" });
	change("details." + attribute, { value: box.value.trim(), uom: uom }).catch(said);
}

Object.assign(acts, {
	"use-category": function (button) {
		change("product.primary_category", button.dataset.value).then(redraw, said);
	},
	pick: function (button) {
		pick(button).then(function (choice) {
			if (!choice) return;
			if (button.dataset.version !== undefined) {
				return sureOf(choice).then(function () {
					view.items[button.dataset.version] = choice.value ? choice : {};
					redraw();
				});
			}
			if (button.dataset.goes !== undefined) return chooseGoesWith(choice.value, "on");
			if (button.dataset.asked !== undefined) return askedSame(choice.value).catch(said);
			if (button.dataset.itemUnit !== undefined) {
				view.item_unit = choice.value;
				return redraw();
			}
			button.dataset.value = choice.value;
			var words = button.querySelector("span");
			words.textContent = choice.value ? choice.label : t("Not chosen");
			words.className = choice.value ? "" : "pim-muted";
			if (button.dataset.unitOf) return measure(button.dataset.unitOf);
			if (view.name === "photos") {
				view.form[button.dataset.kind] = choice.value;
				if (button.dataset.kind === "family") view.form.family_label = choice.label;
				return;
			}
			if (view.name === "add" || view.name === "items") {
				view.family = choice.value;
				view.family_label = choice.label;
				view.family_offered = false;
				return;
			}
			if (button.dataset.box === "product.product_family") return changeKind(choice);
			change(button.dataset.box, choice.value).catch(function () {
				// Refused: show again what the product really has.
				redraw();
			});
		});
	},
	toggle: function (button) {
		var key = button.dataset.part;
		flush().catch(said);
		if (view.open === key) {
			view.open = null;
			redraw();
		} else openPart(key, false);
		var head = el.querySelector('.pim-part[data-key="' + key + '"] .pim-part-head');
		if (head) head.focus({ preventScroll: true });
	},
	open: function (button) {
		var key = button.dataset.part;
		if (el.querySelector('.pim-part[data-key="' + key + '"]')) openPart(key, true);
		else scope.location.href = "/desk/pim-product-model/" + encodeURIComponent(view.id);
	},
	next: function () {
		var todo = inOrder(view.product, view.product.left)[0] || inOrder(view.product, view.product.later)[0];
		if (todo) acts.open({ dataset: { part: todo.part } });
	},
	onward: function (button) {
		var here = button.dataset.part;
		flush().then(function () {
			var next = firstNeeded(view.product, here);
			if (next) openPart(next, true);
			else {
				view.open = null;
				redraw();
			}
		}, said);
	},
	option: function (button) {
		var many = button.dataset.many === "1";
		var on = button.getAttribute("aria-pressed") !== "true";
		var group = button.parentElement.querySelectorAll(".pim-chip");
		if (!many) {
			group.forEach(function (chip) {
				chip.setAttribute("aria-pressed", "false");
			});
		}
		button.setAttribute("aria-pressed", String(on));
		var chosen = [].filter
			.call(group, function (chip) {
				return chip.getAttribute("aria-pressed") === "true";
			})
			.map(function (chip) {
				return chip.dataset.value;
			});
		change("details." + button.dataset.attribute, many ? chosen : chosen[0] === undefined ? "" : chosen[0]).catch(said);
	},
	"goes-earlier": function (button) {
		chooseGoesWith(button.dataset.product, "earlier");
	},
	"goes-off": function (button) {
		chooseGoesWith(button.dataset.product, "off");
	},
	"ask-ai": function (button) {
		busy(button, true);
		call(AI + "ask", Object.assign({ product: view.id }, howNow("write"))).then(
			function (ai) {
				howUsed("write");
				tookSuggestions(ai, 0);
			},
			function () {
				busy(button, false);
			}
		);
	},
	"google-choose": function (button) {
		var g = view.product && view.product.google;
		root.pimGoogleChooser
			.open({ product: button.dataset.name || view.id, exceptions: true, note: g && g.sent_back ? g.note : "" })
			.then(function (choice) {
				if (!choice) return;
				var args = { category: choice.category, reason: choice.reason, note: choice.note, none_fits: choice.none_fits };
				googleStep(button, "choose_google_category", args, t("Saved")).catch(said);
			});
	},
	"google-confirm": function (button) {
		googleStep(button, "confirm_google_category", {}, t("Confirmed")).catch(said);
	},
	"google-back": function (button) {
		askWords(t("What should be chosen instead?"), t("In a few words, such as: look under Hammers"), t("Send back"), function (note) {
			return googleStep(button, "send_back_google_category", { note: note }, t("Sent back"));
		});
	},
	answer: function (button) {
		var row = view.ai.rows.filter(function (tip) {
			return tip.row === button.dataset.row;
		})[0];
		var use = button.dataset.use === "1";
		function send(note) {
			busy(button, true);
			return flush()
				.then(function () {
					return call(AI + "answer", { product: view.id, proposal: view.ai.proposal, row: row.row, use: use ? 1 : 0, note: note || "" });
				})
				.then(
					function (answer) {
						view.ai = answer.suggestions;
						took_product(answer.product);
						saved(use ? t("Saved") : "");
					},
					function (error) {
						busy(button, false);
						throw error;
					}
				);
		}
		if (use && row.needs_note) {
			return askWords(t("Where did you read it?"), t("For example: on the label, or in the manual on page 3"), t("Use"), send);
		}
		send().catch(said);
	},
	give: function (button) {
		button.dataset.kind = "person";
		pick(button).then(function (choice) {
			if (!choice || !choice.value) return;
			call("give_to", { name: view.id, user: choice.value }).then(function (product) {
				took_product(product);
				frappe.show_alert({ message: esc(t("Given to {0}", [choice.label])), indicator: "green" });
			}, said);
		});
	},
});
