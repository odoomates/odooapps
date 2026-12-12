from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round

from . import debweb_xml
from .regime import (
    ARRIVAL_REGIMES,
    CN8_RE,
    DEPARTMENT_RE,
    DISPATCH_REGIMES,
    NATURE_A_CODES,
    NATURE_B_CODES,
    REGIMES,
    SURVEY_REGIMES,
    TRANSPORT_CODES,
    VAT_FR_RE,
    VAT_SUMMARY_REGIMES,
    department_from_zip,
    fr_regime,
    normalize_vat,
)

SOFTWARE = 'Odoo Mates'
FRENCH_CHARTS = ('fr', 'fr_comp', 'fr_asso')
REFUND_TYPES = ('out_refund', 'in_refund')
PRIVATE_CUSTOMER_VAT = 'QN999999999999'


class OmIntrastatDeclaration(models.Model):
    _inherit = 'om.intrastat.declaration'

    om_fr_is_french = fields.Boolean(compute='_compute_om_fr_info', string='French Company')
    om_fr_survey_due = fields.Boolean(
        compute='_compute_om_fr_info', string='Statistical Survey Due',
        help="The company is in the statistical survey (EMEBI) of this flow for the year.")
    om_fr_vat_summary_due = fields.Boolean(
        compute='_compute_om_fr_info', string='VAT Summary Statement Due',
        help="Dispatches with régime 21, 25, 26 or 31 are listed in the VAT summary statement of the month, "
             "whatever their amount.")

    @api.depends('company_id', 'flow', 'year', 'line_ids.om_fr_regime')
    def _compute_om_fr_info(self):
        for decl in self:
            french = decl._om_fr_is_french()
            decl.om_fr_is_french = french
            year = decl._om_fr_year() if french else self.env['om.l10n.fr.intrastat.year']
            decl.om_fr_survey_due = bool(year[f'survey_{decl.flow}']) if year and decl.flow else False
            decl.om_fr_vat_summary_due = french and decl.flow == 'dispatch' and any(
                line.om_fr_regime in VAT_SUMMARY_REGIMES for line in decl.line_ids)

    def _om_fr_is_french(self):
        """ The French rules apply to a company in France with a French chart of accounts. """
        self.ensure_one()
        company = self.company_id
        return bool(company) and self._om_intrastat_company_country().code == 'FR' \
            and company.root_id.chart_template in FRENCH_CHARTS

    def _om_fr_year(self):
        self.ensure_one()
        return self.env['om.l10n.fr.intrastat.year'].search(
            [('company_id', '=', self.company_id.id), ('year', '=', self.year)], limit=1)

    def _om_fr_survey_value(self):
        """ Value of the lines of the statistical survey of these declarations. """
        total = 0.0
        for decl in self:
            regimes = SURVEY_REGIMES.get(decl.flow, ())
            total += sum(line.value for line in decl.line_ids if line.om_fr_regime in regimes)
        return total

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    def _om_fr_department_address(self, aml):
        """ Address of the warehouse the goods of the line left or arrived at, when the sale or purchase apps
        tell it. """
        warehouse = False
        if 'sale_line_ids' in aml._fields:
            orders = aml.sale_line_ids.order_id
            if orders and 'warehouse_id' in orders._fields:
                warehouse = orders[:1].warehouse_id
        if not warehouse and 'purchase_line_id' in aml._fields:
            order = aml.purchase_line_id.order_id
            if order and 'picking_type_id' in order._fields:
                warehouse = order.picking_type_id.warehouse_id
        return warehouse.partner_id if warehouse else self.env['res.partner']

    def _om_fr_department(self, aml):
        """ Department of origin (dispatches) or destination (arrivals) of the goods of an invoice line. """
        move = aml.move_id
        if move.om_fr_intrastat_department:
            return move.om_fr_intrastat_department.strip().upper()
        address = self._om_fr_department_address(aml)
        if address and address.country_id.code == 'FR' and department_from_zip(address.zip):
            return department_from_zip(address.zip)
        company = self.company_id
        if company.om_intrastat_region:
            return company.om_intrastat_region.strip().upper()
        return department_from_zip(company.zip)

    def _om_intrastat_line_values(self, aml):
        vals, missing = super()._om_intrastat_line_values(aml)
        if not vals or not self._om_fr_is_french():
            return vals, missing
        move = aml.move_id
        refund = move.move_type in REFUND_TYPES and self.company_id.om_intrastat_credit_note_mode == 'negative'
        if refund and self.flow == 'arrival':
            # commercial adjustments are not part of the statistical survey and arrivals have no VAT summary
            return None, False
        transaction = self.env['om.intrastat.transaction'].browse(vals.get('transaction_id'))
        regime = move.om_fr_intrastat_regime or fr_regime(
            self.flow, transaction.code, vals.get('partner_vat'), refund=refund,
            triangular=move.om_fr_intrastat_triangular)
        if refund:
            # a credit note is a line of its own in the VAT summary statement (régime 25), with a positive value
            for field in self._om_intrastat_sum_fields():
                vals[field] = -(vals.get(field) or 0.0)
        if regime == '29' and not vals.get('partner_vat') and transaction.code == '12':
            # code of the customs for a private customer without VAT number (distance sales, nature 12)
            vals['partner_vat'] = PRIVATE_CUSTOMER_VAT
        vals['om_fr_regime'] = regime
        vals['region'] = self._om_fr_department(aml) or False
        return vals, missing

    @api.model
    def _om_intrastat_group_fields(self):
        return super()._om_intrastat_group_fields() + ['om_fr_regime']

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _om_intrastat_issues(self):
        issues = super()._om_intrastat_issues()
        if not self._om_fr_is_french():
            return issues
        _ = self.env._
        allowed = ARRIVAL_REGIMES if self.flow == 'arrival' else DISPATCH_REGIMES
        lines = self.line_ids
        checks = [
            (lines.filtered(lambda line: line.om_fr_regime not in allowed),
             self.env._("Lines without a régime of this flow: %(count)s")),
            (lines.filtered(lambda line: line.om_fr_regime in SURVEY_REGIMES[self.flow]
                            and not DEPARTMENT_RE.match(line.region or '')),
             self.env._("Lines without a mainland department (01 to 95, 2A, 2B): %(count)s")),
            (lines.filtered(lambda line: line.om_fr_regime in SURVEY_REGIMES[self.flow]
                            and self._om_fr_round(line.value) <= 0),
             self.env._("Lines of the statistical survey with a value under one euro, left out of the file: "
                        "%(count)s")),
        ]
        for records, message in checks:
            if records:
                issues.append(message % {'count': len(records)})
        year = self._om_fr_year()
        flows = dict(self._fields['flow']._description_selection(self.env))
        if not year:
            issues.append(self.env._(
                "No French EMEBI year %(year)s for the company: set the statistical survey and the threshold in "
                "Configuration, Intrastat, French EMEBI Years.", year=self.year))
        elif not year[f'survey_{self.flow}'] and year[f'above_{self.flow}']:
            issues.append(self.env._(
                "%(flow)s of %(year)s are above the threshold of %(threshold)s but the company is not marked in "
                "the statistical survey: check whether the customs sent you a letter (lettre-avis).",
                flow=flows[self.flow], year=self.year,
                threshold=self.currency_id.format(year[f'threshold_{self.flow}'])))
        return issues

    def _om_fr_round(self, amount):
        """ Values and masses in whole units, rounded half up: under 500 g the mass is 0. """
        return int(float_round(amount, precision_digits=0))

    def _om_fr_round_units(self, amount):
        """ Supplementary units in whole units; between 0 and 1 they are 1. """
        rounded = int(float_round(amount, precision_digits=0))
        return 1 if amount > 0 and not rounded else rounded

    def _om_fr_check_declarant(self, errors):
        """ The company data of the envelope; appends the problems to errors. """
        _ = self.env._
        company = self.company_id
        if company.currency_id.name != 'EUR':
            errors.append(self.env._("The company currency must be the euro."))
        if not company.om_fr_intrastat_approval or not company.om_fr_intrastat_approval.isalnum():
            errors.append(self.env._("Set the DEBWEB2 approval number of the company (4 letters or digits) in the "
                            "settings: the customs collection centre gives it for DTI+ files."))
        if not VAT_FR_RE.match(normalize_vat(company.vat)):
            errors.append(self.env._(
                "The VAT number of the company must be a French one (FR, 2 characters, the SIREN)."))
        siret = (company.l10n_fr_siret or '').replace(' ', '')
        if not (len(siret) == 14 and siret.isdigit()):
            errors.append(self.env._("Set the SIRET of the company (14 digits)."))
        elif normalize_vat(company.vat)[4:13] != siret[:9]:
            errors.append(self.env._("The SIRET of the company does not start with the SIREN of its VAT number."))
        if company.om_fr_intrastat_declarant == 'agent':
            agent = company.om_fr_intrastat_agent_id
            agent_siret = (agent.l10n_fr_siret or '').replace(' ', '')
            if not agent or not VAT_FR_RE.match(normalize_vat(agent.vat)) or not (
                    len(agent_siret) == 14 and agent_siret.isdigit()):
                errors.append(self.env._(
                    "Set the agent filing the declarations, with its French VAT number and SIRET."))

    def _om_fr_survey_items(self):
        """ Items of the statistical survey: the lines of régimes 11/19 or 21/29, added up by the data of the
        survey (the delivery terms are not asked), values of zero left out. Returns (items, errors). """
        _ = self.env._
        regimes = SURVEY_REGIMES[self.flow]
        errors = []
        groups = {}
        for line in self.line_ids.filtered(lambda line: line.om_fr_regime in regimes):
            label = f'{line.code_id.code or "?"} {line.country_id.code or "?"}'
            nature = line.transaction_id.code or ''
            if not CN8_RE.match(line.code_id.code or ''):
                errors.append(self.env._("%(line)s: the commodity code must have 8 digits.", line=label))
            if not line.country_id:
                errors.append(self.env._("%(line)s: partner country missing.", line=label))
            if not line.origin_country_id:
                errors.append(self.env._("%(line)s: country of origin missing.", line=label))
            if len(nature) != 2 or nature[0] not in NATURE_A_CODES or nature[1] not in NATURE_B_CODES:
                errors.append(self.env._("%(line)s: nature of transaction %(nature)s is not a code of the survey.",
                                line=label, nature=nature or '-'))
            if not line.transport_mode or line.transport_mode not in TRANSPORT_CODES:
                errors.append(self.env._("%(line)s: mode of transport missing.", line=label))
            if not DEPARTMENT_RE.match(line.region or ''):
                errors.append(self.env._("%(line)s: department %(department)s is not a mainland department.",
                                line=label, department=line.region or '-'))
            partner_vat = normalize_vat(line.partner_vat)
            if self.flow == 'dispatch' and not partner_vat:
                errors.append(self.env._("%(line)s: VAT number of the customer missing (for a private person write "
                                "QN999999999999, for a business without VAT number QT999999999999, when unknown "
                                "QV999999999999).", line=label))
            key = (line.code_id.code, self._om_intrastat_country_code(line.country_id),
                   self._om_intrastat_country_code(line.origin_country_id),
                   partner_vat if self.flow == 'dispatch' else '', line.om_fr_regime, nature,
                   line.transport_mode or '', line.region or '')
            group = groups.setdefault(key, {'mass': 0.0, 'units': 0.0, 'value': 0.0, 'su': False})
            group['mass'] += line.net_mass
            group['units'] += line.supplementary_units
            group['value'] += line.value
            group['su'] = group['su'] or bool(line.code_id.supplementary_unit)
        items = []
        for (cn8, country, origin, partner_vat, regime, nature, transport, region), group in groups.items():
            amount = self._om_fr_round(group['value'])
            if amount <= 0:
                continue
            units = self._om_fr_round_units(group['units']) if group['su'] else None
            if units is not None and units <= 0:
                errors.append(self.env._("%(code)s %(country)s: supplementary units missing.",
                                         code=cn8, country=country))
            items.append({
                'cn8': cn8, 'country': country, 'origin': origin,
                'net_mass': max(self._om_fr_round(group['mass']), 0), 'quantity_su': units, 'amount': amount,
                'partner_id': partner_vat, 'regime': regime, 'nature_a': nature[:1], 'nature_b': nature[1:2],
                'transport': transport, 'region': region,
            })
        return items, errors

    def _om_fr_vat_summary_items(self):
        """ Items of the VAT summary statement: the dispatches of régimes 21, 25, 26 and 31 added up by customer
        VAT number and régime. Returns (items, errors). """
        _ = self.env._
        errors = []
        groups = {}
        for line in self.line_ids.filtered(lambda line: line.om_fr_regime in VAT_SUMMARY_REGIMES):
            partner_vat = normalize_vat(line.partner_vat)
            if len(partner_vat) < 4 or not partner_vat[:2].isalpha():
                errors.append(self.env._(
                    "%(code)s %(country)s, régime %(regime)s: VAT number of the customer missing or "
                    "without its country code.", code=line.code_id.code or '?',
                    country=line.country_id.code or '?', regime=line.om_fr_regime))
            key = (partner_vat, line.om_fr_regime)
            groups[key] = groups.get(key, 0.0) + line.value
        items = []
        for (partner_vat, regime), value in sorted(groups.items()):
            amount = self._om_fr_round(value)
            if amount <= 0:
                errors.append(self.env._("%(vat)s, régime %(regime)s: the value must be positive (%(amount)s).",
                                vat=partner_vat or '-', regime=regime, amount=amount))
            items.append({'amount': amount, 'partner_id': partner_vat, 'regime': regime})
        return items, errors

    def _om_fr_check(self, kind):
        """ All checks of a French file; raises with the full list. Returns the items. """
        self.ensure_one()
        _ = self.env._
        if not self._om_fr_is_french():
            raise UserError(self.env._("The DEBWEB2 files are for companies in France."))
        errors = []
        self._om_fr_check_declarant(errors)
        if kind == 'survey':
            year = self._om_fr_year()
            if not year or not year[f'survey_{self.flow}']:
                flows = dict(self._fields['flow']._description_selection(self.env))
                errors.append(self.env._(
                    "The company is not in the statistical survey of %(flow)s for %(year)s. Tick it in "
                    "Configuration, Intrastat, French EMEBI Years when the customs sent you a letter (lettre-avis).",
                    flow=flows[self.flow].lower(), year=self.year))
            items, item_errors = self._om_fr_survey_items()
        else:
            if self.flow != 'dispatch':
                errors.append(self.env._("The VAT summary statement lists dispatches only."))
            items, item_errors = self._om_fr_vat_summary_items()
        errors += item_errors
        if not items and not errors:
            errors.append(self.env._("No line to declare in this file."))
        if errors:
            raise UserError(self.env._("The DEBWEB2 file cannot be made yet:\n%(errors)s",
                              errors='\n'.join(f'- {error}' for error in errors)))
        return items

    def _om_intrastat_check_export(self):
        res = super()._om_intrastat_check_export()
        if self.export_format == 'fr_debweb_survey':
            self._om_fr_check('survey')
        elif self.export_format == 'fr_debweb_vat':
            self._om_fr_check('vat')
        return res

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    @api.model
    def _om_intrastat_export_formats(self):
        formats = super()._om_intrastat_export_formats()
        declaration = self[:1] or self.new({'company_id': self.env.company.id})
        if not declaration._om_fr_is_french():
            return formats
        survey = self.env._("France: DEBWEB2 XML, statistical survey (EMEBI)")
        vat_summary = self.env._("France: DEBWEB2 XML, VAT summary statement")
        return formats + [('fr_debweb_survey', survey), ('fr_debweb_vat', vat_summary)]

    def _om_intrastat_export_columns(self):
        columns = super()._om_intrastat_export_columns()
        if self._om_fr_is_french():
            columns.insert(3, (self.env._("Régime"), lambda line: line.om_fr_regime or ''))
        return columns

    def _om_fr_identifier(self, partner):
        """ VAT number followed by the 5 digits of the SIRET after the SIREN (18 characters). """
        siret = (partner.l10n_fr_siret or '').replace(' ', '')
        return normalize_vat(partner.vat) + siret[9:14]

    def _om_fr_envelope(self):
        company = self.company_id
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        sender = company.om_fr_intrastat_agent_id if company.om_fr_intrastat_declarant == 'agent' \
            else company.partner_id
        return {
            'envelope_id': company.om_fr_intrastat_approval.strip().upper(),
            'date': now.strftime('%Y-%m-%d'),
            'time': now.strftime('%H:%M:%S'),
            'party_type': 'TDP' if company.om_fr_intrastat_declarant == 'agent' else 'PSI',
            'party_id': self._om_fr_identifier(sender),
            # the schema takes 14 characters for the name of the sender and of the software
            'party_name': (sender.name or '')[:14].strip(),
            'software': SOFTWARE[:14],
        }

    def _om_fr_export(self, kind):
        self.ensure_one()
        items = self._om_fr_check(kind)
        number = self.env['ir.sequence'].sudo().next_by_code('om.l10n.fr.intrastat.debweb') or '1'
        declaration = {
            'declaration_id': number[-6:].zfill(6),
            'period': f'{self.year}-{int(self.month):02d}',
            'psi_id': self._om_fr_identifier(self.company_id.partner_id),
            'type_code': debweb_xml.TYPE_SURVEY if kind == 'survey' else debweb_xml.TYPE_VAT_SUMMARY,
            'flow_code': 'A' if self.flow == 'arrival' else 'D',
            'items': items,
        }
        content = debweb_xml.build_instat(self._om_fr_envelope(), [declaration])
        prefix = 'emebi' if kind == 'survey' else 'etat_recapitulatif'
        return f'deb_{prefix}_{self.flow}_{self.year}_{int(self.month):02d}.xml', content

    def _om_intrastat_export_fr_debweb_survey(self):
        return self._om_fr_export('survey')

    def _om_intrastat_export_fr_debweb_vat(self):
        return self._om_fr_export('vat')


class OmIntrastatDeclarationLine(models.Model):
    _inherit = 'om.intrastat.declaration.line'

    om_fr_regime = fields.Selection(
        REGIMES, string='Régime',
        help="French régime code: 11/19 arrivals, 21/29 dispatches of the statistical survey; 21, 25, 26 and 31 "
             "are listed in the VAT summary statement.")
