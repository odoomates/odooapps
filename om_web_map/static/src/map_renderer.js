import {
    Component,
    onMounted,
    onPatched,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
    useProps,
} from "@odoo/owl";

import { loadCSS, loadJS } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import {
    deserializeDate,
    deserializeDateTime,
    formatDate,
    formatDateTime,
} from "@web/core/l10n/dates";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";

const LEAFLET = "/om_web_map/static/lib/leaflet";
const MAX_FIT_ZOOM = 15;

/**
 * Leaflet map of the records: one pin per place (records at the same place share it), coloured
 * by group, numbered in the visit order when the view shows a route, and a side list.
 */
export class MapRenderer extends Component {
    static template = "om_web_map.MapRenderer";

    props = useProps(["model", "archInfo", "panelOpen", "openRecord"]);

    mapRef = signal.ref();

    setup() {
        this.state = proxy({ selectedId: null, locating: false });
        this.markers = {};
        onWillStart(() => Promise.all([loadCSS(`${LEAFLET}/leaflet.css`), loadJS(`${LEAFLET}/leaflet.js`)]));
        onMounted(() => this.renderMap());
        onPatched(() => {
            if (this.drawnData !== this.model.data) {
                this.renderMap();
            }
            this.map?.invalidateSize();
        });
        onWillUnmount(() => this.map?.remove());
    }

    get model() {
        return this.props.model;
    }

    get data() {
        return this.model.data;
    }

    get panelTitle() {
        return this.props.archInfo.panelTitle || this.props.archInfo.string || _t("Records");
    }

    get unlocatedMessage() {
        const { count } = this.data.unlocated;
        return count === 1 ? _t("1 record without location") : _t("%s records without location", count);
    }

    get canLocate() {
        const { locatable, queued } = this.data.unlocated;
        return this.model.canLocate && locatable - queued > 0;
    }

    // -------------------------------------------------------------------------
    // Map
    // -------------------------------------------------------------------------

    renderMap() {
        const L = window.L;
        const settings = this.data.settings;
        if (!this.map) {
            this.map = L.map(this.mapRef(), { zoomControl: true });
            this.tileLayer = L.tileLayer(settings.tile_url, {
                maxZoom: 19,
                attribution: settings.tile_attribution,
            }).addTo(this.map);
            this.layer = L.layerGroup().addTo(this.map);
        }
        this.drawnData = this.data;
        this.layer.clearLayers();
        this.markers = {};
        const points = [];
        for (const place of this.data.places) {
            const point = [place.lat, place.lng];
            points.push(point);
            const marker = L.marker(point, {
                icon: this.makeIcon(place),
                title: place.records.map((record) => record.displayName).join(", "),
                riseOnHover: true,
            });
            marker.bindPopup(() => this.popupContent(place), { maxWidth: 320, minWidth: 200 });
            marker.on("click", () => (this.state.selectedId = place.records[0].id));
            marker.addTo(this.layer);
            for (const record of place.records) {
                this.markers[record.id] = marker;
            }
        }
        const route = this.data.route;
        if (route) {
            L.polyline(route.points, {
                color: "#714B67",
                weight: 4,
                opacity: 0.75,
                dashArray: route.road ? null : "8 8",
            }).addTo(this.layer);
        }
        this.fitAll(points);
    }

    fitAll(points = this.data.places.map((place) => [place.lat, place.lng])) {
        if (points.length) {
            this.map.fitBounds(window.L.latLngBounds(points).pad(0.15), { maxZoom: MAX_FIT_ZOOM });
        } else {
            this.map.setView([20, 0], 2);
        }
    }

    makeIcon(place) {
        const records = place.records;
        const color = records[0].color;
        let label = "";
        if (this.props.archInfo.routing) {
            const sequences = records.map((record) => record.sequence);
            label = sequences.length > 2 ? `${sequences[0]}+` : sequences.join(",");
        } else if (records.length > 1) {
            label = String(records.length);
        }
        const pin = document.createElement("div");
        pin.className = "o_map_pin";
        pin.style.setProperty("--o-map-pin-color", color);
        const text = document.createElement("span");
        text.className = "o_map_pin_label";
        text.textContent = label;
        pin.appendChild(text);
        if (this.props.archInfo.routing && records.length > 1) {
            const count = document.createElement("span");
            count.className = "o_map_pin_count";
            count.textContent = String(records.length);
            pin.appendChild(count);
        }
        return window.L.divIcon({
            className: "o_map_pin_wrap",
            html: pin,
            iconSize: [32, 42],
            iconAnchor: [16, 42],
            popupAnchor: [0, -38],
        });
    }

    popupContent(place) {
        const { hideName, hideAddress, popupFields } = this.props.archInfo;
        const root = document.createElement("div");
        root.className = "o_map_popup";
        const add = (parent, tag, text, className) => {
            const el = document.createElement(tag);
            el.textContent = text;
            if (className) {
                el.className = className;
            }
            parent.appendChild(el);
            return el;
        };
        if (!hideAddress) {
            const head = add(root, "div", "", "o_map_popup_place border-bottom pb-1 mb-1");
            add(head, "div", place.name || "", "fw-bold");
            if (place.address) {
                add(head, "div", place.address, "small text-muted");
            }
        }
        for (const record of place.records) {
            const item = add(root, "div", "", "o_map_popup_record py-1");
            if (!hideName) {
                const title = add(item, "div", "", "fw-bold");
                if (this.props.archInfo.routing && record.sequence) {
                    add(title, "span", `${record.sequence}. `, "text-muted");
                }
                add(title, "span", record.displayName);
            }
            for (const field of popupFields) {
                const value = this.formatValue(field.name, record.raw[field.name]);
                if (value === "") {
                    continue;
                }
                const line = add(item, "div", "", "small");
                add(line, "span", `${field.string}: `, "text-muted");
                add(line, "span", value);
            }
            const open = add(item, "button", _t("Open"), "btn btn-link btn-sm p-0 o_map_popup_open");
            open.type = "button";
            open.addEventListener("click", () => this.props.openRecord(record));
        }
        return root;
    }

    formatValue(fieldName, value) {
        const field = this.model.fields[fieldName];
        if (!field || value === false || value === null || value === undefined) {
            return field?.type === "boolean" ? _t("No") : "";
        }
        switch (field.type) {
            case "many2one":
                return value.display_name || "";
            case "many2many":
            case "one2many":
                return value.map((item) => item.display_name).join(", ");
            case "selection":
                return (field.selection.find((option) => option[0] === value) || [])[1] || value;
            case "boolean":
                return _t("Yes");
            case "date":
                return formatDate(deserializeDate(value));
            case "datetime":
                return formatDateTime(deserializeDateTime(value));
            case "integer":
                return formatInteger(value);
            case "float":
            case "monetary":
                return formatFloat(value, { digits: field.digits });
            case "html":
                return "";
            default:
                return String(value);
        }
    }

    // -------------------------------------------------------------------------
    // Side list
    // -------------------------------------------------------------------------

    focusRecord(record) {
        this.state.selectedId = record.id;
        const marker = this.markers[record.id];
        if (!marker) {
            this.props.openRecord(record);
            return;
        }
        this.map.flyTo(marker.getLatLng(), Math.max(this.map.getZoom(), MAX_FIT_ZOOM), { duration: 0.6 });
        this.map.once("moveend", () => marker.openPopup());
    }

    async locate() {
        this.state.locating = true;
        try {
            await this.model.locate();
        } finally {
            this.state.locating = false;
        }
    }
}
