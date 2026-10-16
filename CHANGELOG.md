# Changelog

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
