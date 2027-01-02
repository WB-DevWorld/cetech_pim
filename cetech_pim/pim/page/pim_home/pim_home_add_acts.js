// What the buttons do while a product is started: stock items, photos, the barcode and the voice note.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// ---- Starting from photos -------------------------------------------------------------

// What was read fills the form once; what the person typed since is kept.
function tookPhotos(page) {
	var read = page.read || { versions: [] };
	page.read = read;
	page.same = page.same || [];
	view.page = page;
	["product_name", "manufacturer_model", "brand"].forEach(function (box) {
		if (!view.form[box]) view.form[box] = read[box] || "";
	});
	if (!view.form.family) {
		view.form.family = read.family || "";
		view.form.family_label = read.family_label || "";
	}
	// Figures typed and not saved yet stay when a photo or the reading draws the page again.
	var form = el.querySelector('[data-form="measures"]');
	if (form && !view.measured) Object.assign(page.measures, measuredIn(form));
	view.measured = false;
	draw(photosHtml(view));
}

// Figures typed without pressing Save are saved before the page moves on, so none are lost.
function saveFigures() {
	var mine = view;
	if (!mine.figures) return Promise.resolve();
	return call(MEASURES + "save_sizes", { check_in: mine.page.name, values: JSON.stringify(mine.figures) }).then(function (page) {
		mine.figures = null;
		return page;
	});
}

// ---- The barcode at check-in (D57) ----------------------------------------------------

function keepBarcode(box) {
	var mine = view;
	var code = box.value.trim();
	if (code === (mine.page.measures.barcode || "") || code === mine.asking) return;
	mine.asking = code;
	function answered() {
		mine.asking = undefined;
	}
	function keep() {
		mine.adding = (mine.adding || Promise.resolve())
			.catch(function () {})
			.then(function () {
				return call(MEASURES + "save_barcode", { check_in: mine.page.name, barcode: code });
			});
		return mine.adding.then(function (page) {
			answered();
			if (mine !== view) return;
			tookPhotos(page);
			saved(t("Saved"));
		}, answered);
	}
	if (mine.page.name) return keep();
	// Nothing is kept before the first photo, so that looking a barcode up makes nothing.
	if (!code) {
		answered();
		mine.page.measures.barcode = "";
		mine.known = null;
		return draw(photosHtml(mine));
	}
	call(MEASURES + "look_up", { barcode: code }).then(function (answer) {
		answered();
		if (mine !== view) return;
		if (mine.page.name) return keep();
		mine.page.measures.barcode = answer.barcode;
		mine.known = answer.same;
		keepPlace(function () {
			draw(photosHtml(mine));
		});
		var own = el.querySelector("#pim-pack-barcode");
		if (own) own.value = answer.barcode;
	}, answered);
}

// ---- The voice note. Only its own card is drawn again: somebody may be typing beside it.

function drawVoice(page) {
	if (page) view.page.voice = page.voice;
	var card = el.querySelector(".pim-voice");
	if (!card) return;
	var had = card.contains(scope.document.activeElement);
	card.outerHTML = voiceHtml(view);
	if (had) focus(".pim-voice button, .pim-voice textarea");
	if (page && page.voice.state === "Writing") waitForVoice(0);
}

function waitForVoice(times) {
	var mine = view;
	scope.setTimeout(function () {
		if (mine !== view || times > ASK_TIMES || !mine.page.voice || mine.page.voice.state !== "Writing") return;
		call(CHECK_IN + "state", { check_in: mine.page.name }).then(function (page) {
			if (mine !== view || !page.voice) return;
			var typing = scope.document.activeElement && scope.document.activeElement.id === "pim-voice-words";
			if (typing || (page.voice.state === "Writing" && page.voice.message === mine.page.voice.message)) return waitForVoice(times + 1);
			drawVoice(page);
		}, said);
	}, ASK_EVERY);
}

function record() {
	var mine = view;
	scope.navigator.mediaDevices.getUserMedia({ audio: true }).then(
		function (stream) {
			if (mine !== view) return hush(stream);
			var kind = ["audio/webm", "audio/mp4", "audio/ogg"].filter(function (type) {
				return scope.MediaRecorder.isTypeSupported(type);
			})[0];
			var recorder = new scope.MediaRecorder(stream, { mimeType: kind, audioBitsPerSecond: 32000 });
			var parts = [];
			var recording = { seconds: 0, stop: function () { recorder.stop(); } };
			var began = Date.now();
			var tick = scope.setInterval(function () {
				// Whoever leaves the page is no longer recorded.
				if (mine !== view) return recorder.state !== "inactive" && recorder.stop();
				recording.seconds = Math.round((Date.now() - began) / 1000);
				var time = el.querySelector(".pim-voice-time");
				if (time) time.textContent = clock(recording.seconds);
				if (recording.seconds >= mine.page.voice.most_seconds && recorder.state !== "inactive") recorder.stop();
			}, 500);
			recorder.ondataavailable = function (event) {
				if (event.data.size) parts.push(event.data);
			};
			recorder.onstop = function () {
				scope.clearInterval(tick);
				hush(stream);
				mine.recording = null;
				if (mine !== view) return;
				var type = (kind || recorder.mimeType || "audio/webm").split(";")[0];
				sendVoice(new scope.File(parts, "voice-note." + type.split("/")[1], { type: type }), Math.max(1, recording.seconds));
			};
			mine.recording = recording;
			recorder.start();
			drawVoice();
		},
		function () {
			frappe.show_alert({ message: esc(t("The microphone is not allowed for this site. Allow it in the browser's settings, or type the words.")), indicator: "orange" });
		}
	);
}

function hush(stream) {
	stream.getTracks().forEach(function (track) {
		track.stop();
	});
}

function sendVoice(file, seconds) {
	var mine = view;
	mine.sending_voice = true;
	drawVoice();
	upload(file, mine.page.name, "PIM Check In")
		.then(function (uploaded) {
			return call(VOICE + "add", { check_in: mine.page.name, file: uploaded, seconds: seconds });
		})
		.then(
			function (page) {
				mine.sending_voice = false;
				if (mine !== view) return;
				drawVoice(page);
				saved(t("Saved"));
				focus("#pim-voice-words");
			},
			function () {
				mine.sending_voice = false;
				if (mine !== view) return;
				drawVoice();
				saved(t("The recording was not kept. Check your connection and record it again."), "bad");
			}
		);
}

function sendPhoto(file, slot) {
	var mine = view;
	saved(t("Adding the photo…"));
	mine.adding = (mine.adding || Promise.resolve())
		.catch(function () {})
		.then(function () {
			return mine.page.name ? mine.page.name : call(CHECK_IN + "start").then(function (page) {
				mine.page.name = page.name;
				// The address now names these photos, so a reload finds them again.
				scope.history.replaceState(scope.history.state, "", "/desk/pim-home/photos/" + encodeURIComponent(page.name));
				// A barcode looked up before the first photo is kept with it.
				var code = mine.page.measures && mine.page.measures.barcode;
				if (!code) return page.name;
				return call(MEASURES + "save_barcode", { check_in: page.name, barcode: code }).then(function () {
					return page.name;
				});
			});
		})
		.then(function (name) {
			return upload(file, name, "PIM Check In").then(function (uploaded) {
				return call(CHECK_IN + "add_photo", { check_in: name, slot: slot, file: uploaded });
			});
		});
	mine.adding.then(
		function (page) {
			if (mine !== view) return;
			tookPhotos(page);
			saved(t("Saved"));
		},
		function () {
			saved(t("The photo was not added. Check your connection and take it again."), "bad");
		}
	);
}

function waitForReading(times) {
	var mine = view;
	scope.setTimeout(function () {
		if (mine !== view || times > ASK_TIMES) return;
		call(CHECK_IN + "state", { check_in: mine.page.name }).then(function (page) {
			if (mine !== view) return;
			if (page.read_state === "Reading") {
				// The provider is busy: say so, and look again now and then.
				if (page.read_message !== mine.page.read_message) tookPhotos(page);
				return waitForReading(times + 1);
			}
			tookPhotos(page);
			var form = el.querySelector('[data-form="make"]');
			if (form) form.scrollIntoView({ block: "start" });
		}, said);
	}, ASK_EVERY);
}

function keepItems(answer, afresh) {
	view.rows = afresh ? answer.rows : view.rows.concat(answer.rows);
	view.more = answer.more;
	view.most = answer.most;
	view.others = answer.others || 0;
}

function tookItems(answer, afresh) {
	keepItems(answer, afresh);
	keepPlace(function () {
		draw(itemsHtml(view));
	});
}

function askItems(from) {
	var mine = ++asked;
	return call(ITEMS + "waiting", { search: view.search, item_group: view.group, start: from }).then(function (answer) {
		if (mine === asked) tookItems(answer, !from);
	}, said);
}

function bringIn(codes, family) {
	var mine = view;
	return call(ITEMS + "make", { codes: JSON.stringify(codes), product_family: family }).then(function (result) {
		return call(ITEMS + "groups")
			.then(function (groups) {
				mine.groups = groups;
				// A group whose last item was just brought in is not in the list any more.
				if (!groups.some(function (group) { return group.name === mine.group; })) mine.group = "";
				return call(ITEMS + "waiting", { search: mine.search, item_group: mine.group });
			})
			.then(function (answer) {
				if (view !== mine) return;
				mine.result = result;
				mine.asked_family = family;
				mine.again_items = false;
				mine.chosen = {};
				tookItems(answer, true);
				pageTop();
			});
	});
}

Object.assign(acts, {
	"more-items": function () {
		askItems(view.rows.length);
	},
	"more-goods": function () {
		view.again_items = true;
		view.result = null;
		draw(itemsHtml(view));
		pageTop();
	},
	"set-up": function (button) {
		var code = button.dataset.code;
		var family = view.asked_family;
		call(KINDS + "plan_versions", { code: code, product_family: family }, { type: "GET" }).then(function (plan) {
			var words = "<ul><li>" + plan.lines.map(esc).join("</li><li>") + "</li></ul>";
			if (!plan.possible) return frappe.msgprint(words);
			frappe.confirm("<p>" + esc(t("Set up the kind {0} for these versions?", [plan.kind])) + "</p>" + words, function () {
				busy(button, true);
				call(KINDS + "set_up_versions", { code: code, product_family: family }).then(
					function () {
						return bringIn([code], family);
					}
				).catch(function () {
					busy(button, false);
				});
			});
		}, said);
	},
	"same-item": function (button) {
		var row = view.page.same.filter(function (same) {
			return same.item === button.dataset.item;
		})[0];
		var off = view.form.erp_item === row.item;
		view.form.product_name = (el.querySelector("#pim-new-name").value || "").trim() || (off ? "" : row.label);
		view.form.manufacturer_model = (el.querySelector("#pim-new-model").value || "").trim();
		view.form.erp_item = off ? "" : row.item;
		if (!off && !view.form.family && row.kind) {
			view.form.family = row.kind.value;
			view.form.family_label = row.kind.label;
		}
		keepPlace(function () {
			draw(photosHtml(view));
		});
	},
	bring: function (button) {
		var codes = Object.keys(view.chosen);
		var card = button.closest(".pim-bring");
		if (!view.family) return complain(card, t("Choose what kind of product they are."));
		if (codes.length > view.most) return complain(card, t("That is {0} products. Start at most {1} at a time.", [codes.length, view.most]));
		busy(button, true);
		button.textContent = t("Starting…");
		bringIn(codes, view.family).catch(function () {
			busy(button, false);
			button.textContent = bringWords(codes.length);
		});
	},
	family: function (button) {
		view.family = button.dataset.value;
		el.querySelectorAll('[data-act="family"]').forEach(function (chip) {
			chip.setAttribute("aria-pressed", String(chip === button));
		});
	},
	scan: function (button) {
		var mine = view;
		new frappe.ui.Scanner({
			dialog: true,
			multiple: false,
			allow_keep_open: false,
			on_scan: function (found) {
				var result = found && found.result;
				var box = el.querySelector("#" + button.dataset.into);
				if (mine !== view || !box || !result || !result.text) return;
				box.value = wholeBarcode(result.text, result.format && result.format.formatName);
				box.dispatchEvent(new scope.Event("change", { bubbles: true }));
			},
		});
	},
	"next-photos": function () {
		// Read while the next product is photographed, so nobody waits for it.
		var page = view.page;
		saveFigures().then(function () {
			if (view.page !== page) return;
			if (page.reads && page.read_state === "Not read") call(CHECK_IN + "read", { check_in: page.name }).catch(said);
			frappe.show_alert({ message: esc(t("Kept under My Work")), indicator: "green" });
			if (frappe.get_route()[2]) go("photos");
			else show(["pim-home", "photos"]);
			scope.history.replaceState(scope.history.state, "", "/desk/pim-home/photos");
			pageTop();
		}, said);
	},
	"read-photos": function (button) {
		busy(button, true);
		call(CHECK_IN + "read", Object.assign({ check_in: view.page.name }, howNow("photos"))).then(
			function (page) {
				howUsed("photos");
				tookPhotos(page);
				if (page.read_state === "Reading") waitForReading(0);
			},
			function () {
				busy(button, false);
			}
		);
	},
	"voice-start": record,
	"voice-stop": function () {
		if (view.recording) view.recording.stop();
	},
	"voice-write": function (button) {
		busy(button, true);
		call(VOICE + "write_down", { check_in: view.page.name }).then(drawVoice, function () {
			busy(button, false);
		});
	},
	"voice-remove": function () {
		frappe.confirm(t("Remove the voice note? It cannot be brought back."), function () {
			call(VOICE + "remove", { check_in: view.page.name }).then(drawVoice, said);
		});
	},
	"type-it": function () {
		view.typing = true;
		if (view.page.read_state === "Reading") view.page.read_state = "Not read";
		draw(photosHtml(view));
		focus("#pim-new-name");
	},
	"remove-photo": function (button) {
		call(CHECK_IN + "remove_photo", { check_in: view.page.name, photo: button.dataset.photo }).then(tookPhotos, said);
	},
	"throw-away": function () {
		frappe.confirm(t("Remove these photos? They cannot be brought back."), function () {
			call(CHECK_IN + "throw_away", { check_in: view.page.name }).then(function () {
				go();
			}, said);
		});
	},
	"same-goods": function (button) {
		busy(button, true);
		call(CHECK_IN + "use_known_product", { check_in: view.page.name, product: button.dataset.product }).then(
			function (made) {
				go("product", made.name);
			},
			function () {
				busy(button, false);
			}
		);
	},
	different: function (button) {
		var form = button.closest("form");
		view.different = form.elements.product_name.value.trim();
		forms.add(form);
	},
	"by-name": function (button) {
		var form = el.querySelector("#pim-by-name");
		view.by_name = form.hidden;
		form.hidden = !view.by_name;
		button.setAttribute("aria-expanded", String(view.by_name));
		if (view.by_name) focus("#pim-new-name");
	},
});

Object.assign(forms, {
	add: function (form) {
		var name = form.elements.product_name.value.trim();
		if (!name) {
			complain(form, t("Write the product's name first."));
			return form.elements.product_name.focus();
		}
		if (!view.family) return complain(form, t("Choose what kind of product it is."));
		var button = form.querySelector('[type="submit"]');
		busy(button, true);
		// "It is different" was said for one name: another name is looked up again.
		var told = { product_name: name, product_family: view.family, different: view.different === name ? 1 : 0 };
		if (view.asked) told.asked = view.asked.key;
		call("add_product", told).then(
			function (made) {
				if (!made.name) {
					// The PIM may have it already (D73). Nothing was made: the person opens it or says it is different.
					busy(button, false);
					view.twins = made.twins;
					form.querySelector("[data-twins]").innerHTML = twinsHtml(made.twins, view.asked);
					return;
				}
				var files = view.files.map(function (row) {
					return row.file;
				});
				return addPictures(files, made.name, false, function (at, all) {
					button.textContent = t("Adding picture {0} of {1}…", [at, all]);
				}).then(function () {
					if (made.route) return askedGoOn(made);
					go("product", made.name);
				});
			},
			function () {
				busy(button, false);
			}
		);
	},
	make: function (form) {
		var name = form.elements.product_name.value.trim();
		if (!name) {
			complain(form, t("Write the product's name first."));
			return form.elements.product_name.focus();
		}
		if (!view.form.family) return complain(form, t("Choose what kind of product it is."));
		var button = form.querySelector('[type="submit"]');
		busy(button, true);
		var asked = {
			check_in: view.page.name,
			product_name: name,
			product_family: view.form.family,
			brand: view.form.brand,
			manufacturer_model: form.elements.manufacturer_model.value.trim(),
			erp_item: view.form.erp_item || "",
		};
		// The words of the voice note and the figures are saved first, so that they go to the product too.
		Promise.resolve(view.wording).then(saveFigures).then(function () {
			return call(CHECK_IN + "make_product", asked);
		}).then(
			function (made) {
				go("product", made.name);
				if (made.note) frappe.show_alert({ message: esc(made.note), indicator: "orange" }, 12);
			},
			function () {
				busy(button, false);
			}
		);
	},
	barcode: function (form) {
		keepBarcode(form.elements.barcode);
	},
	measures: function (form) {
		var mine = view;
		var button = form.querySelector('[type="submit"]');
		busy(button, true);
		view.figures = measuredIn(form);
		saveFigures().then(
			function (page) {
				if (view !== mine) return;
				mine.measured = true;
				tookPhotos(page);
				saved(t("Saved"));
				focus('[data-form="measures"] [type="submit"]');
			},
			function () {
				busy(button, false);
			}
		);
	},
});
