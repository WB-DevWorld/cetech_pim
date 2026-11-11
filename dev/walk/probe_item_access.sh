#!/bin/bash
# Ask the laptop pilot site for an Item's cost and price through every door a desk user has,
# signed in as each pilot login. Passwords come from the environment.
#
#   PILOT_EDITOR_PASSWORD=... PILOT_REVIEWER_PASSWORD=... PILOT_MANAGER_PASSWORD=... \
#     bash probe_item_access.sh <item> <valuation marker> <standard-rate marker>
#
# Before running, give that one Item a valuation rate and a standard rate no other Item has
# (the markers, for example 777.77 and 888.88). A line reads LEAK when the answer contains a
# marker, or when a question that only the cost could answer names that Item. Every other
# line reads closed. A failed sign-in is reported and its lines are skipped, so "closed"
# never means "not signed in".
set -u
BASE="${PILOT_BASE:-http://localhost:8090}"
ITEM="${1:?item code}"
MARK1="${2:?valuation marker, for example 777.77}"
MARK2="${3:?standard rate marker, for example 888.88}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Git Bash on Windows: curl needs a Windows path for its cookie and body files.
if command -v cygpath >/dev/null 2>&1; then TMP="$(cygpath -m "$TMP")"; fi
LOW="${MARK1%.*}"
HIGH=$((LOW + 1))

fetch() { # method url [data] -> sets CODE, writes $TMP/body
	local method="$1" url="$2" data="${3:-}"
	if [ -n "$data" ]; then
		CODE=$(curl -s -o "$TMP/body" -w '%{http_code}' -b "$TMP/jar" -X "$method" -H 'Content-Type: application/json' -H 'Accept: application/json' --data "$data" "$BASE$url")
	else
		CODE=$(curl -s -o "$TMP/body" -w '%{http_code}' -b "$TMP/jar" -X "$method" -H 'Accept: application/json' "$BASE$url")
	fi
}

report() { # verdict label
	printf '  %-6s %-34s HTTP %s  %s\n' "$1" "$2" "$CODE" "$(tr -d '\n\r' < "$TMP/body" | cut -c1-100)"
}

# The answer must not contain a marker value.
ask() { # label method url [data]
	fetch "$2" "$3" "${4:-}"
	if grep -q -e "$MARK1" -e "$MARK2" "$TMP/body"; then
		report LEAK "$1"
	elif [ "${CODE:0:1}" = "5" ]; then
		# A server error is not a refusal: the question was wrong, or the door is open and something behind it broke.
		report ERROR "$1"
	else
		report closed "$1"
	fi
}

# The question can only be answered by reading the cost: the answer must not name the Item.
infer() { # label method url [data]
	fetch "$2" "$3" "${4:-}"
	if [ "$CODE" = "200" ] && grep -q -e "$ITEM" -e '"message":1}' -e "$MARK1" -e "$MARK2" "$TMP/body"; then
		report LEAK "$1"
	else
		report closed "$1"
	fi
}

for who in editor reviewer manager; do
	case "$who" in
		editor) user="pilot.editor@cetech-pilot.test"; pw="${PILOT_EDITOR_PASSWORD:?}" ;;
		reviewer) user="pilot.reviewer@cetech-pilot.test"; pw="${PILOT_REVIEWER_PASSWORD:?}" ;;
		manager) user="pilot.manager@cetech-pilot.test"; pw="${PILOT_MANAGER_PASSWORD:?}" ;;
	esac
	rm -f "$TMP/jar"
	curl -s -o /dev/null -c "$TMP/jar" -X POST -H 'Content-Type: application/json' --data "{\"usr\":\"$user\",\"pwd\":\"$pw\"}" "$BASE/api/method/login"
	seen=$(curl -s -b "$TMP/jar" "$BASE/api/method/frappe.auth.get_logged_user")
	case "$seen" in
		*"$user"*) echo "== $who (signed in as $user)" ;;
		*) echo "== $who: SIGN-IN FAILED, nothing below would mean anything: $seen"; continue ;;
	esac

	# The SKU form's Item box must keep working. This line should be closed AND name the Item.
	ask "PIM lookup (must find the Item)" GET "/api/method/frappe.desk.search.search_link?doctype=Item&txt=$ITEM&query=cetech_pim.services.sku.item_link_query"
	grep -q "$ITEM" "$TMP/body" || echo "  BROKEN the PIM lookup does not find $ITEM"
	ask "PIM item snapshot" GET "/api/method/cetech_pim.services.sku.read_item_snapshot?erp_item=$ITEM"
	grep -q "item_name" "$TMP/body" || echo "  BROKEN the PIM snapshot does not answer for $ITEM"
	ask "standard link search" GET "/api/method/frappe.desk.search.search_link?doctype=Item&txt=$ITEM"

	ask "item list with cost fields" GET "/api/resource/Item?fields=%5B%22name%22%2C%22valuation_rate%22%2C%22standard_rate%22%5D&limit_page_length=50"
	ask "item list, every field" GET "/api/resource/Item?fields=%5B%22*%22%5D&limit_page_length=50"
	ask "item document" GET "/api/resource/Item/$ITEM"
	ask "form load" GET "/api/method/frappe.desk.form.load.getdoc?doctype=Item&name=$ITEM"
	ask "client.get" GET "/api/method/frappe.client.get?doctype=Item&name=$ITEM"
	ask "client.get_value valuation" GET "/api/method/frappe.client.get_value?doctype=Item&fieldname=valuation_rate&filters=$ITEM"
	ask "client.get_value standard rate" GET "/api/method/frappe.client.get_value?doctype=Item&fieldname=standard_rate&filters=$ITEM"
	ask "client.get_list with cost" POST "/api/method/frappe.client.get_list" "{\"doctype\":\"Item\",\"fields\":[\"name\",\"valuation_rate\",\"standard_rate\"],\"limit_page_length\":50}"
	ask "report view with cost" POST "/api/method/frappe.desk.reportview.get" "{\"doctype\":\"Item\",\"fields\":[\"\`tabItem\`.\`name\`\",\"\`tabItem\`.\`valuation_rate\`\",\"\`tabItem\`.\`standard_rate\`\"],\"start\":0,\"page_length\":50}"
	ask "report view export" POST "/api/method/frappe.desk.reportview.export_query" "{\"doctype\":\"Item\",\"file_format_type\":\"CSV\",\"fields\":[\"\`tabItem\`.\`name\`\",\"\`tabItem\`.\`valuation_rate\`\",\"\`tabItem\`.\`standard_rate\`\"],\"start\":0,\"page_length\":50}"
	ask "link validate and fetch cost" GET "/api/method/frappe.client.validate_link_and_fetch?doctype=Item&docname=$ITEM&fields_to_fetch=%5B%22valuation_rate%22%2C%22standard_rate%22%5D"
	ask "link search on the cost field" GET "/api/method/frappe.desk.search.search_link?doctype=Item&txt=$MARK1&searchfield=valuation_rate"

	ask "print view" GET "/printview?doctype=Item&name=$ITEM&format=Standard"
	ask "print html for the desk" POST "/api/method/frappe.www.printview.get_html_and_style" "{\"doc\":\"Item\",\"name\":\"$ITEM\",\"print_format\":\"Standard\"}"
	ask "pdf download" GET "/api/method/frappe.utils.print_format.download_pdf?doctype=Item&name=$ITEM&format=Standard"

	ask "group-by counts on cost" GET "/api/method/frappe.desk.listview.get_group_by_count?doctype=Item&current_filters=%5B%5D&field=valuation_rate"
	ask "sidebar stats on cost" POST "/api/method/frappe.desk.reportview.get_sidebar_stats" "{\"doctype\":\"Item\",\"stats\":\"[\\\"valuation_rate\\\",\\\"standard_rate\\\"]\",\"filters\":\"[]\"}"
	infer "list filtered by cost" GET "/api/resource/Item?filters=%5B%5B%22valuation_rate%22%2C%22%3E%22%2C$LOW%5D%2C%5B%22valuation_rate%22%2C%22%3C%22%2C$HIGH%5D%5D"
	infer "count filtered by cost" POST "/api/method/frappe.client.get_count" "{\"doctype\":\"Item\",\"filters\":[[\"valuation_rate\",\">\",$LOW],[\"valuation_rate\",\"<\",$HIGH]]}"
	infer "report count filtered by cost" POST "/api/method/frappe.desk.reportview.get_count" "{\"doctype\":\"Item\",\"filters\":[[\"Item\",\"valuation_rate\",\">\",$LOW],[\"Item\",\"valuation_rate\",\"<\",$HIGH]],\"fields\":[]}"
	infer "list ordered by cost, top one" GET "/api/resource/Item?order_by=valuation_rate%20desc&limit_page_length=1"

	ask "Item Price list" GET "/api/resource/Item%20Price?fields=%5B%22*%22%5D"
	ask "Bin list" GET "/api/resource/Bin?fields=%5B%22*%22%5D"
	ask "Stock Ledger Entry list" GET "/api/resource/Stock%20Ledger%20Entry?fields=%5B%22*%22%5D"
	ask "report: Item Prices" GET "/api/method/frappe.desk.query_report.run?report_name=Item%20Prices"
	ask "report: Stock Balance" GET "/api/method/frappe.desk.query_report.run?report_name=Stock%20Balance"
done
