# CETECH PIM

Product Information Management and product-platform integration for CETECH Ghana, built on Frappe and integrated natively with ERPNext.

The catalogue foundation stores attribute definitions, product families, product models, typed attribute values, and a safe link from a PIM SKU to an ERPNext Item. Completeness, quality, and base catalogue readiness sit on that foundation. This is not a stock, pricing, or accounting system, and it does not publish to a channel.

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
- The enrichment link from a product model to an existing ERPNext Item

PIM SKU stores `erp_item` as the authoritative relationship. `item_code`, `item_name`, and `stock_uom` are fetched from that Item and are read-only. Saving a PIM document reads the Item so the PIM row can show the current identity. It does not save the Item, post a Stock Ledger Entry, or post a GL Entry.

Brand is the ERPNext Brand master. This app does not create a second brand list.

### Not implemented

These are future work:

- Media
- Sales surfaces and PIM Listings
- WooCommerce category mapping, WPML synchronization, and any external publish
- Google Product Category and marketplace taxonomy
- B2B readiness and Google Merchant readiness
- Variant-item generation (`variant_dimension` is stored only)
- Mapping a PIM Category to an ERPNext Item Group
- Search-term aliases
- Migration from the legacy catalogue
- POS
- Production image build or deployment

Base publication readiness does not claim that a product is ready for WooCommerce or any other channel. It only means the requirements implemented today are satisfied.

HRMS is a sibling app on the future CETECH site (`frappe`, `erpnext`, `hrms`, `cetech_pim`). CETECH PIM does not depend on it:

```python
required_apps = ["erpnext"]
```

## Requirements

Verified on 16 October 2026 against the current v16 release line:

| Component | Release used for this phase |
| --- | --- |
| Frappe | 16.52.0 |
| ERPNext | 16.51.1 |
| Python | 3.14 |
| Node.js | 24 |
| MariaDB | 11.8 |
| Redis | 8.6 (6 or newer is acceptable) |
| Bench | 5.31 |

Do not develop this app against `develop`, `master`, or an unpinned `latest` image. Patch releases on the v16 line move; record the pair you actually installed when you upgrade.

The official image `frappe/erpnext:v16.51.1` contains ERPNext 16.51.1 and Frappe 16.52.0. That pair is compatible for local testing.

## Local development setup

Install Bench, MariaDB 11.8, Redis, Python 3.14, Node 24, and Yarn 1.22 on the machine that will host the bench. Then:

```bash
bench init --frappe-branch v16.52.0 frappe-bench
cd frappe-bench
bench get-app erpnext --branch v16.51.1
bench get-app https://github.com/janelove-tech/cetech_pim --branch main
bench new-site cetech.localhost --admin-password admin
bench --site cetech.localhost install-app erpnext
bench --site cetech.localhost install-app cetech_pim
bench --site cetech.localhost set-config developer_mode 1
bench --site cetech.localhost set-config allow_tests true
```

`install-app cetech_pim` is refused until ERPNext is installed, because of `required_apps`.

Installation creates the roles PIM Viewer, PIM Editor, and PIM Manager, read-only Custom DocPerm rows on Item, Brand, and UOM, and the catalogue indexes described below. Adding those Custom DocPerm rows copies ERPNext's existing Item, Brand, and UOM permissions first, then adds read access for the PIM roles. It does not grant stock, accounting, or payroll rights.

## Testing

From the bench directory:

```bash
bench --site cetech.localhost run-tests --app cetech_pim
```

The suite covers attribute groups, attributes, options, families, product models, typed values, select and multi-select options, SKU linking, duplicate Item mapping, role permissions, completeness, quality issues, base readiness, and the stock/GL safety boundary.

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
| PIM Attribute Group | Stable group such as `electrical` or `dimensions` |
| PIM Attribute | Reusable typed attribute. Codes are lowercase identifiers (`voltage`, `flow_rate`) |
| PIM Attribute Option | One option row for a Select or Multi Select attribute. Options are not a comma-separated string |
| PIM Product Family | Schema for a family such as water pumps or safety boots |
| PIM Family Attribute | Child row: which attribute is on the family, whether it is required for completeness, and display flags |
| PIM Quality Rule | Enabled check. `evaluator_key` selects registered application code and is not executable text |
| PIM Quality Issue | One open or resolved finding for a product, rule, and finding key |
| PIM Product Model | Manufacturer/commercial product above stock SKUs. Brand links to ERPNext Brand |
| PIM Product Attribute Value | Child row with a typed column for the attribute's data type |
| PIM SKU | Enrichment link from a product model to one ERPNext Item |
| PIM Sellable Offer | Package or unit of that SKU. Not a price, variant, or second stock identity |
| PIM Category | Nested internal catalogue taxonomy. Not an Item Group or a product family |
| PIM Product Category | Additional category placement. The primary category is a field on the product |
| PIM Application | Controlled vocabulary of product use, such as drainage or agriculture |
| PIM Product Application | One application assigned to a product |
| PIM Localized Content | One locale of customer-facing copy for one product |
| PIM Content Benefit | One plain-text benefit row on that content |
| PIM Settings | Primary locale and the list of required locales |
| PIM Required Locale | One language that participates in Content completeness |

Attribute types: Text, Long Text, Integer, Decimal, Boolean, Date, Select, Multi Select, Measurement, Link, URL.

Only the column for the declared type may hold a value. Integer, Decimal, and Boolean keep `0` as a real value. Measurement stores a number plus an ERPNext UOM. Link stores the DocType configured on the attribute and a record in that DocType. Multi Select is one child row per selected option, not a delimited string.

`variant_dimension` is stored on the family attribute for a later sprint. Saving it does not create ERPNext item variants.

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
| `pim_sku_item_enabled` | PIM SKU | `erp_item`, `enabled` | One active PIM SKU per ERPNext Item |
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

`offer_code` is the document name and is unique, so it already has the primary lookup index.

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

Media and sales surfaces are omitted. SEO title and meta description are warnings, not score requirements. An optional translation is not a requirement.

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
Overall     4/11 = 36.36%
Missing     Horsepower, Maximum Flow, Maximum Head, and the four Content requirements
```

A product with those four technical values filled, a primary category, and complete en-GH title, short description, and long description scores 11/11. A French record is ignored unless PIM Settings lists `fr` as required.

The cached fields on PIM Product Model (`completeness_score`, `completeness_state`, `open_quality_issue_count`, `blocking_quality_issue_count`, `base_publication_readiness`, `last_quality_evaluation`) are read-only. A save overwrites them. Product lists can filter those fields without walking every attribute value.

## Quality

`cetech_pim.services.quality` loads enabled PIM Quality Rules and calls a function from the evaluator registry. The rule stores `evaluator_key`. It does not store Python, and the engine does not evaluate user text.

Built-in rules, restored on migrate if deleted:

| Rule | Severity | Blocks base readiness |
| --- | --- | --- |
| `required_family_attribute_missing` | Error | Yes, one issue per missing attribute |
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

`bench migrate` does not run that rebuild. It only ensures roles, read permissions, indexes, the primary language, PIM Settings, and the built-in quality rules. A release that changes completeness or quality semantics adds a patch which calls `cetech_pim.services.health.enqueue_catalogue_health_refresh`. That queues the rebuild. It does not save every product inside the migrate command.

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

PIM reads those rows. Ordinary offer create, edit, enable, and disable do not write Item, UOM Conversion Detail, Item Barcode, stock, price, or the general ledger.

`quantity` is a decimal count of the stock UOM. `0.5` yard is valid when Yard has `must_be_whole_number` clear. Piece with that flag set cannot be offered as `0.5`, because ERPNext treats the stock unit as indivisible. PIM reads the flag and does not change the UOM master. When `erp_uom` is set, that quantity must equal the Item's conversion factor for that UOM. A mismatch is rejected. When `erp_uom` is empty, `offer_mapping` is `PIM Package`: the package is catalogue metadata and does not pretend ERPNext can sell that unit operationally. `base_uom` and `item_code` are overwritten from the Item.

Enabled offers may share a quantity when they are PIM packages with different labels. Two enabled offers cannot claim the same ERP UOM on the same SKU. Disabled offers do not collide.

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

Localized content is one row per product and Frappe Language. The V1 required locale is `en-GH`, stored on PIM Settings together with the required-locale table. `product_name` remains the canonical internal name. `title` is the customer-facing localized title. A future sales surface can be added beside locale; this phase does not store one. Slug is normalized to lowercase hyphenated text, unique per locale when set, and left blank when omitted. The same slug may exist in another language. SEO title and meta description are stored in full. PIM does not truncate them and does not enforce a search-engine length limit.

Search aliases such as "angle grinder" are not a DocType yet.

## Permissions

| Role | Catalogue records (models, SKUs, and offers) | Configuration (groups, attributes, options, families, quality rules) | Quality issues |
| --- | --- | --- | --- |
| PIM Viewer | Read | Read | Read |
| PIM Editor | Create and edit | Read | Read |
| PIM Manager | Create, edit, and delete | Create, edit, and delete | Read |

System Manager retains full access to PIM documents. PIM roles cannot edit a quality issue, so a user cannot type a resolved status or a ready score. None of these roles are granted Stock Manager, Accounts Manager, or HR roles, and none can write Item Group. PIM users receive read access to Item, Brand, UOM, and Language so they can link those records.

PIM Editor can classify a product and create localized content. PIM Manager maintains categories, applications, and PIM Settings. Editors and viewers cannot create taxonomy records.

## Forbidden operational mutations

Ordinary PIM create and edit must not change:

- ERPNext Item Code, Stock UOM, or Item Group
- Stock Ledger Entries or warehouse quantities
- Valuation
- Item Price, price lists, or pricing rules
- GL Entries or accounts
- Serials or batches

The automated safety test records Stock Ledger Entry count, GL Entry count, Bin count, Item Price count, and the Item's operational fields. It then saves catalogue data, removes a required value, and rebuilds catalogue health. Those ERP figures stay unchanged.

## Contribution workflow

1. Branch from `main`.
2. Keep domain rules in `cetech_pim/services/`. DocType controllers should call those functions.
3. Install pre-commit and enable it in this repository:

```bash
cd apps/cetech_pim
pip install pre-commit
pre-commit install
```

Pre-commit runs Ruff. CI on pull requests and pushes to `main` runs Ruff, installs this app on a Frappe v16 / ERPNext v16 site, and runs `bench --site test_site run-tests --app cetech_pim`.

CI does not build or deploy a production image. Production promotion is a separate, explicit process.

## License

MIT. See `license.txt`.
