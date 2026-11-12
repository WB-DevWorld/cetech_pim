# Pilot setup data

Two small tools for getting a site ready for the pilot. They are not part of the app.

## What goes in

- A product file: the sample products, their items and the ways each is sold. For the CETECH pilot this is `../pilot_data/pilot_products_2026-11-11.json`, one folder above the repository.
- A setup proposal: which units to add, the item group for each family, an Item code base for each product, the attributes, options, families and categories. For the CETECH pilot this is `../pilot_data/pilot_masters_proposal.json`. Everything in it is a proposal for staff to confirm.

Neither file is in the repository. Product data belongs to the business.

## Build the import files

```bash
python dev/pilot/build_import_files.py ../pilot_data/pilot_products_2026-11-11.json ../pilot_data/pilot_masters_proposal.json ../pilot_data/import
```

| File | Record | Notes |
| --- | --- | --- |
| `01_uom.csv` | UOM | Only units ERPNext does not ship |
| `02_item_group.csv` | Item Group | One parent group, one group per family |
| `03_brand.csv` | Brand | |
| `04_item.csv` | Item | Code, name, group, stock unit, brand. No price, cost or stock |
| `05_pim_attribute_group.csv` | PIM Attribute Group | |
| `06_pim_attribute.csv` | PIM Attribute | With the units each measurement accepts (needs 0.10) |
| `07_pim_attribute_option.csv` | PIM Attribute Option | |
| `08_pim_product_family.csv` | PIM Product Family | With its attribute rows |
| `09_pim_category.csv` | PIM Category | Parents before children |
| `optional_uom_symbols.csv` | UOM (update) | Short symbols for five units ERPNext ships without one |
| `items_for_staff.csv` | none | Not loaded. A sheet for staff: which Item belongs to which product and how it is sold |

The reference price in the product file is not read.

## Load them

Inside the bench, with the folder copied somewhere the bench can read:

```bash
bash apps/cetech_pim/dev/pilot/load_import_files.sh <site> <folder>
```

Add `--with-symbols` to also set the unit symbols. That edits ERPNext's own unit records.

Each file is loaded as "Insert or Update", so a second run changes nothing. Or load by hand: Desk > Data Import, one file at a time in number order, type "Insert New Records".

Loading into the practice site is a change to that site and needs Frank's go-ahead (rule 3 in `CLAUDE.md`).

## What is not loaded

The external system, the external instance and the sales surface (three short forms the Manager fills in once), and every product, SKU, offer and listing. Entering those is the pilot.
