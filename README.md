# CETECH PIM

Product Information Management and product-platform integration for CETECH Ghana, built on Frappe and integrated natively with ERPNext.

Phase 1 is the catalogue foundation: attribute definitions, product families, product models, typed attribute values, and a safe link from a PIM SKU to an ERPNext Item. It is not a stock, pricing, or accounting system.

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
- The enrichment link from a product model to an existing ERPNext Item

PIM SKU stores `erp_item` as the authoritative relationship. `item_code`, `item_name`, and `stock_uom` are fetched from that Item and are read-only. Saving a PIM document reads the Item so the PIM row can show the current identity. It does not save the Item, post a Stock Ledger Entry, or post a GL Entry.

Brand is the ERPNext Brand master. This app does not create a second brand list.

### Not in this phase

These are future work and are not implemented:

- WooCommerce synchronisation
- Sellable offers
- SEO, media, completeness, and publication workflow
- Variant-item generation (`variant_dimension` is stored only)
- Migration from the legacy catalogue
- POS
- Production image build or deployment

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

The suite covers attribute groups, attributes, options, families, product models, typed values, select and multi-select options, SKU linking, duplicate Item mapping, role permissions, and the stock/GL safety boundary.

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
| PIM Family Attribute | Child row: which attribute is on the family, whether it is required, and display flags |
| PIM Product Model | Manufacturer/commercial product above stock SKUs. Brand links to ERPNext Brand |
| PIM Product Attribute Value | Child row with a typed column for the attribute's data type |
| PIM SKU | Enrichment link from a product model to one ERPNext Item |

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
| `pim_option_attr_code` | PIM Attribute Option | `attribute`, `option_code` | Unique option codes within an attribute |

Frappe already indexes `parent` on child tables. Text, long text, date, and URL columns are not indexed in this phase because they are not the primary filter path. The attribute-leading composites cover that path without a second single-column index on `attribute`.

Product attribute values are a child table of PIM Product Model. Frappe child tables cannot contain their own child tables, so Multi Select uses additional rows in this same table. `parent` is the product model, which is why the first index starts with `parent` rather than a separate `product_model` column.

## Permissions

| Role | Catalogue records (models and SKUs) | Configuration (groups, attributes, options, families) |
| --- | --- | --- |
| PIM Viewer | Read | Read |
| PIM Editor | Create and edit | Read |
| PIM Manager | Create, edit, and delete | Create, edit, and delete |

System Manager retains full access to PIM documents. None of these roles are granted Stock Manager, Accounts Manager, or HR roles. PIM users receive read access to Item, Brand, and UOM so they can link those records.

## Forbidden operational mutations

Ordinary PIM create and edit must not change:

- ERPNext Item Code or Stock UOM
- Stock Ledger Entries or warehouse quantities
- Valuation
- Item Price, price lists, or pricing rules
- GL Entries or accounts
- Serials or batches

The automated safety test records Stock Ledger Entry count, GL Entry count, and the Item's operational fields, performs representative PIM saves, and asserts that those values are unchanged.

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
