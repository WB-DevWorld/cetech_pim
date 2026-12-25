# CETECH PIM pilot: guide for staff

For the Editor, the Reviewer and the Manager. Version 0.19.0.

## What this is

The PIM is where a product gets its name, text, pictures, specifications and the ways it is sold, and where that work is checked and approved. It does not hold prices or stock; those stay in ERPNext. Nothing you do here changes the web store. The pilot ends at an approved listing and a plan the Manager can read.

## Words

| Word | Meaning | Example |
| --- | --- | --- |
| Product | What the customer sees as one thing | Azar Vinyl Matt Emulsion Paint |
| Item (SKU) | One thing on the shelf, linked to an ERPNext Item | the 4 litre bucket in Cream |
| PIM code | The item's permanent code, given by the PIM | PIM-000012 |
| Offer | One way an item is sold | 1 piece, Box of 200 |
| Store SKU | The code the store will use for an offer. One unit has the item's PIM code. A pack has a code of its own. | PIM-000012 for one piece, PIM-000013 for the box of 200 |
| Listing | An offer shown on a sales surface, in one language | Box of 200 on the web store |
| Sales surface | A place where offers are sold | the web store, the shop counter |

## Which job do you have?

Every product starts in one of three ways. Pick yours, follow its steps, and then finish the product's page as under "The short way" below.

**1. The goods are already in ERPNext** (they have a stock item).

1. **My Work > Add a product > Bring in stock items.**
2. Find them by name or code, or choose their item group. Tick only goods of the same kind.
3. Look at **What kind of product are they?** The page fills it in when the item group points to one kind. If no kind fits, do not take a wrong one: ask a PIM Manager to add it.
4. Press **Start**, then **Open it and fill in the rest**.

**2. New goods are in front of you.**

1. **My Work > Add a product > Start from photos.** Photograph the closed pack first, then the product.
2. If the page says the goods are here already, open that product and stop. If it says ERPNext has the stock item, press **Bring in this item** beside it, and the product gets that stock item.
3. Check the name and the kind, then make the product.
4. No stock item yet? Ask whoever looks after stock to add it in ERPNext, or leave the box as it is where your page says "A new stock item is made".

**3. The goods come in several colours, sizes or types.** All of them are one product with versions, not several products.

1. If ERPNext holds them as one template with variants, bring in the template as in job 1. All its versions come with it, also when your search found only one of them.
2. If not, add one product, open **Sizes, colours and stock**, tap each colour or size you sell, and choose the stock item for each.
3. A colour or size is missing from the list? A PIM Manager adds it with **Not here? Add a choice** on that page, or many at once under **Setup > Attribute**, open the attribute, **Add choices**.
4. The page says that this kind has no versions yet? A PIM Manager presses **Set up this kind for it** there, reads what will be added, and presses Yes. Then bring the goods in again.

**A version or a pack?** Another version is other goods with their own stock, such as Red and Blue. A pack is the same goods sold several at once, such as a box of 12, from the same stock.

**Something chosen wrongly?** While the product is a draft you can put it right on its page. A wrong stock item: **Change stock item** under **Sizes, colours and stock**. A wrong version: **Remove**; the stock item stays in ERPNext. A wrong kind: choose another under **Category and brand**; the page first says which details would be lost.

**Three words that look alike.** The **kind of product** decides which details are asked for. The **category** is where customers find it in our shops. **Google's category** is where Google shows it. None of them changes the item group in ERPNext.

## The short way: one page for a product

Sign in and you are on **My Work**. It shows what needs you, first things first.

1. **Add a product.** Write its name, choose what kind of product it is, add pictures if you have them, then **Save and continue**.
   Under each picture, **Words** asks for one sentence on what it shows, such as "Red claw hammer with a wooden handle". People who cannot see the picture hear it, and Google reads it. Where a PIM Manager has switched it on, **Make the backgrounds white** makes a clean copy of each photo: look at its edges, then press **Use the white one** or **Keep the photo**. It works when the product stands on one plain sheet of another colour than itself, such as a large piece of paper.
2. The product's page opens at the first part that is not done. Fill it in. It saves by itself; the top of the page says **Saved**. On a phone the black button at the foot takes you to the next thing. A green tick means the part is done. You can stop at any time and find the product again on My Work.
3. **Sizes, colours and stock:** tap every size and colour you sell, then choose the stock item for each. **Also sell in packs** adds a pack, such as a Box of 12, to every version. A product with only one version asks for its stock item and nothing else.
4. **Where it is sold:** tick the places.
   **Packed size and weight:** measure one pack as it leaves the shop, with its wrapping, and say how you know: measured, from the label, or estimated. Delivery is priced by it. Tick **The same for every version** when only the colour differs. Where a PIM Manager has switched on drawings, **Make a drawing with these sizes** puts a drawing with the measurements among the pictures; it needs sizes you measured.
   **Pictures in each shop:** every shop shows the shared pictures, so most products need nothing here. When one shop needs others, choose **Its own choice** for it and tick the pictures it shows; **Earlier** moves one forward, and the first is its main picture. **Left as the shop has them** sends nothing, so what the shop's own staff put there stays. Videos and documents are chosen in the same way. To keep a picture for one shop only, untick it under **The shared ones** and tick it for that shop. The page shows every shop with its pictures, one under the other. **Manager:** what a shop does for all its products is set on **Channels > Sales Surface**; for many products at once, tick them in the product list and choose **Actions > Pictures in a shop**. After a change to an approved product, press **Make it ready for the shops**.
   **Goes well with:** press **Add a product** and choose what a customer may also need, such as a hose and clips for a gas regulator. **Earlier** moves one forward; at most twelve. A shop shows only the ones it sells. You can leave it empty. Once the product is sent for checking or approved, only a Manager changes it, and it needs no new approval.
   **Order and versions:** press **Earlier** under a picture to move it one place forward; the main one is always first. If the product comes in several colours or sizes, press **Version** under a picture and tick what it shows, such as Red. A shop then shows that picture when a customer chooses Red. Leave it unticked for a picture that stands for all of them.
5. **Send for checking.** The product and its places go together.

**Start from photos.** On **Add a product**, press **Start from photos** when the goods are in front of you. Photograph the closed pack first, before it is opened or thrown away, then the product out of it. Take a clear photo of every side that has words or a barcode. You can stop there: the photos wait on My Work under **Photos waiting to become products**, and someone else can finish them. Where a PIM Manager has switched it on, **Record a voice note** under the photos lets you say what they do not show, such as how many came; whoever finishes the product reads or types the words under **What was said**. If the goods are already in the PIM or in ERPNext, the page shows them: open the product, or press **Bring in this item**, and do not make a second product.

**Barcode, size and weight** (only where a PIM Manager has ticked it in PIM Settings). Before the first photo, press **Scan** and hold the phone over the barcode, or type its digits. If the goods are here already, the page shows them: open that product and stop. If they are not, take the photos. Under the photos, write the length, width, height and weight of the closed pack if you have a tape and a scale, then press **Save size and weight**. Whoever finishes the product finds these figures under **Packed size and weight**, looks at them and presses Save. When you add the stock item, the barcode stands there too where that is switched on: check it against the pack.

**Photos of many products at once** (only where a PIM Manager has ticked it in PIM Settings, under Extras for Pictures and Photos). Take the photos of the whole delivery with your phone's camera, all photos of one product before the next. On **Start from photos**, press **Photos of many products at once** and choose them all. If you took the same number of each product, press that number; where that is wrong, press **New product from here** or **Join to product**. Press **Shows: the product** on a photo of the pack, so that it changes to the pack. Then press **Keep the photos**. Under **Photos waiting to become products**, check each name and kind, tick **This is right**, and press **Make products**. Each one is then an ordinary draft to finish.

**Bring in stock items.** Goods that are in ERPNext already need not be typed again. On **Add a product**, press **Bring in stock items**, choose the item group, tick those that are the same kind of product, and press **Start**. Each becomes a draft with its name, brand and picture from ERPNext, and its stock item is chosen already. An item with sizes or colours in ERPNext becomes one product with all of them. Then press **Open it and fill in the rest** and finish it as usual. If one was not started, the page says why and what to do.

**Suggestions.** Where AI is switched on, a suggestion can stand beside a box, with the photo it was read from. Compare it with the pack, then press **Use** or **Leave out**. A suggestion is never filled in without you. Some values, such as electrical ones, are for a PIM Manager.

**Manager: is the AI any good?** Open **Write-ups by AI > How Good Its Answers Are**. A low figure under **Share Used as Written** shows which kind of answer needs better photos, or should not be trusted. It counts answers, not people.

**Name and description.** The short description is one or two sentences: what it is and what it is for. The full description says how to use it, what it fits and what is in the box. Use the buttons above the box for headings, lists, bold, links and tables. You may paste from Word, Google Docs or a web page: headings, lists, tables, bold and links stay, fonts and colours do not. The line under a box counts what a customer reads. When it turns red the text is too long and a shop may cut it. Pictures go under **Pictures**, never in the words. **Key features** are three to six short lines, one on each line. **How Google shows it** is optional: leave it empty to use the title and the short description. **Manager:** the limits are in **PIM Settings > Descriptions**; tick **Refuse Longer Descriptions** there only if longer texts should not be saved at all.

**Different words for a place or a shop.** The main words are shown everywhere, so do this only when customers in one place need something different. In the words part, choose the place, shop or language under **Words for**. Fill in only what is different and leave the rest empty; under an empty box the page says what customers see instead. Then send it for checking. A PIM Manager other than you approves it. Writing the same text again with another town's name, or a list of areas, is refused, because Google treats both as spam. Where AI is switched on, it can suggest such words for many products: tick them on the product list, choose **Actions > Words for a place**, and look at each suggestion on My Work. **Manager:** switch a place on, or add one, under **Setup > Places to Write For**.

**Is it in the shop?** Once a product is approved, its page says for each shop whether it is there and, if not, what to do. A site without the store app does not show this part. When the shop has an older version than the approved one, the line says that a newer version waits.

**Stop selling this.** A PIM Reviewer or a PIM Manager opens the product and presses **Stop selling this**, for a recall or a wrong product for example, and writes why. It comes off sale online; the shop till can still sell it, and its approval stays. Look at **Is it in the shop?** afterwards: each shop says since when it is off sale, that the stop still waits, or that somebody has to take it off sale there by hand. **Sell it again** takes the stop away. A shop at WooCommerce then needs a person to publish the product there.

**Reviewer:** open a product from My Work, read it as a customer would, then **Looks right** or **Send back**. Send back asks what has to change. The next product is offered straight away. **Manager:** the same, with **Approve**, and then **Make it ready for the shops**. Under **More**, a Manager can **Give it to someone**; it then stands first on that person's My Work. To change an approved product: **Make changes**; it is checked and approved again.

**A stock item that is not in ERPNext yet:** where a PIM Manager has ticked **The PIM Makes ERPNext Items** and **Editors Too** in PIM Settings, leave the stock item box saying "A new stock item is made" and the PIM makes it. Check **What is it counted in?** first (Nos for single pieces, Meter for cable or rope), because the unit is hard to change later. If the page asks which shop or business sells it, choose that first.

**Selling price** shows only if ERPNext lets you change prices. The price goes on ERPNext's usual selling price list. How many are in stock stays in ERPNext.

**Numbers.** Write them as you are used to: 2.5 or 2,5, 1250 or 1 250. The box then shows what was understood. Only a number such as 1,250 is asked about, because it is 1250 to one person and 1.25 to another: write it again without the comma. A number below zero is taken for a temperature in degrees, and for a detail on which a PIM Manager ticked **Can Be Below Zero**. The same holds in a sheet: a line with an unclear number is named when you check the sheet. The full forms are ERPNext's own and read a comma as thousands, so use a point there.

**Someone else changed the same box.** When a colleague changed a box after you opened the page, your change of that box is not saved. The top of the page shows both, with who wrote the other one and when. Press **Keep this one** or **Use mine**. Everything else you changed is saved as usual.

If it says **Not saved**, your words are still on the page. If a message says what is wrong, correct that box; otherwise check the connection and press **Try again**. Everything below is the long way, in the full forms: use it for sheets of many products, a second language, and the boxes the short page does not have (**More > Open the full form**).

## Before anyone starts

The Items, brands and units must already be in ERPNext, and the families, attributes and categories in the PIM. They are loaded once from the import files. If something you need is not offered in a box (an Item, a brand, a unit, a family), you cannot add it yourself: ask the Manager, who asks whoever looks after ERPNext.

## Editor: enter one product

This is the long way. Use the menu on the left, under **Full Records**: Products (Product Model), Items (SKU), Ways It Is Sold (Offer), Places It Is Listed (Listing), Names and Descriptions (Localized Content).

1. **Product Model > Add a product.** The list is titled **Products**. Give the name, the family, the brand if there is one, and the category. Save. You do not type a code for the product: the PIM gives it one, and you find the product by its name.
2. **Specifications.** Open the **Details** tab of the product. In the table there, add a row for each value that is the same for every item, such as Material. The line opens as soon as you choose the attribute, so that you can enter its value. A number left empty is refused; type 0 only when the answer is 0. For a measurement, enter the number and choose the unit. Where the Manager has listed the units for a measurement, only those are offered.
3. **Pictures > Add main picture**, at the top of the product. Choose the file and upload. One step. Use the largest file you have, best at least 1500 pixels on each side: it is kept as it is, and shops get smaller copies. For the other pictures: **Pictures > Add more pictures**, where you can choose several files at once. The pictures then show on the **Pictures and Items** tab. A wrong one: **Remove** under it, or **Pictures > Replace main picture**. A picture of the packaging, of the product in use, or a drawing with measurements: **Pictures > Add pictures of another kind**, say what the pictures show, then choose the files. A manual, a datasheet, a safety data sheet or a certificate goes on the same way: **Documents and videos > Add a document**, choose its kind, then the PDF file. The documents are listed under the pictures, each with **Remove**. A document that is already on another product is not uploaded again: **Documents and videos > Use a document already in the PIM**, choose its kind and pick it. A video is not uploaded: **Documents and videos > Add a video**, and paste the web address of the video as your browser shows it, starting with https://. Pictures, documents and videos are changed only while the product is in Draft or Enrichment, as its other details are; once it is sent for review the two menus and **Remove** are gone, and so are the **+** above the list of attachments on the left and the **×** beside each file in it.
   **Proof is not a document.** Customers can see every document on a product, also the details a PDF hides, such as its author's name. A supplier's invoice, a brand's permission, a test report or vehicle papers goes under **Documents and videos > Private papers**: choose the kind of paper, add the file, and say until when it is valid. Managers and Reviewers see all of them, you see your own. Never add a copy of a person's ID: write in the note who looked at it, and when. If customers could see the file before, a copy may still be public: tell a PIM Manager, who takes it down in the store app under **Picture Copies**. A picture that shows where to measure or which size to order is a **Size Guide**, under **Pictures > Add pictures of another kind**.
4. **Localized Content > Add.** Title, short description and long description, in English (en-GH). **Web Path** is the end of the product's address on the shop, such as silverine-surface-pump; leave it empty until it is chosen. Once the product is sent for review its text cannot be changed until it comes back to you: the Reviewer is reading it.
5. **Items.** For a product with several items, open the product and use **Items > Add several items**: one line for each item, with its ERPNext Item and what it differs by, and an offer name such as "1 bucket" to get the one-unit offer for each. Items saved without an offer name have no offer and cannot be listed; the page says so, and **Items > Add an offer to each item** gives every item without one an offer of one unit, with the name you give. A Manager on a site where the PIM makes ERPNext Items (see "Manager" below) can leave ERPNext Item empty on a line, and the PIM makes it. For a single item, or to correct one: **SKU > Add**, once for each item. Pick the product and the ERPNext Item (type part of its code). If the form says items of this product differ by something, such as Size and Colour, add one row for each in Variant Values. Save. The item now shows its PIM code.
6. **Sellable Offer > Add**, once for each way the item is sold. Give it an **Offer Name**, such as 1 piece or Box of 200. One piece: quantity 1. A pack: the quantity in it, and a Pack Unit such as Box. Save, and read the Store SKU it was given. A pack gets a code of its own. The code does not say what is in the pack; the offer does.
7. **Listings.** On the product, **Items > Add listings for all offers** makes a listing for every offer on each sales surface you choose. Choose more than one when the product is sold in more than one place, such as the web store and the shop counter. Each sales surface is shown with the name of its store under it: Retail is on the CETECH online shop, Retail (staging) on the staging shop. Or **Listing > Add**, once for each offer: the offer, the sales surface, the language and the audience.
   **Where it is not sold.** On the product's **Selling** tab, leave **Where It Is Sold** empty to sell it wherever it has a listing. Tick **Not Sold Online** for goods sold only in person (**Stop selling this** on the product's page ticks it too), or add a row under **Not Sold On** for a sales surface it may not be sold on, such as the Matlao app, with the reason. To keep all of one business's goods off a sales surface, a PIM Manager adds the business, with the reason, under **Businesses Whose Goods Are Not Sold Here** on the sales surface. The listings there then show Not Ready and the store app stops sending it there; no new approval is needed, and removing the row puts it back.
8. **Send it for review.** On the product: Actions > Begin Enrichment, then Actions > Submit for Review. Then the same on each listing. If it is refused as not ready, the message lists what is still needed. The panel at the top of the product also says when it is not ready yet; the list of what is missing, and of warnings, is under Catalogue Health, on the product's Checking tab.

The panel at the top of the product tells you what is still missing. You can only submit when it says the product is ready.

## Editor: products taken in from the shop

Products brought in from the shop by a Manager (the store app's **Take in as imported**) are drafts with the shop's own name, text, pictures and choices. They say **Imported: Imported, not yet refined** on the product, and the product list can be filtered on **Imported**. Work on them as on any draft: check the name, the family and category, the brand, the specifications and the items, and correct the text. The panel at the top of such a product says where and when it was taken in, and what to check before you send it for review. What the shop wrote that the PIM could not read (a value without a unit, a brand or a category it does not know) is listed for the Manager in the store app's **Intake Exceptions**, with the reason. When you send the product for review the mark becomes **Refined after import**. Each item is linked to the ERPNext Item that already had the shop's code for it; where there was none, the PIM made the Item.

## Editor: many products from one sheet

In the Product Model list, the menu (three dots, top right) has **Import products from a sheet**.

1. Choose the family and press **Download the sheet for this family**. Open it in Excel. It is an Excel file whose cells are all text, so Excel leaves what you type as you typed it: 000123 stays 000123, and 10-12 does not become a date. Its second sheet, **How to fill it**, has the notes of the dialog.
2. Fill one line for each way an item is sold: the product's name on its first line, the ERPNext Item, what the item differs by (size, colour), and the offer (name, quantity, pack unit). The dialog lists what each column accepts. A date is written year-month-day (2026-11-19). Several choices in one cell have a semicolon between them (Wood; Metal). A link to another record (a Brand, a Country) is written by that record's name. For a Manager on a site where the PIM makes ERPNext Items, the ERPNext Item cell can stay empty: the PIM makes the Item, and two lines that differ only in how the item is sold are one item.
3. Save, upload the sheet in the dialog, and press **Check the sheet**. Nothing is saved by a check. It lists what would be created and every line with a mistake. A sheet of more than 150 lines (2000 at most) is checked, and later imported, in the background: the dialog shows how far it is. You can close it and go on working; the report is there when you open **Import products from a sheet** again. A report on more than 20 products lists only the ones that need your attention.
4. When the report is as you want it, press **Import**. Products come in as drafts, ready for pictures, text and review. A product with a mistake on any line is left out whole; correct the sheet and import it again. What is already there is not added twice: a product is found by its name, so keep the name as it is in the PIM when you add items to it.
5. To correct products that are already in the PIM, many at a time: download the family (see below), change the cells in Excel, upload the sheet and tick **Also change products that are already in the PIM** before you check it. The check lists every change with what the value was before. Brand, manufacturer model, category, title, short description and the specifications can be changed this way (a short description changed in a sheet is plain words, so its bold and italic go); an empty cell changes nothing; the product's name and its items are not changed. A product that has been reviewed or approved is left out until a Manager reopens it.

The same menu has **Download products as a sheet**, for everyone who may read products. Choose the family: you get an Excel file of its products with the same headings, one line for each way an item is sold. Use it to read a family through, or add lines to it and import it. What is switched off is left out.

## Reviewer: check and pass it on

**Catalogue Numbers**, in the menu under Review, shows how many products and listings are ready for review. Click a number to open the list. Open each record and read it as a customer would. Then use **Actions > Mark Reviewed**, or **Actions > Request Changes** to send it back to the Editor. Request Changes asks what has to change: write what is wrong and what you expect, then **Send back**. The Editor reads it at the top of the record. A listing is reviewed on its own, apart from its product: when you have marked a product reviewed, its page tells you if listings of it are still waiting for review, with a link to them.

## Manager: approve and look at the plan

Once, before the first listing can be made: in the menu on the left, under Channels, fill in three short forms in this order. **External System** (the kind of store, such as WooCommerce), then **External Instance** (the store itself), then **Sales Surface** (the place where offers are sold, with at least one audience). On External System, choose the kind of store under System Code; the list holds the kinds the store app works with. The other two ask only for a name: the PIM gives each its code. Saving them connects to nothing.

1. **Catalogue Numbers** shows what is waiting for approval. Approve the product first, then its listings: **Actions > Approve**.
2. Prepare the sealed copy of each approved listing. Several at once: in the **Listing** list, tick the approved listings and choose **Actions > Prepare catalogue snapshots**. The answer says how many sealed copies were prepared and names any listing that was left out, with the reason. One at a time: on the listing, in the menu (three dots, top right), **Local preparation > Prepare catalogue snapshot**; the page that opens is the sealed copy of what was approved. A store plan needs the sealed copy of every listing in it.
3. On the apps screen, open **CETECH Commerce Bridge**. This is the store app; plans for a store are made there, not in the PIM. It opens on an overview. In the menu, **Store plans > Store Profiles**, then **Add PIM WooCommerce Publication Profile**. Choose the External Instance (the store), the Sales Surface and the product. The Language box starts at the catalogue's language. In the Topology box choose Simple for one listing, Variable for several. Then **Add row** once for each listing; only this product's listings are offered. Save. The profile is then called after its product and its sales surface.
4. **Publication > Capture plan for review.** Read the plan: the name, the choices the customer will get, and the Store SKU of each. Blockers must be zero. On the plan a unit is written out in full, such as 4 Litre, because customers choose from it. Inside the PIM, titles keep the short form, 4 L.

Nothing is sent anywhere by any of these steps.

Where the Item for an item is not in ERPNext yet, a Manager can have the PIM make it, once PIM Settings has **The PIM Makes ERPNext Items** ticked under ERPNext Items. On a new SKU, leave the ERPNext Item empty, choose the stock unit if it is not the usual one, and save. The Item gets the item's PIM code as its code and goes in the ERPNext item group of the product's family (the box ERPNext Item Group on the family; the Manager picks it there, and only groups with no groups under them are offered). It has no price, cost or stock; those are entered in ERPNext by whoever does that work. An Editor still picks an Item, or asks the Manager.

**Every Item needs its shop's or business's cost centre**, once a Manager ticks **Every Item Needs a Shop or Business Cost Centre** in PIM Settings under ERPNext Items. ERPNext then saves no Item, new or changed, until a row under **Item Defaults** names its company and, as **Selling Cost Center**, its shop (such as Paint Shop) or business (such as Matlao): not a group, and not the company's own default cost centre, unless the company has no shops of its own (such as KingSales): then its default is the one to use, and an Item the PIM makes for its goods gets it by itself. An Item can always be switched off. Fill in the existing Items first. An Item the PIM makes gets its cost centre by itself: a Manager chooses **Shop or Business Cost Centre** once on each family, and a product that belongs to another shop or business names its own, under Owning Business. The family's is not used for goods owned by another company than the shop's. While the rule is ticked and none is chosen, the PIM does not make the Item, and the item's form says so.

**The shop's whole catalogue into the PIM** (store app, Manager): on the shop's **Store Connection**, **Bringing in > Take in as imported** makes every product brought in from the shop a draft product in the PIM, marked Imported, not yet refined, a batch at a time in the background. Only lines of **The Map** you have confirmed are used: a product whose category is not mapped to a PIM family yet waits, and is taken in by the next run once you confirm the line. The **Take-In Run** page shows the numbers as they grow; **Intake Exceptions** lists, one line each, what could not be read and why; when you have put one right, tick it and choose **Actions > Dealt with**. Each batch can be undone on its own page until one of its products is sent for review. Running it again makes nothing twice; a product the shop has changed since is listed, not overwritten.

**A file of products for Google** (store app, Manager): in the store app's menu, **Channels > Product Feeds > Add**. Only a PIM Manager or a System Manager sees a feed, because its file carries prices. Choose the sales surface and the language of the listings that go in, the ERPNext price list the shop's prices come from, and the warehouses whose stock counts, then save. **Make the file** puts the approved listings into a file in Google's format and checks it against Google's rules. The feed then gives the file to download, in two forms, and one line for each listing: in the file, in it with problems, or left out, with the reason and what to do. A listing is left out when it is not approved as it is now, when its sealed copy is missing or out of date (prepare it again), or when it has no price for today, no title, no description, no web path, or no main picture that anyone may open. Its Google category goes in only once confirmed. While **Only Products the Shop Has** is ticked, as it is to start with, a product goes in only once the PIM knows its page on the shop. Nothing is sent to Google: a person downloads the file and gives it to Google.

An approved product or listing cannot be deleted, so who sent, reviewed and approved it is kept. To take a product off sale now, press **Stop selling this** on its page. To take it out of use for good, **Actions > Reopen**, then on a product set Lifecycle Status to Discontinued or Archived, or on a listing untick Enabled. Discontinued and Archived also take the product off sale online at once, before it is approved again; the shop till can still sell what is left. What was never approved can still be deleted.

## A new kind of product, ready made

For a PIM Manager, on **Product Families**: press **Ready-made kinds**.

1. Type what you sell, such as drill, rice, wig or phone, and press the kind that fits.
2. Read what staff will be asked: what must be filled in, what versions can differ by, and what is good to have. Tick **We also sell these used or refurbished** where that is so.
3. Press **Add this kind**. Its family opens. Change what does not suit you, and choose the **ERPNext Item Group** and the **Shop or Business Cost Centre**, which the list cannot know.

Specifications you already have are used again. If one is set up differently here, the page says that it is left out. Where a note speaks of the law, ask whoever is responsible: the PIM reminds and does not decide.

The ready-made list grows, and a family you added is never changed by it. To see what is new, open the family and press **Compare with the newest list**: it shows what the newest list also asks for, and what it no longer asks. Nothing changes until you change the family yourself. A family added before the PIM kept the date of its list has no such button.

**Is It Fragile?, Does It Contain a Lithium Battery?, Is It Flammable?** are on the family under **Stock and Delivery**, and on a pack's **Packed Size and Weight** under **Handling**. Choose Yes or No only when somebody has looked. Leave the box empty when nobody has: an empty box never counts as No. A Yes on the family holds for every pack. For one pack, a Reviewer or Manager answers for battery and flammable.

## Example products, for showing or trying

For a PIM Manager, in the Product Model list, menu (three dots): **Example products**.

- **Load example products** puts in two small draft products (work gloves in three sizes; heavy duty gloves sold by the pair and by the box). Their codes start at PIM-990001, so real codes are not touched. Use them to show the PIM or to try a step.
- **Remove example products** takes them out again, with everything made from them: listings, snapshots, and the store profiles and captured plans made on them in the store app. If a real product was put in the example family or category, the removal says so and removes nothing; move that product first.
- The first time, the dialog asks for four example Items in ERPNext and gives the file for them. Whoever looks after ERPNext loads it once.
- In the import dialog, every family's sheet also comes with two made-up lines that show how a filled sheet looks.

## Google category

Every product is given a category from Google's own list of product categories (5,595 of them, in English and in French), for a Google product feed. Choose the most exact one there is: not **Tools** but **Manual Hammers**. Only a confirmed Google category goes into the catalogue snapshot.

- **Editor or Manager, on the product's page** (My Work, part **Category and brand**, **Google's category**): a suggested one shows **Suggested, please check**. Press **Yes, use it**, or **Choose another one**. The window that opens has suggestions, a search in English or French, and **Look through the list**, one level at a time. A category with a number, such as **Drills (5)**, holds others and opens; one with **Use this one** is chosen by pressing it, in your name.
- **When none fits:** open the closest heading in the list and press **None of these fits**. Say whether it belongs under that heading, or whether nothing in Google's list fits, and write in a few words what the product is. A PIM Manager checks a broad one. You can carry on: neither holds up checking, approval or sale.
- **Manager:** broad ones wait under **My Work > Google categories for you to decide**, with the reason. **Confirm** it, **Choose a better one**, or **Send back** with a word on what to choose instead. You can do this at any time, also when the product is approved. Below them the same page lists what is worth a look now and then: broad ones with no reason from before this rule, those no longer in Google's list, and products for which no category fits.
- **Manager:** give each category its Google category once, under **Setup > Category**, button **Choose Google category**. This is the category map: a product whose primary category has one is given it as a proposal. Only an exact category can be given there; leave it empty where the products differ. In the product list, the menu entry **Propose Google categories from the category map** does the same for every product that has none yet.
- **On the full form** the same window opens with **Choose Google category**, and **Confirm Google category** confirms a proposal. For several products at once, tick them in the product list and choose **Actions > Confirm Google categories**; broad ones are left out, because each reason has to be read.
- Choosing or confirming an exact category is a change of the product, like a change of its brand: do it while the product is in Draft or Enrichment. On a product that is with the Reviewer or approved, it needs Reopen first, and the product is reviewed again.
- **Our own categories follow the same rule:** a product is put in a category, not in a group of categories.
- **Catalogue Health** counts each case apart: in an exact category, none yet, proposed, broad, no category fits, taken out of Google's list. Its filter **Google Category** lists them.
- The Reviewer sees the Google category and does not confirm it.
- **Google's whole list** is under **Setup > Google Category**, for anyone in the PIM: search it by its path in English or in French and open a category to read it. Nobody changes it; it is Google's.

## A second language

Product text can be held in more than one language. French (`fr`, Français) is the PIM's second language, beside Ghana English; it is ready to use and nothing has to be switched on. English stays the only language every product must have.

- **Editor:** on the product, under Content, add a second **Localized Content** and choose the language (type `fr` or Français). Title, descriptions and benefits are written again in that language. French text is reviewed and approved with the product, exactly as English is: it keeps still while the product is with the Reviewer or waiting for approval, and a change after approval makes the approval out of date.
- **Editor:** a listing is in one language. **Items > Add listings for all offers** asks for the language; a listing in French takes the French text. English text is never used in its place: a French listing without French text says what is missing.
- **Manager:** to make a language compulsory for every product, add it in **PIM Settings > Required Languages**. Every product without text in it then shows as incomplete. **Main Language** is the language a new listing or a new text starts in; it is always one of the Required Languages.
- **Names in another language.** The names of specifications, of their groups (Electrical) and choices (Colour: Cream), of units and of offers can be written in French too. On the specification, the group, the choice, the unit or the offer, press **Names in other languages**, then add one: under Name Of choose Specification, Group of specifications, Choice, Unit or Offer, choose the language (fr for French) and write the name as a customer should read it (Tension for Voltage, Rouge for Red). The list is also under **Setup > Name in Another Language**. Opened from the button, it shows only that record's names, with the record's name in the Record filter; when there is none yet it says so, and **Add a name in another language** starts one with the record and French filled in. A listing in French uses them; where none is written it uses the English name, and the panel at the top of the listing says which names stay in English.
- **Who writes them:** a Manager for specifications, choices and units, as for their English names; an Editor or a Manager for an offer. A new French name of an offer makes the approval of that offer's French listings out of date, as a new English name does for all its listings: the form says so before you save, and a message after saving names each approved listing that now needs review and approval again; the other names reach the next catalogue snapshot without a new approval.
- Not translated: the pack words of an offer (Box, Carton and so on).

## Write-ups by AI, from evidence

The rule: evidence, then what was read from it, then a proposal, then a person's acceptance, then review and approval as usual. The AI provider is never the authority for a product fact. What the evidence does not say stays empty and is listed as a question.

- Where to find it: the PIM menu, section **Write-ups by AI** (also a card on the home page): **Proposals**, **Runs** and, for a Manager, **AI Settings**.
- **Manager, once:** **AI Settings** (the page PIM AI Settings): the provider (Anthropic or OpenAI), the model, the key, the two prices from the provider's price page, a spending limit per month and a limit per run, then **Switched On**. It starts switched off, and nothing is sent while it is off; the top of the page says Switched on or Switched off. **Spent This Month** shows what the month's runs cost, and the table under it shows what it was spent on. After saving, press **Check the key**: it asks the provider one short question and says whether the key and the model work, or what is wrong.
- **When the provider is busy** or the account there is out of credit, nothing has to be started again. The run shows **Waiting for the provider** and carries on by itself, for up to two days.
- **Editor or Manager:** **Setup > What People Search For** holds what people really type when they look for goods. **Paste many** takes them from a sheet, one on each line, with the language, the country and where they were read. The AI uses the ones that fit the product. Add only phrases you have read somewhere, never guesses.
- **Editor:** on the product, **Write-up > Evidence**. **Add the product's pictures and documents** puts each of its pictures and PDFs in the list; **Add a note** takes what the label, the box or the manual says (leave prices out). The shop's present text arrives by itself when a product is taken in from the shop. Untick a row to leave it out. Only ticked rows are sent; never a price, a cost, stock or a customer. A Reviewer opens the same window to read it, without its buttons; an empty one says that a PIM Editor or Manager adds the evidence.
- **Editor:** **Write-up > Write a proposal**. While write-ups are switched off it says so and asks nothing. It runs in the background; within a minute or two it is listed under **Write-up > Proposals**. From the product list, tick several products and choose **Actions > Write proposals** (at most 100 at once). A run stops by itself before a limit would be passed and says so on its page (**Runs**, which says No write-up run yet until the first one).
- **Editor:** open the proposal. Each value shows what is proposed, what the product holds now, and the evidence it came from. A long description is shown formatted, as on the product. **Accept** puts it on the product as ordinary draft content; **Change** puts your version on (a long description in a text editor, as on the product; the other texts as plain text); **Refuse** puts nothing on. If the server refuses your change, the window stays open with your text. Questions at the bottom are what the evidence did not say: find the answer and enter it by hand.
- **Manager:** a value marked **For a specialist** (an electrical rating, chemicals, safety, a certificate or approval) is accepted only by a Manager, with a note saying where it was read. An Editor may refuse it. The same text in the other language is marked too: French text of a safety product needs a Manager as its English does. Your own text in **Change** is checked the same way: if it names a rating, for example "18 V", the message says "Your text names an electrical rating (18 V), so a PIM Manager has to accept it, with a note. Take "18 V" out of your text, or ask a PIM Manager to accept it."
- Text cannot be accepted while the product waits for review or approval, and specifications only in Draft or Enrichment. The proposal says so and what to do.
- **Write-up > Cleaned copies of the pictures:** **Make cleaned copies** sets each picture on a white square of 1200 pixels (the size is in AI Settings). The background itself is not removed, and the window says so. **Accept the copy** puts it in the original's place; the original is kept. Like the pictures themselves, copies are made and accepted only while the product is in Draft or Enrichment. Making copies sends nothing out.
- The prompt follows the reviews of 7 and 8 November: no fixed word counts, no blog post, no logo on a picture, Ghana English spelling, units in full where they matter for buying. Frank can change these.

## Lowest selling prices (ItemProduct Pricing)

This part is for buying, pricing and accounts staff, not catalogue staff. It lives in ERPNext's Item screen.

- **Administrator, once per business:** open Pricing Policy, choose the company, and set the minimum margins (any sale, wholesale, retail), how a margin is counted (added on top of cost: 30% on 100 gives 130; or a share of the selling price: 100 gives 142.86), any extra cost, the rounding, and the price lists with "Prices Include VAT" ticked for the till's list. A policy for an item group comes before the company's general one. The Example box shows what a cost of 100 becomes. A policy follows the business that **owns** the goods (Owning business on the Item), not the shop that sells them; if that business owns no Item, saving says so.
- **Who sees it:** only a Pricing Approver, Accounts Manager, Purchase Manager or System Manager sees the Pricing section of the Item (on its Inventory tab) and the cost, margin and working on a Price Floor. Sales staff see the lowest price only. Till staff and ordinary Item editors do not see the cost and cannot change it.
- **Buying staff (Purchase Manager):** on the Item, enter the **Landed Cost** of one stock unit (price paid plus freight, duty and clearing) and save. Under Lowest Selling Prices you see the floor of each price list, with VAT where the list includes it, and how it was worked out. Press **Use as the price** to make the floor the price, or enter a higher price on the Item Price.
- **Cost from purchases:** when ItemProduct Pricing Settings takes the cost from purchases, you need not type it: each purchase receipt (and landed cost voucher for freight, duty and clearing) of the owning business sets it. An Item never bought yet uses the typed Landed Cost. See the record Purchase Cost.
- **Below the floor:** ItemProduct Pricing Settings says what happens: Do nothing, Warn, or Refuse. With Refuse, a price, quotation, order, invoice or till sale below the floor is not saved. To sell lower, save a **Price Floor Exception** (Item, price list or every list, lowest price before VAT, until when, why) and ask a **Pricing Approver** to submit it.

## When something stops you

| What you see | What it means and what to do |
| --- | --- |
| The product is "Not Ready" | Read the list under it. Each line names what is missing and where to enter it. |
| "ERPNext Item ... is already item ... of the product ..." | That Item already belongs to the item and product the message names. Open that product, or choose another Item. |
| "Item ... of this product already has ..." | Two items of one product cannot have the same values. The message names the other item by its PIM code. Correct one of the two. |
| "This item is already offered as this pack" | That pack of the item already has an offer, named in the message. Use it. For a better name, rename that offer. |
| The item or the quantity of an offer will not change | A listing of that offer was approved, so what its Store SKU stands for is fixed. Create a new offer for the different pack and disable the old one. The name and the pack unit can still be changed. |
| "This product is at the stage Ready for Review, so its text cannot be changed now ..." | Someone is reading the product for review or approval. Ask for it to be sent back with Actions > Request Changes on the product: the Reviewer does it while it waits for review, the Manager once it is reviewed. Change the text, and send it for review again. |
| "This listing is not approved, or it was changed after it was approved ..." | A catalogue snapshot is made of an approved listing only. Send the listing for review, have it reviewed and approved, then prepare it. The same sentence about the product means the product has to be approved again first. |
| "This listing is waiting for review or approval ..." | The listing has been sent for review already. A Reviewer marks it reviewed and a Manager approves it; then prepare it. |
| "Reopen this record to Enrichment before changing reviewed information." | The product has been reviewed or approved, so it cannot be changed, on its page or from a sheet. A Manager reopens it (Actions > Reopen); it then needs review and approval again. |
| "Your login may not ..." | Your login does not have the role for that step. Ask the Manager. |
| "You sent this for review yourself ..." | The person who submits a record cannot review or approve it. Someone else has to. |
| An approved record shows "Approved, then changed" | Something was changed after approval. The Manager uses Actions > Reopen, and it goes through review again. |
| A listing shows "Product approval stale" | Its product needs approval again first. |
| The plan will not capture | The message names the listings. Prepare each one again, then capture. |
| "Another transaction is blocking this one" | Two people saved at the same moment. Save again. |
| Several rows ticked in a list, but no review step offered | The ticked rows are in different stages; a notice names them. The review steps (Submit for Review, Mark Reviewed, Approve) work only on rows of one stage. Other actions, such as Prepare catalogue snapshots, work on rows of any stage. |
| "... is below its floor of ..." | The price is under the lowest price its pricing policy allows. Use a price at or above the floor, or ask a Pricing Approver to approve a lower price (Price Floor Exception). |
| A yellow warning says the manufacturer model is missing | Enter it, or tick Has No Manufacturer Model if the maker gives none (loose screws, hose by the yard). |

## Who to ask

- Something is missing from a box, or a setting needs changing: the Manager.
- An Item, brand or unit is missing: whoever looks after ERPNext.
- The screen shows an error you cannot read: note what you were doing and tell the Manager.
