// A product's page as four steps and a review (D81): where you are, what to do here, one way back
// and one way on. Included in pim_home.js, which holds the names used here and says how the page is
// put together.
//
// The steps are the owner's: check photos and documents, set up the product for sale, prepare a shop
// and market, choose and check pictures, and after them review and publish. Each shows the parts of
// the page that belong to it, and those parts are the same ones the page had before the steps:
// nothing here saves, checks or refuses anything. `view.step` is the step on the screen. While it is
// empty the page is drawn as it was before.

// Which parts of the page each step holds, in the order a person does them.
var PATH_PARTS = {
	source: ["photos"],
	general: ["name", "basics", "details", "versions", "packs", "prices"],
	// Step 3 is drawn by pim_home_shop.js: one shop and market at a time. These two are folded under it.
	words: ["places", "goes_with"],
	pictures: ["pictures", "shops"],
	publish: [],
};
var PATH_ORDER = ["source", "general", "words", "pictures", "publish"];

function pathOn(view) {
	return Boolean(view && view.step && view.product && view.product.path);
}

function pathStepOf(key) {
	if (key === "general") return "general";
	if (key === "source") return "source";
	if (key === "more") return "publish";
	if (["words", "dest", "phrases", "copy", "delivery"].indexOf(key) !== -1) return "words";
	for (var at = 0; at < PATH_ORDER.length; at++) {
		if (PATH_PARTS[PATH_ORDER[at]].indexOf(key) !== -1) return PATH_ORDER[at];
	}
	return "";
}

function pathStep(view, key) {
	return view.product.path.steps.filter(function (step) {
		return step.key === key;
	})[0];
}

function pathAbout(key) {
	return {
		source: t("Add every photo you took of the product and its papers. Then put what the pack and the papers say into one text and check it. Everything after this is written from that text."),
		general: t("Say what the product is and how it is sold: its name, category and details, its versions and stock items, its packs and its price. This is the same in every shop. Finishing it gives each version its company SKU, and the till can sell it."),
		words: t("Choose the shop you are preparing. Then write what its customers read, in its language, and look at how it is delivered there. Do it again for each other shop, country or language."),
		pictures: t("Choose the main picture and the order, say what each picture shows, and say which shop shows which."),
		publish: t("A second person checks it and a PIM Manager approves it. Then each shop it is sold in gets it, and this page says how it went for each one."),
	}[key];
}

// How a step is called where its number matters: "Step 2 of 4", and no number for the review.
function pathNumber(step) {
	return step.number ? t("Step {0} of {1}", [step.number, step.of]) : t("After the four steps");
}

function pathName(step) {
	return step.number ? t("Step {0}: {1}", [step.number, step.title]) : step.title;
}

// The parts of one stage, as `parts` gives them, with the two that exist only in a stage.
function pathParts(view, key) {
	var p = view.product;
	var all = {};
	parts(p, view.prices, view.ai, view.packs).forEach(function (part) {
		all[part.key] = part;
	});
	return PATH_PARTS[key]
		.map(function (name) {
			if (name === "photos") {
				return {
					key: "photos",
					title: t("Photos and documents"),
					left: p.pictures.length ? [] : [{ part: "photos" }],
					later: [],
					tips: 0,
					summary: [count(p.pictures.length, "photo", "photos"), p.documents.length ? count(p.documents.length, "document", "documents") : ""].filter(Boolean).join(", "),
				};
			}
			if (name === "name") return { key: "name", title: t("Name"), left: [], later: [], tips: 0, summary: p.product_name };
			// In Step 4 the part about the shops is first of all about the shop that was chosen.
			if (name === "shops" && all.shops && picturesShop(view)) return Object.assign({}, all.shops, { title: t("What {0} shows", [picturesShop(view).shopName]) });
			return all[name];
		})
		.filter(Boolean);
}

function pathText(p, box) {
	var text = p.text || {};
	var value = box === "short" ? text.short_description || text.short_html : box === "long" ? text.long_description || text.long_html : text[box];
	return Boolean(String(value || "").replace(/<[^>]*>/g, "").trim());
}

// What a person does in a stage, each line done or not. A line with `maybe` is never needed.
// `facts`: only what the product's own record says, for the row of steps and for "Review and
// publish". Without it Step 3 lists the work for the shop that is on the page.
function pathToDo(view, key, facts) {
	var p = view.product;
	var rows = [];
	// `maybe` is true for what is done only where it applies, and "advice" for what is advised.
	function add(text, done, part, maybe) {
		// Any other word given as `maybe` is what the line says instead of "if it applies".
		var row = { text: text, done: Boolean(done), part: part || "", maybe: Boolean(maybe), advice: maybe === "advice", note: typeof maybe === "string" && maybe !== "advice" ? maybe : "" };
		rows.push(row);
		return row;
	}
	function needed(part) {
		return needs(p.left, part).concat(needs(p.later, part));
	}
	function others(part, skip) {
		needed(part).forEach(function (row) {
			if (!skip || !skip.test(row.text)) add(row.text, false, part);
		});
	}
	if (key === "source") {
		var s = view.source || {};
		add(t("Add the photos of the product"), p.pictures.length, "photos");
		add(t("Add its documents, if it came with any"), p.documents.length, "photos", true);
		add(t("Put what the pack and the documents say into one text"), s.name, "source");
		add(t("Read that text and press “I have checked this text”"), s.checked, "source");
	} else if (key === "general") {
		var general = p.general || {};
		add(t("Give it the name staff see"), p.product_name, "name");
		add(t("Choose its category"), p.primary_category, "basics");
		others("basics", /^Choose a category$/);
		if (p.details.length) add(t("Fill in the details marked as needed"), !needs(p.left, "details").length, "details");
		// The shop of a new stock item is asked for in the same part, and is a line of its own.
		// Its box stands under the versions, so it is asked for once there are some: before that the sizes or
		// colours come first.
		var shopLine = p.makes_items && !p.versions.length && (p.shop_needed || p.shop_chosen);
		var versionsFirst = shopLine && p.differs_by.length && (missingDimensions(p.differs_by, view.chosen).length || !newVersions(p.differs_by, view.chosen, p.versions).length);
		function addShop() {
			add(t("Choose the shop or business that sells it"), p.shop_chosen, "versions");
		}
		if (shopLine && !versionsFirst) addShop();
		// What is filled in under the versions is saved by the press that ends the step, so it is not
		// asked for again before it. The product's own record does not have it yet. Where customers wait
		// for the stock item it is asked for by itself: that press may be days away.
		var filled = !facts && !askedNeedsItem(p) && !p.versions.length && general.can_press && !general.done && pendingVersions(view).length && !versionsLack(view).length;
		var versions = needed("versions");
		if (versions.length && !filled) others("versions");
		else add(p.differs_by.length ? t("Add the versions you sell, each with its stock item") : t("Link it to its stock item"), p.versions.length, "versions", filled ? t("saved when you finish") : false);
		if (versionsFirst) addShop();
		if (view.packs && view.packs.rows.length) add(t("Give the packed size and weight"), filledPacks(view.packs) >= view.packs.rows.length, "packs", true);
		if (view.prices && view.prices.rows.length) add(t("Give it its selling price"), !unpriced(view.prices), "prices", true);
		var owner = null;
		if (general.owner_needed) owner = add(t("Say which business owns the goods"), false, "general");
		if (general.done || general.can_press) add(t("Finish general details: each version gets its company SKU"), general.done, "general").ends = true;
		// Customers wait for it, and nothing is bought before it has its stock item: what that needs comes
		// first. The rest may have to wait until the goods are in somebody's hands.
		if (askedNeedsItem(p)) rows = askedFirst(rows, owner);
	} else if (key === "words") {
		if (facts) wordsFactsToDo(view, add, others);
		else {
			// Whoever checks these words has one thing to do here. It is said first.
			if (view.local && view.local.can_approve) add(t("Read these words, then approve them or send them back"), false, "check");
			if (view.local && view.local.can_confirm) add(t("Read these words again: are they still right on the new main text?"), false, "check");
			// With the product's own words done and no shop at hand, nothing is asked for: a shop
			// may still get words of its own. The list then agrees with the row of steps.
			if (!shopAt(view) && pathDone(view, "words")) {
				wordsFactsToDo(view, add, others);
				add(t("Give one shop words and search phrases of its own"), false, "dest", "advice");
			} else shopToDo(view, add, others);
		}
	} else if (key === "pictures") {
		picturesToDo(view, add, others);
	} else if (key === "publish") {
		publishToDo(view, add);
	}
	return rows;
}

// Whether everything a stage needs is done. What is marked `maybe` never counts.
function pathDone(view, key) {
	return pathToDo(view, key, true).every(function (row) {
		return row.done || row.maybe;
	});
}

// ---- The whole way, and the steps of the product ---------------------------------------------

// Where this page stands on the whole way, and the steps of this product, drawn by the piece both
// apps share (public/js/pim_journey.js). Without it the card of the step still says where one is.
function wayHtml() {
	return root.pimJourney ? root.pimJourney.strip("product") : "";
}

function pathRows(view) {
	var at = view.product.path.at;
	return view.product.path.steps.map(function (step) {
		var done = pathDone(view, step.key);
		var before = PATH_ORDER.indexOf(step.key) < PATH_ORDER.indexOf(at);
		// A step is "Done" once a person has gone on from it with nothing left open. Until then it is
		// not, however much is filled in already: the first photo is the main picture by itself, and
		// nobody has looked at it in Step 4 yet.
		var state = done && (before || step.key === "publish") ? "done" : step.key === at ? "here" : before ? "open" : "todo";
		// The step it was sent back about is not "Done" until the product is sent again.
		// Words for a shop that came back make it the same for Step 3, for whoever puts them right.
		var back = (view.product.sent_back && view.product.sent_back.step === step.key) || (step.key === "words" && view.step === "words" && wordsCameBack(view.local));
		if (back) state = "open";
		var words = { done: t("Done"), here: t("The product is here"), open: t("Something is still open"), todo: done ? t("Still to look at") : t("Not started") }[state];
		return {
			key: step.key,
			label: step.title,
			number: step.number || "",
			state: state,
			shown: step.key === view.step,
			note: step.number ? t("Step {0} · {1}", [step.number, back ? t("Sent back: put this right") : words]) : words,
		};
	});
}

function pathStepsHtml(view) {
	if (!root.pimJourney) return "";
	return root.pimJourney.steps(pathRows(view), { act: "path-go", label: t("The steps of this product") });
}

function pathToDoHtml(view, key) {
	var p = view.product;
	return (
		'<ul class="pim-todo">' +
		pathToDo(view, key)
			.map(function (row) {
				var text =
					// A line that names a step only shows it: looking is always allowed.
					row.part && (row.part.indexOf("step:") === 0 || row.part === "check" || (!row.done && (p.can_edit || (key === "words" && shopMayWrite(view)))))
						? '<button type="button" class="pim-btn link" data-act="path-do" data-part="' + esc(row.part) + '">' + esc(row.text) + "</button>"
						: "<span>" + esc(row.text) + "</span>";
				var mark = row.done
					? '<span class="pim-todo-mark done" aria-hidden="true">' + icon("tick") + "</span>"
					: '<span class="pim-todo-mark" aria-hidden="true"></span>';
				var note = row.done ? t("done") : row.note ? row.note : row.advice ? t("advised") : row.maybe ? t("if it applies") : t("to do");
				return '<li class="' + (row.done ? "done" : row.maybe ? "maybe" : "todo") + '">' + mark + text + '<span class="pim-todo-state">' + esc(note) + "</span></li>";
			})
			.join("") +
		"</ul>"
	);
}

// The card at the head of a step: which one it is, what it is for, and what is done in it.
function pathStageHtml(view) {
	var step = pathStep(view, view.step);
	var at = view.product.path.at;
	var html = '<section class="pim-card pim-stage" data-stage="' + esc(step.key) + '">';
	html += '<p class="pim-stage-eyebrow">' + esc(t("Prepare product")) + " · " + esc(pathNumber(step)) + "</p>";
	html += '<h2 class="pim-stage-title" tabindex="-1">' + esc(step.title) + "</h2>";
	html += "<p>" + esc(pathAbout(step.key)) + "</p>";
	// Not where the page itself opened this step: to have the goods photographed, or because it was
	// sent back about this step. Nobody is looking back there.
	var ledHere = (step.key === "source" && askedForPhotos(view.product)) || (sentBackStep(view) || {}).key === step.key;
	if (step.key !== at && view.product.can_edit && !ledHere) {
		var where = pathStep(view, at);
		html +=
			'<p class="pim-stage-where">' +
			esc(
				PATH_ORDER.indexOf(step.key) < PATH_ORDER.indexOf(at)
					? t("You are looking back. This product has reached {0}.", [pathName(where)])
					: t("You are looking ahead. This product is still at {0}.", [pathName(where)])
			) +
			' <button type="button" class="pim-btn link" data-act="path-go" data-step="' +
			esc(at) +
			'">' +
			esc(t("Return to {0}", [where.title])) +
			"</button></p>";
	}
	// Step 3 asks its first question here, and keeps the answer here. Step 4 says whose pictures
	// these are, and "Review and publish" asks its one question before the list of how far it is.
	if (step.key === "words") html += shopChoiceHtml(view);
	if (step.key === "pictures") html += picturesForHtml(view);
	if (step.key === "publish") html += publishActHtml(view);
	html += '<h3 class="pim-stage-list">' + esc(step.key === "publish" ? t("How far it is") : view.product.can_edit || (step.key === "words" && shopMayWrite(view)) ? t("What to do in this step") : t("What this step holds")) + "</h3>";
	return html + pathToDoHtml(view, step.key) + "</section>";
}

// The way on from a step: what the button says and does, what is said under it, and a plain second
// button where a person may leave the step as it is. Which button of the page is the dark one is
// decided in pim_home_main.js: this one, unless the step's task has a button of its own.
function pathWay(view) {
	var p = view.product;
	var after = pathStep(view, PATH_ORDER[PATH_ORDER.indexOf(view.step) + 1]);
	if (!after) return null;
	var go = 'data-act="path-next" data-step="' + esc(after.key) + '"';
	if (!p.can_edit && !(view.step === "words" && shopMayWrite(view))) {
		var look = { label: t("Look at {0}", [pathName(after)]), does: go, says: t("Nothing changes when you press it. It shows you the next step.") };
		if (!p.can_pass || view.step === "pictures") return look;
		// Whoever checks or approves reads along here; their question is on the last page.
		return { label: t("Go to Review and publish"), does: 'data-act="path-next" data-step="publish"', by: look, says: t("Nothing changes when you press it. You check or approve the product there.") };
	}
	// Everything was done before, and somebody came back to change a thing: the product goes for review
	// from here, and not through the steps after this one.
	var back = p.can_edit && view.step !== "pictures" && p.path.at === "publish" && !publishOpenCount(view) ? { label: t("Go to Review and publish"), does: 'data-act="path-next" data-step="publish"', says: t("Every step is done. Look it over there and send it for review.") } : null;
	if (view.step === "source") {
		if (askedNotHere(view)) {
			return {
				label: t("The goods are not here yet: go to Step 2"),
				does: go,
				by: view.open === "photos" ? null : { label: t("Add the photos of the product"), does: 'data-act="path-need" data-part="photos"' },
				says: t("Step 1 stays open. Add the photos and the papers when the goods come."),
			};
		}
		if (!p.pictures.length && view.open !== "photos") {
			return { label: t("Next: {0}", [t("Add the photos of the product")]), does: 'data-act="path-need" data-part="photos"', by: { label: t("Continue without photos"), does: go }, says: t("Everything after this is written from the photos and the papers. You can also go on and come back.") };
		}
		if (view.source && view.source.checked && p.pictures.length) {
			if (back) return Object.assign({ by: { label: t("Continue to general details"), does: go } }, back);
			return { label: t("Continue to general details"), does: go, says: t("Step 2 is where you say what the product is and how it is sold. The checked text stays beside you there.") };
		}
		return {
			label: view.source && view.source.checked ? t("Continue without photos") : t("Continue without a checked text"),
			does: go,
			says: t("Better: do what is open above first. The next steps, and the AI, are written from it. You can also go on and come back."),
		};
	}
	// Step 3 begins with a question, and the answer is the task: the way on only passes it by.
	var dest = view.step === "words" ? shopAt(view) : null;
	if (view.step === "words" && !(dest && dest.known) && !(!dest && pathDone(view, "words"))) {
		return {
			label: dest ? t("Go to pictures without choosing a market") : t("Go to pictures without choosing a shop"),
			does: go,
			says: dest ? t("Choose the market and language above first. You can also go on and come back.") : t("Choose the shop and its market above first. You can also go on and come back."),
		};
	}
	var on = {
		general: { label: t("Continue to a shop and market"), does: go },
		words: { label: t("Continue to pictures"), does: go },
		pictures: { label: t("Continue to review and publish"), does: go },
	}[view.step];
	if (view.step === "words" && !p.can_edit) {
		// The product itself is with a checker or approved: only this shop's words are open here, and
		// what comes after them is on the last page, not in the steps.
		on = { label: t("Go to Review and publish"), does: 'data-act="path-next" data-step="publish"', says: t("The product itself is not changed here. How far it is, and what waits for you, is on the last page.") };
	}
	if (view.step === "words" && view.local) {
		// Whoever has just answered these words goes on to what waits next; these are done with.
		if (view.words_answered && view.words_answered === view.local.name) {
			return Object.assign({ by: { label: on.label, does: on.does } }, view.after ? { label: afterWords(view.after), does: afterGo(view.after), says: t("Your answer is saved.") } : { label: leaveWords(view), does: 'data-act="leave"', says: t("Your answer is saved. Nothing else waits for your check.") });
		}
		// Sent. On a product that is not open here, what is left is another set of its words, or nothing.
		if (view.local.own && !p.can_edit) {
			var words = publishWordsNext(view);
			if (words) {
				return {
					label: t("Next: Open the words for {0} ({1})", [words.shop.label, words.text.label]),
					does: 'data-act="publish-words" ' + publishWordsWhere(words),
					by: on,
					says: t("A PIM Manager reads these words next. Those others are not sent yet."),
				};
			}
			return { label: leaveWords(view), does: 'data-act="leave"', by: on, says: t("A PIM Manager reads these words next. If something has to change, they come back to My Work with the reason.") };
		}
	}
	if (view.step === "words" && view.local && (view.local.can_approve || view.local.can_confirm)) {
		on.says = view.local.can_approve ? t("These words wait for you: approve them or send them back, above. Going on changes nothing.") : t("These words wait for you: say that they are still right or send them back, above. Going on changes nothing.");
		return on;
	}
	var press = view.step === "general" && p.general && p.general.can_press && !p.general.done;
	var open = mainNeeds(view);
	if (open.length) {
		// Where something is still open, the way on is the first of it, by its own words.
		return {
			label: t("Next: {0}", [open[0].text]),
			does: 'data-act="path-need" data-part="' + esc(open[0].part) + '"',
			by: press ? null : on,
			says:
				(open.length > 1 ? t("{0} things are still open in this step. They are listed at the top.", [open.length]) : t("It is the last thing this step needs.")) +
				" " +
				(press ? t("After that you finish general details here.") : t("You can also go on and come back.")),
		};
	}
	if (view.step === "words" && shopSends(view)) {
		return {
			label: view.local.sent_back_reason ? t("Send these words for checking again") : t("Send these words for checking"),
			does: 'data-act="local-send"',
			by: on,
			says: t("A PIM Manager reads them next. Customers see them only after they are approved."),
		};
	}
	if (press) {
		// While the press is on its way the button stays taken, also when the page is drawn again.
		return {
			label: t("Finish general details"),
			does: 'data-act="details-done"',
			busy: view.finishing,
			says: t("One press: each version gets its company SKU, the till can sell it once it has a price and stock, and Step 3 opens. No online shop has it yet. You can come back and change these details."),
		};
	}
	if (back) return Object.assign({ by: { label: on.label, does: on.does } }, back);
	on.says = {
		general: p.general && p.general.done ? t("General details are finished. Step 3 is where you choose a shop and write what its customers read.") : t("Step 3 is where you choose a shop and write what its customers read."),
		words: on.says || t("Step 4 is where you choose the pictures {0} shows.", [(dest && dest.shopName) || t("each shop")]),
		pictures: t("Nothing is sent to anyone yet. The next page shows what is still open, and the button that sends it for review."),
	}[view.step];
	return on;
}

// The foot of a step: one way back, the way on, and a sentence on what the way on does.
function pathFootHtml(view) {
	var at = PATH_ORDER.indexOf(view.step);
	var before = at > 0 ? pathStep(view, PATH_ORDER[at - 1]) : null;
	var way = pathWay(view);
	var html = '<footer class="pim-stage-foot"><div class="pim-stage-ways">';
	html += before
		? '<button type="button" class="pim-btn pim-stage-back" data-act="path-go" data-step="' + esc(before.key) + '">' + esc(t("Back to {0}", [pathName(before)])) + "</button>"
		: '<button type="button" class="pim-btn pim-stage-back" data-act="leave">' + esc(leaveWords(view)) + "</button>";
	if (way) {
		html += '<div class="pim-stage-onward">';
		if (way.by) html += '<button type="button" class="pim-btn big pim-stage-by" ' + way.by.does + ">" + esc(way.by.label) + "</button>";
		html += '<button type="button" class="pim-btn big pim-stage-on' + (way.busy ? ' busy" disabled ' : '" ') + way.does + ">" + esc(way.label) + icon("right") + "</button></div>";
	}
	html += "</div>";
	if (way && way.says) html += '<p class="pim-help pim-stage-says">' + esc(way.says) + "</p>";
	return html + "</footer>";
}

// ---- What each stage shows ---------------------------------------------------------------

// The button under an open part opens the next one. It does not say "Next": that word is the dark
// button's alone, and two of them on one screen are two ways forward to choose from.
function pathPartsHtml(view) {
	var list = pathParts(view, view.step);
	return list
		.map(function (part, at) {
			var open = view.open === part.key;
			var next = list[at + 1];
			return (
				'<section class="pim-part" data-key="' +
				part.key +
				'">' +
				partHead(part, open) +
				'<div class="pim-part-body"' +
				(open ? "" : " hidden") +
				">" +
				(open
					? partBody(view, part.key) +
						(next
							? '<div class="pim-part-foot"><button class="pim-btn" data-act="path-part" data-part="' + esc(next.key) + '">' + esc(t("Also in this step: {0}", [next.title])) + icon("down") + "</button></div>"
							: "")
					: "") +
				"</div></section>"
			);
		})
		.join("");
}

// The papers of a product, in Stage 1: what is there, and one more.
function papersHtml(p) {
	var kinds = (p.path && p.path.paper_kinds) || [];
	var html = '<div class="pim-papers"><span class="pim-label">' + esc(t("Documents")) + "</span>";
	html += p.documents.length
		? '<ul class="pim-lines">' +
			p.documents
				.map(function (row) {
					return "<li>" + esc(row.label || row.asset_name || row.name) + (row.kind ? ' <span class="pim-muted">' + esc(row.kind) + "</span>" : "") + "</li>";
				})
				.join("") +
			"</ul>"
		: '<p class="pim-muted">' + esc(t("No documents yet. A manual, a datasheet or a certificate is added here as a PDF.")) + "</p>";
	if (p.can_edit && kinds.length) {
		html +=
			'<div class="pim-paper-add"><label for="pim-paper-kind" class="pim-muted">' +
			esc(t("What kind of document is it?")) +
			'</label><select id="pim-paper-kind">' +
			kinds
				.map(function (kind) {
					return '<option value="' + esc(kind.name) + '">' + esc(kind.role_name) + "</option>";
				})
				.join("") +
			'</select><label class="pim-btn">' +
			icon("plus") +
			esc(t("Add a document (PDF)")) +
			'<input class="pim-file" type="file" accept="application/pdf" data-act="paper"></label></div>';
	}
	return html + "</div>";
}

function photosBody(view) {
	var p = view.product;
	return (
		pictureStrip(p, true) +
		(p.can_edit
			? '<p class="pim-help">' + esc(t("Add every photo: the product from each side, each way it is packed, its label and its plate. Step 4 is where you choose which of them the shops show.")) + "</p>"
			: "") +
		papersHtml(p)
	);
}

// "What the pack and papers say" in Stage 1, where it is made. Shown even before anything was read.
function pathSourceHtml(view) {
	if (!view.source) return '<section class="pim-card pim-source"><h2>' + esc(t("What the pack and papers say")) + '</h2><p class="pim-muted">' + esc(t("Loading…")) + "</p></section>";
	var open = Object.assign({}, view, { opened: Object.assign({}, view.opened, { source: true }) });
	if (sourceShown(view)) return sourceTextHtml(open);
	var s = view.source;
	return (
		'<section class="pim-card pim-source" data-key="source"><h2>' +
		esc(t("What the pack and papers say")) +
		'</h2><p class="pim-help pim-top-help">' +
		esc(t("One text of everything on the pack, the photos and the papers. Once a person has checked it, the later steps and the AI work from it.")) +
		"</p>" +
		(s.can_change
			? '<p class="pim-muted">' +
				esc(s.reads ? t("Add the photos and papers first. Then they can be read here.") : t("The AI is not switched on here, so the photos cannot be read for you. Type what the pack says yourself.")) +
				"</p>" +
				sourceButtons(s)
			: '<p class="pim-muted">' + esc(t("There is no text yet. A PIM Editor makes it.")) + "</p>") +
		"</section>"
	);
}

// The checked text of Stage 1, beside the boxes of the stages that are written from it.
function pathBesideHtml(view) {
	var s = view.source;
	var html = '<section class="pim-beside"><h2>' + esc(t("From Step 1: what the pack and papers say")) + "</h2>";
	if (!s) html += '<p class="pim-muted">' + esc(t("Loading…")) + "</p>";
	else if (!s.name) {
		html +=
			'<p class="pim-muted">' +
			esc(t("There is no checked text yet. It is made in Step 1.")) +
			'</p><button type="button" class="pim-btn small" data-act="path-go" data-step="source">' +
			esc(t("Back to photos and documents")) +
			"</button>";
	} else {
		html +=
			'<p class="pim-source-state">' +
			esc(s.checked ? t("Checked by {0} on {1}.", [s.checked_by, s.checked_day]) : t("Nobody has checked this text yet. It is checked in Step 1.")) +
			'</p><div class="pim-formatted pim-source-text pim-beside-text" tabindex="0">' +
			s.html +
			"</div>";
	}
	return html + "</section>";
}

function pathWhoHtml(view) {
	return (
		'<section class="pim-beside pim-who"><h2>' +
		esc(t("Who does what")) +
		"</h2><ul><li>" +
		esc(t("Steps 1 to 4: a PIM Editor.")) +
		"</li><li>" +
		esc(t("Review and publish: a second person checks it, then a PIM Manager approves it.")) +
		"</li></ul></section>"
	);
}

// A stage for somebody who only reads: the same things, without boxes.
function pathReadHtml(view) {
	var p = view.product;
	var key = view.step;
	if (key === "source") {
		return '<section class="pim-part pim-read">' + (p.pictures.length ? pictureStrip(p) : '<p class="pim-muted">' + esc(t("No pictures.")) + "</p>") + papersHtml(p) + "</section>" + pathSourceHtml(view);
	}
	if (key === "general") return readFactsHtml(view) + readStockHtml(view) + generalHtml(view);
	if (key === "words") return readPageHtml(view, true) + shopStepHtml(view) + readPlacesHtml(view) + readGoesHtml(view);
	if (key === "pictures") {
		return '<section class="pim-part pim-read">' + (p.pictures.length ? pictureStrip(p) : '<p class="pim-muted">' + esc(t("No pictures.")) + "</p>") + "</section>" + readShopsHtml(view);
	}
	return sourceTextHtml(view) + readHtml(view) + generalHtml(view);
}

function pathStageBody(view) {
	var p = view.product;
	var key = view.step;
	var html = "";
	// Words for a shop are also written on a product that is approved: a second shop or market.
	if (key === "words" && (shopMayWrite(view) || view.local)) {
		return html + (p.can_edit ? aiBanner(view) : readPageHtml(view, true)) + shopStepHtml(view) + (p.can_edit ? pathPartsHtml(view) : readPlacesHtml(view) + readGoesHtml(view));
	}
	if (key === "publish") return html + publishBodyHtml(view);
	if (!p.can_edit) return html + pathReadHtml(view);
	if (key === "source") return html + pathPartsHtml(view) + pathSourceHtml(view);
	if (key === "general") return html + aiBanner(view) + pathPartsHtml(view) + batchesHtml(p) + generalHtml(view);
	return html + pathPartsHtml(view);
}

// What Step 1 gave, at the head of Step 2: one line, there for as long as the text is checked, so
// that a refresh and a later visit say the same as the moment after the press.
function pathCheckedHtml(view) {
	var s = view.source;
	if (!s || !s.checked) return "";
	return (
		'<div class="pim-arrived pim-receipt pim-checked-line" role="status"><strong>' +
		esc(t("The pack text is checked.")) +
		'</strong><p class="pim-receipt-line">' +
		esc([s.checked_by, s.checked_day].filter(Boolean).join(", ")) +
		" · " +
		esc(s.sent ? t("It stays beside you in every step, and the AI writes from it.") : t("It stays beside you in every step.")) +
		"</p></div>"
	);
}

// What Step 2 gave, at the head of Step 3: said once in full right after the press, and kept as one
// line with the codes and the till for as long as the product is open, so a refresh loses nothing.
function pathReceiptHtml(view) {
	var p = view.product;
	var general = p.general;
	if (!general || !general.done) {
		return (
			'<div class="pim-note pim-receipt" role="status"><strong>' +
			esc(t("General details are not finished yet.")) +
			"</strong><p>" +
			esc(t("You can prepare a shop already. The company SKU, and selling at the till, come when Step 2 is finished.")) +
			' <button type="button" class="pim-btn link" data-act="path-go" data-step="general">' +
			esc(t("Back to general details")) +
			"</button></p></div>"
		);
	}
	// {version: [{company, code}]}: the codes of each company that sells it, under its name.
	var codes = {};
	Object.keys(general.company_skus || {}).forEach(function (sku) {
		general.company_skus[sku].forEach(function (row) {
			if (!row.code) return;
			codes[row.company] = codes[row.company] || [];
			if (codes[row.company].indexOf(row.code) === -1) codes[row.company].push(row.code);
		});
	});
	var given = Object.keys(codes).map(function (company) {
		return t("{0}: {1}", [company, codes[company].join(", ")]);
	});
	var html = '<div class="pim-arrived pim-receipt" role="status"><strong>' + esc(t("General details saved. Company SKU assigned.")) + "</strong>";
	html += '<p class="pim-receipt-line">' + esc([general.done.by, general.done.on].filter(Boolean).join(", ")) + "</p>";
	given.forEach(function (line) {
		html += '<p class="pim-receipt-line">' + esc(line) + "</p>";
	});
	html += '<div data-till-line>' + pathTillLine(view) + "</div>";
	if ((view.general_said || []).length) {
		html +=
			'<details class="pim-receipt-more"><summary>' +
			esc(t("What the press did")) +
			'</summary><ul class="pim-said">' +
			view.general_said
				.map(function (line) {
					return "<li>" + esc(line) + "</li>";
				})
				.join("") +
			"</ul></details>";
	}
	return html + "</div>";
}

// The till, in one or two sentences: it can sell it, or what it still needs and who can add that.
// Unknown is said as unknown: the till is read apart from the product, and that reading can fail.
function pathTillLine(view) {
	var till = view.till;
	if (view.till_failed) return "<p>" + esc(t("The till could not be asked just now, so this page does not know whether it can sell it. Reload the page to ask again. You can keep preparing the online listing.")) + "</p>";
	if (!till) return '<p class="pim-muted">' + esc(t("Asking the till…")) + "</p>";
	if (till.none) return "<p>" + esc(till.none.text) + " " + esc(till.none.who || "") + "</p>";
	var cannot = till.rows.filter(function (row) {
		return !row.answer;
	});
	if (!cannot.length) return "<p>" + esc(till.rows.length === 1 ? t("The till can sell it now.") : t("The till can sell every version now.")) + "</p>";
	var seen = {};
	var needs = [];
	cannot.forEach(function (row) {
		row.missing.forEach(function (line) {
			if (!seen[line.text]) needs.push(line);
			seen[line.text] = true;
		});
	});
	return (
		"<p><strong>" +
		esc(cannot.length === till.rows.length ? t("The till cannot sell it yet.") : t("The till cannot sell {0} of {1} versions yet.", [cannot.length, till.rows.length])) +
		"</strong> " +
		esc(t("You can keep preparing the online listing.")) +
		'</p><ul class="pim-receipt-needs">' +
		needs
			.map(function (line) {
				return "<li>" + esc(line.text) + (line.who ? ' <span class="pim-receipt-who">' + esc(line.who) + "</span>" : "") + "</li>";
			})
			.join("") +
		"</ul>"
	);
}

// The whole page of a product, one step of it.
function stagedHtml(view) {
	var p = view.product;
	var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-act="leave">' + esc(leaveWords(view)) + "</button>";
	html += '<span class="pim-saved" role="status" aria-live="polite"></span>';
	html += '<div class="pim-menu"><button class="pim-btn" data-act="menu" aria-haspopup="true" aria-expanded="false">' + esc(t("More")) + icon("down") + '</button><div class="pim-menu-list" hidden>';
	if (p.can_give) html += '<button data-act="give">' + esc(t("Give it to someone")) + "</button>";
	html += '<a href="/desk/pim-product-model/' + encodeURIComponent(p.name) + '">' + esc(t("Open the full form")) + "</a></div></div></div>";
	html += '<div class="pim-product pim-staged" data-step="' + esc(view.step) + '"><header class="pim-head">' + headHtml(p) + "</header>";
	html += '<div class="pim-path-top">' + wayHtml() + pathStepsHtml(view) + "</div>";
	html += '<div class="pim-parts">';
	html += sentBackHtml(view);
	html += "<div data-clashes>" + clashesHtml(view.clashes) + "</div>";
	html += stoppedHtml(p);
	if (view.step !== "publish") html += askedCardHtml(p);
	// What Step 2 gave is said first in Step 3, before anything is asked.
	if (view.step === "words") html += pathReceiptHtml(view);
	// And what Step 1 gave is said first in Step 2.
	if (view.step === "general") html += pathCheckedHtml(view);
	html += pathStageHtml(view) + pathStageBody(view) + pathFootHtml(view);
	html += '</div><aside class="pim-next pim-stage-side">';
	if (["general", "words", "pictures"].indexOf(view.step) !== -1) html += pathBesideHtml(view);
	return oneDark(html + pathWhoHtml(view) + stopHtml(p) + "</aside></div>", mainButton(view));
}

// Where the page opens: the stage the address or a list asks for; else, for a product that was
// sent back about a step, that step; else the one the product reached.
function pathOpenAt(product, part) {
	if (!product.path) return "";
	return (part && pathStepOf(part)) || (product.sent_back && product.sent_back.step) || (askedForPhotos(product) ? "source" : product.path.at);
}

// The part of a stage that is open when a person arrives: the first one with something to do.
function pathFirstPart(view) {
	// Step 3 leads through its own cards; what is folded under them stays folded.
	if (!view.product.can_edit || view.step === "words") return null;
	var list = pathParts(view, view.step);
	var needed = list.filter(function (part) {
		return part.left.length || part.later.length;
	})[0];
	return (needed || list[0] || {}).key || null;
}
