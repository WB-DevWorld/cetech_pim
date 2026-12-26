// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

// The whole catalogue on one price list, with two presses for the rows in sight (catalogue.py).
(function () {
	const settings = pimReports.settings({
		filters: [
			{
				fieldname: "price_list",
				label: __("Price List"),
				fieldtype: "Link",
				options: "Price List",
				reqd: 1,
				default: frappe.defaults.get_default("selling_price_list"),
				get_query: () => ({ filters: { selling: 1, enabled: 1 } }),
			},
			{ fieldname: "company", label: __("Owning Business"), fieldtype: "Link", options: "Company" },
			{
				fieldname: "state",
				label: __("What to Know"),
				fieldtype: "Select",
				options: [
					"",
					"No cost",
					"Only an estimate",
					"No pricing policy",
					"Not worked out yet",
					"No tax rate",
					"No price yet",
					"Price too low",
					"Price too high",
					"Price is right",
				],
			},
			{ fieldname: "item_group", label: __("Item Group"), fieldtype: "Link", options: "Item Group" },
			{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
			{ fieldname: "show_disabled", label: __("Show Disabled Items Too"), fieldtype: "Check" },
		],
		more: ["item_group", "item_code", "show_disabled"],
		links: {
			item_name: function (row) {
				return ["Item", row.item_code];
			},
		},
		yes_no: ["kept"],
		plain: ["state", "cost_basis", "not_ready"],
	});

	function press(report, wanted, question, method, tell) {
		const codes = (report.data || []).filter(wanted).map((row) => row.item_code);
		if (!codes.length) {
			frappe.msgprint(__("There is no such Item in this list. Change the filters."));
			return;
		}
		frappe.confirm(question(codes.length), () => {
			frappe
				.call({
					method: "cetech_pim.itemproduct_pricing.catalogue." + method,
					type: "POST",
					args: { item_codes: codes, price_list: report.get_filter_value("price_list") },
					freeze: true,
				})
				.then((r) => {
					const done = r.message || {};
					frappe.msgprint(
						done.waiting
							? __("{0} items are being done in the background. Open the report again in a few minutes.", [
									done.waiting,
							  ])
							: tell(done)
					);
					report.refresh();
				});
		});
	}

	const open = settings.onload;
	settings.onload = function (report) {
		open(report);
		report.page.add_inner_button(__("Put the worked-out prices on"), () =>
			press(
				report,
				(row) => !row.kept && ["No price yet", "Price too low", "Price too high"].includes(row.state),
				(count) =>
					__(
						"Items in this list whose price will change: {0}. The new prices go to the shops like any other price. Items whose price is kept are left as they are. Go on?",
						[count]
					),
				"put_prices",
				(done) =>
					__("Prices changed: {0}. Already right: {1}. Left as they were: {2}. Refused: {3}.", [
						done.changed,
						done.same,
						done.left,
						done.failed,
					])
			)
		);
		report.page.add_inner_button(__("Work missing costs back from the price"), () =>
			press(
				report,
				(row) => row.state === "No cost" && row.price_now,
				(count) =>
					__(
						"Items in this list with a price and no cost: {0}. Each gets the cost that today's price would come from, marked Worked back from the price. It is not a real cost, and no price changes. Go on?",
						[count]
					),
				"work_costs_back",
				(done) => __("Costs worked back: {0}. Left as they were: {1}.", [done.made, done.left])
			)
		);
	};

	frappe.query_reports["Selling Prices From Cost"] = settings;
})();
