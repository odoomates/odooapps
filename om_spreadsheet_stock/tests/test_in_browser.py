import json

from odoo import Command
from odoo.tests import HttpCase, tagged

# Opens the dashboard, waits for its data and compares the cards; fails on a cell in error
CHECK_JS = """
(async () => {
    const expected = %(expected)s;
    const { helpers } = odoo.loader.modules.get("@odoo/o-spreadsheet");
    const loader = odoo.__WOWL_DEBUG__.root.env.services.spreadsheet_dashboard_loader;
    if (!loader.getDashboardGroups().length) {
        await loader.load();
    }
    const found = loader.getDashboardGroups().flatMap((group) => group.dashboards)
        .find((dashboard) => dashboard.data.name === "Warehouse Operations");
    const dashboard = loader.getDashboard(found.data.id);
    await dashboard.promise;
    const model = dashboard.model;
    let errors = [];
    for (let attempt = 0; attempt < 150; attempt++) {
        errors = [];
        let loading = false;
        for (const sheetId of model.getters.getSheetIds()) {
            for (let row = 0; row < model.getters.getNumberRows(sheetId); row++) {
                for (let col = 0; col < model.getters.getNumberCols(sheetId); col++) {
                    const cell = model.getters.getEvaluatedCell({ sheetId, col, row });
                    if (cell.type !== "error") {
                        continue;
                    }
                    const message = String(cell.message || cell.value);
                    if (message.includes("Loading")) {
                        loading = true;
                    } else {
                        errors.push(`${model.getters.getSheetName(sheetId)}!${helpers.toXC(col, row)}: ${message}`);
                    }
                }
            }
        }
        if (!loading) {
            break;
        }
        await new Promise((resolve) => setTimeout(resolve, 200));
    }
    const sheetId = model.getters.getSheetIdByName("Data");
    const values = {};
    for (let row = 1; row < 13; row++) {
        const value = (col) => model.getters.getEvaluatedCell({ sheetId, col, row }).value;
        values[value(0)] = [value(1), value(2)];
    }
    for (const [title, pair] of Object.entries(expected)) {
        if (JSON.stringify(values[title]) !== JSON.stringify(pair)) {
            errors.push(`${title} is ${JSON.stringify(values[title])}, expected ${JSON.stringify(pair)}`);
        }
    }
    if (errors.length) {
        console.error("Dashboard errors:\\n" + errors.join("\\n"));
    } else {
        console.log("test successful");
    }
})();
"""


@tagged('post_install', '-at_install')
class TestWarehouseDashboardInBrowser(HttpCase):

    def test_dashboard(self):
        company = self.env['res.company'].create({'name': 'Dashboard Browser Company'})
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        self.env.ref('base.user_admin').write({
            'company_ids': [Command.link(company.id)], 'company_id': company.id, 'tz': 'UTC',
            'group_ids': [Command.link(self.env.ref('stock.group_stock_manager').id)],
        })
        product = self.env['product.product'].create({'name': 'Dashboard Browser Product', 'is_storable': True})
        supplier = self.env.ref('stock.stock_location_suppliers')
        receipts = self.env['stock.picking'].with_company(company).create([{
            'picking_type_id': warehouse.in_type_id.id,
            'location_id': supplier.id,
            'location_dest_id': warehouse.lot_stock_id.id,
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom_qty': 5, 'uom_id': product.uom_id.id,
                'location_id': supplier.id, 'location_dest_id': warehouse.lot_stock_id.id, 'company_id': company.id,
            })],
        } for _index in range(3)])
        receipts.action_confirm()
        receipts[0].move_ids.write({'quantity': 5, 'picked': True})
        receipts[0].button_validate()
        self.browser_js(
            '/odoo/action-spreadsheet_dashboard.ir_actions_dashboard_action',
            CHECK_JS % {'expected': json.dumps({
                'To Receive Today': [2, 0], 'To Ship Today': [0, 0], 'Late Transfers': [0, 0],
                'Transfers Done': [1, 1], 'Done on Time': [1, 0], 'Backorder Rate': [0, 0],
                'Count Accuracy': ['-', 0], 'Negative Stock': [0, 0],
            })},
            ready="!!(odoo.__WOWL_DEBUG__ && document.querySelector('.o_spreadsheet_dashboard_action'))",
            login='admin', timeout=180)
