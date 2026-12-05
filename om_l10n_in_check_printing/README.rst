===================================
India - CTS-2010 Cheque Printing
===================================

Indian cheques on the configurable cheque formats of Odoo Mates Cheque
Printing (``om_account_check_printing``), for companies on the Indian
localization (``l10n_in``):

* **CTS-2010 layouts** ready to use: a generic CTS-2010 cheque leaf
  (8 x 3.67 inches, 203.2 x 93.2 mm) and one per bank: State Bank of India,
  HDFC Bank, ICICI Bank, Axis Bank, Kotak Mahindra Bank, Federal Bank, Canara
  Bank, Bank of Baroda, Punjab National Bank and Union Bank of India, plus a
  CTS-2010 cheque on top of an A4 voucher with a payment stub.
* **Date in boxes**: DDMMYYYY, each digit centred in its box (box width in
  millimetres on the printed field).
* **Amount in words, Indian system**: thousands, lakhs and crores, with the
  paise: *Rupees One Lakh Twenty Thousand and Fifty Paise Only*. The word
  Rupees can be left out when the cheque prints it.
* **Amount in figures, Indian grouping**: ``**1,20,000.00**``.
* **Amount in words on two lines**: the first line starts after the word
  Rupees printed on the cheque (first line indent), the second at the left.
* **Crossing per payment**: A/c Payee, Not Negotiable, both, or none, printed
  between two lines at the top left; the default comes from the cheque format.
* **"or bearer"**: an order cheque strikes the words OR BEARER, a bearer
  cheque keeps them; per payment, the default from the cheque format.
* **MICR band kept blank**: on a CTS-2010 format nothing can be placed in the
  bottom 5/8 inch of the cheque and the MICR line is not printed (the bank
  prints it).
* **Validity on the stub**: a cheque is valid for 3 months from its date; the
  stub tells until when it can be presented.
* **Cheque register**: number, date, payee, amount, valid until and status
  (issued, cleared by the bank, stale after 3 months, void), on screen and in
  PDF.
* **Positive Pay file**: the cheques of Rs 50,000 and above (the amount can be
  changed) in Excel or CSV with the account number, cheque number, date, amount
  and payee, to upload on the Positive Pay page of the bank. Cheques already
  sent are left out of the next file.

The layouts are records of the cheque formats: every position is in
millimetres from the top left corner and can be changed. Each bank prints its
cheques with small differences: print a test on plain paper, hold it against a
cheque of your book and use *Move Right* / *Move Down* (calibration offset of
the whole cheque) or move a field.

A bank journal without a cheque format takes the format of its bank, found by
the bank code of the IFSC (the first four letters, e.g. ``SBIN``) set as the
Clearing Number of the bank account of the journal, else the generic CTS-2010
format.

Not confirmed
=============

* The positions of the per-bank layouts follow the usual CTS-2010 leaf and are
  not confirmed by the banks: calibrate them with a test print.
* The width of the date boxes (5 mm) and the place of the word Rupees on the
  cheque differ by printer of the cheque book.
* The columns of the Positive Pay file are the details asked by the RBI for the
  Positive Pay System; each bank has its own upload template, which may want
  other column names or an order of its own.
* The last day of validity is taken as the day before the same date three
  months later (a cheque of 5 December is presented by 4 March).

Usage
=====

1. Install the module; the CTS-2010 formats appear in Invoicing >
   Configuration > Cheque Formats.
2. On the bank journal choose *Configurable Cheque Format* as cheque layout and
   the format of your bank (or leave it empty to take it from the IFSC).
3. Print a test with *Test Print*, adjust the offsets.
4. On a vendor payment by cheque, choose the crossing and order / bearer if
   they differ from the format, then *Print Check*.
5. Invoicing > Vendors > Cheques: Cheque Register, Print Cheque Register and
   Positive Pay File.

Credits
=======

Odoo Mates, odoomates@gmail.com
