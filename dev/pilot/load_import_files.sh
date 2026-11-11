#!/bin/bash
# Load the pilot import files into one site with Frappe's own Data Import, in order.
# Run inside the bench, as the bench user:
#
#   bash apps/cetech_pim/dev/pilot/load_import_files.sh <site> <folder with the CSV files> [--with-symbols]
#
# Each file is loaded as "Insert or Update", so running it again changes nothing that is
# already there and adds what is missing. It writes ERPNext units, item groups, brands and
# Items, and the PIM's attribute groups, attributes, options, families and categories.
# It writes no price, cost or stock, and no PIM product.
#
# --with-symbols also sets a short symbol on five units ERPNext ships without one
# (Watt, Inch, Millimeter, Meter, Kg). That edits ERPNext's own unit records.
#
# The same files can be loaded by hand instead: Desk > Data Import, one file at a time,
# in the order of their numbers, import type "Insert New Records".
set -euo pipefail

site="${1:?site name}"
folder="$(cd "${2:?folder with the CSV files}" && pwd)"
symbols="${3:-}"

cd "$(dirname "$0")/../../../.."
[ -f "sites/${site}/site_config.json" ] || { echo "No site ${site} in this bench."; exit 1; }

load() {
	local file="$1" doctype="$2" kind="${3:-upsert}"
	echo "== ${file} -> ${doctype}"
	bench --site "${site}" data-import --file "${folder}/${file}" --doctype "${doctype}" --type "${kind}" --mute-emails
}

load 01_uom.csv "UOM"
load 02_item_group.csv "Item Group"
load 03_brand.csv "Brand"
load 04_item.csv "Item"
load 05_pim_attribute_group.csv "PIM Attribute Group"
load 06_pim_attribute.csv "PIM Attribute"
load 07_pim_attribute_option.csv "PIM Attribute Option"
load 08_pim_product_family.csv "PIM Product Family"
load 09_pim_category.csv "PIM Category"
if [ "${symbols}" = "--with-symbols" ]; then
	load optional_uom_symbols.csv "UOM" update
fi
echo "Done."
