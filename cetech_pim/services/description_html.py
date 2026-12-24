# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The formatted text of a product: what it may hold, how it is tidied, how long it may be (D59).

Shops show a description as it is sent, so what is kept here is the small, plain HTML every shop
can show: no classes, fonts, colours or sizes, which belong to the shop's own design. The text
editor, a paste from Word or Google Docs, an import and the AI all end here, on the server.

- The long description: paragraphs, headings (level 2 to 4, because the page's own title is level
  1), bold, italic, underline, lists, tables, links, alignment. A picture stays only when it is
  already on a public https address; pictures belong to the product's own pictures, where they are
  described, approved, chosen for each shop and copied to it.
- The short description: words, bold and italic. It is kept twice: `short_description` holds the
  plain words, which every reader has always had, and `short_description_html` holds the same
  words with their formatting, and is empty when there is none.

Text is tidied when it is changed and not before, so an approved product stays as it was approved.
"""

import re
from html import escape, unescape

import frappe
import nh3
from bs4 import BeautifulSoup, Comment, NavigableString
from frappe import _
from frappe.utils import cint, cstr

# What a long description may hold. The AI proposal page allows the same without links and pictures.
TEXT_TAGS = frozenset(
	{
		"p",
		"br",
		"h2",
		"h3",
		"h4",
		"strong",
		"em",
		"u",
		"sub",
		"sup",
		"ul",
		"ol",
		"li",
		"blockquote",
		"table",
		"caption",
		"thead",
		"tbody",
		"tfoot",
		"tr",
		"th",
		"td",
	}
)
LONG_TAGS = TEXT_TAGS | {"a", "img"}
SHORT_TAGS = frozenset({"p", "br", "strong", "em"})
_ALIGNED = ("p", "h2", "h3", "h4", "td", "th")
LONG_ATTRIBUTES = {
	"a": {"href", "title"},
	"img": {"src", "alt", "width", "height"},
	"td": {"colspan", "rowspan"},
	"th": {"colspan", "rowspan", "scope"},
	"ol": {"start"},
}
LINK_SCHEMES = {"http", "https", "mailto", "tel"}
BLOCKS = (
	"p",
	"div",
	"h1",
	"h2",
	"h3",
	"h4",
	"h5",
	"h6",
	"ul",
	"ol",
	"li",
	"blockquote",
	"table",
	"caption",
	"thead",
	"tbody",
	"tfoot",
	"tr",
	"td",
	"th",
	"section",
	"article",
	"header",
	"footer",
	"figure",
	"pre",
	"hr",
	"br",
)
_RENAMED = {"h1": "h2", "h5": "h4", "h6": "h4", "b": "strong", "i": "em", "ins": "u", "pre": "p"}
_GONE = (
	"script",
	"style",
	"head",
	"title",
	"meta",
	"link",
	"iframe",
	"object",
	"embed",
	"form",
	"svg",
	"xml",
)

# The recommended lengths, in the characters a customer reads. A PIM Manager may change them.
SHORT_LIMIT = 220
LONG_LIMIT = 5000
SHORT_AT_LEAST = 50
LONG_AT_LEAST = 150
SEARCH_TITLE_LIMIT = 60
SEARCH_DESCRIPTION_LIMIT = 160
FEATURE_LIMIT = 150
# A text this long with no heading and no list is hard to read on a phone.
NEEDS_PARTS = 900


def has_tags(value):
	return bool(re.search(r"<\s*/?\s*[a-zA-Z][^>]*>", cstr(value)))


def clean_long(html):
	"""A long description as the shops get it. Text without any tag is left as it is."""
	html = cstr(html)
	if not has_tags(html):
		return html
	soup = _parsed(html)
	for picture in soup.find_all("img"):
		if not cstr(picture.get("src")).strip().lower().startswith("https://"):
			picture.decompose()
	for link in soup.find_all("a"):
		scheme = cstr(link.get("href")).strip().split(":", 1)[0].lower()
		if ":" not in cstr(link.get("href")) or scheme not in LINK_SCHEMES or not link.get_text(strip=True):
			link.unwrap()
	_lists(soup)
	_tables(soup)
	_paragraphs(soup)
	aligned = _keep_alignment(soup)
	cleaned = nh3.clean(
		str(soup),
		tags=set(LONG_TAGS),
		attributes={
			**LONG_ATTRIBUTES,
			**{tag: LONG_ATTRIBUTES.get(tag, set()) | {"style"} for tag in aligned},
		},
		filter_style_properties={"text-align"},
		url_schemes=LINK_SCHEMES,
		link_rel="noopener noreferrer",
	)
	return _joined(cleaned)


def clean_short(html):
	"""A short description with its bold and italic, or empty when it has none."""
	html = cstr(html)
	if not has_tags(html):
		return ""
	soup = _parsed(html)
	for block in soup.find_all(BLOCKS[:-1]):
		if block.find(BLOCKS[:-1]):
			block.unwrap()
		else:
			block.name = "p"
	_paragraphs(soup)
	cleaned = _joined(nh3.clean(str(soup), tags=set(SHORT_TAGS), attributes={}, link_rel=None))
	return cleaned if re.search(r"<(strong|em)>", cleaned) else ""


def words_of(html):
	"""The words a customer reads, on one line: what the counter counts."""
	text = cstr(html)
	if has_tags(text):
		text = re.sub(r"<!--.*?-->", " ", text, flags=re.DOTALL)
		text = re.sub(r"<(script|style)\b.*?</\1\s*>", " ", text, flags=re.DOTALL | re.IGNORECASE)
		text = re.sub(rf"</?\s*(?:{'|'.join(BLOCKS)})\b[^>]*>", " ", text, flags=re.IGNORECASE)
		text = unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", text))
	return " ".join(text.replace("\u200b", "").replace("\ufeff", "").split())


def length(html):
	return len(words_of(html))


# ---------------------------------------------------------------- the parts of the tidying


def _parsed(html):
	soup = BeautifulSoup(html, "html.parser")
	for note in soup.find_all(string=lambda text: isinstance(text, Comment)):
		note.extract()
	for tag in soup.find_all(_GONE):
		tag.decompose()
	# The editor's own marks: an empty span in front of each line of a list.
	for mark in soup.find_all("span", class_="ql-ui"):
		mark.decompose()
	for tag in soup.find_all(True):
		_style_as_tags(tag)
		tag.name = _RENAMED.get(tag.name, tag.name)
	for tag in soup.find_all(True):
		# What no shop needs goes and leaves its words, and so does a bold or link around whole blocks.
		known = tag.name in LONG_TAGS or tag.name in BLOCKS
		if not known or (tag.name in ("strong", "em", "u", "sub", "sup", "a") and tag.find(BLOCKS[:-1])):
			tag.unwrap()
	for text in soup.find_all(string=True):
		plain = text.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
		if plain != text:
			text.replace_with(NavigableString(plain))
	return soup


def _style_as_tags(tag):
	"""Google Docs and Word write bold as a style, and Google Docs wraps the whole paste in a <b>."""
	style = cstr(tag.get("style")).lower().replace(" ", "")
	weight = re.search(r"font-weight:(\w+)", style)
	if tag.name in ("b", "strong") and weight and weight[1] in ("normal", "400"):
		tag.name = "span"
	if tag.name != "span" or not style:
		return
	wanted = []
	if weight and (weight[1] in ("bold", "bolder") or (weight[1].isdigit() and int(weight[1]) >= 600)):
		wanted.append("strong")
	if "font-style:italic" in style:
		wanted.append("em")
	if re.search(r"text-decoration(-line)?:[^;]*underline", style) and not tag.find_parent("a"):
		wanted.append("u")
	# A heading is bold already.
	if tag.find_parent(re.compile("^h[1-6]$")):
		wanted = []
	for name in wanted:
		inner = BeautifulSoup("", "html.parser").new_tag(name)
		for child in list(tag.contents):
			inner.append(child.extract())
		tag.append(inner)


def _lists(soup):
	"""The editor keeps every list in <ol>, and a deeper line as a class. Shops know neither."""
	for old in soup.find_all(["ol", "ul"]):
		lines = old.find_all("li", recursive=False)
		if not any(line.get("data-list") or _depth(line) for line in lines):
			continue
		open_lists = []
		for line in lines:
			kind = {"bullet": "ul", "ordered": "ol"}.get(line.get("data-list"), old.name)
			depth = min(_depth(line), len(open_lists))
			del open_lists[depth + 1 :]
			if len(open_lists) > depth and open_lists[depth].name != kind:
				del open_lists[depth:]
			if len(open_lists) == depth:
				new = soup.new_tag(kind)
				if depth:
					open_lists[depth - 1].find_all("li", recursive=False)[-1].append(new)
				else:
					old.insert_before(new)
				open_lists.append(new)
			open_lists[depth].append(line.extract())
		old.decompose()
	for line in soup.find_all("li"):
		# <li><p>text</p></li> is how other editors write a line.
		inner = [child for child in line.children if getattr(child, "name", None) == "p"]
		if len(inner) == 1:
			inner[0].unwrap()
		if not line.get_text(strip=True) and not line.find("img"):
			line.decompose()
	for old in soup.find_all(["ol", "ul"]):
		if not old.find("li"):
			old.decompose()


def _depth(line):
	found = re.search(r"ql-indent-(\d)", " ".join(line.get("class") or []))
	return int(found[1]) if found else 0


def _tables(soup):
	for table in soup.find_all("table"):
		if not table.get_text(strip=True) and not table.find("img"):
			table.decompose()
			continue
		for cell in table.find_all(["td", "th"]):
			inner = [child for child in cell.children if getattr(child, "name", None) == "p"]
			if len(inner) == 1:
				if "text-align" in cstr(inner[0].get("style")):
					cell["style"] = inner[0]["style"]
				inner[0].unwrap()
		rows = [row for row in table.find_all("tr") if row.find_parent("table") is table]
		if table.find("thead") or len(rows) < 2:
			continue
		first = rows[0].find_all(["td", "th"], recursive=False)
		filled = [cell for cell in first if cell.get_text(strip=True)]
		# The editor has no header row: a first row all in bold is one, so that it is read out as one.
		if not filled or not all(cell.name == "th" or _all_bold(cell) for cell in filled):
			continue
		for cell in first:
			cell.name = "th"
			cell["scope"] = "col"
			for bold in cell.find_all("strong"):
				bold.unwrap()
		head = soup.new_tag("thead")
		body = rows[0].parent
		(body if body.name != "table" else rows[0]).insert_before(head)
		head.append(rows[0].extract())


def _all_bold(cell):
	return all(
		text.find_parent("strong") and cell in text.find_parent("strong").parents
		for text in cell.find_all(string=True)
		if text.strip()
	)


def _paragraphs(soup):
	inside = ("p", "ul", "ol", "table", "blockquote", "h2", "h3", "h4", "div", "section", "article")
	for box in soup.find_all(["div", "section", "article", "header", "footer", "figure"]):
		# A box of words is a paragraph; a box around paragraphs is nothing.
		if box.find(inside) or box.find_parent(["li", "td", "th", "p"]):
			box.unwrap()
		else:
			box.name = "p"
	for tag in soup.find_all(["p", "h2", "h3", "h4", "blockquote", "strong", "em", "u"]):
		if not tag.get_text(strip=True) and not tag.find("img"):
			if tag.name in ("strong", "em", "u"):
				tag.unwrap()
			else:
				tag.decompose()
	for heading in soup.find_all(["h2", "h3", "h4"]):
		for bold in heading.find_all("strong"):
			bold.unwrap()
	# Words that stand in no paragraph get one, so that every shop spaces them alike.
	loose = []
	for child in [*soup.contents, None]:
		inline = child is not None and (
			isinstance(child, NavigableString) or child.name not in (*BLOCKS, "hr") or child.name == "br"
		)
		if inline:
			loose.append(child)
			continue
		if any(cstr(getattr(part, "text", part)).strip() or part.name == "img" for part in loose):
			paragraph = soup.new_tag("p")
			loose[0].insert_before(paragraph)
			for part in loose:
				paragraph.append(part.extract())
		loose = []


def _keep_alignment(soup):
	"""Centred and right-hand text keep that one style. Returns the tags that have it."""
	kept = set()
	for tag in soup.find_all(True):
		style = re.search(r"text-align:\s*(center|right)", cstr(tag.get("style")).lower())
		if style and tag.name in _ALIGNED:
			tag["style"] = f"text-align:{style[1]}"
			kept.add(tag.name)
		elif tag.has_attr("style"):
			del tag["style"]
	return kept


def _joined(html):
	"""No white space between blocks and no line breaks at a paragraph's end."""
	html = re.sub(r"[ \t\r\n]+", " ", html)
	html = re.sub(r"(?:\s*<br>)+\s*(</(?:p|h2|h3|h4|li|td|th)>)", r"\1", html)
	names = "p|h2|h3|h4|ul|ol|li|blockquote|table|caption|thead|tbody|tfoot|tr|td|th"
	html = re.sub(rf"\s*(</?(?:{names})(?:\s[^>]*)?>)\s*", r"\1", html)
	return html.strip()


# ---------------------------------------------------------------- when a text is saved


def tidy_long(doc, fieldname="long_description"):
	"""Tidy the long description of `doc` when it was changed. Called while the record is checked."""
	before = doc.get_doc_before_save()
	if before and cstr(before.get(fieldname)) == cstr(doc.get(fieldname)):
		return
	doc.set(fieldname, clean_long(doc.get(fieldname)))


def keep_short_pair(doc):
	"""The plain short description and its formatted twin say the same words.

	Whoever writes the formatted one gives the plain one its words. Whoever writes only the plain
	one, such as an import, a sheet or the loader, takes the old formatting away.
	"""
	before = doc.get_doc_before_save()
	formatted = cstr(doc.get("short_description_html"))
	old_formatted = cstr(before.get("short_description_html")) if before else ""
	old_plain = cstr(before.get("short_description")) if before else ""
	if formatted and formatted != old_formatted:
		doc.short_description = words_of(formatted)
		doc.short_description_html = clean_short(formatted) or None
	elif formatted and cstr(doc.get("short_description")) != old_plain:
		doc.short_description_html = None


# ---------------------------------------------------------------- lengths and advice


@frappe.whitelist()
def limits():
	"""The lengths this site keeps to, and whether a longer text is refused."""
	settings = frappe.get_cached_doc("PIM Settings")
	return {
		"short": cint(settings.get("short_description_limit")) or SHORT_LIMIT,
		"long": cint(settings.get("long_description_limit")) or LONG_LIMIT,
		"short_at_least": SHORT_AT_LEAST,
		"long_at_least": LONG_AT_LEAST,
		"search_title": SEARCH_TITLE_LIMIT,
		"search_description": SEARCH_DESCRIPTION_LIMIT,
		"feature": FEATURE_LIMIT,
		"refuse": bool(cint(settings.get("refuse_longer_descriptions"))),
	}


def refuse_longer(doc):
	"""Refuse a description over the limit, where PIM Settings says so and only when it was changed."""
	most = limits()
	if not most["refuse"]:
		return
	before = doc.get_doc_before_save()
	for fieldname, limit, message in (
		(
			"short_description",
			most["short"],
			_("The short description is {0} characters long. Shorten it to {1}: shops cut the rest."),
		),
		(
			"long_description",
			most["long"],
			_("The long description is {0} characters long. Shorten it to {1}: Google cuts the rest."),
		),
	):
		if before and cstr(before.get(fieldname)) == cstr(doc.get(fieldname)):
			continue
		size = length(doc.get(fieldname))
		if size > limit:
			frappe.throw(message.format(size, limit), frappe.ValidationError)


def advice(text, features=None):
	"""What would make this text better, in the order of the page: `[{"box", "text"}]`.

	Advice only. It holds nothing up: what a product must have is said by the quality rules.
	An empty box is theirs too, except the search boxes, which they only warn about.
	"""
	most = limits()
	rows = []

	def say(box, message, *values):
		rows.append({"box": box, "text": message.format(*values)})

	short, long = words_of(text.get("short_description")), words_of(text.get("long_description"))
	if len(short) > most["short"]:
		say("short_description", _("{0} characters. Shops may cut it after {1}."), len(short), most["short"])
	elif short and len(short) < most["short_at_least"]:
		say("short_description", _("Very short. Say what it is and what it is for."))
	if short and long.lower() == short.lower():
		say("long_description", _("The same as the short description. Add what else a customer asks."))
	elif len(long) > most["long"]:
		say("long_description", _("{0} characters. Google cuts it after {1}."), len(long), most["long"])
	elif long and len(long) < most["long_at_least"]:
		say("long_description", _("Very short. Say how it is used, what it fits and what is in the box."))
	html = cstr(text.get("long_description"))
	if len(long) > NEEDS_PARTS and not re.search(r"<(h[1-6]|ul|ol|table)\b", html, flags=re.IGNORECASE):
		say("long_description", _("One long block. Add headings or a list, so people can find their answer."))
	for box, words in (("short_description", short), ("long_description", long)):
		if len(words) > 30 and words.upper() == words:
			say(box, _("All in capitals. Write it as a sentence: Google may refuse capitals."))
	title, search = words_of(text.get("seo_title")), words_of(text.get("meta_description"))
	if len(title) > most["search_title"]:
		say("seo_title", _("{0} characters. Google shows about {1}."), len(title), most["search_title"])
	if len(search) > most["search_description"]:
		say(
			"meta_description",
			_("{0} characters. Google shows about {1}."),
			len(search),
			most["search_description"],
		)
	for feature in features or []:
		if len(words_of(feature)) > most["feature"]:
			say(
				"features",
				_("“{0}…” is long. Keep each key feature to {1} characters."),
				feature[:30],
				most["feature"],
			)
	return rows


def as_paragraphs(text):
	"""Typed text as a description is kept: one paragraph for each line."""
	lines = [line.strip() for line in cstr(text).replace("\r\n", "\n").split("\n")]
	return "".join(f"<p>{escape(line, quote=False)}</p>" for line in lines if line)
