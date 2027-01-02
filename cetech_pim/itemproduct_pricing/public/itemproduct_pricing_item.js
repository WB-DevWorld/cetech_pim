// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

// ItemProduct Pricing (D34): the Item's lowest selling prices, each with how it was worked out,
// and "Use as the price" for a person who may set prices.
frappe.ui.form.on("Item", {
	refresh(frm) {
		itemproduct_pricing_show(frm);
	},
	itemproduct_landed_cost(frm) {
		const field = frm.get_field("itemproduct_price_floors");
		if (field && frm.is_dirty()) {
			field.$wrapper.html(
				`<p class="text-muted">${__("Save the Item to work out its lowest selling prices.")}</p>`
			);
		}
	},
});

function itemproduct_pricing_show(frm) {
	const field = frm.get_field("itemproduct_price_floors");
	// The Pricing section is on its own permission level (setup.COST_LEVEL): a person without
	// it neither sees the section nor asks for the floors.
	const level = (frm.perm || [])[2];
	if (!field || frm.is_new() || !(level && level.read)) return;
	frappe
		.call("cetech_pim.itemproduct_pricing.engine.item_floors", { item_code: frm.doc.name })
		.then((r) => {
			const data = r.message || { floors: [] };
			const esc = frappe.utils.escape_html;
			if (!data.floors.length) {
				field.$wrapper.html(
					`<p class="text-muted">${__(
						"No lowest selling prices yet. Enter the Landed Cost and save, or add its parts under Landed Costs. If nothing appears, the Item's business has no pricing policy in use, or only an estimate of the cost is known."
					)}</p>`
				);
				return;
			}
			// "$" stands for the dollars of three countries, so an amount abroad says its code.
			const home = frappe.boot.sysdefaults.currency;
			const money = (v, currency) =>
				currency && currency !== home
					? `${esc(currency)} ${format_number(v, null, 2)}`
					: format_currency(v, home);
			const rows = data.floors
				.map((f) => {
					const list = f.price_list ? esc(f.price_list) : __("Any sale");
					const vat = f.prices_include_vat ? __("with VAT") : __("before VAT");
					const now =
						f.current_price === null || f.current_price === undefined
							? __("no price yet")
							: money(f.current_price, f.currency);
					const button =
						f.price_list && data.may_set_price
							? `<button class="btn btn-xs btn-default itemproduct-use" data-floor="${esc(
									f.name
							  )}">${__("Use as the price")}</button>`
							: "";
					return `<tr><td>${list}</td><td><b>${money(f.floor_price, f.currency)}</b> ${vat}</td><td>${now}</td><td>${button}</td></tr>
						<tr><td colspan="4" class="text-muted small">${itemproduct_pricing_parts(f, money)}</td></tr>`;
				})
				.join("");
			field.$wrapper.html(`<table class="table table-bordered table-sm">
				<thead><tr><th>${__("Price List")}</th><th>${__("Lowest Price")}</th><th>${__(
				"Price Now"
			)}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`);
			field.$wrapper.find(".itemproduct-use").on("click", function () {
				frappe
					.call("cetech_pim.itemproduct_pricing.engine.use_floor_as_price", {
						floor: $(this).attr("data-floor"),
					})
					.then(() => {
						frappe.show_alert({ message: __("Price saved."), indicator: "green" });
						itemproduct_pricing_show(frm);
					});
			});
		});
}

// Cost + extra cost + markup + tax = the price, each on its own, and how the cost is known.
function itemproduct_pricing_parts(f, money) {
	const esc = frappe.utils.escape_html;
	// Worked out before the parts were kept one by one: its sentence says it.
	if (!f.cost_basis) return esc(f.working || "");
	const parts = [`${__("Landed cost")} ${money(f.landed_cost)}`];
	if (f.extra_cost) parts.push(`${__("extra cost")} ${money(f.extra_cost)}`);
	parts.push(`${__("markup")} ${money(f.margin_amount)}`);
	let text = parts.join(" + ") + ` = ${money(f.floor_before_vat)} ${__("before tax")}`;
	if (f.prices_include_vat) {
		text += ` + ${__("tax")} ${money(f.vat_amount)} (${flt(f.vat_rate, 2)}%) = ${money(f.floor_price)}`;
	}
	if (f.exchange_rate) {
		const day = f.rate_date ? frappe.datetime.str_to_user(f.rate_date) : "";
		text += ` = ${money(f.floor_price, f.currency)} (${__("rate {0} of {1}", [
			flt(f.exchange_rate, 6),
			day,
		])})`;
	}
	return `${text}<br>${__("Cost")}: ${esc(__(f.cost_basis))}`;
}
