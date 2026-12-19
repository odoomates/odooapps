import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";

/** Pin colours, one per group (the first group by of the search). */
export const MAP_COLORS = [
    "#714B67",
    "#0284C7",
    "#E9A23B",
    "#059669",
    "#DC6965",
    "#6D28D9",
    "#0D9488",
    "#B45309",
    "#DB2777",
    "#4D7C0F",
    "#1D4ED8",
    "#78716C",
];

export class MapModel extends Model {
    static services = ["notification"];

    setup(params, services) {
        this.archInfo = params.archInfo;
        this.resModel = params.resModel;
        this.fields = params.fields;
        this.notification = services.notification;
        this.keepLast = new KeepLast();
        this.meta = {
            domain: [],
            context: {},
            groupBy: [],
            orderBy: [],
            offset: 0,
            limit: this.archInfo.limit,
        };
        this.canLocate = false;
        this.data = this.emptyData();
    }

    emptyData() {
        return {
            records: [],
            length: 0,
            places: [],
            groups: [],
            unlocated: { count: 0, locatable: 0, queued: 0, failed: 0 },
            settings: {},
            route: null,
        };
    }

    hasData() {
        return this.data.records.length > 0;
    }

    // -------------------------------------------------------------------------
    // Load
    // -------------------------------------------------------------------------

    async load(params = {}) {
        const meta = { ...this.meta };
        for (const key of ["domain", "context", "groupBy"]) {
            if (key in params) {
                meta[key] = params[key];
            }
        }
        if ("orderBy" in params) {
            meta.orderBy = params.orderBy?.length ? params.orderBy : this.archInfo.defaultOrder;
        }
        if ("domain" in params || "groupBy" in params) {
            meta.offset = 0;
        }
        if ("offset" in params) {
            meta.offset = params.offset;
        }
        if ("limit" in params) {
            meta.limit = params.limit;
        }
        if (!this.accessChecked) {
            this.canLocate = await user.checkAccessRight("res.partner", "write");
            this.accessChecked = true;
        }
        const data = await this.keepLast.add(this.fetchData(meta));
        this.meta = meta;
        this.data = data;
        this.notify();
    }

    getReadSpecification() {
        const spec = {};
        for (const fieldName of this.archInfo.fieldNames) {
            const field = this.fields[fieldName];
            if (!field) {
                continue;
            }
            if (["many2one", "many2many", "one2many"].includes(field.type)) {
                spec[fieldName] = { fields: { display_name: {} } };
            } else {
                spec[fieldName] = {};
            }
        }
        return spec;
    }

    async fetchData(meta) {
        const groupBy = meta.groupBy.filter((gb) => gb.split(":")[0] in this.fields);
        const order = meta.orderBy
            .filter((o) => o.name in this.fields)
            .map((o) => `${o.name} ${o.asc ? "ASC" : "DESC"}`)
            .join(", ");
        const result = await this.orm.call(
            this.resModel,
            "get_map_data",
            [meta.domain, this.archInfo.partnerField, this.getReadSpecification()],
            {
                groupby: groupBy,
                order: order || undefined,
                limit: meta.limit,
                offset: meta.offset,
                context: meta.context,
            }
        );
        const data = this.emptyData();
        data.length = result.length;
        data.unlocated = result.unlocated;
        data.settings = result.settings;
        data.groups = this.processGroups(groupBy[0], result.groups);
        const groupOfRecord = {};
        data.groups.forEach((group, index) => {
            for (const id of group.ids) {
                groupOfRecord[id] = index;
            }
        });
        const places = {};
        let sequence = 0;
        for (const raw of result.records) {
            const place = result.places[raw.id] || { located: false };
            const groupIndex = groupOfRecord[raw.id];
            const record = {
                id: raw.id,
                raw,
                displayName: raw.display_name || "",
                place,
                sequence: place.located ? ++sequence : null,
                color: groupIndex === undefined ? MAP_COLORS[0] : data.groups[groupIndex].color,
            };
            data.records.push(record);
            if (place.located) {
                const key = `${place.lat.toFixed(6)},${place.lng.toFixed(6)}`;
                if (!places[key]) {
                    places[key] = {
                        key,
                        lat: place.lat,
                        lng: place.lng,
                        name: place.name,
                        address: place.address,
                        records: [],
                    };
                    data.places.push(places[key]);
                }
                places[key].records.push(record);
            }
        }
        if (this.archInfo.routing) {
            data.route = await this.fetchRoute(data, meta);
        }
        return data;
    }

    processGroups(groupBy, groups) {
        if (!groupBy) {
            return [];
        }
        const fieldName = groupBy.split(":")[0];
        const field = this.fields[fieldName];
        return groups.map((group, index) => {
            let label = group.value;
            if (Array.isArray(label)) {
                label = label[1];
            } else if (field.type === "selection") {
                label = (field.selection.find((option) => option[0] === label) || [])[1] || label;
            } else if (field.type === "boolean") {
                label = label ? _t("Yes") : _t("No");
            }
            if (label === false || label === null || label === "" || label === undefined) {
                label = _t("None");
            }
            return {
                label: String(label),
                ids: group.ids,
                color: MAP_COLORS[index % MAP_COLORS.length],
            };
        });
    }

    /**
     * Stops of the route in the order of the records, a place visited twice in a row once.
     */
    getRouteStops(data) {
        const stops = [];
        for (const record of data.records) {
            if (!record.place.located) {
                continue;
            }
            const last = stops[stops.length - 1];
            if (!last || last[0] !== record.place.lat || last[1] !== record.place.lng) {
                stops.push([record.place.lat, record.place.lng]);
            }
        }
        return stops;
    }

    async fetchRoute(data, meta) {
        const stops = this.getRouteStops(data);
        if (stops.length < 2) {
            return null;
        }
        if (data.settings.road_routing) {
            const road = await this.orm.call(this.resModel, "get_map_route", [stops], {
                context: meta.context,
            });
            if (road && road.length) {
                return { points: road, road: true };
            }
            this.notification.add(
                _t("The routing server did not answer: the route is drawn as straight lines."),
                { type: "warning" }
            );
        }
        return { points: stops, road: false };
    }

    // -------------------------------------------------------------------------
    // Actions
    // -------------------------------------------------------------------------

    async locate() {
        const result = await this.orm.call(
            this.resModel,
            "map_locate",
            [this.meta.domain, this.archInfo.partnerField],
            { context: this.meta.context }
        );
        if (result.queued) {
            this.notification.add(
                _t(
                    "Addresses being located in the background: %s. Refresh the map in a few minutes.",
                    result.queued
                ),
                { type: "info" }
            );
        }
        if (result.located) {
            this.notification.add(_t("Addresses located: %s.", result.located), { type: "success" });
        }
        if (result.failed.length) {
            this.notification.add(
                _t("No place found for: %s. Check their address.", result.failed.join(", ")),
                { type: "danger", sticky: true }
            );
        }
        await this.load();
    }
}
