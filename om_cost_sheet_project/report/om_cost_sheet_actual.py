from odoo import fields, models
from odoo.tools import SQL


class OmCostSheetActual(models.Model):
    """ What was estimated on the cost sheets of a project, what it cost, and what is ordered and not billed yet """
    _name = 'om.cost.sheet.actual'
    _description = "Estimate and Actual Cost"
    _auto = False
    _order = 'project_id, cost_type, date'

    name = fields.Char(string="Description", readonly=True)
    date = fields.Date(readonly=True)
    project_id = fields.Many2one('project.project', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    cost_type = fields.Selection([
        ('material', "Material"),
        ('labour', "Labour"),
        ('machine', "Machine"),
        ('subcontract', "Subcontracting"),
        ('other', "Other"),
        ('overhead', "Overheads"),
    ], string="Kind of Cost", readonly=True)
    source = fields.Selection([
        ('estimate', "Cost Sheet"),
        ('actual', "Actual Cost"),
        ('ordered', "Purchase Order"),
    ], readonly=True)
    estimate = fields.Monetary(string="Estimated", readonly=True)
    actual = fields.Monetary(readonly=True)
    ordered = fields.Monetary(string="Ordered, Not Billed", readonly=True)
    difference = fields.Monetary(
        string="Left", readonly=True, help="The estimate, less the actual cost and what is ordered.")

    @property
    def _table_sql(self):
        rows = SQL(" UNION ALL ").join(self._get_queries())
        return SQL(
            """ (SELECT row_number() OVER (ORDER BY source, record_id, cost_type) AS id, name, date, project_id,
                       company_id, currency_id, cost_type, source, estimate, actual, ordered,
                       estimate - actual - ordered AS difference
                  FROM (%s) AS costs) """, rows, to_flush=self._get_source_fields())

    def _get_source_fields(self):
        """ :return: the fields the queries read, saved before they run """
        names = {
            'om.cost.sheet': ['title', 'date', 'project_id', 'company_id', 'state', 'amount_overhead'],
            'om.cost.sheet.line': ['name', 'sheet_id', 'cost_type', 'subtotal'],
            'account.analytic.line': [
                'name', 'date', 'account_id', 'company_id', 'amount', 'category', 'product_id', 'general_account_id',
                'om_cost_type'],
            'project.project': ['account_id'],
            'purchase.order': ['name', 'date_order', 'company_id', 'currency_rate', 'state'],
            'purchase.order.line': [
                'name', 'order_id', 'product_id', 'product_qty', 'price_subtotal', 'qty_invoiced',
                'analytic_distribution'],
        }
        return [
            self.env[model]._fields[name] for model, fields_read in names.items() if model in self.env
            for name in fields_read]

    def _get_queries(self):
        queries = [self._query_estimate(), self._query_overheads(), self._query_actual()]
        if 'purchase.order.line' in self.env:
            queries.append(self._query_ordered())
        return queries

    def _query_estimate(self):
        return SQL(
            """ SELECT line.id AS record_id, line.name, sheet.date, sheet.project_id, sheet.company_id,
                       company.currency_id, line.cost_type, 'estimate' AS source, line.subtotal AS estimate,
                       0.0 AS actual, 0.0 AS ordered
                  FROM om_cost_sheet_line line
                  JOIN om_cost_sheet sheet ON sheet.id = line.sheet_id
                  JOIN res_company company ON company.id = sheet.company_id
                 WHERE sheet.project_id IS NOT NULL
                   AND sheet.state IN ('draft', 'to_approve', 'approved') """)

    def _query_overheads(self):
        return SQL(
            """ SELECT sheet.id, sheet.title, sheet.date, sheet.project_id, sheet.company_id, company.currency_id,
                       'overhead', 'estimate', sheet.amount_overhead, 0.0, 0.0
                  FROM om_cost_sheet sheet
                  JOIN res_company company ON company.id = sheet.company_id
                 WHERE sheet.project_id IS NOT NULL
                   AND sheet.amount_overhead != 0
                   AND sheet.state IN ('draft', 'to_approve', 'approved') """)

    def _query_actual(self):
        """ The analytic items of the account of the project, but the sales """
        labour = SQL("FALSE")
        if 'employee_id' in self.env['account.analytic.line']._fields:
            labour = SQL("aal.employee_id IS NOT NULL AND aal.project_id IS NOT NULL")
        return SQL(
            """ SELECT aal.id, aal.name, aal.date, project.id, aal.company_id, company.currency_id,
                       COALESCE(aal.om_cost_type, CASE
                           WHEN %s THEN 'labour'
                           WHEN template.type = 'service' THEN 'subcontract'
                           WHEN template.id IS NOT NULL THEN 'material'
                           WHEN aal.category = 'manufacturing_order' THEN 'machine'
                           ELSE 'other' END),
                       'actual', 0.0, -aal.amount, 0.0
                  FROM account_analytic_line aal
                  JOIN project_project project ON project.account_id = aal.account_id
                  JOIN res_company company ON company.id = aal.company_id
             LEFT JOIN product_product product ON product.id = aal.product_id
             LEFT JOIN product_template template ON template.id = product.product_tmpl_id
             LEFT JOIN account_account account ON account.id = aal.general_account_id
                 WHERE aal.category IS DISTINCT FROM 'invoice'
                   AND COALESCE(account.account_type, '') NOT IN ('income', 'income_other') """, labour)

    def _query_ordered(self):
        return SQL(
            """ SELECT line.id, CONCAT_WS(': ', purchase.name, NULLIF(line.name, '')), purchase.date_order::date,
                       project.id, purchase.company_id,
                       company.currency_id,
                       CASE WHEN template.type = 'service' THEN 'subcontract'
                            WHEN template.id IS NOT NULL THEN 'material'
                            ELSE 'other' END,
                       'ordered', 0.0, 0.0,
                       line.price_subtotal / COALESCE(NULLIF(purchase.currency_rate, 0), 1)
                           * (1 - COALESCE(line.qty_invoiced, 0) / line.product_qty)
                           * distribution.percentage::numeric / 100
                  FROM purchase_order_line line
                  JOIN purchase_order purchase ON purchase.id = line.order_id
                  JOIN res_company company ON company.id = purchase.company_id
            CROSS JOIN LATERAL jsonb_each_text(line.analytic_distribution) AS distribution(accounts, percentage)
                  JOIN project_project project
                    ON project.account_id::text = ANY(string_to_array(distribution.accounts, ','))
             LEFT JOIN product_product product ON product.id = line.product_id
             LEFT JOIN product_template template ON template.id = product.product_tmpl_id
                 WHERE purchase.state = 'purchase'
                   AND line.product_qty > COALESCE(line.qty_invoiced, 0) """)

    def _get_actual_costs(self, projects):
        """ :return: {project id: actual cost} """
        return {
            project.id: amount for project, amount in self._read_group(
                [('project_id', 'in', projects.ids), ('source', '=', 'actual')], ['project_id'], ['actual:sum'])}

    def _get_project_action(self, projects):
        action = self.env['ir.actions.act_window']._for_xml_id('om_cost_sheet_project.om_cost_sheet_actual_action')
        action['domain'] = [('project_id', 'in', projects.ids)]
        if len(projects) == 1:
            action['display_name'] = self.env._("Estimate and Actual: %s", projects.sudo().display_name)
        return action
