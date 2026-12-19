import { Component, useProps } from "@odoo/owl";

import { TimelineFeed } from "../feed/timeline_feed";

/** Records of the view on a vertical line, in sections when the search is grouped. */
export class TimelineRenderer extends Component {
    static template = "om_web_timeline.TimelineRenderer";
    static components = { TimelineFeed };

    props = useProps(["model", "archInfo", "openRecord"]);

    get model() {
        return this.props.model;
    }

    get groups() {
        return this.model.data.groups;
    }
}
