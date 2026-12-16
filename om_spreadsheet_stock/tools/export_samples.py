""" Write the sample dashboard, shown by the Dashboards app to the databases without any transfer.

The sample is the dashboard with the values it shows on a database with data, and no formula nor data source:

    python3 om_spreadsheet_stock/tools/export_samples.py http://localhost:8069 DATABASE admin admin

Needs Playwright (pip install playwright && playwright install chromium). Not loaded by Odoo.
"""
import json
import os
import sys

SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'files',
                      'warehouse_operations_sample_dashboard.json')

EXPORT_JS = r"""
async () => {
    const { helpers } = odoo.loader.modules.get("@odoo/o-spreadsheet");
    const loader = odoo.__WOWL_DEBUG__.root.env.services.spreadsheet_dashboard_loader;
    const model = loader.getActiveDashboard().model;
    const isLoading = () => model.getters.getSheetIds().some((sheetId) => {
        for (let row = 0; row < model.getters.getNumberRows(sheetId); row++) {
            for (let col = 0; col < model.getters.getNumberCols(sheetId); col++) {
                const cell = model.getters.getEvaluatedCell({ sheetId, col, row });
                if (cell.type === "error" && String(cell.message || cell.value).includes("Loading")) {
                    return true;
                }
            }
        }
        return false;
    });
    for (let attempt = 0; attempt < 150 && isLoading(); attempt++) {
        await new Promise((resolve) => setTimeout(resolve, 200));
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));

    const data = model.exportData();
    const formatIds = Object.fromEntries(Object.entries(data.formats || {}).map(([id, fmt]) => [fmt, id]));
    const formatId = (fmt) => {
        if (!formatIds[fmt]) {
            const id = String(Object.keys(data.formats).length + 1);
            data.formats[id] = fmt;
            formatIds[fmt] = id;
        }
        return Number(formatIds[fmt]);
    };
    // every value on screen becomes a plain cell, the spilled tables included
    for (const sheet of data.sheets) {
        const cells = {};
        for (let row = 0; row < model.getters.getNumberRows(sheet.id); row++) {
            for (let col = 0; col < model.getters.getNumberCols(sheet.id); col++) {
                const cell = model.getters.getEvaluatedCell({ sheetId: sheet.id, col, row });
                if (cell.type === "empty" || cell.type === "error" || cell.value === "" || cell.value === null) {
                    continue;
                }
                const xc = helpers.toXC(col, row);
                cells[xc] = typeof cell.value === "boolean" ? (cell.value ? "TRUE" : "FALSE") : String(cell.value);
                if (cell.format && !(sheet.formats || {})[xc]) {
                    sheet.formats = sheet.formats || {};
                    sheet.formats[xc] = formatId(cell.format);
                }
            }
        }
        sheet.cells = cells;
    }
    // the charts reading the models read the values they show, written next to the data
    const dataSheet = data.sheets.find((sheet) => sheet.name === "Data");
    let column = 20;
    for (const sheet of data.sheets) {
        for (const figure of sheet.figures) {
            if (figure.tag !== "carousel") {
                continue;
            }
            for (const [chartId, definition] of Object.entries(figure.data.chartDefinitions || {})) {
                if (definition.dataSource?.type !== "odoo") {
                    continue;
                }
                const runtime = model.getters.getChartRuntime(chartId);
                const chartData = runtime?.chartJsConfig?.data || { labels: [], datasets: [] };
                const labels = chartData.labels || [];
                const series = chartData.datasets || [];
                const last = Math.max(labels.length, 1);
                labels.forEach((text, index) => {
                    dataSheet.cells[helpers.toXC(column, index + 1)] = String(text);
                });
                const dataSets = series.map((set, position) => {
                    const col = column + 1 + position;
                    dataSheet.cells[helpers.toXC(col, 0)] = set.label || "";
                    labels.forEach((_, index) => {
                        dataSheet.cells[helpers.toXC(col, index + 1)] = String(set.data[index] ?? 0);
                    });
                    return {
                        dataSetId: String(position),
                        dataRange: `Data!${helpers.toXC(col, 0)}:${helpers.toXC(col, last)}`,
                    };
                });
                figure.data.chartDefinitions[chartId] = {
                    type: definition.type,
                    title: definition.title,
                    legendPosition: definition.legendPosition,
                    stacked: definition.stacked,
                    horizontal: definition.horizontal,
                    humanize: true,
                    dataSource: {
                        type: "range",
                        labelRange: `Data!${helpers.toXC(column, 1)}:${helpers.toXC(column, last)}`,
                        dataSets,
                        dataSetsHaveTitle: true,
                    },
                    dataSetStyles: {},
                };
                column += 1 + series.length;
            }
            figure.data.fieldMatching = {};
        }
    }
    // a figure opening the records of a data source opens nothing without it
    for (const [figureId, link] of Object.entries(data.odooLinkReferences || {})) {
        if (link.type === "dataSource") {
            delete data.odooLinkReferences[figureId];
        }
    }
    // the expiring lots are shown by some databases only
    data.sheets = data.sheets.filter((sheet) => sheet.name !== "Expiry");
    data.sheets[0].figures = data.sheets[0].figures.filter(
        (figure) => !JSON.stringify(figure.data).includes("Expiry!")
    );
    data.pivots = {};
    data.pivotNextId = 1;
    data.lists = {};
    data.listNextId = 1;
    data.globalFilters = [];
    return data;
}
"""


def main(url, database, login, password):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={'width': 1500, 'height': 1000})
        page.request.post(f'{url}/web/session/authenticate', data={
            'jsonrpc': '2.0', 'params': {'db': database, 'login': login, 'password': password},
        })
        page.goto(f'{url}/odoo/action-spreadsheet_dashboard.ir_actions_dashboard_action')
        page.wait_for_selector('.o_spreadsheet_dashboard_action', timeout=60000)
        page.click('.o_search_panel_section li:has-text("Warehouse Operations")')
        page.wait_for_timeout(3000)
        with open(SAMPLE, 'w', encoding='utf-8') as file:
            json.dump(page.evaluate(EXPORT_JS), file, indent=4, ensure_ascii=False)
            file.write('\n')
        print('written', SAMPLE)
        browser.close()


if __name__ == '__main__':
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
