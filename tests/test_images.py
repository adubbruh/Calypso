"""Tests for the image tools. See test_calypso.py for how to run them."""

import errno
import io
import os
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageCms, ImageOps
from PIL.PngImagePlugin import PngInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "actions/calypso"))
import images  # noqa: E402

CW, CCW = Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_90
WHITE = (255, 255, 255)
XMP = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><r tiff:Orientation="6" '
    b'exif:PixelXDimension="40"><xmp:Rating>5</xmp:Rating>'
    b"<exif:PixelYDimension>20</exif:PixelYDimension></r></x:xmpmeta>"
)
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def picture(mode="RGB"):
    """An image in which every rotation and reflection looks different."""
    image = Image.new("RGB", (40, 20), "red")
    image.paste("blue", (0, 0, 16, 8))
    image.paste("lime", (24, 0, 40, 8))
    return image.convert(mode)


def details(orientation=None):
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    if orientation:
        exif[0x0112] = orientation
    exif[0x8769] = {0x9003: "2024:01:02 03:04:05", 0xA002: 40, 0xA003: 20}
    exif[0x8825] = {1: "N", 2: (51.0, 30.0, 0.0)}
    return exif


def shown(path):
    """Return an image as a viewer shows it."""
    with Image.open(path) as image:
        image.load()
        return ImageOps.exif_transpose(image).convert("RGBA")


class ImageCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def save(self, name, image=None, **options):
        path = self.folder / name
        (image or picture()).save(path, **options)
        return str(path)

    def jpeg(self, name="a.jpg", orientation=6, xmp=XMP):
        path = self.save(
            name, exif=details(orientation), quality=95, icc_profile=SRGB,
            comment=b"SecretComment",
        )
        if xmp:
            data = images.insert_segment(
                Path(path).read_bytes(), images.XMP_HEADER + xmp
            )
            Path(path).write_bytes(data)
        return path

    def names(self):
        return sorted(os.listdir(self.folder))

    def assert_same(self, path, expected):
        actual = shown(path)
        self.assertEqual(actual.size, expected.size)
        self.assertEqual(actual.tobytes(), expected.tobytes())

    def assert_refused(self, action, *arguments):
        """Check for an error that changes nothing. Returns its text."""
        before = {name: (self.folder / name).read_bytes() for name in self.names()}
        with self.assertRaises(images.ImageError) as caught:
            action(*arguments)
        after = {name: (self.folder / name).read_bytes() for name in self.names()}
        self.assertEqual(before, after)
        return str(caught.exception)


class Rotate(ImageCase):
    def assert_rotates(self, path):
        for clockwise, turn in ((True, CW), (False, CCW), (False, CCW)):
            expected = shown(path).transpose(turn)
            images.rotate(path, clockwise)
            self.assert_same(path, expected)
        self.assertFalse([n for n in self.names() if n.startswith(".")])

    def test_copy_leaves_the_original(self):
        for path in (self.jpeg(), self.save("b.png")):
            before, expected = Path(path).read_bytes(), shown(path).transpose(CW)
            os.chmod(path, 0o444)
            for name in ("(rotated)", "(rotated) (2)"):
                images.rotate(path, True, copy=True)
                stem, extension = os.path.splitext(path)
                self.assert_same(f"{stem} {name}{extension}", expected)
            self.assertEqual(Path(path).read_bytes(), before)
        self.assertEqual(len(self.names()), 6)

    def test_every_orientation_of_a_jpeg_without_touching_its_pixels(self):
        for orientation in (None, *range(1, 9)):
            path = self.jpeg(orientation=orientation)
            pixels = Path(path).read_bytes().split(b"\xff\xda", 1)[1]
            self.assert_rotates(path)
            self.assertEqual(
                Path(path).read_bytes().split(b"\xff\xda", 1)[1], pixels
            )

    def test_rotating_back_restores_a_jpeg_exactly(self):
        path = self.jpeg(orientation=1, xmp=XMP.replace(b'"6"', b'"1"'))
        before = Path(path).read_bytes()
        images.rotate(path, True)
        self.assertNotEqual(Path(path).read_bytes(), before)
        images.rotate(path, False)
        self.assertEqual(Path(path).read_bytes(), before)

    def test_jpeg_metadata_is_kept_and_agrees(self):
        for orientation in (None, 1):
            path = self.jpeg(orientation=orientation)
            images.rotate(path, True)
            with Image.open(path) as image:
                exif = image.getexif()
                self.assertEqual(exif[0x0112], 6)
                self.assertEqual(exif[0x010F], "SecretCamera")
                self.assertEqual(exif.get_ifd(0x8825)[2], (51.0, 30.0, 0.0))
                self.assertEqual(exif.get_ifd(0x8769)[0xA002], 40)
                self.assertIn(b'tiff:Orientation="6"', images.read_xmp(image))
                self.assertEqual(image.info["icc_profile"], SRGB)

    def test_jpeg_without_any_metadata(self):
        self.assert_rotates(self.save("a.jpg"))

    def test_other_formats(self):
        alpha = picture("RGBA")
        alpha.putpixel((3, 3), (9, 8, 7, 0))
        palette = picture("P")
        for name, image, options in (
            ("a.png", alpha, {"exif": details(6)}),
            ("a.png", palette, {"transparency": palette.getpixel((0, 0))}),
            ("a.png", picture("L"), {}),
            ("a.png", picture("1"), {}),
            ("a.webp", alpha, {"lossless": True, "exact": True}),
            ("a.bmp", picture(), {}),
            ("a.gif", palette, {"transparency": palette.getpixel((0, 0))}),
            ("a.gif", palette, {}),
            ("a.tif", picture(), {"tiffinfo": {0x0112: 3}}),
            ("a.tif", picture(), {}),
            ("a.tif", Image.new("I;16", (4, 3), 40000), {}),
        ):
            with self.subTest(name=name, mode=image.mode):
                self.assert_rotates(self.save(name, image, **options))

    def test_png_details_are_kept(self):
        info = PngInfo()
        info.add_text("Title", "Héllo")
        info.add_itxt(images.PNG_XMP, XMP.decode())
        info.add(b"gAMA", struct.pack(">I", 45455))
        path = self.save("a.png", pnginfo=info, exif=details(6), icc_profile=SRGB)
        images.rotate(path, True)
        with Image.open(path) as image:
            image.load()
            self.assertEqual(image.size, (40, 20))
            self.assertEqual(image.text["Title"], "Héllo")
            self.assertAlmostEqual(image.info["gamma"], 0.45455)
            self.assertEqual(image.info["icc_profile"], SRGB)
            self.assertEqual(image.getexif().get(0x0112, 1), 1)
            self.assertIn(b'tiff:Orientation="1"', images.read_xmp(image))

    def test_lossy_webp_stays_lossy(self):
        path = self.save("a.webp", quality=80)
        images.rotate(path, True)
        self.assertEqual(shown(path).size, (20, 40))
        self.assertFalse(images.is_lossless_webp(path))

    def test_permissions_and_links_are_kept(self):
        path = self.jpeg()
        os.chmod(path, 0o640)
        link = self.folder / "link.jpg"
        link.symlink_to("a.jpg")
        images.rotate(str(link), True)
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o640)

    def test_failures_leave_the_original(self):
        full = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        for name in ("a.jpg", "a.png"):
            path = self.jpeg() if name == "a.jpg" else self.save(name)
            for target in ("os.replace", "os.fsync"):
                with mock.patch(f"images.{target}", side_effect=full):
                    self.assertIn("space", self.assert_refused(images.rotate, path, True))
            broken = Path(path).read_bytes()[:-40]
            with mock.patch("images.encode", return_value=broken):
                with mock.patch("images.turn_jpeg", return_value=(broken[:60], 6)):
                    self.assert_refused(images.rotate, path, True)

    def test_result_that_differs_is_not_used(self):
        path = self.save("a.png")
        other = io.BytesIO()
        Image.new("RGB", (20, 40)).save(other, "PNG")
        with mock.patch("images.encode", return_value=other.getvalue()):
            self.assertIn(
                "original is unchanged", self.assert_refused(images.rotate, path, True)
            )

    def test_change_by_another_program_is_kept(self):
        path = self.save("a.png")
        encode = images.encode

        def interfere(*arguments):
            Path(path).write_bytes(b"newer")
            return encode(*arguments)

        with mock.patch("images.encode", side_effect=interfere):
            with self.assertRaises(images.ImageError):
                images.rotate(path, True)
        self.assertEqual(Path(path).read_bytes(), b"newer")
        self.assertEqual(self.names(), ["a.png"])

    def test_two_quick_clicks_both_count(self):
        path = self.save("a.png", picture().resize((800, 400)))
        expected = shown(path).transpose(Image.Transpose.ROTATE_180)
        threads = [
            threading.Thread(target=images.rotate, args=(path, True)) for _ in range(2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assert_same(path, expected)

    @unittest.skipIf(os.geteuid() == 0, "root can change any file")
    def test_read_only_file(self):
        path = self.jpeg()
        os.chmod(path, 0o444)
        self.assertIn("permission", self.assert_refused(images.rotate, path, True))


class Convert(ImageCase):
    def convert(self, path, format, background=WHITE, remove=False):
        return images.convert(path, format, 90, background, remove)

    def test_names_are_never_reused(self):
        path = self.save("a.b.png")
        self.save("a.b.jpg")
        before = (self.folder / "a.b.jpg").read_bytes()
        for expected in ("a.b (2).jpg", "a.b (3).jpg"):
            self.assertEqual(os.path.basename(self.convert(path, "JPEG")), expected)
        self.assertEqual((self.folder / "a.b.jpg").read_bytes(), before)
        self.assertEqual(len(self.names()), 4)

    def test_transparency(self):
        image = Image.new("RGBA", (40, 20), (255, 0, 0, 0))
        path = self.save("a.png", image)
        result = shown(self.convert(path, "JPEG", (0, 0, 255))).getpixel((5, 5))
        self.assertGreater(result[2], 250)
        self.assertLess(result[0], 5)
        self.assertEqual(shown(self.convert(path, "WEBP")).getpixel((5, 5))[3], 0)
        image = picture("P")
        corner = image.getpixel((0, 0))
        palette = self.save("p.gif", image, transparency=corner)
        self.assertTrue(images.inspect(palette).transparent)
        self.assertEqual(
            shown(self.convert(palette, "PNG")).tobytes(), shown(palette).tobytes()
        )

    def test_metadata_is_kept_and_agrees(self):
        path = self.jpeg()
        for format in ("PNG", "WEBP"):
            with Image.open(self.convert(path, format)) as image:
                image.load()
                self.assertEqual(image.size, (20, 40))
                exif = image.getexif()
                self.assertEqual(exif[0x010F], "SecretCamera")
                self.assertEqual(exif.get(0x0112, 1), 1)
                inner = exif.get_ifd(0x8769)
                self.assertEqual((inner[0xA002], inner[0xA003]), (20, 40))
                self.assertEqual(inner[0x9003], "2024:01:02 03:04:05")
                self.assertEqual(exif.get_ifd(0x8825)[1], "N")
                self.assertEqual(image.info["icc_profile"], SRGB)
                xmp = images.read_xmp(image)
                for part in (
                    b'Orientation="1"',
                    b'PixelXDimension="20"',
                    b"<exif:PixelYDimension>40<",
                    b"<xmp:Rating>5<",
                ):
                    self.assertIn(part, xmp)
            self.assertEqual(shown(path).size, (20, 40))

    def test_metadata_reaches_jpeg(self):
        source = self.convert(self.jpeg(), "PNG")
        with Image.open(self.convert(source, "JPEG")) as image:
            self.assertEqual(image.getexif()[0x010F], "SecretCamera")
            self.assertIn(b"Rating>5", images.read_xmp(image))

    def test_metadata_can_be_removed(self):
        info = PngInfo()
        info.add_text("Author", "SecretName")
        png = self.save("b.png", pnginfo=info, exif=details(6))
        for path in (self.jpeg(), png):
            for format in images.EXTENSIONS:
                result = self.convert(path, format, remove=True)
                data = Path(result).read_bytes()
                for trace in (b"Secret", b"2024:01", b"Rating", b"Exif\0"):
                    self.assertNotIn(trace, data)
                self.assertEqual(shown(result).size, (20, 40))
            with Image.open(self.convert(self.jpeg(), "PNG", remove=True)) as image:
                self.assertEqual(image.info["icc_profile"], SRGB)

    def test_profile_of_another_color_space_is_not_kept(self):
        path = self.save("a.jpg", picture("CMYK"), icc_profile=b"not for RGB")
        with Image.open(self.convert(path, "PNG")) as image:
            self.assertEqual(image.mode, "RGB")
            self.assertNotIn("icc_profile", image.info)

    def test_tiff_storage_details_are_not_copied(self):
        path = self.save("a.tif", tiffinfo={0x0112: 6, 0x010E: "Kept"})
        with Image.open(self.convert(path, "JPEG")) as image:
            self.assertEqual(dict(image.getexif()), {0x010E: "Kept"})
            self.assertEqual(image.size, (20, 40))

    def test_unsuitable_images_are_refused(self):
        frames = [Image.new("RGB", (9, 9), color) for color in ("red", "blue")]
        many = {"save_all": True, "append_images": frames[1:]}
        deep = Image.new("I;16", (4, 3), 40000)
        cut = self.folder / "cut.jpg"
        cut.write_bytes(Path(self.jpeg()).read_bytes()[:-200])
        text = self.folder / "text.png"
        text.write_text("hello")
        for path, reason in (
            (self.save("a.gif", frames[0], **many), "animated"),
            (self.save("a.webp", frames[0], **many), "animated"),
            (self.save("a.tif", frames[0], **many), "pages"),
            (self.save("deep.png", deep), "8 bits"),
            (self.save("photo.nef", format="TIFF"), "RAW"),
            (str(cut), "damaged"),
            (str(text), "damaged"),
            (str(self.folder / "missing.png"), "No such file"),
        ):
            with self.subTest(path=path):
                self.assertIn(reason, self.assert_refused(self.convert, path, "PNG"))

    def test_huge_images_are_refused(self):
        path = self.save("a.png")
        with mock.patch.object(Image, "MAX_IMAGE_PIXELS", 100):
            self.assertIn("too large", self.assert_refused(self.convert, path, "JPEG"))

    def test_side_limit_of_webp(self):
        path = self.save("a.png", Image.new("L", (16384, 1)))
        self.assertIn("16383", self.assert_refused(self.convert, path, "WEBP"))

    def test_full_drive_leaves_nothing_behind(self):
        full = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        path = self.save("a.png")
        for target in ("os.replace", "os.fsync"):
            with mock.patch(f"images.{target}", side_effect=full):
                self.assertIn("space", self.assert_refused(self.convert, path, "JPEG"))


class Resize(ImageCase):
    def test_sizes(self):
        self.assertEqual(images.fit_within((4000, 3000), (1280, 1280)), (1280, 960))
        self.assertEqual(images.fit_within((800, 600), (1280, 1280)), (800, 600))
        self.assertEqual(images.fit_within((9000, 2), (100, 100)), (100, 1))
        self.assertEqual(images.scaled((3, 5), 2), (6, 10))

    def test_every_format_keeps_its_format(self):
        for name, mode in (
            ("a.jpg", "RGB"), ("b.jpg", "CMYK"), ("c.jpg", "L"), ("a.png", "RGBA"),
            ("b.png", "P"), ("c.png", "1"), ("a.webp", "RGBA"), ("a.bmp", "RGB"),
            ("a.tif", "RGB"), ("a.gif", "P"),
        ):  # fmt: skip
            with self.subTest(name=name):
                path = self.save(name, picture(mode))
                before = Path(path).read_bytes()
                result = images.resize(path, lambda size: images.scaled(size, 0.5))
                stem, extension = os.path.splitext(name)
                self.assertEqual(
                    os.path.basename(result), f"{stem} (20 × 10){extension}"
                )
                with Image.open(result) as image, Image.open(path) as original:
                    self.assertEqual(image.size, (20, 10))
                    self.assertEqual(image.format, original.format)
                self.assertEqual(Path(path).read_bytes(), before)

    def test_size_applies_to_the_image_as_shown(self):
        path = self.jpeg(orientation=6)
        self.assertEqual(images.inspect(path).size, (20, 40))
        result = images.resize(path, lambda size: images.fit_within(size, (10, 20)))
        with Image.open(result) as image:
            self.assertEqual(image.size, (10, 20))
            self.assertNotIn(0x0112, image.getexif())
            inner = image.getexif().get_ifd(0x8769)
            self.assertEqual((inner[0xA002], inner[0xA003]), (10, 20))
            self.assertIn(b'PixelXDimension="10"', images.read_xmp(image))

    def test_metadata_can_be_removed(self):
        result = images.resize(self.jpeg(), lambda size: (9, 9), True)
        self.assertNotIn(b"Secret", Path(result).read_bytes())

    def test_transparent_edges_do_not_pick_up_hidden_color(self):
        image = Image.new("RGBA", (40, 40), (0, 255, 0, 0))
        image.paste((255, 0, 0, 255), (0, 0, 21, 40))
        result = shown(images.resize(self.save("a.png", image), lambda _size: (20, 20)))
        self.assertLess(result.getpixel((10, 10))[1], 5)


if __name__ == "__main__":
    unittest.main()
