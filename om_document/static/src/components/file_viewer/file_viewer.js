/** @odoo-module **/

import { Component, onWillDestroy, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useAutofocus } from "@web/core/utils/hooks";

const MIN_SCALE = 0.5;
const ZOOM_STEP = 0.5;

/**
 * Files shown full screen, one at a time: the arrows go through them, Escape closes.
 */
export class FileViewer extends Component {
    static template = "om_document.FileViewer";
    static props = { files: Array, startIndex: Number, close: Function };

    setup() {
        useAutofocus();
        this.minScale = MIN_SCALE;
        this.state = useState({ index: this.props.startIndex, scale: 1, angle: 0 });
    }

    get file() {
        return this.props.files[this.state.index];
    }

    get imageStyle() {
        return `transform: scale(${this.state.scale}) rotate(${this.state.angle}deg);`;
    }

    move(step) {
        const count = this.props.files.length;
        Object.assign(this.state, { index: (this.state.index + step + count) % count, scale: 1, angle: 0 });
    }

    zoom(step) {
        this.state.scale = Math.max(MIN_SCALE, this.state.scale + step * ZOOM_STEP);
    }

    rotate() {
        this.state.angle += 90;
    }

    onKeydown(ev) {
        const actions = {
            ArrowRight: () => this.move(1),
            ArrowLeft: () => this.move(-1),
            Escape: () => this.props.close(),
        };
        if (this.file.isImage) {
            Object.assign(actions, {
                "+": () => this.zoom(1),
                "-": () => this.zoom(-1),
                r: () => this.rotate(),
            });
        }
        if (actions[ev.key]) {
            ev.preventDefault();
            actions[ev.key]();
        }
    }
}

let nextId = 1;

/**
 * @returns {{open: Function, close: Function}} opens a file among others in the file viewer; the viewer closes
 *  with the component using it
 */
export function useFileViewer() {
    const key = `om_document.file_viewer_${nextId++}`;
    const components = registry.category("main_components");

    function close() {
        if (components.contains(key)) {
            components.remove(key);
        }
    }

    function open(file, files = [file]) {
        close();
        const viewable = files.filter((item) => item.isViewable);
        if (viewable.includes(file)) {
            components.add(key, {
                Component: FileViewer,
                props: { files: viewable, startIndex: viewable.indexOf(file), close },
            });
        }
    }

    onWillDestroy(close);
    return { open, close };
}
