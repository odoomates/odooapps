============
File Preview
============

Open files inside Odoo, without downloading them.

Where
=====

* Files of the chatter, with a picture of their first page
* File fields and lists of files on forms
* Image fields, at their full size
* Beside a form: the button next to the paper clip of the chatter shows the files of the record beside it, from a
  width of 1200 pixels. Each user chooses it for each kind of document.

Files
=====

* Word, Excel, PowerPoint, OpenDocument, CSV and RTF, also DOC, XLS and PPT
* E-mails (EML, MSG) with their attachments, and ZIP archives with the files in them
* HEIC photos, TIFF scans and DXF drawings
* Text, Markdown and source code

Each file has a search, a zoom and a print button. Excel files have their sheets.

Exact layout
============

The files are shown by the browser and are not sent to an outside service. When LibreOffice is installed on the server,
office files are also offered as a PDF with their exact layout, made in the background. Without it, DOC and PPT files
show their text only.

Settings
========

In *Settings > General Settings > File Preview*: the kinds of files, the thumbnails, the largest file and the exact
layout.

Limits
======

Files are read only. Files with a password, and DWG and binary DXF drawings, are not shown.

Libraries
=========

The libraries in ``static/lib`` keep their own licences, next to each of them: docx-preview and SheetJS (Apache 2.0),
JSZip, marked, UTIF, pptx-to-html and dxf-parser (MIT), heic-to (LGPL-3).
