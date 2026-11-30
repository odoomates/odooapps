import { Component, useRef } from "@odoo/owl";

import { formatDate, formatDateTime } from "@web/core/l10n/dates";
import { Record } from "@web/model/record";
import { KanbanRecord } from "@web/views/kanban/kanban_record";
import { useViewButtons } from "@web/views/view_button/view_button_hook";

/**
 * Kanban record rendering the popover templates of the gantt arch: the
 * "card" template is the body, "popover-header" and "popover-footer" are
 * rendered around it.
 */
class GanttPopoverCard extends KanbanRecord {
    static template = "om_web_gantt.GanttPopoverCard";
    static props = [...KanbanRecord.props, "slots?"];
}

export class GanttPopover extends Component {
    static template = "om_web_gantt.GanttPopover";
    static components = { Record, GanttPopoverCard };
    static props = {
        close: Function,
        model: Object,
        record: Object,
        openRecord: Function,
        deleteRecord: Function,
    };

    setup() {
        this.rootRef = useRef("root");
        useViewButtons(this.rootRef, {
            reload: () => {
                this.props.model.load();
                this.props.close();
            },
        });
    }

    get archInfo() {
        return this.props.model.archInfo;
    }

    get recordProps() {
        const { model, record } = this.props;
        return {
            resModel: model.resModel,
            resId: record.id,
            fields: this.archInfo.popoverArchInfo.fields,
            activeFields: this.archInfo.popoverArchInfo.activeFields,
            mode: "readonly",
            onRecordSaved: () => model.load(),
        };
    }

    /** Stands for the kanban list of the card, which is not grouped. */
    get cardList() {
        return { isGrouped: false, groupByField: null };
    }

    get canEdit() {
        return this.props.model.canWrite;
    }

    get canDelete() {
        return this.props.model.canDelete;
    }

    get period() {
        const { model, record } = this.props;
        if (model.dateOnly) {
            const lastDay = record.stop.minus({ days: 1 });
            if (lastDay <= record.start) {
                return formatDate(record.start);
            }
            return `${formatDate(record.start)} - ${formatDate(lastDay)}`;
        }
        return `${formatDateTime(record.start)} - ${formatDateTime(record.stop)}`;
    }

    onEdit() {
        this.props.openRecord(this.props.record);
        this.props.close();
    }

    onDelete() {
        this.props.deleteRecord(this.props.record);
        this.props.close();
    }
}
