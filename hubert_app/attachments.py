"""Files sent with a reply: images and notes picked with + Attach, or pasted with Ctrl+V.

A chat opens an attached file from its path, so a reply carries each file's full path
after your text. That works the same in VS Code, the Claude app and a terminal. A pasted
screenshot has no file yet, so it is saved as a PNG under ~/.hubert/pasted first.
"""
import os
import struct
import time
import zlib

from . import config, win32

# what the + picker offers: the pictures Claude can look at, and notes
PICK_TYPES = [("Images and notes", "*.png *.jpg *.jpeg *.gif *.webp *.md *.txt"),
              ("Images", "*.png *.jpg *.jpeg *.gif *.webp"), ("Notes", "*.md *.txt"), ("All files", "*.*")]
KEEP_DAYS = 14      # pasted screenshots older than this are deleted when you paste another


def with_attachments(text, files):
    """The reply as sent: your text, then each file's full path in quotes."""
    paths = " ".join('"%s"' % os.path.abspath(p) for p in files)
    return (text.strip() + " " + paths).strip()


def pasted_dir():
    return os.path.join(config.CONFIG_DIR, "pasted")


def dib_to_png(dib):
    """A Windows device-independent bitmap (the clipboard's CF_DIB) as PNG bytes, or None
    for a kind we do not read. Handles the 24 and 32 bit ones screenshots and browsers give;
    any alpha is dropped, since a 32 bit DIB's alpha is usually unset."""
    if len(dib) < 40:
        return None
    size, w, h, _, bpp, comp, _, _, _, used, _ = struct.unpack_from("<IiiHHIIiiII", dib)
    if bpp not in (24, 32) or comp not in (0, 3) or w <= 0 or h == 0:
        return None
    if comp == 3:       # BI_BITFIELDS: only the usual blue-green-red byte order
        if bpp != 32 or len(dib) < 52 or struct.unpack_from("<III", dib, 40) != (0xFF0000, 0xFF00, 0xFF):
            return None
    n = bpp // 8
    off = size + (12 if comp == 3 and size == 40 else 0) + used * 4
    stride = (w * n + 3) & ~3
    top_down, h = h < 0, abs(h)
    if len(dib) < off + stride * h:
        return None
    raw = bytearray()
    line = bytearray(w * 3)
    for y in range(h):
        start = off + (y if top_down else h - 1 - y) * stride
        row = dib[start:start + w * n]
        line[0::3], line[1::3], line[2::3] = row[2::n], row[1::n], row[0::n]
        raw += b"\0" + line

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def save_png(data):
    """Save a pasted image and return its path; clear out old ones while at it."""
    folder = pasted_dir()
    os.makedirs(folder, exist_ok=True)
    old = time.time() - KEEP_DAYS * 86400
    for name in os.listdir(folder):
        p = os.path.join(folder, name)
        try:
            if name.startswith("pasted-") and os.path.getmtime(p) < old:
                os.remove(p)
        except OSError:
            pass
    stem = time.strftime("pasted-%Y%m%d-%H%M%S")
    path, n = os.path.join(folder, stem + ".png"), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, "%s-%d.png" % (stem, n))
    with open(path, "wb") as f:
        f.write(data)
    return path


def from_clipboard():
    """What Ctrl+V in the reply box should attach: the files copied in Explorer, or a saved
    copy of a copied image or screenshot. None when the clipboard holds text (that is pasted
    as usual, even if an image comes with it, as from Excel) or nothing we can attach."""
    clip = win32.read_clipboard()
    if clip.get("files"):
        return [os.path.normpath(p) for p in clip["files"] if os.path.isfile(p)] or None
    if clip.get("text"):
        return None
    png = clip.get("png")
    if not png and clip.get("dib"):
        png = dib_to_png(clip["dib"])
    if not png:
        return None
    try:
        return [save_png(png)]
    except OSError:
        config.log_error()
        return None
