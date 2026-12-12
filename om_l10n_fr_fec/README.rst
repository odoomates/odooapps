==========================================
FEC France - Import, Export and Validation
==========================================

French accounting files (FEC, *Fichier des Écritures Comptables*) in Odoo 20: import the journal entries of a
FEC, export the FEC of a company with the Odoo engine, and check any FEC file before it is sent to the tax
administration (DGFiP).

It depends on France - Accounting (``l10n_fr_account``) and works with Invoicing or Accounting. The menus are
under Accounting > Reporting > FEC France (DGFiP): Import FEC, Export FEC, Validate a FEC (accounting users).

Validate a FEC
==============

* The 18 columns of the FEC in their order (JournalCode ... Idevise), or the Montant / Sens variant
  (D / C or +1 / -1).
* Pipe or tab separated, UTF-8 (with or without BOM) or ISO-8859-15.
* Required fields, dates as YYYYMMDD, amounts with a decimal comma (NaN and Infinity refused), debit and credit
  not both filled on a line, every entry balanced.
* Montantdevise without Idevise, or the reverse, is a warning.

The check covers the structure and the balances of the file; it does not replace the DGFiP's own tools.

Import FEC
==========

* Into one of your companies; the file is fully validated first.
* Simulation (on by default): a report of the entries and lines to import, the totals, the journals, accounts
  and partners found or missing, the conflicts and blocking errors, without creating anything.
* Missing journals, accounts and partners are created only when asked. A journal code longer than five
  characters is shortened, never onto an existing code.
* Partners are matched on CompAuxNum (their reference): a name alone is never enough, and a reference used twice,
  an archived partner or a different name stop the import with an explanation.
* Each FEC entry becomes one journal entry (draft or posted), with its date, PieceRef as reference and the FEC
  journal code, entry number, piece reference, piece date and file name kept on the entry.
* Foreign currencies: Montantdevise and Idevise are kept with the company amounts of the file; an unsigned
  Montantdevise takes the sign of its line, and a line with Idevise but no Montantdevise (an exchange
  difference) keeps its currency.
* Lettering: EcritureLet reconciles the lines of each account (and each auxiliary account, CompAuxNum) when the
  entries are posted. DateLet is not kept: the reconciliation date is the import date.
* Imported twice: an entry already imported with the same content (SHA-256 fingerprint) is skipped; one with
  the same journal and number but another content stops the import. Nothing is written until the whole file
  is accepted, and an error rolls everything back.

Export FEC
==========

* The Odoo FEC engine of ``l10n_fr_account``, opening balances included, for a company and its branches selected
  in the company switcher, never another company.
* Posted entries only (official) or all entries (test file), journals to exclude (test file), UTF-8 or
  ISO-8859-15 (a character ISO-8859-15 cannot write stops the export with the list of lines; nothing is
  replaced).
* Test File is ticked by default. An official FEC (Test File unticked) sets the Global Lock Date of the
  company to the end date, as Odoo does: tick *Lock the period up to the end date* to confirm. The file is
  generated first; the lock date is moved only if the file was written. An accounting administrator can move
  the Global Lock Date back in the Accounting settings; the Hard Lock Date is never changed.

Notes
=====

* Users see only their own import, export and validation wizards, for the companies they are allowed in.
* Sequence numbers of the imported entries are Odoo's; the FEC entry number is kept on the entry.
* Invoices, payments and taxes are not recreated: the import brings journal entries.
* With several currencies, a letter that includes an exchange difference settles the amounts in the company
  currency; the foreign amount left on the invoice can differ from the source.
* Sample files to try the import and the validation are in ``tests/samples``.

Credits
=======

Author: Joachim Buron Pilâtre (GitHub: jbpilatre), who contributed the module to the Odoo Mates accounting suite.

Maintainers: Odoo Mates (odoomates@gmail.com) and Joachim Buron Pilâtre (jbpilatre@gmail.com)
