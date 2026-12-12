=================================
Chile - Bank Statement Import
=================================

What it does
============

Reads the Excel and CSV statements (cartolas) of the Chilean banks in the Bank
Statement Import, without a file map, and puts each one in the journal of its
account number.

Setup
=====

#. The module installs by itself with the Bank Statement Import on a database
   with the Chilean localization.
#. On each bank journal, set the bank account number (for example
   ``99-99999-9``; the dashes and the leading zeros do not matter).

Importing
=========

#. Download the cartola from the online banking: in Excel for Banco BICE, in
   Excel or CSV for the other banks.
#. On the Accounting dashboard, import a statement from the bank journal and
   drop the file.
#. The lines, the opening and closing balances and the other party of the
   transfers are filled in; lines already imported are skipped.

A file map chosen in the wizard or set on the journal still reads the file as
before.

What is read
============

* Banco BICE: the rows above the table (CUENTA, FECHA DESDE, FECHA HASTA), the
  table (FECHA, DOCUMENTO, CODIGO, DESCRIPCION, CARGOS, ABONOS) and the summary
  of the period below it (TOTAL CARGOS and TOTAL ABONOS checked against the
  lines, SALDO INICIAL and SALDO FINAL as the opening and closing balances).
  DOCUMENTO is the reference of the line; CODIGO, when filled, is the
  transaction type of the line, or goes to its notes when the description
  tells the kind of the transaction.
* Other banks: a table with Fecha, Descripción (or Detalle, Glosa), Cargos and
  Abonos (or Monto) and Saldo; the account (Cuenta, N° de cuenta) and the
  currency (Moneda) above it. The file must show it is Chilean: CLP, pesos
  chilenos or a RUT above the table.
* Dates: 20261209, 09-12-2026, 09/12/2026. Amounts: 1.250.000, 1.250.000,50,
  $ 1.250.000, -5.990.

Not confirmed
=============

Banco BICE is checked against a statement in its layout made with fictitious
data. Banco de Chile, BancoEstado, Santander and BCI are planned and wait for
sample statements; the wordings of their descriptions are not confirmed.
