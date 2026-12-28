"""Printing and PDF export for ABasic (PRINT module backend).

The buffer holds pages of text lines; the same buffer feeds either the
wx print/preview dialogs (platform printing) or a self-contained
minimal PDF writer, so PRINT.PDFSAVE needs no third-party packages.
"""

from __future__ import annotations


class PrintBuffer:
    """Accumulated print job: pages of text lines."""

    def __init__(self):
        self.pages: list[list[str]] = [[]]

    def add_line(self, text: str):
        self.pages[-1].append(text)

    def page_break(self):
        self.pages.append([])

    def clear(self):
        self.pages = [[]]

    def is_empty(self) -> bool:
        return all(not page for page in self.pages)


_BUFFER: PrintBuffer | None = None


def buffer() -> PrintBuffer:
    global _BUFFER
    if _BUFFER is None:
        _BUFFER = PrintBuffer()
    return _BUFFER


# ---------------------------------------------------------------------------
# Minimal PDF writer (PDF 1.4, Helvetica, one content stream per page)
# ---------------------------------------------------------------------------

def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_pdf(pages: list[list[str]], path: str, title: str = "") -> int:
    """Write *pages* (lists of text lines) as a PDF file. Returns the
    number of pages written."""
    objects: dict[int, bytes] = {}

    def put(obj_id: int, obj: bytes):
        objects[obj_id] = obj

    page_count = max(len(pages), 1)
    catalog_id = 1
    pages_id = 2
    font_id = 3
    content_first = 4
    page_first = content_first + page_count

    put(catalog_id,
        f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
    put(font_id,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>")

    for index in range(page_count):
        page = pages[index] if index < len(pages) else [""]
        lines = []
        baseline = 792 - 72          # US Letter, 1in top margin
        for text in page[:64]:
            lines.append(
                b"BT /F1 12 Tf 72 " + str(baseline).encode() + b" Td (" +
                _pdf_escape(text).encode("latin-1", "replace") + b") Tj ET")
            baseline -= 14
            if baseline < 72:
                break
        stream = b"\n".join(lines)
        put(content_first + index,
            b"<< /Length " + str(len(stream)).encode() +
            b" >>\nstream\n" + stream + b"\nendstream")
        put(page_first + index,
            (f"<< /Type /Page /Parent {pages_id} 0 R "
             "/MediaBox [0 0 612 792] /Contents "
             f"{content_first + index} 0 R /Resources << /Font << /F1 "
             f"{font_id} 0 R >> >> >>").encode())

    kids = " ".join(f"{page_first + index} 0 R"
                    for index in range(page_count))
    put(pages_id,
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode())

    info_id = page_first + page_count
    put(info_id,
        ("<< /Title (" + _pdf_escape(title) + ") >>").encode("latin-1",
                                                             "replace"))

    out = bytearray(b"%PDF-1.4\n%\xc7\xec\x8f\xa2\n")
    positions: list[tuple[int, int]] = []
    for obj_id in sorted(objects):
        positions.append((obj_id, len(out)))
        out.extend(f"{obj_id} 0 obj\n".encode())
        out.extend(objects[obj_id])
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    count = len(objects)
    out.extend(f"xref\n0 {count + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for _obj_id, pos in positions:
        out.extend(f"{pos:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {count + 1} /Root {catalog_id} 0 R "
               f"/Info {info_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
               .encode())
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return page_count


# ---------------------------------------------------------------------------
# wx printing glue (dialogs / preview / printing)
# ---------------------------------------------------------------------------

def page_setup(line=None):
    import wx
    data = wx.PrintData()
    dialog = wx.PageSetupDialog(wx.GetApp().GetTopWindow(), data)
    try:
        dialog.ShowModal()
    finally:
        dialog.Destroy()


def _printout():
    import wx

    class _ABasicPrintout(wx.Printout):
        def HasPage(self, page):
            return 1 <= page <= len(buffer().pages)

        def GetPageInfo(self):
            total = max(len(buffer().pages), 1)
            return (1, total, 1, total)

        def OnPrintPage(self, page):
            dc = self.GetDC()
            pages = buffer().pages
            if 1 <= page <= len(pages):
                y = 72
                for text in pages[page - 1][:64]:
                    dc.DrawText(text, 72, y)
                    y += 14 * 2  # scaled DC units approximated per line
                    if y > 792:
                        break
            return True

    return _ABasicPrintout()


def preview(line=None):
    import wx
    frame = wx.GetApp().GetTopWindow()
    printout = _printout()
    preview_obj = wx.PrintPreview(printout, _printout())
    if not preview_obj.IsOk():
        raise RuntimeAbasicError("GuiException",
                                 "PRINT: preview is not available", line)
    frame_window = wx.PreviewFrame(preview_obj, frame, "Print preview")
    frame_window.Initialize()
    frame_window.Show(True)


def print_dialog(line=None):
    import wx
    frame = wx.GetApp().GetTopWindow()
    data = wx.PrintDialogData()
    printer = wx.Printer(data)
    printout = _printout()
    if not printer.Print(frame, printout, True):
        if printer.GetLastError() == wx.PRINTER_CANCELLED:
            return False
        raise RuntimeAbasicError("GuiException",
                                 "PRINT: printing failed", line)
    return True
