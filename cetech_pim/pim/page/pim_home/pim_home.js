// The simple product pages (D36): the person's own work, adding a product, one product on one
// page, and checking it. Everything is read and saved through services/simple.py, which works on
// the ordinary records with the person's own rights. The full forms stay where they are.
//
// Addresses: pim-home (my work), pim-home/add, pim-home/photos, pim-home/photos/<check-in>,
// pim-home/products, pim-home/product/<name>, pim-home/google (a PIM Manager's list, D58).
//
// This file opens a page and passes each press and change on. The rest is in the files beside it, one
// for each job, which Frappe puts in at the lines with "include" when it reads the page:
//   pim_home_<job>.js       what that job shows: functions that turn records into the page's words
//   pim_home_<job>_acts.js  what its buttons do, inside start(), with the open page's `view` and `el`
// All of them are one script in the browser, so they share every name and no name may be used twice.
// A new button or form goes into `acts` or `forms` in the file of its job. The JS tests read the page
// the way Frappe does (tests/js/support/pim_home_page.js).

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	if (root.frappe && root.frappe.pages && root.frappe.pages["pim-home"]) {
		root.frappe.pages["pim-home"].on_page_load = function (wrapper) {
			root.frappe.ui.make_app_page({ parent: wrapper, title: root.__("Products"), single_column: true });
			wrapper.pim_view = api.start(wrapper, root);
		};
		root.frappe.pages["pim-home"].on_page_show = function (wrapper) {
			if (wrapper.pim_view) wrapper.pim_view.show(root.frappe.get_route());
		};
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.simple.";
	var PRICES = "cetech_pim.itemproduct_pricing.simple_price.";
	var PICTURES = "cetech_pim.services.media.";
	var LOCAL = "cetech_pim.services.local_text.";
	var CHECK_IN = "cetech_pim.services.check_in.";
	var AI = "cetech_pim.services.ai.page.";
	var SIZES = "cetech_pim.services.pack_sizes.";
	var MEASURES = "cetech_pim.services.check_in_measures.";
	var VOICE = "cetech_pim.services.voice_notes.";
	var WHITE = "cetech_pim.services.picture_copies.";
	var DRAWINGS = "cetech_pim.services.size_drawings.";
	var ITEMS = "cetech_pim.services.from_items.";
	var KINDS = "cetech_pim.services.kind_setup.";
	var SHOPS = "cetech_pim.services.shop_media.";
	var GOES_WITH = "cetech_pim.services.goes_with.";
	var GOOGLE = "cetech_pim.services.google_categories.";
	var CHOOSER = "cetech_pim.services.google_chooser.";
	var SELLING = "cetech_pim.services.stop_selling.";
	var VERSION_PICTURES = "cetech_pim.services.version_pictures.";
	var UNIT_PICTURES = "cetech_pim.services.unit_pictures.";
	var DETAILS = "cetech_pim.services.details_done.";
	var TILL = "cetech_pim.services.till.";
	var COMPANY_SKUS = "cetech_pim.services.company_skus.";
	var SOURCE = "cetech_pim.services.source_text.";
	var REFINE = "cetech_pim.services.refined_pictures.";
	var PATH = "cetech_pim.services.product_path.";

	// How often the page asks whether the AI has finished, and when it stops asking.
	var ASK_EVERY = 3000;
	var ASK_TIMES = 60;

	// A photo from a phone is made smaller before it is sent: staff often work on mobile data.
	var LONGEST_SIDE = 2000;
	var PACK_UNITS = ["Box", "Carton", "Pack", "Bag", "Roll", "Bundle", "Set", "Pair", "Dozen", "Pallet"];
	// Who a pack is for (D77). The first is what every way of selling is until somebody says otherwise.
	var SOLD_TO = ["Everyone", "Shop customers", "Trade customers"];

	{% include "cetech_pim/pim/page/pim_home/pim_home_shared.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_list.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_add.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_product.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_versions.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_codes.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_pictures.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_words.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_review.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_saving.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_ai.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_refine.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_path.js" %}
	{% include "cetech_pim/pim/page/pim_home/pim_home_shop.js" %}

	// ---- The page itself ----------------------------------------------------------------------

	function start(wrapper, scope) {
		var frappe = scope.frappe;
		var $ = scope.$;
		var el = scope.document.createElement("div");
		el.className = "pim-simple";
		$(wrapper).find(".layout-main-section").empty().append(el);
		var view = { name: "" };
		var asked = 0;

		function call(method, args, options) {
			return new Promise(function (resolve, reject) {
				frappe.call(
					Object.assign(
						{
							method: method.indexOf(".") === -1 ? METHOD + method : method,
							args: args || {},
							callback: function (response) {
								resolve(response.message);
							},
							error: reject,
						},
						options || {}
					)
				);
			});
		}

		function go() {
			frappe.set_route.apply(frappe, ["pim-home"].concat([].slice.call(arguments)));
		}

		// Drawing removes what had the focus. Without a new place for it, somebody on a keyboard or a
		// screen reader starts again from the top of the menu, so it goes to the page's heading.
		var lost = false;
		function draw(html) {
			var at = scope.document.activeElement;
			lost = lost || Boolean(at && at !== el && el.contains(at));
			// What is still in an editor is saved before the editor goes.
			(view.editors || []).forEach(function (editor) {
				editor.save();
			});
			view.editors = [];
			el.innerHTML = html;
			// What the boxes on the page now hold: a later save says so (D63).
			if (view.name === "product" && view.product) {
				view.drawn = boxValues(view.product);
				view.packs_drawn = view.packs;
				if (view.local) view.local.had = localValues(view.local);
			}
			putEditors();
			// In the steps of a product the heading of the step is where a person carries on.
			var heading = lost && (el.querySelector(".pim-stage-title") || el.querySelector("h1, h2"));
			if (!heading) return;
			lost = false;
			heading.tabIndex = -1;
			heading.focus({ preventScroll: true });
		}

		function putEditors() {
			if (!editors() || view.name !== "product") return;
			[].forEach.call(el.querySelectorAll("[data-editor]"), function (box) {
				var local = box.dataset.localHtml;
				var words = local ? view.local : view.product.text;
				var short = box.dataset.kind === "short";
				var most = words.limits || {};
				view.editors.push(
					editors().mount(box, {
						kind: box.dataset.kind,
						id: box.dataset.editor,
						label: short ? t("Short description") : t("Full description"),
						html: short ? words.short_html : words.long_html,
						most: short ? most.short : most.long,
						least: short ? most.short_at_least : most.long_at_least,
						onSave: function (value) {
							if (!local) return change(box.dataset.boxHtml, value).catch(said);
							words[short ? "short_html" : "long_html"] = value;
							saveLocal(local, value);
						},
					})
				);
			});
		}

		function wait() {
			draw('<div class="pim-wait" role="status">' + esc(t("Opening…")) + "</div>");
		}

		function failed(again) {
			draw(
				'<div class="pim-empty"><p>' +
					esc(t("This page could not be opened. Check your connection and try again.")) +
					'</p><button class="pim-btn primary" data-act="again">' +
					esc(t("Try again")) +
					"</button></div>"
			);
			view.again = again;
		}

		function show(route) {
			// Another step of the product that is open: nothing is read again (pim_home_path_acts.js).
			if (pathStays(route)) return;
			var where = route[1] || "home";
			var ticket = ++asked;
			function fresh(work) {
				return function (answer) {
					if (ticket === asked) work(answer);
				};
			}
			function open(promise, work) {
				promise.then(fresh(work), fresh(function () {
					failed(function () {
						show(route);
					});
				}));
			}
			wait();
			if (where === "add") {
				view = { name: "add", files: [], family: "", family_label: "", families: [] };
				open(call("choices", { kind: "family" }), function (families) {
					view.families = families;
					if (families.length === 1) view.family = families[0].value;
					draw(addHtml(view));
				});
			} else if (where === "photos") {
				view = { name: "photos", form: {}, typing: false };
				open(call(CHECK_IN + "state", { check_in: route[2] || "" }), function (page) {
					if (page.product) return go("product", page.product);
					tookPhotos(page);
					if (page.read_state === "Reading") waitForReading(0);
					if (page.voice && page.voice.state === "Writing") waitForVoice(0);
				});
			} else if (where === "items") {
				view = { name: "items", rows: [], groups: [], group: "", search: "", chosen: {}, family: "", family_label: "", more: false, most: 0, result: null };
				open(Promise.all([call(ITEMS + "waiting"), call(ITEMS + "groups")]), function (answers) {
					view.groups = answers[1];
					tookItems(answers[0], true);
				});
			} else if (where === "products") {
				var options = frappe.route_options || {};
				frappe.route_options = null;
				view = { name: "products", rows: [], search: options.pim_search || "", stage: options.pim_stage || "", more: false };
				open(Promise.all([call("products", { search: view.search, stage: view.stage }), call("home")]), function (answers) {
					view.can_add = answers[1].can_add;
					took(answers[0], true);
					if (view.search) focus(".pim-search input");
				});
			} else if (where === "product" && route[2]) {
				view = blank(route[2]);
				// Frappe puts route options in the address, so an object comes back as its text.
				var wanted = (frappe.route_options || {}).pim_words;
				if (typeof wanted === "string") wanted = wanted ? JSON.parse(wanted) : null;
				frappe.route_options = null;
				open(
					Promise.all([call("product", { name: route[2] }), wanted ? call(LOCAL + "text", Object.assign({ product: route[2] }, wanted)) : null]),
					function (answers) {
						var product = answers[0];
						view.product = product;
						view.local = answers[1];
						view.open = product.can_edit ? (wanted || route[3] === "words" ? "words" : route[3] === "pictures" ? "pictures" : firstNeeded(product) || "pictures") : null;
						var asks = function () {
							askPrices();
							askPacks();
							askTill();
							if (product.can_edit) askSuggestions(0);
							askSourceText();
							askRefine();
						};
						if (!product.path) {
							draw(productHtml(view));
							if (wanted) lookAt("words");
							else if (route[3] === "pictures") lookAt("pictures");
							return asks();
						}
						// In steps (D81): the step and the shop the address names, else the step the product
						// has reached. A list that asked for the words of a shop opens Step 3 with them.
						var want = pathRead(route);
						if (wanted) want = { step: "", part: "words" };
						var mine = view;
						pathSettle(want).then(
							fresh(function () {
								if (view !== mine) return;
								draw(productHtml(view));
								pathAddress(true);
								if (view.step === "words") shopEnter();
								asks();
							})
						);
					}
				);
			} else if (where === "google") {
				view = { name: "google" };
				open(call(CHOOSER + "exceptions", {}, { type: "GET" }), function (data) {
					view.data = data;
					draw(googleListHtml(data));
				});
			} else {
				view = { name: "home" };
				open(call("home"), function (data) {
					draw(homeHtml(data));
				});
			}
		}

		function blank(id) {
			return { name: "product", id: id, chosen: {}, items: {}, sold_as: t("1 piece"), waiting: {}, seen: {}, drawn: null, clashes: [], saving: null, prices: null, packs: null, pack: "", ai: null, local: null, local_saving: null };
		}

		function lookAt(key) {
			var section = el.querySelector('.pim-part[data-key="' + key + '"]');
			if (section) section.scrollIntoView({ block: "start" });
		}

		function redraw() {
			var note = el.querySelector(".pim-saved");
			var text = note ? note.textContent : "";
			var tone = note && note.classList.contains("bad") ? "bad" : "";
			draw(productHtml(view));
			if (text) saved(text, tone);
		}

		function took_product(product) {
			view.product = product;
			redraw();
		}

		// ---- What each button does ------------------------------------------------------------

		// The files below add their own, and what each form does when it is sent.
		var forms = {};
		var acts = {
			again: function () {
				if (view.again) view.again();
			},
			leave: function () {
				flush().then(goBack, goBack);
			},
		};

		function goBack() {
			if (Object.keys(view.waiting || {}).length) return;
			if ((view.clashes || []).length) return lookAtClashes();
			if (scope.history.length > 1 && view.name === "product" && /pim-home\/products/.test(String(frappe.route_history && (frappe.route_history.slice(-2)[0] || []).join("/")))) {
				return scope.history.back();
			}
			go();
		}

		function reload() {
			return call("product", { name: view.id }).then(took_product, said);
		}

		{% include "cetech_pim/pim/page/pim_home/pim_home_shared_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_list_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_add_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_product_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_versions_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_codes_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_pictures_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_words_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_review_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_saving_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_ai_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_refine_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_path_acts.js" %}
		{% include "cetech_pim/pim/page/pim_home/pim_home_shop_acts.js" %}

		el.addEventListener("click", function (event) {
			var link = event.target.closest("[data-go]");
			if (link) {
				if (event.metaKey || event.ctrlKey || event.button) return;
				event.preventDefault();
				if (link.dataset.go === "home") return go();
				if (link.dataset.go === "product") {
					if (link.dataset.words) frappe.route_options = { pim_words: link.dataset.words };
					return link.dataset.part ? go("product", link.dataset.name, link.dataset.part) : go("product", link.dataset.name);
				}
				if (link.dataset.go === "photos" && link.dataset.name) return go("photos", link.dataset.name);
				if (link.dataset.stage) frappe.route_options = { pim_stage: link.dataset.stage };
				return go(link.dataset.go);
			}
			var button = event.target.closest("button[data-act]");
			if (button && acts[button.dataset.act]) {
				event.preventDefault();
				acts[button.dataset.act](button);
			}
			var menu = el.querySelector(".pim-menu-list:not([hidden])");
			if (menu && !event.target.closest(".pim-menu")) menu.hidden = true;
		});

		el.addEventListener("submit", function (event) {
			event.preventDefault();
			if (forms[event.target.dataset.form]) forms[event.target.dataset.form](event.target);
		});

		el.addEventListener("change", function (event) {
			var box = event.target;
			if (box.dataset.act === "tick") {
				if (box.checked) {
					view.chosen[box.dataset.code] =
						view.rows.filter(function (row) {
							return row.code === box.dataset.code;
						})[0].kind || {};
				} else delete view.chosen[box.dataset.code];
				var bring = el.querySelector('[data-act="bring"]');
				var ticked = Object.keys(view.chosen).length;
				bring.disabled = !ticked;
				bring.textContent = bringWords(ticked);
				// A kind the person chose stays. Only an empty box, or an earlier offer, follows the ticks.
				if (!view.family || view.family_offered) {
					var offer = kindOf(view.chosen);
					view.family = offer ? offer.value : "";
					view.family_label = offer ? offer.label : "";
					view.family_offered = !!offer;
					el.querySelector("[data-kind-box]").innerHTML = itemsKindHtml(view);
				}
				return;
			}
			if (box.dataset.act === "item-group") {
				view.group = box.value;
				view.chosen = {};
				var group = view.groups.filter(function (row) {
					return row.name === box.value;
				})[0];
				// The kind of product whose items ERPNext keeps in this group.
				view.family = (group && group.family) || "";
				view.family_label = (group && group.family_name) || "";
				view.family_offered = !!view.family;
				askItems(0);
				return;
			}
			if (box.dataset.act === "photo") {
				if (box.files && box.files[0]) sendPhoto(box.files[0], box.dataset.slot);
				return;
			}
			if (box.id === "pim-pack-barcode") return void keepBarcode(box);
			if (box.closest('[data-form="measures"]')) {
				view.figures = measuredIn(box.form);
				Object.assign(view.page.measures, view.figures);
				return;
			}
			if (box.dataset.act === "item-barcode") {
				view.barcodes = view.barcodes || {};
				view.barcodes[box.dataset.label] = box.value.trim();
				return;
			}
			if (box.dataset.act === "voice-file") {
				if (box.files && box.files[0]) sendVoice(box.files[0], view.page.voice.most_seconds);
				return;
			}
			if (box.dataset.act === "voice-words") {
				view.page.voice.words = box.value;
				view.wording = call(VOICE + "save_words", { check_in: view.page.name, words: box.value }).then(function () {
					saved(t("Saved"));
				}, said);
				return;
			}
			if (view.name === "photos" && (box.name === "product_name" || box.name === "manufacturer_model")) {
				view.form[box.name] = box.value.trim();
				call(CHECK_IN + "same", {
					product_name: view.form.product_name,
					manufacturer_model: view.form.manufacturer_model,
					barcode: (view.page.measures && view.page.measures.barcode) || view.page.read.barcode || "",
				}).then(function (rows) {
					if (view.name !== "photos" || JSON.stringify(rows) === JSON.stringify(view.page.same)) return;
					view.page.same = rows;
					// Drawing the page again would close a list somebody has just opened; choosing from it draws the page.
					if (el.querySelector("dialog[open]")) return;
					keepPlace(function () {
						draw(photosHtml(view));
					});
				}, said);
				return;
			}
			if (box.dataset.act === "files") {
				var files = [].slice.call(box.files || []);
				if (!files.length) return;
				if (view.name === "add") {
					view.files = view.files.concat(
						files.map(function (file) {
							return { file: file, preview: scope.URL.createObjectURL(file) };
						})
					);
					var name = el.querySelector("#pim-new-name").value;
					draw(addHtml(view));
					el.querySelector("#pim-new-name").value = name;
					return;
				}
				saved(t("Adding pictures…"));
				return void addPictures(files, view.id, hasMain(view.product), function (at, all) {
					saved(t("Adding picture {0} of {1}…", [at, all]));
				})
					.then(reload)
					.then(function () {
						saved(t("Saved"));
					});
			}
			if (box.dataset.act === "shop-mode") {
				var modes = {};
				modes[box.dataset.group] = box.value;
				keepFocus(box, chooseForShop(box.dataset.surface, modes));
			} else if (box.dataset.act === "shop-file") {
				keepFocus(box, chooseForShop(box.dataset.surface, { chosen: JSON.stringify(shopOrder(view.product.shops, box.dataset.surface, box.dataset.file, box.checked ? "on" : "off")) }));
			} else if (box.dataset.act === "share-file") {
				saved(t("Saving…"));
				keepFocus(
					box,
					call(SHOPS + "set_shared", { product_media: box.dataset.file, shared: box.checked ? 1 : 0 }).then(function (product) {
						took_product(product);
						saved(t("Saved"));
					}, redraw)
				);
			} else if (box.dataset.act === "sold-as") {
				view.sold_as = box.value;
			} else if (box.dataset.act === "place") {
				box.disabled = true;
				call("set_place", { name: view.id, surface: box.dataset.surface, on: box.checked ? 1 : 0 }).then(
					function (product) {
						took_product(product);
						saved(t("Saved"));
					},
					redraw
				);
			} else if (box.dataset.price) {
				savePrice(box);
			} else if (box.dataset.measure) {
				measure(box.dataset.box.split(".")[1]);
			} else if (box.dataset.unitOf) {
				measure(box.dataset.unitOf);
			} else if (box.dataset.local) {
				saveLocal(box.dataset.local, box.value);
			} else if (box.dataset.box) {
				change(box.dataset.box, box.value).catch(said);
			}
		});

		// The count under a box follows the typing.
		el.addEventListener("input", function (event) {
			var under = event.target.nextElementSibling;
			if (!under || !under.dataset || !under.dataset.most) return;
			var now = editors().counter(editors().count(event.target.value), 0, Number(under.dataset.most));
			under.textContent = now.text;
			under.className = "pim-length " + now.tone;
		});

		el.addEventListener("keydown", function (event) {
			if (event.key === "Enter" && event.target.dataset.typed) {
				event.preventDefault();
				acts.typed({ dataset: { attribute: event.target.dataset.typed } });
			}
			if (event.key === "Escape") {
				var menu = el.querySelector(".pim-menu-list:not([hidden])");
				if (menu) {
					menu.hidden = true;
					menu.previousElementSibling.focus();
				}
			}
		});

		scope.addEventListener("beforeunload", function (event) {
			if (view.name === "product" && (view.saving || Object.keys(view.waiting).length || view.clashes.length)) event.preventDefault();
		});

		return { show: show };
	}

	return {
		start: start,
		esc: esc,
		readNumber: readNumber,
		boxValues: boxValues,
		clashesHtml: clashesHtml,
		takeBoxes: takeBoxes,
		refused: refused,
		combinations: combinations,
		shopOrder: shopOrder,
		goesWithOrder: goesWithOrder,
		newVersions: newVersions,
		missingDimensions: missingDimensions,
		parts: parts,
		firstNeeded: firstNeeded,
		homeHtml: homeHtml,
		productsHtml: productsHtml,
		addHtml: addHtml,
		twinsHtml: twinsHtml,
		partBody: partBody,
		productHtml: productHtml,
		googleHtml: googleHtml,
		googleListHtml: googleListHtml,
		nextHtml: nextHtml,
		detailHtml: detailHtml,
		localHtml: localHtml,
		wordsRowsFor: wordsRowsFor,
		wordsOptionsHtml: wordsOptionsHtml,
		wordsSheetTitle: wordsSheetTitle,
		wordsForHtml: wordsForHtml,
		itemsHtml: itemsHtml,
		packsHtml: packsHtml,
		drawingHtml: drawingHtml,
		whiteHtml: whiteHtml,
		voiceHtml: voiceHtml,
		pictureStrip: pictureStrip,
		pictureOrder: pictureOrder,
		photosHtml: photosHtml,
		wholeBarcode: wholeBarcode,
		addVersionsHtml: addVersionsHtml,
		versionsHtml: versionsHtml,
		versionRows: versionRows,
		pendingVersions: pendingVersions,
		generalHtml: generalHtml,
		tillHtml: tillHtml,
		batchesHtml: batchesHtml,
		batchAdviceHtml: batchAdviceHtml,
		alike: alike,
		kindOf: kindOf,
		plainLetters: plainLetters,
		wishes: wishes,
		howHtml: howHtml,
		sourceTextHtml: sourceTextHtml,
		refineHtml: refineHtml,
		refineTicked: refineTicked,
		aiBanner: aiBanner,
		localAskHtml: localAskHtml,
		tipHtml: tipHtml,
		readHtml: readHtml,
		stagedHtml: stagedHtml,
		pathToDo: pathToDo,
		pathDone: pathDone,
		pathParts: pathParts,
		pathStepOf: pathStepOf,
		pathOpenAt: pathOpenAt,
		pathFirstPart: pathFirstPart,
		pathFootHtml: pathFootHtml,
		pathStepsHtml: pathStepsHtml,
	};
});
