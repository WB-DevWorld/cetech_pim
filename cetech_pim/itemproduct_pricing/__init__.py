# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""ItemProduct Pricing: price floors from landed cost (D34). See engine.py.

Kept apart from the rest of the PIM so it can become an app of its own: it imports nothing from
`cetech_pim` outside this folder, and nothing outside this folder imports it (hooks.py names it
only as strings). `tests/test_itemproduct_pricing.py` holds both sides to that.
"""
