# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The whole catalogue at once: which Item has a cost, what its price should be, and the bulk presses (D71).

``look`` reads one price list and says of every Item that is sold what stands in the way of its price.
The report Selling Prices From Cost shows it. ``put_prices`` puts the worked-out prices on for the
Items a person chose, and ``work_costs_back`` fills missing costs from today's prices, marked as such.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, strip_html

from cetech_pim.itemproduct_pricing import costs, engine, history, rates
from cetech_pim.itemproduct_pricing.setup import may_see_cost

NO_COST = "No cost"
ESTIMATE_ONLY = "Only an estimate"
NO_POLICY = "No pricing policy"
NOT_WORKED_OUT = "Not worked out yet"
NO_TAX = "No tax rate"
NO_PRICE = "No price yet"
TOO_LOW = "Price too low"
TOO_HIGH = "Price too high"
RIGHT = "Price is right"
STATES = (NO_COST, ESTIMATE_ONLY, NO_POLICY, NOT_WORKED_OUT, NO_TAX, NO_PRICE, TOO_LOW, TOO_HIGH, RIGHT)
# The states in which there is a worked-out price that differs from today's.
TO_PUT_ON = (NO_PRICE, TOO_LOW, TOO_HIGH)

AT_ONCE = 200


def only_for_cost_people():
	if not may_see_cost():
		frappe.throw(
			_("Only a Pricing Approver, Accounts Manager or Purchase Manager may see what Items cost."),
			frappe.PermissionError,
		)


def _items(filters):
	where = {"has_variants": 0, "is_sales_item": 1}
	if not cint(filters.get("show_disabled")):
		where["disabled"] = 0
	if filters.get("item_code"):
		where["name"] = filters.item_code
	if filters.get("item_group"):
		bounds = frappe.db.get_value("Item Group", filters.item_group, ["lft", "rgt"], as_dict=True)
		if bounds:
			where["item_group"] = [
				"in",
				frappe.get_all(
					"Item Group", filters={"lft": [">=", bounds.lft], "rgt": ["<=", bounds.rgt]}, pluck="name"
				),
			]
	meta = frappe.get_meta("Item")
	fields = ["name", "item_name", "item_group", "stock_uom", "image", "description", "disabled"]
	fields += [
		name for name in (engine.OWNER_FIELD, engine.LANDED_COST, engine.KEEP_PRICE) if meta.has_field(name)
	]
	return frappe.get_all("Item", filters=where, fields=fields, order_by="item_name asc, name asc")


def _prices(price_list):
	"""{item code: price of one stock unit for anyone}, as engine.price_record chooses it."""
	today = frappe.utils.getdate()
	units = dict(frappe.get_all("Item", fields=["name", "stock_uom"], as_list=True))
	found = {}
	for row in frappe.get_all(
		"Item Price",
		filters={
			"price_list": price_list,
			"selling": 1,
			"customer": ["is", "not set"],
			"batch_no": ["is", "not set"],
			"packing_unit": ["in", [0, 1]],
		},
		fields=["item_code", "price_list_rate", "uom", "valid_from", "valid_upto"],
		order_by="valid_from desc, creation desc",
	):
		if row.item_code in found or (row.uom and row.uom != units.get(row.item_code)):
			continue
		if (row.valid_from and row.valid_from > today) or (row.valid_upto and row.valid_upto < today):
			continue
		found[row.item_code] = flt(row.price_list_rate)
	return found


def _not_ready(item, stock):
	"""What a customer would miss, besides the price. Read from ERPNext's Item only."""
	missing = []
	if not item.image:
		missing.append(_("picture"))
	words = strip_html(cstr(item.description)).strip()
	if not words or words in (item.item_name, item.name):
		missing.append(_("description"))
	if not item.item_group or item.item_group in ("Uncategorized", "All Item Groups"):
		missing.append(_("category"))
	if stock.get(item.name, 0) <= 0:
		missing.append(_("stock"))
	return ", ".join(missing)


def look(filters):
	"""One row per Item that is sold, for one price list."""
	only_for_cost_people()
	filters = frappe._dict(filters or {})
	price_list = filters.get("price_list")
	if not price_list:
		return []
	company_of_none = engine.settings().default_company or frappe.defaults.get_global_default("company")
	prices = _prices(price_list)
	currency = frappe.db.get_value("Price List", price_list, "currency")
	stock = {
		row.item_code: flt(row.quantity)
		for row in frappe.get_all(
			"Bin", fields=["item_code", {"SUM": "actual_qty", "as": "quantity"}], group_by="item_code"
		)
	}
	floors = {
		row.item_code: row
		for row in frappe.get_all(
			engine.FLOOR,
			filters={"price_list": price_list},
			fields=[
				"item_code",
				"floor_price",
				"floor_before_vat",
				"prices_include_vat",
				"landed_cost",
				"cost_basis",
				"extra_cost",
				"margin_amount",
				"vat_rate",
				"vat_amount",
			],
		)
	}
	records = {
		row.item_code: row
		for row in frappe.get_all(costs.RECORD, fields=["item_code", "landed_cost", "cost_basis"])
	}
	with_cost = costs.codes_with_cost()
	covered = {}
	rows = []
	for item in _items(filters):
		company = item.get(engine.OWNER_FIELD) or company_of_none
		if filters.get("company") and company != filters.company:
			continue
		floor = floors.get(item.name)
		price = prices.get(item.name)
		row = frappe._dict(
			item_code=item.name,
			item_name=item.item_name,
			item_group=item.item_group,
			company=company,
			currency=currency,
			# The cost and its parts stand in the currency of the business, also for a list in another (D83).
			cost_currency=engine.company_currency(company),
			price_now=price,
			kept=cint(item.get(engine.KEEP_PRICE)),
			not_ready=_not_ready(item, stock),
		)
		if floor:
			row.update(
				landed_cost=floor.landed_cost,
				cost_basis=floor.cost_basis,
				markup=flt(floor.margin_amount) + flt(floor.extra_cost),
				before_tax=floor.floor_before_vat,
				tax=floor.vat_amount,
				worked_out=floor.floor_price,
			)
			if price:
				row.difference = flt(floor.floor_price - price, 2)
			row.state = _state(floor, price, item)
		else:
			record = records.get(item.name)
			if flt(item.get(engine.LANDED_COST)) > 0 or item.name in with_cost:
				# A cost and a policy, and no floor: nobody has worked this Item out since it got them.
				key = (company, item.item_group)
				if key not in covered:
					covered[key] = _policy_has_list(company, item.item_group, price_list)
				row.state = NOT_WORKED_OUT if covered[key] else NO_POLICY
			elif record:
				row.update(landed_cost=record.landed_cost, cost_basis=record.cost_basis, state=ESTIMATE_ONLY)
			else:
				row.state = NO_COST
		if filters.get("state") and row.state != filters.state:
			continue
		rows.append(row)
	return rows


def _policy_has_list(company, item_group, price_list):
	policy = engine.find_policy(company, item_group)
	return bool(policy) and any(row.price_list == price_list for row in policy.get("price_lists") or [])


def _state(floor, price, item):
	if cint(floor.prices_include_vat) and not flt(floor.vat_rate):
		# Exempt goods carry a tax treatment of their own; anything else misses its tax.
		company = item.get(engine.OWNER_FIELD) or engine.item_company(item)
		if not engine._item_tax_template(item, company):
			return NO_TAX
	if not price:
		return NO_PRICE
	now, wanted = flt(price, 2), flt(floor.floor_price, 2)
	return RIGHT if now == wanted else (TOO_LOW if now < wanted else TOO_HIGH)


def _codes(item_codes):
	codes = frappe.parse_json(item_codes) or []
	if not isinstance(codes, list):
		frappe.throw(_("Choose the Items first."))
	return list(dict.fromkeys(cstr(code) for code in codes if code))


@frappe.whitelist(methods=["POST"])
def put_prices(item_codes, price_list):
	"""Put the worked-out price on for these Items, up or down. An Item whose price is kept is left."""
	only_for_cost_people()
	if not frappe.has_permission("Item Price", "write") or not frappe.has_permission("Item Price", "create"):
		frappe.throw(_("You may not change prices. Ask an Accounts Manager."), frappe.PermissionError)
	codes = _codes(item_codes)
	if len(codes) > AT_ONCE:
		frappe.enqueue(
			_put_prices,
			codes=codes,
			price_list=price_list,
			save_as_you_go=True,
			queue="long",
			timeout=3600,
			enqueue_after_commit=True,
		)
		return {"waiting": len(codes)}
	return _put_prices(codes, price_list)


def _put_prices(codes, price_list, save_as_you_go=False):
	answer = {"changed": 0, "same": 0, "left": 0, "failed": 0}
	rows = {row.item_code: row for row in look({"price_list": price_list, "show_disabled": 1})}
	with history.because(_("A person put the worked-out prices on")):
		for number, code in enumerate(codes, start=1):
			row = rows.get(code)
			if row and row.state == RIGHT:
				answer["same"] += 1
			elif not row or row.kept or row.state not in TO_PUT_ON:
				answer["left"] += 1
			else:
				frappe.db.savepoint("itemproduct_price")
				messages = len(frappe.local.message_log)
				try:
					engine.put_price(code, price_list, row.worked_out)
					answer["changed"] += 1
				except frappe.QueryDeadlockError:
					raise  # The database has undone every savepoint with it (engine.refresh_many).
				except Exception:
					frappe.db.rollback(save_point="itemproduct_price")
					del frappe.local.message_log[messages:]
					frappe.log_error(title=f"ItemProduct Pricing: no price put on {code}")
					answer["failed"] += 1
			if save_as_you_go and number % 100 == 0:
				frappe.db.commit()
	return answer


@frappe.whitelist(methods=["POST"])
def work_costs_back(item_codes, price_list):
	"""Give Items that have a price and no cost a cost worked back from that price, marked as such."""
	only_for_cost_people()
	frappe.has_permission(costs.RECORD, "create", throw=True)
	codes = _codes(item_codes)
	if len(codes) > AT_ONCE:
		frappe.enqueue(
			_work_costs_back,
			codes=codes,
			price_list=price_list,
			save_as_you_go=True,
			queue="long",
			timeout=3600,
			enqueue_after_commit=True,
		)
		return {"waiting": len(codes)}
	return _work_costs_back(codes, price_list)


def _work_costs_back(codes, price_list, save_as_you_go=False):
	answer = {"made": 0, "left": 0}
	prices = _prices(price_list)
	for number, code in enumerate(codes, start=1):
		answer["made" if _work_one_back(code, price_list, prices.get(code)) else "left"] += 1
		if save_as_you_go and number % 100 == 0:
			frappe.db.commit()
	return answer


def _work_one_back(code, price_list, price):
	if not price or not frappe.db.exists("Item", code):
		return False
	item = frappe.get_cached_doc("Item", code)
	if cint(item.has_variants) or costs.cost_of(item).cost > 0:
		return False
	policy = engine.find_policy(engine.item_company(item), item.item_group)
	line = next((row for row in (policy.price_lists if policy else []) if row.price_list == price_list), None)
	if not line or rates.of_list(policy.company, price_list).foreign:
		# A price in another currency moves with its rate, so no cost is read out of it.
		return False
	rate, own_tax = engine.item_vat_rate(item, policy)
	if cint(line.prices_include_vat) and not rate and not own_tax:
		return False
	margin = policy.wholesale_margin if line.kind == "Wholesale" else policy.retail_margin
	cost = costs.cost_behind(price, margin, policy, rate, cint(line.prices_include_vat))
	return cost > 0 and costs.save_worked_back(code, cost, price_list, price)
