==========================================
Indonesia - PPh Withholding and e-Bupot
==========================================

What it does
============

Withholds the income tax (PPh 4(2), 22, 23, 26) when vendor bills are paid,
keeps one withholding slip (bukti potong) per payment, exports the slips as the
Coretax BPPU and BPNR XML and prepares the monthly SPT Masa PPh Unifikasi.

Setup
=====

#. Install the module on a database with a company on the Indonesian chart of
   accounts. The PPh taxes, the PPh tax group, the slip sequence and the
   control account of the withholding base are added to the company.
#. Accounting > Configuration > Tax Object Codes (KOP): check the rates. Each
   PPh tax has its code (field Tax Object Code of the tax, next to the tax
   group).
#. On the vendors: NPWP (Tax ID) or NIK, country; for non-residents the
   address of the country.
#. Facilities: on the partner, button PPh Facilities, or Accounting > PPh >
   PPh Facilities: the kind (SKB, DTP, PP 23 / PP 55, SKD), the number, the
   validity and, for PP 23 and SKD, the rate.

Paying a bill
=============

Put the PPh tax on the bill line. When the bill is paid, the payment wizard
shows the withholding lines: the tax is withheld at the rate of the tax, or at
the rate of the facility valid on the payment date (nothing for SKB and DTP).
The payment gets its slip number.

The slips
=========

Accounting > PPh > Bukti Potong lists the slips with the recipient, the tax
object code, the document, the base and the tax. A slip can be cancelled and
set back to draft.

The return
==========

#. Accounting > PPh > SPT Masa PPh Unifikasi > New: the company and the month.
#. **Compute**: the slips of the payments of the month are built and added up
   per article; slips under SKB or DTP count in the base with no tax.
#. **Run Checks**: NPWP / NIK of 16 digits and ID TKU of 22 digits, resident
   or non-resident codes, foreign TIN, country and address of non-residents,
   SKD number, reference document, payments with a PPh tax without a tax
   object code.
#. **BPPU / BPNR XML** for the import in Coretax; **Excel** / **Print**.
#. Pay by the 15th with the billing code, file by the 20th, enter the NTPN and
   the filing reference, **Mark as Filed**.

Slips from customers
====================

Accounting > PPh > PPh Slips from Customers lists the PPh withheld by
customers on their payments, with the slip received.

Not confirmed
=============

* Due dates: payment by the 15th, filing by the 20th (secondary sources).
* PPh 15 and PPh 22 rates.
* Tax object codes: the Coretax reference list is used where it differs from
  PER-24/PJ/2021.
