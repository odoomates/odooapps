import { proxy } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { ShopFloorApp } from "@om_mrp_shop_floor/app/shop_floor_app";

const MODEL = "om.mrp.shop.floor";
const STORAGE_KEY = "om_mrp_shop_floor_hr.operators";

/**
 * The operators of this tablet. The server gives a signed pass after a badge or a PIN; the calls of the
 * screen carry the pass of the operator who is chosen in the top bar.
 */
patch(ShopFloorApp.prototype, {
    setup() {
        this.crew = proxy({ list: [], currentId: null });
        try {
            Object.assign(this.crew, JSON.parse(browser.sessionStorage.getItem(STORAGE_KEY) || "{}"));
        } catch {
            // unreadable: the operators sign in again
        }
        super.setup();
    },

    get operator() {
        return this.crew.list.find((operator) => operator.id === this.crew.currentId) || null;
    },

    get callContext() {
        return { ...super.callContext, om_shop_floor_operator: this.operator?.pass || "" };
    },

    saveCrew() {
        browser.sessionStorage.setItem(
            STORAGE_KEY,
            JSON.stringify({ list: this.crew.list, currentId: this.crew.currentId })
        );
    },

    async apply(result) {
        if (result?.operator) {
            this.crew.list = [...this.crew.list.filter((operator) => operator.id !== result.operator.id), result.operator];
            this.state.dialog = null;
            await this.chooseOperator(result.operator.id);
        }
        if (result?.sign_out) {
            this.removeOperator(this.crew.currentId);
        }
        await super.apply(result);
        if (result?.sign_in || result?.sign_out) {
            await this.openOperators();
        }
    },

    /** The buttons depend on who works: read the job again. */
    async chooseOperator(operatorId) {
        this.crew.currentId = operatorId;
        this.saveCrew();
        if (this.state.screen === "job") {
            const job = this.state.job;
            const data = await this.read("get_job", [job.kind, job.id]);
            if (data) {
                this.setJob(data);
            }
        }
    },

    removeOperator(operatorId) {
        this.crew.list = this.crew.list.filter((operator) => operator.id !== operatorId);
        if (this.crew.currentId === operatorId) {
            this.crew.currentId = null;
        }
        this.saveCrew();
    },

    async signOut(operatorId) {
        this.removeOperator(operatorId);
        await this.chooseOperator(this.crew.currentId);
    },

    async openOperators() {
        this.state.dialog = { type: "operators", employees: await this.orm.call(MODEL, "get_operators", []) };
    },

    onOperatorSearch(ev) {
        const search = ev.target.value;
        clearTimeout(this.operatorTimer);
        this.operatorTimer = setTimeout(async () => {
            const employees = await this.orm.call(MODEL, "get_operators", [search]);
            if (this.state.dialog?.type === "operators") {
                this.state.dialog.employees = employees;
            }
        }, 300);
    },

    askPin(employee) {
        this.state.dialog = { type: "pin", employee, pin: "" };
    },

    pinPress(key) {
        const dialog = this.state.dialog;
        dialog.pin = key === "back" ? dialog.pin.slice(0, -1) : dialog.pin + key;
    },

    onPinInput(ev) {
        this.state.dialog.pin = ev.target.value;
    },

    onPinKey(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.confirmPin();
        }
    },

    async confirmPin() {
        const { employee, pin } = this.state.dialog;
        this.state.dialog.pin = "";
        await this.run("sign_in", [employee.id, pin]);
    },

    /** The badge is expected while the operators are asked for. */
    get scansHeld() {
        return ["operators", "pin"].includes(this.state.dialog?.type) ? false : super.scansHeld;
    },
});
