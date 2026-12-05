======================================
India - TDS and TCS: user guide
======================================

Set up
======

1. Settings > Invoicing > Indian Integration: enable TDS (and the TAN) and TCS.
   In *TDS Rules and Statements* choose how the rules apply (a check on the
   bill, or applied when the bill is confirmed), the turnover of the previous
   year (purchase of goods), the deductor type, the person responsible for TDS
   with his PAN, and the account for interest and fees.
2. Give each vendor a PAN (on the contact). On the PAN set the status
   (operative or inoperative), *Transporter* for a transporter with a
   declaration, or the date until which a declaration of no deduction is valid.
3. Register the lower or nil deduction certificates: TDS / TCS > Lower Deduction
   Certificates.
4. Put the TDS tax of the section on the product or on the bill line.

Bills
=====

The TDS tab of a draft bill shows, line by line, the section, the rate, the
TDS and why: the total of the year for the PAN, the limit crossed, the
certificate used, the missing PAN. *Apply TDS Rules* writes that TDS on the
bill; *Use the Tax Rates* goes back to the rate of the tax. A banner tells
when the TDS of the bill differs from the rules.

Pay the bill as usual: the payment wizard proposes to withhold the TDS of the
bill, then to pay the net amount.

Challans
========

TDS / TCS > Challans: enter the BSR code, date and serial number of the
challan and its amounts, then *Allocate Deductions*: the oldest TDS journal
items not paid yet are linked up to the tax of the challan. Add or remove
lines by hand if needed. *Create Payment Entry* prepares the deposit entry
(TDS payable to the bank, interest and fees to their account).

Quarterly statements
====================

TDS / TCS > Quarterly Statements: create one per form and quarter and press
*Compute*. Rows come from the TDS journal items of the quarter (amount paid or
credited, TDS, rate, reason and certificate from the bill, challan) and from
the bill lines left without TDS with a reason (below the threshold,
declaration, transporter). The yellow box lists what to complete before
filing. *Statement File (FVU)* gives the text file to validate with the File
Validation Utility of Protean; *Excel* gives the same rows to review.

Form 16A / 27D
==============

TDS / TCS > Certificates to Track creates, for a quarter, one line per partner
with tax in the books: certificates to issue to vendors (TDS deducted) or to
receive from customers. Enter the number, date and amount of the certificate
and attach it; the difference with the books is shown.

26AS / AIS
==========

TDS / TCS > 26AS / AIS Reconciliation: choose the financial year, attach the
26AS text file downloaded from TRACES or a 26AS / AIS spreadsheet (columns
with the TAN of the deductor and the tax deducted) and press *Import and
Reconcile*. Customers are matched by their TAN.
