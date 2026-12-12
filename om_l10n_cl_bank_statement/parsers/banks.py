"""The Chilean banks whose statement files are recognised, and the names of the columns of the Chilean tables.

Chile has no IBAN: a bank is recognised from its SWIFT code or its name, in the rows above the table of its
statement or in the name of the file, or from the layout of its table (``HEADERS``). The columns are found by
their names, the same way for every bank.

``source`` tells where the layout comes from:

* ``sample``: checked against a statement in the layout of the bank (a sample with fictitious data made from the
  file the online banking of the bank gives);
* ``common``: the layout as the customers of the bank commonly describe it, not checked against a sample.

Banco de Chile, BancoEstado, Santander and BCI are planned: they are added once sample statements are received.
Their files are read meanwhile by the common Spanish column names when they have a balance column (Saldo) and show
that they are Chilean (CLP, pesos chilenos or a RUT above the table).
"""

# code: (name, SWIFT prefix, words of the bank in the rows above the table or the file name, source); the SWIFT
# code BICECLRM is the commonly published one, not checked against a statement
BANKS = {
    'bice': ('Banco BICE', 'BICE', ('banco bice', 'bice'), 'sample'),
}
BANK_OF_SWIFT = {swift: bank for bank, (_name, swift, _words, _source) in BANKS.items()}

# the header row of the table of a bank whose file does not name it, by the names of its columns written in lower
# case without spaces, accents nor punctuation, in their order
HEADERS = {
    # the cartola of the current accounts (cuentas corrientes) in Excel; no balance column, the balances are in the
    # summary of the period below the table
    ('fecha', 'documento', 'codigo', 'descripcion', 'cargos', 'abonos'): 'bice',
}

# the role of a column, by its name written in lower case without spaces, accents nor punctuation (and without a
# trailing "clp" or "$"): the names used by the Chilean banks
COLUMNS = {
    'date': (
        'fecha', 'fechaoperacion', 'fechadeoperacion', 'fechamovimiento', 'fechadelmovimiento', 'fechatransaccion',
        'fechacontable', 'fechacargo', 'fechaabono', 'dia',
    ),
    'value_date': ('fechavalor', 'fechadevalor'),
    'label': (
        'descripcion', 'descripciondelmovimiento', 'descripcionmovimiento', 'detalle', 'detalledelmovimiento',
        'detallemovimiento', 'glosa', 'concepto', 'movimiento', 'descripcionoperacion',
    ),
    'ref': (
        'documento', 'ndocumento', 'nrodocumento', 'nodocumento', 'numerodocumento', 'numerodedocumento',
        'docto', 'ndocto', 'nrodocto', 'serie', 'ncheque', 'nrocheque', 'numerocheque', 'cheque', 'referencia',
        'noperacion', 'nrooperacion', 'numerooperacion', 'numerodeoperacion',
    ),
    'debit': (
        'cargos', 'cargo', 'montocargo', 'montocargos', 'chequesyotroscargos', 'chequesocargos', 'giros',
        'girosycargos', 'debito', 'debitos', 'egresos', 'egreso',
    ),
    'credit': (
        'abonos', 'abono', 'montoabono', 'montoabonos', 'depositosyabonos', 'depositosyotrosabonos',
        'depositosoabonos', 'credito', 'creditos', 'ingresos', 'ingreso',
    ),
    'amount': ('monto', 'importe', 'montotransaccion'),
    'side': ('cargoabono', 'abonocargo', 'tipodemovimiento', 'ca'),
    'balance': ('saldo', 'saldodiario', 'saldocontable', 'saldodisponible'),
    'transaction_id': ('idtransaccion', 'codigotransaccion', 'idoperacion'),
    'transaction_type': ('codigo', 'tipo', 'tipotransaccion', 'tipooperacion'),
}
ROLE_OF_COLUMN = {name: role for role, names in COLUMNS.items() for name in names}


def detect_bank(text):
    """ :return: (the code of the bank of a statement, how it was found: 'swift' or 'name') from the text of the
    rows above its table and the name of its file (a SWIFT code first, then the name of the bank written first,
    also inside a word of the name of the file: CartolaBICE.xls), or (None, None) """
    filename, _newline, above = (text or '').partition('\n')
    for word in _words_only(text.upper()).split():
        # a SWIFT code of a Chilean bank: the code of the bank, CL and the code of the place (and the branch)
        if len(word) in (8, 11) and word[4:6] == 'CL' and word[:4] in BANK_OF_SWIFT:
            return BANK_OF_SWIFT[word[:4]], 'swift'
    lower = ' %s ' % _words_only(above.lower())
    found = []
    for code, (_name, _swift, words, _source) in BANKS.items():
        positions = [lower.find(' %s ' % word) for word in words if ' %s ' % word in lower]
        if positions:
            found.append((min(positions), code))
    if found:
        return min(found)[1], 'name'
    name = filename.lower()
    for code, (_name, _swift, words, _source) in BANKS.items():
        if any(word.replace(' ', '') in name for word in words):
            return code, 'name'
    return None, None


def _words_only(text):
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())
