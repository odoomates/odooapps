import { Component, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { TIMELINE_SCALES } from "./timeline_utils";

/** Day / Month / Year: the headers of the feed. */
export class TimelineScales extends Component {
    static template = "om_web_timeline.TimelineScales";

    props = useProps({
        current: t.string(),
        onScale: t.function(),
    });

    get scales() {
        const labels = { day: _t("Day"), month: _t("Month"), year: _t("Year") };
        return TIMELINE_SCALES.map((scale) => ({ scale, label: labels[scale] }));
    }
}
