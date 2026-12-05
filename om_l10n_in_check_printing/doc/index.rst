========================================
India - CTS-2010 Cheque Printing: guide
========================================

Set up
======

1. Invoicing > Configuration > Settings: choose *Configurable Cheque Format*
   as the cheque layout (or set it on the bank journal).
2. On the bank journal, choose the cheque format of your bank, e.g. *India
   CTS-2010 Cheque - State Bank of India*. Leave it empty to let the journal
   take the format of its bank from the IFSC: put the IFSC in the *Clearing
   Number* of the bank account of the journal.
3. Open the cheque format and click *Test Print*. Print on plain paper, hold
   the sheet against a cheque and adjust *Move Right* / *Move Down* until the
   date sits in its boxes and the payee on its line. A single field can be
   moved in the *Printed Fields* tab.

The India tab of a cheque format
================================

* *CTS-2010 Cheque*: nothing may be printed in the MICR band, the bottom
  5/8 inch of the cheque; the MICR line is left to the bank.
* *Bank* and *IFSC Prefix*: the bank of the layout and its IFSC bank code.
* *Default Crossing*: A/c Payee, Not Negotiable, both or none.
* *Strike "or Bearer" by Default*: order cheques.
* *Indian Numbering*: amounts in rupees in words in lakhs and crores and in
  figures with the Indian grouping; *Words Start with Rupees* when the cheque
  does not print the word itself.
* *Validity on the Stub*: on formats with a stub, until when the cheque can be
  presented (3 months from its date).

Printed fields added by the module:

* *Crossing (per Payment)*: the crossing words between two lines, usually
  rotated at the top left.
* *Strike "or Bearer"*: a line over the words OR BEARER of the cheque.
* *Box Width (mm)*: on any field, each character in its own box, e.g. the date.
* *First Line Indent (mm)*: on the amount in words, the first line starts after
  the printed word Rupees.

Printing
========

A vendor payment by cheque has *Crossing* and *Order / Bearer*: leave them
empty for the default of the cheque format. *Print Check* prints the cheque.

Cheque register
===============

Invoicing > Vendors > Cheques > Cheque Register lists the printed cheques with
their status:

* *Issued*: printed, not cleared yet.
* *Cleared*: matched with the bank statement.
* *Stale (over 3 months)*: not cleared and past its validity.
* *Void*: cancelled (Void Check) or rejected.

*Print Cheque Register* prints the cheques of a period and bank journals, by
status, with the total of the cheques that are not void.

Positive Pay file
=================

Under the Positive Pay System of the RBI the drawer sends the bank the details
of the cheques of Rs 50,000 and above before they are presented; some banks
make it mandatory from Rs 5,00,000. *Positive Pay File* creates an Excel or
CSV file with the account number, cheque number, cheque date, amount and payee
of the cheques of a bank journal and period, from the amount you choose. The
cheques are marked as sent; the next file leaves them out unless you untick
*Only Cheques Not Sent Yet*. Upload the file on the Positive Pay page of your
bank, adjusting the columns to its template if they differ.
