import { registry } from "@web/core/registry";
import { ganttView } from "@om_web_gantt/gantt_view";
import { ScheduleGanttController } from "./schedule_controller";
import { ScheduleGanttModel } from "./schedule_model";
import { ScheduleGanttRenderer } from "./schedule_renderer";

export const scheduleGanttView = {
    ...ganttView,
    Controller: ScheduleGanttController,
    Model: ScheduleGanttModel,
    Renderer: ScheduleGanttRenderer,
    buttonTemplate: "om_mrp_schedule.GanttButtons",
};

registry.category("views").add("om_mrp_schedule_gantt", scheduleGanttView);
