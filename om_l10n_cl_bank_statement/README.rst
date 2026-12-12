=================================
Chile - Bank Statement Import
=================================

Import the statements (cartolas) downloaded from the online banking of the
Chilean banks, in Excel (.xls, .xlsx), CSV or text, without a file map, on
top of the Bank Statement Import of Odoo Mates
(``om_account_bank_statement_import``), on Odoo 20 Community Edition. It is in
beta.

Features
========

* **Banco BICE**: the Excel cartola of the current accounts (cuentas
  corrientes): FECHA, DOCUMENTO, CODIGO, DESCRIPCION, CARGOS, ABONOS. The
  bank is recognised from its name in the file or the name of the file, else
  from the layout of the table. Checked against a statement in the layout of
  the bank (fictitious data).
* **Other Chilean banks**: the Excel or CSV tables with the usual Spanish
  column names (Fecha, Descripción, Cargos, Abonos or Monto, Saldo) and a
  balance column, when the file shows it is Chilean (CLP, pesos chilenos or a
  RUT above the table).
* **The summary of the period** below the table (RESUMEN DEL PERIODO) is left
  out: its opening and closing balances (SALDO INICIAL, SALDO FINAL) are
  taken, and the file is refused when its totals (TOTAL CARGOS, TOTAL ABONOS)
  are not those of the lines. With a balance column, the balances are checked
  row by row.
* **Dates** written 20261209 (a number in the Excel cartolas), 09-12-2026 or
  09/12/2026; **amounts** written 1.250.000, 1.250.000,50 or $ 1.250.000;
  files written newest first are read oldest first.
* **The journal** of the account number of the file (written next to or below
  CUENTA), with or without the dashes and the leading zeros.
* **The description** of transfers (transferencia, traspaso), supplier
  payments (pago proveedores, originador), card payments, social security
  payments (pago previsional), automatic payments (PAC), cheques and bank
  fees (comisión): the other party, the account a transfer is sent to and the
  reference. DOCUMENTO is the reference of the line.
* **No duplicates**: the lines already in the journal are skipped (the BICE
  cartola has no transaction id: they are told by their date, amount and
  description).
* Installed by itself with the bank statement import on a database with a
  Chilean company.

Planned
=======

* **Banco de Chile, BancoEstado, Santander and BCI**: waiting for sample
  statements. Until then their files are read by the common Spanish column
  names when the table has a balance column.

The wordings of the descriptions other than those of Banco BICE are those
commonly seen in Chilean statements, not confirmed by samples (UNCONFIRMED).
Send us a statement your bank gives (personal data removed) if it is not
read: odoomates@gmail.com.

Translations
============

Spanish (``es``).

Credits
=======

Odoo Mates, odoomates@gmail.com
