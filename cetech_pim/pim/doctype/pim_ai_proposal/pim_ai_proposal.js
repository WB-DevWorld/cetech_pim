// A proposal: each value the AI provider proposed for a product, the evidence it names, what
// the product holds now, and Accept, Change or Refuse.
//
// An accepted value is written to the product as ordinary draft content, by the server, under
// the person's own permissions and the product's own locks; the product then goes through
// review and approval as after any change. A value marked for a specialist is accepted by a
// PIM Manager, with a note. Nothing is shown as done before the server has answered, and the
// Change and Accept windows keep what was typed until the server has accepted it.
//
// A long description is shown formatted, as its text editor on the product shows it, from HTML
// the server has cleaned (only paragraphs, lists, emphasis, headings and tables; no picture,
// link or style). Every other value is shown as text.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimAiProposal = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM AI Proposal", {
			refresh: function (frm) {
				api.mount(frm, api.desk(root));
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var VIEW_METHOD = "cetech_pim.services.ai.decisions.proposal_view";
	var DECIDE_METHOD = "cetech_pim.services.ai.decisions.decide";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function format(text, values) {
		return translate(text).replace(/\{(\d+)\}/g, function (match, index) {
			return values[index] === undefined ? match : values[index];
		});
	}

	function escapeHtml(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	// Text is shown as text: tags a provider wrote are shown, never run.
	function shownText(text) {
		return '<div style="white-space:pre-wrap">' + escapeHtml(text) + "</div>";
	}

	// A long description, formatted. The HTML comes from the server, which kept only the tags
	// above and no attribute (`decisions.rich_html`).
	function shownRich(html) {
		return '<div class="pim-rich-text">' + (html || "") + "</div>";
	}

	function shownValue(value, text, html) {
		return value.rich ? shownRich(html) : shownText(text);
	}

	function desk(scope) {
		var frappe = scope.frappe;
		return {
			call: function (options) {
				return frappe.call(options);
			},
			dialog: function (options) {
				return new frappe.ui.Dialog(options);
			},
			confirm: function (message, yes) {
				frappe.confirm(message, yes);
			},
			alert: function (message) {
				frappe.show_alert({ message: message, indicator: "green" });
			},
		};
	}

	function waitingLine(count) {
		if (!count) return translate("Every value has been decided.");
		return count === 1
			? translate("1 value waits for a decision.")
			: format("{0} values wait for a decision.", [count]);
	}

	function evidenceHtml(rows) {
		if (!rows || !rows.length) return "";
		var html = '<div class="text-muted small">' + escapeHtml(translate("Evidence named:")) + "<ul>";
		rows.forEach(function (row) {
			html +=
				"<li>" +
				(row.picture_url
					? '<img src="' + escapeHtml(row.picture_url) + '" alt="" style="max-height:40px;margin-right:6px">'
					: "") +
				escapeHtml(row.kind) +
				": " +
				escapeHtml(row.summary) +
				(row.source
					? '<div class="text-muted small">' + escapeHtml(format("Where it came from: {0}", [row.source])) + "</div>"
					: "") +
				"</li>";
		});
		return html + "</ul></div>";
	}

	function decisionHtml(value) {
		if (value.decision === "Waiting") return "";
		var who = value.decided_by ? " " + format("by {0}", [value.decided_by]) : "";
		var line;
		if (value.decision === "Refused") {
			line = translate("Refused") + who + ". " + translate("Nothing was put on the product.");
		} else if (value.decision === "Changed and accepted") {
			line = translate("Changed and accepted") + who + ". " + translate("Put on the product:");
		} else {
			line = translate("Accepted") + who + ". " + translate("Put on the product:");
		}
		// A refusal is not a success: it is shown in grey.
		var box = value.decision === "Refused" ? "alert alert-secondary" : "alert alert-success";
		var html = '<div class="' + box + '" style="margin:8px 0 0">' + escapeHtml(line);
		if (value.decision !== "Refused") html += shownValue(value, value.final, value.final_html);
		if (value.note) html += '<div class="small">' + escapeHtml(translate("Note")) + ": " + escapeHtml(value.note) + "</div>";
		return html + "</div>";
	}

	function buttonsHtml(value) {
		if (value.decision !== "Waiting") return "";
		var html = "";
		if (value.lock) {
			html += '<p class="text-warning small">' + escapeHtml(value.lock) + "</p>";
		}
		var buttons = [];
		if (value.may_accept) {
			buttons.push(
				'<button class="btn btn-primary btn-xs pim-decide" data-row="' +
					escapeHtml(value.row) +
					'" data-decision="accept">' +
					escapeHtml(translate("Accept")) +
					"</button>"
			);
			buttons.push(
				'<button class="btn btn-default btn-xs pim-decide" data-row="' +
					escapeHtml(value.row) +
					'" data-decision="change">' +
					escapeHtml(translate("Change")) +
					"</button>"
			);
		}
		if (value.may_refuse) {
			buttons.push(
				'<button class="btn btn-default btn-xs pim-decide" data-row="' +
					escapeHtml(value.row) +
					'" data-decision="refuse">' +
					escapeHtml(translate("Refuse")) +
					"</button>"
			);
		}
		if (buttons.length) html += '<div style="margin-top:8px">' + buttons.join(" ") + "</div>";
		return html;
	}

	function valueHtml(value) {
		var html = '<div class="pim-proposed-value" style="border:1px solid var(--border-color);border-radius:6px;padding:10px;margin-bottom:10px">';
		html += "<strong>" + escapeHtml(value.label) + "</strong>";
		if (value.risk) {
			html +=
				' <span class="indicator-pill orange">' +
				escapeHtml(format("For a specialist: {0}", [value.risk])) +
				"</span>";
			// Who may accept it matters only while it waits.
			if (value.decision === "Waiting") {
				html +=
					'<div class="text-muted small">' +
					escapeHtml(translate("A PIM Manager accepts this value, with a note. An Editor may refuse it.")) +
					"</div>";
			}
		}
		html += '<div class="row" style="margin-top:6px"><div class="col-sm-6"><div class="text-muted small">' +
			escapeHtml(translate("Proposed")) +
			"</div>" +
			shownValue(value, value.proposed, value.proposed_html) +
			'</div><div class="col-sm-6"><div class="text-muted small">' +
			escapeHtml(translate("On the product now")) +
			"</div>" +
			(value.current
				? shownValue(value, value.current, value.current_html)
				: '<div class="text-muted">' + escapeHtml(translate("Nothing yet")) + "</div>") +
			"</div></div>";
		// Plain code looked for the value's words in the sources it names (D72). It decides nothing.
		if (value.not_found) {
			html +=
				'<div class="text-warning small" style="margin-top:6px">' +
				escapeHtml(translate("Not found in the source: check it yourself.")) +
				"</div>";
		}
		html += evidenceHtml(value.evidence);
		html += decisionHtml(value);
		html += buttonsHtml(value);
		return html + "</div>";
	}

	function viewHtml(view) {
		var html = "<p>" + escapeHtml(format("Product: {0}, at the stage {1}.", [view.product_name, view.stage])) + " ";
		html += escapeHtml(waitingLine(view.waiting)) + "</p>";
		if (view.approved_note) html += '<p class="text-warning">' + escapeHtml(view.approved_note) + "</p>";
		(view.locks || []).forEach(function (lock) {
			html += '<p class="text-warning">' + escapeHtml(lock) + "</p>";
		});
		if (!view.may_decide) {
			html +=
				'<p class="text-muted">' +
				escapeHtml(translate("A PIM Editor or a PIM Manager decides on these values. Your login may read them.")) +
				"</p>";
		}
		(view.values || []).forEach(function (value) {
			html += valueHtml(value);
		});
		if (!(view.values || []).length) {
			html += '<p class="text-muted">' + escapeHtml(translate("No value could be proposed from the evidence.")) + "</p>";
		}
		var questions = view.questions || [];
		if (questions.length) {
			html +=
				"<h5>" +
				escapeHtml(translate("Questions: what the evidence did not say")) +
				'</h5><p class="text-muted small">' +
				escapeHtml(translate("These stay empty on the product until someone finds the answer and enters it by hand.")) +
				"</p><ul>";
			questions.forEach(function (question) {
				html += "<li><strong>" + escapeHtml(question.label) + "</strong>: " + escapeHtml(question.question) + "</li>";
			});
			html += "</ul>";
		}
		return html;
	}

	function panel(frm) {
		var field = frm.fields_dict && frm.fields_dict.review_panel;
		return field && field.$wrapper ? field.$wrapper : null;
	}

	function render(frm, services, view) {
		frm._pimView = view;
		var wrapper = panel(frm);
		if (!wrapper) return;
		wrapper.html(viewHtml(view));
		wrapper.off("click", ".pim-decide");
		wrapper.on("click", ".pim-decide", function () {
			var row = this.getAttribute("data-row");
			var decision = this.getAttribute("data-decision");
			var value = (view.values || []).filter(function (item) {
				return item.row === row;
			})[0];
			if (value) act(frm, services, value, decision);
		});
	}

	// The window, when there is one, stays open with what was typed until the server has
	// accepted the decision; a refusal leaves the text in it to correct.
	function send(frm, services, value, decision, values, dialog) {
		values = values || {};
		var button = dialog && typeof dialog.get_primary_btn === "function" ? dialog.get_primary_btn() : null;
		if (button) button.prop("disabled", true);
		services.call({
			method: DECIDE_METHOD,
			args: {
				proposal: frm.doc.name,
				row: value.row,
				decision: decision,
				value: values.value,
				unit: values.unit,
				note: values.note,
			},
			freeze: true,
			callback: function (response) {
				var view = response && response.message;
				if (!view) return;
				if (dialog) dialog.hide();
				render(frm, services, view);
				services.alert(
					decision === "refuse"
						? translate("The value was refused. Nothing was put on the product.")
						: translate("The value was put on the product. It goes through review and approval as any change does.")
				);
				// The status at the top is the record's own: when the last value is decided, the
				// form is loaded again so it reads All decided.
				if (view.status && frm.doc.status !== view.status && typeof frm.reload_doc === "function") {
					frm.reload_doc();
				}
			},
			always: function () {
				if (button) button.prop("disabled", false);
			},
		});
	}

	function act(frm, services, value, decision) {
		if (decision === "refuse") {
			services.confirm(escapeHtml(format("Refuse {0}? It is not put on the product.", [value.label])), function () {
				send(frm, services, value, "refuse");
			});
			return "confirm";
		}
		if (decision === "accept" && !value.risk) {
			send(frm, services, value, "accept");
			return "sent";
		}
		var fields = [];
		if (decision === "change") {
			fields.push({
				// The same kind of box as on the product: a text editor for a long description,
				// plain text for everything else.
				fieldtype: value.rich ? "Text Editor" : value.is_long ? "Small Text" : "Data",
				fieldname: "value",
				label: value.label,
				reqd: 1,
				default: value.proposed_value,
			});
			if (value.takes_unit) {
				fields.push({ fieldtype: "Link", fieldname: "unit", label: translate("Unit"), options: "UOM", default: value.proposed_unit });
			}
		}
		fields.push({
			fieldtype: "Small Text",
			fieldname: "note",
			label: translate("Note"),
			reqd: value.risk ? 1 : 0,
			description: value.risk
				? translate("Why this value is right, for example where on the label or in which document it was read.")
				: translate("Optional."),
		});
		var dialog = services.dialog({
			title: decision === "change" ? format("Change {0}", [value.label]) : format("Accept {0}", [value.label]),
			fields: fields,
			size: value.rich ? "large" : undefined,
			primary_action_label: translate("Put it on the product"),
			primary_action: function (values) {
				send(frm, services, value, decision, values, dialog);
			},
		});
		dialog.show();
		return dialog;
	}

	function mount(frm, services) {
		if (!frm || !frm.doc || !frm.doc.name || (typeof frm.is_new === "function" && frm.is_new())) return false;
		if (typeof frm.disable_save === "function") frm.disable_save();
		services.call({
			method: VIEW_METHOD,
			args: { proposal: frm.doc.name },
			callback: function (response) {
				var view = response && response.message;
				if (view) render(frm, services, view);
			},
		});
		return true;
	}

	return {
		desk: desk,
		mount: mount,
		render: render,
		viewHtml: viewHtml,
		valueHtml: valueHtml,
		waitingLine: waitingLine,
		act: act,
		send: send,
		escapeHtml: escapeHtml,
	};
});
