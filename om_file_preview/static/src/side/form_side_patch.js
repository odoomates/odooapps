import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import "@mail/chatter/web/chatter_patch";
import "@mail/chatter/web/form_compiler";
import "@mail/chatter/web/form_renderer";
import { isMobileOS } from "@web/core/browser/feature_detection";
import { SIZES } from "@web/core/ui/ui_utils";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { createElement } from "@web/core/utils/xml";
import { FormCompiler } from "@web/views/form/form_compiler";
import { FormRenderer } from "@web/views/form/form_renderer";
import { session } from "@web/session";
import { getExtraFiles, getSideFiles, isSideShown, setSideShown, setStandardModel } from "./side_files";
import { SidePreview } from "./side_preview";

patch(FormCompiler.prototype, {
    /** Every form with a chatter after its sheet has a place for the files beside it. */
    compile(key, params) {
        const form = this.templates[key];
        const sheet = form?.querySelector(":scope > sheet");
        if (sheet && form.querySelector(":scope > chatter") && !form.querySelector(".o_attachment_preview")) {
            const copy = form.cloneNode(true);
            const place = createElement("div");
            place.classList.add("o_attachment_preview");
            copy.querySelector(":scope > sheet").after(place);
            this.templates = { ...this.templates, [key]: copy };
        }
        return super.compile(key, params);
    },
});

patch(FormRenderer.prototype, {
    setup() {
        super.setup();
        this.mailComponents = { ...this.mailComponents, AttachmentView: SidePreview };
        setStandardModel(
            this.props.record.resModel,
            Boolean(this.props.archInfo.xmlDoc.querySelector(".o_attachment_preview"))
        );
    },

    hasFile() {
        return super.hasFile() || Boolean(this.thread?.() && getExtraFiles(this.thread()).length);
    },

    mailLayout(hasAttachmentContainer) {
        if (!hasAttachmentContainer || !this.mailStore) {
            return super.mailLayout(hasAttachmentContainer);
        }
        const { size } = this.uiService;
        const shown = !this.env.inDialog && isSideShown(this.props.record.resModel, size);
        const layout = super.mailLayout(shown);
        if (shown && size < SIZES.XXL && layout !== "EXTERNAL_COMBO" && this.hasFile()) {
            return "COMBO";
        }
        return layout;
    },
});

patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        this.sideUi = useService("ui");
    },

    get isSidePreviewShown() {
        return isSideShown(this.state.thread.model, this.sideUi.size);
    },

    get showsSideToggle() {
        const { thread } = this.state;
        return (
            this.webChatterProps.hasAttachmentPreview &&
            Boolean(thread.id) &&
            !isMobileOS() &&
            !this.env.inDialog &&
            this.sideUi.size >= SIZES.XL &&
            // the user wants the chatter below the form: nothing is beside it
            session.om_chatter_position !== "bottom" &&
            getSideFiles(thread).length > 0
        );
    },

    get showsAttachmentPopout() {
        return super.showsAttachmentPopout && this.isSidePreviewShown;
    },

    toggleSidePreview() {
        setSideShown(this.state.thread.model, !this.isSidePreviewShown);
    },
});
