import { _t } from "@web/core/l10n/translation";
import * as spreadsheet from "@odoo/o-spreadsheet";
import { EvaluationError } from "@odoo/o-spreadsheet";
import { navigateTo } from "@spreadsheet/actions/helpers";
import { OdooEvaluationPlugin } from "@spreadsheet/plugins";
import { toServerDateString } from "@spreadsheet/helpers/helpers";
import { computeFormatFromCurrency } from "@spreadsheet/currency/helpers";

const { clickableCellRegistry, functionRegistry, evaluationPluginRegistry } = spreadsheet.registries;
const { arg, toBoolean, toJsDate, toNumber, toString } = spreadsheet.helpers;
const { astToFormula } = spreadsheet;

const FIGURE = "OM.ACCOUNT.FIGURE";
const TOP = "OM.ACCOUNT.TOP";
// the columns of a table: name, value, share of the total, comparison, change
const NAME_COLUMN = 0;
const PREVIOUS_COLUMN = 3;
const CHANGE_COLUMN = 4;
const PERCENT_FORMAT = "0.0%";

// the field of the journal items each filter of a dashboard applies to, by the model of the filter
const FILTER_FIELDS = {
    "res.partner": "partner_id",
    "product.category": "product_id.categ_id",
    "account.tax": "tax_line_id",
};

function toServerDate(value, locale) {
    if (value?.value === undefined || value.value === null || value.value === "") {
        return false;
    }
    // with two digits for the month and the day, as the records opened are searched with these dates
    return toServerDateString(toJsDate(value, locale))
        .split("-")
        .map((part) => part.padStart(2, "0"))
        .join("-");
}

function datesDomain(dateFrom, dateTo) {
    const domain = [];
    if (dateFrom) {
        domain.push(["date", ">=", dateFrom]);
    }
    if (dateTo) {
        domain.push(["date", "<=", dateTo]);
    }
    return domain;
}

/**
 * The figures of the finance dashboards: the same figure gives the value of a cell, the rows of a table and the
 * journal items a click on it opens. The filters of the dashboard apply to all of them.
 */
export class OmFiguresPlugin extends OdooEvaluationPlugin {
    static getters = /** @type {const} */ ([
        "getOmFigureArgs",
        "getOmFigure",
        "getOmTopArgs",
        "getOmTop",
        "getOmFigureRecordsDomain",
    ]);

    getOmFilters() {
        const domain = [];
        for (const filter of this.getters.getGlobalFilters()) {
            const field = filter.type === "relation" && FILTER_FIELDS[filter.modelName];
            if (field) {
                domain.push(
                    ...this.getters
                        .getGlobalFilterDomain(filter.id, { chain: field, type: "many2one" })
                        .toList()
                );
            }
        }
        return domain;
    }

    getOmFigureArgs([figure, dateFrom, dateTo], locale) {
        return {
            figure: toString(figure),
            date_from: toServerDate(dateFrom, locale),
            date_to: toServerDate(dateTo, locale),
            filters: this.getOmFilters(),
        };
    }

    getOmFigure(args) {
        return this.getters
            .getServerData()
            .batch.get("account.move.line", "om_spreadsheet_fetch_figures", args).value;
    }

    getOmTopArgs(args, locale) {
        const [figure, groupBy, dateFrom, dateTo, compareFrom, compareTo, limit, increases] = args;
        return {
            figure: toString(figure),
            group_by: toString(groupBy),
            date_from: toServerDate(dateFrom, locale),
            date_to: toServerDate(dateTo, locale),
            compare_from: toServerDate(compareFrom, locale),
            compare_to: toServerDate(compareTo, locale),
            limit: toNumber(limit ?? { value: 10 }, locale),
            increases: toBoolean(increases ?? { value: false }),
            filters: this.getOmFilters(),
        };
    }

    getOmTop(args) {
        return this.getters
            .getServerData()
            .batch.get("account.move.line", "om_spreadsheet_fetch_top", args).rows;
    }

    /**
     * @param {import("@odoo/o-spreadsheet").CellPosition} position
     * @returns {Array | undefined} the domain of the journal items behind the cell
     */
    getOmFigureRecordsDomain(position) {
        const formulaCell = this.getters.getCorrespondingFormulaCell(position);
        const value = this.getters.getEvaluatedCell(position);
        if (!formulaCell?.isFormula || ["empty", "error"].includes(value.type) || value.value === "") {
            return undefined;
        }
        const func = formulaCell.compiledFormula.getFunctionsFromTokens(
            [FIGURE, TOP],
            this.getters
        )[0];
        if (!func) {
            return undefined;
        }
        const locale = this.getters.getLocale();
        const values = func.args.map((ast) =>
            ast.type === "EMPTY"
                ? undefined
                : this.getters.evaluateFormulaResult(position.sheetId, astToFormula(ast))
        );
        if (func.functionName === FIGURE) {
            const args = this.getOmFigureArgs(values, locale);
            return [
                ["om_spreadsheet_figure", "=", args.figure],
                ...datesDomain(args.date_from, args.date_to),
                ...args.filters,
            ];
        }
        const args = this.getOmTopArgs(values, locale);
        const start = this.getters.getCellPosition(formulaCell.id);
        const row = this.getOmTop(args)[position.row - start.row];
        const column = position.col - start.col;
        if (!row?.domain || column === CHANGE_COLUMN) {
            return undefined;
        }
        const period =
            column === PREVIOUS_COLUMN
                ? [args.compare_from, args.compare_to]
                : [args.date_from, args.date_to];
        return [
            ["om_spreadsheet_figure", "=", args.figure],
            ...row.domain,
            ...datesDomain(...period),
            ...args.filters,
        ];
    }
}

evaluationPluginRegistry.add("omAccountingFigures", OmFiguresPlugin);

clickableCellRegistry.add("om_account_figure", {
    condition: (position, getters) => !!getters.getOmFigureRecordsDomain(position),
    execute: (position, env, newWindow) => {
        const { model } = env;
        const domain = model.getters.getOmFigureRecordsDomain(position);
        return navigateTo(
            env,
            "account.action_account_moves_all",
            {
                type: "ir.actions.act_window",
                name: _t("Journal Items"),
                res_model: "account.move.line",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
                domain,
                context: {},
            },
            { viewType: "list", newWindow }
        );
    },
    title: _t("See records"),
    sequence: 4,
});

function currencyFormat(getters) {
    const currency = getters.getCompanyCurrency(null);
    return (currency && computeFormatFromCurrency(currency)) || "#,##0.00";
}

functionRegistry.add(FIGURE, {
    description: _t(
        "Get a figure of the finance dashboards over a period, for the selected companies and dashboard filters."
    ),
    args: [
        arg("figure (string)", _t('The figure, e.g. "revenue", "spending", "cash_in" or "net_tax".')),
        arg("date_from (date)", _t("The first day. Empty: from the beginning.")),
        arg("date_to (date)", _t("The last day.")),
    ],
    category: "Odoo",
    returns: ["NUMBER"],
    compute: function (figure, dateFrom, dateTo) {
        const args = this.getters.getOmFigureArgs([figure, dateFrom, dateTo], this.locale);
        if (!args.date_to) {
            return new EvaluationError(_t("Give the last day of the period."));
        }
        return {
            value: this.getters.getOmFigure(args),
            format: args.figure === "invoices" ? "#,##0" : currencyFormat(this.getters),
        };
    },
});

functionRegistry.add(TOP, {
    description: _t(
        "Get the largest values of a figure of the finance dashboards: name, value, share, comparison and change."
    ),
    args: [
        arg("figure (string)", _t('The figure, e.g. "revenue" or "spending".')),
        arg(
            "group_by (string)",
            _t('"partner", "category", "salesperson", "country", "account" or "tax".')
        ),
        arg("date_from (date)", _t("The first day.")),
        arg("date_to (date)", _t("The last day.")),
        arg("compare_from (date)", _t("The first day of the comparison period.")),
        arg("compare_to (date)", _t("The last day of the comparison period.")),
        arg("limit (number, default=10)", _t("The number of rows.")),
        arg(
            "increases (boolean, default=FALSE)",
            _t("Set to TRUE to get the largest increases against the comparison period.")
        ),
    ],
    category: "Odoo",
    returns: ["RANGE<ANY>"],
    compute: function (...values) {
        const rows = this.getters.getOmTop(this.getters.getOmTopArgs(values, this.locale));
        if (!rows.length) {
            return { value: "" };
        }
        const format = currencyFormat(this.getters);
        const column = (index, getValue, columnFormat) =>
            rows.map((row) => ({
                value: getValue(row),
                ...(index === NAME_COLUMN ? {} : { format: columnFormat }),
            }));
        return [
            column(NAME_COLUMN, (row) => row.name),
            column(1, (row) => row.value, format),
            column(2, (row) => row.share, PERCENT_FORMAT),
            column(PREVIOUS_COLUMN, (row) => row.previous, format),
            column(CHANGE_COLUMN, (row) => row.value - row.previous, format),
        ];
    },
});
