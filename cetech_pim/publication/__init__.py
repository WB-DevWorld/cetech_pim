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
CONTRACT_VERSION = "1.2"
