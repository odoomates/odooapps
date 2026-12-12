=======================
Qatar - Cheque Printing
=======================

A ready Qatari cheque layout on the configurable cheque formats of Odoo Mates
(``om_account_check_printing``), on top of the Qatari localization of Odoo
Community (``l10n_qa``). Built on Odoo Community, no Enterprise module needed.

* **Qatar Cheque Leaf, Arabic and English (178 x 82 mm)**: the date, the
  payee, the amount in figures between stars, the amount in words in English
  and in Arabic on two lines each, and the A/C Payee Only crossing.
* **Amount in words in Arabic**, written by the module (no Arabic language
  needed): the riyal and the dirham take the form the number asks for, as on
  Qatari cheques: ريال قطري واحد, ريالان قطريان, ثلاثة ريالات قطرية, أحد عشر
  ريالاً قطرياً, مائة ريال قطري, مائتا ريال قطري, ألفا ريال قطري, between
  فقط and لا غير.
* **Amount in words in English**: Twelve Thousand Three Hundred and
  Forty-Five Qatari Riyals and Sixty-Seven Dirhams Only, or the dirhams as a
  fraction (and 67/100).
* **Right to left**: a printed field can be written from right to left, as the
  Arabic words: the text starts at the right edge and the stars fill the rest
  of the box to the left.

The option **Qatari Riyals in Arabic and English** of a cheque format turns
the two words fields to the Qatari wording for amounts in QAR; other
currencies keep the words of the format.

Set up
======

1. Accounting > Configuration > Invoicing > Cheque Formats: open **Qatar Cheque Leaf,
   Arabic and English**, print a test on plain paper, hold it against a cheque
   of your bank and move the fields (millimetres from the top left corner).
2. On the bank journal, choose the format in Cheque Format. A journal without
   a format keeps printing on the Gulf Cheque Leaf as before.

The PDF needs a font with Arabic letters on the server (DejaVu Sans, Noto
Sans Arabic...), as most Linux servers have.

Limits
======

* The size and the positions are those of a common leaf: they differ by bank
  (QNB, Commercial Bank, Doha Bank, QIB, Dukhan Bank...) and are not confirmed
  by the banks. Bank-specific layouts come with samples.
* The MICR line is the bank's: nothing is printed in the MICR band.

Dependencies
============

* ``om_account_check_printing``: the configurable cheque formats.
* ``l10n_qa``: the Qatari localization of Odoo Community.

Credits
=======

Odoo Mates, odoomates@gmail.com
