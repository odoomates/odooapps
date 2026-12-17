import { Component, markRaw, onWillDestroy, onWillStart, proxy, signal, t, useEffect, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { hidePDFJSButtons } from "@web/core/utils/pdfjs";
import { url } from "@web/core/utils/urls";
import { useDebounced } from "@web/core/utils/timing";
import { getFileKind, guessMimetype, hasExactLayout } from "@om_file_preview/core/file_kinds";
import { cleanLinks, findText, FRAME_DOCUMENT, highlight, SANDBOX } from "./document_frame";
import { renderFile } from "./renderers/index";
import { formatSize, PreviewError, readFile } from "./utils";

const EXACT_DELAY = 2000;
const ZOOM_STEP = 1.2;

/** Shows a file, with its tools: search, zoom, print, sheets, the files in it and the exact layout. */
export class FilePreview extends Component {
    static template = "om_file_preview.FilePreview";
    props = useProps({
        file: t.any(),
        compact: t.boolean().optional(false),
    });

    rootRef = signal.ref();
    frameRef = signal.ref();
    pdfRef = signal.ref();
    searchRef = signal.ref();

    setup() {
        this.FRAME_DOCUMENT = FRAME_DOCUMENT;
        this.SANDBOX = SANDBOX;
        this.formatSize = formatSize;
        this.urls = [];
        this.state = proxy({
            status: "loading",
            message: "",
            result: null,
            view: 0,
            frame: 0,
            zoom: 1,
            query: "",
            matches: 0,
            current: 0,
            exact: false,
            exactState: "pending",
            /** The files opened inside this one: a file of an archive, the attachment of an e-mail. */
            inner: [],
        });
        this.ranges = [];
        this.loadId = 0;
        const { file } = this.props;
        this.source = { name: file.name, ...file.previewKind, read: () => readFile(file.previewUrl, file.file_size) };
        this.canExact = Boolean(file.previewSource) && hasExactLayout(this.source.extension);
        this.search = useDebounced(() => this.runSearch(), 200);
        useEffect(() => {
            if (this.pdfRef()) {
                hidePDFJSButtons(this.pdfRef(), { hideDownload: true });
            }
        });
        onWillStart(() => {
            if (this.canExact && this.source.kind === "legacy" && this.source.extension !== "rtf") {
                this.openExact();
            } else {
                this.open(this.source);
            }
        });
        onWillDestroy(() => {
            this.loadId++;
            browser.clearTimeout(this.exactTimer);
            this.release();
        });
    }

    get views() {
        return this.state.result?.views || [];
    }

    get view() {
        return this.views[this.state.view];
    }

    get files() {
        return this.state.result?.files || [];
    }

    get innerName() {
        return this.state.inner.at(-1)?.name;
    }

    get exactOffered() {
        return this.canExact && !this.state.inner.length;
    }

    get zoomPercent() {
        return Math.round(this.state.zoom * 100);
    }

    get hasMore() {
        return Boolean(this.view?.more) && this.view.total > this.view.limit;
    }

    get moreLabel() {
        return _t("%(shown)s of %(total)s rows shown. Show more", {
            shown: this.view.limit,
            total: this.view.total,
        });
    }

    get matchLabel() {
        if (!this.state.matches) {
            return _t("No result");
        }
        return `${this.state.current + 1} / ${this.state.matches}`;
    }

    release() {
        this.state.result?.release?.();
        this.urls.forEach((item) => URL.revokeObjectURL(item));
        this.urls = [];
    }

    /** Read a file and show it. A slower file opened before is forgotten. */
    async open(source) {
        const loadId = ++this.loadId;
        this.release();
        this.ranges = [];
        Object.assign(this.state, {
            status: "loading", result: null, view: 0, zoom: 1, matches: 0, current: 0, message: "", exact: false,
        });
        try {
            const result = await this.makeResult(source);
            if (loadId !== this.loadId) {
                result.release?.();
                return;
            }
            this.state.result = markRaw(result);
            this.state.frame++;
            this.state.status = "ready";
        } catch (error) {
            if (loadId === this.loadId) {
                this.fail(error);
            }
        }
    }

    fail(error) {
        if (!(error instanceof PreviewError)) {
            console.warn("File preview:", error);
        }
        this.state.status = "error";
        this.state.message =
            error instanceof PreviewError ? error.message : _t("This file could not be read: it may be damaged.");
    }

    async makeResult(source) {
        const buffer = await source.read();
        if (source.kind) {
            return renderFile(source.kind, { buffer, extension: source.extension });
        }
        // a file inside another one that browsers show themselves
        const mimetype = guessMimetype(source.name);
        const blobUrl = URL.createObjectURL(new Blob([buffer], { type: mimetype }));
        this.urls.push(blobUrl);
        if (mimetype === "application/pdf") {
            return { pdf: this.pdfViewerUrl(blobUrl) };
        }
        if (mimetype.startsWith("image/")) {
            return {
                views: [
                    {
                        name: "",
                        isImage: true,
                        render(doc) {
                            const image = doc.createElement("img");
                            image.className = "om-image";
                            image.src = blobUrl;
                            doc.body.append(image);
                        },
                    },
                ],
            };
        }
        if (mimetype.startsWith("video/")) {
            return { video: blobUrl };
        }
        if (mimetype.startsWith("audio/")) {
            return { audio: blobUrl };
        }
        throw new PreviewError(_t("There is no preview for this type of file."));
    }

    pdfViewerUrl(source) {
        return `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(source)}#pagemode=none`;
    }

    // The frame ------------------------------------------------------------------------------

    async onFrameLoad() {
        const frame = this.frameRef();
        const doc = frame?.contentDocument;
        if (!doc?.body || !this.view || doc.body.dataset.rendered) {
            return;
        }
        doc.body.dataset.rendered = "1";
        const loadId = this.loadId;
        try {
            await this.view.render(doc);
        } catch (error) {
            if (loadId === this.loadId) {
                this.fail(error);
            }
            return;
        }
        if (this.frameRef() !== frame) {
            return;
        }
        cleanLinks(doc);
        doc.addEventListener("keydown", (ev) => this.onFrameKeydown(ev));
        // a page wider than the screen is shown whole
        if (!doc.querySelector(".om-sheet, .om-code")) {
            const { clientWidth, scrollWidth } = doc.documentElement;
            this.state.zoom = scrollWidth > clientWidth + 1 ? Math.max(clientWidth / scrollWidth, 0.2) : 1;
        }
        this.applyZoom();
        this.runSearch();
    }

    /** The keys typed in the document reach the viewer around it. */
    onFrameKeydown(ev) {
        if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "f") {
            ev.preventDefault();
            this.searchRef()?.focus();
        } else if (["Escape", "ArrowLeft", "ArrowRight"].includes(ev.key) && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
            this.rootRef()?.dispatchEvent(
                new KeyboardEvent("keydown", { key: ev.key, code: ev.code, bubbles: true, cancelable: true })
            );
        }
    }

    onKeydown(ev) {
        if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "f" && this.searchRef()) {
            ev.preventDefault();
            ev.stopPropagation();
            this.searchRef().focus();
        }
    }

    selectView(index) {
        this.state.view = index;
        this.state.frame++;
    }

    showMore() {
        this.view.more();
        this.state.frame++;
    }

    applyZoom() {
        const body = this.frameRef()?.contentDocument?.body;
        if (body) {
            body.style.zoom = this.state.zoom;
        }
    }

    zoom(direction) {
        const factor = direction > 0 ? ZOOM_STEP : 1 / ZOOM_STEP;
        this.state.zoom = direction ? Math.min(Math.max(this.state.zoom * factor, 0.2), 5) : 1;
        this.applyZoom();
    }

    print() {
        this.frameRef()?.contentWindow.print();
    }

    toggleFullscreen() {
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else {
            this.rootRef()?.requestFullscreen?.();
        }
    }

    // Search ---------------------------------------------------------------------------------

    onSearchInput(ev) {
        this.state.query = ev.target.value;
        this.search();
    }

    onSearchKeydown(ev) {
        ev.stopPropagation();
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.moveMatch(ev.shiftKey ? -1 : 1);
        } else if (ev.key === "Escape") {
            ev.target.value = "";
            this.state.query = "";
            this.runSearch();
            ev.target.blur();
        }
    }

    runSearch() {
        const frame = this.frameRef();
        if (!frame?.contentDocument?.body) {
            return;
        }
        this.ranges = findText(frame.contentDocument, this.state.query);
        this.state.matches = this.ranges.length;
        this.state.current = 0;
        highlight(frame, this.ranges, 0);
    }

    moveMatch(step) {
        if (this.ranges.length) {
            this.state.current = (this.state.current + step + this.ranges.length) % this.ranges.length;
            highlight(this.frameRef(), this.ranges, this.state.current);
        }
    }

    // The files in the file ------------------------------------------------------------------

    toInnerSource(file) {
        const found = getFileKind(file.name);
        return { name: file.name.split("/").pop(), kind: found?.kind, extension: found?.extension, read: file.open };
    }

    canOpenFile(file) {
        return Boolean(getFileKind(file.name) || guessMimetype(file.name));
    }

    openFile(file) {
        if (!this.canOpenFile(file)) {
            return this.downloadFile(file);
        }
        const source = this.toInnerSource(file);
        this.state.inner.push(markRaw(source));
        return this.open(source);
    }

    back() {
        this.state.inner.pop();
        return this.open(this.state.inner.at(-1) || this.source);
    }

    async downloadFile(file) {
        let buffer;
        try {
            buffer = await (file.open || file.read)();
        } catch (error) {
            return this.fail(error);
        }
        const link = document.createElement("a");
        link.href = URL.createObjectURL(new Blob([buffer]));
        link.download = file.name.split("/").pop();
        link.click();
        browser.setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    }

    downloadInner() {
        return this.downloadFile(this.state.inner.at(-1));
    }

    // The exact layout -----------------------------------------------------------------------

    get exactParams() {
        return { ...this.props.file.previewSource, name: this.exactName };
    }

    /** The name of the file, with the extension it is known by. */
    get exactName() {
        const { name, extension } = this.source;
        return name?.toLowerCase().endsWith(`.${extension}`) ? name : `${name || "file"}.${extension}`;
    }

    get exactUrl() {
        const params = { ...this.exactParams };
        if (!params.access_token) {
            delete params.access_token;
        }
        return this.pdfViewerUrl(url("/om_file_preview/exact/pdf", params));
    }

    openQuick() {
        browser.clearTimeout(this.exactTimer);
        return this.open(this.source);
    }

    openExact(retry = false) {
        this.loadId++;
        this.release();
        Object.assign(this.state, { status: "ready", result: null, exact: true, exactState: "pending", message: "" });
        return this.checkExact(this.loadId, retry);
    }

    async checkExact(loadId, retry = false) {
        let exactState;
        try {
            exactState = await rpc("/om_file_preview/exact", { ...this.exactParams, retry }, { silent: true });
        } catch {
            exactState = "failed";
        }
        if (loadId !== this.loadId) {
            return;
        }
        this.state.exactState = exactState;
        if (exactState === "pending") {
            this.exactTimer = browser.setTimeout(() => this.checkExact(loadId), EXACT_DELAY);
        }
    }
}

registry.category("lazy_components").add("om_file_preview.FilePreview", FilePreview);
