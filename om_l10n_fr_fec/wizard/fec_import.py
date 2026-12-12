import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

MAX_MOVES_PER_BATCH = 100
MAX_LINES_PER_BATCH = 1000


def _normalize_name(name):
    return " ".join((name or "").split()).casefold()


class FecImportWizard(models.TransientModel):
    _name = "fec.import.wizard"
    _description = "FEC import wizard"

    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        domain=lambda self: [("id", "in", self.env.companies.ids)],
    )

    file_data = fields.Binary(
        string="FEC file",
        required=True,
    )

    file_name = fields.Char(
        string="Filename",
    )

    auto_create_accounts = fields.Boolean(
        string="Create missing accounts",
        default=False,
    )

    auto_create_journals = fields.Boolean(
        string="Create missing journals",
        default=False,
    )

    auto_create_partners = fields.Boolean(
        string="Create missing partners",
        default=False,
    )

    post_moves = fields.Boolean(
        string="Post imported entries",
        default=False,
    )

    dry_run = fields.Boolean(string="Simulation only", default=True)

    result = fields.Text(
        readonly=True,
    )

    ambiguity_ids = fields.One2many(
        "fec.import.partner.ambiguity", "wizard_id", string="Partner matching ambiguities",
    )

    def write(self, vals):
        if 'company_id' in vals:
            self.check_access('write')
            if vals['company_id'] not in self.env.user.company_ids.ids:
                raise UserError(self.env._("Select an authorized company."))
            for wizard in self:
                if wizard.company_id.id != vals['company_id'] and wizard.file_data:
                    raise UserError(self.env._("Create a new FEC assistant to change company."))
        if {"file_data", "company_id", "auto_create_partners"} & vals.keys():
            for wizard in self:
                if any(key in vals and vals[key] != (wizard[key].id if key == "company_id" else wizard[key])
                       for key in ("file_data", "company_id", "auto_create_partners")):
                    wizard.ambiguity_ids.unlink()
        return super().write(vals)

    def _decode(self, data):
        """
        Decode an Odoo 20 Binary field.

        Supported encodings:
        - UTF-8
        - ISO-8859-15
        """
        return self.env["fec.validator"]._decode(data)

    def _accounting_amounts(self, row):
        return self._parse_amount(row["Debit"]), self._parse_amount(row["Credit"])

    def _parse_date(self, value, field_name):
        value = (value or "").strip()

        if not value:
            return False

        try:
            return datetime.strptime(
                value,
                "%Y%m%d",
            ).date()

        except ValueError as err:
            raise UserError(
                self.env._(
                    "Invalid %(field)s date: %(value)s",
                    field=field_name,
                    value=value,
                )
            ) from err

    def _parse_amount(self, value):
        """
        Convert French FEC decimal notation to float.

        Examples:
            1234,56 -> 1234.56
            -1234,56 -> -1234.56
            empty -> 0.0
        """
        value = (value or "").strip()

        if not value:
            return 0.0

        normalized = value.replace(",", ".")

        try:
            amount = float(normalized)
            if not math.isfinite(amount):
                raise ValueError("Non-finite amount")
            return amount

        except ValueError as err:
            raise UserError(
                self.env._(
                    "Invalid amount: %s", value)
            ) from err

    def _find_currency(self, currency_code, currency_cache=None, required=True):
        """
        Find a currency from the FEC Idevise code.

        The FEC currency code is normally an ISO 4217 code,
        for example USD, GBP or CHF.

        The company currency is not required to be present in
        the FEC Montantdevise/Idevise fields. When the FEC
        explicitly contains the company currency, it is treated
        as the company currency and the foreign-currency fields
        are not forced on the journal item.
        """
        currency_code = (currency_code or "").strip()

        if not currency_code:
            return False

        Currency = self.env["res.currency"]

        if currency_cache is not None and currency_code in currency_cache:
            currency = currency_cache[currency_code]
        else:
            currency = Currency.with_context(active_test=False).search([("name", "=", currency_code)], limit=1)
            if currency_cache is not None:
                currency_cache[currency_code] = currency

        if currency and not currency.active:
            if not required:
                return Currency
            raise UserError(
                self.env._(
                    "Currency '%s' from Idevise is not active: "
                    "activate it under Accounting > Configuration > "
                    "Currencies before importing.", currency_code)
            )

        if not currency and required:
            raise UserError(
                self.env._(
                    "Currency '%s' from Idevise does not exist "
                    "in Odoo.", currency_code)
            )

        return currency

    def _find_journal(self, journal_code, journal_lib, preview=None, journal_cache=None):
        Journal = self.env["account.journal"]

        journal_code = (journal_code or "").strip()
        journal_lib = (journal_lib or "").strip()

        if not journal_code:
            raise UserError(
                self.env._("JournalCode must not be empty.")
            )

        cache_key = (self.env.company.id, journal_code)
        if journal_cache is not None and cache_key in journal_cache:
            journal = journal_cache[cache_key]
        else:
            journal = Journal.search(
                [
                    ("code", "=", journal_code),
                    (
                        "company_id",
                        "=",
                        self.env.company.id,
                    ),
                ],
                limit=1,
            )
            if journal_cache is not None:
                journal_cache[cache_key] = journal

        if journal:
            if preview is not None:
                preview["journals_found"].add(journal_code)
            return journal

        if preview is not None:
            preview["journals_missing"].add(journal_code)
        if not self.auto_create_journals:
            raise UserError(
                self.env._(
                    "Journal '%s' does not exist. "
                    "Enable 'Create missing journals' "
                    "to allow automatic creation.", journal_code)
            )

        code = journal_code[:5]

        existing = Journal.search(
            [
                ("code", "=", code),
                (
                    "company_id",
                    "=",
                    self.env.company.id,
                ),
            ],
            limit=1,
        )

        if existing:
            raise UserError(
                self.env._(
                    "The FEC journal code '%(fec_code)s' cannot be "
                    "automatically created because the Odoo "
                    "journal code '%(code)s' is already used by "
                    "'%(journal)s'.",
                    fec_code=journal_code,
                    code=code,
                    journal=existing.name,
                )
            )

        if preview is not None:
            if any(other != journal_code and other[:5] == code
                   for other in preview["journals_missing"]):
                raise UserError(self.env._("Conflicting shortened journal code: %s", code))
            return Journal.browse()

        journal = Journal.create(
            {
                "name": journal_lib or journal_code,
                "code": code,
                "type": "general",
                "company_id": self.env.company.id,
            }
        )
        if journal_cache is not None:
            journal_cache[cache_key] = journal
            journal_cache[(self.env.company.id, code)] = journal
        return journal

    def _find_account(self, account_code, account_lib, preview=None, account_cache=None):
        Account = self.env["account.account"]

        account_code = (account_code or "").strip()
        account_lib = (account_lib or "").strip()

        if not account_code:
            raise UserError(
                self.env._("CompteNum must not be empty.")
            )

        cache_key = (self.env.company.id, account_code)
        if account_cache is not None and cache_key in account_cache:
            account = account_cache[cache_key]
        else:
            account = Account.search(
                [
                    ("code", "=", account_code),
                ] + Account._check_company_domain(self.env.company),
                limit=1,
            )
            if account_cache is not None:
                account_cache[cache_key] = account

        if account:
            if preview is not None:
                preview["accounts_found"].add(account_code)
            return account

        if preview is not None:
            preview["accounts_missing"].add(account_code)
        if not self.auto_create_accounts:
            raise UserError(
                self.env._(
                    "Account '%s' does not exist. "
                    "Enable 'Create missing accounts' "
                    "to allow automatic creation.", account_code)
            )

        if preview is not None:
            return Account.browse()

        account = Account.create(
            {
                "code": account_code,
                "name": account_lib or account_code,
                "company_ids": [
                    Command.set(
                        [self.env.company.id]
                    )
                ],
            }
        )
        if account_cache is not None:
            account_cache[cache_key] = account
        return account


    def _search_partner_cached(self, Partner, domain, key, partner_cache, limit=2):
        """ The partners matching `domain` (at most `limit`), searched once per import with a `partner_cache`. """
        cache_key = (self.env.company.id, *key)
        if partner_cache is not None and cache_key in partner_cache:
            return partner_cache[cache_key]
        partners = Partner.search(domain, limit=limit)
        if partner_cache is not None:
            partner_cache[cache_key] = partners
        return partners

    def _find_partner(self, aux_num, aux_lib, preview=None, partner_cache=None, resolutions=None):
        aux_num = (aux_num or "").strip()
        aux_lib = (aux_lib or "").strip()
        if not aux_num and not aux_lib:
            return False

        Partner = self.env["res.partner"].with_context(active_test=False)
        domain = Partner._check_company_domain(self.env.company)
        label = " / ".join(filter(None, (aux_num, aux_lib)))

        def conflict(reason):
            self._partner_conflict(label, reason, preview)

        if preview is not None and aux_num and aux_lib:
            # Track non-empty names per reference across the entire preflight.
            names = preview.setdefault("partner_reference_names", {})
            if names.setdefault(aux_num, _normalize_name(aux_lib)) != _normalize_name(aux_lib):
                conflict(self.env._("The same FEC partner reference has different names."))

        if aux_num:
            partners = self._find_partner_by_ref(Partner, domain, aux_num, aux_lib, label, preview, partner_cache)
            if partners:
                return partners

        aux_name_check = True
        if resolutions is not None and aux_num in resolutions:
            partner, aux_lib = self._apply_partner_resolution(Partner, domain, aux_num, aux_lib,
                                                              resolutions[aux_num], partner_cache)
            if partner:
                return partner
            # Explicit creation was validated in the complete preflight.
            aux_name_check = False

        # A name alone is not sufficient evidence of identity.
        # Homonymous partners with distinct references are allowed.
        if aux_lib and aux_name_check:
            # Escape LIKE metacharacters for an exact case-insensitive search.
            name_pattern = aux_lib.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            name_domain = [("name", "=ilike", name_pattern)]
            if aux_num:
                name_domain.append(("ref", "=", False))
            partners = self._search_partner_cached(Partner, name_domain + domain,
                                                   ("name", name_pattern, bool(aux_num)), partner_cache,
                                                   limit=None)
            if partners:
                partner = self._match_name_ambiguity(aux_num, aux_lib, partners, label, preview)
                if partner:
                    return partner

        if self.auto_create_partners and not aux_num:
            conflict(self.env._("Automatic partner creation requires a reference."))
        if preview is not None:
            preview["partners_missing"].add(aux_num or aux_lib)
            return False
        if not self.auto_create_partners:
            return False
        return self._create_partner(Partner, aux_num, aux_lib, partner_cache)

    def _find_partner_by_ref(self, Partner, domain, aux_num, aux_lib, label, preview, partner_cache):
        """ The partner with the FEC reference `aux_num`, checked against the FEC name. """
        partners = self._search_partner_cached(Partner, [("ref", "=", aux_num)] + domain, ("ref", aux_num),
                                               partner_cache)
        if len(partners) > 1:
            self._partner_conflict(label, self.env._("Multiple partners have the same reference."), preview)
        if partners:
            if not partners.active:
                self._partner_conflict(label, self.env._("Matching partner is archived."), preview)
            if aux_lib and _normalize_name(partners.name) != _normalize_name(aux_lib):
                self._partner_conflict(label, self.env._("Partner reference matches but the name differs."),
                                       preview)
            if preview is not None:
                preview["partners_found"].add(aux_num)
        return partners

    def _apply_partner_resolution(self, Partner, domain, aux_num, aux_lib, resolution, partner_cache):
        """ Apply the decision taken in the simulation for an ambiguous FEC reference: :return: the reused partner
        (or an empty recordset when a distinct partner is to be created) and the FEC name to use. """
        decision, partner_id, resolved_name = resolution
        if decision == "reuse":
            partner = Partner.search([("id", "=", partner_id), ("ref", "=", False),
                                      ("active", "=", True)] + domain)
            if not partner or _normalize_name(partner.name) != _normalize_name(resolved_name):
                raise UserError(self.env._("The selected partner is no longer an eligible candidate."))
            partner.write({"ref": aux_num})
            if partner_cache is not None:
                partner_cache.clear()
            return partner, aux_lib
        if decision == "create":
            return Partner.browse(), aux_lib or resolved_name
        raise UserError(self.env._("Partner name already exists without a matching reference."))

    def _match_name_ambiguity(self, aux_num, aux_lib, partners, label, preview):
        """ Existing partners without reference carry the FEC name: record the ambiguity in the simulation and
        follow the decision of the user. :return: the reused partner, or False when a distinct one is created. """
        def conflict(reason):
            self._partner_conflict(label, reason, preview)

        if not aux_num or not self.auto_create_partners:
            conflict(self.env._("Partner name already exists without a matching reference."))
        candidates = partners.filtered("active")
        if not candidates:
            conflict(self.env._("Matching partner is archived."))
        if preview is None:
            conflict(self.env._("Partner name already exists without a matching reference."))
        ambiguities = preview.setdefault("partner_ambiguities", {})
        item = ambiguities.setdefault(aux_num, {
            "aux_lib": aux_lib, "candidate_ids": candidates.ids, "line_count": 0,
        })
        item["line_count"] += 1
        resolution = self.ambiguity_ids.filtered(lambda line: line.aux_num == aux_num)
        if (len(resolution) != 1 or _normalize_name(resolution.aux_lib) != _normalize_name(aux_lib)
                or set(resolution.candidate_ids.ids) != set(candidates.ids)
                or resolution.decision == "pending"):
            conflict(self.env._("Partner name already exists without a matching reference."))
        if resolution.decision == "reuse":
            partner = resolution.partner_id
            if partner not in candidates:
                conflict(self.env._("The selected partner is no longer an eligible candidate."))
            if len(self.ambiguity_ids.filtered(
                    lambda line: line.decision == "reuse" and line.partner_id == partner)) != 1:
                conflict(self.env._("A partner cannot be assigned to multiple FEC references."))
            preview["partners_found"].add(aux_num)
            return partner
        if resolution.decision != "create":
            conflict(self.env._("Partner name already exists without a matching reference."))
        return False

    def _partner_conflict(self, label, reason, preview):
        message = "%s: %s" % (label, reason)
        if preview is not None:
            preview["partners_conflicts"].add(message)
        raise UserError(message)

    def _create_partner(self, Partner, aux_num, aux_lib, partner_cache):
        partner = Partner.create({
            "name": aux_lib or aux_num,
            "ref": aux_num or False,
            "company_id": self.env.company.id,
        })
        if partner_cache is not None:
            # Creation may change both reference and name search results.
            # Invalidate all cached searches to preserve exact ORM semantics.
            partner_cache.clear()
        return partner

    def _prepare_line_values(self, row, preview=None, account_cache=None, partner_cache=None, currency_cache=None,
                             parsed_amounts=None, resolutions=None):
        """
        Convert one FEC row into Odoo account.move.line values.

        The Debit/Credit values are already expressed in the
        company's accounting currency.

        When Montantdevise/Idevise are present for a foreign
        currency, amount_currency and currency_id are preserved.

        When EcritureLet is present, it is passed to Odoo's
        native import reconciliation mechanism through an
        "I..." matching_number. Once all entries carrying the
        same marker are posted, Odoo performs the real
        reconciliation.
        """
        account_code = (
            row["CompteNum"] or ""
        ).strip()

        account_lib = (
            row["CompteLib"] or ""
        ).strip()

        account = self._find_account(
            account_code,
            account_lib,
            preview=preview,
            account_cache=account_cache,
        )

        aux_num = (
            row["CompAuxNum"] or ""
        ).strip()

        aux_lib = (
            row["CompAuxLib"] or ""
        ).strip()

        partner = self._find_partner(
            aux_num,
            aux_lib,
            preview=preview,
            partner_cache=partner_cache,
            resolutions=resolutions,
        )

        if parsed_amounts is None:
            debit, credit = self._accounting_amounts(row)
        else:
            debit, credit = parsed_amounts

        if debit and credit:
            raise UserError(
                self.env._(
                    "Debit and Credit cannot both be "
                    "non-zero for account '%s'.", account_code)
            )

        line_name = (
            row["EcritureLib"].strip()
            or row["PieceRef"].strip()
            or row["EcritureNum"].strip()
        )

        values = {
            "account_id": account.id if account else False,
            "partner_id": (
                partner.id
                if partner
                else False
            ),
            "name": line_name,
            "debit": debit,
            "credit": credit,
        }

        # Explicit line-level storno preserves the original signed columns.
        if debit < 0 or credit < 0:
            values.update({"balance": debit - credit, "is_storno": True})

        # ------------------------------------------------------------------
        # FEC lettrage
        # ------------------------------------------------------------------
        #
        # Lines marked "I<anything>" are reconciled by Odoo when all the
        # lines with the same marker on the same account are posted
        # (account.move.line._reconcile_marked). French software letters
        # each auxiliary account on its own, so the same letter can be
        # used for two customers of the same collective account: the
        # marker carries CompAuxNum to keep them apart. The "I" is written
        # here, so that a letter starting with "I" cannot meet another one.
        #
        fec_matching_number = (
            row["EcritureLet"] or ""
        ).strip()

        if fec_matching_number:
            values["matching_number"] = (
                "I%s|%s" % (aux_num, fec_matching_number) if aux_num else "I%s" % fec_matching_number)

        amount_currency_value = (
            row["Montantdevise"] or ""
        ).strip()

        currency_code = (
            row["Idevise"] or ""
        ).strip()

        if amount_currency_value and not currency_code:
            raise UserError(
                self.env._(
                    "Montantdevise is filled but "
                    "Idevise is empty for account '%s'.", account_code)
            )

        # Some FEC files contain Idevise without Montantdevise.
        # The validator treats this situation as a warning.
        # Odoo writes its exchange difference lines this way: an
        # amount in the company currency and no foreign amount.
        # Keeping the currency with a zero foreign amount lets
        # them be reconciled with the foreign lines they belong to.
        if currency_code and not amount_currency_value:
            currency = self._find_currency(
                currency_code, currency_cache=currency_cache, required=False
            )
            if currency and currency != self.env.company.currency_id:
                values.update({"currency_id": currency.id, "amount_currency": 0.0})

        if amount_currency_value and currency_code:
            currency = self._find_currency(
                currency_code, currency_cache=currency_cache
            )

            company_currency = (
                self.env.company.currency_id
            )

            amount_currency = self._parse_amount(
                amount_currency_value
            )
            balance = debit - credit

            # Montantdevise is often written without its sign: the
            # foreign amount takes the sign of the line.
            if balance and amount_currency and (amount_currency < 0) != (balance < 0):
                amount_currency = -amount_currency

            if currency != company_currency:
                values.update(
                    {
                        "currency_id": currency.id,
                        "amount_currency": (
                            amount_currency
                        ),
                    }
                )
            else:
                values.update(
                    {
                        "currency_id": (
                            company_currency.id
                        ),
                        "amount_currency": balance,
                    }
                )

        return values

    def _build_source_hash(self, rows):
        """
        Build a deterministic SHA-256 hash of the imported
        FEC rows.
        """
        canonical = json.dumps(
            rows,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    def _source_conflict(self, existing, rows):
        if len(existing) > 1:
            return self.env._("Multiple existing entries match the same FEC identifier.")
        if not existing.fec_source_hash:
            return self.env._("Existing entry has no SHA-256 fingerprint.")
        if existing.fec_source_hash != self._build_source_hash(rows):
            return self.env._("Existing entry differs from the FEC file (SHA-256 mismatch).")
        return False

    def _find_existing_moves(self, groups):
        """Index existing FEC entries by exact journal/entry pair."""
        Move = self.env["account.move"]
        numbers_by_journal = defaultdict(set)
        for journal, number, date in groups:
            if journal and number and date:
                numbers_by_journal[journal].add(number)
        existing = {}
        for journal, numbers in numbers_by_journal.items():
            numbers = sorted(numbers)
            for start in range(0, len(numbers), 1000):
                moves = Move.search([
                    ("company_id", "=", self.env.company.id),
                    ("fec_source_journal_code", "=", journal),
                    ("fec_source_entry_num", "in", numbers[start:start + 1000]),
                ])
                ids_by_key = defaultdict(list)
                for move in moves:
                    key = (move.fec_source_journal_code, move.fec_source_entry_num)
                    ids_by_key[key].append(move.id)
                for key, ids in ids_by_key.items():
                    existing[key] = Move.browse(ids)
        return existing

    def _preflight_check_partner_name(self, aux_num, aux_lib, auxiliary_names, preview):
        """ One FEC partner reference must keep the same name in the whole file. """
        name_key = " ".join(aux_lib.split()).casefold()
        if aux_num and name_key:
            previous_name = auxiliary_names.setdefault(aux_num, name_key)
            if previous_name != name_key:
                message = "%s: %s" % (aux_num, self.env._("Conflicting names for the same FEC partner reference."))
                preview["partners_conflicts"].add(message)
                raise UserError(message)

    def _preflight_check_partner_creation(self, aux_num, aux_lib, creation_names, preview):
        """ A partner created from the file needs a reference and one name per reference. """
        if not aux_num:
            message = "%s: %s" % (aux_lib, self.env._("Automatic partner creation requires a reference."))
            preview["partners_conflicts"].add(message)
            raise UserError(message)
        # Include the fallback name used during actual creation.
        creation_name = " ".join((aux_lib or aux_num).split()).casefold()
        previous_creation_name = creation_names.setdefault(aux_num, creation_name)
        if previous_creation_name != creation_name and aux_lib:
            message = "%s: %s" % (aux_num, self.env._("Conflicting names for the same FEC partner reference."))
            preview["partners_conflicts"].add(message)
            raise UserError(message)

    def _preflight_report(self, preview, pending, skipped, errors, debit, credit):
        """ The text of the simulation: what the import would create, and the errors blocking it. """
        currency = self.env.company.currency_id
        report = [
            self.env._("Accounting entries"),
            self.env._("Entries to import: %s", len(pending)),
            self.env._("Lines to import: %s", sum(map(len, pending.values()))),
            self.env._("Identical entries skipped: %s", skipped),
            self.env._("Total debit: %s", formatLang(self.env, float(debit), digits=2, currency_obj=currency)),
            self.env._("Total credit: %s", formatLang(self.env, float(credit), digits=2, currency_obj=currency)),
        ]
        for kind, title in (("journals_found", self.env._("Existing journals")),
                            ("journals_missing", self.env._("Missing journals")),
                            ("accounts_found", self.env._("Existing accounts")),
                            ("accounts_missing", self.env._("Missing accounts")),
                            ("partners_found", self.env._("Existing partners")),
                            ("partners_missing", self.env._("Missing partners")),
                            ("partners_conflicts", self.env._("Partner matching conflicts"))):
            if kind == "journals_found":
                report.extend(["", self.env._("Accounting journals")])
            elif kind == "accounts_found":
                report.extend(["", self.env._("Accounts")])
            elif kind == "partners_found":
                report.extend(["", self.env._("Partners")])
            report.append("%s (%s): %s" % (title, len(preview[kind]), ", ".join(sorted(preview[kind]))))
        report.extend(["", self.env._("Partner matching ambiguities: %s",
                                      len(preview.get("partner_ambiguities", {})))])
        report.extend(["", self.env._("Blocking errors: %s", len(errors))])
        report.extend("- " + error for error in errors)
        if not errors:
            report.append(self.env._("Simulation successful - import possible."))
        return "\n".join(report)

    def _preflight(self, groups, parsed_dates=None, parsed_rows=None):
        preview = defaultdict(set)
        account_cache = {}
        journal_cache = {}
        partner_cache = {}
        currency_cache = {}
        errors = []
        pending = {}
        skipped = 0
        seen = set()
        auxiliary_names = {}
        creation_names = {}
        debit = credit = Decimal("0")
        existing_moves = self._find_existing_moves(groups)
        for key, rows in groups.items():
            journal, number, date = key
            label = "%s / %s" % (journal, number)
            if not journal or not number or not date:
                errors.append(label + ": " + self.env._("Missing entry identifier or date"))
                continue
            if (journal, number) in seen:
                errors.append(label + ": " + self.env._("Entry has multiple dates"))
                continue
            seen.add((journal, number))
            existing = existing_moves.get((journal, number))
            if existing:
                conflict = self._source_conflict(existing, rows)
                if conflict:
                    errors.append(label + ": " + conflict)
                else:
                    skipped += 1
                continue
            pending[key] = rows
            try:
                date_value = self._parse_date(date, "EcritureDate")
                piece_date = self._parse_date(rows[0]["PieceDate"], "PieceDate")
                if parsed_dates is not None:
                    parsed_dates[key] = (date_value, piece_date)
                self._find_journal(journal, rows[0]["JournalLib"], preview=preview, journal_cache=journal_cache)
            except UserError as exc:
                errors.append(label + ": " + str(exc))
            d = c = Decimal("0")
            for row in rows:
                try:
                    row_debit, row_credit = self._accounting_amounts(row)
                    d += Decimal(str(row_debit))
                    c += Decimal(str(row_credit))
                    amounts = (row_debit, row_credit)
                    if parsed_rows is not None:
                        parsed_rows[id(row)] = amounts
                    aux_num = (row["CompAuxNum"] or "").strip()
                    aux_lib = (row["CompAuxLib"] or "").strip()
                    self._preflight_check_partner_name(aux_num, aux_lib, auxiliary_names, preview)
                    self._prepare_line_values(row, preview=preview, account_cache=account_cache,
                                              partner_cache=partner_cache, currency_cache=currency_cache,
                                              parsed_amounts=amounts)
                    if self.auto_create_partners and (aux_num or aux_lib) in preview["partners_missing"]:
                        self._preflight_check_partner_creation(aux_num, aux_lib, creation_names, preview)
                except UserError as exc:
                    errors.append(label + ": " + str(exc))
            debit += d
            credit += c
            if d != c:
                errors.append(label + ": " + self.env._("Unbalanced entry"))
        report = self._preflight_report(preview, pending, skipped, errors, debit, credit)
        return pending, skipped, errors, report, preview.get("partner_ambiguities", {})

    def _sync_partner_ambiguities(self, ambiguities):
        self.ensure_one()
        existing = self.ambiguity_ids
        for line in existing:
            item = ambiguities.get(line.aux_num)
            if not item or line.aux_lib != item["aux_lib"] or set(line.candidate_ids.ids) != set(item["candidate_ids"]):
                line.unlink()
            else:
                line.line_count = item["line_count"]
        existing_refs = set(self.ambiguity_ids.mapped("aux_num"))
        for ref, item in ambiguities.items():
            if ref not in existing_refs:
                self.env["fec.import.partner.ambiguity"].create({
                    "wizard_id": self.id, "aux_num": ref, "aux_lib": item["aux_lib"],
                    "line_count": item["line_count"], "candidate_ids": [Command.set(item["candidate_ids"])],
                })

    def action_import(self):
        self.ensure_one()
        company = self.company_id
        if not company or company not in self.env.companies:
            raise UserError(self.env._("You are not allowed to import into this company."))
        wizard = self.with_context(allowed_company_ids=[company.id]).with_company(company)
        return wizard._action_import_company()

    def _read_entry_groups(self):
        """ The rows of the validated file grouped by entry (journal, number, date), and the encoding of the file. """
        # 1. Validate the complete FEC before importing.
        validation = self.env[
            "fec.validator"
        ].validate(self.file_data)

        if not validation["ok"]:
            raise UserError(
                self.env._(
                    "FEC validation failed:\n%s", "\n".join(
                    validation["errors"]
                ))
            )

        # 2. Decode.
        text, encoding = self._decode(
            self.file_data
        )

        reader = self.env["fec.validator"]._import_rows(text)

        # 3. Group rows by FEC entry.
        groups = defaultdict(list)

        for row in reader:
            key = (
                (row["JournalCode"] or "").strip(),
                (row["EcritureNum"] or "").strip(),
                (row["EcritureDate"] or "").strip(),
            )

            groups[key].append(row)

        if not groups:
            raise UserError(
                self.env._("The FEC file contains no accounting entries.")
            )
        return groups, encoding

    def _dry_run_result(self, encoding, report):
        """ Show the simulation report in the wizard. """
        self.result = "\n".join([
            self.env._("Simulation only - no accounting data created"),
            self.env._("Company: %s", self.env.company.name),
            self.env._("Encoding: %s", encoding),
            "",
            report,
        ])
        return {
            "type": "ir.actions.act_window", "name": self.env._("Import FEC"), "res_model": self._name,
            "view_mode": "form", "res_id": self.id, "target": "new",
            "context": dict(self.env.context, dialog_size="extra-large"),
        }

    def _prepare_entry_lines(self, rows, journal_code, entry_num, account_cache, partner_cache, currency_cache,
                             parsed_rows, resolutions=None):
        """ The line commands of one balanced FEC entry, and how many of its lines are reconciled (lettrage). """
        # Prepare all lines before creating the move.
        line_commands = []
        lettrage_count = 0

        total_debit = 0.0
        total_credit = 0.0

        for row in rows:
            line_values = (
                self._prepare_line_values(
                    row, account_cache=account_cache, partner_cache=partner_cache, currency_cache=currency_cache,
                    parsed_amounts=parsed_rows[id(row)], resolutions=resolutions,
                )
            )

            total_debit += (
                line_values["debit"]
            )

            total_credit += (
                line_values["credit"]
            )

            if (
                row["EcritureLet"] or ""
            ).strip():
                lettrage_count += 1

            line_commands.append(
                Command.create(
                    line_values
                )
            )

        # Check balance before creating the move.
        if abs(
            total_debit - total_credit
        ) > 0.005:

            raise UserError(
                self.env._(
                    "FEC entry '%(entry)s' in journal '%(journal)s' "
                    "is not balanced.\n"
                    "Debit: %(debit).2f\n"
                    "Credit: %(credit).2f",
                    entry=entry_num,
                    journal=journal_code,
                    debit=total_debit,
                    credit=total_credit,
                )
            )
        return line_commands, lettrage_count

    def _partner_resolutions(self, groups, ambiguities):
        """ The decisions of the simulation for the ambiguous FEC references: {reference: (decision, partner id,
        FEC name)}. A decision on a reference that is no longer ambiguous means the partners changed since. """
        pending_refs = {(row["CompAuxNum"] or "").strip() for rows in groups.values() for row in rows}
        if any(line.aux_num in pending_refs and line.aux_num not in ambiguities for line in self.ambiguity_ids):
            raise UserError(self.env._("Partner candidates have changed. Run the simulation again."))
        return {
            line.aux_num: (line.decision, line.partner_id.id, line.aux_lib)
            for line in self.ambiguity_ids if line.aux_num in ambiguities
        }

    def _action_import_company(self):
        self.ensure_one()

        groups, encoding = self._read_entry_groups()

        parsed_dates = {} if not self.dry_run else None
        parsed_rows = {} if not self.dry_run else None
        groups, skipped_moves, errors, report, ambiguities = self._preflight(
            groups, parsed_dates=parsed_dates, parsed_rows=parsed_rows
        )
        if self.dry_run:
            self._sync_partner_ambiguities(ambiguities)
            return self._dry_run_result(encoding, report)
        if errors:
            raise UserError(report)

        resolutions = self._partner_resolutions(groups, ambiguities)
        Move = self.env["account.move"]

        created_moves = 0
        created_lines = 0
        fec_lettrage_count = 0

        account_cache = {}
        journal_cache = {}
        partner_cache = {}
        currency_cache = {}

        existing_moves = self._find_existing_moves(groups)

        batch_values = []
        batch_line_count = 0
        created = Move

        def flush_batch():
            nonlocal created_moves, created_lines, batch_line_count, created
            if not batch_values:
                return
            moves = Move.create(batch_values)
            created |= moves
            created_moves += len(moves)
            created_lines += batch_line_count
            batch_values.clear()
            batch_line_count = 0

        # 4. Process each FEC entry.
        for (
            journal_code,
            entry_num,
            entry_date,
        ), rows in groups.items():

            if not journal_code:
                raise UserError(
                    self.env._("JournalCode must not be empty.")
                )

            if not entry_num:
                raise UserError(
                    self.env._("EcritureNum must not be empty.")
                )

            date_value, piece_date = parsed_dates[(journal_code, entry_num, entry_date)]

            if not date_value:
                raise UserError(
                    self.env._(
                        "EcritureDate must not be empty "
                        "for entry '%s'.", entry_num)
                )

            # Duplicate detection.
            existing_move = existing_moves.get((journal_code, entry_num))

            if existing_move:
                conflict = self._source_conflict(existing_move, rows)
                if conflict:
                    raise UserError(conflict)
                skipped_moves += 1
                continue

            journal = self._find_journal(
                journal_code,
                rows[0]["JournalLib"],
                journal_cache=journal_cache,
            )

            # Flush before preparing an entry that would exceed either limit.
            if batch_values and (
                len(batch_values) >= MAX_MOVES_PER_BATCH
                or batch_line_count + len(rows) > MAX_LINES_PER_BATCH
            ):
                flush_batch()

            line_commands, lettrage_count = self._prepare_entry_lines(
                rows, journal_code, entry_num, account_cache, partner_cache, currency_cache, parsed_rows,
                resolutions)
            fec_lettrage_count += lettrage_count

            # Source information.
            first_row = rows[0]

            piece_ref = (
                first_row["PieceRef"] or ""
            ).strip() or False

            source_hash = self._build_source_hash(
                rows
            )

            # Queue one complete entry; never split its lines.
            batch_values.append(
                {
                    "move_type": "entry",
                    "company_id": self.env.company.id,
                    "journal_id": journal.id,
                    "date": date_value,
                    "ref": piece_ref,
                    "fec_source_journal_code": (
                        journal_code
                    ),
                    "fec_source_entry_num": (
                        entry_num
                    ),
                    "fec_source_piece_ref": (
                        piece_ref
                    ),
                    "fec_source_piece_date": (
                        piece_date
                    ),
                    "fec_source_hash": (
                        source_hash
                    ),
                    "fec_source_file": (
                        self.file_name or ""
                    ),
                    "line_ids": line_commands,
                }
            )
            batch_line_count += len(line_commands)
            if (len(batch_values) >= MAX_MOVES_PER_BATCH
                    or batch_line_count >= MAX_LINES_PER_BATCH):
                flush_batch()

        flush_batch()

        # Post once all the entries exist, in the order of the file: Odoo
        # reconciles the lines of an EcritureLet when it posts them, so all
        # the lines of a letter must be there, whatever batch they came in.
        if self.post_moves and created:
            created.action_post()

        # 5. Result.
        result_parts = [
            self.env._("Company: %s", self.env.company.name),
            self.env._(
                "Import completed.\n"
                "Encoding: %(encoding)s\n"
                "Entries created: %(entries)s\n"
                "Lines created: %(lines)s\n"
                "Entries skipped (already imported): %(skipped)s",
                encoding=encoding,
                entries=created_moves,
                lines=created_lines,
                skipped=skipped_moves,
            )
        ]

        if fec_lettrage_count:
            if self.post_moves:
                result_parts.append(
                    self.env._(
                        "FEC matching numbers processed: %s\n"
                        "Imported entries were posted, so Odoo's "
                        "native reconciliation mechanism was "
                        "triggered.", fec_lettrage_count)
                )
            else:
                result_parts.append(
                    self.env._(
                        "Warning: %s imported lines contain "
                        "an EcritureLet value.\n"
                        "The entries were imported as drafts: "
                        "the lines are reconciled when all the "
                        "entries with the same EcritureLet are posted.", fec_lettrage_count)
                )

        self.result = "\n\n".join(
            result_parts
        )

        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Import FEC"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
            "context": dict(self.env.context, dialog_size="extra-large"),
        }

class FecImportPartnerAmbiguity(models.TransientModel):
    _name = "fec.import.partner.ambiguity"
    _description = "FEC partner matching ambiguity"
    _order = "aux_num, id"

    wizard_id = fields.Many2one("fec.import.wizard", required=True, ondelete="cascade", readonly=True)
    aux_num = fields.Char(string="FEC reference", required=True, readonly=True)
    aux_lib = fields.Char(string="FEC partner name", readonly=True)
    line_count = fields.Integer(string="FEC lines", readonly=True)
    candidate_ids = fields.Many2many("res.partner", string="Existing candidates", readonly=True)
    decision = fields.Selection([
        ("pending", "To decide"), ("reuse", "Reuse existing partner"),
        ("create", "Create distinct partner"),
    ], required=True, default="pending")
    partner_id = fields.Many2one("res.partner", string="Selected partner")
