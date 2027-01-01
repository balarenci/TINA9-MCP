"""Read-only evidence for TINA's FlowPicture.bmp or FlowPicture.jpg.

BMP checks ignore scanline padding, unused palette entries and alpha/reserved
bits. JPEG uses Windows GDI+ on the verified bytes in memory. No window access,
file creation, third-party codecs or external processes.
"""
import hashlib
import os
from pathlib import Path
import re
import struct
import time

import tools_macro_export as macro

require = macro.require
_LIMIT = 16 * 1024 * 1024
_SIDE = 16384
_MASKS = {
    16: ((0x7C00, 0x03E0, 0x001F), (0xF800, 0x07E0, 0x001F)),
    32: ((0xFF0000, 0x00FF00, 0x0000FF),),
}


def _indexed(data, start, width, height, stride, bits, palette):
    """Decode packed indices only where there is a real pixel, MSB first."""
    per_byte = 8 // bits
    mask = (1 << bits) - 1
    indices = [tuple((n >> shift) & mask for shift in range(8 - bits, -1, -bits))
               for n in range(256)]
    full, tail = divmod(width, per_byte)
    first = indices[data[start]][0]
    require(first < len(palette), "BMP pixel outside palette")
    # One byte lookup handles both valid indices and duplicate palette colours.
    # Even after a change, validate every remaining index in the image.
    def category(seq):
        if max(seq) >= len(palette):
            return 2
        return int(any(palette[i] != palette[first] for i in seq))
    table = bytes(category(seq) for seq in indices)
    different = False
    for pos in range(start, start + stride * height, stride):
        packed = data[pos:pos + full].translate(table)
        last = category(indices[data[pos + full]][:tail]) if tail else 0
        require(2 not in packed and last != 2, "BMP pixel outside palette")
        different |= 1 in packed or last == 1
    return different


def _direct(data, start, width, height, stride, bits, mask):
    size = bits // 8
    pixels = memoryview(data)
    first = int.from_bytes(data[start:start + size], "little") & mask
    for pos in range(start, start + stride * height, stride):
        row = pixels[pos:pos + width * size]
        for i in range(size):
            visible = (mask >> (8 * i)) & 255
            if not visible:
                continue
            channel = row[i::size].tobytes()
            if visible != 255:
                channel = channel.translate(bytes(n & visible for n in range(256)))
            if channel.count((first >> (8 * i)) & 255) != width:
                return True
    return False


def _bitmap(data):
    require(54 <= len(data) <= _LIMIT, "Unexpected BMP size")
    sig, size, reserved, start = struct.unpack_from("<2sIII", data)
    require(sig == b"BM" and size == len(data) and not reserved, "Invalid BMP header")
    dib, width, signed_height, planes, bits, encoding, length, _, _, used, important = (
        struct.unpack_from("<IiiHHIIiiII", data, 14))
    height = abs(signed_height)
    require(dib in (40, 52, 56, 108, 124) and 14 + dib <= start < size,
            "Unsupported DIB header or pixel offset")
    require(0 < width <= _SIDE and 0 < height <= _SIDE and width * height <= _LIMIT,
            "Unsupported BMP dimensions")
    require(planes == 1 and bits in (1, 4, 8, 16, 24, 32) and
            (encoding == 0 or encoding == 3 and bits in _MASKS), "Unsupported BMP pixel format")
    if dib == 124:
        require(data[126:138] == bytes(12), "Embedded profiles not supported")
    stride = ((width * bits + 31) // 32) * 4
    require(length in (0, stride * height) and size == start + stride * height,
            "Wrong BMP pixel data length")
    base = 14 + dib
    mask = (1 << min(bits, 24)) - 1 if bits != 16 else 0x7FFF
    if encoding == 3:
        require(start >= 66, "Missing BMP masks")
        masks = struct.unpack_from("<III", data, 54)
        require(masks in _MASKS[bits], "Unexpected BMP masks")
        mask = masks[0] | masks[1] | masks[2]
        if dib == 40:
            base += 12
        if dib >= 56:
            alpha, = struct.unpack_from("<I", data, 66)
            require(alpha & mask == 0 and alpha < 1 << bits, "Invalid BMP alpha mask")
    if bits <= 8:
        count = used or 1 << bits
        require(important <= count <= 1 << bits and start == base + 4 * count,
                "Invalid BMP palette")
        palette = [data[pos:pos + 3] for pos in range(base, start, 4)]
        varied = _indexed(data, start, width, height, stride, bits, palette)
    else:
        require(start == base and not used and not important, "Unexpected true-colour BMP table")
        varied = _direct(data, start, width, height, stride, bits, mask)
    require(varied, "Uniform BMP contains no visible picture contrast")
    return dict(width=width, height=height, bpp=bits)


def _jpeg_size(data):
    """Bound dimensions before allocation, without assuming a JFIF APP0 tag."""
    require(20 <= len(data) <= _LIMIT and data.startswith(b"\xff\xd8\xff")
            and data[3] in (0xE0, 0xE1, 0xDB) and data.endswith(b"\xff\xd9"),
            "Unexpected JPEG signature")
    pos, size, scans = 2, None, 0
    while pos < len(data):
        require(data[pos] == 255, "Invalid JPEG marker")
        while pos < len(data) and data[pos] == 255:
            pos += 1
        require(pos < len(data), "Incomplete JPEG marker")
        tag = data[pos]
        pos += 1
        if tag == 0xD9:
            require(pos == len(data) and scans and size, "Missing JPEG frame or extra payload")
            return size
        require(tag in (0xC0, 0xC1, 0xC2, 0xC4, 0xDB, 0xDD, 0xDA, 0xFE)
                or 0xE0 <= tag <= 0xEF, "Unsupported JPEG marker")
        length = int.from_bytes(data[pos:pos + 2], "big")
        end = pos + length
        require(length >= 2 and end <= len(data) - 2, "Invalid JPEG segment length")
        if tag in (0xC0, 0xC1, 0xC2):
            require(not size and length >= 11, "Invalid JPEG frame")
            precision, h, w, components = struct.unpack_from(">BHHB", data, pos + 2)
            require(precision == 8 and components in (1, 3) and length == 8 + 3 * components,
                    "Unsupported JPEG colour format")
            require(0 < w <= _SIDE and 0 < h <= _SIDE and w * h <= _LIMIT,
                    "Unsupported JPEG dimensions")
            size = w, h
        pos = end
        if tag == 0xDA:
            require(size and length >= 8 and length == 6 + 2 * data[end - length + 2],
                    "Invalid JPEG scan header")
            scans += 1
            require(scans <= 64, "Too many JPEG scans")
            # Stuffed bytes and restart markers belong to the compressed scan.
            marker = re.compile(b"\xff[^\x00\xd0-\xd7]").search(data, pos)
            require(marker and marker.start() > pos, "Empty JPEG scan")
            pos = marker.start()
    raise RuntimeError("Missing JPEG end marker")


def _jpeg(data):
    import ctypes as c
    from uuid import UUID
    width, height = _jpeg_size(data)
    ptr, integer, uint = c.c_void_p, c.c_int, c.c_uint

    class Startup(c.Structure):
        _fields_ = [("version", uint), ("callback", ptr), ("no_thread", integer),
                    ("no_external_codecs", integer)]

    class BitmapData(c.Structure):
        _fields_ = [("width", uint), ("height", uint), ("stride", integer),
                    ("format", integer), ("pixels", ptr), ("reserved", c.c_size_t)]

    gdip = c.WinDLL("gdiplus.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    shell = c.WinDLL("shlwapi.dll", winmode=0x800)
    make_stream = shell.SHCreateMemStream
    make_stream.argtypes, make_stream.restype = [c.c_char_p, uint], ptr
    token, image, stream = c.c_size_t(), ptr(), None
    locked = BitmapData()
    startup = Startup(1, None, 0, 1)
    require(gdip.GdiplusStartup(c.byref(token), c.byref(startup), None) == 0, "Cannot start GDI+")
    try:
        stream = ptr(make_stream(data, len(data)))
        require(stream and gdip.GdipLoadImageFromStream(stream, c.byref(image)) == 0 and image,
                "GDI+ rejected JPEG image")
        raw = (c.c_ubyte * 16)()
        w, h = uint(), uint()
        require(gdip.GdipGetImageRawFormat(image, c.byref(raw)) == 0
                and bytes(raw) == UUID("b96b3cae-0728-11d3-9d7b-0000f81ef32e").bytes_le
                and gdip.GdipGetImageWidth(image, c.byref(w)) == 0
                and gdip.GdipGetImageHeight(image, c.byref(h)) == 0
                and (w.value, h.value) == (width, height), "JPEG decoder/header disagreement")
        rect = (integer * 4)(0, 0, width, height)
        rgb = 0x21808  # PixelFormat24bppRGB
        require(gdip.GdipBitmapLockBits(image, rect, 1, rgb, c.byref(locked)) == 0,
                "Cannot read JPEG pixels")
        try:
            require(locked.pixels and locked.format == rgb and (locked.width, locked.height) == (width, height)
                    and abs(locked.stride) >= 3 * width, "Invalid decoded JPEG layout")
            uniform = c.string_at(locked.pixels, 3) * width
            require(any(c.string_at(locked.pixels + i * locked.stride, 3 * width) != uniform
                        for i in range(height)), "Uniform JPEG contains no visible picture contrast")
        finally:
            gdip.GdipBitmapUnlockBits(image, c.byref(locked))
        return dict(width=width, height=height, bpp=24)
    finally:
        if image:
            gdip.GdipDisposeImage(image)
        if stream:
            # Release IStream only once its GDI+ image has been disposed.
            vtable = c.cast(stream, c.POINTER(c.POINTER(ptr)))[0]
            c.WINFUNCTYPE(uint, ptr)(vtable[2])(stream)
        gdip.GdiplusShutdown(token)


def _exclusive(folder, folder_id, path):
    require(macro._directory(folder) == folder_id, "Picture directory identity changed")
    entries = folder.iterdir()
    child = next(entries, None)
    require(child == path and child.name == path.name and next(entries, None) is None,
            "Unexpected picture outputs")


def read_picture(folder, folder_id, path):
    """Return JSON-safe size, digest, dimensions and bit depth for a stable BMP."""
    return _read_output(folder, folder_id, path, "FlowPicture.bmp", _bitmap)


def read_jpeg(folder, folder_id, path):
    """Read only the fixed JPEG and report its decoded 24-bit RGB depth."""
    return _read_output(folder, folder_id, path, "FlowPicture.jpg", _jpeg)


def _read_output(folder, folder_id, path, name, decoder):
    folder, path = Path(folder), Path(path)
    require(folder.is_absolute() and re.fullmatch(r"[A-Za-z]:", folder.drive)
            and ".." not in folder.parts and path.parent == folder and path.name == name,
            "Expected the fixed local picture output")
    _exclusive(folder, folder_id, path)
    first = macro._read(path)
    time.sleep(0.25)
    _exclusive(folder, folder_id, path)
    info, digest = macro._read(path)
    require((info, digest) == first, "Picture changed between reads")
    # Bind the parsed bytes to the file identity and digest that were observed
    # twice, even if the directory contents change during the final read.
    with path.open("rb") as stream:
        s = os.fstat(stream.fileno())
        require((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == info and s.st_nlink == 1,
                "Picture file identity changed")
        data = stream.read(_LIMIT + 1)
    require(len(data) == info[2] and hashlib.sha256(data).hexdigest() == digest,
            "Picture bytes changed after verification")
    picture = decoder(data)
    _exclusive(folder, folder_id, path)
    require(macro._file_info(path) == info, "Picture changed during validation")
    return dict(bytes=len(data), sha256=digest, **picture)
