# Changelog

## 0.3.0 — 2026-10-16

Internal taxonomy, localized product content, and two Phase 3 follow-ups.

- A one-shot patch queues a catalogue health rebuild for the sellable-offer rule. Ordinary migrate still does not resave products.
- Offer quantity respects `UOM.must_be_whole_number` on the stock unit.
- PIM Category is a nested catalogue tree. PIM Application is a separate use vocabulary. Neither writes an ERPNext Item Group.
- PIM Localized Content stores one locale of copy per product. en-GH is the required locale. Optional translations do not change completeness.
- Content completeness covers primary category, localized title, short description, and long description. SEO gaps are warnings.

Not in this release: WooCommerce, WPML, listings, sales surfaces, media, search aliases, and external taxonomy maps.

## 0.2.0 — 2026-10-16

Sellable offers, and a migrate path that does not resave the catalogue.

- `bench migrate` ensures roles, permissions, indexes, and built-in rules. It does not recalculate every product.
- Catalogue rebuilds page by `name > last_name`. `enqueue_catalogue_health_refresh` is the explicit request a future patch uses.
- PIM Sellable Offer expresses a package of one PIM SKU. It reads ERPNext stock UOM and UOM Conversion Detail and does not write them.
- A non-blocking warning notes an active SKU with no enabled offer. Base catalogue readiness does not require an offer.

Not in this release: WooCommerce, listings, sales surfaces, variants, automatic Item creation, and pricing rules.

## 0.1.0 — 2026-10-16

Completeness, quality, and base catalogue readiness.

- A missing required family attribute no longer rejects a Product Model save. It is incomplete.
- Server-side completeness scoring for Identity and Technical requirements.
- PIM Quality Rule and PIM Quality Issue, with a fixed evaluator registry and idempotent issue sync.
- Base publication readiness from completeness plus open blocking findings. This is not channel readiness.
- Cached health fields on PIM Product Model, refreshed for one product on save and for a family in the background.
- `bench execute` entry points: `cetech_pim.services.health.refresh_product`, `refresh_family`, and `refresh_all`.

Not in this release: media, localized content, SEO, sales-surface, WooCommerce, B2B, or Google Merchant readiness. No external publishing.

## 0.0.1 — 2026-10-16

Phase 1 catalogue foundation.

- Frappe application `cetech_pim` depending on ERPNext only.
- PIM Attribute Group, Attribute, Attribute Option, Product Family, Family Attribute, Product Model, typed Product Attribute Value, and PIM SKU.
- Server-side validation, PIM Viewer / Editor / Manager roles, and catalogue indexes.
- Automated tests, including a regression test that ordinary PIM saves do not post stock or accounting entries.

Not in this release: WooCommerce, sellable offers, migration, POS, variant generation, and production deployment.
