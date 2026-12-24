# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The formatted descriptions: what is kept, what is counted, and what never changes by itself (D59)."""

import frappe

from cetech_pim.publication.contract import _content
from cetech_pim.services import local_text, simple
from cetech_pim.services.description_html import (
	advice,
	clean_long,
	clean_short,
	length,
	limits,
	refuse_longer,
	words_of,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_family,
	make_localized_content,
	make_model,
	make_user,
)

EDITOR = (
	'<div class="ql-editor read-mode"><h1>How to use it</h1><p>Fits <strong>all</strong> &nbsp;taps.</p><p><br></p>'
	'<ul><li data-list="bullet"><span class="ql-ui" contenteditable="false"></span>One</li>'
	'<li data-list="bullet" class="ql-indent-1"><span class="ql-ui"></span>Deeper</li></ul>'
	'<p style="text-align: center; color: red;">Middle</p>'
	'<table class="table table-bordered"><tbody><tr><td data-row="a"><strong>Size</strong></td>'
	'<td data-row="a"><strong>Weight</strong></td></tr><tr><td data-row="b">10 mm</td><td data-row="b">2 kg</td></tr>'
	"</tbody></table></div>"
)
KEPT = (
	"<h2>How to use it</h2><p>Fits <strong>all</strong> taps.</p><ul><li>One<ul><li>Deeper</li></ul></li></ul>"
	'<p style="text-align:center">Middle</p>'
	'<table><thead><tr><th scope="col">Size</th><th scope="col">Weight</th></tr></thead>'
	"<tbody><tr><td>10 mm</td><td>2 kg</td></tr></tbody></table>"
)
GOOGLE_DOCS = (
	'<meta charset="utf-8"><b style="font-weight:normal;" id="docs-internal-guid-1"><p dir="ltr" style="line-height:1.38">'
	'<span style="font-size:11pt;font-weight:700;">Strong</span><span style="font-style:italic"> and slanted</span></p>'
	'<h2><span style="font-weight:700">Heading</span></h2><ul><li dir="ltr"><p>A line</p></li></ul></b>'
)
WORD = (
	'<p class=MsoNormal style="margin:0cm"><b><span lang=EN-GB>Hello<o:p></o:p></span></b></p>'
	"<!--[if gte mso 9]><xml><w:Word/></xml><![endif]-->"
)


class TestDescriptionHtml(PIMTestCase):
	def test_the_editors_own_marks_become_plain_html_every_shop_can_show(self):
		self.assertEqual(clean_long(EDITOR), KEPT)

	def test_a_paste_from_google_docs_or_word_keeps_its_meaning_and_loses_its_looks(self):
		self.assertEqual(
			clean_long(GOOGLE_DOCS),
			"<p><strong>Strong</strong><em> and slanted</em></p><h2>Heading</h2><ul><li>A line</li></ul>",
		)
		self.assertEqual(clean_long(WORD), "<p><strong>Hello</strong></p>")

	def test_tidying_twice_changes_nothing(self):
		for html in (EDITOR, GOOGLE_DOCS, WORD, "Hello <b>you</b><p>x</p> tail & more", "<p>5 &lt; 6</p>"):
			once = clean_long(html)
			self.assertEqual(clean_long(once), once)

	def test_nothing_that_runs_or_points_inside_the_office_is_kept(self):
		cleaned = clean_long(
			'<p onclick="x()">Hi<script>alert(1)</script><iframe src="https://a.b"></iframe>'
			'<a href="javascript:alert(1)">js</a> <a href=" JaVaScRiPt:alert(1)">js</a> <a href="/desk/item">desk</a>'
			'<a href="data:text/html,x">d</a><img src="/private/files/a.png"><img src="data:image/png;base64,AA">'
			'<img src="https://shop.example/a.jpg" alt="A" onerror="x()"><style>p{}</style></p>'
			'<svg><script>alert(1)</script></svg><p style="background:url(javascript:x);text-align:right">R</p>'
		)
		for bad in (
			"script",
			"onclick",
			"onerror",
			"href",
			"private",
			"data:",
			"iframe",
			"svg",
			"background",
		):
			self.assertNotIn(bad, cleaned.lower())
		self.assertIn('src="https://shop.example/a.jpg"', cleaned)
		self.assertIn('<p style="text-align:right">R</p>', cleaned)
		self.assertIn(
			'<a href="https://a.b/c" rel="noopener noreferrer">x</a>',
			clean_long('<a href="https://a.b/c">x</a>'),
		)

	def test_typed_text_without_tags_is_left_alone(self):
		for text in ("Long", "5 < 6 and 7 > 3", "", None):
			self.assertEqual(clean_long(text), text or "")

	def test_the_short_one_holds_bold_and_italic_only(self):
		self.assertEqual(
			clean_short(
				'<div><p>A <b>steel</b> <a href="https://a.b">hammer</a></p><ul><li>x</li></ul></div>'
			),
			"<p>A <strong>steel</strong> hammer</p><p>x</p>",
		)
		self.assertEqual(clean_short("<p>Plain</p>"), "")

	def test_only_what_a_customer_reads_is_counted(self):
		self.assertEqual(words_of("<p>A <strong>st</strong>eel &amp; b</p><p>x</p>"), "A steel & b x")
		self.assertEqual(
			length(EDITOR), len("How to use it Fits all taps. One Deeper Middle Size Weight 10 mm 2 kg")
		)


class TestDescriptionsSaved(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		make_family("ds_tool", "Described Tool", [])
		self.product = make_model("ds_hammer", "Described hammer", family="ds_tool").name
		self.editor = make_user("ds.editor@example.com", "PIM Editor").name

	def text(self):
		return frappe.get_doc("PIM Localized Content", {"product_model": self.product, "locale": "en-GH"})

	def limit(self, **values):
		for field, value in values.items():
			frappe.db.set_single_value("PIM Settings", field, value)
		frappe.clear_document_cache("PIM Settings", "PIM Settings")
		self.addCleanup(frappe.clear_document_cache, "PIM Settings", "PIM Settings")

	def test_formatting_stays_after_saving_opening_and_saving_again(self):
		frappe.set_user(self.editor)
		page = simple.save(
			self.product, {"text": {"long_html": EDITOR, "short_html": "<p>A <b>steel</b> hammer.</p>"}}
		)
		self.assertEqual(page["text"]["long_html"], KEPT)
		self.assertEqual(page["text"]["short_html"], "<p>A <strong>steel</strong> hammer.</p>")
		self.assertEqual(page["text"]["short_description"], "A steel hammer.")
		self.assertEqual(self.text().long_description, KEPT)
		before = self.text().modified
		page = simple.save(self.product, {"text": {"long_html": KEPT}})
		self.assertEqual(self.text().long_description, KEPT)
		self.assertGreaterEqual(self.text().modified, before)

	def test_an_emptied_editor_empties_the_text(self):
		simple.save(self.product, {"text": {"long_html": EDITOR, "short_html": "<p><b>A</b></p>"}})
		empty = '<div class="ql-editor read-mode"><p><br></p></div>'
		text = simple.save(self.product, {"text": {"long_html": empty, "short_html": empty}})["text"]
		self.assertEqual((text["long_html"], text["short_html"], text["short_description"]), ("", "", ""))

	def test_whoever_writes_only_the_plain_words_takes_the_old_formatting_away(self):
		simple.save(self.product, {"text": {"short_html": "<p><b>Steel</b> hammer</p>"}})
		doc = self.text()
		doc.short_description = "Fibreglass hammer"
		doc.save()
		self.assertFalse(self.text().short_description_html)
		self.assertEqual(self.text().short_description, "Fibreglass hammer")

	def test_a_text_that_is_not_changed_stays_as_it_was(self):
		old = '<div class="ql-editor read-mode"><p style="color:red">Old <font>words</font></p></div>'
		doc = make_localized_content(self.product, title="Hammer", long_description="x")
		frappe.db.set_value(doc.doctype, doc.name, "long_description", old)
		doc = self.text()
		doc.title = "Better hammer"
		doc.save()
		self.assertEqual(self.text().long_description, old)

	def test_key_features_and_google_words_are_written_on_the_page(self):
		text = simple.save(
			self.product,
			{
				"text": {
					"features": "Steel head\n\n <b>Soft</b> grip \nSteel head",
					"seo_title": "Steel hammer",
					"meta_description": "For roofing.",
				}
			},
		)["text"]
		self.assertEqual(text["features"], ["Steel head", "Soft grip"])
		self.assertEqual((text["seo_title"], text["meta_description"]), ("Steel hammer", "For roofing."))

	def test_a_long_text_is_refused_only_where_the_settings_say_so_and_only_when_changed(self):
		long = "word " * 50
		simple.save(self.product, {"text": {"short_html": f"<p>{long}</p>"}})
		advised = [row["box"] for row in simple.product(self.product)["text"]["advice"]]
		self.assertIn("short_description", advised)
		self.limit(refuse_longer_descriptions=1)
		simple.save(self.product, {"text": {"title": "Another title"}})
		with self.assertRaises(frappe.ValidationError):
			simple.save(self.product, {"text": {"short_html": f"<p>{long} more</p>"}})
		self.limit(short_description_limit=400)
		simple.save(self.product, {"text": {"short_html": f"<p>{long} more</p>"}})

	def test_the_limits_fall_back_to_the_recommended_ones(self):
		self.limit(short_description_limit=0, long_description_limit=0)
		self.assertEqual((limits()["short"], limits()["long"], limits()["refuse"]), (220, 5000, False))
		refuse_longer(frappe._dict(short_description="x" * 900))

	def test_advice_names_the_box_and_says_what_to_do(self):
		found = advice(
			{
				"short_description": "A HAMMER MADE OF STEEL FOR ROOFING SHEETS AND BOARDS",
				"long_description": "<p>" + "word " * 200 + "</p>",
				"seo_title": "x" * 61,
				"meta_description": "x" * 161,
			},
			["y" * 151],
		)
		self.assertEqual(
			[row["box"] for row in found],
			["long_description", "short_description", "seo_title", "meta_description", "features"],
		)

	def test_the_sealed_copy_carries_the_formatted_one_only_where_there_is_one(self):
		simple.save(self.product, {"text": {"short_html": "<p>Plain</p>"}})
		self.assertNotIn("short_description_html", _content(self.text()))
		simple.save(self.product, {"text": {"short_html": "<p><b>Steel</b> hammer</p>"}})
		copy = _content(self.text())
		self.assertEqual(copy["short_description"], "Steel hammer")
		self.assertEqual(copy["short_description_html"], "<p><strong>Steel</strong> hammer</p>")

	def test_words_in_another_language_have_the_same_editors(self):
		ensure_language("fr")
		text = local_text.save(
			self.product, "fr", {"short_html": "<p>Un <b>marteau</b></p>", "long_html": EDITOR}
		)
		self.assertEqual(text["short_html"], "<p>Un <strong>marteau</strong></p>")
		self.assertEqual(text["long_html"], KEPT)
		self.assertTrue(text["short_formatted"])
