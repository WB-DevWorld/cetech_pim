# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""WooCommerce adapter contract.

This version describes a desired catalogue document. It is not the PIM
publication contract, and it is not a transport client.
"""

ADAPTER_PROVIDER = "woocommerce"
# 1.1 (app 0.9.0): store text keeps units and option labels; a variable product gets one
# selector for every variant dimension that differs between its items, not only the first.
ADAPTER_CONTRACT = "1.2"
CAPTURE_CONTRACT = "1.0"
WOO_API = "wc/v3"
SAFE_STATUS = "draft"
SAFE_VISIBILITY = "hidden"
DEFERRED_EXTENSIONS = ("b2bking", "cetech_plugin_meta", "rank_math", "woodmart", "wp" + "ml")
PRICE_STOCK_KEYS = frozenset(
	{
		"regular_price",
		"sale_price",
		"price",
		"stock_quantity",
		"stock_status",
		"manage_stock",
		"backorders",
	}
)
