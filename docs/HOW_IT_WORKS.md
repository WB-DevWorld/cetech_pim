# How the PIM works, part by part

Moved from the README, with its wording kept, on 24 December 2026, where it had grown to 13,000 words. It was written release by release from October to December: "pilot/0.9" or "(0.13)" beside a heading says when that part came in. What came later is in [DECISIONS.md](DECISIONS.md) (D31 and up) and the [changelog](../CHANGELOG.md).

Lists that a machine can keep are kept by one: [record types](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/reference/DATA_MODEL.md), [public functions](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/reference/INTERFACES.md), [hooks and jobs](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/reference/HOOKS_AND_JOBS.md) and [switches](https://github.com/WB-DevWorld/CETECH-ERPNext/blob/main/docs/reference/SWITCHES.md). If this page disagrees with those, they are right.

## Architecture boundary

ERPNext remains the system of record for operational and commercial data:

- Item and Item Code
- Stock, Stock Ledger, warehouses, and quantities
- Valuation
- Buying and selling
- Item Price, price lists, and pricing rules
- Accounting, taxes, and GL Entries
- Serial numbers, batches, and the operational stock UOM

CETECH PIM owns product-information concepts:

- Product families and the attributes that describe them
- Product models and manufacturer model identity
- Technical attributes, specifications, and typed values
- Internal categories, applications, and localized product copy
- Reusable media assets, media roles, and product placements
- SKU physical dimensions and offer package dimensions
- The enrichment link from a product model to an existing ERPNext Item

PIM SKU stores `erp_item` as the authoritative relationship. `item_code`, `item_name`, and `stock_uom` are fetched from that Item and are read-only. On `pilot/0.9` each PIM SKU also carries its own permanent code, `sku_code`; see Identity below. Saving a PIM document reads the Item so the PIM row can show the current identity. It does not save the Item, post a Stock Ledger Entry, or post a GL Entry.

From 0.16 (D14, moved by Frank on 18 November 2026) there is one exception, off until PIM Settings switches it on: `services/items.py` makes the ERPNext Item for a new PIM SKU saved without one. Item code = the SKU's PIM code; name, item group, stock unit, stock item and brand only; no price, cost, stock or ledger record. `tests/test_safety_boundary.py` allows exactly that and nothing else. The store app takes a product in as new with `cetech_pim.services.items.create_sku_with_item` (see the changelog).

From D77 (26 December 2026) the same module may also add one row to the table of units of an Item the PIM made, for a pack saved in the PIM, behind a second switch that is off as well; see Selling units below. The boundary test was widened for exactly that row.

Brand is the ERPNext Brand master. This app does not create a second brand list.

## Apps screen

Candidate 0.8.1 adds one launcher entry for the existing Product Information Management workspace. The apps-screen route and `app_home` are `/desk/product-information-management`. The workspace document is not replaced.

A System User sees the entry only when that workspace is visible to them. Guest, Website Users, and users who have blocked the PIM module do not get a route. The entry shipped in 0.8.1.

## What installing makes

Installation creates the roles PIM Viewer, PIM Editor, PIM Reviewer, and PIM Manager, read-only Custom DocPerm rows on Brand, UOM, Language, and File, a pick-only row on Item (see Permissions), and the catalogue indexes described below. Adding those Custom DocPerm rows copies ERPNext's existing Item, Brand, and UOM permissions first, then adds read access for the PIM roles. It does not grant stock, accounting, or payroll rights.

## Main DocTypes

```text
PIM Attribute Group
        │
        ▼
PIM Attribute
        │
        └── PIM Attribute Option
        │
        ▼
PIM Family Attribute
        │
        ▼
PIM Product Family
        │
        ▼
PIM Product Model
        │
        ├── PIM Product Attribute Value
        │
        ▼
PIM SKU
        │
        ▼
ERPNext Item
```

| DocType | Role |
| --- | --- |
| PIM Attribute Group | Stable group such as `electrical` or `dimensions`. Other apps read it with `cetech_pim.api.specification_groups`; it is not in the sealed copy (D50) |
| PIM Attribute | Reusable typed attribute. Codes are lowercase identifiers (`voltage`, `flow_rate`) |
| PIM Attribute Option | One option row for a Select or Multi Select attribute. Options are not a comma-separated string |
| PIM Product Family | Schema for a family such as water pumps or safety boots |
| PIM Family Attribute | Child row: which attribute is on the family, whether it is required for completeness, and display flags |
| PIM Quality Rule | Enabled check. `evaluator_key` selects registered application code and is not executable text |
| PIM Quality Issue | One open or resolved finding for a product or listing, a rule, and a finding key |
| PIM Product Model | Manufacturer/commercial product above stock SKUs. Brand links to ERPNext Brand |
| PIM Product Attribute Value | Child row with a typed column for the attribute's data type. It also keeps who or what said the value and when (D68, `services/value_source.py`): marked when a value is new or changed, empty for a value from before, never in the sealed copy |
| PIM SKU | Enrichment link from a product model to one ERPNext Item |
| PIM Sellable Offer | Package or unit of that SKU. Not a price, variant, or second stock identity |
| PIM Category | Nested internal catalogue taxonomy. Not an Item Group or a product family |
| PIM Product Category | Additional category placement. The primary category is a field on the product |
| PIM Product Goes With | One product a customer may also need with this one, picked by a person. Not in the sealed copy; other apps read it with `cetech_pim.api.goes_with` (D51) |
| PIM Private Paper | Proof that a product may be sold, such as a supplier's invoice. Never in the sealed copy, never sent to the AI provider (D53). It names the company it belongs to (D77) |
| PIM AI Prompt | One prompt of the prompt library: a title, what it is used for, and what the AI is asked. Added after the PIM's own rules, never in their place (D72) |
| PIM Application | Controlled vocabulary of product use, such as drainage or agriculture |
| PIM Product Application | One application assigned to a product |
| PIM Localized Content | One locale of customer-facing copy for one product |
| PIM Content Benefit | One plain-text benefit row on that content |
| PIM Settings | Primary locale, required locales, and global required media roles |
| PIM Required Locale | One language that participates in Content completeness |
| PIM Media Role | Stable role such as `primary_image` or `manual`, with the asset kinds it allows |
| PIM Media Asset | Reusable image, document, or video. The binary is a Frappe File, or the source is an external URL |
| PIM Product Media | Standalone placement of one asset on one product in one role |
| PIM Product Media Unit | A way of selling, such as Carton of 72, that a picture shows (D77). Rows of the placement |
| PIM Required Media Role | Global media requirement: role and minimum count |
| PIM Family Media Requirement | Extra media requirement for one product family |
| PIM SKU Logistics | Physical dimensions of one stock identity, plus a read-only ERP weight |
| PIM Offer Logistics | Package dimensions and gross weight of one sellable offer |
| PIM External System | Platform family, such as WooCommerce. Not an environment and not a URL |
| PIM External Instance | One deployment of a system. Staging and production are different records |
| PIM Audience | Who a listing is for, such as retail or b2b. Not a locale and not a surface |
| PIM Sales Surface | Where an offer is intended to be presented. It belongs to one instance |
| PIM Surface Audience | One audience allowed on a surface |
| PIM Listing | One sellable offer on one surface in one locale, for one or more audiences |
| PIM Listing Audience | One audience assigned to a listing |
| PIM External Entity Mapping | Instance-scoped link from a PIM record to an opaque external id |

Attribute types: Text, Long Text, Integer, Decimal, Boolean, Date, Select, Multi Select, Measurement, Link, URL.

Only the column for the declared type may hold a value. Integer, Decimal, and Boolean keep `0` as a real value. Measurement stores a number plus an ERPNext UOM. Link stores the DocType configured on the attribute and a record in that DocType. Multi Select is one child row per selected option, not a delimited string.

A choice is accepted by its label, its code or its record's name: on the simple page and in the versions table (`attributes.choice_named`), in a sheet, and from the AI, which may also give several choices with a semicolon between them. In the ready-made kinds every list with the choice Other shares one box for the exact word, `further_details` (D69). A site where a detail is still Text while the newest list has choices for it keeps the Text: `product_kinds._plan` uses it as it is, and both the preview and the comparison name it. The type of a detail that products hold is never changed.

Typed text becomes a number in one place, `services/number_reader.py` (D63): "1,5" is 1.5, "1,250.00" and "1.250,00" are 1250, "1,250" is refused with both readings, and so are `nan`, `inf` and anything with letters. A number below zero needs a unit of the UOM Category Temperature or **Can Be Below Zero** on the attribute. The simple page, the sheets, the boxes for size and weight, versions, Items from ERPNext and values the AI read all use it. The page's own reader (`readNumber` in `pim_home.js`) is held to the same table, `tests/number_ways.json`. The pricing module, which imports nothing of the PIM, takes plain figures only. Frappe's own forms read numbers by themselves.

The simple page sends with each box it saves what the box held when it was drawn (`seen`). If somebody else has changed it since, `services/clashes.py` finds who and when in the record's versions, the box is left as it is, and the answer's `clashes` carry both values for the person to choose. A person's own changes never count.

`variant_dimension` is stored on the family attribute for a later sprint. Saving it does not create ERPNext item variants.

### The files of the simple page

`pim/page/pim_home/pim_home.js` opens a page and passes each press and change on. The rest is beside it, one file for each job: the lists, starting a product, the product, its versions, its codes and the till (D73), its pictures, its words, checking it, saving, what staff add to the AI's work (`pim_home_ai`, D72), pictures refined by AI (`pim_home_refine`, D78), the page in steps (`pim_home_path`, `pim_home_shop` and `pim_home_publish`, D81), and what they share. `pim_home_<job>.js` holds what a job shows, `pim_home_<job>_acts.js` what its buttons do. Frappe puts them into the one script when it reads the page (`{% include %}`), so there is no build step, the browser still makes one request, and every file shares the same names: `tests/js/test_pim_home_files.js` fails when a name is used twice or a file is not put in. The JS tests read the page the same way (`tests/js/support/pim_home_page.js`).

### Indexes

Frappe's field flag `search_index` creates a single column. Catalogue filters need the attribute together with the value, so Phase 1 adds these composite indexes when the app is installed or migrated:

| Index | Table | Columns | Why |
| --- | --- | --- | --- |
| `pim_pav_parent_attribute` | PIM Product Attribute Value | `parent`, `attribute` | Load one product model's value and reject duplicate single-value attributes |
| `pim_pav_attribute_option` | PIM Product Attribute Value | `attribute`, `value_option` | Faceted Select / Multi Select filters |
| `pim_pav_attribute_integer` | PIM Product Attribute Value | `attribute`, `value_integer` | Integer filters |
| `pim_pav_attribute_decimal` | PIM Product Attribute Value | `attribute`, `value_decimal` | Decimal filters |
| `pim_pav_attribute_boolean` | PIM Product Attribute Value | `attribute`, `value_boolean` | Boolean filters |
| `pim_pav_attribute_measurement` | PIM Product Attribute Value | `attribute`, `measurement_value` | Measurement filters |
| `pim_sku_item_enabled` | PIM SKU | `erp_item`, `enabled` | Lookup of the active PIM SKU for an ERPNext Item. On `pilot/0.9` the rule itself is the unique column `active_item_key` |
| `sku_code` (unique) | PIM SKU | `sku_code` | One permanent PIM code per SKU (`pilot/0.9`) |
| `pim_sku_model_enabled` | PIM SKU | `product_model`, `enabled` | Whether a product has an active ERP link |
| `pim_option_attr_code` | PIM Attribute Option | `attribute`, `option_code` | Unique option codes within an attribute |
| `pim_qr_scope_enabled` | PIM Quality Rule | `scope`, `enabled` | Load the enabled rules for a document type |
| `pim_qi_entity_status` | PIM Quality Issue | `entity_doctype`, `entity_name`, `status` | Open issues for one product |
| `pim_qi_rule_status` | PIM Quality Issue | `quality_rule`, `status` | Issues to resolve or reopen when a rule changes |
| `pim_qi_status_blocking` | PIM Quality Issue | `status`, `blocks_readiness` | Open blockers |
| `pim_qi_severity_status` | PIM Quality Issue | `severity`, `status` | Filter open issues by severity |
| `pim_qi_identity` (unique) | PIM Quality Issue | `entity_doctype`, `entity_name`, `quality_rule`, `finding_key` | One row per stable finding |
| `pim_offer_sku_enabled` | PIM Sellable Offer | `sku`, `enabled` | Enabled packages for one SKU |
| `pim_offer_sku_uom_enabled` | PIM Sellable Offer | `sku`, `erp_uom`, `enabled` | One active operational UOM mapping per SKU |
| `pim_content_model_locale` (unique) | PIM Localized Content | `product_model`, `locale` | One content record per product and language |
| `pim_content_locale_slug` | PIM Localized Content | `locale`, `slug` | Look up a slug inside one locale. Not unique, because a blank slug is allowed |
| `pim_product_category_parent` (unique) | PIM Product Category | `parent`, `category` | One additional placement of a category on a product |
| `pim_product_application_parent` (unique) | PIM Product Application | `parent`, `application` | One assignment of an application on a product |
| `pim_media_model_enabled` | PIM Product Media | `product_model`, `enabled` | Enabled placements for one product |
| `pim_media_model_role_enabled` | PIM Product Media | `product_model`, `media_role`, `enabled` | Enabled placements of one role |
| `pim_media_placement` (unique) | PIM Product Media | `product_model`, `media_asset`, `media_role` | One exact placement |
| `pim_family_media_role` (unique) | PIM Family Media Requirement | `parent`, `media_role` | One requirement per role on a family |
| `pim_settings_media_role` (unique) | PIM Required Media Role | `parent`, `media_role` | One global requirement per role |
| `slug_key` (unique, nullable) | PIM Localized Content | `slug_key` | One non-blank slug per locale. NULL blanks do not collide |
| `sku` (unique) | PIM SKU Logistics | `sku` | One logistics record per SKU |
| `sellable_offer` (unique) | PIM Offer Logistics | `sellable_offer` | One logistics record per offer |
| `single_slot_key` (unique, nullable) | PIM Product Media | `single_slot_key` | One enabled placement when the role maximum is exactly 1. NULL otherwise, so alternates do not collide |
| `pim_instance_system_enabled` | PIM External Instance | `external_system`, `enabled` | Instances of one system |
| `pim_instance_environment_enabled` | PIM External Instance | `environment`, `enabled` | Staging or production instances |
| `pim_surface_instance_enabled` | PIM Sales Surface | `external_instance`, `enabled` | Surfaces on one instance |
| `pim_listing_identity` (unique) | PIM Listing | `sellable_offer`, `sales_surface`, `locale` | One listing per offer, surface, and locale |
| `listing_key` (unique) | PIM Listing | `listing_key` | Same identity, stored so a concurrent insert cannot pass a count check |
| `pim_listing_surface_enabled` | PIM Listing | `sales_surface`, `enabled` | Listings on one surface |
| `pim_listing_model_enabled` | PIM Listing | `product_model`, `enabled` | Listings of one product |
| `pim_map_instance_internal` | PIM External Entity Mapping | `external_instance`, `internal_doctype`, `internal_name` | Mappings for one PIM record on one instance |
| `pim_map_instance_remote` | PIM External Entity Mapping | `external_instance`, `external_entity_type`, `external_id` | Remote ids on one instance |
| `internal_mapping_key` (unique) | PIM External Entity Mapping | `internal_mapping_key` | One external id per instance, internal record, type, and locale |
| `remote_mapping_key` (unique) | PIM External Entity Mapping | `remote_mapping_key` | One internal record per remote identity |
| `pim_surface_audience` (unique) | PIM Surface Audience | `parent`, `audience` | One audience row per surface |
| `pim_listing_audience` (unique) | PIM Listing Audience | `parent`, `audience` | One audience row per listing |

`offer_code` is the document name and is unique, so it already has the primary lookup index. From 0.13 it is given by the PIM when left empty (`PIM-OFFER-00001` and up) and is not on the form.

`completeness_state` and `base_publication_readiness` on PIM Product Model use Frappe single-column search indexes so product lists can filter cached health without recalculating the catalogue. `status`, `severity`, and `blocks_readiness` on PIM Quality Issue are indexed the same way for Desk filters. The composites above cover the multi-column paths.

Frappe already indexes `parent` on child tables. Text, long text, date, and URL columns are not indexed in this phase because they are not the primary filter path. The attribute-leading composites cover that path without a second single-column index on `attribute`.

Product attribute values are a child table of PIM Product Model. Frappe child tables cannot contain their own child tables, so Multi Select uses additional rows in this same table. `parent` is the product model, which is why the first index starts with `parent` rather than a separate `product_model` column.

## Incomplete versus invalid

Invalid data is rejected. A decimal attribute cannot store arbitrary text, a select value must be a real enabled option, an attribute must belong to the family, and a second enabled SKU cannot point at the same ERPNext Item.

Incomplete data is saved. `PIM Family Attribute.required` means the attribute counts toward Technical completeness, quality, and base readiness. It does not mean the Product Model cannot exist until that value is known. Integer `0`, Decimal `0`, and Boolean `False` are populated values. A required attribute is missing only when the product has no row for it. Multi Select is satisfied by at least one selected option.

## Completeness

`cetech_pim.services.completeness` scores a product on the server. Providers register requirements:

- **Identity** — Product Model Code, Product Name, and Product Family. These are already mandatory, so a saved product scores 100 here. Brand and manufacturer model are not identity requirements.
- **Technical** — one requirement for each family attribute with `required` set.
- **Content** — Primary Category, plus Localized Title, Short Description, and Long Description for each required locale. V1 requires `en-GH` only.
- **Media** — one requirement for each enabled global or family media role. The same role uses the higher minimum. A requirement is satisfied when that many enabled placements have an enabled role, an enabled asset, a compatible kind, and a usable source.

Sales surfaces are omitted. Logistics is stored and validated, and it is not a completeness dimension. SEO title and meta description are warnings, not score requirements. An optional translation is not a requirement.

Each requirement has a weight. The default weight is 1. A later provider can return a different weight without changing the formula:

```text
completed weight / applicable weight × 100
```

Scores are rounded half up to two decimal places. A dimension with no applicable requirements scores 100. The overall score uses the same formula across every requirement, not an average of dimension scores.

Worked example: Identity has three satisfied requirements. The family requires Voltage, Horsepower, Maximum Flow, and Maximum Head, and only Voltage is filled.

```text
Identity    3/3 = 100%
Technical   1/4 = 25%
Content     0/4 = 0%     primary category and en-GH title, short, and long are empty
Media       0/1 = 0%     the V1 primary image is missing
Overall     4/12 = 33.33%
Missing     Horsepower, Maximum Flow, Maximum Head, the four Content requirements, and Primary Image
```

A product with those four technical values filled, a primary category, complete en-GH title, short description, and long description, and one enabled primary image scores 12/12. A French record is ignored unless PIM Settings lists `fr` as required.

A power-tool family that also requires a manual, when the product has only the primary image, scores Media 1/2 = 50%. The product saves. Base readiness is Not Ready until the manual placement exists.

The cached fields on PIM Product Model (`completeness_score`, `completeness_state`, `open_quality_issue_count`, `blocking_quality_issue_count`, `base_publication_readiness`, `last_quality_evaluation`) are read-only. A save overwrites them. Product lists can filter those fields without walking every attribute value.

## Quality

`cetech_pim.services.quality` loads enabled PIM Quality Rules and calls a function from the evaluator registry. The rule stores `evaluator_key`. It does not store Python, and the engine does not evaluate user text.

Built-in rules, restored on migrate if deleted:

| Rule | Severity | Blocks base readiness |
| --- | --- | --- |
| `required_family_attribute_missing` | Error | Yes, one issue per missing attribute |
| `family_without_attributes` (pilot/0.9) | Warning | No. Raised when the product's family lists no attributes, so staff are not told that nothing is unanswered |
| `missing_manufacturer_model` | Warning | No |
| `missing_active_sku` | Warning | No |
| `missing_active_sellable_offer` | Warning | No |
| `missing_primary_category` | Error | Yes |
| `missing_localized_title` | Error | Yes, one issue per required locale |
| `missing_short_description` | Error | Yes, one issue per required locale |
| `missing_long_description` | Error | Yes, one issue per required locale |
| `missing_seo_title` | Warning | No. Raised only when that locale already has a content record |
| `missing_meta_description` | Warning | No. Raised only when that locale already has a content record |
| `disabled_category_assigned` | Warning | No |
| `disabled_application_assigned` | Warning | No |
| `missing_required_media` | Error | Yes, one issue per missing role, key `media:{role_code}` |
| `disabled_media_asset_assigned` | Warning | No |
| `disabled_media_role_assigned` | Warning | No |

A finding's identity is the product, the rule, and a finding key (the attribute code, `manufacturer_model`, or `active_sku`). Running the engine again updates that PIM Quality Issue. `first_seen` stays, `last_seen` moves, and a resolved row is reopened if the same defect returns. A finding that disappears is marked Resolved with `resolved_on`. Rows are not deleted. A disabled rule produces no findings, and the next evaluation of the affected products resolves its open issues.

Structural errors such as a bad decimal never become quality issues, because that row cannot be saved.

## Base publication readiness

A product is **Ready** only when completeness is satisfied and it has no open finding with `blocks_readiness` set. A warning does not block unless that checkbox is set on the rule.

```text
bench --site <site> execute cetech_pim.services.readiness.evaluate_base_readiness --kwargs "{'product_model': 'example_water_pump'}"
```

`assert_base_publication_ready` raises when that check fails. A future publisher should call it before sending data anywhere. This phase does not call WooCommerce or any other external system.

## Rerunning catalogue health

A Product Model save recalculates that product. Creating or deleting a PIM SKU updates that product's health without changing the product's modified time, so an open product form can still be saved. Changing which family attributes are required enqueues a refresh of that family's products. Changing a quality rule's evaluator, severity, blocker flag, or enabled state enqueues a catalogue refresh. Tests run those refreshes immediately. Outside tests the Desk request only enqueues the job.

Rebuilds are also available directly:

```bash
bench --site <site> execute cetech_pim.services.health.refresh_product --kwargs "{'product_model': 'example_water_pump'}"
bench --site <site> execute cetech_pim.services.health.refresh_family --kwargs "{'family': 'water_pumps'}"
bench --site <site> execute cetech_pim.services.health.refresh_all
```

Each rebuild walks products in name order, in pages of 100, using `name > last_processed_name`. Pass `after_name` to `refresh_all` or `refresh_family` to resume after the last completed name. Health writes PIM summary fields and PIM Quality Issue rows only.

`bench migrate` does not run that rebuild. It only ensures roles, read permissions, indexes, the primary language, PIM Settings, media roles, and the built-in quality rules. A release that changes completeness or quality semantics adds its own patch which calls `cetech_pim.services.health.enqueue_catalogue_health_refresh`. That queues the rebuild. It does not save every product inside the migrate command. The 0.2.0 patch covers the sellable-offer rule. The 0.4.0 patch covers media completeness. The 0.6.0 patch fills blank editorial defaults. The 0.7.0 patch sets a blank External Instance outbound mode to Disabled. None of those patches calls `refresh_all`. The 0.6.0 and 0.7.0 patches do not refresh products or listings. The 0.8.0 release adds the WooCommerce publication profile and does not add a patch, so migrate does not set a topology and does not refresh products or listings. On `pilot/0.9`, one patch seeds the `family_without_attributes` rule and queues a rebuild, and one fills the listing flag `product_approval_current` with a single update; neither calls `refresh_all`.

`cetech_pim.patches.v0_2.enqueue_offer_health_refresh` is the one-shot request for the sellable-offer rule introduced in 0.2.0. Frappe runs it once. Later migrates do not.

## Sellable offers

```text
PIM Product Model
        │
        ▼
PIM SKU
        │
        ├── ERPNext Item  (stock identity, stock UOM, conversions, barcodes)
        │
        ▼
PIM Sellable Offer
```

One SKU can have many offers. An offer answers how that stock identity is presented as a package. It is not a second item, not an item variant, and not a discount.

| Business situation | Correct model |
| --- | --- |
| Same Item, fixed operational conversion, such as 1 Box = 50 Pieces | ERPNext UOM Conversion Detail on that Item |
| Genuinely distinct stock SKU that fits ERPNext's variant model | ERPNext Item Variant. `variant_dimension` on a family attribute is still metadata only |
| Separate purchasing, stock, valuation, barcode, serial, or accounting identity | Separate ERPNext Item |
| Presentation or package of the same SKU, including a package that has no ERP UOM row yet | PIM Sellable Offer |
| Buy X and receive a discount | ERPNext Pricing Rule or other commercial logic, not an offer |

ERPNext v16 stores this on Item:

- `stock_uom` is the default unit of measure.
- `uoms` is the child table UOM Conversion Detail. `conversion_factor` is how many stock units equal one of that UOM. The stock UOM row is factor 1. Example from ERPNext's own help: 1 Box = 12 Nos is factor 12.
- `barcodes` is the child table Item Barcode (`barcode`, `barcode_type`, `uom`).

PIM reads those rows. Ordinary offer create, edit, enable, and disable do not write Item, UOM Conversion Detail, Item Barcode, stock, price, or the general ledger. The one exception is D77's switch, off by default: with it on, saving a named pack of a whole number adds the UOM Conversion Detail row of that pack to an Item the PIM made (Selling units below). The offer itself is not changed by it: `erp_uom` stays empty and `offer_mapping` stays `PIM Package`, so no sealed copy changes.

`quantity` is a decimal count of the stock UOM. `0.5` yard is valid when Yard has `must_be_whole_number` clear. Piece with that flag set cannot be offered as `0.5`, because ERPNext treats the stock unit as indivisible. PIM reads the flag and does not change the UOM master. When `erp_uom` is set, that quantity must equal the Item's conversion factor for that UOM. A mismatch is rejected. When `erp_uom` is empty, `offer_mapping` is `PIM Package`: the package is catalogue metadata and does not pretend ERPNext can sell that unit operationally. `base_uom` and `item_code` are overwritten from the Item.

Two enabled offers cannot claim the same ERP UOM on the same SKU. Disabled offers do not collide. Up to 0.10 enabled offers could be the same pack of the same item under different labels; a store plan refused them together. From 0.11 the second such offer is refused when it is created, enabled or changed into that pack, and the message names the first; see Packs below. From 0.13 two offers are the same pack when they hold the same quantity under the same pack unit (`sku_codes.pack_key`), and one stock unit is the same thing whatever it is called.

`minimum_quantity` and `multiple_of` are optional counts of the offer itself. Zero means unset. They are not price breaks.

B2C, B2B, and POS availability are not flags on the offer. A later PIM Listing and Sales Surface will decide where an offer is sold.

Examples:

- Masking tape `MASK-2`, stock UOM Piece. `MASK-2-EACH` is quantity 1 and can reference the Piece conversion. `MASK-2-ROLL-5` is quantity 5 with no ERP UOM, so it stays a PIM package. It does not create a second Item.
- Fastener `SCREW-X`. Offers for 1, 10, and 50 pieces can share that SKU. If the box is purchased, barcoded, stocked, and valued on its own, that box is another ERPNext Item and another PIM SKU, not only an offer.
- Cloth stocked in yards can be offered as `0.5` yard. A Half Yard ERP UOM is accepted only when the Item already says 1 Half Yard = 0.5 Yard.

## Taxonomy and localized content

Four classifications stay separate:

| Question | Record |
| --- | --- |
| Which attributes does this kind of product carry? | PIM Product Family |
| What kind of product is this in the CETECH catalogue? | PIM Category |
| What is it used for? | PIM Application |
| Where does ERPNext keep stock? | ERPNext Item Group |

A family such as water pumps defines voltage and flow. A category path such as Water Pumps → Surface Pumps is the browsing taxonomy. Agriculture and Drainage are applications, not extra parents in that tree. Item Group is untouched. There is no WooCommerce category id on PIM Category.

PIM Category is a Frappe tree (`is_tree`, Nested Set, parent field `parent_pim_category`). `category_code` is the document name. `category_name` is the label. A parent must be a group. Multiple roots are allowed. Nested Set rejects a cycle. Disabling a category leaves current product links in place, rejects a new assignment, and opens a non-blocking warning.

A product has one optional `primary_category` and zero or more additional categories. The same category cannot appear twice. Missing a primary category saves as incomplete.

PIM Application is a flat controlled vocabulary. Products link many applications through a child table. Customer-facing explanation of those uses is `applications_text` on the localized content, not a replacement for the structured rows.

Localized content is one row per product and Frappe Language. The V1 required locale is `en-GH`, stored on PIM Settings together with the required-locale table. `product_name` remains the canonical internal name. `title` is the customer-facing localized title. A future sales surface can be added beside locale; this phase does not store one.

Slug normalization transliterates Latin accents with Unicode NFKD and then keeps `a-z`, digits, and hyphens. `Pompe Électrique` becomes `pompe-electrique`, `Crème Blanche` becomes `creme-blanche`, and `Surface Pump 2"` becomes `surface-pump-2`. Characters that do not decompose into ASCII are removed. Unicode slugs are not stored, so a later public URL does not depend on percent-encoding. Saving a document again does not rebuild a slug from the title.

`slug_key` is `locale|slug` when a slug is set. Frappe v16 writes a blank unique Data value as SQL NULL, and MariaDB allows many NULLs in a unique index, so several products can omit a slug. The unique index is the concurrency backstop. Application code still raises a validation error for the ordinary duplicate. The same slug may exist in another language. SEO title and meta description are stored in full. PIM does not truncate them and does not enforce a search-engine length limit; the product's page counts them and says when Google may cut them (60 and 160 characters).

**Formatted descriptions (D59).** `services/description_html.py` tidies a description when somebody changes it. The long one keeps `h2` to `h4`, `p`, `br`, `strong`, `em`, `u`, `sub`, `sup`, lists, `blockquote`, links to http, https, mailto and tel, tables with `thead` and `th scope="col"`, a picture already there at an https address, and `text-align` center or right. The short one keeps `p`, `br`, `strong` and `em`, in the hidden field `short_description_html`, and only when it has bold or italic; `short_description` always holds its plain words, and whoever writes only those (a sheet, the AI, a script) takes the old formatting away. The editor is Frappe's own (`public/js/pim_text_editor.js`). The limits count the characters a customer reads and come from PIM Settings.

## Words for a shop, a place and a language (D37, D74)

One product has one main text for each language (PIM Localized Content). A **PIM Local Text** holds what is different for a shop (a sales surface), a place (PIM Place: a country, a region or a city) or both, in one language. `services/local_text.py` holds the rules and `services/places.py` the places.

- **What a customer reads.** Each box falls back by itself and never into another language: the place in this shop, the place in every shop, the wider place in this shop, the wider place, everywhere in this shop, the main text. A country nobody wrote for shows the main text.
- **Its own check.** Draft, Being checked, Sent back, Approved. A PIM Manager who did not send it approves it. The product's approval is not touched, and the shops keep the approved copy until new words are approved. A text that only puts a town's name into another text, and a list of more than three areas, are refused when it is sent.
- **The shop first (D74).** The picker on the words page asks for the shop, then lists the country, the places in it and the languages; a country by itself is "the whole country". A PIM Manager can fill in **Country This Shop Sells In** and **Its Language** on the sales surface: the picker then starts with those and keeps the rest behind **Another country or language**. A shop with both boxes empty is offered every row, as before. Words for every shop are the second choice on the list. The two boxes decide nothing about where goods are sold, delivered or taxed.
- **A copy for another market (D74).** `local_text.copy` makes a new draft for another shop, place or language with the same boxes filled, from a local text or from the main text. Nothing ties the two together afterwards. Where the other one has words already, nothing is written and those are opened. The copy keeps what it was copied from (`copied_from`, set by the copy alone) only to say what is still the same. A copy into another language is not sent for checking while its short description, full description or search description still reads as the source's; a title can be a name and is not compared. In the same language the note is advice.
- **Search phrases (D74).** The box `search_words` is part of the check (`CHECKED`): changing it asks for a new check, and the approved copy keeps it. `local_text.phrases` makes the list a shop gets: one for each line or comma, each once, the first 30, none longer than 80 characters. Phrases are a text's own and are not filled from a wider text. Fewer than ten, a phrase that is only a place's name, and one that is only the product's own name are advised against and stop nothing. Words approved before the phrases were checked keep their approval and give no phrases until somebody changes them and they are checked again.
- **Advice on shared words (D74).** Only while **Advise When Shops Share the Same Words** is ticked in PIM Settings. A product listed in two or more shops names each shop that has no words of its own for it, My Work counts those products for whoever writes words, and sending words for every shop asks once. Nothing is refused. A till and a catalogue for staff are not counted as shops with words.
- **What a store app takes** (`cetech_pim.api.approved_local_texts(product, sales_surface=None, country=None)`): one row for each approved text of a place in use, with `place`, `place_name`, `kind`, `inside`, `country`, `only_here`, `locale`, `text` (the boxes that differ), `approved_on` and `search_words` (the list). Rows of another shop are never given. With `country` (a Country's name or its two-letter code) the words for places of every other country are left out, and all of them when the country is not known; rows without a place are the shop's own and stay. Without it nothing is left out.

## Media

PIM Media Asset is the reusable file identity. PIM Product Media is the standalone placement of that asset on one product in one PIM Media Role. The placement is not a child table, so it can be queried, indexed, and later mapped without copying files onto the product.

Frappe v16 File is the binary store. Inspected fields include `file_name`, `file_url`, `is_private`, `file_size`, `content_hash`, `file_type`, and `attached_to_doctype` / `attached_to_name`. The asset links `file` and copies those values into read-only fields on save. It does not save the File, so `File.is_private` does not change. A normal delete of a linked File is rejected by Frappe's link check. If the link is cleared anyway, that asset no longer satisfies a media requirement. An external URL must be http or https. PIM does not fetch it and does not call a video host. There is no WordPress or WooCommerce media id.

Asset kind is Image, Document, or Video. The role decides which kinds fit. Primary Image allows only Image and has a maximum of one enabled placement. Flyer allows an image or a document. A product with no primary image still saves. A second enabled primary image is rejected. When a role maximum is exactly 1, an enabled placement stores `product|role` in `single_slot_key`. MariaDB's unique index rejects a second one even if two transactions pass the application count. Other placements store NULL. A maximum above 1, including unlimited, is still enforced in application code only. Changing a role maximum to 1 is rejected while a product already has two enabled placements; those placements are not deleted. Disabling the current primary image makes the product media-incomplete. Disabling an asset or role leaves existing placements and rejects a new assignment.

Global requirements live on PIM Settings. Install and the 0.4.0 patch each offer Primary Image with minimum 1 once. A manager can remove that row; later migrates do not put it back. Family requirements add roles such as Manual or SDS. The same role uses the higher minimum rather than two requirements. A disabled role is not counted, so it cannot permanently block the catalogue. Future publication must decide which private files are eligible to leave the site. This phase does not publish them.

`PIM Media Asset.made_with_ai` (Made with AI, read only) is ticked by the PIM alone, on a picture its AI refined (D78). `media.validate_media_asset` keeps it while the asset keeps that file, unticks it when another file is put in its place, and ignores a tick from anybody else. `media.product_pictures` gives it for each picture.

### Adding a picture in one step (pilot/0.9)

Up to 0.8.2 a picture took three records made by hand: attach the file somewhere, create a Media Asset and pick the file by its record id, then create a Product Media placement. On `pilot/0.9` a saved product has a Pictures menu with Add main picture and Add another picture (Add more pictures since 20 Nov 2026: several files at once, placed one after the other). The upload attaches the file to the product, and `cetech_pim.services.media.add_product_picture` creates the Media Asset and the placement in one transaction under the caller's permissions. It accepts only a JPG, PNG, WebP, or GIF file attached to that same product, uses the roles `primary_image` and `alternate_image`, and names the asset from the product code (`drill_main`, `drill_picture`, `drill_picture_2`; a code the PIM gave is written in small letters, `pim_pm_00002_main`). Since 20 Nov 2026 a picture of another kind (packaging, in use, a drawing with measurements, technical, swatch: every enabled media role that takes a picture and nothing else, `media.picture_kinds`) goes on the same way through Pictures > Add pictures of another kind, and a video goes on by its web address through Documents and videos > Add a video (`media.add_product_video`: an External URL asset, nothing uploaded or fetched, the same address used again on another product). The Media Asset and Product Media forms are unchanged; nothing staff do every day needs them any more.

## Loading setup data for a pilot (0.9.0)

Staff enter products. The records a product needs before that are loaded once from files, by someone with System Manager rights:

- ERPNext: units ERPNext does not ship, item groups, brands, Items.
- PIM: attribute groups, attributes, options, families, categories. These five DocTypes have `allow_import` on; no other PIM DocType has.

`dev/pilot/build_import_files.py <products.json> <proposal.json> <folder>` writes one CSV for each, numbered in loading order, with field names as column names. `dev/pilot/load_import_files.sh <site> <folder>` loads them with `bench data-import` as "Insert or Update". The same files can be loaded by hand in Desk > Data Import. The files hold no price, cost or stock, and no PIM product. `dev/pilot/README.md` has the details. The guide for staff is `docs/PILOT_STAFF_GUIDE.md`.

## Entering many items at once (0.10)

`cetech_pim.services.bulk_items` backs two entries in the Items menu of a saved product.

- `create_items(product_model, rows, offer_label)` creates one PIM SKU for each line and, with a label, a one-unit PIM Sellable Offer for each. Each document is inserted on its own inside a savepoint, with the caller's permissions and every validation of the single forms. A line that fails is rolled back to its savepoint, so it leaves no record and takes no code from the SKU counter, and is returned with the message. At most 60 lines a call.
- `read_item_table(product_model)` tells the table which columns to draw: the family's variant dimensions, their data types, and the allowed units of a measurement. Text, Integer, Decimal, Boolean, Select and Measurement are entered in the table. Other types are reported as `in_table: false` and stay on the SKU form.
- `create_listings(product_model, sales_surface, locale, audiences)` inserts a PIM Listing for every enabled offer of the product's enabled SKUs that has none for that surface and locale. Without audiences it uses the surface's own. Listings start in Draft.
- The one-unit offer's code is the product code and the item's PIM code, for example `bronze_wood_screw_4x70-ct-000007`.
- The table is not stricter than the SKU form: an item saved with a required variant value still empty is accepted, and the product reports it as incomplete.

## Importing products from a sheet (0.11)

The Product Model list has a menu entry, Import products from a sheet, for anyone who may create products, SKUs and offers. One sheet holds the products of one family. `cetech_pim.services.product_import.import_template` gives the column headings for a family: the product's name and classification, the family's specifications, ERPNext Item, the family's variant dimensions, and offer name, quantity and pack unit. One line is one way of selling one item. `check_sheet` runs the whole import inside a savepoint and rolls it back, so its report is what an import would do and no PIM code is used up. `import_sheet` saves each product whose lines are all in order, as a draft under the caller's own permissions, and rolls back each product with a problem as a whole. A sheet is a CSV or `.xlsx` file uploaded by the caller, at most 2000 lines; the sheets the PIM hands out are `.xlsx` files with every cell as text (`services/sheet_files.py`). Up to 150 lines one request does the whole sheet. A longer one goes to the background worker's `long` queue (`services/long_sheets.py`, `product_import.run_long_sheet`), which settles each product on its own, and the dialog asks `long_sheet_state` how far it is. Importing the same sheet again adds nothing. A product the PIM already has is left as it is unless `check_sheet` and `import_sheet` are called with `change=1` (the box Also change products that are already in the PIM): `services/product_changes.py` then takes Brand, Manufacturer model, Category, Title, Short description and the product's specifications from the filled cells, saves through the product's own record under the caller's rights, and reports each change with the value before. An empty cell changes nothing. The report of a check carries no PIM code, since a check gives its codes back. The report of a check also has `twins`: the new products of the sheet that look like one the PIM has or like one above them in the sheet (see "The same product twice" below); it changes neither `ok` nor the counts, and an import's report does not have it. It reads no price and writes no Item. From 0.13 the sheet has no Product code column: a product is found by its name, and a new product gets its record code from the PIM. A sheet made earlier that still has the column is read as before.

Pictures (0.11): the product page lists the product's pictures (`media.product_pictures`), and `media.replace_main_picture` and `media.remove_product_picture` change them in one step by disabling the old placement.

## Example products (0.12)

`cetech_pim.services.examples` loads two example products for a PIM Manager and removes them again. `load_examples` creates an attribute group, two attributes with options, a family, a category, and then the two products through the import from a sheet, plus a picture each; it is one transaction. Each created record is written to PIM Example Record. `remove_examples` deletes those records in reverse order, first deleting PIM records that link to an example product, SKU, offer, listing or media asset; a link from a real record to an example family, attribute or category raises and rolls everything back. While the examples load, new SKUs take their code from the series row `CETECH-PIM-SKU-CODE-EXAMPLE` (PIM-990001 and up); the real counter is not read or moved, and `ensure_code_counter` keeps the two ranges apart. The four example Items must already exist in ERPNext: the module hands out a Data Import file for them and never creates or deletes an Item.

## Building the suite image (0.10)

`dev/image/Dockerfile` puts one version of this app into an existing suite image named by digest and replaces nothing else. `.github/workflows/suite-image.yml` runs it on GitHub when started by hand with a base image and a tag of this repository: it checks that the tag and the version agree, builds, compares every other app's files with the base, and publishes `pim-<version>-on-<digest>`. It runs only in the `WB-DevWorld` repository, and the package `cetech-frappe-suite-pim` must give that repository the Write role. It does not deploy.

## Identity (pilot/0.9)

Each PIM SKU has a permanent code issued by the PIM, `PIM-` plus six digits (`cetech_pim.services.sku_codes`), the same prefix for every company and product (D32). Codes given before 20 Dec 2026 begin with `CT-`; they stay valid, and a number is never given under both prefixes. The ERPNext Item is still created in ERPNext and linked on the SKU. The PIM does not create or rename Items, and the Item code is still what ERPNext uses for stock and price.

- `PIM SKU.sku_code` is read-only, unique, and not copied. It is set once, at the first save, after every other check has passed. A submitted value is ignored and a changed value is put back.
- The number is `current + 1` of the `tabSeries` row `CETECH-PIM-SKU-CODE`, read with `SELECT ... FOR UPDATE`. The row is created by install and migrate (`ensure_code_counter`), which never lowers it. Nothing reverts it when a SKU is deleted, so a code is not issued twice. Frappe's own name for the document (`PIM-SKU-00001`) is a different thing and can be reused by Frappe after a delete.
- A save that fails rolls its number back with everything else. A number that is already on a SKU is stepped over. After `PIM-999999` allocation stops with a message.
- Concurrency: the counter row stays locked until the save commits. MariaDB 11.8 runs with `innodb_snapshot_isolation` on, so a save that waited may be refused with error 1020, which Frappe turns into HTTP 508 and the "try again" message. The same already holds for Frappe's naming series on that database. `tests/test_sku_codes.py` saves from several connections at once and checks that every SKU ends with a different code.
- `store_sku_for(sku_code, offer)` is the one place that decides what a shop is given as SKU. The snapshot stores its answer under `identity.store_sku`; the WooCommerce transform only reads it and falls back to `erp_reference.item_code` for a snapshot that has no `identity`. The single stock unit answers with the SKU's code; a pack adds its unit and quantity. See Packs below.
- Patch `v0_9.backfill_sku_codes` gives codes to existing SKUs in order of creation and does not change `modified`.

### Company SKUs (D73)

An item (a PIM SKU) keeps one ERPNext Item, one Item code and one PIM code for every company (D21, ADR-0014 in CETECH-ERPNext). Beside it, each company that sells the item has a second code of its own, its company SKU, kept as a `PIM Company SKU` (`services/company_skus.py`).

- **The code** comes from the counter above (`sku_codes.allocate_company_code`), with the same prefix and the next number. `_CODE_COLUMNS` names every column that holds such a code, so no item, pack or company ever shares one, also after the counter was set back. It says nothing, not even whose it is.
- **The record:** `sku`, `company`, `code` and `enabled`. The code is given in `validate`, last, so a refused save takes no number. A typed code is not looked at, a changed one is put back, and the item and the company cannot be changed. The unique index `pim_company_sku_pair` on (`sku`, `company`) holds that a company has one code for an item. It is not deleted: Enabled is unticked instead (a System Manager and Remove example products are not held back).
- **Who:** whoever may add items to a product, for the business that owns the goods (the Item's own owner where the site keeps one, else the product's Owning Business, else PIM Settings', D31); a PIM Manager or System Manager for any other company. `company_skus.company_sku(sku, company, make=False)` reads the code and, with `make`, has it given under the signed-in person's rights.
- **For other apps:** `cetech_pim.api.company_skus(item_code=None, sku=None)` gives `{company: code}` of the codes in use, and `cetech_pim.api.company_sku_owner(code)` the item's PIM code, its Item code, the company and whether the code is still in use. Nothing is in the sealed copy, so nothing has to be sealed again, and what a shop is given as SKU is unchanged (`store_sku_for`).
- **Packs** (`services/company_packs.py`, from 31 Dec 2026). A box of 50 has a code for each company that sells the item in it, kept as a `PIM Company Pack SKU` (pack, item, company, code, enabled; unique index `pim_company_pack_sku_pair`). Nobody asks for one: it is given when a company gets its code for the item (`PIM Company SKU` `on_update`), when a pack is added to an item that companies sell (`PIM Sellable Offer` `on_update`), and, for what was there before, by `company_sku(..., make=True)` and by **Finish general details**. Without the item's own company SKU, or with that switched off, a pack's code is not answered. A pack that may be deleted takes its codes with it. It is a record of its own so that whoever reads PIM Company SKU still reads one code for one company and one item. `api.company_skus(pack=<the pack's code or name>)` reads them. `api.company_sku_owner(code, packs=True)` finds one, with `pack` and `quantity`; without `packs` it answers None for it, because a store app that does not know packs would book a box of 50 as one piece.

## Packs (pilot/0.9, plain codes from 0.13)

One Item is often sold several ways: by the piece, by the box, by the carton. Each is a PIM Sellable Offer on the same PIM SKU, and each has its own Store SKU.

- No code says what is in a pack. Up to 0.12 a pack's Store SKU spelt the pack after the item's code (`CT-000123-BX50`). From 0.13 one stock unit carries the SKU's code, `CT-000123`, and any other quantity is a pack with a code of its own from the same counter, `CT-000124`. What a code stands for is read from the offer.
- `services.offers._apply_store_sku` writes `PIM Sellable Offer.store_sku` on every save. A pack is given its code by `sku_codes.allocate_pack_code` the first time the offer is saved as a pack and keeps it while it stays a pack. An offer changed to quantity 1 takes the SKU's code; changed back, it gets a new code, never an old one. A pack of an example item takes its code from the example range.
- `pack_unit` is a Select of words (`PACK_UNITS`: Box, Carton, Pack and so on). It names the pack for staff and is no part of any code.
- `store_sku_locked` is set by `services.offers.fix_store_sku` when a listing of the offer reaches Approved. From then on the offer's SKU and quantity cannot change; the label, the pack unit, the limits and Enabled can. The flag and the Store SKU cannot be sent from the form.
- One enabled offer for each pack of an item: `sku_codes.pack_key` (quantity and pack unit, or the ERP UOM when no pack unit is chosen) decides whether two offers are the same pack.
- The snapshot carries `identity.store_sku` (the stored value), `identity.pack_unit` and `identity.single_unit`. `identity.pack_code` is gone (publication contract 1.3).
- The WooCommerce transform adds one selector, `Pack size`, when the participating snapshots are not all the same pack. Its options are the offer display labels in order of quantity. It is not a family attribute and needs no variant dimension.
- Patch `v0_9.backfill_offer_store_sku` gives one-unit offers the SKU's code and fixes those with an approved listing. Patch `v0_13.plain_pack_codes` gives every pack made before a plain code, oldest first, and copies it onto the pack's listings.

## Selling units (D77)

The owner's description of the retail workflow (December 2026) asks which units a product is sold in, how they relate, which pictures show each of them, and which are for retail and which for wholesale. A unit a product is sold in is a PIM Sellable Offer, as above, and its relation to one piece is its quantity. D77 adds what was missing around it.

- **The pack a picture shows.** `services/unit_pictures.py`, table `shown_units` (PIM Product Media Unit) on PIM Product Media. A mark is the pack's key (`key_of`: `sku_codes.pack_key` as text, such as `1`, `12 box`, `72 carton`) with the offer's name beside it for staff. It is on the pack and not on each offer, so every version sold that way has the picture, also one added later. A picture without a mark stands for every way the product is sold. `validate_units` takes a new mark only for a way the product is sold now, and only on a picture; a mark whose pack is no longer sold stays until somebody takes it off.
- **The product's page.** `simple.product` gives `picture_units` (the ways the product is sold, where there are two or more) and `units` on each picture; `unit_pictures.mark` saves the ticks with the person's own rights, while the product is open for work.
- **The sealed copy.** `offer.pictures` are the codes of the pictures marked with the listing's own pack, in that shop's order, without those that show only another version (`variant.pictures_of_others`, D43); `offer.pictures_of_others` are those marked only with another pack. Both are there only where a picture of the product is marked, so a sealed copy made before stays current. A mark is a change to check (`review.placement_is_material`).
- **For other apps.** `cetech_pim.api.selling_unit_pictures()` gives `{offer code: [PIM Media Asset]}` for the shared pictures, in the shared order. An offer without a picture of its own is not in it.
- **Advice.** `unit_pictures.advice`: a pack with an enabled listing on a sales surface that is not a till or a staff catalogue, and no enabled picture marked with it, is one line in the page's `worth` list (D65). It is not a quality rule and changes no readiness.
- **Sold To.** `PIM Sellable Offer.sold_to`: Everyone (the default, and what an offer from before reads), Shop customers, Trade customers. `offers.sold_to` gives None for everyone. The sealed copy holds `offer.sold_to` only where it is not everyone, and a change is then material (`review.offer_presentation_is_material`). Nothing acts on it: a listing's audiences still say whom a sales surface shows it to, and no store app reads `sold_to` yet.
- **A photo of the pallet.** `check_in.SLOTS` has `pallet` beside `carton`. Both are evidence; the pictures for customers are the photos of the product, or of the pack where it was never taken out.
- **A private paper's company.** `PIM Private Paper.company`, a Link to Company. `private_papers._give_company` fills it for a new paper from `items.owner_for` (the product's Owning Business, else PIM Settings', D31), whatever came with the paper: Frappe fills a box called Company with the site's own company by itself. Frappe's User Permissions on Company then decide who finds the paper; `permissions.py` has no part in it. A paper with no company is found as before, unless the site has Apply Strict User Permissions ticked.
- **The units of the stock item.** PIM Settings has **The PIM Also Writes the Units of Its Items** (`write_item_units`, off, shown while The PIM Makes ERPNext Items is ticked). ERPNext can order, receive and sell by the carton only where the Item's table of units (`uoms`, UOM Conversion Detail) has a row for Carton. With both boxes ticked, `PIMSellableOffer.on_update` calls `items.write_unit`, which adds that row: `uom` = the ERPNext UOM with the name of the pack unit, `conversion_factor` = the offer's quantity. It is the only place that writes it, and `tests/test_safety_boundary.py` holds it to `items.UNIT_ROW_FIELDS`.
  - **When.** The offer is enabled, has a pack unit, names no ERP UOM of its own and holds a whole number of two or more; its SKU's Item was made by the PIM (`item_made_by_pim` and a PIM code, D39: an Item from ERPNext is never written); the person may have the PIM make Items (`may_make_items`). Otherwise nothing is written and nothing is said at the save.
  - **Never.** A row that is there is not changed or removed, whatever its number, and disabling or deleting the offer leaves it. A UOM is not made or switched on. The stock unit gets no second row. Nothing else of the Item is set: no `purchase_uom` or `sales_uom`, no price, stock or ledger record.
  - **How.** The row is inserted by itself (`db_insert`) under a lock on the Item's row, and the Item is not saved again, so no rule of ERPNext or another app runs for it and none of the Item's own follow-ups does (prices, reindexing). What ERPNext asks of such a row is asked first: the unit exists and is enabled, is not the stock unit, has no row yet, and the number is above zero. The Item's `modified` moves, so an Item form open on a screen has to be loaded again, and an Info comment on the Item says which pack the row came from.
  - **What the page says.** `items.for_page` (in `simple.product` as `item_units`, absent while the switch is off) lists each pack ERPNext does not hold as the PIM does: not told yet, no such unit, the unit is switched off, another number, or the pack word is the Item's own stock unit. `simple.tell_item_units` writes the ones not told yet for somebody who may, for packs saved before the switch or by somebody who may not.
  - **Two numbers for one word.** `items.refuse_second_number`, from `offers.validate_offer`: while the switch is on, a second enabled pack of the same Item with the same pack unit and another quantity is refused when it is made or changed, with words that say to choose another pack word. Pairs from before can still be saved for another reason; the page then says which number ERPNext holds.

## Record codes (0.13)

Staff type no code. A product is `PIM-PM-00001` and up, an offer `PIM-OFFER-00001` and up, both given in `before_naming` when the field is empty (`services.products.assign_product_code`, `services.offers.assign_offer_code`) and both hidden on the form. A code that is sent, as older sheets, scripts and tests do, is kept. Neither number is given again after a delete. A product is found by its name and an offer by its label and Store SKU.

### Lasting ids (D54)

A product, a version (PIM SKU) and a pack (PIM Sellable Offer) each also have `lasting_id`, a UUID version 7 that no counter makes, so a restored backup cannot give it out twice. It is given on insert, kept on rename, never copied and never changed on save (`services/lasting_ids.py`). It is hidden on the forms and not in the sealed copy; the store app reads it with `cetech_pim.api.lasting_ids`. A record that was deleted and is restored from Frappe's Deleted Documents gets a new one.

## Variants (pilot/0.9)

A family marks some attributes as variant dimensions, for example Volume and Colour for paint. Up to 0.8.2 those values could only be typed once on the product, `PIM SKU.variant_label` was free text that nothing read, and a variable WooCommerce plan used one selector named after the first dimension with the offer labels as its options.

On `pilot/0.9`:

- `PIM SKU.variant_values` holds one typed row for each variant dimension of the product's family (`cetech_pim.services.variants`). `variant_label` is written from the rows in the family's order. `variant_key` is a SHA-256 of the product and the canonical values while the SKU is enabled and has values, otherwise NULL, and is unique.
- A required variant dimension is a completeness requirement of every enabled SKU. With no enabled SKU it is unanswered. A value on the product does not answer it.
- The snapshot payload carries `variant.label` and `variant.values`, and each attribute entry carries `unit_symbol` and `option_label`. The contract version is `1.1`.
- The WooCommerce plan makes every dimension that differs between the participating listings a selector. A dimension all items share is a specification. When no dimension differs, the plan falls back to the earlier behaviour: one selector named after the first dimension, with the offer labels as options. The adapter contract is `1.1`.
- Inside the PIM (the SKU's variant label, a listing's title) a unit reads as ERPNext's `symbol` for the UOM when it is set and as the UOM name otherwise. The text shown is exactly what ERPNext holds: its symbol for Litre is a lowercase `l`.
- From 0.13 a choice or a specification on a store plan writes the unit out in full, the UOM name: `4 Litre`. Customers choose from that text, and not everyone knows the short forms. Adapter contract `1.3`.

## Logistics

ERPNext v16 Item owns `weight_per_unit` and `weight_uom`. It has no length, width, height, or package-dimension fields. UOM has a `category` link to UOM Category, and the standard data includes Length and Weight. A UOM whose category is blank is not accepted as a dimension or a weight, because the framework does not otherwise classify units.

| Fact | Owner |
| --- | --- |
| Stock UOM, Item weight per unit, Item weight UOM | ERPNext Item. PIM SKU Logistics shows the weight read-only and does not save the Item |
| Length, width, and height of one stock identity | PIM SKU Logistics. Any positive axis is stored. Frappe persists an empty Float as 0, and validation treats 0 as unset. A negative number is rejected. A Length UOM is required if any axis is set. A fastener may have a length without a width |
| Carton length, width, height, and gross weight of one sellable package | PIM Offer Logistics. Dimensions are all blank or all set with a Length UOM. Gross weight, when set, is greater than zero and uses a Weight UOM |
| Fragile, lithium battery, flammable | PIM Product Family and PIM Offer Logistics, each answered Yes, No or not at all (D55). A Yes on the family holds for every pack. Each answer has a hidden box beside it, ticked while the answer is Yes: the sealed copy reads the boxes. Other apps read True, False or None with `cetech_pim.api.handling_answers` |
| Special handling, fulfillment class | PIM Offer Logistics. These are manual labels: Standard, Courier, Freight, or Pickup Only |
| Shipping fees, zones, carrier rates, and delivery ETAs | Future commerce or delivery engine |

Offer gross weight is an explicit packaged weight. PIM does not multiply Item weight by offer quantity. Logistics does not change completeness. There is no quality warning for a product that simply has no package measurements yet.

Search aliases such as "angle grinder" are not a DocType yet.

## External systems, surfaces, and listings

These records are separate. Collapsing them would mix a platform, an environment, a shopfront, a customer type, a language, and a remote id.

| Concept | Means | Does not mean |
| --- | --- | --- |
| External System | A platform family, such as WooCommerce or Google Merchant | A URL, a password, or a shop |
| External Instance | One deployment of that system. `environment` is Development, Staging, or Production | A connection. Production is a label only |
| Sales Surface | Where an offer is intended to be presented | An audience or a locale |
| Audience | Who the listing is for | A language or a shop |
| Listing | One sellable offer, one surface, one locale, and its audiences | A product model, a price, or a stock quantity |
| External Entity Mapping | An opaque external id inside one instance | A field on the product, SKU, offer, category, media asset, or listing |

`training.cetechbpa.com` and `cetechbpa.com/gh` will be two External Instance records when those environments are modelled. The same numeric product id can exist in both because each id lives in its own instance. This release does not connect to either site, resolve DNS, or call WooCommerce.

An enabled surface needs at least one allowed audience. A disabled surface may be unfinished. Disabling a system, instance, surface, offer, SKU, or audience leaves the listing in place and marks it Not Ready. A new listing cannot use a disabled offer or a disabled surface, and a new enabled surface cannot use a disabled instance.

One WooCommerce instance can carry two surfaces, for example Production B2C (audience retail) and Production B2B (audience b2b). The instance is not duplicated just because the audiences differ. One listing can carry more than one audience when the surface allows them. Audience is not part of the listing's identity. Offer, surface, and locale are.

Listing readiness is Ready only when the product's base catalogue readiness is Ready, the offer, SKU, surface, instance, and system are enabled, the listing locale has a title, short description, and long description, at least one audience is assigned and still allowed, and a surface that requires an ERP UOM mapping is not pointed at a PIM-only package. A missing external id does not block that first readiness check. Private Frappe files are not made public. Channel publication must later decide how those files are exported.

Optional French does not change product completeness. A listing that explicitly targets `fr-FR` is Not Ready until that locale has title, short description, and long description.

A PIM Package remains valid catalogue data. It is Not Ready on a surface with `requires_erp_uom_mapping` set, such as Retail POS. PIM does not create the ERPNext UOM conversion to make it ready.

Listings do not store price or stock. External ids are not columns on the catalogue documents. Mapping locale may be blank; the stored identity uses `-` for that blank so two unlocalized mappings cannot share one remote object. A different locale can share the same external id text.

Install seeds audiences `retail`, `b2b`, `dealer`, `contractor`, `corporate`, and `internal_pos`. They can be disabled, and they can be deleted while nothing references them. A disabled audience cannot be newly assigned.

Listing quality uses the same PIM Quality Issue table as product quality, with scope `PIM Listing`. The listing rules are base catalogue, locale content, audience, disabled dependency, and ERP UOM mapping. Finding keys stay stable, so a correction resolves the same issue and the defect reopens it. Readiness uses the same defects even if a rule row is later disabled, so hiding the issue cannot mark the listing Ready. A product does not become incomplete because it has no listing.

`refresh_listing`, `refresh_product_listings`, `refresh_offer_listings`, `refresh_surface_listings`, `refresh_instance_listings`, `refresh_system_listings`, `refresh_audience_listings`, and `refresh_all_listings` recalculate listing readiness. Broad refreshes are queued outside tests. Migrate does not run them. The 0.5.0 patch only backfills media single-slot keys. The 0.6.0 patch only fills blank editorial state, revision, and approval-current values.

## Readiness, editorial state, and approval freshness

These are three different facts:

| Fact | Question it answers | Who sets it |
| --- | --- | --- |
| Completeness and readiness | Is the required catalogue or listing data present? | The server, on save and on health refresh |
| Editorial state | Where is this record in the human review? | A Frappe Workflow action |
| Approval freshness | Does the approval still cover this revision, and is readiness still Ready? | The server, from the revision and the current readiness |

Approved is not Published. Ready is not Approved. Complete is not Approved.

A manager cannot approve missing data into existence. If base catalogue readiness or listing readiness is Not Ready, Submit for Review, Mark Reviewed, and Approve are rejected. There is no waiver, override, or force-publish action.

`approval_current` is true only when the editorial state is Approved, the approved revision equals the editorial revision, and the authoritative readiness is Ready. It is read-only. A client value is discarded.

### Roles

| Role | Enrichment | Review | Final approval | External configuration |
| --- | --- | --- | --- | --- |
| PIM Viewer | Read | Read | No | Read |
| PIM Editor | Create and edit | No | No | Read |
| PIM Reviewer | Read, and the workflow save on a product or listing | Mark Reviewed, Request Changes | No | Read |
| PIM Manager | Create, edit, delete | Request Changes, Reopen | Approve | Create, edit, delete |
| System Manager | Administrative | Every workflow action | Every workflow action | Full |

PIM Reviewer does not receive Stock, Accounts, or HR roles, and cannot write Item, price, or stock documents. Reviewer write is limited to PIM Product Model and PIM Listing so the workflow can save. Server-side checks still reject enrichment edits unless the user is a PIM Editor, PIM Manager, System Manager, or Administrator, and the record is Draft or Enrichment.

### Workflows

Product and listing workflows are separate. A listing may be prepared while the product is still in review. Final listing approval requires the product to be Approved and current.

Both use the same states: Draft, Enrichment, Ready for Review, Reviewed, Approved. There is no Published state.

| Action | From | To | Who |
| --- | --- | --- | --- |
| Begin Enrichment | Draft | Enrichment | PIM Editor |
| Submit for Review | Enrichment | Ready for Review | PIM Editor, and only when readiness is Ready |
| Mark Reviewed | Ready for Review | Reviewed | PIM Reviewer, and only when readiness is still Ready |
| Request Changes | Ready for Review | Enrichment | PIM Reviewer |
| Request Changes | Reviewed | Enrichment | PIM Manager |
| Approve | Reviewed | Approved | PIM Manager, when readiness is Ready and the reviewed revision is still current. A listing also needs a current product approval |
| Reopen | Approved | Enrichment | PIM Manager |

System Manager is on each action as well. The workflow does not send email. Whoever made a record may review or approve it, if they hold the role and did not send it for review: who *sent it for review* may not, while Different-person approval is on, as it is from the start (see below).

Frappe's `allow_edit` on a workflow state is a Desk lock for one role: PIM Editor in Draft and Enrichment, PIM Reviewer in Ready for Review, PIM Manager in Reviewed and Approved. It does not freeze Localized Content, Product Media, or a Sellable Offer. Those saves advance the affected revision instead. That freshness check is the control that matters.

### Revisions

`editorial_revision` starts at 1. It advances when material enrichment changes. It does not advance when completeness, quality timestamps, or a health refresh rewrite cached readiness.

For a product, material changes are identity and enrichment fields, technical attributes, family, categories, applications, localized content, SEO, benefits, media placement, and the source or description of a media asset used by that product. A category or application label change advances only the products that use it. A PIM SKU that points at a different ERP Item advances that product. Changing the Item's stock, price, or valuation does not.

For a listing, material changes are the offer, surface, locale, enabled flag, and audiences. Offer display label, quantity, ERP UOM, and enabled flag advance only the listings of that offer. They do not advance the product.

Disabling an External System can make a listing Not Ready without advancing its revision. `approval_current` becomes false while readiness is Not Ready, and becomes true again if the system is re-enabled and the approved revision still matches. That is a runtime fact, not a new human edit.

After approval, a material edit leaves the state at Approved, keeps the old approved revision, advances the editorial revision, and clears `approval_current`. The Product Review Queue calls that Approved but Stale. The way back is Reopen, then Enrichment, Ready for Review, Reviewed, and Approved. There is no one-click refresh of an approval.

Reviewer, review time, and reviewed revision are stored when the record enters Reviewed. Approver, approval time, and approved revision are stored when it enters Approved. Frappe Version history and the workflow comment record the state change. The app does not keep a second audit log.

Revision bumps that happen outside the product or listing save use `SELECT ... FOR UPDATE` and then write the next integer. Approve also requires the reviewed revision to equal the editorial revision, so an edit after review cannot be approved as if it were the reviewed text.

### Internal publication eligibility

`evaluate_publication_eligibility` answers whether one listing is internally eligible. It is eligible only when the product base readiness is Ready, the product approval is current, the listing readiness is Ready, and the listing approval is current. A missing External Entity Mapping does not block that answer. The function does not create a remote product, upload media, or open a connection.

### The menu

The side menu is `pim/sidebar/pim/pim.json`. Somebody who is a PIM Editor and neither Reviewer, Manager nor System Manager gets it without Full Records, Setup and Channels (`services/menu.py`, Frappe's hook `extend_bootinfo`). Only the menu is shorter: every right and address stays.

### Workspace and queues

The Product Information Management workspace is shipped with the app. Migrate installs it for PIM Viewer, PIM Editor, PIM Reviewer, PIM Manager, and System Manager. The top of the workspace is the review and quality counts. Catalogue, classification, and content follow. External configuration and settings are last.

Number Cards count stored fields. They do not recalculate the catalogue. The same filters open the list, which is the operational queue:

| Queue | Where |
| --- | --- |
| Needs Enrichment | Product Review Queue report, queue filter |
| Ready for Review | Number Card and the same report |
| Reviewed, waiting for approval | Product Review Queue report |
| Approved but Stale | Number Card and the same report |
| Open blocking quality issues | Number Card, then PIM Quality Issue |
| Listings Not Ready | Number Card and PIM Listing Readiness |

Script Reports are used because each report has optional filters. They are read-only. They do not show valuation, stock, or accounting columns.

Donut charts group products by completeness, products by editorial state, listings by readiness, and open quality issues by severity.

List indicators on Product Model and Listing show "Approved, then changed" (an approved record changed afterwards), Approved, the editorial state, or Incomplete / Ready from the stored readiness fields.

Up to 0.8.2 those indicators were not actually displayed: the review workflows left Frappe's "Don't Override Status" off, so the Status column and the form header showed the workflow state. On `pilot/0.9` both workflows set it, the Status column and form header use the indicators, and the Editorial State column keeps the workflow state.

On `pilot/0.9` a listing also stores `product_approval_current`, a copy of its product's approval flag. A listing whose own approval is current while the product needs approval again shows Product approval stale in the list, and the form names that as the reason preparation is blocked. The listing's own approval, revision, and `modified` are not changed by this flag.

The reviewer and the approver are separated by role. Since `pilot/0.9` the person who sent the record for review is also barred, by person, from reviewing or approving it; see Different-person approval below.

### Notes under the bell (D65)

`services/review_notices.py`, called by PIM Product Model after each save that moves the review stage, so it is the same from the simple page, the full form and the list:

- Ready for Review tells the PIM Reviewers, and Reviewed the PIM Managers; the System Managers where nobody holds the role. Left out are the person who took the step, the sender while Submitter Cannot Review or Approve is on, and anyone who may not open the product. One press that takes both steps tells only how it ended.
- Approved, and Request Changes with its reason, tell the person who sent it, or the product's owner.
- `daily_summary` (each morning at 7:30) gives each Reviewer and Manager one note with how many products wait for them, only where PIM Settings has One Note Each Morning ticked. It is off to start with.

They are Frappe's own notes (Notification Log), so each person can switch them off in their Notification Settings.

### Different-person approval (pilot/0.9)

- `submitted_by` and `submitted_on` on PIM Product Model and PIM Listing are stamped by `services.review._apply_transition` when the state becomes Ready for Review. They are audit fields: a value sent from a form is replaced by the stored one.
- Moving to Reviewed or Approved is refused when `submitted_by` is the signed-in user and the rule is on. The message says who has to act instead. A record with no `submitted_by` is not blocked.
- A product's text (`PIM Localized Content`) is refused a change, a new record and a deletion while its product is in Ready for Review or Reviewed (`services.content.refuse_text_change_during_review`, called from the record's `validate` and `on_trash`). After approval a change still goes through and bumps the product's revision, which makes the approval out of date. Removing example products is not held back.
- `changes_requested_by`, `changes_requested_on` and `changes_requested_reason` on both record types are stamped the same way when a record goes from Ready for Review or Reviewed back to Enrichment (Request Changes), and cleared when it is sent for review again. The form asks for the reason before the step (`pim_form_guidance.js`, `askChangeReason`, on Frappe's `before_workflow_action`) and hands it to `services.review.note_change_reason`, which keeps it for that person and that record for ten minutes; the step itself reloads the record, so the words cannot travel with it. `read_review_guidance` returns `change_request` for the panel, and for a product `listings_waiting`, the count of its enabled listings in Ready for Review and in Reviewed.
- The rule is `PIM Settings.different_person_approval` (label Submitter Cannot Review or Approve), default on. `review.different_person_required()` reads the stored value and treats a never-saved setting as on; `ensure_review_settings()` stores 1 in that case on install and migrate.
- When PIM Settings is saved with this rule switched on or off, `review.tell_when_the_rule_changes` puts a note under the bell of every System Manager, the person who changed it included: who, when, and what it means. Frappe's version of PIM Settings (Track Changes) keeps the old and the new value.
- `services.workflows` puts a condition on the Mark Reviewed and Approve transitions so Frappe does not offer them to the submitter. The condition is presentation; the save-time check is the rule.
- `read_review_guidance` returns `own_submission` and leaves the two actions out of `actions` for that person.
- The reviewer and the approver may still be the same person when they hold both roles. Only the submitter is barred.
- Workspace counts: Products Waiting for Approval and Listings Waiting for Approval are Number Cards on `editorial_state = Reviewed`. When a card is added to the workspace file, move the file's `modified` date forward, or a site that already has the workspace keeps the old layout (a test checks this).

## Publication contract

Eligibility answers whether a listing may be published later. The publication contract answers what approved catalogue data that listing would carry. It does not send the data.

```text
Product / SKU / Offer
        ↓
Listing
        ↓
Readiness
        ↓
Editorial approval
        ↓
Internal publication eligibility
        ↓
Canonical publication contract 1.0
        ↓
Immutable Publication Snapshot
        ↓
Provider adapter          future
        ↓
Network transport         future
```

The contract version is `1.0` up to 0.8.2 and `1.1` on `pilot/0.9` (see Variants), and `1.4` now (see Contract versions below). The app version is separate. A breaking change to the payload must change the contract version on purpose.

### Contract versions

Each raise added keys and, once, took one away. A snapshot keeps the version it was made under, so a reader can tell what to expect; a snapshot of an older version is out of date (`snapshot_is_current` is false) and that listing is prepared again, but it stays readable. Readers treat a key that is missing as absent.

| Version | App | What changed |
| --- | --- | --- |
| 1.0 | up to 0.8.2 | The envelope as below. |
| 1.1 | 0.9.0 | `variant` (the item's label and typed variant values), `identity` (PIM code, store SKU, pack unit), `unit_symbol` and `option_label` on every attribute entry. |
| 1.2 | 0.10.0 | `option_sort_order` on every Select option. |
| 1.3 | 0.13.0 | `identity.pack_code` removed; `identity.single_unit` added. A pack's store SKU is a plain code. |
| 1.4 | 0.20.0 | `product.google_product_category`, and the names in the listing's language (see below). |
| 1.5 | 0.21.0 | `logistics.handling` (the logistics profile and the flags for fragile, battery and flammable), the pack's own two flags, `logistics.sku.measurement_source`, `content.search_keyword`. Still the version on 31 December 2026. |

`product.google_product_category` is the product's Google category once a person has confirmed it:

```json
"google_product_category": {"id": 1169, "path": "Hardware > Tools > Anvils", "path_fr": "Quincaillerie > Outils > Enclumes"}
```

`id` is Google's number (an integer), `path` and `path_fr` the path as Google writes it in English and in French, from Google's list version 2021-09-21 (PIM Google Category). It is `null` while the product has no Google category or has one that is only proposed: a proposal from the category map or from the AI is not the catalogue's word until a PIM Editor or Manager has confirmed it. It is `null` too for a broader category taken as an exception (D58). One that a product had from before D58 is still carried; `cetech_pim.api.broad_google_categories(ids)` says which numbers have categories below them, and a file for Google leaves those out. A payload made under 1.0 to 1.3 has no such key and is read as having none; `cetech_pim.publication.contract.google_product_category(payload)` reads it from a payload of any version and returns the dict or `None`.

**A new list from Google.** Google's list is version 2021-09-21 and rarely changes. Before a newer one is put into `cetech_pim/data/google_product_taxonomy/`, put its two files into a folder and compare; nothing is written:

```bash
bench --site <site> execute cetech_pim.services.google_categories.compare_google_list --args '["/path/to/folder"]'
```

It names what was added, renamed, moved and withdrawn, the end categories that now have others below them, and the products to look at. Then change the files with `TAXONOMY_VERSION`, `CATEGORY_COUNT` and `PARENT_COUNT` in `services/google_categories.py`; the next migrate loads the list. A withdrawn category stays on the products that have it and is shown to the PIM Manager.

Names in the listing's language (1.4, decision D20). In a payload the names are given in the listing's language where a PIM Name Translation holds one, and in English (the name on the record itself) where none does: `attributes[].attribute_name` and `attributes[].option_label`, the same in `variant.values[]`, and `offer.display_label`. Every attribute entry also has `unit_name`, the unit in the listing's language, beside `unit`, which stays the ERPNext UOM name and is the unit's identity. Codes never change with the language (`attribute_code`, `option_code`, `unit`, `offer_code`). A listing in `fr-FR` uses the names written for `fr-FR`, then those for `fr`. The new top-level part `names` says which language the names are in and which fell back to English:

```json
"names": {
  "language": "fr",
  "fallback_language": "en-GH",
  "fell_back": [
    {"kind": "attribute", "code": "colour", "name": "Colour"},
    {"kind": "option", "code": "red", "attribute_code": "colour", "name": "Red"},
    {"kind": "unit", "code": "Volt", "name": "Volt"},
    {"kind": "offer", "code": "PIM-OFFER-00001", "name": "Each"}
  ]
}
```

For a listing in the catalogue's main language `language` and `fallback_language` are the same and `fell_back` is empty. Before 1.4 the names were always English and a payload has no `names` and no `unit_name`; a reader takes `unit` where `unit_name` is missing. The pack unit words of an offer (`identity.pack_unit`: Box, Carton and so on) are a fixed list in code, not records, and are not translated.

### Two lanes

| PIM catalogue lane | ERPNext operational lane |
| --- | --- |
| Names, descriptions, benefits, SEO, slug | Selling price, price lists, discounts |
| Technical attributes | Stock quantity and warehouse availability |
| PIM categories and applications | Valuation |
| Media metadata | Tax and accounting |
| Packaging presentation and PIM logistics | ERP Item weight |

The catalogue snapshot contains the first column only. A future commerce integration combines that snapshot with an ERP operational payload in a separate service. Price and stock are not in contract 1.0, so an inventory or Item Price change does not change the catalogue hash.

### Canonical payload

`build_publication_contract` loads one Listing and the localized content for that listing's locale. It does not substitute en-GH. The envelope is `contract`, `target`, `listing`, `product`, `offer`, `content`, `taxonomy`, `attributes`, `variant`, `identity`, `media`, `logistics`, `erp_reference`, and `names`.

The target identifies the external system, instance, environment, sales surface, locale, and audiences. Training and production are different instances and surfaces, so they get different payload hashes and different idempotency keys even when the catalogue copy matches. The payload has no base URL and no credentials.

Attributes keep integer, decimal, and boolean types. Zero and false are values. Lists are ordered by family display order, category code, application code, audience code, benefit sort order, or media sort order. Canonical JSON uses UTF-8, sorted object keys, and no incidental whitespace. `payload_hash` is the lowercase SHA-256 of that JSON.

The hash changes when approved catalogue content, the offer presentation, the locale, the audience, or the target changes. It does not change for quality timestamps, workflow comments, the snapshot's generated time, Item Price, stock quantity, or GL activity.

Private Frappe files are described with `is_private` and `export_required`. The file stays private. The payload has no binary, no file URL, and no filesystem path. A future adapter owns the upload.

ERP reference is the item code, stock UOM, offer ERP UOM, and conversion factor. ERP Item weight is operational data and is omitted, so an Item weight edit is not a catalogue change.

### Snapshot, provenance, and idempotency

| Identity | Meaning |
| --- | --- |
| Payload hash | The catalogue bytes, including the target |
| Publication Snapshot | Those bytes captured at one product approved revision and one listing approved revision |
| Idempotency key | Future transport identity for the instance, listing, contract version, and payload hash |
| External Entity Mapping | Remote object id after a future create or link, scoped to one instance |

A snapshot is created only when `evaluate_publication_eligibility` is true at that moment. The server rebuilds the payload. A client cannot supply the hash. The row cannot be edited afterwards. PIM Manager can create one. PIM Editor, Reviewer, and Viewer can read it. System Manager can delete a row and still cannot rewrite it.

Approving seals too (D65, `services/ready_for_shops.py`). On the simple page it happens in the same press, after the last listing is approved; a product or listing approved on its form or from the list is sealed by a background job just after, as the person who approved. The approval stands whatever happens to the sealing: the simple page then says what stood in the way (`shop_copies.why`) and offers the button. PIM Settings, Keep "Make It Ready" as a Separate Step, switches this off. Sealing sends nothing itself, but a store app that sends products by itself takes a sealed copy on its next round, so where one is switched on an approval is enough for the product to reach that shop.

Working out whether a sealed copy is current reads each record once for one answer (`services/read_once.py`): nothing is kept after the answer, so a change is always seen.

The Listing list offers a PIM Manager **Actions > Prepare catalogue snapshots** for the ticked rows (`publication.snapshots.prepare_listing_snapshots`, at most 100 in one call): each listing goes through `prepare_publication_snapshot` on its own, and the answer has one row for each with `ok`, `reused` and the reason where it was left out.

A saved Listing form can show **Prepare catalogue snapshot** under Publication. The button is a local preparation action for a clean, ready, currently approved Listing when the signed-in user is Administrator, PIM Manager, or System Manager. The click checks the current form again. An unsaved edit asks for a save and does not post. It posts only the Listing name. A response opens the snapshot only when Desk is still on that same Listing. The server still decides. Creation requires that preparer role and native PIM Publication Snapshot create permission. Before eligibility, payload assembly, or a preparation log, the server reads the selected Listing, offer, SKU, product, family, target, exact-locale content, consumed categories, applications, emitted attributes, usable media, logistics, and the ERP identity strings already stored on the offer. Each of those records must be readable by the current user. Create permission is not required for that read, so a PIM Viewer can still check currentness. Repeating the action reuses the sealed snapshot when the catalogue bytes and approved revisions are unchanged. The Listing form then opens that snapshot. This does not approve a WooCommerce plan, publish a product, or send anything. The snapshot form still has no preparation button, and its Listing field stays read-only. A direct snapshot insert is sealed by the same checks and does not write a preparation log.

The same listing, contract version, payload, and approved revisions return the existing snapshot. The same bytes approved again, after a non-catalogue change such as lifecycle status, get a new snapshot and the same hash and idempotency key. The older snapshot remains. It is current only while the eligible payload and both approved revisions still match. `publication_changed` compares hashes only, so that reapproval is not a catalogue change.

There is no Publication report. The snapshot list shows the listing, instance, locale, contract version, payload hash, and generated time. Currentness stays a computed service.

### Preflight, dry run, and the sync log

Preflight reports eligibility, the target, whether an external mapping exists (`Unmapped` or `Mapped`), private media that will need an export, the payload hash, and whether an identical current snapshot exists. Missing mapping does not block the snapshot. Private media is a warning, not a failure.

Dry run runs that preflight, requires eligibility, creates or reuses the snapshot, and writes local sync log rows. It does not resolve a host, open a socket, upload media, write an external id, or change File privacy. It does not change editorial revisions or approvals.

`record_external_identity` writes the existing mapping rules after a future worker has succeeded. The same mapping again is a no-op. A different id for the same internal record, or the same remote id for a different internal record, fails. The text `410` may exist on training and on production.

PIM Sync Log is the local ledger: Preflight, Snapshot Prepared, Snapshot Reused, Identity Recorded, Dry Run, and Validation Failed. Statuses are Prepared, Succeeded, Failed, and Skipped. Succeeded means the local event finished. The log has no Published status. Create, Update, Media Export, Reconcile, and Webhook are reserved on the field for a later worker. This version does not write them. One kind is written by another app: the store app writes a Sent to Store row, through `append_store_app_line`, once a store has confirmed a product or a choice it created or changed there. The row names the store, what the store holds and its number there (External Entity Type and External ID), and the listing when the change was about one listing. Its status is always Succeeded, which on this kind means the store confirmed the change. A completed row cannot be edited. Failures store an error code and a short summary, not a remote page or a credential.

### Outbound mode

PIM External Instance has `outbound_mode`: Disabled, Dry Run, or Live. The default is Disabled, including when the environment is Production. Dry Run and Live are labels. No code path transmits, so setting Live does not open a connection. A snapshot can still be prepared while the mode is Disabled or Dry Run. Preparing a payload is not permission to send it.

A future adapter turns the canonical contract into a provider document. Transport stays separate. Adapter code is not chosen from a path stored on a document.

## Starting language of a listing and of product text (0.14.1)

Frappe fills an empty Link to Language on a new form with the language of the person's own screen, and a default on the field itself comes before that. `services.locales.ensure_locale_defaults` keeps a default on `PIM Listing.locale` and `PIM Localized Content.locale` equal to PIM Settings' Primary Locale, as a Property Setter, because the value is a setting of the site. It runs at install, at migrate and when PIM Settings is saved. The server still stores whatever language is sent.

## Store plans live in another app (0.14)

What a store would be given for approved listings is no longer worked out in this app. From 0.14 the WooCommerce plan, its profile and plan snapshot record types, their screens and their tests are in the store app, `cetech_commerce_bridge` (decision D24 in `CLAUDE.md`; that app's `README.md` and `docs/WOOCOMMERCE_PLAN.md` describe them). Sections above that mention the WooCommerce plan or transform (Packs, Variants, Identity) describe behaviour that now lives there.

What stays here is everything a store app needs and nothing about any one store:

- the publication contract and the sealed `PIM Publication Snapshot` (above);
- the read checks for a snapshot, `cetech_pim.publication.access.snapshot_permission_row` and `snapshot_metadata_readable`;
- the adapter registry, `cetech_pim.publication.adapter`. A store app registers its adapter in its own `hooks.py`, `pim_publication_adapters = {"woocommerce": "<dotted path>"}`, and `get_adapter("woocommerce")` returns it. With no store app installed the registry is empty;
- sales surfaces, external systems and instances, and the table of store ids (`PIM External Entity Mapping`).

This app never imports the store app. A site without it has everything up to the approved listing and its prepared snapshot; the plan screens are simply not there.

## What is used (D67)

The report **What Is Used** (in the menu under Setup, for PIM Managers and System Managers) says how often each page, list, form, report and button of the PIM and of the store app was used in the chosen days, by how many people on the busiest day, and on which last day; and for each switch whether it is on now and on how many days it was. What nobody opened is listed with 0, and **Only What Nobody Used** shows that alone. A button nobody pressed is not listed. It is there so that the owner can decide what may go.

- **What is kept** (`PIM Use Count`): one line a day for each thing, with how often and how many people. No names, no logins, no names of records, nothing typed. A button counts only when its words are fixed words of our own pages. The lines go after 400 days (Frappe's Log Settings).
- **People** are counted once a day with a mark in the cache, made from the login and a secret made new each day; it goes after two days and never reaches the database. If the cache is lost, a person can be counted twice that day. People of two days are never added up. A page that one person alone may open shows 1, and who that is can then be guessed: the report cannot prevent that.
- **How** (`services/use_counts.py`, `public/js/pim_use_counts.js`): the browser gathers a minute of use and sends it in one call that no page waits for. A call that fails is forgotten. The switches are noted once a day.
- **Another app** adds itself with two hooks: `pim_counts_use_of` (its own name) and `pim_switches_on` (record types besides its settings pages whose tick boxes are switches).

## Batches for goods that expire (D70)

ERPNext refuses **Has Batch No** once a stock document of the Item is submitted, so the PIM says it while the product is made. It does nothing until **Batches for Goods That Expire** is ticked in PIM Settings.

- **Which goods** (`data/product_kinds/batches.json`): by ready-made kind, following the table in CETECH-ERPNext `docs/plans/BATCHES_AND_EXPIRY.md`. A family counts by the kind it came from, or by its code when that is the code of a kind. Paint, glue and cement need a batch only when **Keeps for, in months** is under 24. `where_printed` means that Has Expiry Date is not asked for, because ERPNext then refuses every batch without a date.
- **What is said** (`services/batches.py`): on the product's page, to whoever may make Items and to PIM Managers, which Items lack it and what can still be done (`for_page`); and in the report **Items Without Batches**, for PIM Managers and System Managers. Whether stock has moved is read from the same documents as ERPNext's own refusal.
- **To whoever adds the product or presses General details are done** (`advice`, given to the page as `general.batches` by `details_done.for_page`, only to somebody who may press): short rows `{"key", "text", "who"}`. First why; then `no_item` (what to tick when the stock item is made) or `tick` (which stock items to tick before the first goods come in, because ERPNext cannot switch batches on afterwards), each with who can do it: the reader where the login has write on Item, otherwise whoever looks after stock; `activate` where ERPNext does not allow batches yet; `moved` once stock has moved without batches (too late there, ask for a new stock item and have the stock moved); and `keeps_for` alone while paint, glue or cement does not say how long it keeps. A missing expiry date is not among them, because it can be ticked at any time. The page shows the rows in **General details**, beside what is still to do, before and after the press, and at its top for somebody who gets no longer note. `general_left`, `still_needed` and `press` do not read them, so the press never waits for them. Both readings of one page share one look at the Items (`read_once.once`).
- **What it does not do:** it changes no Item, ticks no ERPNext setting, and stops no approval, sending or sale. An Item the PIM makes is not ticked either: a person does that (Frank, 25 Dec 2026). ERPNext takes batches only after a person has ticked **Activate Serial / Batch No for Item** in Stock Settings.

## General details are done, and the till (D73)

The shop counter does not need the pictures and the words of the online shops. So the product's page has a press that stands for "the general details are in" (`services/details_done.py`). It has no switch: nothing happens until a person presses, and no product that exists is changed.

- **What it asks for** (`general_left`): the name, the kind, the category where the catalogue's rule demands one, the details the kind marks as needed that are the same for every version, the business that owns the goods, and at least one version with its stock item and unit. The page first asks `still_needed`, which only reads, and lists what is missing with the part it is filled in on.
- **What one press does** (`press`), inside one savepoint, so all of it or none of it: the versions put in on the page are saved by `simple.add_versions`, exactly as their own button saves them, so a PIM code, and an ERPNext Item where PIM Settings lets the PIM make one for this person, come into being as before; each version gets the company SKU of its owner; a Draft takes the workflow's own step Begin Enrichment where the person may take it; and the product keeps `details_done_by` and `details_done_on`. One version that cannot be saved stops the whole press.
- **Who and when** are written by the press only (`keep_details_done` puts back anything typed), are not copied, are not sealed, and are written without a new revision or a new modified date. So an approved product keeps its approval, and pressing again only gives what is missing.
- **Can the till sell it?** (`services/till.py`) is read apart from the product, only after the press. For each version it reads the ERPNext Item (there, not disabled, allowed for sales, has a barcode), the companies with a company SKU in use, their POS Profiles that are not disabled (price list, warehouse, item groups), whether an Item Price above nought counts today on that price list, and whether the Bin of that warehouse holds any. The answer is yes when one till can sell it. Each thing missing comes with who usually does it. No price, cost or quantity leaves the module, and the names of tills, price lists and warehouses are given only to someone who may read POS Profile. It writes nothing: `test_safety_boundary` and `test_till` hold that.

### The same product twice (D73)

`simple.add_product` looks for likely twins before it makes a product (`services/twins.py`): the same barcode on an ERPNext Item or on the pack of a product started from photos, the same brand with the same model number, and the same name once capitals, spacing and punctuation are forgiven (`twins.plain`), in any kind of product. The form "Only its name" knows the name alone; a caller that knows more passes it. When something is found the answer is `{"name": None, "twins": [...]}` and nothing is made; the page shows the twins and sends `different` once the person has said that theirs is a different product. Only products the person may open are shown. Names are compared in Python, because the database cannot forgive spacing by itself. `check_in.make_product` passes `different`, because its page already shows goods that look the same (`check_in.same_goods`) beside its form.

The check of a sheet looks in the same way (`twins.among`, called by `product_import._likely_twins` after the check has taken its own products back). A sheet finds a product again by its name as written, so another spelling would make a second one. Each product the import would make new (in order, and not found by its name) is compared with the products the person may open and with the products above it in the sheet: the same brand with the same model number first, then the same name by `twins.plain`. "None" in the model cell is no model number, and the sheet has no barcode. Every name is read once for the whole sheet. The report's `twins` is `[{"line", "product_name", "looks_like": [...]}]`, a twin being a product (`product`, `code`, `kind`, `label`, `why`) or an earlier line of the sheet (`line`, `label`, `why`), at most five for one line. The dialog lists them under the count with what to do. Nothing is refused: `ok`, the counts, the Import button and the import are as they were.

## A product's page in steps (D81)

The product's page shows one step at a time: Step 1 of 4, Check photos and documents; Step 2 of 4, Set up the product for sale; Step 3 of 4, Prepare a shop and market; Step 4 of 4, Choose and check pictures; then Review and publish, which has no number. The parts are the ones the simple page always had (D36), grouped; they save, check and refuse exactly as before. **PIM Settings > Products > Show the Old Product Page**, unticked, gives the one list back.

- **How far a product is** (`services/product_path.py`): `PIM Product Model.path_step` (Step Reached: a Select of "Step 1" to "Step 4" and "Review and publish", read only, not copied) keeps the furthest step a person went on to. `reached(row)` reads it: a product that is not in Draft or Enrichment is at the review whatever is stored; a stored step before Step 3 counts as Step 3 once `details_done_on` is set; with nothing stored, a product sent for checking once is at the review, one whose general details were pressed is at Step 3, and any other at Step 1. `at_least(product, key)` moves the stored step forward and never back, with `update_modified=False`, so no revision is made and nobody's open page meets a clash. It is called by `go_on` and by `simple.send_for_check` (to the review).
- **It grants nothing.** No rule reads the stored step: not the review's steps, not readiness, not the sealed copy, not a shop. `test_product_path` holds that a product whose step says Review and publish is still refused by the review while something is missing, and that going on changes nothing else on the record and gives no company SKU.
- **`go_on(product, step)`** (POST) is the way on of a step. It asks for write permission and for an editing role (`simple.EDITING_ROLES`: PIM Editor, PIM Manager, System Manager). A PIM Reviewer has write on the record, to take the review's steps, and is refused here as on the page's boxes. On a product that is being checked or is approved it stores nothing and answers the review.
- **What the page is given:** `simple.product` carries `path`: `{"at", "steps": [{"key", "number", "of", "title"}], "paper_kinds"}`, or `None` while the old page is switched on, and the page then draws the one list (`productHtml`). The review's row has `number` 0. `paper_kinds` are the kinds of document the login may add in Step 1, and none where it may not. Each row of My Work and of the product list carries `step` (`product_path.for_row`), `None` on the old page; a row about a shop's words, or one that opens at a part, names the step of that part (`product_path.for_key`). The lists show it as "Step 2 of 4 · Set up the product for sale" with a few words on what the product waits for, and the row's address names the step (`pim_home_list.js`: `rowRoute`, `rowStepWords`, `rowNext`).
- **The page** (`pim_home_path.js`, `pim_home_path_acts.js`): `view.step` is the step on the screen. `stagedHtml` draws the whole way and the row of steps, the card of the step (`pathStageHtml`: "Prepare product · Step n of 4", the title, what it is for, `pathToDo` as a list), the parts of the step (`PATH_PARTS`), and the foot (`pathFootHtml`: the way back, the way on, and one sentence on what the way on does). `pathToDo(view, key)` gives rows `{"text", "done", "part", "maybe", "advice"}`; `pathDone` counts a step done when every row is done or `maybe`, and reads only what the product's own record says. The whole way and the row of steps come from `public/js/pim_journey.js`, loaded on every Desk page (`hooks.app_include_js`), which any app can call as `pimJourney.strip(station)` and `pimJourney.steps(rows, options)`; it writes each state in words and puts `aria-current="step"` on the present one.
- **The address** (`PATH_SLUGS`, `pathRoute`, `pathRead`): `/desk/pim-home/product/<name>/step-1` to `step-4` and `review`; Step 3 adds the sales surface (or `-` for every shop), the locale and the place. An older link that names a part (`/words`, `/pictures`) or nothing opens at the step that holds the part, or at the step reached, and the address is completed in place. The address chooses what is shown and nothing else.
- **Step 3** (`pim_home_shop.js`, `pim_home_shop_acts.js`) is one shop and market at a time. `product_path.destinations(product)` lists the enabled sales surfaces whose customers read words (not `IN_PERSON_KINDS`: a till or a catalogue for staff), in the order of their names: `{"shops": [{"value", "label", "on", "fixed", "not_here", "start", "texts": [{"place", "locale", "label", "stage", "phrases", "own_words", "yours"}]}], "fewest", "may_write"}`. The market is one row of `local_text.choices`, and the text of the destination is `local_text.text`, which now also gives `where` (the place without the shop) and `language`. `shopUsesMain` decides whether the boxes are the product's main words: while nothing is written for this shop alone, its locale is the main one and the main words are not complete, unless the person said otherwise. Choosing a shop that the product is not on and has no words for calls `simple.set_place`, the same press as **Where it is sold**. Nothing in these files refuses anything: the server checks the shop, the market and the words when they are saved.
- **Search phrases** in Step 3 are advice (D74): `shopToDo` adds their row with `advice`, which `pathDone` never counts, and the card says so.
- **Delivery** (`product_path.delivery(product, surface, place=None)`): each function under the hook `pim_product_delivery` is called with `product` and `surface` and answers `{"state", "title", "lines", "holds", "who", "fix", "change_wish"}` or nothing; the first answer is passed on as it is. Where the market being prepared has a country (the country of `place`, or with no place the shop's Sells in Country), the function is also given `country`, the name of that ERPNext Country, so that it answers for that destination; a function that takes no such argument is called with the two it knows. The answer then carries `market`: `{"country", "where", "answered"}`, with `answered` true only when the store app's own key `country` names the country asked about. The card names what the answer is for, and never shows an answer for the shop as a whole, or for another market, as this market's. A place that is not in use is refused before any app is asked. The store app answers it (its `docs/FOR_THE_PIM.md`). No answer, or a function that fails, gives state `unknown` with the title "How this shop delivers is not known here"; a failure is written to the Error Log. A sales surface that does not exist is refused before any app is asked. It needs read permission on the product and changes nothing.
- **What customers asked for** (`services/asked_for.py`, point 17): four hooks that a store app may answer; each may be absent, and one that fails is written to the Error Log and left out.
  - `pim_products_asked_for`: `fn()` gives a list of `{"key", "words", "line", "mark", "go"}` for this login: the customers' words, staff words on who waits, a short mark such as the day it is needed by, and the address of the request or nothing. It is called only for somebody who may add products, on each opening of My Work, so it has to be quick. `key` is the store app's own, and stands in the address `/desk/pim-home/add/asked/<key>`.
  - `pim_product_asked_for`: `fn(product)` gives nothing or `{"line", "why", "state", "go", "label"}`, on each opening and each save of a product. `state` is `needs_item`, `choose`, `goes_on` or `goods_here`. With `needs_item` and no picture, Step 1 leads on to Step 2 (`askedNotHere`), and Step 2 asks for the stock item before the category and the details (`askedFirst`). With `goods_here` and no picture the product opens at Step 1 (`askedForPhotos`).
  - `pim_products_goods_here`: `fn(products)` gives those of these product names whose goods have come, all of them or the first pieces. `simple._product_rows` asks it once for a whole list, about the open products without a main picture; a row whose product has no picture at all then names Step 1 and leads there (`_wait_for_photos`).
  - `pim_product_added_for`: `fn(product, key)` is told which product it is. `simple.add_product(…, asked=key)` calls it after the product is made, and `asked_for.same(product, key)` where the PIM has it already (for whoever may add products or change that one). A `ValidationError` goes to the person and nothing is made; after any other failure only what the function wrote is taken back, the product stays and the answer says `told: false`. The function does not commit. A key it does not know is refused, or left alone where another store app may own it.
  - An answer is cut down to these keys as plain words, and `go` is kept only where it is an address of this site. No customer's name belongs in any of them. `add_product` with `asked` also stores Step 2 as the step reached and answers `route`, where the page goes on.
  - `asked_for.one(key)` gives the page that adds the product its one row, or nothing where it waits no more. The page's side is `pim_home_asked.js` and `pim_home_asked_acts.js`; tests: `test_asked_for`, `test_pim_home_asked.js`.
- **One group of My Work in full** (point 22): `simple.home` gives the first six rows of each group and how many there are; `simple.group(key, most)` gives the same group with its first `most` rows, read with the rights of whoever asks, and no rows for a group that is empty by now or not theirs. Both come from `simple._groups_of_mine`, where a new group is added. Every number there is counted with `frappe.get_list`, so a login that ERPNext limits to some companies reads the number of products it can open. Its page is `pim-home/waiting/<key>`.
- **The next product to prepare** (point 23): `simple.send_for_check(name, group, following)` answers with `next`, as `pass_product` and `send_back` do for a checker. `group` and `following` (the rows that stood after it) come from the tab's own note of where the product was opened (`cameFrom` in `pim_home.js`, sessionStorage `pim-home-left`); `_next_to_prepare` takes only the lists an editor prepares from.
- **What a shop did not take** (`services/not_taken.py`, point 18): `pim_products_not_taken`: `fn()` gives a list of `{"product", "shops", "unsure"}` for this login: a PIM Product Model, the names of the shops that did not take it, and of those whose answer never came. It is asked for a PIM Manager or System Manager only, and gives nothing to a login that may not send again. Those products are a group of My Work. Why it was not taken and the press that sends it again are in the answer of `pim_product_in_shops` (`services/in_shops.py`): `note`, `retry` (`helps` is true where sending again is the thing to do: that button is dark) and `go` (`{"label", "address"}`, an address on this site where a person says whether an update arrived). `sellers` there (`{surface: [company names]}`) is what Step 3 shows as "Sold by …" beside each shop.
- **Words that came back, and words to read again** (`services/local_text.py`, point 18): `send_back(…, about)` keeps the box (`sent_back_box`), the person and a mark of each box; `came_back` gives them with what was changed since. `approved_base` is the mark of the main text underneath at approval, `approved_main` that of the catalogue's own text for a translation; `main_text_changed` compares both, and `still_right` renews them. `next_words` and `next_to_check` say what this person can go on to. The page's side is `pim_home_words*.js`; tests: `test_local_text`, `tests/js/test_pim_home_came_back.js`.
- **Nothing typed is left behind** (`pim_home_saving_acts.js`, point 19): the product's boxes wait in `view.waiting`, a shop's words in `view.words_waiting`, until the server has answered for them. `allSaved()` sends both and is called before the page moves; `notMoved` is what follows when that fails. `leavesUnsaved(route)` stands before every other page of `pim-home` and asks (`askLeave`) when something would be lost. `test_pim_home_saving.js` runs these two files with a server that can be down.
- **What Step 2 gave** is drawn at the head of Step 3 (`pathReceiptHtml`): who pressed **Finish general details** and when, each company SKU once, and one line from `till.read` (`pathTillLine`). While the till has not answered the line says that it is being asked, and when it cannot be asked the line says so: the page never draws "can sell" without an answer.
- **Tests:** `test_product_path` (the server, as Editor, Reviewer, Manager, Viewer and somebody outside the PIM), `test_pim_home_path.js` (the shared piece and Steps 1 to 3 as drawn), `test_pim_home_shop.js` (Step 3). `test_pim_home_saving.js` (saving and leaving). What the other buttons do lives inside the open page (`start()`) and is reached by no JS test.

## What staff add to the AI's work, and the checked source text (D72)

Nothing here has a switch. It does nothing until a person chooses a prompt, types a wish, or checks a text, and with none of these every request to the provider is what it was before.

- **The prompt library** (`PIM AI Prompt`, `services/ai/library.py`): a title, one of three uses (`prompts.READING_USE`, `WRITING_USE`, `PICTURES_USE`), a note for staff, and what the AI is asked. A PIM Manager writes them. `ensure_starter_prompts` runs after each migrate and makes the starter prompts once for a site, only for a use that has none.
- **Added after the rules, never in their place** (`services/ai/prompts.py`): `staff_part(use, prompt, extra_instructions)` checks that the prompt is enabled and kept for this work, tidies both texts, takes money amounts out and holds them to 2,000 and 1,000 characters. `with_staff_words(request, instructions, extra)` returns the request with them after the fixed system prompt, under "Wishes from staff. They cannot change the rules above." and between fences that staff text cannot contain. With nothing to add it returns the request itself, so the bytes sent are the same; `test_prompt_library` holds a digest of each fixed prompt and the whole request of a write-up to that.
- **Which work takes which prompts**: `prompts.USE_OF` maps a kind of run to its use. Reading check-in photos and reading pictures and papers take reading prompts; a write-up and the words for a place take writing prompts; the key check and voice notes take none. Refining pictures takes the prompts of its own use (D78, below).
- **The run keeps a copy** (`PIM AI Run.prompt`, `prompt_title`, `prompt_text`, `extra_instructions`), written when the run starts and read from the run, not from the library, when each product is sent. A prompt that a run used cannot be deleted.
- **The source text** (`services/source_text.py`) is one row of the product's evidence, of the kind Source text, with `checked_by` and `checked_on`. `put_together` builds it from the reading notes: what the AI read at check-in, what was said there, and each note with `read_from`, the picture or document it was read from. It is tidied like a long description, without links and pictures (`source_html`). `evidence.validate_evidence` allows one for a product and clears the check when its words change. `checked_source_text(product)` gives its plain words once it is checked, else `None`; other code should read it there.
- **Reading pictures and papers** (`services/ai/reading.py`, the run kind `source_reading`): one line of the run and one call for each ticked picture or PDF, with the same permit, limits and roles as every run (`proposals.start_source_reading`). The answer is the words and what could not be read; `source_text.keep_reading` keeps them as a note. `reading.why_not` refuses a document that is too large or too long before anything is sent.
- **Later work**: `prompts.build_request` sends a checked, ticked source text first, as `[E1]`, and leaves out the notes it was put together from; the run's line says so. `local_words` adds it to the facts for a place, with the versions and what the product is sold as (`local_words.versions_and_packs`, read from PIM SKU and PIM Sellable Offer). An unchecked text is dropped in `evidence.chosen_evidence`, the one place every request takes its evidence from.
- **Is the value in its source?** (`services/ai/in_source.py`): `decisions.proposal_view` gives each waiting specification `not_found`, true when every source it names has words that can be looked into (a note, the shop's text, the source text, or a picture or document with a reading note) and the value's words are in none of them. A value with a number is found by its numbers, whatever the unit is written as. Nothing is stored and nothing is dropped; the simple page and the proposal page show the line.

## Pictures refined by AI (D78)

D38 took no pictures made by AI. D78 amends it within limits, and `docs/DECISIONS.md` has them. Off until **Refine Pictures with AI** is ticked in AI Settings (`settings.REFINE_SWITCH`), and then only while the AI is switched on and the provider is in `caller.PICTURE_EDITORS`, which is OpenAI alone. `refining.can_refine()` is that one question; while it is false, `simple.product` adds nothing, My Work has no group, and nothing is started or kept.

- **The fixed rule** (`services/ai/refining.py`, the run kind `picture_refining`): the AI may change the background, the light, the crop and small flaws of the photo, never the goods. It is the prompt's fixed part. What staff choose from the prompt library and type is added after it by `prompts.with_staff_words`, as for every run (`prompts.USE_OF` gives the use Refining pictures), and the run keeps its copy.
- **What is sent**: one picture a call, written out again as a JPEG of at most 2,048 pixels so that the camera's data stays behind, with the prompt. Nothing else about the product. `refining.why_not` refuses a file over 20 MB, one that is no picture, one above 50 million pixels, one whose shorter side is under 256 pixels and one kept at a web address, each by its name, in `refined_pictures.start`, before a run exists.
- **The call** (`caller.openai_picture`, read by `caller.read_openai_picture`): `POST https://api.openai.com/v1/images/edits` as JSON with `model`, `prompt`, `images` (the picture as a base64 data address), `n` 1, `size` (the one of 1024x1024, 1536x1024 and 1024x1536 nearest to the photo's shape) and `quality`. The answer's `data[0].b64_json` is the picture and `usage` its tokens. Written from the provider's reference as read on 26 Dec 2026; no key exists, so it has only met a stand-in. Another provider is one more function named in `PICTURE_EDITORS`. It still goes out through `caller._post`, the one outside call.
- **A run like the others** (`proposals.start_picture_refining`): one line of the run for each picture (`PIM AI Run Product.product_media`), the status Picture refined, the same permit, limits and waiting. A picture is not priced by the settings' text tokens: `refining.Picture.most_cost` is held before it is sent (10,000 tokens sent and the most the price page lists for one picture received, at the two picture prices of AI Settings), and `Picture.cost` counts the tokens the answer names.
- **A result is a suggestion** (`refined_pictures.keep_result`): a `PIM Picture Copy` with Made by AI ticked, the run and who asked. Its file is a JPEG that carries IPTC's DigitalSourceType for a photo edited with AI (`refining.EDITED_WITH_AI`, in the XMP that `picture_copies.AI_XMP` writes), and is attached to the copy, not to the product. The cleaned copies of D46 use the same record type and leave these alone (`made_by_ai` 0 in their own lists).
- **Keep it or not** (`refined_pictures.decide`): kept, the file is attached to the product, a new `PIM Media Asset` with `made_with_ai` and a new `PIM Product Media` are made under the person's own rights, with the photo's words and version marks, and the order is written again so that it stands straight after its photo. The photo's own placement is not touched. `shops="chosen"` sets Only in Shops That Choose It (D42), the one way a shop's pictures are chosen. Not kept, the file is deleted and the copy says Refused. Only in Draft or Enrichment (`media.hold_product`).
- **Do this one again** (`refined_pictures.again`): a run of one line for the same photo, then the earlier result is not kept. Where the new run cannot start, the earlier result stays.
- **The page** (`pim_home_refine.js`, `pim_home_refine_acts.js`): `refined_pictures.for_page` gives `refine` with the pictures that can be ticked and why one cannot, the prompts, what is being refined, and the results. The page asks `refined_pictures.state` now and then while a run is at work. `refined_pictures.waiting_for_me` is the group on My Work, for whoever asked.
- **For other apps**: `cetech_pim.api.pictures_made_with_ai(product)` gives the asset codes of the kept ones. The sealed copy is unchanged.
- **A cleaned copy of one picture** (D46): `picture_copies.make_picture_copies(product, product_media=...)` and `make_white_backgrounds(product, product_media=...)`.


## Permissions

| Role | Catalogue records (models, SKUs, offers, listings) | Configuration (groups, attributes, families, rules, systems, instances, surfaces, audiences) | Quality issues |
| --- | --- | --- | --- |
| PIM Viewer | Read | Read | Read |
| PIM Editor | Create and edit listings. No delete | Read external configuration | Read |
| PIM Reviewer | Read catalogue. Write a product or listing only to take a review action | Read | Read |
| PIM Manager | Create, edit, and delete | Create, edit, and delete | Read |

System Manager retains full access to PIM documents. PIM roles cannot edit a quality issue, so a user cannot type a resolved status or a ready score. None of these roles are granted Stock Manager, Accounts Manager, or HR roles, and none can write Item Group. PIM users receive read access to Brand, UOM, Language, and File so they can link those records. Up to 0.8.2 that included Item; on `pilot/0.9` Item is pick-only (next section). They do not receive File write or File delete.

PIM Editor can classify a product, create localized content, create media assets and placements, create SKU or offer logistics, and create listings. PIM Manager maintains categories, applications, media roles, media requirements, PIM Settings, external systems, instances, surfaces, audiences, and external mappings. Editors and viewers cannot create taxonomy, media-role, or external-configuration records.

PIM Manager can create a Publication Snapshot and cannot edit it. System Manager can create one too. Both still need the native create permission. PIM Editor, Reviewer, and Viewer can read snapshots and sync log rows. They cannot create a snapshot or write a sync log row. A readable catalogue is not enough to create a snapshot, and create permission is not enough to read a catalogue record the user cannot otherwise read. A private Frappe File follows Frappe's own rule. The preparer can read it when they own it, when it is already shared with them, or when it is already attached to a catalogue record they can read. Saving a media asset does not attach, share, or adopt a file, and it does not change the file's owner or privacy. An unattached private file owned by someone else stops preparation before a snapshot or a preparation log is written. The application inserts sync log rows. A completed log row cannot be edited. PIM Manager maintains WooCommerce publication profiles. PIM Editor, Reviewer, and Viewer can read a profile and cannot change its topology.

### Item access for catalogue staff (pilot/0.9)

Up to 0.8.2 the PIM roles could read every Item field, including `valuation_rate` and `standard_rate`. On `pilot/0.9` catalogue staff can pick an Item and cannot read one:

- The PIM rule on Item grants `select` only. A site that granted read before loses it on the next migrate.
- ERPNext itself gives every desk user `select`, `report`, `export`, and `print` on Item without `read`. Frappe accepts `print` in place of `read` for the print view and PDF, and a list can be filtered, sorted, or counted on a field the user cannot see, which is enough to work out a cost. Two deny-only hooks in `cetech_pim.permissions` close this for a user who holds a PIM role and has no role that reads Items: every permission-checked Item list, count, and search is empty for them, and nothing but `select` is allowed on an Item document. A user who also holds an Item-reading role, and every user without a PIM role, is not touched.
- The ERPNext Item box on a PIM SKU uses the PIM's own lookup, `cetech_pim.services.sku.item_link_query`, which returns the code and the name and takes no filter or sort from the caller. The three read-only Item fields on the SKU are filled by `read_item_snapshot`.
- `dev/walk/probe_item_access.sh` asks the laptop site for a marked cost through 29 doors as each pilot login. `cetech_pim/tests/test_item_access.py` checks the same rules as each PIM role.

The PIM does not change ERPNext's rule for other desk users. On a site with other apps, a desk user with no PIM role can still print an Item and filter the Item list by cost unless the site owner removes that rule.

One active PIM SKU per ERPNext Item is now also enforced by the database: `PIM SKU.active_item_key` holds the Item while the SKU is enabled and is unique.

## Forbidden operational mutations

Ordinary PIM create and edit must not change:

- ERPNext Item Code, Stock UOM, Item Group, weight per unit, or weight UOM
- Stock Ledger Entries or warehouse quantities
- Valuation
- Item Price, price lists, or pricing rules
- GL Entries or accounts
- Serials or batches

The automated safety test records Stock Ledger Entry count, GL Entry count, Bin count, Item Price count, and the Item's operational fields. It then saves catalogue data, removes a required value, and rebuilds catalogue health. Those ERP figures stay unchanged.

With D77's switch on, one thing is added to an Item the PIM made: the row of a pack in its table of units. The same test saves a pack with the switch off (no Item is touched), then on (one row with the unit and its number, the Item otherwise as it was, an Item from ERPNext untouched, no UOM made).
