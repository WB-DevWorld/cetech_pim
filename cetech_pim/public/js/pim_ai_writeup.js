// Product page: the Write-up menu.
//
// Evidence: what a write-up may be based on (the product's pictures and documents, the shop's
// present text, notes typed by staff), each row ticked or not for the next run.
// Write a proposal: asks the server to start a run for this product. The AI provider's answer
// becomes a proposal; nothing on the product changes until a person accepts a value on it.
// Proposals: the list of this product's proposals.
// Cleaned copies of the pictures: made on the site, shown beside the originals, used only when
// accepted. Made and accepted only while the product is in Draft or Enrichment.
// Nothing is said to be done before the server has answered.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimAiWriteup = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Model", {
			refresh: function (frm) {
				api.mount(frm, api.desk(root));
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var GROUP = "Write-up";
	var EVIDENCE_LABEL = "Evidence";
	var WRITE_LABEL = "Write a proposal";
	var PROPOSALS_LABEL = "Proposals";
	var COPIES_LABEL = "Cleaned copies of the pictures";
	var EVIDENCE_METHOD = "cetech_pim.services.evidence.product_evidence";
	var USE_METHOD = "cetech_pim.services.evidence.set_use_in_write_ups";
	var NOTE_METHOD = "cetech_pim.services.evidence.add_note";
	var FILES_METHOD = "cetech_pim.services.evidence.add_product_files";
	var START_METHOD = "cetech_pim.services.ai.proposals.start_write_up";
	var STATE_METHOD = "cetech_pim.services.ai.proposals.write_up_state";
	var COPIES_METHOD = "cetech_pim.services.picture_copies.picture_copies";
	var MAKE_COPIES_METHOD = "cetech_pim.services.picture_copies.make_picture_copies";
	var DECIDE_COPY_METHOD = "cetech_pim.services.picture_copies.decide_picture_copy";
	var FINISHED_EVENT = "pim_write_up_finished";
	var STARTERS = ["PIM Editor", "PIM Manager", "System Manager"];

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

	function desk(scope) {
		var frappe = scope.frappe;
		return {
			roles: function () {
				if (frappe.session && frappe.session.user === "Administrator") return ["System Manager"];
				return frappe.user_roles || [];
			},
			call: function (options) {
				return frappe.call(options);
			},
			alert: function (message) {
				frappe.show_alert({ message: message, indicator: "green" });
			},
			// Blue: something to know, not a success.
			notice: function (message) {
				frappe.show_alert({ message: message, indicator: "blue" });
			},
			message: function (message, title) {
				frappe.msgprint({ message: message, title: title });
			},
			dialog: function (options) {
				return new frappe.ui.Dialog(options);
			},
			confirm: function (message, yes) {
				frappe.confirm(message, yes);
			},
			prompt: function (fields, callback, title, label) {
				return frappe.prompt(fields, callback, title, label);
			},
			route: function () {
				frappe.set_route.apply(frappe, arguments);
			},
			listen: function (event, handler) {
				if (frappe.realtime && typeof frappe.realtime.on === "function") {
					frappe.realtime.off && frappe.realtime.off(event);
					frappe.realtime.on(event, handler);
				}
			},
		};
	}

	function mayStart(services) {
		var roles = services.roles() || [];
		return STARTERS.some(function (role) {
			return roles.indexOf(role) !== -1;
		});
	}

	// Numbers agree with their words.
	function pieces(count) {
		return count === 1
			? translate("1 piece of evidence")
			: format("{0} pieces of evidence", [count]);
	}

	function mount(frm, services) {
		if (!frm || !frm.doc || (typeof frm.is_new === "function" && frm.is_new())) return false;
		var starter = mayStart(services);
		frm.add_custom_button(
			translate(EVIDENCE_LABEL),
			function () {
				openEvidence(frm, services);
			},
			translate(GROUP)
		);
		if (starter) {
			frm.add_custom_button(
				translate(WRITE_LABEL),
				function () {
					writeProposal(frm, services);
				},
				translate(GROUP)
			);
		}
		frm.add_custom_button(
			translate(PROPOSALS_LABEL),
			function () {
				services.route("List", "PIM AI Proposal", { product_model: frm.doc.name });
			},
			translate(GROUP)
		);
		frm.add_custom_button(
			translate(COPIES_LABEL),
			function () {
				openCopies(frm, services);
			},
			translate(GROUP)
		);
		services.listen(FINISHED_EVENT, function (data) {
			if (!data || !data.products || data.products.indexOf(frm.doc.name) === -1) return;
			services.alert(
				escapeHtml(translate("The write-up run has finished.") + " " + (data.message || "")) +
					' <a href="/desk/pim-ai-proposal?product_model=' +
					encodeURIComponent(frm.doc.name) +
					'">' +
					escapeHtml(translate("Open the proposals")) +
					"</a>"
			);
		});
		return true;
	}

	// ---- Evidence ------------------------------------------------------------------------

	function evidenceHtml(result) {
		var rows = (result && result.evidence) || [];
		if (!rows.length) {
			// Only a login that may add evidence is told to add it; the others are told who does (W48).
			return (
				'<p class="text-muted">' +
				escapeHtml(
					result && result.can_change
						? translate(
								"No evidence yet. Add the product's pictures and documents, or a note with what the label, the box or the manual says."
						  )
						: translate(
								"No evidence yet. A PIM Editor or Manager adds the product's pictures and documents, or a note with what the label, the box or the manual says."
						  )
				) +
				"</p>"
			);
		}
		var html =
			'<p class="text-muted">' +
			escapeHtml(
				result.can_change
					? translate(
							"Ticked rows are sent to the AI provider when a proposal is written. Untick a row to leave it out."
					  )
					: translate(
							"Ticked rows are sent to the AI provider when a proposal is written. A PIM Editor or Manager chooses which rows are ticked."
					  )
			) +
			'</p><table class="table table-bordered pim-evidence"><thead><tr><th>' +
			escapeHtml(translate("Use")) +
			"</th><th>" +
			escapeHtml(translate("Kind")) +
			"</th><th>" +
			escapeHtml(translate("What it is")) +
			"</th><th>" +
			escapeHtml(translate("Where it came from")) +
			"</th></tr></thead><tbody>";
		rows.forEach(function (row) {
			html +=
				'<tr><td><input type="checkbox" class="pim-evidence-use" data-evidence="' +
				escapeHtml(row.name) +
				'"' +
				(Number(row.use_in_write_ups) ? " checked" : "") +
				(result.can_change ? "" : " disabled") +
				"></td><td>" +
				escapeHtml(translate(row.kind)) +
				"</td><td>" +
				(row.picture_url
					? '<img src="' + escapeHtml(row.picture_url) + '" alt="" style="max-height:48px;margin-right:6px">'
					: "") +
				escapeHtml(row.summary) +
				"</td><td>" +
				escapeHtml(row.source || "") +
				"</td></tr>";
		});
		return html + "</tbody></table>";
	}

	function openEvidence(frm, services) {
		services.call({
			method: EVIDENCE_METHOD,
			args: { product: frm.doc.name },
			callback: function (response) {
				var result = response && response.message;
				if (!result) return;
				showEvidence(frm, services, result);
			},
		});
	}

	function showEvidence(frm, services, result) {
		var options = {
			title: translate("Evidence for write-ups"),
			size: "large",
			fields: [{ fieldtype: "HTML", fieldname: "evidence" }],
		};
		if (result.can_change) {
			options.primary_action_label = translate("Add a note");
			options.primary_action = function () {
				dialog.hide();
				addNote(frm, services);
			};
			options.secondary_action_label = translate("Add the product's pictures and documents");
			options.secondary_action = function () {
				dialog.hide();
				addFiles(frm, services);
			};
		}
		var dialog = services.dialog(options);
		var field = dialog.fields_dict && dialog.fields_dict.evidence;
		if (field && field.$wrapper) {
			field.$wrapper.html(evidenceHtml(result));
			field.$wrapper.on("change", ".pim-evidence-use", function () {
				var box = this;
				services.call({
					method: USE_METHOD,
					args: { evidence: box.getAttribute("data-evidence"), use: box.checked ? 1 : 0 },
					error: function () {
						box.checked = !box.checked;
					},
				});
			});
		}
		dialog.show();
		return dialog;
	}

	function addNote(frm, services) {
		services.prompt(
			[
				{
					fieldtype: "Small Text",
					fieldname: "text",
					label: translate("Note"),
					reqd: 1,
					description: translate(
						"What the label, the box, the manual or a supplier says about the product, in their words. Leave prices out: any amount of money is taken out before a note is sent."
					),
				},
				{
					fieldtype: "Data",
					fieldname: "source",
					label: translate("Where it came from"),
					description: translate("For example: the label on the box. Left empty, it says who typed it."),
				},
			],
			function (values) {
				services.call({
					method: NOTE_METHOD,
					args: { product: frm.doc.name, text: values.text, source: values.source || "" },
					callback: function (response) {
						if (response && response.message) {
							services.alert(translate("The note was added as evidence."));
							openEvidence(frm, services);
						}
					},
				});
			},
			translate("Add a note"),
			translate("Add")
		);
	}

	function addFiles(frm, services) {
		services.call({
			method: FILES_METHOD,
			args: { product: frm.doc.name },
			callback: function (response) {
				var result = response && response.message;
				if (!result) return;
				var added = result.added || 0;
				if (!added) {
					// Nothing was done, so nothing is shown as a success; it says why.
					services.notice(
						result.already
							? translate("Every picture and document of this product is already in the evidence.")
							: translate(
									"This product has no pictures or documents yet. Add them with Pictures > Add main picture, or Documents and videos > Add a document, first."
							  )
					);
				} else {
					services.alert(
						added === 1
							? translate("1 picture or document was added as evidence.")
							: format("{0} pictures and documents were added as evidence.", [added])
					);
				}
				openEvidence(frm, services);
			},
		});
	}

	// ---- Write a proposal ----------------------------------------------------------------

	// The question to write is asked only while write-ups are switched on; while they are off,
	// the screen says so and who switches them on, as the server would after a Yes.
	function writeProposal(frm, services) {
		services.call({
			method: STATE_METHOD,
			args: { product: frm.doc.name },
			callback: function (response) {
				var result = response && response.message;
				if (!result) return;
				if (!result.switched_on) {
					services.message(escapeHtml(result.message), translate(WRITE_LABEL));
					return;
				}
				var chosen = result.chosen || 0;
				if (!chosen) {
					services.message(
						translate(
							"No evidence is ticked for write-ups. Add it with Write-up > Evidence first, then write the proposal."
						),
						translate(WRITE_LABEL)
					);
					return;
				}
				services.confirm(
					escapeHtml(
						format(
							chosen === 1
								? "Write a proposal from {0}? The AI provider reads it and proposes values, each naming its evidence. This costs money, within the limits in AI Settings. Nothing on the product changes until a value is accepted."
								: "Write a proposal from {0}? The AI provider reads them and proposes values, each naming its evidence. This costs money, within the limits in AI Settings. Nothing on the product changes until a value is accepted.",
							[pieces(chosen)]
						)
					),
					function () {
						start(frm, services);
					}
				);
			},
		});
	}

	function start(frm, services) {
		services.call({
			method: START_METHOD,
			args: { product: frm.doc.name },
			freeze: true,
			freeze_message: translate("Starting"),
			callback: function (response) {
				var result = response && response.message;
				if (!result || !result.run) return;
				services.alert(
					translate(
						"Writing the proposal has started. It is listed under Write-up > Proposals when it is ready, usually within a minute or two."
					)
				);
			},
		});
	}

	// ---- Cleaned copies --------------------------------------------------------------------

	function copiesHtml(result) {
		var rows = (result && result.copies) || [];
		var html = "";
		if (result && result.lock) html += '<p class="text-warning">' + escapeHtml(result.lock) + "</p>";
		// While the product is locked no copy is made (W52), so the window says only why.
		if (!rows.length && result && result.lock) return html;
		if (!rows.length) {
			return (
				html +
				'<p class="text-muted">' +
				escapeHtml(
					translate(
						"No cleaned copy is waiting. Make cleaned copies sets each picture on a white square of the right size; the originals are kept."
					)
				) +
				"</p>"
			);
		}
		rows.forEach(function (row) {
			html +=
				'<div class="pim-copy" style="display:flex;gap:16px;align-items:flex-start;margin-bottom:16px">' +
				'<figure style="margin:0;text-align:center"><img src="' +
				escapeHtml(row.original_url) +
				'" alt="" style="max-width:220px;max-height:220px;border:1px solid var(--border-color)"><figcaption class="text-muted">' +
				escapeHtml(translate("Original")) +
				": " +
				escapeHtml(row.kind) +
				'</figcaption></figure><figure style="margin:0;text-align:center"><img src="' +
				escapeHtml(row.copy_url) +
				'" alt="" style="max-width:220px;max-height:220px;border:1px solid var(--border-color)"><figcaption class="text-muted">' +
				escapeHtml(translate("Cleaned copy")) +
				"</figcaption></figure><div><p>" +
				escapeHtml(row.notes) +
				"</p>" +
				(result.may_decide && !result.lock
					? '<button class="btn btn-primary btn-xs pim-copy-decide" data-copy="' +
					  escapeHtml(row.name) +
					  '" data-decision="accept">' +
					  escapeHtml(translate("Accept the copy")) +
					  '</button> <button class="btn btn-default btn-xs pim-copy-decide" data-copy="' +
					  escapeHtml(row.name) +
					  '" data-decision="refuse">' +
					  escapeHtml(translate("Refuse")) +
					  "</button>"
					: "") +
				"</div></div>";
		});
		return html;
	}

	function openCopies(frm, services) {
		services.call({
			method: COPIES_METHOD,
			args: { product: frm.doc.name },
			callback: function (response) {
				var result = response && response.message;
				if (!result) return;
				showCopies(frm, services, result);
			},
		});
	}

	function showCopies(frm, services, result) {
		var options = {
			title: translate(COPIES_LABEL),
			size: "extra-large",
			fields: [{ fieldtype: "HTML", fieldname: "copies" }],
		};
		// Making copies is refused outside Draft and Enrichment, as accepting one is (W52).
		if (result.may_decide && !result.lock) {
			options.primary_action_label = translate("Make cleaned copies");
			options.primary_action = function () {
				dialog.hide();
				makeCopies(frm, services);
			};
		}
		var dialog = services.dialog(options);
		var field = dialog.fields_dict && dialog.fields_dict.copies;
		if (field && field.$wrapper) {
			field.$wrapper.html(copiesHtml(result));
			field.$wrapper.on("click", ".pim-copy-decide", function () {
				var copy = this.getAttribute("data-copy");
				var decision = this.getAttribute("data-decision");
				services.call({
					method: DECIDE_COPY_METHOD,
					args: { copy: copy, decision: decision },
					callback: function (response) {
						var answer = response && response.message;
						if (!answer) return;
						dialog.hide();
						services.alert(
							answer.status === "Accepted"
								? translate("The cleaned copy now takes the original's place. The original is kept.")
								: translate("The copy was refused. Nothing changed on the product.")
						);
						if (answer.status === "Accepted" && typeof frm.reload_doc === "function") frm.reload_doc();
						openCopies(frm, services);
					},
				});
			});
		}
		dialog.show();
		return dialog;
	}

	function makeCopies(frm, services) {
		services.call({
			method: MAKE_COPIES_METHOD,
			args: { product: frm.doc.name },
			freeze: true,
			freeze_message: translate("Making copies"),
			callback: function (response) {
				var result = response && response.message;
				if (!result) return;
				var made = result.made || 0;
				var lines = [];
				if (made) {
					lines.push(
						made === 1 ? translate("1 cleaned copy was made.") : format("{0} cleaned copies were made.", [made])
					);
				} else if (!result.unreadable) {
					// Nothing was made, so nothing is shown as a success; it says why.
					lines.push(
						result.already
							? translate("Every picture of this product already has a cleaned copy waiting, or is itself a cleaned copy.")
							: translate(
									"This product has no pictures yet, so there is nothing to copy. Add one with Pictures > Add main picture."
							  )
					);
				}
				if (result.unreadable) {
					lines.push(
						result.unreadable === 1
							? translate("1 picture could not be read and has no copy.")
							: format("{0} pictures could not be read and have no copy.", [result.unreadable])
					);
				}
				if (made) services.alert(lines.join(" "));
				else services.notice(lines.join(" "));
				openCopies(frm, services);
			},
		});
	}

	return {
		desk: desk,
		mount: mount,
		mayStart: mayStart,
		pieces: pieces,
		evidenceHtml: evidenceHtml,
		copiesHtml: copiesHtml,
		showEvidence: showEvidence,
		showCopies: showCopies,
		writeProposal: writeProposal,
		start: start,
		addFiles: addFiles,
		makeCopies: makeCopies,
		escapeHtml: escapeHtml,
	};
});
