"""Background page under, watermark text over the pages of a printed PDF."""

import io

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from odoo.tools.pdf import PdfFileReader, PdfFileWriter


def first_page(pdf_bytes):
    reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
    return reader.pages[0]


def _api(obj, name, old_name):
    """A method or attribute of the PDF library: the current name, else the name of PyPDF2 1.x."""
    return getattr(obj, name) if hasattr(obj, name) else getattr(obj, old_name)


def _set_mediabox(page, box):
    if hasattr(page, 'mediabox'):
        page.mediabox = box
    else:
        page.mediaBox = box


def _page_size(page):
    box = _api(page, 'mediabox', 'mediaBox')
    if hasattr(box, 'width'):
        return float(box.width), float(box.height)
    return float(box.getWidth()), float(box.getHeight())


def _image_pdf(image_bytes, width, height):
    """One page PDF of the size of the document page with the image over the whole page."""
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(width, height))
    pdf.drawImage(ImageReader(io.BytesIO(image_bytes)), 0, 0, width=width, height=height,
                  preserveAspectRatio=False, mask='auto')
    pdf.showPage()
    pdf.save()
    return stream.getvalue()


def _watermark_page(marks, width, height):
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(width, height))
    for mark in marks:
        pdf.saveState()
        pdf.setFillColorRGB(*mark['rgb'])
        pdf.setFillAlpha(mark['opacity'])
        pdf.setFont('Helvetica-Bold', mark['size'])
        pdf.translate(width / 2, height / 2)
        pdf.rotate(mark['angle'])
        pdf.drawCentredString(0, -mark['size'] / 3, mark['text'])
        pdf.restoreState()
    pdf.showPage()
    pdf.save()
    return first_page(stream.getvalue())


def _background_bytes(background, width, height):
    """One page PDF of the background, at the size of the document page."""
    kind, content = background
    if kind == 'image':
        return _image_pdf(content, width, height)
    page = first_page(content)
    bg_width, bg_height = _page_size(page)
    if bg_width and bg_height and (abs(bg_width - width) > 1 or abs(bg_height - height) > 1):
        _api(page, 'scale_to', 'scaleTo')(width, height)
    writer = PdfFileWriter()
    _api(writer, 'add_page', 'addPage')(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def stamp_pdf(pdf_bytes, background=None, first_only=False, watermarks=None):
    """Return the PDF with `background` (('pdf'|'image', bytes)) under its pages (only the first
    one with `first_only`) and the `watermarks` over every page."""
    reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
    writer = PdfFileWriter()
    cache = {}
    for index, page in enumerate(reader.pages):
        width, height = _page_size(page)
        if background and (index == 0 or not first_only):
            key = ('bg', round(width), round(height))
            if key not in cache:
                cache[key] = _background_bytes(background, width, height)
            # the page is drawn over a fresh copy of the background page
            under = first_page(cache[key])
            _api(under, 'merge_page', 'mergePage')(page)
            _set_mediabox(under, _api(page, 'mediabox', 'mediaBox'))
            page = under
        if watermarks:
            key = ('wm', round(width), round(height))
            if key not in cache:
                cache[key] = _watermark_page(watermarks, width, height)
            _api(page, 'merge_page', 'mergePage')(cache[key])
        _api(writer, 'add_page', 'addPage')(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
