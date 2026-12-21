=======================================================================
Report Layout Designer - Letterhead, Header, Footer and Page Numbers
=======================================================================

Design the header and footer of the documents Odoo prints (invoices, quotations, orders, delivery
slips, payment receipts...) without code, with a live preview.

Features
========

* A new entry in Odoo's layout list: Designed layout. Every report printed with the company
  layout follows; no report is changed.
* Header and footer bands with their own height, each in one of four modes: designed (left, center
  and right columns with text and dynamic fields), image (a letterhead image: full width, fitted
  or filling the band), Odoo style (keep the header or footer of an Odoo layout) or blank space for
  pre-printed paper.
* Dynamic fields: pick a field of the document, the company or the user printing and paste its
  code, e.g. ``{{object.name}}`` or ``{{company.phone}}``; plus company logo, print date, page
  number and number of pages. Values are printed as plain text, only from fields the person
  printing may read; nothing is evaluated.
* Page numbers: Page 1 of 3, 1 / 3, Page 1, - 1 - or your own text, left, center or right of the
  header or the footer, on the first page or not. Each document counts its own pages, also when
  several documents are printed together.
* First page: its own header and footer (image, text or blank). Last page: a block printed once at
  the end of each document (terms, bank details, signature).
* Background: an image or a PDF page (letterhead paper) under every page or the first one.
* Watermarks with a condition: e.g. DRAFT on draft invoices, PAID on paid ones, COPY...
* Margins follow the bands: the body never runs under the header or the footer. Each layout has
  its own paper format (size, orientation); a report with its own paper format keeps its size.
* A layout per report: choose the reports of a layout on the layout (a counter shows them), or
  the layout on the report (Settings > Technical > Reports). Each company chooses its own.
* Conditions: a layout for the documents of a type that match a condition, optionally only for
  some reports. Example: Sales Order, Customer > Country = India.
* Which layout prints a document, first match:

  #. a condition of a layout that the document matches (in their order), checked with the
     access rights of the person printing;
  #. the layout of the report;
  #. the default layout of the company, when the company prints with the designed layout;
  #. else the Odoo layout of the company.

  Each document of a print gets its own layout and its own page numbers.
* Header and footer styles: font, text and background colours, line colour and width, accent bars.
* Fonts: the report fonts of Odoo (Lato, Roboto, Open Sans, Montserrat, Oswald, Raleway, Tajawal,
  Noto Sans Mono) for the header and footer and for the document body.
* Body look per layout: primary and secondary colours and the table design (Light, Boxed, Bold,
  Striped, Bubble, Column, Compact); empty fields keep the company settings of Document Layout.
  "Use the logo colours" fills the colours from the company logo.
* The address, tagline and footer text of Document Layout as placeholders, and a button in
  Document Layout to open the designer when Designed layout is chosen.
* A gallery of 20 ready-made designs to start from: classic, modern band, corporate, centered logo,
  elegant serif, colour block, side accent, minimal, boxed, letterhead images, pre-printed paper,
  bank details footer, invoice with QR codes, professional services, clinic, construction, restaurant,
  school, right to left (Arabic).
* QR codes in the header or footer: the document reference or the company website.
* Export a layout as a file and import it in another company or database.
* Option per layout: also for internal (technical) reports.
* Header, footer and last page texts are translatable: printed in the language of the document.
* Nothing changes for a company that keeps an Odoo layout, unless a condition or a report chooses
  a layout. Uninstalling puts each company back on the layout it had before.
* Demo data: ten layouts from the designs, a condition example (sales orders of customers in
  India) and a report example (delivery slips); the company keeps its Odoo layout.

Usage
=====

#. Go to Settings > Users & Companies > Report Layouts (or Settings, Document Layout, Report
   Layout Designer) and click New: pick one of the ready-made designs in the gallery (or Blank).
#. Adjust the header, the footer and the other options: the preview on the right shows a real
   document (choose the report and the document). Print test PDF shows the exact pages.
#. Click Use for the company documents: the company prints with the designed layout. Or add
   reports and conditions in the Reports & Conditions tab to use the layout for some documents only.

Support
=======

Odoo Mates, odoomates@gmail.com
