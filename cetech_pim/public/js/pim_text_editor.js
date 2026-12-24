// The text editor for a product's descriptions (D59): one editor for the simple product page, for
// words in other languages and places, and for the full forms. It is the desk's own text editor
// with only the buttons a shop can show, a counter, and a paste from Word, Google Docs or a web
// page that keeps headings, lists, tables, bold and links and leaves fonts and colours behind.
//
// The server tidies what is saved (services/description_html.py) and has the last word.
//
//   pimTextEditor.mount(box, { kind: "short" | "long", html, most, least, label, onSave, onDirty })

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	root.pimTextEditor = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form && root.frappe.ui.form.on) api.forms(root.frappe);
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var SAVE_AFTER = 1500;
	var TOOLBAR = {
		short: [["bold", "italic", "clean"]],
		long: [
			[{ header: [2, 3, false] }],
			["bold", "italic", "underline"],
			[{ list: "bullet" }, { list: "ordered" }],
			["link"],
			[{ align: [] }],
			[
				{
					table: [
						"insert-table",
						"insert-row-above",
						"insert-row-below",
						"insert-column-right",
						"insert-column-left",
						"delete-row",
						"delete-column",
						"delete-table",
					],
				},
			],
			["clean"],
		],
	};
	// What the editor may hold. Anything else in a paste keeps its words and loses its looks.
	var FORMATS = {
		short: ["bold", "italic"],
		long: [
			"header",
			"bold",
			"italic",
			"underline",
			"script",
			"list",
			"indent",
			"link",
			"align",
			"blockquote",
			"table",
			"table-row",
			"table-body",
			"table-container",
			"Break",
		],
	};

	function t(text, values) {
		var out = typeof root.__ === "function" ? root.__(text) : text;
		(values || []).forEach(function (value, index) {
			out = out.split("{" + index + "}").join(value);
		});
		return out;
	}

	// The characters a customer reads: runs of white space are one, as the server counts them.
	function count(text) {
		return String(text || "")
			.replace(/[\u200b\ufeff]/g, "")
			.replace(/\s+/g, " ")
			.trim().length;
	}

	// The line under a box: how long it is, and what that means.
	function counter(size, least, most) {
		var words = t("{0} of {1} characters", [size, most]);
		if (size > most) return { tone: "over", text: words + ". " + t("{0} too many", [size - most]) };
		if (size && least && size < least) return { tone: "low", text: words + ". " + t("At least {0} is better", [least]) };
		return { tone: size ? "good" : "", text: words };
	}

	// The editor knows no header cells and only the headings on its buttons. The server makes a
	// first row in bold a header row again.
	function toEditor(html) {
		var text = String(html || "");
		return text
			.replace(/<th\b([^>]*)>/gi, "<td$1><strong>")
			.replace(/<\/th\s*>/gi, "</strong></td>")
			.replace(/<(\/?)h1\b/gi, "<$1h2")
			.replace(/<(\/?)h[456]\b/gi, "<$1h3");
	}

	// What opening this text here would lose, so nobody loses it without knowing.
	function wouldLose(html) {
		var text = String(html || "");
		var found = [];
		if (/\b(col|row)span\s*=\s*["']?(?!1\b)\d/i.test(text)) found.push(t("joined table cells"));
		if (/<img\b/i.test(text)) found.push(t("a picture"));
		if (/<(iframe|video|audio)\b/i.test(text)) found.push(t("a video"));
		return found;
	}

	function isPicture(file) {
		return /^image\//.test((file && file.type) || "");
	}

	// Pictures pasted or dropped into the words: only the words are taken.
	function picturesIn(data) {
		var files = [].slice.call((data && data.files) || []);
		return files.length > 0 && files.every(isPicture) && !(data.getData && data.getData("text/html").replace(/<meta[^>]*>|<img[^>]*>|<\/?(html|body)>|<!--.*?-->/gi, "").trim());
	}

	function mount(box, options) {
		var o = options || {};
		var frappe = root.frappe;
		var doc = root.document;
		var kind = o.kind === "short" ? "short" : "long";
		var foot = doc.createElement("div");
		var holder = doc.createElement("div");
		var dirty = false;
		var timer = null;
		box.innerHTML = "";
		box.classList.add("pim-editor", "pim-editor-" + kind);
		foot.className = "pim-length";
		// Read out when it changes tone, not at every letter.
		foot.setAttribute("aria-live", "off");
		box.append(holder, foot);

		var control = frappe.ui.form.make_control({
			parent: holder,
			df: {
				fieldtype: "Text Editor",
				fieldname: "pim_" + kind + "_text",
				label: "",
				placeholder: o.placeholder || " ",
				get_toolbar_options: function () {
					return TOOLBAR[kind];
				},
			},
		});
		var settings = control.get_quill_options.bind(control);
		control.get_quill_options = function () {
			var made = settings();
			made.formats = FORMATS[kind];
			if (kind === "short") delete made.modules.table;
			// It looks for pictures to drag larger, and turns typed addresses into links.
			delete made.modules.imageResize;
			delete made.modules.magicUrl;
			return made;
		};
		control.refresh();
		if (!control.quill) control.make_input();
		var quill = control.quill;
		var convert = quill.clipboard.convert.bind(quill.clipboard);
		quill.clipboard.convert = function (what, formats) {
			return convert(Object.assign({}, what, { html: what.html ? toEditor(what.html) : what.html }), formats);
		};
		var edge = quill.root;
		edge.setAttribute("role", "textbox");
		edge.setAttribute("aria-multiline", "true");
		if (o.label) edge.setAttribute("aria-label", o.label);
		if (o.id) edge.id = o.id;

		function size() {
			return count(quill.getText());
		}

		function draw() {
			var now = counter(size(), o.least, o.most);
			foot.textContent = now.text;
			foot.className = "pim-length" + (now.tone ? " " + now.tone : "");
		}

		function value() {
			return size() ? control.get_input_value() : "";
		}

		function save() {
			root.clearTimeout(timer);
			timer = null;
			if (!dirty) return;
			dirty = false;
			if (o.onSave) o.onSave(value());
		}

		function set(html) {
			quill.setContents(quill.clipboard.convert({ html: html || "", text: "" }), "silent");
			if (quill.history) quill.history.clear();
			dirty = false;
			draw();
		}

		function noPictures(event) {
			var data = event.clipboardData || event.dataTransfer;
			if (!picturesIn(data)) return;
			event.preventDefault();
			event.stopImmediatePropagation();
			frappe.show_alert({
				message: t("Add pictures under Pictures, not in the words. There they are checked, described and sent to every shop."),
				indicator: "orange",
			}, 8);
		}

		edge.addEventListener("paste", noPictures, true);
		edge.addEventListener("drop", noPictures, true);
		set(o.html);
		quill.on("text-change", function (_change, _before, source) {
			draw();
			if (source !== "user") return;
			dirty = true;
			if (o.onDirty) o.onDirty(value());
			root.clearTimeout(timer);
			if (o.onSave) timer = root.setTimeout(save, SAVE_AFTER);
		});
		// Leaving the box saves at once. A press on its own buttons is not leaving it.
		box.addEventListener("focusout", function (event) {
			if (!box.contains(event.relatedTarget)) save();
		});
		return {
			get: value,
			set: set,
			save: save,
			size: size,
			focus: function () {
				quill.focus();
			},
		};
	}

	// ---- The full forms -----------------------------------------------------------------------

	// The boxes a full form shows with this editor: the field on the form, the one that is kept.
	var ON_FORM = {
		"PIM Localized Content": { short_description: "short_description_html", long_description: "long_description" },
		"PIM Local Text": { long_description: "long_description" },
	};

	function asParagraphs(text) {
		return String(text || "")
			.split(/\r?\n/)
			.filter(function (line) {
				return line.trim();
			})
			.map(function (line) {
				return "<p>" + line.trim().replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") + "</p>";
			})
			.join("");
	}

	function onForm(frm, limits) {
		var boxes = ON_FORM[frm.doctype];
		Object.keys(boxes).forEach(function (fieldname) {
			var field = frm.fields_dict[fieldname];
			var kept = boxes[fieldname];
			if (!field || !field.$wrapper) return;
			var html = frm.doc[kept] || (kept === fieldname ? "" : asParagraphs(frm.doc[fieldname]));
			var lost = wouldLose(html);
			var mine = field.$wrapper[0].parentNode.querySelector('.pim-on-form[data-field="' + fieldname + '"]');
			// The form's own box stays for whoever may only read, and for a text this editor would spoil.
			var own = field.disp_status !== "Write" || lost.length > 0;
			field.$wrapper.toggle(own);
			if (own) {
				if (mine) mine.remove();
				return;
			}
			if (!mine) {
				mine = root.document.createElement("div");
				mine.className = "pim-on-form form-group";
				mine.dataset.field = fieldname;
				var label = root.document.createElement("label");
				label.className = "control-label";
				label.textContent = t(field.df.label);
				mine.append(label, root.document.createElement("div"));
				field.$wrapper[0].after(mine);
				mine.pim_editor = mount(mine.lastChild, {
					kind: fieldname === "short_description" ? "short" : "long",
					most: fieldname === "short_description" ? limits.short : limits.long,
					least: fieldname === "short_description" ? limits.short_at_least : limits.long_at_least,
					label: t(field.df.label),
					onDirty: function (value) {
						mine.pim_written = value;
						frm.doc[kept] = value;
						// The plain words follow the formatted ones; an emptied box empties both.
						if (kept !== fieldname && !value) frm.doc[fieldname] = "";
						frm.dirty();
					},
				});
			}
			if (mine.pim_shown !== frm.doc.name || (frm.doc[kept] || "") !== (mine.pim_written || "")) mine.pim_editor.set(html);
			mine.pim_shown = frm.doc.name;
			mine.pim_written = frm.doc[kept] || "";
		});
	}

	function forms(frappe) {
		var limits = null;
		Object.keys(ON_FORM).forEach(function (doctype) {
			frappe.ui.form.on(doctype, {
				refresh: function (frm) {
					limits = limits || frappe.xcall("cetech_pim.services.description_html.limits");
					limits.then(
						function (most) {
							onForm(frm, most);
						},
						function () {
							// Without the limits the form's own boxes stay.
							limits = null;
						}
					);
				},
			});
		});
	}

	return { mount: mount, count: count, counter: counter, toEditor: toEditor, wouldLose: wouldLose, picturesIn: picturesIn, asParagraphs: asParagraphs, forms: forms };
});
