import {
    Component,
    onMounted,
    onPatched,
    onWillUnmount,
    proxy,
    signal,
    useListener,
    useProps,
} from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";
import { clampBox } from "./plan_model";
import { PlanPopover } from "./plan_popover";

/** Width of the plan in its own pixels; the height follows the background image. */
const SHEET_WIDTH = 1200;
const DEFAULT_RATIO = 0.625;
const DRAG_THRESHOLD = 4;
const MIN_SIZE = 1;
const ZOOM_STEP = 1.25;

/**
 * Background image of a plan with the records drawn on it as shapes, positioned and sized in
 * percent of the plan. Zoom and pan with the mouse wheel, by dragging the background or with two
 * fingers. In edit mode the shapes move and resize with the mouse or a finger, and the records
 * without position are dragged (or tapped, then the plan tapped) from the side panel onto the plan.
 */
export class PlanRenderer extends Component {
    static template = "om_web_plan.PlanRenderer";

    props = useProps(["model", "archInfo", "editMode", "openRecord"]);

    viewportRef = signal.ref();
    sheetRef = signal.ref();

    setup() {
        this.state = proxy({
            scale: 1,
            tx: 0,
            ty: 0,
            natural: { key: null, ratio: DEFAULT_RATIO },
            hideUnmatched: false,
            drag: null, // { id, box } shape being moved or resized
            ghost: null, // { label, color, x, y } record dragged from the panel
            placingId: null, // record of the panel to place with the next tap on the plan
            selectedId: null,
        });
        this.pointers = new Map();
        this.interaction = null;
        this.fittedKey = null;
        this.popover = usePopover(PlanPopover, {
            position: "bottom",
            onClose: () => (this.state.selectedId = null),
        });
        this.onPointerMove = this.onPointerMove.bind(this);
        this.onPointerUp = this.onPointerUp.bind(this);
        useListener(this.viewportRef, "wheel", (ev) => this.onWheel(ev), { passive: false });
        useListener(window, "resize", () => this.fit());
        onMounted(() => this.fitIfNeeded());
        onPatched(() => this.fitIfNeeded());
        onWillUnmount(() => this.stopListening());
    }

    get model() {
        return this.props.model;
    }

    get data() {
        return this.model.data;
    }

    // -------------------------------------------------------------------------
    // Geometry
    // -------------------------------------------------------------------------

    get ratio() {
        const key = this.data.plan?.image_key;
        return key && this.state.natural.key === key ? this.state.natural.ratio : DEFAULT_RATIO;
    }

    get sheetHeight() {
        return Math.round(SHEET_WIDTH * this.ratio);
    }

    get sheetStyle() {
        const { tx, ty, scale } = this.state;
        const size = `width: ${SHEET_WIDTH}px; height: ${this.sheetHeight}px;`;
        return `${size} transform: translate(${tx}px, ${ty}px) scale(${scale});`;
    }

    get shapes() {
        const drag = this.state.drag;
        return this.data.records
            .filter((record) => record.matching || !this.state.hideUnmatched)
            .map((record) => ({
                record,
                box: drag && drag.id === record.id ? drag.box : record.box,
            }));
    }

    get unmatchedCount() {
        return this.data.records.filter((record) => !record.matching).length;
    }

    get unmatchedTitle() {
        return this.state.hideUnmatched
            ? _t("Show the records not matching the search, dimmed")
            : _t("Hide the records not matching the search");
    }

    get placingRecord() {
        return this.data.unplaced.find((record) => record.id === this.state.placingId);
    }

    get unplacedTitle() {
        return _t("Not placed (%s)", this.data.unplacedLength);
    }

    shapeStyle(shape) {
        const { x, y, w, h } = shape.box;
        return `left: ${x}%; top: ${y}%; width: ${w}%; height: ${h}%; --o-plan-color: ${shape.record.color};`;
    }

    shapeClass(shape) {
        const record = shape.record;
        return {
            o_plan_circle: record.shape === "circle",
            o_plan_dimmed: !record.matching,
            o_plan_selected: this.state.selectedId === record.id,
            o_plan_dragging: this.state.drag?.id === record.id,
        };
    }

    get ghostStyle() {
        const { x, y, color } = this.state.ghost;
        return `left: ${x}px; top: ${y}px; --o-plan-color: ${color};`;
    }

    /** Position of a point of the screen on the plan, in percent. */
    pointToPlan(clientX, clientY) {
        const rect = this.sheetRef()?.getBoundingClientRect();
        if (!rect || !rect.width || !rect.height) {
            return null;
        }
        const x = ((clientX - rect.left) / rect.width) * 100;
        const y = ((clientY - rect.top) / rect.height) * 100;
        return { x, y, inside: x >= 0 && x <= 100 && y >= 0 && y <= 100 };
    }

    // -------------------------------------------------------------------------
    // Zoom and pan
    // -------------------------------------------------------------------------

    /** Key of what the fit depends on: the plan, its shape and the size of the viewport. */
    get fitKey() {
        const viewport = this.viewportRef();
        return `${this.data.plan?.id}-${this.sheetHeight}-${viewport?.clientWidth}x${viewport?.clientHeight}`;
    }

    fitIfNeeded() {
        if (this.viewportRef() && this.fittedKey !== this.fitKey) {
            this.fit();
        }
    }

    get fitScale() {
        const viewport = this.viewportRef();
        if (!viewport || !viewport.clientWidth || !viewport.clientHeight) {
            return 1;
        }
        return Math.min(viewport.clientWidth / SHEET_WIDTH, viewport.clientHeight / this.sheetHeight) * 0.96;
    }

    fit() {
        const viewport = this.viewportRef();
        if (!viewport) {
            return;
        }
        this.fittedKey = this.fitKey;
        const scale = this.fitScale;
        this.state.scale = scale;
        this.state.tx = (viewport.clientWidth - SHEET_WIDTH * scale) / 2;
        this.state.ty = (viewport.clientHeight - this.sheetHeight * scale) / 2;
    }

    zoomAt(clientX, clientY, scale) {
        const fitScale = this.fitScale;
        scale = Math.min(Math.max(scale, fitScale * 0.5), fitScale * 12);
        const rect = this.viewportRef().getBoundingClientRect();
        const px = clientX - rect.left;
        const py = clientY - rect.top;
        const factor = scale / this.state.scale;
        this.state.tx = px - (px - this.state.tx) * factor;
        this.state.ty = py - (py - this.state.ty) * factor;
        this.state.scale = scale;
    }

    zoomBy(factor) {
        const rect = this.viewportRef().getBoundingClientRect();
        this.zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, this.state.scale * factor);
    }

    onWheel(ev) {
        ev.preventDefault();
        const factor = Math.exp(-ev.deltaY * (ev.deltaMode === 1 ? 0.05 : 0.0015));
        this.zoomAt(ev.clientX, ev.clientY, this.state.scale * factor);
    }

    onImageLoad(ev) {
        const img = ev.target;
        const key = this.data.plan?.image_key;
        const ratio = img.naturalWidth && img.naturalHeight ? img.naturalHeight / img.naturalWidth : DEFAULT_RATIO;
        if (this.state.natural.key !== key || this.state.natural.ratio !== ratio) {
            this.state.natural = { key, ratio };
        }
    }

    // -------------------------------------------------------------------------
    // Pointer interactions
    // -------------------------------------------------------------------------

    listen() {
        window.addEventListener("pointermove", this.onPointerMove);
        window.addEventListener("pointerup", this.onPointerUp);
        window.addEventListener("pointercancel", this.onPointerUp);
    }

    stopListening() {
        window.removeEventListener("pointermove", this.onPointerMove);
        window.removeEventListener("pointerup", this.onPointerUp);
        window.removeEventListener("pointercancel", this.onPointerUp);
    }

    start(ev, interaction) {
        this.interaction = {
            startX: ev.clientX,
            startY: ev.clientY,
            pointerId: ev.pointerId,
            moved: false,
            ...interaction,
        };
        this.listen();
    }

    /** Background of the plan: pan with one pointer, zoom with two. */
    onViewportPointerDown(ev) {
        if (ev.pointerType === "mouse" && ev.button !== 0) {
            return;
        }
        this.pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (this.pointers.size === 2) {
            const [a, b] = [...this.pointers.values()];
            this.interaction = {
                type: "pinch",
                moved: true,
                distance: Math.hypot(a.x - b.x, a.y - b.y) || 1,
                scale: this.state.scale,
            };
            this.state.drag = null;
            return;
        }
        if (this.pointers.size === 1) {
            this.start(ev, { type: "pan", tx: this.state.tx, ty: this.state.ty });
        }
    }

    /**
     * A shape: a tap opens its popover; in edit mode a drag moves it, or resizes it from a handle;
     * else a drag pans the plan.
     */
    onShapePointerDown(record, ev, handle = null) {
        if (ev.pointerType === "mouse" && ev.button !== 0) {
            return;
        }
        ev.stopPropagation();
        const element = ev.target.closest(".o_plan_shape");
        this.pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (this.props.editMode) {
            const rect = this.sheetRef().getBoundingClientRect();
            this.start(ev, {
                type: handle ? "resize" : "move",
                handle,
                record,
                element,
                box: { ...record.box },
                sheetWidth: rect.width,
                sheetHeight: rect.height,
            });
        } else {
            this.start(ev, { type: "pan", tx: this.state.tx, ty: this.state.ty, record, element });
        }
    }

    /** A record of the "Not placed" panel: drag it onto the plan, or tap it then tap the plan. */
    onUnplacedPointerDown(record, ev) {
        if (ev.pointerType === "mouse") {
            if (ev.button !== 0) {
                return;
            }
            // no text selection while dragging
            ev.preventDefault();
        }
        this.start(ev, { type: "place", record });
    }

    onPointerMove(ev) {
        if (this.pointers.has(ev.pointerId)) {
            this.pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        }
        const it = this.interaction;
        if (!it) {
            return;
        }
        if (it.type === "pinch") {
            const [a, b] = [...this.pointers.values()];
            if (a && b) {
                const distance = Math.hypot(a.x - b.x, a.y - b.y);
                this.zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, (it.scale * distance) / it.distance);
            }
            return;
        }
        if (ev.pointerId !== it.pointerId) {
            return;
        }
        const dx = ev.clientX - it.startX;
        const dy = ev.clientY - it.startY;
        if (!it.moved) {
            if (Math.hypot(dx, dy) < DRAG_THRESHOLD) {
                return;
            }
            it.moved = true;
            this.popover.close();
        }
        if (it.type === "pan") {
            this.state.tx = it.tx + dx;
            this.state.ty = it.ty + dy;
        } else if (it.type === "move") {
            const box = { ...it.box };
            box.x += (dx / it.sheetWidth) * 100;
            box.y += (dy / it.sheetHeight) * 100;
            this.state.drag = { id: it.record.id, box: clampBox(box) };
        } else if (it.type === "resize") {
            const box = { ...it.box };
            if (it.handle.includes("e")) {
                box.w = Math.min(Math.max(box.w + (dx / it.sheetWidth) * 100, MIN_SIZE), 100 - box.x);
            }
            if (it.handle.includes("s")) {
                box.h = Math.min(Math.max(box.h + (dy / it.sheetHeight) * 100, MIN_SIZE), 100 - box.y);
            }
            this.state.drag = { id: it.record.id, box: clampBox(box) };
        } else if (it.type === "place") {
            ev.preventDefault();
            const record = it.record;
            this.state.ghost = { label: record.label, color: record.color, x: ev.clientX, y: ev.clientY };
        }
    }

    async onPointerUp(ev) {
        this.pointers.delete(ev.pointerId);
        const it = this.interaction;
        if (!it || (it.type !== "pinch" && ev.pointerId !== it.pointerId)) {
            return;
        }
        if (it.type === "pinch") {
            if (!this.pointers.size) {
                this.interaction = null;
                this.stopListening();
            }
            return;
        }
        this.interaction = null;
        if (!this.pointers.size) {
            this.stopListening();
        }
        const cancelled = ev.type === "pointercancel";
        if (it.type === "pan") {
            if (it.moved || cancelled) {
                return;
            }
            if (it.record) {
                this.openPopover(it.record, it.element);
            } else if (this.state.placingId && this.props.editMode) {
                await this.placeAt(this.placingRecord, ev.clientX, ev.clientY);
            } else {
                this.popover.close();
            }
        } else if (it.type === "move" || it.type === "resize") {
            const drag = this.state.drag;
            if (!it.moved || cancelled || !drag) {
                this.state.drag = null;
                if (!it.moved && !cancelled) {
                    this.openPopover(it.record, it.element);
                }
                return;
            }
            const saving = this.model.savePosition(it.record, drag.box);
            this.state.drag = null;
            await saving;
        } else if (it.type === "place") {
            this.state.ghost = null;
            if (cancelled) {
                return;
            }
            if (!it.moved) {
                this.state.placingId = this.state.placingId === it.record.id ? null : it.record.id;
                return;
            }
            await this.placeAt(it.record, ev.clientX, ev.clientY);
        }
    }

    async placeAt(record, clientX, clientY) {
        const point = record && this.pointToPlan(clientX, clientY);
        if (!point || !point.inside) {
            return;
        }
        this.state.placingId = null;
        await this.model.place(record, point.x, point.y);
    }

    openPopover(record, element) {
        if (!element) {
            return;
        }
        this.state.selectedId = record.id;
        this.popover.open(element, {
            model: this.model,
            record,
            editMode: this.props.editMode,
            openRecord: this.props.openRecord,
        });
    }

    // -------------------------------------------------------------------------
    // Toolbar
    // -------------------------------------------------------------------------

    async selectPlan(plan) {
        this.popover.close();
        this.state.placingId = null;
        await this.model.selectPlan(plan.id);
    }

    toggleHideUnmatched() {
        this.state.hideUnmatched = !this.state.hideUnmatched;
    }
}
