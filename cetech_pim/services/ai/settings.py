# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The switch, the provider, the prices and the spending limits of AI write-ups.

PIM AI Settings is a record of its own, apart from PIM Settings (another branch had that record
open on 28 Nov 2026). It starts switched off. A run may call the provider only with a permit:
`hold_for_call` counts what this calendar month and this run have cost, adds the most the next
call can cost, and holds that amount on the run's log before anything leaves the site. The
caller refuses a call without such a permit (`caller.send`).

Default models, read on the providers' pages on 28 Nov 2026 (see the lane 4 report):
- Anthropic `claude-haiku-5-5`: US$0.10 in, US$0.50 out per million tokens for prompts up to
  100,000 tokens (US$0.50 and US$2.50 above). A run never sends more than about 90,000 tokens
  for one product (`MAX_INPUT_TOKENS`), so the lower price is the one that applies.
- OpenAI `gpt-6-luna`: US$0.10 in, US$0.50 out per million tokens (up to 272,000 tokens).

Refining pictures (D78) has a switch of its own on the same record, Refine Pictures with AI, which
starts off, and a model and prices of its own, because a picture is priced by picture tokens. Read
on OpenAI's pages on 26 Dec 2026: `gpt-image-2.6-sunburst` (fine detail) and `gpt-image-2.6-flare`
(quicker) both cost US$8 per million picture tokens sent, US$5 per million text tokens sent and
US$30 per million picture tokens received. The words sent with a picture are counted at the
picture's price, the higher of the two, so the count is never too low. The two spending limits
above are the same for every kind of run.
"""

from dataclasses import dataclass

import frappe
from frappe import _
from frappe.utils import add_months, cstr, flt, get_first_day, getdate, now_datetime

SETTINGS = "PIM AI Settings"
ANTHROPIC = "Anthropic"
OPENAI = "OpenAI"
PROVIDERS = (ANTHROPIC, OPENAI)
PROVIDER_DEFAULTS = {
	ANTHROPIC: {"model": "claude-haiku-5-5", "price_in": 0.10, "price_out": 0.50},
	OPENAI: {"model": "gpt-6-luna", "price_in": 0.10, "price_out": 0.50},
}
DEFAULT_MONTHLY_LIMIT = 10.0
DEFAULT_RUN_LIMIT = 2.0
DEFAULT_MAX_OUTPUT_TOKENS = 8000
DEFAULT_PICTURE_SIZE = 1200
SMALLEST_PICTURE_SIZE = 800
LARGEST_PICTURE_SIZE = 4000
# Refining pictures (D78): the switch, and the model, quality and prices a picture is counted with.
REFINE_SWITCH = "refine_pictures"
DEFAULT_PICTURE_MODEL = "gpt-image-2.6-sunburst"
PICTURE_QUALITIES = ("Low", "Medium", "High")
DEFAULT_PICTURE_QUALITY = "High"
DEFAULT_PICTURE_PRICE_IN = 8.0
DEFAULT_PICTURE_PRICE_OUT = 30.0
# Most tokens one product may send. It keeps every call under the 100,000-token line where
# claude-haiku-5-5 costs five times as much, and bounds what one product can cost.
MAX_INPUT_TOKENS = 90000

# Who may do what. Fixed in code, as the lane 4 brief set it, and said on the settings page.
SETTINGS_ROLES = frozenset({"System Manager", "PIM Manager"})
RUN_ROLES = frozenset({"PIM Editor", "PIM Manager", "System Manager"})
DECIDE_ROLES = RUN_ROLES
SPECIALIST_ROLES = frozenset({"PIM Manager", "System Manager"})


def _roles(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return {"Administrator", "System Manager"}
	return set(frappe.get_roles(user))


def may_start_runs(user=None):
	return bool(RUN_ROLES & _roles(user))


def may_decide(user=None):
	return bool(DECIDE_ROLES & _roles(user))


def is_specialist(user=None):
	return bool(SPECIALIST_ROLES & _roles(user))


def require_may_start_runs():
	if not may_start_runs():
		frappe.throw(
			_(
				"Your login may not start a write-up. A PIM Editor or a PIM Manager starts it; ask one of them if this product needs one."
			),
			frappe.PermissionError,
		)


@dataclass(frozen=True)
class AISettings:
	enabled: bool
	provider: str
	model: str
	price_in: float
	price_out: float
	monthly_limit: float
	run_limit: float
	max_output_tokens: int
	picture_size: int
	refine_pictures: bool = False
	picture_model: str = DEFAULT_PICTURE_MODEL
	picture_quality: str = DEFAULT_PICTURE_QUALITY
	picture_price_in: float = DEFAULT_PICTURE_PRICE_IN
	picture_price_out: float = DEFAULT_PICTURE_PRICE_OUT


def load_settings():
	"""The settings as one plain value. Unset numbers fall back to the defaults."""
	values = {}
	if frappe.db.exists("DocType", SETTINGS):
		values = frappe.db.get_singles_dict(SETTINGS, cast=True) or {}
	provider = values.get("provider") or ANTHROPIC
	defaults = PROVIDER_DEFAULTS.get(provider, PROVIDER_DEFAULTS[ANTHROPIC])
	return AISettings(
		enabled=bool(int(values.get("enabled") or 0)),
		provider=provider,
		model=(values.get("model") or defaults["model"]).strip(),
		price_in=_number(values.get("price_in"), defaults["price_in"]),
		price_out=_number(values.get("price_out"), defaults["price_out"]),
		monthly_limit=_number(values.get("monthly_limit"), DEFAULT_MONTHLY_LIMIT),
		run_limit=_number(values.get("run_limit"), DEFAULT_RUN_LIMIT),
		max_output_tokens=int(values.get("max_output_tokens") or DEFAULT_MAX_OUTPUT_TOKENS),
		picture_size=int(values.get("picture_size") or DEFAULT_PICTURE_SIZE),
		refine_pictures=bool(int(values.get(REFINE_SWITCH) or 0)),
		picture_model=cstr(values.get("picture_model")).strip() or DEFAULT_PICTURE_MODEL,
		picture_quality=_quality(values.get("picture_quality")),
		picture_price_in=_number(values.get("picture_price_in"), DEFAULT_PICTURE_PRICE_IN),
		picture_price_out=_number(values.get("picture_price_out"), DEFAULT_PICTURE_PRICE_OUT),
	)


def _quality(value):
	return value if value in PICTURE_QUALITIES else DEFAULT_PICTURE_QUALITY


def _number(value, default):
	return default if value in (None, "") else flt(value)


def read_key():
	"""The provider's key, from its encrypted field. Only the caller reads it, for one call."""
	return frappe.utils.password.get_decrypted_password(SETTINGS, SETTINGS, "api_key", raise_exception=False)


def ensure_ai_settings():
	"""Fill the defaults once, on a site that never saved the settings. Never switches anything on."""
	if not frappe.db.exists("DocType", SETTINGS):
		return
	if frappe.db.get_single_value(SETTINGS, "model"):
		return
	doc = frappe.get_doc(SETTINGS)
	defaults = PROVIDER_DEFAULTS[ANTHROPIC]
	doc.enabled = 0
	doc.provider = doc.provider or ANTHROPIC
	doc.model = defaults["model"]
	doc.price_in = defaults["price_in"]
	doc.price_out = defaults["price_out"]
	doc.monthly_limit = DEFAULT_MONTHLY_LIMIT
	doc.run_limit = DEFAULT_RUN_LIMIT
	doc.max_output_tokens = DEFAULT_MAX_OUTPUT_TOKENS
	doc.picture_size = DEFAULT_PICTURE_SIZE
	doc.flags.ignore_permissions = True
	doc.save()


def validate_settings(doc):
	"""Checks on save, as the settings page shows them."""
	if doc.provider not in PROVIDERS:
		frappe.throw(_("Choose the provider: Anthropic or OpenAI."), frappe.ValidationError)
	doc.model = (doc.model or "").strip()
	if not doc.model:
		frappe.throw(
			_("Enter the model, for example {0}.").format(PROVIDER_DEFAULTS[doc.provider]["model"]),
			frappe.ValidationError,
		)
	for field, label in (
		("price_in", _("Price per Million Tokens Sent")),
		("price_out", _("Price per Million Tokens Received")),
		("monthly_limit", _("Spending Limit per Month")),
		("run_limit", _("Limit per Run")),
	):
		if flt(doc.get(field)) < 0:
			frappe.throw(
				_("{0} cannot be below zero. Enter zero or more.").format(label), frappe.ValidationError
			)
	if int(doc.max_output_tokens or 0) < 1000:
		frappe.throw(
			_("Longest Answer must be at least 1000 tokens, or a product's write-up is cut off."),
			frappe.ValidationError,
		)
	size = int(doc.picture_size or 0)
	if size < SMALLEST_PICTURE_SIZE or size > LARGEST_PICTURE_SIZE:
		frappe.throw(
			_("Size of Cleaned Pictures must be between {0} and {1} pixels.").format(
				SMALLEST_PICTURE_SIZE, LARGEST_PICTURE_SIZE
			),
			frappe.ValidationError,
		)
	_validate_refining(doc)
	if int(doc.enabled or 0):
		if not _key_is_set(doc):
			frappe.throw(_("Enter the provider's key before switching write-ups on."), frappe.ValidationError)
		if flt(doc.price_in) <= 0 or flt(doc.price_out) <= 0:
			frappe.throw(
				_(
					"Enter both prices from the provider's price page before switching write-ups on; without them the limits cannot be kept."
				),
				frappe.ValidationError,
			)
		if flt(doc.monthly_limit) <= 0 or flt(doc.run_limit) <= 0:
			frappe.throw(
				_("Enter a spending limit per month and a limit per run before switching write-ups on."),
				frappe.ValidationError,
			)


def _validate_refining(doc):
	"""The boxes for refining pictures (D78). Saving them never switches anything on.

	A site that saved its settings before these boxes came has them empty: an empty one is filled
	with what the PIM would use anyway. A picture is never free, so a price of zero is taken as not
	filled in: the limits could not be kept with it.
	"""
	doc.picture_model = cstr(doc.get("picture_model")).strip() or DEFAULT_PICTURE_MODEL
	doc.picture_quality = _quality(doc.get("picture_quality"))
	for field, default, label in (
		("picture_price_in", DEFAULT_PICTURE_PRICE_IN, _("Price per Million Picture Tokens Sent")),
		("picture_price_out", DEFAULT_PICTURE_PRICE_OUT, _("Price per Million Picture Tokens Received")),
	):
		if flt(doc.get(field)) < 0:
			frappe.throw(
				_("{0} cannot be below zero. Enter the price from the provider's price page.").format(label),
				frappe.ValidationError,
			)
		if not flt(doc.get(field)):
			doc.set(field, default)
	if not int(doc.get(REFINE_SWITCH) or 0):
		return
	from cetech_pim.services.ai import caller

	if doc.provider not in caller.PICTURE_EDITORS:
		# Said, not refused: the box may be ticked before the provider is changed.
		frappe.msgprint(
			_(
				"{0} edits no pictures, so Refine Pictures with AI changes nothing yet. Pictures are refined while the provider is {1}."
			).format(doc.provider, ", ".join(caller.PICTURE_EDITORS)),
			indicator="orange",
			alert=True,
		)


def _key_is_set(doc):
	value = doc.get("api_key")
	if value and not set(str(value)) <= {"*"}:
		return True
	return bool(read_key())


# ---------------------------------------------------------------- spending


@frappe.whitelist()
def spending_by_use():
	"""This month's cost for each kind of work the AI does, for the settings page."""
	frappe.has_permission(SETTINGS, "read", throw=True)
	from cetech_pim.services.ai import (
		key_check,
		local_words,
		photos,
		prompts,
		refining,
		voice,
	)

	start, end = month_window()
	rows = frappe.db.sql(
		"""
		select prompt_name, count(*) as runs, coalesce(sum(cost), 0) as cost
		from `tabPIM AI Run`
		where started_on >= %s and started_on < %s
		group by prompt_name
		order by cost desc, prompt_name
		""",
		(start, end),
		as_dict=True,
	)
	return [
		{
			"use": _(prompts.TITLES.get(row.prompt_name, row.prompt_name or "")),
			"runs": int(row.runs),
			"cost": _money(row.cost),
		}
		for row in rows
	]


def month_window(moment=None):
	moment = moment or now_datetime()
	start = get_first_day(getdate(moment))
	return start, add_months(start, 1)


def spent_this_month(moment=None):
	"""What this calendar month's runs cost, counted from the providers' answers, plus what is
	held for calls in progress."""
	if not frappe.db.exists("DocType", "PIM AI Run"):
		return 0.0
	start, end = month_window(moment)
	row = frappe.db.sql(
		"""
		select coalesce(sum(cost), 0) + coalesce(sum(reserved), 0)
		from `tabPIM AI Run`
		where started_on >= %s and started_on < %s
		""",
		(start, end),
	)
	return flt(row[0][0]) if row else 0.0


def call_ceiling(settings, input_tokens):
	"""The most one call can cost: every token it sends, and the longest answer allowed."""
	return (input_tokens * settings.price_in + settings.max_output_tokens * settings.price_out) / 1_000_000


def cost_of(settings, tokens_in, tokens_out):
	return (int(tokens_in or 0) * settings.price_in + int(tokens_out or 0) * settings.price_out) / 1_000_000


@dataclass
class Permit:
	"""Leave for one call, held on the run's log. `caller.send` refuses a call without one."""

	run: str
	amount: float
	used: bool = False


class LimitReached(Exception):
	"""The next call would pass a limit. `reason` is said to staff as it is."""

	def __init__(self, reason):
		super().__init__(reason)
		self.reason = reason


class SwitchedOff(Exception):
	pass


def hold_for_call(run_name, input_tokens, settings=None, most_cost=None):
	"""Check both limits for the next call and hold its most on the run, or raise LimitReached.

	The settings row is locked while the month is counted, so two runs that start at the same
	moment cannot both take the last of the month's limit. ``most_cost`` is given where a call is
	not priced by its tokens.
	"""
	settings = settings or load_settings()
	if not settings.enabled:
		raise SwitchedOff()
	frappe.db.sql(
		"select value from `tabSingles` where doctype = %s and field = 'enabled' for update",
		(SETTINGS,),
	)
	ceiling = call_ceiling(settings, input_tokens) if most_cost is None else most_cost
	run_cost = flt(frappe.db.get_value("PIM AI Run", run_name, "cost"))
	if run_cost + ceiling > settings.run_limit + 1e-9:
		raise LimitReached(
			_(
				"Stopped before the limit per run was passed: this run has cost US${0}, and the next product could cost up to US${1}, while the limit per run is US${2}. Start the products that were not started in a new run, or a PIM Manager raises the limit per run in AI Settings."
			).format(_money(run_cost), _money(ceiling), _money(settings.run_limit))
		)
	month = spent_this_month()
	if month + ceiling > settings.monthly_limit + 1e-9:
		raise LimitReached(
			_(
				"Stopped before this month's spending limit was passed: this month has cost US${0}, and the next product could cost up to US${1}, while the limit is US${2}. A PIM Manager can raise the limit in AI Settings."
			).format(_money(month), _money(ceiling), _money(settings.monthly_limit))
		)
	frappe.db.set_value("PIM AI Run", run_name, "reserved", ceiling, update_modified=False)
	return Permit(run=run_name, amount=ceiling)


def release_hold(run_name):
	frappe.db.set_value("PIM AI Run", run_name, "reserved", 0, update_modified=False)


def _money(value):
	value = flt(value)
	return f"{value:.4f}" if value < 1 else f"{value:.2f}"
