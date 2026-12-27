// Photos of many products at once (D48): choose the photos of a delivery, divide them into products,
// keep each product's photos as a check-in, and make several products in one press. Off until a PIM
// Manager ticks it in PIM Settings. Read and saved through services/check_in.py and
// services/check_in_many.py. It looks like the simple pages because it uses their styles.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	if (root.frappe && root.frappe.pages && root.frappe.pages["pim-many-photos"]) {
		var STYLE = `{% include "cetech_pim/pim/page/pim_home/pim_home.css" %}`;
		root.frappe.pages["pim-many-photos"].on_page_load = function (wrapper) {
			root.frappe.dom.set_style(STYLE);
			root.frappe.ui.make_app_page({ parent: wrapper, title: root.__("Photos of many products"), single_column: true });
			wrapper.pim_view = api.start(wrapper, root);
		};
		root.frappe.pages["pim-many-photos"].on_page_show = function (wrapper) {
			if (wrapper.pim_view) wrapper.pim_view.show();
		};
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var CHECK_IN = "cetech_pim.services.check_in.";
	var MANY = "cetech_pim.services.check_in_many.";
	var LONGEST_SIDE = 2000;
	var KINDS = ["image/jpeg", "image/png", "image/webp", "image/gif"];
	var ASK_EVERY = 4000;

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

	function count(number, one, many) {
		return number + " " + t(number === 1 ? one : many);
	}

	// ---- The photos, divided into products ----------------------------------------------------

	// In the order they were taken, whatever order the phone hands them over in.
	function inOrder(files) {
		return files.slice().sort(function (a, b) {
			return (a.lastModified || 0) - (b.lastModified || 0) || String(a.name).localeCompare(String(b.name), undefined, { numeric: true });
		});
	}

	// [[photo, ...], ...]: a photo marked `first` starts a product, and so does the first of all.
	function groups(photos) {
		var made = [];
		photos.forEach(function (photo) {
			if (photo.first || !made.length) made.push([]);
			made[made.length - 1].push(photo);
		});
		return made;
	}

	// A photo that leaves a product half sent (the connection was lost) starts afresh.
	function afresh(photo) {
		photo.check_in = null;
		photo.kept_before = false;
	}

	function everyFew(photos, few) {
		photos.forEach(function (photo, index) {
			afresh(photo);
			photo.first = few ? index % few === 0 : index === 0;
		});
	}

	// From this photo on it is another product.
	function split(photos, at) {
		groups(photos)
			.filter(function (group) {
				return group.indexOf(photos[at]) !== -1;
			})
			.forEach(function (group) {
				group.slice(group.indexOf(photos[at])).forEach(afresh);
			});
		photos[at].first = true;
	}

	// Where each photo of one product goes in its check-in. A photo of the pack is not shown to
	// customers when there is one of the product itself (check_in.py).
	function slots(photos) {
		var used = {};
		return photos.map(function (photo) {
			var kind = photo.pack ? "pack" : "item";
			var slot = used[kind] ? kind + "_more" : kind + "_front";
			used[kind] = true;
			return slot;
		});
	}

	function sortHtml(view) {
		var made = groups(view.photos);
		var html = '<section class="pim-card"><h2>' + esc(t("1. Choose the photos")) + '</h2><p class="pim-help">' + esc(t("Up to {0} at a time. They are put in the order they were taken.", [view.most_files])) + "</p>";
		if (!view.photos.length) return html + '<label class="pim-btn primary big wide pim-file">' + esc(t("Choose photos")) + input() + "</label></section>";
		html += '<label class="pim-btn wide pim-file">' + esc(t("Add more photos")) + input() + "</label></section>";
		html += '<section class="pim-card"><h2>' + esc(t("2. Which photos belong together?")) + '</h2><p class="pim-help">' + esc(t("If you took the same number of photos of each product, press that number. Then correct what is wrong below.")) + '</p><div class="pim-chips" role="group" aria-label="' + esc(t("Photos of each product")) + '">';
		[1, 2, 3, 4, 5].forEach(function (few) {
			html += '<button type="button" class="pim-chip" data-act="few" data-few="' + few + '" aria-pressed="' + (view.few === few) + '" aria-label="' + esc(count(few, "photo of each product", "photos of each product")) + '">' + few + "</button>";
		});
		html += "</div></section>";
		made.forEach(function (photos, at) {
			html += '<section class="pim-card"><h2>' + esc(t("Product {0}", [at + 1])) + ' <span class="pim-count">' + esc(count(photos.length, "photo", "photos")) + "</span></h2>";
			if (photos.length > view.most_photos) html += '<div class="pim-error">' + esc(t("One product can have {0} photos. Start a new product somewhere here, or remove some.", [view.most_photos])) + "</div>";
			html += '<div class="pim-pictures">';
			photos.forEach(function (photo, index) {
				html += chosenHtml(photo, at, index, view.photos.indexOf(photo) + 1);
			});
			html += "</div></section>";
		});
		var tooMany = made.some(function (photos) {
			return photos.length > view.most_photos;
		});
		return (
			html +
			'<div class="pim-error" role="alert"' + (view.trouble ? "" : " hidden") + ">" + esc(view.trouble) + "</div>" +
			'<button class="pim-btn primary big wide" data-act="keep"' + (tooMany || view.sending ? " disabled" : "") + ">" +
			esc(view.sending || (made.length === 1 ? t("Keep the photos of this product") : t("Keep the photos of these {0} products", [made.length]))) +
			"</button>"
		);
	}

	function input() {
		return '<input type="file" multiple accept="' + KINDS.join(",") + '" data-act="choose">';
	}

	function chosenHtml(photo, at, index, number) {
		var html = '<span class="pim-picture"><img alt="' + esc(t("Photo {0}", [number])) + '" src="' + esc(photo.url) + '"><span class="pim-many-tools">';
		function button(act, words) {
			html += '<button type="button" class="pim-btn small" data-act="' + act + '" data-photo="' + (number - 1) + '" aria-label="' + esc(t("Photo {0}", [number]) + ": " + words) + '">' + esc(words) + "</button>";
		}
		if (index) button("split", t("New product from here"));
		else if (at) button("join", t("Join to product {0}", [at]));
		button("pack", photo.pack ? t("Shows: the pack") : t("Shows: the product"));
		button("drop", t("Remove"));
		return html + "</span></span>";
	}

	// ---- The products waiting, confirmed several at a time ------------------------------------

	function rowsHtml(view) {
		if (!view.rows.length) return "";
		var unread = view.rows.filter(function (row) {
			return row.read_state === "Not read";
		}).length;
		var html = '<section class="pim-card"><h2>' + esc(t("Photos waiting to become products")) + ' <span class="pim-count">' + (view.rows.length + view.more) + '</span></h2><p class="pim-help">' + esc(t("Check the name and the kind, tick what is right, and make them together. Open one to see all its photos.")) + "</p>";
		if (view.reads && unread) html += '<button type="button" class="pim-btn wide" data-act="read">' + esc(unread === 1 ? t("Have the AI read the photos of 1 product") : t("Have the AI read the photos of {0} products", [unread])) + "</button>";
		html += '<form data-form="make">';
		view.rows.forEach(function (row, index) {
			html += rowHtml(view, row, index);
		});
		if (view.more) html += '<p class="pim-muted">' + esc(t("{0} more are shown when these are done.", [view.more])) + "</p>";
		var ticked = view.rows.filter(function (row) {
			return row.ticked;
		}).length;
		return html + '<div class="pim-error" role="alert"' + (view.failed ? "" : " hidden") + ">" + esc(view.failed) + '</div><button class="pim-btn primary big wide" type="submit"' + (ticked ? "" : " disabled") + ">" + esc(makeWords(ticked)) + "</button></form></section>";
	}

	function makeWords(ticked) {
		return ticked === 1 ? t("Make 1 product") : ticked ? t("Make {0} products", [ticked]) : t("Tick the products to make");
	}

	function rowHtml(view, row, index) {
		var id = "pim-many-" + index;
		var open = "/desk/pim-home/photos/" + encodeURIComponent(row.name);
		var html = '<div class="pim-many-row"><a href="' + open + '" aria-label="' + esc(t("Open these photos")) + '"><img class="pim-thumb big" alt="" src="' + esc(row.picture) + '"></a><div class="pim-many-main">';
		var note = count(row.count, "photo", "photos") + (row.by ? " · " + row.by : "");
		if (reading(row)) {
			return html + "<p><strong>" + esc(t("Reading the photos…")) + '</strong></p><p class="pim-help">' + esc(note) + "</p></div></div>";
		}
		html += '<div class="pim-field"><label for="' + id + '-name">' + esc(t("What is it called?")) + '</label><input id="' + id + '-name" data-row="' + index + '" data-box="product_name" maxlength="140" autocomplete="off" value="' + esc(row.product_name) + '"></div>';
		html += '<div class="pim-field"><label for="' + id + '-kind">' + esc(t("What kind of product is it?")) + '</label><select id="' + id + '-kind" data-row="' + index + '" data-box="family"><option value="">' + esc(t("Choose")) + "</option>";
		view.families.forEach(function (family) {
			html += '<option value="' + esc(family.value) + '"' + (family.value === row.family ? " selected" : "") + ">" + esc(family.label) + "</option>";
		});
		html += "</select></div>";
		var facts = [row.brand, row.manufacturer_model, note].filter(Boolean).join(" · ");
		html += '<p class="pim-help">' + esc(facts) + "</p>";
		// The provider is busy, perhaps for hours: the person need not wait for it.
		if (row.read_state === "Reading") html += '<p class="pim-help">' + esc(t("The AI cannot read these photos just now and tries again by itself. You can type it yourself.")) + "</p>";
		if (row.read_state === "Could not read") html += '<p class="pim-help">' + esc(row.read_message) + "</p>";
		if (row.take_again) html += '<p class="pim-help">' + esc(row.take_again === 1 ? t("1 photo is not clear.") : t("{0} photos are not clear.", [row.take_again])) + "</p>";
		if (row.same.length) html += '<p class="pim-error">' + esc(t("It may be here already: {0}. {1}.", [row.same[0].label, row.same[0].why])) + ' <a href="' + open + '">' + esc(t("Look")) + "</a></p>";
		if (row.message) html += '<p class="pim-error" role="alert">' + esc(row.message) + "</p>";
		return html + '<label class="pim-many-tick"><input type="checkbox" data-row="' + index + '" data-box="ticked"' + (row.ticked ? " checked" : "") + (ready(row) ? "" : " disabled") + "> " + esc(t("This is right")) + "</label></div></div>";
	}

	// Being read this minute. One that waits for a busy provider says so, and can be typed.
	function reading(row) {
		return row.read_state === "Reading" && !row.read_message;
	}

	function ready(row) {
		return !reading(row) && !!String(row.product_name || "").trim() && !!row.family;
	}

	// The server's rows, with what the person has typed or ticked since.
	function merged(before, now) {
		var typed = {};
		(before || []).forEach(function (row) {
			typed[row.name] = row;
		});
		return now.map(function (row) {
			var mine = typed[row.name];
			if (!mine) return row;
			row.changed = mine.changed || {};
			Object.keys(row.changed).forEach(function (box) {
				row[box] = row.changed[box];
			});
			row.ticked = !!mine.ticked && ready(row);
			row.message = mine.message;
			return row;
		});
	}

	function pageHtml(view) {
		var html = '<div class="pim-narrow pim-many"><div class="pim-bar-top"><a class="pim-btn link back" href="/desk/pim-home/photos">' + esc(t("Back to Start from photos")) + '</a><span class="pim-saved" role="status" aria-live="polite">' + esc(view.said) + "</span></div><h1>" + esc(t("Photos of many products")) + "</h1>";
		if (!view.on) return html + '<div class="pim-card"><p>' + esc(t("This is switched off. A PIM Manager switches it on in PIM Settings, under Extras for Pictures and Photos.")) + "</p></div></div>";
		if ((view.made || []).length) {
			html += '<div class="pim-card" role="status"><h2>' + esc(view.made.length === 1 ? t("1 product made") : t("{0} products made", [view.made.length])) + '</h2><ul class="pim-lines">';
			view.made.forEach(function (row) {
				html += '<li><a href="/desk/pim-home/product/' + encodeURIComponent(row.product) + '">' + esc(row.label) + "</a></li>";
			});
			html += "</ul></div>";
		}
		return html + (view.photos.length ? sortHtml(view) + rowsHtml(view) : rowsHtml(view) + sortHtml(view)) + "</div>";
	}

	// ---- The page itself ----------------------------------------------------------------------

	function start(wrapper, scope) {
		var frappe = scope.frappe;
		var el = scope.document.createElement("div");
		el.className = "pim-simple";
		wrapper.querySelector(".layout-main-section").appendChild(el);
		var view = null;
		var asking = null;

		function call(method, args) {
			return new Promise(function (resolve, reject) {
				frappe.call({
					method: method,
					args: args || {},
					callback: function (response) {
						resolve(response.message);
					},
					error: reject,
				});
			});
		}

		// What has the keyboard, as it can be found again once the page is drawn anew.
		function whereNow() {
			var at = scope.document.activeElement;
			if (!at || !el.contains(at)) return [];
			if (at.id) return ["#" + at.id];
			var data = at.dataset;
			if (data.box) return ['[data-box="' + data.box + '"][data-row="' + data.row + '"]'];
			if (data.photo) return ['[data-act="' + data.act + '"][data-photo="' + data.photo + '"]', '[data-act="pack"][data-photo="' + data.photo + '"]'];
			if (data.few) return ['[data-few="' + data.few + '"]'];
			return data.act ? ['[data-act="' + data.act + '"]'] : [];
		}

		function draw() {
			var at = scope.document.activeElement;
			var found = whereNow();
			var place = found.length && at.type === "text" ? at.selectionStart : null;
			el.innerHTML = pageHtml(view);
			var again = found.reduce(function (one, path) {
				return one || el.querySelector(path);
			}, null);
			if (again) {
				again.focus({ preventScroll: true });
				if (place && again.setSelectionRange) again.setSelectionRange(place, place);
			}
		}

		function show() {
			// Photos chosen and not kept yet stay when the person looks at something else and comes back.
			var before = view;
			call(MANY + "overview").then(
				function (page) {
					view = Object.assign({ photos: [], rows: [], more: 0, few: 0, made: [], said: "", trouble: "", failed: "", sending: "" }, before, page);
					view.rows = merged(before && before.rows, page.rows || []);
					draw();
					ask();
				},
				function () {
					el.innerHTML = '<div class="pim-card"><p>' + esc(t("This page could not be opened. Check your connection and try again.")) + '</p><button class="pim-btn primary" data-act="again">' + esc(t("Try again")) + "</button></div>";
				}
			);
		}

		function refresh(quiet) {
			return call(MANY + "rows").then(function (answer) {
				// Drawing again closes a box that is open, so only when there is something new.
				var now = JSON.stringify(answer);
				if (!quiet || now !== view.last) {
					view.rows = merged(view.rows, answer.rows);
					view.more = answer.more;
					draw();
				}
				view.last = now;
				ask();
			});
		}

		// While photos are being read, look now and then, and only while the page is on the screen.
		function ask() {
			scope.clearTimeout(asking);
			var reading = view.rows.some(function (row) {
				return row.read_state === "Reading";
			});
			if (!reading) return;
			asking = scope.setTimeout(function () {
				if (!el.isConnected || !el.offsetParent || view.sending) return ask();
				refresh(true).catch(ask);
			}, ASK_EVERY);
		}

		// A photo marked as made with AI is not made smaller: that would drop the mark.
		function smaller(file) {
			if (!scope.pimEveryPage || !scope.pimEveryPage.saysAI) return shrunk(file);
			return scope.pimEveryPage.saysAI(file).then(function (yes) {
				return yes ? file : shrunk(file);
			});
		}

		function shrunk(file) {
			return new Promise(function (resolve) {
				if (file.type === "image/gif") return resolve(file);
				var image = new scope.Image();
				var url = scope.URL.createObjectURL(file);
				image.onerror = function () {
					scope.URL.revokeObjectURL(url);
					resolve(file);
				};
				image.onload = function () {
					scope.URL.revokeObjectURL(url);
					var scale = Math.min(1, LONGEST_SIDE / Math.max(image.width, image.height));
					var canvas = scope.document.createElement("canvas");
					canvas.width = Math.round(image.width * scale);
					canvas.height = Math.round(image.height * scale);
					canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
					canvas.toBlob(
						function (blob) {
							resolve(!blob || blob.size >= file.size ? file : new scope.File([blob], file.name, { type: file.type }));
						},
						file.type,
						0.86
					);
				};
				image.src = url;
			});
		}

		function upload(file, name) {
			return smaller(file)
				.then(function (ready) {
					var form = new scope.FormData();
					form.append("file", ready, ready.name);
					form.append("doctype", "PIM Check In");
					form.append("docname", name);
					form.append("is_private", "1");
					return scope.fetch("/api/method/upload_file", {
						method: "POST",
						headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
						body: form,
					});
				})
				.then(function (response) {
					if (!response.ok) throw new Error("upload");
					return response.json();
				})
				.then(function (answer) {
					return answer.message.name;
				});
		}

		// One photo after the other. What was kept leaves the page, so that after a lost connection
		// the rest is sent by pressing again, and nothing is sent twice.
		function keep() {
			var all = view.photos.length;
			var done = 0;
			var work = Promise.resolve();
			view.trouble = "";
			groups(view.photos).forEach(function (photos) {
				var place = slots(photos);
				var kept = photos[0].check_in;
				photos.forEach(function (photo, index) {
					work = work
						.then(function () {
							view.sending = t("Keeping photo {0} of {1}…", [done + 1, all]);
							var button = el.querySelector('[data-act="keep"]');
							if (button) {
								button.disabled = true;
								button.textContent = view.sending;
							}
							if (kept) return kept;
							return call(CHECK_IN + "start").then(function (page) {
								kept = page.name;
								return kept;
							});
						})
						.then(function (name) {
							photos.forEach(function (one) {
								one.check_in = name;
							});
							return upload(photo.file, name).then(function (file) {
								return call(CHECK_IN + "add_photo", { check_in: name, slot: photo.kept_before ? place[index].replace("_front", "_more") : place[index], file: file });
							});
						})
						.then(function () {
							done += 1;
							var next = photos[index + 1];
							// The next photo of this product now leads what is left of it.
							if (next) {
								next.first = true;
								photos.slice(index + 1).forEach(function (one) {
									one.kept_before = true;
								});
							}
							scope.URL.revokeObjectURL(photo.url);
							view.photos.splice(view.photos.indexOf(photo), 1);
						});
				});
			});
			work.then(
				function () {
					view.said = done === 1 ? t("1 photo kept") : t("{0} photos kept", [done]);
				},
				function () {
					view.trouble = t("{0} of {1} photos were kept. Check your connection and press again for the rest.", [done, all]);
				}
			).then(function () {
				view.sending = "";
				view.few = 0;
				return refresh().catch(draw);
			}).then(function () {
				// The page is shorter now: show what came of it.
				var alert = view.trouble && el.querySelector(".pim-error:not([hidden])[role=alert]");
				(alert || el).scrollIntoView({ block: alert ? "center" : "start" });
			});
		}

		var acts = {
			again: show,
			few: function (button) {
				var few = Number(button.dataset.few);
				view.few = few;
				everyFew(view.photos, few);
				draw();
			},
			split: function (button) {
				split(view.photos, Number(button.dataset.photo));
				view.few = 0;
				draw();
			},
			join: function (button) {
				view.photos[button.dataset.photo].first = false;
				view.few = 0;
				draw();
			},
			pack: function (button) {
				var photo = view.photos[button.dataset.photo];
				photo.pack = !photo.pack;
				draw();
			},
			drop: function (button) {
				var at = Number(button.dataset.photo);
				var gone = view.photos.splice(at, 1)[0];
				// The next one takes over as the first of its product.
				if (gone.first && view.photos[at]) view.photos[at].first = true;
				scope.URL.revokeObjectURL(gone.url);
				draw();
			},
			keep: keep,
			read: function (button) {
				button.disabled = true;
				var work = Promise.resolve();
				view.rows.forEach(function (row) {
					if (row.read_state !== "Not read") return;
					work = work.then(function () {
						return call(CHECK_IN + "read", { check_in: row.name });
					});
				});
				// A limit reached is said by the server; the rows show how far it came.
				work.catch(function () {}).then(function () {
					refresh();
				});
			},
		};

		el.addEventListener("click", function (event) {
			var button = event.target.closest("button[data-act]");
			if (!button || button.disabled || (view && view.sending)) return;
			acts[button.dataset.act](button);
		});

		el.addEventListener("change", function (event) {
			var box = event.target;
			if (box.dataset.act === "choose") {
				if (view.sending) return;
				var files = Array.from(box.files).filter(function (file) {
					return KINDS.indexOf(file.type) !== -1;
				});
				var other = box.files.length - files.length;
				var room = Math.max(0, view.most_files - view.photos.length);
				view.trouble = other ? t("{0} files are not JPG, PNG, WebP or GIF pictures and were left out.", [other]) : "";
				if (files.length > room) view.trouble = t("Only the first {0} photos were taken. Keep these, then choose the rest.", [view.most_files]);
				inOrder(files)
					.slice(0, room)
					.forEach(function (file, index) {
						view.photos.push({ file: file, url: scope.URL.createObjectURL(file), first: !index, pack: false });
					});
				view.said = "";
				view.made = [];
				return draw();
			}
			if (!box.dataset.row) return;
			took(box);
			if (box.dataset.box !== "product_name") draw();
		});

		el.addEventListener("input", function (event) {
			var box = event.target;
			if (box.dataset.box !== "product_name") return;
			var row = took(box);
			var tick = el.querySelector('[data-box="ticked"][data-row="' + box.dataset.row + '"]');
			tick.disabled = !ready(row);
			tick.checked = row.ticked;
			words();
		});

		function words() {
			var button = el.querySelector('[data-form="make"] [type="submit"]');
			var ticked = view.rows.filter(function (row) {
				return row.ticked;
			}).length;
			button.disabled = !ticked;
			button.textContent = makeWords(ticked);
		}

		function took(box) {
			var row = view.rows[box.dataset.row];
			if (box.dataset.box === "ticked") row.ticked = box.checked;
			else {
				row[box.dataset.box] = box.value;
				row.changed = row.changed || {};
				row.changed[box.dataset.box] = box.value;
				row.message = "";
				if (!ready(row)) row.ticked = false;
			}
			return row;
		}

		el.addEventListener("submit", function (event) {
			event.preventDefault();
			var button = event.target.querySelector('[type="submit"]');
			if (button.disabled) return;
			button.disabled = true;
			button.textContent = t("Making the products…");
			scope.clearTimeout(asking);
			var chosen = view.rows.filter(function (row) {
				return row.ticked;
			});
			call(MANY + "make", {
				products: JSON.stringify(
					chosen.map(function (row) {
						return { check_in: row.name, product_name: row.product_name, product_family: row.family, brand: row.brand, manufacturer_model: row.manufacturer_model };
					})
				),
			}).then(
				function (answer) {
					view.made = answer.made;
					view.failed = answer.failed.length ? (answer.failed.length === 1 ? t("1 product was not made. The reason is beside it.") : t("{0} products were not made. The reason is beside each.", [answer.failed.length])) : "";
					view.rows.forEach(function (row) {
						row.ticked = false;
						answer.failed.forEach(function (one) {
							if (one.check_in === row.name) row.message = one.message;
						});
					});
					refresh().then(function () {
						el.scrollIntoView({ block: "start" });
					});
				},
				draw
			);
		});

		return { show: show };
	}

	return { start: start, inOrder: inOrder, groups: groups, everyFew: everyFew, split: split, slots: slots, merged: merged, ready: ready, pageHtml: pageHtml };
});
