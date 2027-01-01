"""Synthetic local BMP/JPEG fixtures only. No GUI interaction or TINA process."""
import hashlib
import io
import json
from pathlib import Path
import stat
import struct
import tempfile
from types import SimpleNamespace
from unittest import TestCase, main, SkipTest
from unittest.mock import patch

import tools_picture as picture


def bmp(bits=24, width=2, height=1, pixels=None, palette=b"", masks=b"", encoding=0, dib=40):
    if pixels is None:
        pixels = bytes.fromhex("ffffff 000000 0000")
    offset = 14 + dib + len(masks) + len(palette)
    return (struct.pack("<2sIII", b"BM", offset + len(pixels), 0, offset)
            + struct.pack("<IiiHHIIiiII", dib, width, height, 1, bits, encoding, len(pixels),
                          0, 0, len(palette) // 4, 0)
            + bytes(dib - 40) + masks + palette + pixels)


def changed(data, pos, value, fmt="<I"):
    raw = bytearray(data)
    struct.pack_into(fmt, raw, pos, value)
    return bytes(raw)


def jpeg(plain=False, progressive=False):
    # Pillow is used for generating synthetic test cases only.
    try:
        from PIL import Image
    except ImportError:
        raise SkipTest("Pillow unavailable to synthesize JPEG")
    buffer = io.BytesIO()
    with Image.new("RGB", (34, 29), "white") as img:
        if not plain:
            img.paste((0, 0, 0), (4, 4, 24, 24))
        img.save(buffer, format="JPEG", progressive=progressive)
    return buffer.getvalue()


class PictureTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.identity = picture.macro._directory(self.folder)
        self.path = self.folder / "FlowPicture.bmp"

    def read(self, **overrides):
        args = dict(folder=self.folder, folder_id=self.identity, path=self.path)
        return picture.read_picture(**dict(args, **overrides))

    def test_stable_readback_json(self):
        data = bmp()
        self.path.write_bytes(data)
        with patch.object(picture.macro, "_read", wraps=picture.macro._read) as read:
            result = self.read()
            self.assertEqual(read.call_count, 2)
        self.assertEqual(json.loads(json.dumps(result)), dict(width=2, height=1, bpp=24,
                         bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        self.assertEqual(self.path.read_bytes(), data)

    def test_target_and_directory(self):
        self.path.write_bytes(bmp())
        for bad in (dict(path=self.folder / "other.bmp"), dict(folder_id=(-1, -1)),
                    dict(path=self.folder.parent / self.path.name), dict(path=self.folder / "FlowPicture.BMP")):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                self.read(**bad)
        (self.folder / "extra.tmp").write_bytes(b"extra")
        with self.assertRaises(RuntimeError):
            self.read()

    def test_changed_between_reads(self):
        self.path.write_bytes(bmp())
        with patch.object(picture.time, "sleep", side_effect=lambda _: self.path.write_bytes(bmp(height=-1))):
            with self.assertRaises(RuntimeError):
                self.read()
        with patch.object(picture.time, "sleep", side_effect=lambda _: (self.folder / "new.tmp").touch()):
            with self.assertRaises(RuntimeError):
                self.read()

    def test_true_colour_top_down_and_masks(self):
        for raw in (bmp(16, pixels=bytes.fromhex("0000 ff7f")),
                    bmp(16, pixels=bytes.fromhex("0000 0080"), encoding=3,
                        masks=struct.pack("<III", 0xF800, 0x07E0, 0x001F)),
                    bmp(32, pixels=bytes.fromhex("00000000 000100ff")),
                    bmp(24, height=-1), bmp(dib=108), changed(bmp(), 34, 0)):
            self.assertEqual(picture._bitmap(raw)["height"], 1)

    def test_indexed_packed(self):
        palette = bytes.fromhex("00000000 ffffff00")
        for bits, pixels in ((1, b"\x40\x00\x00\x00"), (4, b"\x01\x00\x00\x00"),
                             (8, b"\x00\x01\x00\x00")):
            self.assertEqual(picture._bitmap(bmp(bits, palette=palette, pixels=pixels))["bpp"], bits)
        # A later invalid index must not be masked by nonuniform earlier pixels.
        with self.assertRaises(RuntimeError):
            picture._bitmap(bmp(8, width=3, palette=palette, pixels=bytes([0, 1, 2, 0])))

    def test_uniform_image_not_rescued_by_noncolour_bytes(self):
        for raw in (bmp(24, pixels=bytes.fromhex("000000 000000 1234")),
                    bmp(32, pixels=bytes.fromhex("00000000 000000ff")),
                    bmp(16, pixels=bytes.fromhex("0000 0080")),
                    bmp(1, palette=bytes.fromhex("00000000 ffffff00"), pixels=bytes.fromhex("3f123456")),
                    bmp(8, palette=bytes.fromhex("aaaaaa00 aaaaaaff"), pixels=bytes([0, 1, 0, 0]))):
            with self.subTest(bits=raw[28]), self.assertRaisesRegex(RuntimeError, "Uniform"):
                picture._bitmap(raw)

    def test_invalid_header_lengths_and_limits(self):
        sample = bmp()
        for raw in (sample[:45], b"ZZ" + sample[2:], sample[:-1], sample + b"0",
                    changed(sample, 6, 1), changed(sample, 10, 52), changed(sample, 14, 12),
                    changed(sample, 18, 0), changed(sample, 22, 0), changed(sample, 18, 16385),
                    changed(sample, 26, 2, "<H"), changed(sample, 28, 12, "<H"),
                    changed(sample, 34, 6), changed(sample, 30, 1),
                    bmp(16, pixels=bytes(4), encoding=3, masks=bytes(12)),
                    bmp(8, pixels=bytes(4)), bmp(1, width=16384, height=1025, pixels=bytes(4))):
            with self.assertRaises(RuntimeError):
                picture._bitmap(raw)

    def test_jpeg_jfif_exif_dqt_and_progressive(self):
        path = self.folder / "FlowPicture.jpg"
        data = jpeg()
        self.assertEqual(data[2:4], b"\xff\xe0")
        without_app = data[:2] + data[4 + int.from_bytes(data[4:6], "big"):]
        self.assertEqual(without_app[2:4], b"\xff\xdb")
        exif = b"Exif\x00\x00II\x2a\x00\x08\x00\x00\x00" + bytes(6)
        app1 = data[:2] + b"\xff\xe1" + struct.pack(">H", len(exif)+2) + exif + without_app[2:]
        for raw in (data, without_app, app1, jpeg(progressive=True)):
            path.write_bytes(raw)
            with self.subTest(marker=raw[3]), patch.object(picture.time, "sleep") as delay, \
                    patch.object(picture.macro, "_read", wraps=picture.macro._read) as read:
                result = picture.read_jpeg(self.folder, self.identity, path)
                delay.assert_called_once_with(0.25)
                self.assertEqual(read.call_count, 2)
                self.assertEqual(json.loads(json.dumps(result)),
                                 dict(width=34, height=29, bpp=24, bytes=len(raw),
                                      sha256=hashlib.sha256(raw).hexdigest()))

    def test_jpeg_invalid_or_uniform(self):
        data = jpeg()
        frame = data.index(b"\xff\xc0")
        for raw in (bmp(), data[:-2], data + data, changed(data, frame+7, 16385, ">H"),
                    changed(data, frame+5, 0, ">H"), changed(data, 4, 65535, ">H"),
                    data[:frame] + data[data.index(b"\xff\xda"):]):
            with self.assertRaises(RuntimeError):
                picture._jpeg(raw)
        with self.assertRaisesRegex(RuntimeError, "Uniform JPEG"):
            picture._jpeg(jpeg(plain=True))

    def test_jpeg_name_and_reparse_rejected(self):
        path = self.folder / "FlowPicture.jpg"
        path.write_bytes(b"placeholder")
        for name in ("FlowPicture.bmp", "FlowPicture.jpeg", "FlowPicture.JPG", "other.jpg"):
            with self.assertRaisesRegex(RuntimeError, "fixed local"):
                picture.read_jpeg(self.folder, self.identity, self.folder / name)
        # Simulate reparse metadata without acquiring privileges to create links.
        for target in (path, self.folder):
            original = Path.lstat
            def substituted(p, *args, **kwargs):
                info = original(p, *args, **kwargs)
                if p != target:
                    return info
                return SimpleNamespace(st_mode=info.st_mode, st_nlink=1,
                                       st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            with patch.object(Path, "lstat", substituted), self.assertRaises(RuntimeError):
                picture.read_jpeg(self.folder, self.identity, path)

    def test_jpeg_changing_file_is_never_decoded(self):
        path = self.folder / "FlowPicture.jpg"
        path.write_bytes(b"one")
        with patch.object(picture.time, "sleep", side_effect=lambda _: path.write_bytes(b"two")), \
                patch.object(picture, "_jpeg") as decoder, self.assertRaisesRegex(RuntimeError, "changed between"):
            picture.read_jpeg(self.folder, self.identity, path)
        decoder.assert_not_called()


if __name__ == "__main__":
    main()
