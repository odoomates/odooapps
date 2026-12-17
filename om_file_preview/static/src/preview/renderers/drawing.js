import { _t } from "@web/core/l10n/translation";
import { decodeText, escapeHtml, loadLib, PreviewError } from "../utils";

const MAX_DEPTH = 8;
const MAX_SHAPES = 100000;

const number = (value) => (Number.isFinite(value) ? Math.round(value * 10000) / 10000 : 0);
const point = ({ x, y }) => `${number(x)} ${number(y)}`;
/** Drawings are made on black: what is white there is black on paper. */
const toColor = (color) => {
    const hex = (color & 0xffffff).toString(16).padStart(6, "0");
    return hex === "ffffff" ? "#000000" : `#${hex}`;
};

/** A line or an arc from a vertex to the next one. The bulge tells how far the arc goes. */
function segment(from, to) {
    if (!from.bulge) {
        return `L${point(to)}`;
    }
    const angle = 4 * Math.atan(Math.abs(from.bulge));
    const radius = Math.hypot(to.x - from.x, to.y - from.y) / 2 / Math.sin(angle / 2);
    return `A${number(radius)} ${number(radius)} 0 ${angle > Math.PI ? 1 : 0} ${from.bulge > 0 ? 1 : 0} ${point(to)}`;
}

function polyline(vertices, closed) {
    if (!vertices?.length) {
        return "";
    }
    let path = `M${point(vertices[0])}`;
    for (let index = 1; index < vertices.length; index++) {
        path += segment(vertices[index - 1], vertices[index]);
    }
    return closed ? `${path}${segment(vertices.at(-1), vertices[0])}Z` : path;
}

/** The points of a spline, by the algorithm of De Boor. */
function splinePoints({ controlPoints, knotValues, degreeOfSplineCurve: degree, fitPoints }) {
    if (!controlPoints?.length || !degree || knotValues?.length !== controlPoints.length + degree + 1) {
        return fitPoints?.length ? fitPoints : controlPoints || [];
    }
    const start = knotValues[degree];
    const end = knotValues[controlPoints.length];
    const steps = Math.min(controlPoints.length * 12, 600);
    const points = [];
    let span = degree;
    for (let step = 0; step <= steps; step++) {
        const at = start + ((end - start) * step) / steps;
        while (span < controlPoints.length - 1 && at >= knotValues[span + 1]) {
            span++;
        }
        const values = [];
        for (let index = 0; index <= degree; index++) {
            values.push({ ...controlPoints[span - degree + index] });
        }
        for (let level = 1; level <= degree; level++) {
            for (let index = degree; index >= level; index--) {
                const low = knotValues[span - degree + index];
                const gap = knotValues[span + 1 + index - level] - low;
                const ratio = gap ? (at - low) / gap : 0;
                values[index].x = (1 - ratio) * values[index - 1].x + ratio * values[index].x;
                values[index].y = (1 - ratio) * values[index - 1].y + ratio * values[index].y;
            }
        }
        points.push(values[degree]);
    }
    return points;
}

const plainText = (text) =>
    String(text || "")
        .replace(/\\P/g, "\n")
        .replace(/\\[A-Za-z][^;\\]*;/g, "")
        .replace(/[{}]/g, "")
        .replace(/%%c/gi, "\u2300")
        .replace(/%%d/gi, "\u00b0")
        .replace(/%%p/gi, "\u00b1");

class Drawing {
    constructor(dxf) {
        this.dxf = dxf;
        this.layers = dxf.tables?.layer?.layers || {};
        this.count = 0;
    }

    color(entity, inherited) {
        if (entity.color !== undefined && entity.colorIndex !== 256) {
            return entity.colorIndex === 0 ? inherited : toColor(entity.color);
        }
        const layer = this.layers[entity.layer];
        return layer?.color === undefined ? inherited : toColor(layer.color);
    }

    text(position, height, text, color, { rotation = 0, anchor = "start" } = {}) {
        if (!position || !text) {
            return "";
        }
        const size = number(height || 1);
        const lines = plainText(text).split("\n");
        return (
            `<text transform="translate(${point(position)}) rotate(${number(rotation)}) scale(1 -1)" ` +
            `font-size="${size}" fill="${color}" stroke="none" text-anchor="${anchor}">` +
            lines
                .map((line, index) => `<tspan x="0" dy="${index ? size * 1.5 : 0}">${escapeHtml(line)}</tspan>`)
                .join("") +
            "</text>"
        );
    }

    entity(entity, inherited, depth) {
        if (++this.count > MAX_SHAPES || this.layers[entity.layer]?.visible === false || entity.visible === false) {
            return "";
        }
        const color = this.color(entity, inherited);
        const path = (d, fill = "none") => (d ? `<path d="${d}" stroke="${color}" fill="${fill}"/>` : "");
        switch (entity.type) {
            case "LINE":
                return path(polyline(entity.vertices));
            case "LWPOLYLINE":
            case "POLYLINE":
                return path(polyline(entity.vertices, entity.shape));
            case "SPLINE":
                return path(polyline(splinePoints(entity).map(({ x, y }) => ({ x, y })), entity.closed));
            case "CIRCLE":
                return `<circle cx="${number(entity.center.x)}" cy="${number(entity.center.y)}" r="${number(
                    entity.radius
                )}" stroke="${color}" fill="none"/>`;
            case "ARC": {
                const { center, radius, startAngle, endAngle } = entity;
                const at = (angle) => ({
                    x: center.x + radius * Math.cos(angle),
                    y: center.y + radius * Math.sin(angle),
                });
                const length = (endAngle - startAngle + Math.PI * 4) % (Math.PI * 2);
                const arc = `A${number(radius)} ${number(radius)} 0 ${length > Math.PI ? 1 : 0} 1`;
                return path(`M${point(at(startAngle))}${arc} ${point(at(endAngle))}`);
            }
            case "ELLIPSE": {
                const { center, majorAxisEndPoint: major, axisRatio, startAngle = 0, endAngle = Math.PI * 2 } = entity;
                const points = [];
                const length = endAngle > startAngle ? endAngle - startAngle : endAngle - startAngle + Math.PI * 2;
                for (let step = 0; step <= 72; step++) {
                    const angle = startAngle + (length * step) / 72;
                    points.push({
                        x: center.x + major.x * Math.cos(angle) - major.y * axisRatio * Math.sin(angle),
                        y: center.y + major.y * Math.cos(angle) + major.x * axisRatio * Math.sin(angle),
                    });
                }
                return path(polyline(points));
            }
            case "SOLID":
            case "3DFACE": {
                const corners = entity.points || entity.vertices || [];
                const ordered = entity.type === "SOLID" && corners.length === 4 ? [0, 1, 3, 2].map((i) => corners[i]) : corners;
                return path(
                    polyline(ordered.map(({ x, y }) => ({ x, y })), true),
                    entity.type === "SOLID" ? color : "none"
                );
            }
            case "TEXT":
                return this.text(entity.startPoint, entity.textHeight, entity.text, color, {
                    rotation: entity.rotation,
                    anchor: { 1: "middle", 2: "end" }[entity.halign] || "start",
                });
            case "MTEXT":
                return this.text(entity.position, entity.height, entity.text, color, {
                    rotation: entity.rotation,
                    anchor: ["end", "start", "middle"][(entity.attachmentPoint || 1) % 3],
                });
            case "INSERT": {
                const block = this.dxf.blocks?.[entity.name];
                if (!block?.entities || depth >= MAX_DEPTH) {
                    return "";
                }
                const base = block.position || { x: 0, y: 0 };
                const content = this.entities(block.entities, color, depth + 1);
                const copies = [];
                const columns = Math.min(entity.columnCount || 1, 100);
                const rows = Math.min(entity.rowCount || 1, 100);
                for (let column = 0; column < columns; column++) {
                    for (let row = 0; row < rows; row++) {
                        const shift = { x: column * (entity.columnSpacing || 0), y: row * (entity.rowSpacing || 0) };
                        copies.push(
                            `<g transform="translate(${point(entity.position)}) rotate(${number(
                                entity.rotation || 0
                            )}) translate(${point(shift)}) scale(${number(entity.xScale || 1)} ${number(
                                entity.yScale || 1
                            )}) translate(${point({ x: -base.x, y: -base.y })})">${content}</g>`
                        );
                    }
                }
                return copies.join("");
            }
            case "DIMENSION": {
                const block = this.dxf.blocks?.[entity.block];
                return block?.entities && depth < MAX_DEPTH ? this.entities(block.entities, color, depth + 1) : "";
            }
        }
        return "";
    }

    entities(entities, color, depth) {
        return entities.map((entity) => this.entity(entity, color, depth)).join("");
    }
}

export async function renderDrawing({ buffer }) {
    const DxfParser = await loadLib("dxf-parser/dxf-parser.min.js", "DxfParser");
    const text = decodeText(buffer);
    if (text.startsWith("AutoCAD Binary DXF")) {
        throw new PreviewError(_t("This is a binary DXF file: only text DXF files are shown."));
    }
    const drawing = new Drawing(new DxfParser().parseSync(text));
    const shapes = drawing.entities(drawing.dxf.entities || [], "#000000", 0);
    if (!shapes) {
        throw new PreviewError(_t("There is nothing to show in this file."));
    }
    return {
        views: [
            {
                name: "",
                render(doc) {
                    doc.body.innerHTML =
                        '<svg class="om-drawing" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet">' +
                        `<g transform="scale(1 -1)">${shapes}</g></svg>`;
                    const svg = doc.querySelector("svg");
                    const box = svg.getBBox();
                    const margin = Math.max(box.width, box.height, 1) * 0.02;
                    svg.setAttribute(
                        "viewBox",
                        [box.x - margin, box.y - margin, box.width + margin * 2, box.height + margin * 2].join(" ")
                    );
                    for (const shape of svg.querySelectorAll("path, circle")) {
                        shape.setAttribute("vector-effect", "non-scaling-stroke");
                        shape.setAttribute("stroke-width", "1.2");
                    }
                },
            },
        ],
    };
}
