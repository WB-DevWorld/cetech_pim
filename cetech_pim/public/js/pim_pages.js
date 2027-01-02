// What each page of the PIM says about itself, in staff words: read by pim_every_page.js, which
// draws it. `keep` names the boxes whose help is never folded: money, sending, stock, and whatever
// cannot be undone.

(function (root) {
	var PAGES = {
		// Pages
		"pim-home": {
			title: "Products",
			home: "My Work",
			who: "whoever prepares, checks or looks up products (the roles PIM Editor, PIM Reviewer, PIM Manager and PIM Viewer)",
		},
		"pim-many-photos": {
			title: "Photos of Many Products",
			who: "whoever adds products (the roles PIM Editor and PIM Manager)",
		},
		// Reports
		"PIM Catalogue Health": {
			title: "Catalogue Health",
			about: "What each product still needs before it can be checked. Press a name to open the product.",
		},
		"PIM Product Review Queue": {
			title: "Product Review Queue",
			about: "Products that wait for somebody: to be finished, checked or approved.",
		},
		"PIM Listing Readiness": {
			title: "Listing Readiness",
			about: "Every place a product is listed, and why it is not ready there yet.",
		},
		"PIM Quality Issue Detail": {
			title: "Quality Issue Detail",
			about: "What is wrong, one line for each thing, the most serious first. Press a name to put it right.",
		},
		"PIM Quality Issue Summary": {
			title: "Quality Issue Summary",
			about: "The same things wrong, counted, so that the commonest can be put right first.",
		},
		"PIM AI Answers": {
			title: "How Good the AI's Answers Are",
			about: "What staff did with each kind of answer: used it as written, changed it first, or left it out.",
		},
		"PIM What Is Used": {
			title: "What Is Used",
			about: "How often each page, report and button is used, by how many people, and which switches are on. Nobody is named.",
		},
		"PIM Items Without Batches": {
			title: "Items Without Batches",
			about: "Goods that expire or can hurt somebody, and whose Item in ERPNext has no batch number or expiry date yet. Those without stock can still be put right.",
		},
		"PIM Use Count": {
			title: "Use Counts",
			about: "One line a day for each page, report and button used. The report What Is Used adds them up.",
			empty: "Nothing counted yet",
			none: "Nothing found",
		},
		"Selling Prices From Cost": {
			title: "Selling Prices From Cost",
			about: "Every item that is sold: its landed cost, the markup, the tax, the price that makes, and the price now. Choose a price list first.",
		},
		"Prices for Each Country": {
			title: "Prices for Each Country",
			about: "Each product of one business in each country it sells to: the lowest price, the price now, the fees, and what is still missing.",
		},
		"Prices Below Floor": {
			title: "Prices That Are Too Low",
			about: "Selling prices under the lowest price allowed, and by how much. Press a name to open the item.",
		},

		// Products and what belongs to them. The words of an empty product list are in pim_list_words.js.
		"PIM Product Model": {
			about: "Every product. To add or change one product, My Work is quicker.",
			keep: ["enabled", "not_sold_online", "not_sold_on", "where_sold_section", "goes_with", "goes_with_section"],
		},
		"PIM SKU": {
			title: "Items (SKU)",
			about: "One line for each thing on the shelf: each size and each colour of a product.",
			empty: "No item yet",
			none: "No item found",
			add: "Add an item",
			keep: ["erp_item", "stock_uom"],
		},
		"PIM Sellable Offer": {
			title: "Offers",
			about: "How an item is sold: 1 piece, a box of 200, half a yard.",
			empty: "No offer yet",
			none: "No offer found",
			add: "Add an offer",
			keep: ["store_sku", "store_sku_locked"],
		},
		"PIM Company SKU": {
			title: "Company SKUs",
			about: "The code each company sells an item under. The PIM gives it; the item keeps its own code and its one stock item.",
			empty: "No company SKU yet",
			none: "No company SKU found",
			add: "Add a company SKU",
			keep: ["enabled"],
		},
		"PIM Company Pack SKU": {
			title: "Company SKUs of packs",
			about: "The code each company sells a pack under, such as a box of 50. The PIM gives it to every company that sells the item in the pack.",
			empty: "No pack has a company SKU yet",
			none: "No company SKU of a pack found",
			keep: ["enabled"],
		},
		"PIM Listing": {
			title: "Listings",
			about: "One line for each offer in each shop. A listing must be approved before the shop gets it.",
			empty: "No listing yet",
			none: "No listing found",
			add: "Add a listing",
			keep: ["enabled"],
		},
		"PIM Localized Content": {
			title: "Names and Descriptions",
			about: "What customers read about a product, one line for each language.",
			empty: "No words yet",
			none: "No words found",
			add: "Add words",
		},
		"PIM Local Text": {
			title: "Words for a Place",
			about: "Words that differ for one place or one shop. Everywhere else the usual words are shown.",
			empty: "No words for a place yet",
			none: "No words for a place found",
			add: "Add words for a place",
		},
		"PIM Product Media": {
			title: "Pictures on Products",
			about: "Which picture, video or document is on which product. It is easier to add them on the product.",
			empty: "No picture on a product yet",
			none: "No picture found",
			add: "Add a picture",
		},
		"PIM Shop Media": {
			title: "Pictures in Each Shop",
			about: "Products whose pictures differ in one shop. Every other product shows the shared pictures.",
			empty: "Every shop shows the shared pictures",
			none: "No product found",
			keep: ["pictures", "chosen"],
		},
		"PIM Media Asset": {
			title: "Picture Files",
			about: "The files themselves. One file can be used on several products.",
			empty: "No file yet",
			none: "No file found",
			add: "Add a file",
		},
		"PIM Picture Copy": {
			title: "Cleaned Copies of Pictures",
			about: "Tidied copies waiting beside the original: accept one and it takes its place. A picture refined by AI is kept or not on the product's page.",
			empty: "No cleaned copy yet",
			none: "No cleaned copy found",
		},
		"PIM Offer Logistics": {
			title: "Packed Size and Weight",
			about: "How big and heavy each pack is, for couriers. It is easier to enter on the product.",
			empty: "No packed size yet",
			none: "No packed size found",
			add: "Add a packed size",
			keep: ["contains_battery_answer", "flammable_answer", "sent_abroad"],
		},
		"PIM SKU Logistics": {
			title: "Item Size and Weight",
			about: "The size of the item itself, without its packing.",
			empty: "No item size yet",
			none: "No item size found",
			add: "Add an item size",
		},

		// Write-ups and photos
		"PIM AI Proposal": {
			title: "Write-up Proposals",
			about: "What the AI suggests for a product. Nothing is used until a person accepts it.",
			empty: "No proposal yet",
			none: "No proposal found",
		},
		"PIM AI Run": {
			about: "Each time the AI was asked for something, with who asked and what it cost.",
		},
		"PIM AI Prompt": {
			title: "Prompt Library",
			about: "Ready-made wishes for the AI's work. Staff pick one under How should it be done? when they start it.",
			empty: "No prompt yet",
			none: "No prompt found",
			add: "Add a prompt",
		},
		"PIM AI Settings": {
			keep: ["enabled", "api_key", "model"],
		},
		"PIM Check In": {
			title: "Photos Waiting",
			about: "Photos of goods, taken before there is a product. Start from photos on My Work.",
			empty: "No photos waiting",
			none: "No photos found",
		},
		"PIM Product Evidence": {
			title: "Evidence",
			about: "Pictures, documents and notes a write-up may use. Ticked ones are sent to the AI provider.",
			empty: "No evidence yet",
			none: "No evidence found",
			add: "Add evidence",
			keep: ["use_in_write_ups"],
		},

		"PIM Private Paper": {
			title: "Private Papers",
			about: "Proof that a product may be sold, such as a brand's permission or an invoice. Customers and the AI never get it.",
			empty: "No private paper yet",
			none: "No private paper found",
			add: "Add a private paper",
		},

		// Set-up
		"PIM Product Family": {
			title: "Product Families",
			about: "Kinds of product, such as Hand Tool. The family decides which details staff are asked for.",
			empty: "No family yet",
			none: "No family found",
			add: "Add a family",
			keep: ["shop_cost_centre", "erp_item_group", "sent_abroad"],
		},
		"PIM Attribute": {
			title: "Specifications",
			about: "Details a product can have, such as Material or Weight.",
			empty: "No specification yet",
			none: "No specification found",
			add: "Add a specification",
		},
		"PIM Attribute Group": {
			title: "Groups of Specifications",
			about: "Headings that keep specifications together, such as Size and Weight.",
			empty: "No group yet",
			none: "No group found",
			add: "Add a group",
		},
		"PIM Attribute Option": {
			title: "Choices for a Specification",
			about: "What staff can pick, such as Red or Blue for Colour.",
			empty: "No choice yet",
			none: "No choice found",
			add: "Add a choice",
		},
		"PIM Category": {
			title: "Categories",
			about: "Where customers look for a product, such as Hand Tools.",
			empty: "No category yet",
			none: "No category found",
			add: "Add a category",
		},
		"PIM Google Category": {
			title: "Google's Categories",
			about: "Google's own list, to pick from. Nobody changes it by hand.",
			empty: "Google's list is not loaded yet",
			none: "No Google category found",
		},
		"PIM Name Translation": {
			about: "Names of specifications, groups, choices, units and offers in French and other languages.",
		},
		"PIM Place": {
			title: "Places to Write For",
			about: "Countries, regions and cities that can have their own words.",
			empty: "No place yet",
			none: "No place found",
			add: "Add a place",
		},
		"PIM Search Phrase": {
			title: "What People Search For",
			about: "Words customers really type. They help whoever writes about a product.",
			empty: "No search words yet",
			none: "No search words found",
			add: "Add search words",
		},
		"PIM Application": {
			title: "Uses",
			about: "What a product can be used for, such as Water Transfer.",
			empty: "No use yet",
			none: "No use found",
			add: "Add a use",
		},
		"PIM Audience": {
			title: "Kinds of Customer",
			about: "Who a listing is for, such as shoppers or dealers.",
			empty: "No kind of customer yet",
			none: "No kind of customer found",
			add: "Add a kind of customer",
		},
		"PIM Media Role": {
			title: "Kinds of File",
			about: "What a file is for: main picture, packaging, manual.",
			empty: "No kind yet",
			none: "No kind found",
			add: "Add a kind",
		},
		"PIM Quality Rule": {
			title: "Quality Rules",
			about: "What the PIM checks on every product and listing.",
			empty: "No rule yet",
			none: "No rule found",
			keep: ["blocks_readiness"],
		},
		"PIM Settings": {
			keep: [
				"different_person_approval",
				"keep_ready_step",
				"daily_summary",
				"make_erp_items",
				"editors_make_erp_items",
				"new_item_stock_uom",
				"batches_for_goods_that_expire",
				"default_owning_business",
				"items_need_cost_centre",
			],
		},

		// Shops
		"PIM Sales Surface": {
			title: "Places We Sell",
			about: "Each online shop, till and marketplace where products can be listed.",
			empty: "No place we sell yet",
			none: "No place we sell found",
			add: "Add a place we sell",
			keep: ["enabled", "businesses_not_sold_here", "shows_goods_not_new", "shows_goods_with_lowest_age", "usual_pictures"],
		},
		"PIM External System": {
			title: "Kinds of Shop System",
			about: "Such as WooCommerce or Medusa. Set up once by a Manager.",
			empty: "No shop system yet",
			none: "No shop system found",
			add: "Add a shop system",
		},
		"PIM External Instance": {
			title: "Stores",
			about: "Each copy of a shop system: the live store, the practice store.",
			empty: "No store yet",
			none: "No store found",
			add: "Add a store",
			keep: ["outbound_mode"],
		},
		"PIM External Entity Mapping": {
			title: "Numbers the Shops Use",
			about: "Which number each shop gave to a product. Kept by the PIM.",
			empty: "No shop number yet",
			none: "No shop number found",
		},

		// Prices. Their help is about money, so all of it stays in sight.
		"ItemProduct Pricing Settings": {
			keep: ["enforcement", "default_company", "refuse_without_floor", "cost_source", "use_estimates", "apply_floor"],
		},
		"Pricing Policy": {
			title: "Pricing Policies",
			about: "The margins a business needs on its goods. The lowest selling prices are worked out from them.",
			empty: "No pricing policy yet",
			none: "No pricing policy found",
			add: "Add a pricing policy",
			keep: ["item_group", "margin_basis", "minimum_margin", "extra_percent", "extra_amount", "tax_template", "apply_floor"],
		},
		"Price Floor": {
			title: "Lowest Selling Prices",
			about: "The lowest price of each item on each price list. Worked out by the system, never typed.",
			empty: "No lowest price yet",
			none: "No lowest price found",
			keep: ["floor_price", "floor_before_vat"],
		},
		"Item Landed Cost": {
			title: "Landed Costs",
			about: "What one unit of each item costs to bring in: the supplier's price, freight, duty, clearing. The prices are worked out from it.",
			empty: "No landed cost yet",
			none: "No landed cost found",
			add: "Add a landed cost",
			keep: ["cost_basis", "landed_cost", "purchase_price", "exchange_rate", "total_typed", "recoverable_tax"],
		},
		"Item Country Fee": {
			title: "Fees for Each Country",
			about: "What a customer abroad pays for having a product sent: delivery, import duty and customs fee, each on its own. Without a row for a country, the product is not sold there.",
			empty: "No fees yet",
			none: "No fees found",
			add: "Add the fees for a country",
		},
		"Price History": {
			title: "Price History",
			about: "Every change of a selling price or a landed cost: from what to what, who, when and why.",
			empty: "No change yet",
			none: "No change found",
		},
		"Price Floor Exception": {
			title: "Permissions to Sell Lower",
			about: "Each time selling below the lowest price was asked for. It counts only once a Pricing Approver submits it.",
			empty: "Nobody has asked to sell lower",
			none: "No permission found",
			add: "Ask to sell lower",
			keep: ["lowest_price", "valid_until"],
		},
		"Purchase Cost": {
			title: "What Items Cost Us",
			about: "The latest cost of one unit of each item, taken from purchases. Never typed.",
			empty: "No purchase cost yet",
			none: "No purchase cost found",
			keep: ["cost"],
		},

		// History
		"PIM Publication Snapshot": {
			title: "Copies Prepared for Shops",
			about: "What was approved and prepared, kept as it was. It is not proof that a shop shows it.",
			empty: "Nothing prepared yet",
			none: "Nothing found",
		},
		"PIM Sync Log": {
			title: "What Was Done",
			about: "What the PIM and the shops did, newest first. Sent to Store means the shop confirmed it.",
			empty: "Nothing done yet",
			none: "Nothing found",
			keep: ["status", "event_type"],
		},
		"PIM Quality Issue": {
			title: "Findings",
			about: "Each thing the PIM found. It closes a line by itself once it is put right.",
			empty: "Nothing wrong",
			none: "Nothing found",
		},
	};

	function describeAll(everyPage) {
		Object.keys(PAGES).forEach(function (name) {
			everyPage.describe(name, PAGES[name]);
		});
	}

	// A form's Connections name each list by its record type ("PIM Localized Content"). They take the
	// title staff see over that list. Only the words change.
	function nameConnections(frm) {
		if (!PAGES[frm.doctype] || !frm.wrapper) return;
		var form = frm.wrapper.querySelectorAll ? frm.wrapper : frm.wrapper[0];
		form.querySelectorAll(".document-link[data-doctype] .badge-link").forEach(function (link) {
			var words = PAGES[link.closest(".document-link").getAttribute("data-doctype")];
			if (words && words.title) link.textContent = root.__(words.title);
		});
	}

	if (typeof module === "object" && module.exports) {
		module.exports = { pages: PAGES, describeAll: describeAll };
	} else if (root.pimEveryPage) {
		describeAll(root.pimEveryPage);
		root.jQuery(root.document).on("form-refresh", function (event, frm) {
			root.setTimeout(function () {
				nameConnections(frm);
			}, 0);
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this);
