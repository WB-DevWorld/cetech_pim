// Read-only guidance for product specifications, review actions, and listing status.
// This script does not save, does not add attribute rows, and does not set field values.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimFormGuidance = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Model", {
			refresh: function (frm) {
				api.scheduleProduct(frm);
			},
			product_family: function (frm) {
				api.scheduleProduct(frm);
			},
			before_workflow_action: function (frm) {
				return api.askChangeReason(frm);
			},
		});
		var childEvents = {
			attribute_values_add: function (frm) {
				api.scheduleProduct(frm);
			},
			attribute_values_remove: function (frm) {
				api.scheduleProduct(frm);
			},
		};
		api.valueEventFields.forEach(function (fieldname) {
			childEvents[fieldname] = function (frm) {
				api.scheduleProduct(frm);
			};
		});
		root.frappe.ui.form.on("PIM Product Attribute Value", childEvents);
		root.frappe.ui.form.on("PIM Listing", {
			refresh: function (frm) {
				api.attachListing(frm);
			},
			before_workflow_action: function (frm) {
				return api.askChangeReason(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var SPEC_METHOD = "cetech_pim.services.form_guidance.read_specification_guidance";
	var REVIEW_METHOD = "cetech_pim.services.form_guidance.read_review_guidance";
	var LISTING_METHOD = "cetech_pim.services.form_guidance.read_listing_status";
	var REASON_METHOD = "cetech_pim.services.review.note_change_reason";
	var REQUEST_CHANGES = "Request Changes";
	var ATTRIBUTE_QUERY = "cetech_pim.services.form_guidance.family_attribute_query";
	var UNIT_QUERY = "cetech_pim.services.attributes.unit_query";
	var DEBOUNCE_MS = 200;
	var WORKING_FIELD = "pim_working_guidance";
	var SPEC_FIELD = "pim_specification_guidance";
	var SPEC_FAILED =
		"Specification guidance could not be loaded. Values already on the form stay here. This does not say that every required specification is answered.";
	var SPEC_PARTIAL =
		"Some specification definitions could not be read. This does not say that every required specification was assessed.";
	var EMPTY_FAMILY =
		"This product family has no attributes yet, so there is no specification to enter and none is checked. Ask a PIM Manager to add attributes to the family.";
	var PRODUCT_STALE =
		"Product approval stale: the product changed after it was approved. Local catalogue snapshot preparation is blocked until the product is approved again.";
	var REVIEW_FAILED =
		"Review guidance could not be loaded. Values already on the form stay here.";
	// An approved record changed afterwards: its approval no longer covers what it holds.
	var PRODUCT_CHANGED_AFTER_APPROVAL =
		"This product was approved, then changed. A PIM Manager reopens it with Actions → Reopen, so that it is reviewed and approved again.";
	var LISTING_CHANGED_AFTER_APPROVAL =
		"This listing was approved, then changed. A PIM Manager reopens it with Actions → Reopen, so that it is reviewed and approved again.";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function escapeHtml(value) {
		return String(value == null ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	function valueRows(doc) {
		return (doc.attribute_values || []).map(function (row) {
			return {
				attribute: row.attribute,
				value_text: row.value_text,
				value_long_text: row.value_long_text,
				value_integer: row.value_integer,
				value_decimal: row.value_decimal,
				value_boolean: row.value_boolean,
				value_date: row.value_date,
				value_option: row.value_option,
				measurement_value: row.measurement_value,
				measurement_uom: row.measurement_uom,
				value_link_name: row.value_link_name,
				value_url: row.value_url,
			};
		});
	}

	function renderLines(lines) {
		return (lines || [])
			.map(function (line) {
				return "<p>" + escapeHtml(translate(line)) + "</p>";
			})
			.join("");
	}

	function failed(text) {
		return "<p>" + escapeHtml(translate(text)) + "</p>";
	}


	function disclosure(key, label, body) {
		return '<details class="pim-guidance-details" data-pim-help="' + key + '"><summary>' +
			escapeHtml(translate(label)) + '</summary><div class="pim-guidance-help-body">' + body + '</div></details>';
	}

	function renderMissing(message) {
		var missing = message && message.missing;
		if (!Array.isArray(missing)) return failed(SPEC_FAILED);
		var parts = [];
		if (message.family_attributes === 0) {
			parts.push(renderLines([EMPTY_FAMILY]));
		} else if (!missing.length && message.assessed !== false) {
			parts.push(renderLines(["No required family specification is unanswered. Catalogue readiness and editorial approval are separate."]));
		} else if (missing.length) {
			parts.push(renderLines(["Required specifications still unanswered:"]));
			parts.push('<ul class="pim-guidance-requirements">');
			missing.forEach(function (row) {
				var label = row.attribute_name || row.attribute;
				var extra = row.enabled ? row.data_type : row.data_type + ", disabled";
				parts.push("<li>" + escapeHtml(label + " (" + extra + ")") + "</li>");
			});
			parts.push("</ul>");
		}
		if (Array.isArray(message.variant_dimensions) && message.variant_dimensions.length) {
			parts.push(renderLines([
				translate("These differ from item to item, so they are entered on each SKU and not here:") + " " +
				message.variant_dimensions.join(", ") + ".",
			]));
		}
		if (message.assessed === false) parts.push(failed(SPEC_PARTIAL));
		var help = renderLines([
			"Changing the family does not remove specification rows already on this product. A new row can only use an enabled attribute from the selected family. Saving still rejects an attribute the family does not include.",
		]);
		if (message.reason) help += renderLines([message.reason]);
		parts.push(disclosure("specifications", "How to enter specifications", help));
		return '<div class="pim-specification-guidance">' + parts.join("") + "</div>";
	}

	function fieldControl(frm, name) {
		return (typeof frm.get_field === "function" && frm.get_field(name)) ||
			(frm.fields_dict && frm.fields_dict[name]) || null;
	}

	function writePanel(frm, name, html) {
		var control = fieldControl(frm, name);
		if (!control) return false;
		var element = control.$wrapper && control.$wrapper[0];
		var context = name + "|" + ((frm.doc && frm.doc.name) || "new") + "|" + ((frm.doc && frm.doc.product_family) || "");
		var states = frm._pimHelpOpen || (frm._pimHelpOpen = {});
		var contexts = frm._pimHelpContext || (frm._pimHelpContext = {});
		var previousContext = contexts[name];
		var focused = "";
		if (previousContext && element && element.querySelectorAll) {
			var previousOpened = states[previousContext] || (states[previousContext] = {});
			Array.prototype.forEach.call(element.querySelectorAll("details[data-pim-help]"), function (detail) {
				var key = detail.getAttribute("data-pim-help");
				if (/^[a-z0-9_-]+$/.test(key)) {
					previousOpened[key] = detail.open;
					if (previousContext === context && element.ownerDocument &&
						detail.firstElementChild === element.ownerDocument.activeElement) focused = key;
				}
			});
		}
		var opened = states[context] || (states[context] = {});
		contexts[name] = context;
		html = html.replace(/(<details\b[^>]*data-pim-help="([a-z0-9_-]+)")/g, function (match, prefix, key) {
			return prefix + (opened[key] ? " open" : "");
		});
		// Refresh this HTML control only, never the specification grid.
		frm.set_df_property(name, "options", html);
		if (focused) {
			var next = control.$wrapper && control.$wrapper[0];
			var summary = next && next.querySelector('details[data-pim-help="' + focused + '"] > summary');
			if (summary) summary.focus({ preventScroll: true });
		}
		return true;
	}

	function isDirty(frm) { return Boolean(frm.is_dirty && frm.is_dirty()); }
	function isNew(frm) { return Boolean(frm.is_new && frm.is_new()); }

	// Whose turn it is in each stage, for someone who has no step there.
	var WAITING_FOR = {
		"Draft": "This record is still a draft. A PIM Editor starts the work on it with Begin Enrichment. Nothing is needed from you at this stage.",
		"Enrichment": "A PIM Editor is working on this record and sends it for review when it is ready. Nothing is needed from you at this stage.",
		"Ready for Review": "This record is waiting for a PIM Reviewer. Nothing is needed from you at this stage.",
		"Reviewed": "This record is waiting for a PIM Manager to approve it. Nothing is needed from you at this stage.",
		"Approved": "This record is approved. Nothing is needed from you.",
	};

	function workflowLock(frm) {
		if (!frm.read_only) return "";
		var roles = [];
		try {
			var workflow = root.frappe && root.frappe.workflow;
			if (workflow && typeof workflow.get_document_state_roles === "function" && frm.doc.doctype) {
				roles = workflow.get_document_state_roles(frm.doc.doctype, frm.doc.editorial_state || "Draft") || [];
			}
		} catch (ignore) { roles = []; }
		roles = roles.filter(function (role) { return typeof role === "string" && role.length <= 140; });
		// It is not a fault of the person's login that the form is closed at this stage. Say who it is open to.
		var line = roles.length ?
			translate("At this stage the record can be changed by:") + " " + roles.map(translate).join(", ") + "." :
			translate("This record cannot be changed at this stage.");
		return '<p class="pim-guidance-warning">' + escapeHtml(line) + "</p>";
	}

	// What still stops a saved product, and its warnings, as counted at its last save. The lines
	// themselves are under Catalogue Health, lower on the page; team 1's pilot (23 Nov 2026) found
	// neither from the top of the product, where the panel offered Submit for Review regardless.
	function healthNote(frm) {
		var doc = frm && frm.doc;
		if (!doc || doc.doctype !== "PIM Product Model" || isNew(frm) || isDirty(frm)) return "";
		if (doc.editorial_state === "Approved") return "";
		var blocking = Math.max(0, parseInt(doc.blocking_quality_issue_count, 10) || 0);
		var open = Math.max(0, parseInt(doc.open_quality_issue_count, 10) || 0);
		var warnings = Math.max(0, open - blocking);
		var lines = [];
		if (doc.base_publication_readiness === "Not Ready") {
			lines.push(
				blocking === 1
					? translate("Not ready for review yet: 1 thing is still needed. It is listed under Catalogue Health, lower on this page, with where to enter it.")
					: blocking > 1
						? translate("Not ready for review yet:") + " " + blocking + " " + translate("things are still needed. They are listed under Catalogue Health, lower on this page, with where to enter each.")
						: translate("Not ready for review yet. What is still needed is listed under Catalogue Health, lower on this page.")
			);
		}
		if (warnings) {
			lines.push(
				warnings === 1
					? translate("1 warning is listed under Catalogue Health, lower on this page. It does not stop the product.")
					: warnings + " " + translate("warnings are listed under Catalogue Health, lower on this page. They do not stop the product.")
			);
		}
		return lines
			.map(function (line) {
				return '<p class="pim-guidance-warning">' + escapeHtml(line) + "</p>";
			})
			.join("");
	}

	// Who sent this record back, and what they wrote when the form asked what has to change.
	function changeRequestNote(review) {
		var request = review && review.change_request;
		if (!request || !request.by) return "";
		var lead = translate("Sent back for changes by") + " " + request.by + (request.on ? ", " + request.on : "");
		var reason = typeof request.reason === "string" ? request.reason.trim() : "";
		if (!reason) {
			return '<p class="pim-guidance-warning">' + escapeHtml(lead + ". " + translate("No reason was written. Ask that person what has to change.")) + "</p>";
		}
		return '<p class="pim-guidance-warning">' + escapeHtml(lead + ". " + translate("What has to change:")) +
			"<br>" + escapeHtml(reason).replace(/\n/g, "<br>") + "</p>";
	}

	// A listing is reviewed and approved on its own. Team 2's pilot (24 and 25 Nov 2026) twice
	// reviewed a product and left its listing waiting, and nothing on the product said so.
	function listingsNote(review) {
		var waiting = review && review.listings_waiting;
		if (!waiting) return "";
		var html = "";
		[
			["review", "Ready for Review", "1 listing of this product is waiting for review.", "listings of this product are waiting for review."],
			["approval", "Reviewed", "1 listing of this product is waiting for approval.", "listings of this product are waiting for approval."],
		].forEach(function (stage) {
			var count = Math.max(0, parseInt(waiting[stage[0]], 10) || 0);
			if (!count) return;
			var text = count === 1 ? translate(stage[2]) : count + " " + translate(stage[3]);
			html += '<p class="pim-guidance-warning">' + escapeHtml(text + " " +
				translate("A listing is reviewed and approved on its own, apart from its product.")) +
				// Underlined: in this panel a link is otherwise drawn like the words around it.
				' <a href="#" style="text-decoration:underline" data-pim-open-listings="' + escapeHtml(stage[1]) + '">' +
				escapeHtml(count === 1 ? translate("Open it") : translate("Open them")) + "</a></p>";
		});
		return html;
	}

	// A product taken in from a store that nobody has worked on yet. The mark further down said
	// what it is, not what to do (checker's W23, 30 Nov 2026). The server sends this only to a PIM
	// Editor, who sends the product for review, and only while the mark is Imported, not yet refined.
	function importedNote(review) {
		var imported = review && review.imported;
		if (!imported || typeof imported !== "object") return "";
		var store = typeof imported.store === "string" && imported.store ? imported.store : translate("a store");
		var lead = translate("Taken in from") + " " + store +
			(typeof imported.on === "string" && imported.on ? " " + translate("on") + " " + imported.on : "") + ". " +
			translate("Its name, text, pictures, specifications and items are as the store wrote them, and nobody has checked them yet.");
		var check = translate("Before you send it for review, check each of them and correct what is wrong or missing.") + " " +
			translate("What the take-in could not read, and the products it held back, are listed in the store app with the reason, for a PIM Manager to deal with.");
		return '<p class="pim-guidance-warning">' + escapeHtml(lead) + "<br>" + escapeHtml(check) + "</p>";
	}

	// The names a listing in another language leaves in English: before, they were only in the
	// raw record of its catalogue snapshot (checker's W27, 30 Nov 2026).
	var NAME_KIND_WORDS = { attribute: "specification", option: "choice", unit: "unit", offer: "offer" };

	function namesInEnglishNote(status) {
		var rows = status && status.names_in_english;
		if (!Array.isArray(rows)) return "";
		var named = rows
			.filter(function (row) {
				return row && typeof row.name === "string" && row.name && NAME_KIND_WORDS[row.kind];
			})
			.map(function (row) {
				return row.name + " (" + translate(NAME_KIND_WORDS[row.kind]) + ")";
			});
		if (!named.length) return "";
		var lead = named.length === 1 ?
			translate("This name stays in English in this listing, as none is written in its language:") :
			translate("These names stay in English in this listing, as none is written in its language:");
		var how = translate("A PIM Manager writes those of specifications, choices and units, and a PIM Editor or Manager those of offers: open it and press Names in other languages.");
		return '<p class="pim-guidance-warning">' + escapeHtml(lead + " " + named.join(", ") + ".") + "<br>" + escapeHtml(how) + "</p>";
	}

	// The panel is plain HTML in a field, so its links are caught once on the form.
	function bindListingLinks(frm, services) {
		var jq = root.jQuery || root.$;
		if (!frm || !frm.wrapper || typeof jq !== "function") return false;
		jq(frm.wrapper).off("click.pimListings").on("click.pimListings", "a[data-pim-open-listings]", function (event) {
			if (event && typeof event.preventDefault === "function") event.preventDefault();
			openListings(frm, this.getAttribute("data-pim-open-listings"), services);
		});
		return true;
	}

	function openListings(frm, stage, services) {
		var product = frm && frm.doc && frm.doc.name;
		if (!product || !stage) return;
		services = services || {
			route: function (options) {
				root.frappe.route_options = options;
				root.frappe.set_route("List", "PIM Listing");
			},
		};
		services.route({ product_model: product, editorial_state: stage, enabled: 1 });
	}

	// Request Changes: ask what has to change before the record goes back. Frappe freezes the page
	// before it asks the form (`workflow.js`, `handle_workflow_action`), so the page is released
	// first. The words are kept on the server for the step that follows, which writes them on the
	// record. Closing the question without an answer leaves the record where it is.
	function askChangeReason(frm, services) {
		if (!frm || frm.selected_workflow_action !== REQUEST_CHANGES || !frm.doc || !frm.doc.name) {
			return Promise.resolve();
		}
		services = services || {
			unfreeze: function () { root.frappe.dom.unfreeze(); },
			prompt: function (field, done, title, button) { return root.frappe.prompt([field], done, title, button); },
			call: function (options) { return root.frappe.call(options); },
		};
		return new Promise(function (resolve) {
			services.unfreeze();
			services.prompt(
				{
					fieldname: "reason",
					fieldtype: "Small Text",
					label: translate("What has to change"),
					reqd: 1,
					description: translate("Say what is wrong and what you expect. The person who gets this record back reads it at the top of the record."),
				},
				function (values) {
					services.call({
						method: REASON_METHOD,
						args: { doctype: frm.doc.doctype, name: frm.doc.name, reason: (values && values.reason) || "" },
						callback: function (response) {
							// Only once the server has kept the words does the record go back.
							if (response && response.message && response.message.kept) resolve();
						},
					});
				},
				translate(REQUEST_CHANGES),
				translate("Send back")
			);
		});
	}

	function renderReview(review, frm) {
		if (review && review.needs_family) return renderLines(["Choose a product family to begin. If none is offered, ask a PIM Manager to create it first."]);
		if (!review || review.pending) return renderLines(["Loading the next review step…"]);
		if (review.error) return failed(REVIEW_FAILED);
		var actions = Array.isArray(review.actions) ? review.actions.filter(function (action) {
			return typeof action === "string" && action.length > 0;
		}) : null;
		var next;
		if (isNew(frm)) {
			next = "Save this new working copy before using review actions.";
		} else if (isDirty(frm)) {
			next = "Save your changes before using review actions. Saved approvals do not assess unsaved edits.";
		} else if (review.own_submission) {
			// The person who sent a record for review does not review or approve it themselves.
			next = translate(review.state === "Reviewed" ?
				"You sent this for review yourself, so another PIM Manager has to approve it." :
				"You sent this for review yourself, so another PIM Reviewer has to review it.");
			if (actions && actions.length) {
				next += " " + translate("You can still use:") + " " + translate("Actions") + " → " + actions.map(translate).join(" / ") + ".";
			}
		} else if (review.state === "Approved" && review.approval_current === false) {
			// Approved, then changed: "nothing more is needed" would not be true. Said the same way
			// to everyone, since it names who reopens it.
			next = translate((frm && frm.doc && frm.doc.doctype) === "PIM Listing" ?
				LISTING_CHANGED_AFTER_APPROVAL : PRODUCT_CHANGED_AFTER_APPROVAL);
		} else if (actions && actions.length === 1 && actions[0] === "Reopen") {
			// Reopen is not a next step. It is only for changing something that is already approved.
			next = translate("This record is approved. Nothing more is needed here.") + " " +
				translate("Only if it has to be changed:") + " " + translate("Actions") + " → " + translate("Reopen") + " " +
				translate("sends it back to Enrichment, and it then needs review and approval again.");
		} else if (actions && actions.length) {
			next = translate("Next step:") + " " + translate("Actions") + " → " + actions.map(translate).join(" / ") + ".";
		} else if (actions) {
			// The person has no step at this stage. That is the normal case for most people most of the
			// time, so say whose turn it is, and do not send them to check a login that is in order.
			next = translate(WAITING_FOR[review.state || (frm.doc && frm.doc.editorial_state) || ""] ||
				"Nothing is needed from you at this stage of this record.");
		} else {
			next = "Use the Actions menu for the review steps available to this account.";
		}
		var html = renderLines([next]) + changeRequestNote(review) + importedNote(review) + listingsNote(review) + healthNote(frm) + workflowLock(frm);
		if (Array.isArray(review.lines) && review.lines.length) {
			html += disclosure("review", "Saving and review help", renderLines(review.lines));
		}
		return html;
	}

	function paintProduct(frm, spec, review) {
		var hasSpec = writePanel(frm, SPEC_FIELD, spec);
		var html = renderReview(review, frm);
		// Retain guidance if a browser still has the earlier DocType metadata cached.
		if (!hasSpec) html += disclosure("legacy-specifications", "Specification guidance", spec);
		html = '<div class="pim-working-guidance" role="status" aria-live="polite">' + html + "</div>";
		if (!writePanel(frm, WORKING_FIELD, html)) frm.set_intro(html, "white");
		bindListingLinks(frm);
	}

	// The listing's own approval is current and only the product behind it needs approval again.
	function productApprovalStale(facts) {
		return !!facts && facts.listing_approval_current === true &&
			facts.product_unreadable !== true && facts.product_approval_current === false;
	}

	function paintListing(frm, review, status) {
		var html = renderReview(review, frm);
		if (status && status.error) html += failed("Listing checks could not be loaded. No current readiness claim is available.");
		if (status && Array.isArray(status.lines)) {
			if (status.facts) {
				html += renderLines([
					translate("Saved listing readiness:") + " " + translate(status.facts.listing_readiness || "Not Ready") + ". " +
					translate(status.facts.eligible ?
						"Local catalogue snapshot checks are satisfied; action permissions still apply." :
						productApprovalStale(status.facts) ? PRODUCT_STALE :
						"Local catalogue snapshot preparation is blocked."),
				]);
				// Open to view: a reason nobody unfolds is a reason nobody acts on (EA-001).
				if ((status.facts.not_ready_because || []).length) {
					html += "<p><strong>" + escapeHtml(translate("Not ready yet, because:")) + "</strong></p><ul>" +
						status.facts.not_ready_because.map(function (reason) {
							return "<li>" + escapeHtml(reason) + "</li>";
						}).join("") + "</ul>";
				}
			}
			html += namesInEnglishNote(status);
			html += disclosure("listing-checks", "Listing checks and preparation details", renderLines(status.lines));
		}
		html = '<div class="pim-working-guidance" role="status" aria-live="polite">' + html + "</div>";
		if (!writePanel(frm, WORKING_FIELD, html)) frm.set_intro(html, "white");
	}

	function listingContext(frm) {
		return JSON.stringify({
			name: (frm.doc && frm.doc.name) || "", state: (frm.doc && frm.doc.editorial_state) || "Draft",
			local: isNew(frm), dirty: isDirty(frm), offer: frm.doc && frm.doc.sellable_offer,
			surface: frm.doc && frm.doc.sales_surface, locale: frm.doc && frm.doc.locale,
			audiences: (frm.doc && frm.doc.listing_audiences) || [],
		});
	}

	function listingCurrent(frm, token, context) {
		return frm._pimListingGuidanceToken === token && listingContext(frm) === context;
	}

	function desk() {
		return {
			call: function (options) {
				return root.frappe.call(options);
			},
		};
	}

	function productContext(frm) {
		return JSON.stringify({
			name: (frm.doc && frm.doc.name) || "",
			family: (frm.doc && frm.doc.product_family) || "",
			state: (frm.doc && frm.doc.editorial_state) || "Draft",
			dirty: isDirty(frm),
			rows: valueRows(frm.doc || {}),
		});
	}

	function current(frm, token, context) {
		return frm._pimGuidanceToken === token && productContext(frm) === context;
	}

	function chooseFamily() {
		return renderLines([
			"Choose a product family to see which specifications it requires.",
			"If the family you need is not offered, a PIM Manager creates it under Setup, Product Family.",
			"Rows already entered stay on the form when the family changes.",
		]);
	}

	function showPending(frm) {
		if (!frm.doc || !frm.doc.product_family) {
			paintProduct(frm, chooseFamily(), { needs_family: true });
			return;
		}
		paintProduct(frm, renderLines(["Checking specifications for the family and values currently on this form."]), { pending: true });
	}

	function reviewArgs(frm, kind) {
		var args = {
			editorial_state: (frm.doc && frm.doc.editorial_state) || "Draft",
			record_kind: kind,
			is_new: frm.is_new && frm.is_new() ? 1 : 0,
		};
		var dirty = frm.is_dirty && frm.is_dirty();
		if (frm.doc && frm.doc.name && !args.is_new && !dirty) {
			args.name = frm.doc.name;
		}
		return args;
	}

	function scheduleProduct(frm) {
		var token = (frm._pimGuidanceToken || 0) + 1;
		frm._pimGuidanceToken = token;
		var context = productContext(frm);
		if (frm._pimGuidanceTimer) {
			root.clearTimeout(frm._pimGuidanceTimer);
		}
		showPending(frm);
		frm._pimGuidanceTimer = root.setTimeout(function () {
			frm._pimGuidanceTimer = null;
			attachProduct(frm, null, context, token);
		}, DEBOUNCE_MS);
		return token;
	}

	function attachProduct(frm, services, expectedContext, token) {
		services = services || desk();
		var context = expectedContext || productContext(frm);
		if (token == null) {
			token = (frm._pimGuidanceToken || 0) + 1;
			frm._pimGuidanceToken = token;
		}
		if (!current(frm, token, context)) {
			return;
		}
		frm.set_df_property(
			"product_model_code",
			"description",
			translate(
				"The product's record code, given by the PIM. Staff do not type it."
			)
		);
		frm.set_df_property(
			"lifecycle_status",
			"description",
			translate(
				"Catalogue life, separate from editorial review."
			)
		);
		frm.set_query("attribute", "attribute_values", function (doc) {
			return {
				query: ATTRIBUTE_QUERY,
				filters: { product_family: doc.product_family || "" },
			};
		});
		frm.set_query("value_option", "attribute_values", function (doc, cdt, cdn) {
			var row = root.locals && root.locals[cdt] ? root.locals[cdt][cdn] : null;
			var attribute = row && row.attribute ? row.attribute : "";
			return { filters: { attribute: attribute, enabled: 1 } };
		});
		// A measurement's unit box offers the units its attribute lists, or every unit when it lists none.
		frm.set_query("measurement_uom", "attribute_values", function (doc, cdt, cdn) {
			var row = root.locals && root.locals[cdt] ? root.locals[cdt][cdn] : null;
			return { query: UNIT_QUERY, filters: { attribute: row && row.attribute ? row.attribute : "" } };
		});
		if (!frm.doc.product_family) {
			paintProduct(frm, chooseFamily(), { needs_family: true });
			return;
		}
		services.call({
			method: SPEC_METHOD,
			args: {
				product_family: frm.doc.product_family,
				value_rows: JSON.stringify(valueRows(frm.doc)),
			},
			callback: function (response) {
				if (!current(frm, token, context)) {
					return;
				}
				var message = response && response.message;
				if (!message || !Array.isArray(message.missing)) {
					paintProduct(frm, failed(SPEC_FAILED), { error: true });
					return;
				}
				var spec = renderMissing(message);
				paintProduct(frm, spec, { pending: true });
				services.call({
					method: REVIEW_METHOD,
					args: reviewArgs(frm, "product"),
					callback: function (review) {
						if (!current(frm, token, context)) {
							return;
						}
						var lines = review && review.message && review.message.lines;
						if (!Array.isArray(lines)) {
							paintProduct(frm, spec, { error: true });
							return;
						}
						paintProduct(frm, spec, review.message);
					},
					error: function () {
						if (!current(frm, token, context)) {
							return;
						}
						paintProduct(frm, spec, { error: true });
					},
				});
			},
			error: function () {
				if (!current(frm, token, context)) {
					return;
				}
				paintProduct(frm, failed(SPEC_FAILED), { error: true });
			},
		});
	}

	function attachListing(frm, services) {
		services = services || desk();
		frm.set_df_property(
			"locale",
			"description",
			translate(
				"The language of this listing's text. It is not the language of your own screen, not the audience, and not the sales surface."
			)
		);
		frm.set_df_property(
			"approval_current",
			"description",
			translate(
				"Whether this listing's own approval still matches its revision and listing checks. It does not speak for the product."
			)
		);
		var token = (frm._pimListingGuidanceToken || 0) + 1;
		frm._pimListingGuidanceToken = token;
		var context = listingContext(frm);
		paintListing(frm, { pending: true });
		services.call({
			method: REVIEW_METHOD,
			args: reviewArgs(frm, "listing"),
			callback: function (review) {
				if (!listingCurrent(frm, token, context)) {
					return;
				}
				var lines = review && review.message && review.message.lines;
				if (!Array.isArray(lines)) {
					paintListing(frm, { error: true });
					return;
				}
				if (isNew(frm) || isDirty(frm)) {
					paintListing(frm, review.message);
					return;
				}
				if (!frm.doc || !frm.doc.name) {
					paintListing(frm, review.message);
					return;
				}
				services.call({
					method: LISTING_METHOD,
					args: { name: frm.doc.name },
					callback: function (status) {
						if (!listingCurrent(frm, token, context)) {
							return;
						}
						var statusLines = status && status.message && status.message.lines;
						if (!Array.isArray(statusLines)) {
							paintListing(frm, review.message, { error: true });
							return;
						}
						paintListing(frm, review.message, status.message);
					},
					error: function () {
						if (!listingCurrent(frm, token, context)) {
							return;
						}
						paintListing(frm, review.message, { error: true });
					},
				});
			},
			error: function () {
				if (!listingCurrent(frm, token, context)) {
					return;
				}
				paintListing(frm, { error: true });
			},
		});
		return context;
	}

	// Frappe offers a workflow action for ticked rows only when all of them are in one stage, and
	// says nothing when they are not. This says which stages are ticked. It does not ask anyone to
	// untick rows: other actions, such as Prepare catalogue snapshots, work on rows of any stage.
	function mixedStages(rows) {
		var stages = [];
		(rows || []).forEach(function (row) {
			var stage = (row && row.editorial_state) || "Draft";
			if (stages.indexOf(stage) === -1) stages.push(stage);
		});
		return stages.length > 1 ? stages : [];
	}

	function mixedSelectionMessage(rows) {
		var stages = mixedStages(rows);
		if (!stages.length) return "";
		return translate("The ticked rows are in different stages:") + " " + stages.map(translate).join(", ") + ". " +
			translate("The review steps (Submit for Review, Mark Reviewed, Approve) work only on rows of one stage.");
	}

	function watchSelection(listview) {
		if (!listview || !listview.$result || typeof listview.$result.on !== "function") return;
		listview.$result.on("change", "input.list-row-checkbox, input.list-check-all", function () {
			var rows = typeof listview.get_checked_items === "function" ? listview.get_checked_items() : [];
			var message = mixedSelectionMessage(rows);
			if (message === listview._pimMixedMessage) return;
			listview._pimMixedMessage = message;
			if (message && root.frappe && typeof root.frappe.show_alert === "function") {
				root.frappe.show_alert({ message: message, indicator: "orange" }, 7);
			}
		});
	}

	// Frappe puts every workflow step into a list's Actions menu and hides the ones the person
	// may not take once the server has answered for the ticked rows
	// (frappe/public/js/frappe/list/list_view.js, set_actions_menu_items and
	// toggle_workflow_actions). The menu that opens is a copy made at that moment
	// (frappe/public/js/frappe/ui/page.js, build_dropdown_options) and does not change while
	// it is open. So a menu opened before the answer has arrived, about a third of a second
	// plus the journey to the server, shows every step. Seen on pim.cetechbpa.com on
	// 14 Nov 2026: an Editor's menu offered Mark Reviewed, Approve and Reopen. The server
	// refuses those, so nothing wrong could be done, but the menu said otherwise.
	//
	// This hides the steps the moment the ticks change, so a menu opened too early shows no
	// step where it showed all of them. Which steps come back is still decided by Frappe from
	// the server's answer. If the menu is opened and no step is on show although rows are
	// ticked, the answer may be missing, and the server is asked again for the next opening.
	function shown(node) {
		var element = node && node[0];
		return !element || !element.style || element.style.display !== "none";
	}

	function stepItems(listview) {
		var items = (listview && listview.workflow_action_items) || {};
		return Object.keys(items)
			.map(function (key) { return items[key]; })
			.filter(function (link) { return link && typeof link.toggle === "function"; });
	}

	function hideSteps(listview) {
		stepItems(listview).forEach(function (link) {
			link.toggle(false);
			var row = typeof link.closest === "function" ? link.closest("li") : null;
			if (row && typeof row.toggle === "function") row.toggle(false);
		});
	}

	function anyStepShown(listview) {
		return stepItems(listview).some(function (link) {
			var row = typeof link.closest === "function" ? link.closest("li") : null;
			return shown(link) && shown(row);
		});
	}

	// A step chosen from a list's Actions menu goes to the server through
	// frappe.model.workflow.bulk_workflow_approval. Frappe stops the list from loading again
	// while that runs and does not load it afterwards (list_view.js,
	// get_workflow_action_menu_items: disable_list_update is set and cleared, nothing else).
	// The rows then still show the old stage, stay ticked, and the menu still offers the step
	// that was just taken. Seen on pim.cetechbpa.com on 24 Nov 2026: staff pressed Begin
	// Enrichment and Submit for Review a second time, and each second press was refused and
	// written to the Error Log as "Not a valid Workflow Action".
	//
	// This watches that one call, for the PIM's record types only. When it has ended, whether
	// it worked or not, the rows are unticked and the list is loaded again, so the stage shown
	// is the one the server holds. Up to 19 rows are done during the call; more are done in
	// the background and the list follows as Frappe reports each row.
	var STEP_METHOD = "frappe.model.workflow.bulk_workflow_approval";

	function isPimDoctype(doctype) {
		return typeof doctype === "string" && doctype.indexOf("PIM ") === 0;
	}

	function reloadList(doctype) {
		var list = root.cur_list;
		if (!list || list.doctype !== doctype) return;
		if (typeof list.clear_checked_items === "function") list.clear_checked_items();
		if (typeof list.refresh === "function") list.refresh();
	}

	function reloadAfterSteps(frappe) {
		if (!frappe || typeof frappe.xcall !== "function" || frappe.xcall._pimReloadsAfterSteps) return;
		var xcall = frappe.xcall;
		var watched = function (method, args) {
			var result = xcall.apply(this, arguments);
			var doctype = args && args.doctype;
			if (method !== STEP_METHOD || !isPimDoctype(doctype) || !result || typeof result.then !== "function") {
				return result;
			}
			var after = function () {
				reloadList(doctype);
			};
			result.then(after, after);
			return result;
		};
		watched._pimReloadsAfterSteps = true;
		frappe.xcall = watched;
	}

	function guardStepMenu(listview) {
		if (!listview) return;
		reloadAfterSteps(root.frappe);
		hideSteps(listview);
		if (listview.$result && typeof listview.$result.on === "function") {
			listview.$result.on("change", "input.list-row-checkbox, input.list-check-all", function () {
				hideSteps(listview);
			});
		}
		var group = listview.page && listview.page.actions_btn_group;
		var trigger = group && typeof group.find === "function" ? group.find("button") : null;
		if (trigger && typeof trigger.on === "function") {
			trigger.on("click", function () {
				if (anyStepShown(listview)) return;
				var rows = typeof listview.get_checked_items === "function" ? listview.get_checked_items() : [];
				if (rows.length && typeof listview.toggle_workflow_actions === "function") {
					listview.toggle_workflow_actions();
				}
			});
		}
	}

	return {
		mixedStages: mixedStages,
		mixedSelectionMessage: mixedSelectionMessage,
		watchSelection: watchSelection,
		hideSteps: hideSteps,
		anyStepShown: anyStepShown,
		guardStepMenu: guardStepMenu,
		reloadAfterSteps: reloadAfterSteps,
		stepMethod: STEP_METHOD,
		unitQuery: UNIT_QUERY,
		escapeHtml: escapeHtml,
		renderReview: renderReview,
		healthNote: healthNote,
		paintProduct: paintProduct,
		paintListing: paintListing,
		changeRequestNote: changeRequestNote,
		importedNote: importedNote,
		namesInEnglishNote: namesInEnglishNote,
		listingsNote: listingsNote,
		bindListingLinks: bindListingLinks,
		openListings: openListings,
		askChangeReason: askChangeReason,
		reasonMethod: REASON_METHOD,
		writePanel: writePanel,
		workingField: WORKING_FIELD,
		specificationField: SPEC_FIELD,
		renderLines: renderLines,
		renderMissing: renderMissing,
		productApprovalStale: productApprovalStale,
		valueRows: valueRows,
		scheduleProduct: scheduleProduct,
		attachProduct: attachProduct,
		attachListing: attachListing,
		attributeQuery: ATTRIBUTE_QUERY,
		debounceMs: DEBOUNCE_MS,
		valueEventFields: [
			"attribute",
			"value_text",
			"value_long_text",
			"value_integer",
			"value_decimal",
			"value_boolean",
			"value_date",
			"value_option",
			"measurement_value",
			"measurement_uom",
			"value_link_name",
			"value_url",
		],
	};
});
