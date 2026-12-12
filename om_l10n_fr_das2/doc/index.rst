===========================================
France - DAS2 Declaration: user guide
===========================================

Prepare the partners
====================

On the Invoicing tab of a vendor, in DAS2 (France):

* **DAS2 Type**: the column of the declaration (fees, commissions, brokerage,
  rebates, attendance fees, copyright or inventor royalties, other). Empty:
  commissions for 622100/622200, copyright royalties for 651600, fees
  otherwise.
* **Profession**: printed in the declaration.
* **Not in the DAS2**: a supplier booked on a fee account whose sums are not
  to be declared.

Give the SIRET of French beneficiaries and a full address (a PO box alone is
not enough). The company needs its SIRET, address and APE code.

Compute the declaration
=======================

Accounting > Reporting > DAS2 France (DGFiP) > Declarations > New:

1. Check the year (last year by default), the threshold and, in the Settings
   tab, the accounts and the contact person.
2. Click **Compute**: one line per beneficiary paid more than the threshold,
   with the sums per column. Open a line to see its entries, change an amount
   or add allowances, benefits in kind, withholding tax or net VAT on
   copyright. **Add a line** for a beneficiary paid outside the accounts.
3. Read the **Checks** tab: errors (red) must be fixed before the file can be
   created; warnings (orange) should be looked at.
4. **Compute Again** after fixing the books: lines edited by hand are kept.

File and declaration
====================

* **Create File**: the DGFiP text file, ready to download. Compress it with
  gzip and encrypt it with the key published by the DGFiP, then upload it in
  the "Tiers déclarants" service of your professional space on
  impots.gouv.fr. The file number in Settings gives the order in the file name
  (0 for the first file of the year).
* **Print**: the summary of the beneficiaries and totals.
* **Mark as Declared** once filed: the declaration is locked; **Reset to
  Draft** opens it again.
