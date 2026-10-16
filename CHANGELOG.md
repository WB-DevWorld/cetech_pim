# Changelog

## 0.5.0 — 2026-10-16

External systems, instances, sales surfaces, audiences, listings, and instance-scoped mappings.

- A media role whose maximum is exactly 1 now has a nullable unique `single_slot_key`. The patch backfills it and stops if a product already has two enabled placements. It does not rebuild catalogue health.
- PIM External System is a platform family. PIM External Instance is one Development, Staging, or Production deployment. A base URL, when set, is http or https and cannot contain credentials. Saving an instance does not open a connection.
- PIM Audience is who a listing is for. Install seeds retail, b2b, dealer, contractor, corporate, and internal POS. Those rows can be disabled or deleted while unused.
- PIM Sales Surface belongs to one instance. An enabled surface needs at least one audience. B2C and B2B are two surfaces on one instance, not two instances.
- PIM Listing is one sellable offer on one surface in one locale. Audiences are rows on that listing. Derived product, SKU, and item fields are overwritten from the offer. The listing stores no price and no stock.
- Listing readiness is separate from product completeness. An optional locale becomes required only for a listing that targets it. A surface can require an ERP UOM mapping without PIM creating that conversion.
- Listing findings use the existing quality-issue table. A product does not become incomplete because it has no listing.
- PIM External Entity Mapping stores an opaque external id inside one instance. The same text may exist on another instance. It may not identify two internal records on one instance.

Not in this release: WooCommerce REST, webhooks, WPML, B2BKing, publication, category sync, media upload, price sync, stock sync, orders, customers, POS integration, Google Merchant, Meta, Jumia, Amazon, migration, and deployment. `training.cetechbpa.com` and `cetechbpa.com/gh` are not connected.

## 0.4.0 — 2026-10-16

Product media, SKU and offer logistics, and concurrency-safe slugs.

- A non-blank localized slug is unique per locale in the database. Blank slugs stay SQL NULL, so many products can omit one. Latin accents transliterate to ASCII.
- PIM Media Asset references a Frappe File or an http(s) URL. PIM Product Media places that asset on a product in a PIM Media Role. Frappe File remains the binary, and its privacy is not changed.
- Global and family media requirements feed a Media completeness dimension. V1 requires one primary image. A missing manual or SDS can be required by the family without blocking save.
- PIM SKU Logistics stores physical dimensions and a read-only copy of Item weight. PIM Offer Logistics stores carton size and gross packaged weight. Neither writes the Item.
- A new patch queues one catalogue health rebuild for the media rules. Ordinary migrate still does not rebuild the catalogue.

Not in this release: sales surfaces, listings, WooCommerce, WPML, external media ids, and dynamic shipping.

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
