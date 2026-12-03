import base64
import csv
import io
import re
from decimal import Decimal, localcontext

from odoo import _, models


class FecValidationError(Exception):
    """Internal exception used by the FEC validator."""


class FecValidator(models.AbstractModel):
    _name = "fec.validator"
    _description = "French FEC validator"

    HEADERS = [
        "JournalCode",
        "JournalLib",
        "EcritureNum",
        "EcritureDate",
        "CompteNum",
        "CompteLib",
        "CompAuxNum",
        "CompAuxLib",
        "PieceRef",
        "PieceDate",
        "EcritureLib",
        "Debit",
        "Credit",
        "EcritureLet",
        "DateLet",
        "ValidDate",
        "Montantdevise",
        "Idevise",
    ]

    DATE_FIELDS = {
        "EcritureDate",
        "PieceDate",
        "DateLet",
        "ValidDate",
    }

    NUMBER_FIELDS = {
        "Debit",
        "Credit",
        "Montantdevise",
    }

    # Required fields according to the validation rules.
    # Debit and Credit may be empty: an empty amount is
    # interpreted as zero.
    REQUIRED_FIELDS = {
        "JournalCode",
        "JournalLib",
        "EcritureNum",
        "EcritureDate",
        "CompteNum",
        "CompteLib",
        "PieceRef",
        "EcritureLib",
        "ValidDate",
    }

    # Debit and Credit are signed accounting amounts.
    # Empty values are accepted and treated as zero.
    DECIMAL_RE = re.compile(
        r"^-?(?:0|[0-9]+)(?:,[0-9]+)?$"
    )

    # Montantdevise is a signed amount.
    #
    # Examples:
    #   120,00
    #   -44,99
    #   761,29
    SIGNED_DECIMAL_RE = re.compile(
        r"^-?(?:0|[0-9]+)(?:,[0-9]+)?$"
    )

    DATE_RE = re.compile(
        r"^[0-9]{8}$"
    )

    def _decode(self, data):
        if hasattr(data, "content"):
            raw = data.content
        else:
            raw = base64.b64decode(data)

        if raw.startswith(b"\xef\xbb\xbf"):
            return raw.decode("utf-8-sig"), "utf-8-sig"

        for encoding in ("utf-8", "iso-8859-15"):
            try:
                return raw.decode(encoding), encoding
            except UnicodeDecodeError:
                continue

        raise FecValidationError(
            _(
                "Unable to decode the FEC file "
                "as UTF-8 or ISO-8859-15."
            )
        )

    def _validate_date(self, value):
        if not self.DATE_RE.fullmatch(value):
            return False

        year = int(value[0:4])
        month = int(value[4:6])
        day = int(value[6:8])

        if year < 1900 or year > 2100:
            return False

        if month < 1 or month > 12:
            return False

        days_in_month = [
            31,
            29 if (
                year % 4 == 0
                and (
                    year % 100 != 0
                    or year % 400 == 0
                )
            ) else 28,
            31,
            30,
            31,
            30,
            31,
            31,
            30,
            31,
            30,
            31,
        ]

        return 1 <= day <= days_in_month[month - 1]

    def _reader(self, text):
        first = text.split("\n", 1)[0]
        delimiter = "\t" if "\t" in first and "|" not in first else "|"
        return csv.reader(io.StringIO(text, newline=""), delimiter=delimiter,
                          quotechar='"', strict=True)

    def _amount_headers(self):
        return self.HEADERS[:11] + ["Montant", "Sens"] + self.HEADERS[13:]

    def _canonical_row(self, header, row):
        values = dict(zip(header, row))
        if header == self._amount_headers():
            amount, sense = values.pop("Montant"), values.pop("Sens")
            if sense not in ("D", "C", "+1", "-1"):
                raise FecValidationError(_("Invalid Sens: %s") % sense)
            if not self.DECIMAL_RE.fullmatch(amount.strip()):
                raise FecValidationError(_("Invalid Montant: %s") % amount)
            values["Debit"] = amount if sense in ("D", "+1") else "0,00"
            values["Credit"] = amount if sense in ("C", "-1") else "0,00"
        return values

    def _import_rows(self, text):
        reader = self._reader(text)
        header = next(reader)
        for row in reader:
            yield self._canonical_row(header, row)

    def validate(self, data):
        try:
            text, encoding = self._decode(data)
        except Exception as exc:
            return {
                "ok": False,
                "encoding": "",
                "rows": 0,
                "errors": [str(exc)],
                "warnings": [],
            }

        errors = []
        warnings = []
        rows = 0
        balances = {}
        invalid_entries = set()

        try:
            reader = self._reader(text)

            header = next(reader, None)

            if header is None:
                return {
                    "ok": False,
                    "encoding": encoding,
                    "rows": 0,
                    "errors": [_("Empty FEC file.")],
                    "warnings": [],
                }

            if header not in (self.HEADERS, self._amount_headers()):
                errors.append(
                    _("Invalid header/order. Expected: ")
                    + "|".join(self.HEADERS)
                )
                return {"ok": False, "encoding": encoding, "rows": 0, "errors": errors, "warnings": warnings}

            for row_number, row in enumerate(reader, start=2):
                rows += 1

                if len(row) != len(self.HEADERS):
                    errors.append(
                        _(
                            "Line %(line)s: expected %(expected)s columns, got %(count)s.",
                            line=row_number,
                            expected=len(self.HEADERS),
                            count=len(row),
                        )
                    )
                    continue

                try:
                    values = self._canonical_row(header, row)
                except FecValidationError as exc:
                    errors.append(_("Line %(line)s: %(error)s", line=row_number, error=str(exc)))
                    continue

                # Check mandatory fields.
                # Debit and Credit are intentionally excluded:
                # an empty value represents zero.
                for field_name in self.REQUIRED_FIELDS:
                    if not values[field_name].strip():
                        errors.append(
                            _(
                                "Line %(line)s: %(field)s must not be empty.",
                                line=row_number,
                                field=field_name,
                            )
                        )

                # Validate date fields when they are populated.
                for field_name in self.DATE_FIELDS:
                    value = values[field_name].strip()

                    if not value:
                        continue

                    if not self._validate_date(value):
                        errors.append(
                            _(
                                "Line %(line)s: invalid %(field)s '%(value)s', "
                                "expected YYYYMMDD.",
                                line=row_number,
                                field=field_name,
                                value=value,
                            )
                        )

                # Debit and Credit use the standard
                # signed decimal representation.
                # Empty values are accepted as zero.
                for field_name in (
                    "Debit",
                    "Credit",
                ):
                    value = values[field_name].strip()

                    if not value:
                        continue

                    if not self.DECIMAL_RE.fullmatch(value):
                        errors.append(
                            _(
                                "Line %(line)s: invalid %(field)s '%(value)s', "
                                "expected decimal comma.",
                                line=row_number,
                                field=field_name,
                                value=value,
                            )
                        )

                # Montantdevise is a signed amount.
                value = values[
                    "Montantdevise"
                ].strip()

                if value and not self.SIGNED_DECIMAL_RE.fullmatch(
                    value
                ):
                    errors.append(
                        _(
                            "Line %(line)s: invalid Montantdevise '%(value)s', "
                            "expected signed decimal comma.",
                            line=row_number,
                            value=value,
                        )
                    )

                # Treat an empty Debit or Credit as zero.
                debit = values["Debit"].strip()
                credit = values["Credit"].strip()

                key = (
                    values["JournalCode"].strip(),
                    values["EcritureNum"].strip(),
                )
                if not all(key) or not all(
                    not amount or self.DECIMAL_RE.fullmatch(amount)
                    for amount in (debit, credit)
                ):
                    invalid_entries.add(key)
                else:
                    debit_value = Decimal(debit.replace(",", ".") or "0")
                    credit_value = Decimal(credit.replace(",", ".") or "0")
                    if debit_value != 0 and credit_value != 0:
                        errors.append(
                            _("Line %s: Debit and Credit cannot both be non-zero.")
                            % row_number
                        )
                    totals = balances.setdefault(key, [Decimal(0), Decimal(0)])
                    with localcontext() as ctx:
                        ctx.prec = max(28, max(t.adjusted() for t in (*totals, debit_value, credit_value)) - min(t.as_tuple().exponent for t in (*totals, debit_value, credit_value)) + 3)
                        totals[0] += debit_value
                        totals[1] += credit_value

                amount_currency = values[
                    "Montantdevise"
                ].strip()

                currency = values[
                    "Idevise"
                ].strip()

                if amount_currency and not currency:
                    warnings.append(
                        _(
                            "Line %s: Montantdevise is filled "
                            "but Idevise is empty."
                        )
                        % row_number
                    )

                if currency and not amount_currency:
                    warnings.append(
                        _(
                            "Line %s: Idevise is filled "
                            "but Montantdevise is empty."
                        )
                        % row_number
                    )

        except csv.Error as exc:
            errors.append(
                _("CSV parsing error: %s")
                % exc
            )

        for key, (debit_total, credit_total) in balances.items():
            if key in invalid_entries or debit_total == credit_total:
                continue
            with localcontext() as ctx:
                ctx.prec = max(28, max(debit_total.adjusted(), credit_total.adjusted()) - min(debit_total.as_tuple().exponent, credit_total.as_tuple().exponent) + 3)
                difference = debit_total - credit_total
            debit_text, credit_text, difference_text = (
                format(amount, "f").replace(".", ",") for amount in (debit_total, credit_total, difference)
            )
            errors.append(
                _(
                    "Unbalanced entry: %(journal)s / %(entry)s. Debit: %(debit)s; Credit: %(credit)s; "
                    "Difference: %(difference)s.",
                    journal=key[0],
                    entry=key[1],
                    debit=debit_text,
                    credit=credit_text,
                    difference=difference_text,
                )
            )

        return {
            "ok": not errors,
            "encoding": encoding,
            "rows": rows,
            "errors": errors,
            "warnings": warnings,
        }