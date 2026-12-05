"""FTA Audit File (FAF) of the UAE: four tables (company information, purchase listing, supply listing, general
ledger), each with its total row, in one CSV file.

NOT CONFIRMED: the FTA specification of the FAF could not be read from an official source. Table and column names
follow the public descriptions of the FAF (version 1.0.0); vendors differ on the file type (CSV, TXT or XML), on the
separator, on the date format and on the tax codes. Check with the FTA what is expected before handing it over.
"""
import csv
import io

FAF_VERSION = 'FAFv1.0.0'
DATE_FORMAT = '%d/%m/%Y'

COMPANY_COLUMNS = ('CompanyName', 'TRN', 'TaxAgencyName', 'TAN', 'TaxAgentName', 'TAAN', 'PeriodStart',
                   'PeriodEnd', 'FAFCreationDate', 'ProductVersion', 'FAFVersion')
PURCHASE_COLUMNS = ('SupplierName', 'SupplierTRN', 'InvoiceDate', 'InvoiceNo', 'PermitNo', 'TransactionID',
                    'LineNo', 'ProductDescription', 'PurchaseValueAED', 'VATValueAED', 'TaxCode', 'FCYCode',
                    'PurchaseFCY', 'VATFCY')
PURCHASE_TOTALS = ('PurchaseTotalAED', 'VATTotalAED', 'TransactionCountTotal')
SUPPLY_COLUMNS = ('CustomerName', 'CustomerTRN', 'InvoiceDate', 'InvoiceNo', 'PermitNo', 'TransactionID',
                  'LineNo', 'ProductDescription', 'SupplyValueAED', 'VATValueAED', 'TaxCode', 'Country', 'FCYCode',
                  'SupplyFCY', 'VATFCY')
SUPPLY_TOTALS = ('SupplyTotalAED', 'VATTotalAED', 'TransactionCountTotal')
LEDGER_COLUMNS = ('TransactionDate', 'AccountID', 'AccountName', 'TransactionDescription', 'Name', 'TransactionID',
                  'SourceDocumentID', 'SourceType', 'Debit', 'Credit', 'Balance')
LEDGER_TOTALS = ('TotalDebit', 'TotalCredit', 'TransactionCountTotal', 'GLTCurrency')


def amount(value):
    return '%.2f' % round(value or 0.0, 2)


def build_csv(data):
    """data: {company: {...}, purchases: [...], supplies: [...], ledger: [...], currency}; rows are dicts keyed by
    the column names (dates as date objects, amounts as floats)."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator='\r\n')

    def cell(value):
        if hasattr(value, 'strftime'):
            return value.strftime(DATE_FORMAT)
        if isinstance(value, float):
            return amount(value)
        return '' if value is None or value is False else value

    def table(title, columns, rows):
        writer.writerow([title])
        writer.writerow(columns)
        for row in rows:
            writer.writerow([cell(row.get(column)) for column in columns])

    table('Company Information Table', COMPANY_COLUMNS, [data['company']])
    writer.writerow([])

    purchases = data['purchases']
    table('Purchase Listing Table', PURCHASE_COLUMNS, purchases)
    writer.writerow(PURCHASE_TOTALS)
    writer.writerow([amount(sum(row['PurchaseValueAED'] for row in purchases)),
                     amount(sum(row['VATValueAED'] for row in purchases)), len(purchases)])
    writer.writerow([])

    supplies = data['supplies']
    table('Supply Listing Table', SUPPLY_COLUMNS, supplies)
    writer.writerow(SUPPLY_TOTALS)
    writer.writerow([amount(sum(row['SupplyValueAED'] for row in supplies)),
                     amount(sum(row['VATValueAED'] for row in supplies)), len(supplies)])
    writer.writerow([])

    ledger = data['ledger']
    table('General Ledger Table', LEDGER_COLUMNS, ledger)
    writer.writerow(LEDGER_TOTALS)
    writer.writerow([amount(sum(row['Debit'] for row in ledger)), amount(sum(row['Credit'] for row in ledger)),
                     len(ledger), data['currency']])
    return output.getvalue().encode('utf-8-sig')
