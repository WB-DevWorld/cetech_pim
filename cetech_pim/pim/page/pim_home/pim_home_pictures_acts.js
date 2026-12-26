// What the buttons of the pictures do, and how a picture is sent.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

function chooseForShop(surface, change) {
	saved(t("Saving…"));
	return call(SHOPS + "choose", Object.assign({ name: view.id, surface: surface }, change)).then(
		function (product) {
			took_product(product);
			saved(t("Saved"));
		},
		redraw
	);
}

// ---- Pictures -------------------------------------------------------------------------

// A photo marked as made with AI is not made smaller: that would drop the mark.
function smaller(file) {
	if (!scope.pimEveryPage || !scope.pimEveryPage.saysAI) return shrunk(file);
	return scope.pimEveryPage.saysAI(file).then(function (yes) {
		return yes ? file : shrunk(file);
	});
}

function shrunk(file) {
	return new Promise(function (resolve) {
		if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size < 600000) return resolve(file);
		var image = new scope.Image();
		var url = scope.URL.createObjectURL(file);
		image.onerror = function () {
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
					if (!blob || blob.size >= file.size) return resolve(file);
					resolve(new scope.File([blob], file.name, { type: file.type }));
				},
				file.type,
				0.86
			);
		};
		image.src = url;
	});
}

function upload(file, name, doctype) {
	return smaller(file).then(function (ready) {
		var form = new scope.FormData();
		form.append("file", ready, ready.name);
		form.append("doctype", doctype || "PIM Product Model");
		form.append("docname", name);
		form.append("is_private", "1");
		return scope
			.fetch("/api/method/upload_file", {
				method: "POST",
				headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
				body: form,
			})
			.then(function (response) {
				if (!response.ok) throw new Error("upload");
				return response.json();
			})
			.then(function (answer) {
				return answer.message.name;
			});
	});
}

// One after the other: two pictures placed on one product at once get in each other's way.
function addPictures(files, product, hasMain, tell) {
	var problems = [];
	return files
		.reduce(function (before, file, index) {
			return before.then(function () {
				if (tell) tell(index + 1, files.length);
				return upload(file, product)
					.then(function (name) {
						var role = hasMain ? "alternate_image" : "primary_image";
						return call(PICTURES + "add_product_picture", { product_model: product, file: name, media_role: role });
					})
					.then(
						function () {
							hasMain = true;
						},
						function () {
							problems.push(file.name);
						}
					);
			});
		}, Promise.resolve())
		.then(function () {
			if (problems.length) {
				frappe.msgprint(esc(t("Not added: {0}. Choose a JPG, PNG, WebP or GIF picture and try again.", [problems.join(", ")])));
			}
		});
}

function hasMain(product) {
	return product.pictures.some(function (picture) {
		return picture.is_main;
	});
}

// Which colour, size or other version a picture shows. Nothing ticked: every version.
function askVersions(picture) {
	var boxes = [];
	var fields = [{ fieldtype: "HTML", options: '<p class="text-muted">' + esc(t("Tick what it shows. A shop then shows it when a customer chooses that. Tick nothing if it stands for every version.")) + "</p>" }];
	view.product.picture_versions.forEach(function (kind) {
		fields.push({ fieldtype: "Section Break", label: esc(kind.label) });
		kind.values.forEach(function (value) {
			var name = "v" + boxes.length;
			boxes.push({ name: name, attribute: kind.attribute, key: value.key });
			fields.push({
				fieldtype: "Check",
				fieldname: name,
				label: esc(value.label),
				default: picture.versions.some(function (row) {
					return row.attribute === kind.attribute && row.key === value.key;
				})
					? 1
					: 0,
			});
		});
	});
	var dialog = new frappe.ui.Dialog({
		title: t("Which version does this picture show?"),
		fields: fields,
		primary_action_label: t("Save"),
		primary_action: function (values) {
			dialog.disable_primary_action();
			call(VERSION_PICTURES + "mark", {
				product_media: picture.product_media,
				versions: JSON.stringify(
					boxes
						.filter(function (box) {
							return values[box.name];
						})
						.map(function (box) {
							return { attribute: box.attribute, key: box.key };
						})
				),
			}).then(
				function (product) {
					dialog.hide();
					took_product(product);
					saved(t("Saved"));
				},
				function () {
					dialog.enable_primary_action();
				}
			);
		},
	});
	dialog.show();
}

// Which way of selling a picture shows, such as the carton (D77). Nothing ticked: every way.
function askUnits(picture) {
	var boxes = [];
	var fields = [{ fieldtype: "HTML", options: '<p class="text-muted">' + esc(t("Tick what the picture shows, such as the carton or the pallet. A shop can then show it with that pack. Tick nothing if it stands for every way the product is sold.")) + "</p>" }];
	(view.product.picture_units || []).forEach(function (unit) {
		var name = "u" + boxes.length;
		boxes.push({ name: name, key: unit.key });
		fields.push({
			fieldtype: "Check",
			fieldname: name,
			label: esc(unit.label),
			default: (picture.units || []).some(function (row) {
				return row.key === unit.key;
			})
				? 1
				: 0,
		});
	});
	var dialog = new frappe.ui.Dialog({
		title: t("Which pack does this picture show?"),
		fields: fields,
		primary_action_label: t("Save"),
		primary_action: function (values) {
			dialog.disable_primary_action();
			call(UNIT_PICTURES + "mark", {
				product_media: picture.product_media,
				units: JSON.stringify(
					boxes
						.filter(function (box) {
							return values[box.name];
						})
						.map(function (box) {
							return box.key;
						})
				),
			}).then(
				function (product) {
					dialog.hide();
					took_product(product);
					saved(t("Saved"));
				},
				function () {
					dialog.enable_primary_action();
				}
			);
		},
	});
	dialog.show();
}

Object.assign(acts, {
	white: function (button) {
		var mine = view;
		busy(button, true);
		call(WHITE + "make_white_backgrounds", { product: view.id }).then(
			function (answer) {
				if (view !== mine) return;
				took_product(answer.product);
				if (answer.made) return focus(".pim-white button");
				var again = el.querySelector('[data-act="white"]');
				if (!again) return;
				again.focus({ preventScroll: true });
				var why = answer.not_cleared.map(function (row) {
					return row.why;
				});
				complain(again, why.join(" ") || t("Every picture has a clean copy already, or could not be opened."));
				again.scrollIntoView({ block: "center" });
			},
			function () {
				busy(button, false);
			}
		);
	},
	// One picture only: the others are left as they are.
	"white-one": function (button) {
		var mine = view;
		busy(button, true);
		call(WHITE + "make_white_backgrounds", { product: view.id, product_media: button.dataset.placement }).then(
			function (answer) {
				if (view !== mine) return;
				took_product(answer.product);
				if (answer.made) return focus(".pim-white button");
				var why = answer.not_cleared.map(function (row) {
					return row.why;
				});
				frappe.msgprint({ title: t("No white background was made"), message: esc(why.join(" ") || t("This picture has a clean copy already, or could not be opened.")), indicator: "orange" });
			},
			function () {
				busy(button, false);
			}
		);
	},
	"white-choose": function (button) {
		var mine = view;
		busy(button, true);
		call(WHITE + "choose_white_background", { copy: button.dataset.copy, decision: button.dataset.decision }).then(
			function (product) {
				if (view !== mine) return;
				took_product(product);
				saved(t("Saved"));
				focus(product.white_backgrounds && product.white_backgrounds.copies.length ? ".pim-white button" : '.pim-part[data-key="pictures"] .pim-part-head');
			},
			function () {
				busy(button, false);
			}
		);
	},
	main: function (button) {
		call("make_main_picture", { product_media: button.dataset.placement }, { freeze: true }).then(took_product, said);
	},
	earlier: function (button) {
		var id = button.dataset.placement;
		saved(t("Saving…"));
		call(VERSION_PICTURES + "arrange", { name: view.id, order: JSON.stringify(pictureOrder(view.product.pictures, id)) }).then(function (product) {
			took_product(product);
			saved(t("Saved"));
			var again = [].filter.call(el.querySelectorAll('[data-act="earlier"], [data-act="main"]'), function (at) {
				return at.dataset.placement === id;
			}).pop();
			if (again) again.focus({ preventScroll: true });
		}, said);
	},
	"picture-versions": function (button) {
		var picture = view.product.pictures.filter(function (row) {
			return row.product_media === button.dataset.placement;
		})[0];
		askVersions(picture);
	},
	"picture-units": function (button) {
		var picture = view.product.pictures.filter(function (row) {
			return row.product_media === button.dataset.placement;
		})[0];
		askUnits(picture);
	},
	describe: function (button) {
		var picture = view.product.pictures.filter(function (row) {
			return row.product_media === button.dataset.placement;
		})[0];
		askWords(
			t("What does this picture show?"),
			t("One sentence, for example: Red claw hammer with a wooden handle"),
			t("Save"),
			function (text) {
				return call(PICTURES + "describe_picture", { product_media: picture.product_media, text: text || "" }).then(function (answer) {
					picture.alt_text = answer.alt_text;
					redraw();
					saved(t("Saved"));
				});
			},
			picture.alt_text
		);
	},
	"shop-earlier": function (button) {
		var surface = button.dataset.surface;
		var file = button.dataset.file;
		chooseForShop(surface, { chosen: JSON.stringify(shopOrder(view.product.shops, surface, file, "earlier")) }).then(function () {
			var again = [].filter.call(el.querySelectorAll('[data-act="shop-earlier"], [data-act="shop-file"]'), function (at) {
				return at.dataset.surface === surface && at.dataset.file === file;
			});
			if (again.length) again[again.length - 1].focus({ preventScroll: true });
		});
	},
	"remove-picture": function (button) {
		frappe.confirm(t("Remove this picture?"), function () {
			call(PICTURES + "remove_product_picture", { product_media: button.dataset.placement }, { freeze: true })
				.then(reload, said);
		});
	},
});
