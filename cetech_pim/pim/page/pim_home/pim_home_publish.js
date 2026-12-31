// Step 4 for one shop, and "Review and publish" (D81).
//
// Step 4 keeps the shop that was chosen in Step 3: its card says for which shop the pictures are
// being chosen, and that shop's own choice comes first. "Review and publish" answers four things in
// this order: what is still open in the four steps, the one thing this person does now, who has the
// product otherwise, and how far it has come in each shop. The rules are the server's and the
// buttons do what they always did (pim_home_review_acts.js): only how they are shown is decided here.

// ---- Step 4: for which shop -------------------------------------------------------------------

function picturesShop(view) {
	var at = shopAt(view);
	return at && at.shop ? at : null;
}

// The line in the card of Step 4 that says whose pictures these are.
function picturesForHtml(view) {
	var at = picturesShop(view);
	var html = '<div class="pim-shop-choice" id="pim-s4-dest"><dl class="pim-shop-answers"><div><dt>' + esc(t("Shop")) + "</dt><dd>";
	if (at) {
		html += "<strong>" + esc(at.shopName) + "</strong>";
		html += ' <button type="button" class="pim-btn link" data-act="pictures-shop-other">' + esc(t("Choose another shop in Step 3")) + "</button>";
	} else {
		html += "<strong>" + esc(t("No shop chosen")) + '</strong> <span class="pim-muted">' + esc(t("These are the shared pictures, and what each shop shows.")) + "</span>";
		html += ' <button type="button" class="pim-btn link" data-act="pictures-shop-other">' + esc(t("Choose a shop in Step 3")) + "</button>";
	}
	return html + "</dd></div></dl></div>";
}

// How many pictures a shop shows today, from the choice made for it (D42). null where not known.
function picturesShown(p, shop) {
	var row = ((p.shops || {}).rows || []).filter(function (one) {
		return one.surface === shop;
	})[0];
	return row ? row.shown.pictures.length : null;
}

// What Step 4 asks, each line done or not. `add` and `others` are pathToDo's own.
function picturesToDo(view, add, others) {
	var p = view.product;
	var at = picturesShop(view);
	add(
		t("Choose the main picture"),
		p.pictures.some(function (picture) {
			return picture.is_main;
		}),
		"pictures"
	);
	others("pictures", /^Add a main picture$/);
	if (p.pictures.length) {
		add(
			t("Say in words what each picture shows"),
			p.pictures.every(function (picture) {
				return picture.alt_text;
			}),
			"pictures",
			true
		);
	}
	if (p.refine && (p.refine.results || []).length) add(t("Look at the pictures the AI refined, and keep them or not"), false, "pictures");
	if (!(p.shops && p.shops.rows.length && p.shops.files.length)) return;
	var shown = at ? picturesShown(p, at.shop) : null;
	if (at && shown !== null) add(t("Check the pictures {0} shows", [at.shopName]), shown > 0, "shops", true);
	else add(t("Say which shop shows which pictures, where they differ"), false, "shops", true);
}

// ---- Step 3 as the product's record has it ----------------------------------------------------

// Whether Step 3 is done does not depend on which shop happens to be on the page: the product is
// sold somewhere and has a title and both descriptions. Search phrases are advice, shop by shop.
function wordsFactsToDo(view, add, others) {
	var p = view.product;
	if (p.places.length) {
		add(
			t("Choose a shop that sells it"),
			p.places.some(function (place) {
				return place.on;
			}),
			"dest"
		);
	}
	add(t("Write the title, the short and the full description"), pathText(p, "title") && pathText(p, "short") && pathText(p, "long"), "copy");
	others("words", /^Write (the shop title|a short description|the full description)$/);
	var data = view.shops;
	((data || {}).shops || []).forEach(function (shop) {
		shop.texts.forEach(function (text) {
			if (text.phrases < data.fewest) add(t("{0}: {1} of {2} search phrases", [shop.label, text.phrases, data.fewest]), false, "phrases", "advice");
		});
	});
}

// ---- Review and publish: what is open ---------------------------------------------------------

// The four steps, each with what is still to do in it. What is only advised or applies to some
// products is kept apart: it stops nothing.
function publishOpen(view) {
	return PATH_ORDER.slice(0, 4).map(function (key) {
		var rows = pathToDo(view, key, true);
		return {
			step: pathStep(view, key),
			open: rows.filter(function (row) {
				return !row.done && !row.maybe;
			}),
		};
	});
}

function publishOpenCount(view) {
	return publishOpen(view).reduce(function (sum, one) {
		return sum + one.open.length;
	}, 0);
}

// The lines of the list in the card: the four steps, then who does what until the shops have it.
function publishToDo(view, add) {
	var p = view.product;
	var stage = p.stage.key;
	var sent = stage !== "draft" && stage !== "sent_back";
	publishOpen(view).forEach(function (one) {
		add(
			one.open.length ? t("{0}: {1} still open", [pathName(one.step), one.open.length]) : pathName(one.step),
			!one.open.length,
			"step:" + one.step.key,
			// A product that was sent is judged by whoever checks it, not held by what is open.
			sent ? t("left open") : false
		);
	});
	add(t("Send it for review"), sent);
	add(t("A second person checks it"), sent && stage !== "check");
	add(t("A PIM Manager approves it"), stage === "approved");
	if (p.shop_copies) add(t("It is made ready for the shops"), stage === "approved" && p.shop_copies.approved > 0 && p.shop_copies.ready >= p.shop_copies.approved);
	var shops = (p.in_shops || []).filter(function (row) {
		return row.stage && row.stage !== "not_for_shop";
	});
	if (shops.length) {
		add(
			t("Each shop it is sold in has taken it"),
			shops.every(function (row) {
				return ["accepted", "seen", "visible"].indexOf(row.stage) !== -1;
			})
		);
	}
}

// What is open, step by step: each line opens its step at the place where it is done.
function publishOpenHtml(view, look) {
	var steps = publishOpen(view).filter(function (one) {
		return one.open.length;
	});
	if (!steps.length) return "";
	return (
		'<ul class="pim-publish-open">' +
		steps
			.map(function (one) {
				return (
					'<li><button type="button" class="pim-btn link" data-act="path-go" data-step="' +
					esc(one.step.key) +
					'">' +
					esc(pathName(one.step)) +
					"</button><ul>" +
					one.open
						.map(function (row) {
							return (
								"<li>" +
								(look
									? esc(row.text)
									: '<button type="button" class="pim-btn link" data-act="publish-open" data-step="' + esc(one.step.key) + '" data-part="' + esc(row.part) + '">' + esc(row.text) + "</button>") +
								"</li>"
							);
						})
						.join("") +
					"</ul></li>"
				);
			})
			.join("") +
		"</ul>"
	);
}

// ---- Review and publish: the one thing to do --------------------------------------------------

// Said once, right after a press that the server confirmed. What it says stays true on the page
// after a refresh too, in the words of the state: this line only marks that it just happened.
function publishReceiptHtml(view) {
	// The words of one shop were just answered in Step 3: they are named, for the product was not.
	if (view.did && view.did.again) return '<p class="pim-receipt pim-publish-did" role="status"><strong>' + esc(view.did.again) + "</strong></p>";
	if (view.did && view.did.words) {
		var kept = { approved: t("The words for {0} are approved.", [view.did.label]), still_right: t("The words for {0} stay as they are.", [view.did.label]) };
		var says = kept[view.did.words] || t("The words for {0} went back to {1} with what has to change.", [view.did.label, view.did.with || t("whoever wrote them")]);
		return '<p class="pim-receipt pim-publish-did" role="status"><strong>' + esc(says) + "</strong></p>";
	}
	var words = {
		sent: t("Sent for review."),
		passed: t("Passed on for approval."),
		approved: t("Approved."),
		approved_ready: t("Approved, and made ready for the shops."),
		sent_back: t("Sent back with what has to change."),
		taken_back: t("Taken back. It is yours to change again."),
		ready: t("Made ready for the shops."),
		reopened: t("Opened for changes. It is checked and approved again afterwards."),
	}[view.did];
	return words ? '<p class="pim-receipt pim-publish-did" role="status"><strong>' + esc(words) + "</strong></p>" : "";
}

function publishOutcomeHelp() {
	return t("How you learn the outcome: My Work lists it under “Sent back to you” when something has to change, with the reason on this page. When it is approved, its state here says Approved.");
}

// Search phrases alone are sent too: the shop goes on showing the product's main words with them.
function publishWordsWritten(text) {
	return Boolean(text.own_words || text.phrases);
}

// The words written for one shop have their own check (D74), so sending or approving the product does
// nothing for them. The first set that waits for this person leads: `yours` to approve, else a draft
// they may send. null where there is none, and while the list is still being read. Words for a shop
// the product is not sold in wait for the day it is: nobody reads them there yet. Words that came
// back are for whoever sent them. `wrote`: drafts too are only named to whoever wrote them, on a page
// somebody else reads.
function publishWordsNext(view, yours, wrote) {
	var data = view.shops;
	var found = null;
	((data || {}).shops || []).forEach(function (shop) {
		if (shop.on === false) return;
		shop.texts.forEach(function (text) {
			var back = text.stage.key === "sent_back";
			var open = publishWordsWritten(text) && (back || text.stage.key === "draft") && (text.mine !== false || !(back || wrote));
			if (!found && (yours ? text.yours : data.may_write && open)) found = { shop: shop, text: text };
		});
	});
	return found;
}

function publishWordsWhere(one) {
	return 'data-shop="' + esc(one.shop.value) + '" data-label="' + esc(one.shop.label) + '" data-place="' + esc(one.text.place) + '" data-locale="' + esc(one.text.locale) + '"';
}

// The button that sends one shop's words, and what it is for. Words that were refused when they were
// sent are opened instead: pressing the same button again would only be refused again.
function publishWordsSendHtml(view, one) {
	var refused = view.words_refused === publishWordsWhere(one);
	var back = one.text.stage.key === "sent_back" ? one.text.back : null;
	// Words that came back are put right first: sending them unchanged would only bring them back.
	if (back && !back.right) refused = true;
	return (
		'<p class="pim-muted">' +
		esc(
			back
				? back.right
					? t("The words written for {0} ({1}) came back and were changed since. They have their own check, and that shop goes on with what it has until they are approved.", [one.shop.label, one.text.label])
					: t("The words written for {0} ({1}) came back: “{2}” That shop goes on with what it has until they are approved.", [one.shop.label, one.text.label, back.reason])
				: one.text.own_words
					? t("The words written for {0} ({1}) are still a draft. They have their own check, and that shop goes on with what it has until they are approved.", [one.shop.label, one.text.label])
					: t("The search phrases for {0} ({1}) are still a draft. They have their own check, and that shop gets them once they are approved.", [one.shop.label, one.text.label])
		) +
		'</p><button type="button" class="pim-btn primary big wide" data-act="' +
		(refused ? "publish-words" : "publish-words-send") +
		'" ' +
		publishWordsWhere(one) +
		">" +
		esc(
			refused
				? t("Next: Put the words for {0} right", [one.shop.label])
				: one.text.own_words
					? t("Next: Send the words for {0} for checking", [one.shop.label])
					: t("Next: Send the search phrases for {0} for checking", [one.shop.label])
		) +
		"</button>"
	);
}

// An approved product that was opened to change it, and nothing is changed yet: the question is what
// to change, and each step is an answer. It has several right ones, so none of them is dark.
function publishReopenedHtml(view) {
	var p = view.product;
	var html = '<h3 class="pim-publish-ask" tabindex="-1">' + esc(t("What do you want to change?")) + "</h3>";
	html += '<p class="pim-muted">' + esc(t("It was approved before and is open for changes now. Nothing is changed yet. The shops go on with the approved version until the new one is approved.")) + "</p>";
	if (p.can_edit) {
		html += '<div class="pim-sent-back-steps">';
		p.path.steps.forEach(function (step) {
			if (step.number) html += '<button type="button" class="pim-btn" data-act="path-go" data-step="' + esc(step.key) + '">' + esc(pathName(step)) + "</button>";
		});
		html += "</div>";
	}
	if (p.can_send) return html + '<button type="button" class="pim-btn big wide" data-act="send">' + esc(t("Send for review as it is")) + '</button><p class="pim-help">' + esc(t("Somebody else checks it: {0}.", [whoChecks(p, "check")])) + "</p>";
	html += '<p class="pim-help">' + esc(t("Afterwards a PIM Editor sends it for review.")) + "</p>";
	if (p.can_give) html += '<button type="button" class="pim-btn" data-act="give">' + esc(t("Give it to somebody to change it")) + "</button>";
	return html;
}

// The editor: what is open, and the way on.
function publishSendHtml(view) {
	var p = view.product;
	if (p.reopened && p.reopened.unchanged && !p.left.length && !publishOpenCount(view)) return publishReopenedHtml(view);
	var open = publishOpen(view);
	var first = open.filter(function (one) {
		return one.open.length;
	})[0];
	var count = publishOpenCount(view);
	var html = '<h3 class="pim-publish-ask" tabindex="-1">';
	html += esc(count ? (count === 1 ? t("1 thing is still open") : t("{0} things are still open", [count])) : t("Nothing is open. It can go for review.")) + "</h3>";
	html += publishOpenHtml(view);
	var same = Boolean(p.sent_back && p.sent_back.unchanged);
	if (same) html += publishUnchangedHtml(view);
	if (first && p.can_edit) {
		html +=
			'<button type="button" class="pim-btn primary big wide" data-act="publish-open" data-step="' +
			esc(first.step.key) +
			'" data-part="' +
			esc(first.open[0].part) +
			'">' +
			esc(t("Next: {0}", [first.open[0].text])) +
			"</button>";
	}
	if (!p.can_send) return html + '<p class="pim-muted">' + esc(t("A PIM Editor sends it for review.")) + "</p>";
	// What the review itself requires is the server's list. With that empty it may be sent.
	if (!p.left.length) {
		var words = first || same ? null : publishWordsNext(view);
		if (words) html += publishWordsSendHtml(view, words);
		html +=
			'<button type="button" class="pim-btn big wide' +
			(first || same || words ? "" : " primary") +
			'" data-act="send">' +
			esc(first || same ? t("Send for review as it is") : words ? t("Send for review without them") : t("Send for review")) +
			"</button>";
		html += '<p class="pim-help">' + esc(t("Somebody else checks it: {0}.", [whoChecks(p, "check")])) + " " + esc(publishOutcomeHelp()) + "</p>";
	} else {
		html += '<p class="pim-help">' + esc(t("It can be sent for review once this is done. Somebody else then checks it: {0}.", [whoChecks(p, "check")])) + "</p>";
	}
	if ((p.worth || []).length && !count) {
		html += '<p class="pim-muted">' + esc(t("Worth filling in first. It holds nothing up, and it is easier now than after the review:")) + "</p>" + needList(p.worth);
	}
	return html;
}

// A product that was sent back and on which nothing was changed since. It may be sent all the same:
// the reason may be about words for one shop, which have their own check.
function publishUnchangedHtml(view) {
	var p = view.product;
	var about = sentBackStep(view);
	var html = '<div class="pim-note pim-unchanged"><strong>' + esc(t("Nothing on the product itself has changed since it was sent back.")) + "</strong><p>";
	html += esc(t("Words and search phrases written for one shop only do not count here: they are checked on their own.")) + "</p>";
	if (about && p.can_edit && !publishOpenCount(view)) {
		html += '<button type="button" class="pim-btn primary big wide" data-act="path-go" data-step="' + esc(about.key) + '">' + esc(t("Put it right in {0}", [pathName(about)])) + "</button>";
	}
	return html + "</div>";
}

// Whoever checks or approves: the question, the way on, and the other answer beside it.
function publishCheckHtml(view) {
	var p = view.product;
	var approves = p.passes_to === "Approved";
	var html = '<h3 class="pim-publish-ask" tabindex="-1">' + esc(approves ? t("Is it right?") : t("Would you buy from this page?")) + "</h3>";
	html += '<p class="pim-muted">' + esc(t("The pictures, the words, the details and the versions are below, as a customer reads them.")) + "</p>";
	if (publishOpenCount(view)) {
		html += '<p class="pim-muted">' + esc(t("Still open in the steps. It stops nothing: request changes if it should be done first.")) + "</p>" + publishOpenHtml(view, true);
	}
	html += worthHtml(p);
	html += '<div class="pim-pair"><button type="button" class="pim-btn primary big" data-act="pass">' + esc(approves ? t("Approve") : t("Pass on for approval")) + "</button>";
	if (p.can_send_back) html += '<button type="button" class="pim-btn big" data-act="back">' + esc(t("Request changes")) + "</button>";
	html += "</div>";
	html +=
		'<p class="pim-help">' +
		esc(
			approves
				? p.approving_readies
					? t("Approving also makes it ready for the shops: each shop it is sold in is sent it.")
					: t("After approving, “Make it ready for the shops” is one more press here.")
				: t("It then goes to {0} for approval.", [whoApproves(p)])
		) +
		" " +
		esc(t("Request changes sends it back to the editor with your reason.")) +
		"</p>";
	return html;
}

// It is with somebody else: who, and the way out.
function publishWaitHtml(view) {
	var p = view.product;
	var stage = p.stage.key === "approve" ? "approve" : "check";
	var who = whoChecks(p, stage);
	var html = '<h3 class="pim-publish-ask" tabindex="-1">' + esc(stage === "approve" ? t("It waits for approval: it is with {0}", [who]) : t("It is being checked: it is with {0}", [who])) + "</h3>";
	// Whoever prepared it may still have a shop's words to send: that is theirs, whoever has the product.
	var words = p.own_submission ? publishWordsNext(view) : null;
	html += '<p class="pim-muted">' + esc(!p.own_submission ? t("There is nothing for you to do here.") : words ? t("You sent this one yourself, so someone else checks it.") : t("You sent this one yourself, so someone else checks it. There is nothing for you to do until then.")) + "</p>";
	// How the outcome is learnt is for whoever sent it; a checker has passed it on and is done.
	if (p.own_submission) html += '<p class="pim-help">' + esc(publishOutcomeHelp()) + "</p>";
	if (words) html += publishWordsSendHtml(view, words);
	html += '<div class="pim-pair"><button type="button" class="pim-btn big" data-act="leave">' + esc(leaveWords(view)) + "</button>";
	if (p.can_send_back) html += '<button type="button" class="pim-btn big" data-act="back">' + esc(p.own_submission ? t("Take it back") : t("Request changes")) + "</button>";
	return html + "</div>";
}

// How it went for the shops it was prepared for, each by the name Step 3 gave it, in the store app's
// own words. Where a line has not gone out yet the sentence says when it goes.
function publishOutcomeHtml(view) {
	var rows = publishShopRows(view).mine;
	// Whether the approved version was made ready is told to whoever may do that, and to nobody else.
	var ready = !!view.product.shop_copies;
	if (!rows.length) {
		if (!ready) return "";
		return '<p class="pim-muted">' + esc(t("It is ready for the shops. The store app sends it to each shop it is sold in on its next round.")) + "</p>";
	}
	var waits = rows.some(function (one) {
		return !one.row.stage || one.row.stage === "prepared" || one.row.stage === "queued";
	});
	// Who puts it right, for whoever cannot: the others have the button.
	function who(row) {
		return row.who && !row.retry && !row.go && ["failed", "held", "unsure"].indexOf(row.stage) !== -1 ? t("Who puts it right: {0}.", [row.who]) : "";
	}
	return (
		'<p class="pim-muted">' +
		esc(
			!ready
				? t("Where it stands in each shop:")
				: waits
					? t("It is ready for the shops. The store app sends it to each shop it is sold in on its next round. Where it stands now:")
					: t("It is ready for the shops. How it went:")
		) +
		'</p><ul class="pim-publish-outcome">' +
		rows
			.map(function (one) {
				return "<li><strong>" + esc(one.name) + "</strong> " + pill(one.row) + [one.row.note, who(one.row)].filter(Boolean).map(function (words) {
					return ' <span class="pim-muted">' + esc(words) + "</span>";
				}).join("") + "</li>";
			})
			.join("") +
		"</ul>"
	);
}

// One shop did not take it, or nobody knows whether it did: the way on for whoever may put it right.
// Sending it again leads where that is what helps. Where the shop refused something, the line above
// says what is put right first, and its button further down stays light.
function publishAgainHtml(view) {
	var rows = publishShopRows(view).mine;
	var again = rows.filter(function (one) {
		return one.row.retry && one.row.retry.method && one.row.retry.helps;
	})[0];
	if (again) return '<button type="button" class="pim-btn primary big wide" data-act="publish-retry" data-shop="' + esc(again.row.shop) + '" data-label="' + esc(again.name) + '">' + esc(t("Send it to {0} again", [again.name])) + "</button>";
	var look = rows.filter(function (one) {
		return one.row.go && one.row.go.address;
	})[0];
	return look ? '<a class="pim-btn primary big wide" href="' + esc(look.row.go.address) + '">' + esc(t("{0}: {1}", [look.name, look.row.go.label])) + "</a>" : "";
}

// Once the product is approved: a shop's words that wait for this person, or that nobody has sent.
function publishWordsAfterHtml(view) {
	var selling = view.product.selling || {};
	if (selling.stopped || selling.retired) return "";
	var mine = publishWordsNext(view, true);
	if (mine) {
		var stale = mine.text.look_again;
		return (
			'<p class="pim-muted">' +
			esc(
				stale
					? t("The words written for {0} ({1}) were approved before the main text was changed. Customers there go on reading them. Read them again: are they still right?", [mine.shop.label, mine.text.label])
					: t("The words written for {0} ({1}) wait for you. Approving the product did not approve them: that shop goes on with what it has until you do.", [mine.shop.label, mine.text.label])
			) +
			'</p><button type="button" class="pim-btn primary big wide" data-act="publish-words" ' +
			publishWordsWhere(mine) +
			">" +
			esc(stale ? t("Next: Read the words for {0} again", [mine.shop.label]) : t("Next: Check the words for {0}", [mine.shop.label])) +
			"</button>"
		);
	}
	var draft = publishWordsNext(view, false, true);
	if (draft) return publishWordsSendHtml(view, draft);
	// Sent, and with somebody else: said, so nobody wonders whether the shop has them.
	var names = ((view.shops || {}).shops || [])
		.filter(function (shop) {
			return (
				shop.on !== false &&
				shop.texts.some(function (text) {
					return publishWordsWritten(text) && text.stage.key === "check";
				})
			);
		})
		.map(function (shop) {
			return shop.label;
		});
	return names.length ? '<p class="pim-muted">' + esc(t("The words written for {0} are being checked by a PIM Manager. The shop goes on with what it has until they are approved.", [names.join(", ")])) + "</p>" : "";
}

// Approved, or closed without anything for this person to do.
function publishAfterHtml(view) {
	var p = view.product;
	var copies = p.shop_copies;
	var html = '<h3 class="pim-publish-ask" tabindex="-1">' + esc(p.stage.label) + "</h3>";
	if (copies && copies.approved > copies.ready) {
		html += '<p class="pim-muted">' + esc(t("The shops have not got this approved version yet.")) + "</p>" + whyHtml(copies.why);
		html += '<button type="button" class="pim-btn primary big wide" data-act="shops">' + esc(t("Make it ready for the shops")) + "</button>";
	} else if (copies && copies.approved) {
		html += publishOutcomeHtml(view) + (publishAgainHtml(view) || publishWordsAfterHtml(view));
		// Sent to a shop again: the store app goes on with it, so the way on is the person's own list.
		if (view.did && view.did.again && !/\bprimary\b/.test(html)) html += '<button type="button" class="pim-btn primary big wide" data-go="home">' + esc(t("Return to My Work")) + "</button>";
	} else if (copies) {
		html += '<p class="pim-muted">' + esc(t("It is not sold in any shop yet. A shop is chosen in Step 3.")) + "</p>";
	} else if (p.stage.key === "approved") {
		// An editor or a reviewer: how it went is theirs to read too, and so are the words they wrote.
		html += publishOutcomeHtml(view) + publishWordsAfterHtml(view);
	}
	if (p.can_reopen) {
		html += '<button type="button" class="pim-btn wide" data-act="reopen">' + esc(t("Open it for changes")) + "</button>";
		html += '<p class="pim-help">' + esc(t("Looking at the steps changes nothing. Opening it for changes means it is checked and approved again.")) + "</p>";
	} else if (p.stage.key === "sent_back") {
		html += '<p class="pim-muted">' + esc(t("It is back with its editor, who puts it right and sends it for review again.")) + "</p>";
	} else if (p.stage.key === "draft") {
		html += '<p class="pim-muted">' + esc(t("A PIM Editor finishes it and sends it for review.")) + "</p>";
	} else if (!copies) html += '<p class="pim-muted">' + esc(t("To change it, ask a PIM Manager to open it again.")) + "</p>";
	return html;
}

// The question of the step, inside its card: one dark button at most.
function publishActHtml(view) {
	var p = view.product;
	var body;
	// Whoever has just sent it back is done with it, also where they may change it themselves: the
	// list of what an editor still has to do would read as theirs to do.
	if (view.did === "sent_back") body = publishAfterHtml(view);
	else if (p.can_edit || p.can_send) body = publishSendHtml(view);
	else if (p.can_pass) body = publishCheckHtml(view);
	else if (p.own_submission || p.stage.key === "check" || p.stage.key === "approve") body = publishWaitHtml(view);
	else body = publishAfterHtml(view);
	// After a check the next product that waits is the way on. It is the dark button only where
	// this product asks nothing more of this person: one dark button at most.
	var asks = /class="pim-btn[^"]*\bprimary\b/.test(body);
	return '<div class="pim-publish-act" id="pim-publish-act">' + publishReceiptHtml(view) + body + afterHtml(view, asks) + "</div>";
}

// ---- Review and publish: each destination's words, and each shop ------------------------------

// The texts written for a shop are checked on their own (D74). Each says how far it is here.
function publishWordsHtml(view) {
	var data = view.shops;
	if (!data) return "";
	var rows = [];
	data.shops.forEach(function (shop) {
		shop.texts.forEach(function (text) {
			// Sending is offered where something is written: the server sends nothing that is empty.
			var back = text.stage.key === "sent_back" ? text.back : null;
			var may = data.may_write && publishWordsWritten(text) && (text.stage.key === "draft" || (text.stage.key === "sent_back" && !(back && (back.mine || !back.right))));
			var where = 'data-shop="' + esc(shop.value) + '" data-label="' + esc(shop.label) + '" data-place="' + esc(text.place) + '" data-locale="' + esc(text.locale) + '"';
			rows.push(
				'<li class="pim-publish-row"><div><strong>' +
					esc(shop.label) +
					"</strong> " +
					pill(text.stage) +
					'<p class="pim-muted">' +
					esc(t("{0} · {1} of {2} search phrases", [text.label, text.phrases, data.fewest])) +
					(text.own_words ? "" : " · " + esc(t("no words of its own yet, so it shows the main words"))) +
					"</p>" +
					(text.look_again ? '<p class="pim-muted">' + esc(t("Approved before the main text was changed. A PIM Manager reads it again once the product is approved.")) + "</p>" : "") +
					(back ? '<p class="pim-muted">' + esc(text.mine ? t("It came back to you: “{0}”", [back.reason]) : t("With {0}, who puts it right: “{1}”", [text.with, back.reason])) + "</p>" : "") +
					'</div><div class="pim-publish-row-acts"><button type="button" class="pim-btn small" data-act="publish-words" ' +
					where +
					">" +
					esc(text.yours ? t("Check these words") : t("Open in Step 3")) +
					"</button>" +
					(may ? ' <button type="button" class="pim-btn small" data-act="publish-words-send" ' + where + ">" + esc(t("Send these words for checking")) + "</button>" : "") +
					"</div></li>"
			);
		});
	});
	if (!rows.length) return "";
	return (
		'<section class="pim-card pim-publish-card" id="pim-publish-words"><h3>' +
		esc(t("The words written for each shop")) +
		'</h3><p class="pim-help">' +
		esc(t("Words for one shop are checked on their own, by a PIM Manager. A shop without approved words of its own shows the product's main words.")) +
		'</p><ul class="pim-publish-rows">' +
		rows.join("") +
		"</ul></section>"
	);
}

// The store app's lines, sorted by what a person who prepared a shop asks for. `mine`: each line that
// stands for a shop of Step 3 the product sells in, by that shop's own name; and, where no line names
// its shops (an older store app), each line that is not "not for this shop", by its own. `rest`: the
// shops it is not for. `silent`: shops it sells in that no connection of the store app serves.
function publishShopRows(view) {
	var rows = view.product.in_shops || [];
	var on = (view.product.places || []).filter(function (place) {
		return place.on;
	});
	function names(row) {
		return on
			.filter(function (place) {
				return (row.surfaces || []).indexOf(place.surface) !== -1;
			})
			.map(function (place) {
				return place.label;
			})
			.join(", ");
	}
	var tells = rows.some(function (row) {
		return (row.surfaces || []).length;
	});
	var found = { mine: [], rest: [], silent: [] };
	rows.forEach(function (row) {
		var name = names(row);
		if (name) found.mine.push({ name: name, row: row, through: name === row.title ? "" : row.title });
		else (row.stage === "not_for_shop" ? found.rest : found.mine).push({ name: row.title, row: row, through: "" });
	});
	if (tells) {
		found.silent = on.filter(function (place) {
			return (
				!place.in_person &&
				!rows.some(function (row) {
					return (row.surfaces || []).indexOf(place.surface) !== -1;
				})
			);
		});
	}
	return found;
}

// One shop: its name, where the product stands there, and, where the store app says so, the five
// steps from prepared to visible. Nothing is said here that the row does not say.
function publishShopHtml(one) {
	var row = one.row;
	var html = '<li class="pim-publish-shop"><p class="pim-publish-shop-head"><strong>' + esc(one.name) + "</strong> " + pill(row) + "</p>";
	if (one.through) html += '<p class="pim-muted">' + esc(t("Sent through {0}", [one.through])) + "</p>";
	// Five steps that are all still to do say nothing about a shop the product is not for.
	if (row.stage !== "not_for_shop" && (row.stages || []).length && root.pimJourney) html += root.pimJourney.steps(row.stages, { label: t("How far it is at {0}", [one.name]) });
	if (row.note) html += '<p class="pim-muted">' + esc(row.note) + "</p>";
	if (row.last && row.last.result) html += '<p class="pim-muted">' + esc(t("Last known: {0}", [[row.last.result, row.last.when].filter(Boolean).join(", ")])) + "</p>";
	if (row.who && ["failed", "held", "unsure"].indexOf(row.stage) !== -1) html += '<p class="pim-muted">' + esc(t("Who puts it right: {0}.", [row.who])) + "</p>";
	if (row.retry && row.retry.method) {
		html += '<p><button type="button" class="pim-btn small" data-act="publish-retry" data-shop="' + esc(row.shop) + '" data-label="' + esc(one.name) + '">' + esc(row.retry.label || t("Try again")) + "</button></p>";
	}
	return html + "</li>";
}

function publishShopsHtml(view) {
	var found = publishShopRows(view);
	if (!found.mine.length && !found.rest.length) return "";
	var html = '<section class="pim-card pim-publish-card" id="pim-publish-shops" data-key="in-shops"><h3>' + esc(t("How far it is in each shop")) + '</h3><ul class="pim-publish-shops">';
	html += found.mine.map(publishShopHtml).join("");
	html += found.silent
		.map(function (place) {
			return '<li class="pim-publish-shop"><p class="pim-publish-shop-head"><strong>' + esc(place.label) + '</strong></p><p class="pim-muted">' + esc(t("No connection of the store app serves this shop yet, so nothing is sent there. A System Manager sets it up.")) + "</p></li>";
		})
		.join("");
	html += "</ul>";
	if (found.rest.length) {
		html +=
			'<details class="pim-publish-rest" data-keep="shops-rest"' +
			((view.kept || {})["shops-rest"] ? " open" : "") +
			"><summary>" +
			esc(t("Shops it is not for ({0})", [found.rest.length])) +
			'</summary><ul class="pim-publish-shops">' +
			found.rest.map(publishShopHtml).join("") +
			"</ul></details>";
	}
	return html + "</section>";
}

// What "Review and publish" shows under its card.
function publishBodyHtml(view) {
	var p = view.product;
	var html = publishShopsHtml(view) + publishWordsHtml(view);
	// Whoever does not write it reads it whole, as a customer does.
	// The words for each shop have their own card above, so the old picker is left out here.
	if (!p.can_edit) {
		html += sourceTextHtml(view) + readPageHtml(view) + readFactsHtml(view) + readVersionsHtml(view) + readPlacesHtml(view) + readShopsHtml(view) + readGoesHtml(view) + readPacksHtml(view) + readPricesHtml(view) + generalHtml(view);
	}
	return html;
}

// ---- A product that was sent back -------------------------------------------------------------

// The reason stays in sight on every step until the product is sent again, with the way to where
// it is repaired. Where whoever sent it back said which step it is about, that step is named and is
// one press away (the product's row in My Work opens there too). Where nobody said, only the reader
// knows, and from "Review and publish" each step is a press away.
function sentBackHtml(view) {
	var p = view.product;
	if (!p.sent_back) return "";
	var about = sentBackStep(view);
	var html = '<div class="pim-note pim-sent-back"><strong>' + esc(t("{0} sent it back:", [p.sent_back.by])) + "</strong><p>" + esc(p.sent_back.reason).replace(/\n/g, "<br>") + "</p>";
	if (about) html += '<p class="pim-sent-back-about">' + esc(about.key === view.step ? t("It is about this step.") : t("It is about {0}.", [pathName(about)])) + "</p>";
	if (p.can_edit) {
		var there = about && about.key !== view.step ? '<button type="button" class="pim-btn small" data-act="path-go" data-step="' + esc(about.key) + '">' + esc(t("Open {0}", [pathName(about)])) + "</button>" : "";
		if (view.step === "publish") {
			// Sending is said only to whoever may send: a PIM Manager may change it and not send it.
			if (about) {
				html += '<p class="pim-help">' + esc(p.can_send ? t("Put it right there, and send it for review again from here.") : t("Put it right there. A PIM Editor sends it for review again.")) + '</p><div class="pim-sent-back-steps">' + there + "</div>";
			} else {
				html += '<p class="pim-help">' + esc(p.can_send ? t("Open the step it is about, put it right there, and send it for review again from here.") : t("Open the step it is about to put it right. A PIM Editor sends it for review again.")) + '</p><div class="pim-sent-back-steps">';
				(p.path ? p.path.steps : []).forEach(function (step) {
					if (step.key === "publish") return;
					html += '<button type="button" class="pim-btn small" data-act="path-go" data-step="' + esc(step.key) + '">' + esc(pathName(step)) + "</button>";
				});
				html += "</div>";
			}
		} else {
			if (there) html += '<div class="pim-sent-back-steps">' + there + "</div>";
			html += '<p class="pim-help">' + esc(p.can_send ? t("When it is repaired, send it again:") : t("When it is repaired, a PIM Editor sends it again:")) + ' <button type="button" class="pim-btn link" data-act="path-go" data-step="publish">' + esc(t("Go to Review and publish")) + "</button></p>";
		}
	}
	return html + "</div>";
}

// The step a product was sent back about, as the page's own row of it; null where nobody said.
function sentBackStep(view) {
	var p = view.product;
	var key = p.sent_back && p.sent_back.step;
	if (!key || !p.path) return null;
	return (
		p.path.steps.filter(function (step) {
			return step.key === key && step.number;
		})[0] || null
	);
}

// The steps a reason can be about, for the window that asks what has to change: the four numbered
// steps by name, and last that it is not one of them. Nothing is chosen for the person: whoever puts
// it right is led to that step, and is left to guess where nobody said. Empty while the old page is
// switched on.
var REASON_UNSURE = "unsure";

function reasonSteps(view) {
	var p = view.product;
	if (!p.path) return [];
	var steps = p.path.steps
		.filter(function (step) {
			return step.number;
		})
		.map(function (step) {
			return { label: pathName(step), value: step.key };
		});
	return [{ label: t("Choose the step"), value: "" }].concat(steps, [{ label: t("More than one step, or I am not sure"), value: REASON_UNSURE }]);
}
