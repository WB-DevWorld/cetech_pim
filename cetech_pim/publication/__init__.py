# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Channel-independent publication contract.

The app version and this contract version are different. A breaking change to
the canonical payload must change CONTRACT_VERSION on purpose.
"""

CONTRACT_NAME = "cetech_pim_publication"
# 1.1 (app 0.9.0): adds `variant` (the SKU's label and typed variant values), `identity` (the
# SKU's permanent PIM code, the SKU the shop is given, and the offer's pack unit and pack code), and on every attribute entry
# `unit_symbol` and `option_label`. Nothing was removed or renamed, so a reader of 1.0 payloads
# keeps working; a 1.0 payload simply has none of these.
# 1.2 (app 0.10.0): every attribute entry that is a Select option also carries
# `option_sort_order`, the place staff gave the option. Nothing was removed or renamed.
# 1.3 (app 0.13.0): `identity.pack_code`, which spelt the pack unit and quantity in letters, is
# gone. `identity.single_unit` says whether the offer is one stock unit of the item. A pack's
# `identity.store_sku` is a plain code of its own and says nothing about what is in the pack;
# the quantity is under `offer.quantity` and the pack's name under `identity.pack_unit`.
# 1.4 (lane 5, 28 Nov 2026, not released): `product.google_product_category` is the product's
# Google category once a person has confirmed it, `{"id": 632, "path": "Hardware", "path_fr":
# "Quincaillerie"}`, and null while there is none or it is only proposed. Nothing was removed or
# renamed, so a reader of 1.0 to 1.3 payloads keeps working; an older payload simply has no
# `google_product_category` and is read as having none (`contract.google_product_category`).
# 1.5 (17 Dec 2026, not released): delivery handling (decision 6 of the integration plan of 4 Dec
# 2026). `logistics.handling` gives the family's `logistics_profile` and the `fragile`,
# `contains_battery` and `flammable` flags ticked on the family or on the pack;
# `logistics.offer` carries the pack's own `contains_battery` and `flammable`, and
# `logistics.sku` its `measurement_source`. `content.search_keyword` is the text's search keyword
# (Frank's answers of 5 Dec 2026, section 2). Nothing was removed or renamed, so a reader of 1.0 to
# 1.4 payloads keeps working; an older payload has no `handling` and is read as handling unknown.
CONTRACT_VERSION = "1.5"
