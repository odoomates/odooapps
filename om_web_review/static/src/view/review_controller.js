import { Component, onMounted, onWillUnmount, proxy, signal, t, useProps } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { useService } from "@web/core/utils/hooks";
import { Record } from "@web/model/record";
import { useModel } from "@web/model/model";
import { addFieldDependencies, extractFieldsFromArchInfo } from "@web/model/relational_model/utils";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { Field } from "@web/views/fields/field";
import { standardViewProps } from "@web/views/standard_view_props";
import { ViewButton } from "@web/views/view_button/view_button";
import { useViewButtons } from "@web/views/view_button/view_button_hook";

const SWIPE_DISTANCE = 60;

/**
 * Review view: the records of the search one at a time, with big buttons and keys.
 */
export class ReviewController extends Component {
    static template = "om_web_review.ReviewController";
    static components = { Layout, CogMenu, SearchBar, Record, Field, ViewButton };

    props = useProps({
        ...standardViewProps,
        Model: t.function(),
        archInfo: t.object(),
        selectRecord: t.function().optional(() => () => {}),
    });

    rootRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.archInfo = this.props.archInfo;
        this.state = proxy({ attachment: null, help: false, busy: false });
        this.record = null;
        this.searchBarToggler = useSearchBarToggler();
        this.attachmentOf = null;

        const { activeFields, fields } = extractFieldsFromArchInfo(this.archInfo, this.props.fields);
        // the fields of the modifiers of the buttons and fields, as the server gave them
        const dependencies = [{ name: "display_name", type: "char" }];
        for (const [name, field] of Object.entries(this.props.fields)) {
            if (!(name in activeFields) && !["one2many", "many2many"].includes(field.type)) {
                dependencies.push({ name, type: field.type });
            }
        }
        addFieldDependencies(activeFields, fields, dependencies);
        this.activeFields = activeFields;
        this.fields = fields;

        this.model = useModel(this.props.Model, {
            resModel: this.props.resModel,
            viewId: this.env.config.viewId,
            state: this.props.state?.reviewState,
        });

        useViewButtons(this.rootRef, {
            beforeExecuteAction: (clickParams) => this.beforeButton(clickParams),
            // after the button, also when it failed or opened a dialog (then again once the dialog closes)
            afterExecuteAction: () => this.afterButton(),
            reload: () => this.afterButton(),
        });
        useSetupAction({
            rootRef: this.rootRef,
            beforeLeave: () => this.saveRecord(),
            getLocalState: () => ({ reviewState: this.model.exportState() }),
        });

        this.recordHooks = {
            onRootLoaded: (record) => {
                this.record = record;
                this.loadAttachment(record.resId);
            },
        };

        const onKeydown = (ev) => this.onKeydown(ev);
        onMounted(() => browser.addEventListener("keydown", onKeydown));
        onWillUnmount(() => browser.removeEventListener("keydown", onKeydown));
    }

    // -------------------------------------------------------------------------
    // Getters
    // -------------------------------------------------------------------------

    get canEdit() {
        return this.archInfo.canEdit;
    }

    get recordMode() {
        return this.canEdit && this.archInfo.items.some((item) => item.editable) ? "edit" : "readonly";
    }

    get position() {
        return _t("%(index)s of %(total)s", {
            index: Math.min(this.model.index + 1, this.model.ids.length),
            total: this.model.ids.length,
        });
    }

    get summary() {
        return _t("Done %(done)s, skipped %(skipped)s, %(left)s left", {
            done: this.model.done.length,
            skipped: this.model.skipped.length,
            left: this.model.left,
        });
    }

    get keys() {
        return [
            { key: "→ / J", label: _t("Next (skip)") },
            { key: "← / K", label: _t("Previous") },
            { key: "E", label: _t("Open the full form, then come back here") },
            { key: "Z", label: _t("Undo the last skip") },
            { key: "?", label: _t("Show or hide these shortcuts") },
            ...this.archInfo.buttons
                .filter((button) => button.hotkey)
                .map((button) => ({ key: button.hotkey.toUpperCase(), label: button.string || button.title })),
        ];
    }

    buttonAttrs(button) {
        return { ...button.attrs, "data-review-hotkey": button.hotkey || undefined };
    }

    isFieldVisible(item, record) {
        const invisible = this.archInfo.fieldNodes[item.id].invisible;
        return !invisible || !evaluateBooleanExpr(invisible, record.evalContextWithVirtualIds);
    }

    isVisible(button, record) {
        return !button.invisible || !evaluateBooleanExpr(button.invisible, record.evalContextWithVirtualIds);
    }

    attachmentUrl() {
        const attachment = this.state.attachment;
        if (!attachment) {
            return "";
        }
        if (attachment.mimetype === "application/pdf") {
            const file = encodeURIComponent(`/web/content/${attachment.id}`);
            return `/web/static/lib/pdfjs/web/viewer.html?file=${file}#pagemode=none`;
        }
        return `/web/image/${attachment.id}`;
    }

    // -------------------------------------------------------------------------
    // Record
    // -------------------------------------------------------------------------

    async loadAttachment(resId) {
        if (!this.archInfo.attachment || this.attachmentOf === resId) {
            return;
        }
        this.attachmentOf = resId;
        this.state.attachment = null;
        const attachment = await this.orm.call(this.props.resModel, "web_review_attachment", [[resId]], {
            context: this.props.context,
        });
        if (this.attachmentOf === resId) {
            this.state.attachment = attachment || null;
        }
    }

    /** Save the changes of the record shown; false when they cannot be saved. */
    async saveRecord() {
        const record = this.record;
        if (record && record.resId === this.model.currentId && (await record.isDirty())) {
            return record.save();
        }
        return true;
    }

    async beforeButton() {
        this.state.busy = true;
        const saved = await this.saveRecord();
        if (saved === false) {
            this.state.busy = false;
        }
        return saved;
    }

    /** After a button and the dialogs it opened: the record leaves the pile when done. */
    async afterButton() {
        try {
            const left = await this.model.refreshCurrent();
            if (!left && this.record && this.record.resId === this.model.currentId) {
                this.attachmentOf = null;
                await this.record.load();
            }
        } finally {
            this.state.busy = false;
        }
    }

    // -------------------------------------------------------------------------
    // Moves
    // -------------------------------------------------------------------------

    async move(fn) {
        if (this.state.busy || (await this.saveRecord()) === false) {
            return;
        }
        fn();
    }

    skip() {
        return this.move(() => this.model.skip());
    }

    previous() {
        return this.move(() => this.model.previous());
    }

    undo() {
        return this.move(() => this.model.undoSkip());
    }

    async edit() {
        const resId = this.model.currentId;
        if (resId && (await this.saveRecord()) !== false) {
            this.props.selectRecord(resId, { activeIds: this.model.ids });
        }
    }

    async reviewSkipped() {
        await this.model.reviewSkipped();
    }

    backToList() {
        this.action.switchView("list");
    }

    toggleHelp() {
        this.state.help = !this.state.help;
    }

    // -------------------------------------------------------------------------
    // Keys and swipes
    // -------------------------------------------------------------------------

    onKeydown(ev) {
        if (ev.ctrlKey || ev.metaKey || ev.altKey || ev.defaultPrevented) {
            return;
        }
        const target = ev.target;
        if (
            target &&
            (/^(input|textarea|select)$/i.test(target.tagName) || target.isContentEditable)
        ) {
            return;
        }
        // a dialog (confirmation, wizard) or a dropdown takes the keys
        if (document.querySelector(".modal, .o_dialog, .o-dropdown--menu")) {
            return;
        }
        const root = this.rootRef();
        if (!root || !root.isConnected) {
            return;
        }
        const key = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
        let handled = true;
        if (key === "ArrowRight" || key === "j") {
            this.skip();
        } else if (key === "ArrowLeft" || key === "k") {
            this.previous();
        } else if (key === "e") {
            this.edit();
        } else if (key === "z") {
            this.undo();
        } else if (key === "?") {
            this.toggleHelp();
        } else if (key === "Escape" && this.state.help) {
            this.state.help = false;
        } else if (key.length === 1 && /[a-z0-9]/.test(key) && !this.model.finished) {
            const button = root.querySelector(`[data-review-hotkey="${key}"]`);
            if (button && !button.disabled) {
                button.click();
            } else {
                handled = false;
            }
        } else {
            handled = false;
        }
        if (handled) {
            ev.preventDefault();
        }
    }

    onTouchStart(ev) {
        const touch = ev.touches[0];
        this.touchStart = touch ? { x: touch.clientX, y: touch.clientY } : null;
    }

    onTouchEnd(ev) {
        const touch = ev.changedTouches[0];
        if (!this.touchStart || !touch) {
            return;
        }
        const dx = touch.clientX - this.touchStart.x;
        const dy = touch.clientY - this.touchStart.y;
        this.touchStart = null;
        if (Math.abs(dx) < SWIPE_DISTANCE || Math.abs(dy) > Math.abs(dx) / 2) {
            return;
        }
        if (dx < 0) {
            this.skip();
        } else {
            this.previous();
        }
    }
}
