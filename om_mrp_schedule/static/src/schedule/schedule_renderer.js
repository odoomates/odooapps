import { GanttRenderer } from "@om_web_gantt/gantt_renderer";

/** Below this width (px) a bar is only its two edges: it is moved, not resized. */
const MIN_RESIZE_WIDTH = 24;

export class ScheduleGanttRenderer extends GanttRenderer {
    static template = "om_mrp_schedule.GanttRenderer";

    pillClass(pill, row) {
        let classes = super.pillClass(pill, row);
        if (this.model.isLocked(pill.record)) {
            classes = classes.replace("o_gantt_pill_draggable", "");
        }
        if (this.model.selection.ids.includes(pill.record.id)) {
            classes += " o_schedule_selected";
        }
        return classes;
    }

    pillTitle(pill) {
        const alerts = (pill.record.raw.schedule_alerts || []).map((alert) => alert.label);
        return [super.pillTitle(pill), ...alerts].join("\n");
    }

    canResize(record) {
        return this.model.canDrag && this.model.isWorkorder && !this.model.isLocked(record);
    }

    onPillPointerDown(ev, pill, row, mode = "move") {
        if (ev.button === 0 && (ev.ctrlKey || ev.metaKey)) {
            ev.preventDefault();
            ev.stopPropagation();
            this.model.toggleSelection(pill.record);
            return;
        }
        if (ev.currentTarget.closest(".o_gantt_pill").clientWidth < MIN_RESIZE_WIDTH) {
            mode = "move";
        }
        super.onPillPointerDown(ev, pill, row, mode);
        if (this.interaction && this.model.isLocked(pill.record)) {
            this.interaction.mode = "click";
        }
    }
}
