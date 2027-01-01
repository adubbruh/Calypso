"""Convert, resize and rotate images. Installed by Calypso.

This module has no windows. Converting and resizing create new files. Rotating
changes the file itself, but only once a complete, checked copy is ready.
"""

import contextlib
import fcntl
import io
import os
import re
import shutil
import struct
import sys
import tempfile
import traceback
import warnings
from dataclasses import dataclass, field

from PIL import Image, ImageCms, ImageOps
from PIL.PngImagePlugin import PngInfo

EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}  # To convert to.
READABLE = ("JPEG", "PNG", "WEBP", "BMP", "TIFF", "GIF")
LIMIT = 250_000_000  # Pixels. Enough for a 200-megapixel phone camera.
SIDE_LIMITS = {"JPEG": 65535, "WEBP": 16383, "GIF": 65535}
RESIZE_QUALITY = 92
PNG_EFFORT = 3  # Much faster than the usual 6, for slightly larger files.
ROTATE_QUALITY = 95  # For WebP images that are not lossless.

ORIENTATION = 0x0112
EXIF_DETAILS = 0x8769
MAKER_NOTE = 0x927C
# Camera, date, author, location and similar. The other tags describe how the
# old file stored its pixels.
KEPT_TAGS = {
    *(0x010E, 0x010F, 0x0110, 0x0131, 0x0132, 0x013B, 0x8298, 0x4746, 0x4749),
    *(0x9C9B, 0x9C9C, 0x9C9D, 0x9C9E, 0x9C9F, EXIF_DETAILS, 0x8825),
}
EXIF_HEADER = b"Exif\0\0"
XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\0"
PNG_XMP = "XML:com.adobe.xmp"
SEGMENT_LIMIT = 65533

# The next orientation value when the image, as shown, is turned clockwise.
CLOCKWISE = {1: 6, 6: 3, 3: 8, 8: 1, 2: 7, 7: 4, 4: 5, 5: 2}
COUNTERCLOCKWISE = {after: before for before, after in CLOCKWISE.items()}

DAMAGED = "The file is damaged or is not a supported image."
NOT_WRITTEN = "The new image could not be created."

Image.MAX_IMAGE_PIXELS = LIMIT
warnings.simplefilter("error", Image.DecompressionBombWarning)


class ImageError(Exception):
    """A problem to show to the user."""


@contextlib.contextmanager
def explained(otherwise):
    """Turn any failure into an ImageError. Image decoders raise many kinds."""
    try:
        yield
    except ImageError:
        raise
    except (Image.DecompressionBombWarning, Image.DecompressionBombError, MemoryError):
        raise ImageError("The image is too large.") from None
    except Exception as error:
        if isinstance(error, OSError) and error.errno:
            raise ImageError(f"{error.strerror}.") from error
        if not isinstance(error, OSError):
            traceback.print_exc(file=sys.stderr)
        raise ImageError(otherwise) from error


# Reading


@dataclass
class Info:
    path: str
    format: str
    size: tuple  # As shown, so after applying the orientation.
    transparent: bool


def open_image(path):
    """Open an image without reading its pixels."""
    image = Image.open(path, formats=READABLE)
    try:
        check_kind(image, path)
    except BaseException:
        image.close()
        raise
    return image


def check_kind(image, path):
    kind = file_format(image)
    if kind == "TIFF" and not path.lower().endswith((".tif", ".tiff")):
        raise ImageError("Camera RAW files are not supported.")
    # Some phones add a second picture to a JPEG. Every program shows the first.
    if kind != "JPEG" and getattr(image, "n_frames", 1) > 1:
        raise ImageError("It is animated or has several pages, which would be lost.")


def file_format(image):
    return "JPEG" if image.format == "MPO" else image.format


def check_depth(image):
    """Refuse images that Pillow would silently reduce to 8 bits per color."""
    raw = image.tile[0][3] if image.tile else ""
    raw = raw[0] if isinstance(raw, tuple) else raw
    if image.mode[0] in "IF" or (
        file_format(image) in ("PNG", "TIFF") and ";16" in str(raw)
    ):
        raise ImageError("It has more than 8 bits per color, which would be lost.")


def is_transparent(image):
    return image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info


def inspect(path):
    """Return what the dialogs need to know about an image."""
    with explained(DAMAGED), open_image(path) as image:
        check_depth(image)
        size = image.size
        # Asking a PNG for data that it lacks would read all its pixels.
        if image.format != "PNG" or "exif" in image.info:
            if image.getexif().get(ORIENTATION, 1) in (5, 6, 7, 8):
                size = size[::-1]
        return Info(path, file_format(image), size, is_transparent(image))


# Metadata


@dataclass
class Metadata:
    exif: Image.Exif | None = None
    xmp: bytes = b""
    text: dict = field(default_factory=dict)  # PNG only.
    comment: bytes = b""  # JPEG and GIF.
    dpi: tuple | None = None
    # Needed to show the right colors, so these are never removed.
    profile: bytes | None = None
    color_chunks: list = field(default_factory=list)  # PNG only.


def read_metadata(image, remove=False):
    """Return an image's metadata. Its pixels must have been read."""
    metadata = Metadata(profile=image.info.get("icc_profile"))
    metadata.color_chunks = png_color_chunks(image.info)
    if remove:
        return metadata
    metadata.exif = image.getexif()
    for tag in list(metadata.exif):
        if tag not in KEPT_TAGS:
            del metadata.exif[tag]
    metadata.xmp = read_xmp(image)
    metadata.text = {
        key: value
        for key, value in getattr(image, "text", {}).items()
        if key != PNG_XMP and not key.startswith("Raw profile")
    }
    metadata.comment = image.info.get("comment", b"")
    metadata.dpi = image.info.get("dpi")
    return metadata


def read_xmp(image):
    if file_format(image) == "JPEG":
        for name, content in image.applist:
            if name == "APP1" and content.startswith(XMP_HEADER):
                return content[len(XMP_HEADER) :]
    if image.format == "TIFF":
        value = image.tag_v2.get(700, b"")
        return value if isinstance(value, bytes) else bytes(value)
    value = image.info.get("xmp") or image.info.get(PNG_XMP) or b""
    return value.encode("utf-8") if isinstance(value, str) else value


def png_color_chunks(info):
    chunks = []
    if "gamma" in info:
        chunks.append((b"gAMA", struct.pack(">I", round(info["gamma"] * 100000))))
    if "chromaticity" in info:
        values = [round(value * 100000) for value in info["chromaticity"]]
        chunks.append((b"cHRM", struct.pack(">8I", *values)))
    if "srgb" in info:
        chunks.append((b"sRGB", bytes([info["srgb"]])))
    return chunks


def set_xmp(xmp, name, value):
    """Change a number that is already there, as an attribute or an element."""
    pattern = rb"(\b" + name + rb"(?:\s*=\s*[\"']|\s*>)\s*)\d+"
    return re.sub(pattern, rb"\g<1>" + str(value).encode(), xmp)


def describe_result(metadata, size):
    """Make the metadata true for an upright image of this size."""
    width, height = size
    if metadata.exif:
        metadata.exif.pop(ORIENTATION, None)
        details = metadata.exif.get_ifd(EXIF_DETAILS)
        for tag, value in ((0xA002, width), (0xA003, height)):
            if tag in details:
                details[tag] = value
    for name, value in (
        (b"tiff:Orientation", 1),
        (b"tiff:ImageWidth", width),
        (b"tiff:ImageLength", height),
        (b"exif:PixelXDimension", width),
        (b"exif:PixelYDimension", height),
    ):
        metadata.xmp = set_xmp(metadata.xmp, name, value)
    # The rest of a very long description is not copied, so do not refer to it.
    metadata.xmp = re.sub(
        rb"\s*xmpNote:HasExtendedXMP\s*=\s*([\"']).*?\1", b"", metadata.xmp
    )


def exif_bytes(metadata, format):
    if not metadata.exif:
        return b""
    data = metadata.exif.tobytes()
    if format == "JPEG" and len(data) > SEGMENT_LIMIT:
        # The camera maker's private data is the only part that gets this large.
        metadata.exif.get_ifd(EXIF_DETAILS).pop(MAKER_NOTE, None)
        data = metadata.exif.tobytes()
    return data


# Pixels


def to_rgb(image, metadata):
    """Convert to RGB or RGBA, without shifting colors."""
    mode = "RGBA" if is_transparent(image) else "RGB"
    if image.mode == mode:
        return image
    if metadata.profile and image.mode in ("L", "CMYK"):
        profile, metadata.profile = metadata.profile, None  # Not valid for RGB.
        with contextlib.suppress(ImageCms.PyCMSError, OSError):
            return ImageCms.profileToProfile(
                image,
                io.BytesIO(profile),
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
    elif image.mode not in ("P", "PA"):
        metadata.profile = None
    return image.convert(mode)


def flatten(image, background):
    """Put a transparent image on a background color."""
    result = Image.new("RGB", image.size, background)
    result.paste(image, mask=image.getchannel("A"))
    return result


def encode(image, format, metadata, quality, lossless=False):
    """Return the contents of an image file."""
    limit = SIDE_LIMITS.get(format)
    if limit and max(image.size) > limit:
        name = "WebP" if format == "WEBP" else format
        raise ImageError(f"{name} images can be at most {limit} pixels on a side.")
    describe_result(metadata, image.size)
    # Pillow writes some of these by itself, even when they should be removed.
    image = image.copy()
    image.info = {k: v for k, v in image.info.items() if k == "transparency"}

    options = {"icc_profile": metadata.profile, "exif": exif_bytes(metadata, format)}
    if metadata.dpi:
        options["dpi"] = metadata.dpi
    if format == "JPEG":
        options.update(quality=quality, comment=metadata.comment)
    elif format == "WEBP":
        options.update(quality=quality, lossless=lossless, exact=lossless)
        options["xmp"] = metadata.xmp
    elif format == "PNG":
        options["compress_level"] = PNG_EFFORT
        options["pnginfo"] = extra = PngInfo()
        for name, data in metadata.color_chunks:
            extra.add(name, data)
        for key, value in metadata.text.items():
            extra.add_itxt(key, str(value))
        if metadata.xmp:
            extra.add_itxt(PNG_XMP, metadata.xmp.decode("utf-8", "replace"))
    elif format == "TIFF":
        options["compression"] = "tiff_lzw"
        if metadata.xmp:
            options["tiffinfo"] = {700: metadata.xmp}
    elif format == "GIF":
        options = {"comment": metadata.comment} if metadata.comment else {}
    elif format == "BMP":
        options.pop("exif")
    if not options.get("exif"):
        options.pop("exif", None)

    output = io.BytesIO()
    image.save(output, format, **options)
    data = output.getvalue()
    if format == "JPEG" and metadata.xmp:
        payload = XMP_HEADER + metadata.xmp
        if len(payload) <= SEGMENT_LIMIT:
            data = insert_segment(data, payload)
    return data


# Files


def free_path(folder, name):
    """Return a path that is not taken, adding a number if needed."""
    stem, extension = os.path.splitext(name)
    path, number = os.path.join(folder, name), 2
    while os.path.lexists(path):
        path = os.path.join(folder, f"{stem} ({number}){extension}")
        number += 1
    return path


@contextlib.contextmanager
def temporary_file(folder, data):
    """Write data to a hidden file, which is deleted unless it gets renamed."""
    handle, path = tempfile.mkstemp(dir=folder, prefix=".calypso-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        yield path
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)


def save_new(original, name, data, check=None):
    """Save next to the original. Never replaces a file."""
    folder = os.path.dirname(original)
    with temporary_file(folder, data) as temporary:
        if check:
            check(temporary)
        with contextlib.suppress(OSError):  # Some drives have no permissions.
            os.chmod(temporary, os.stat(original).st_mode & 0o666)
        while True:
            path = free_path(folder, name)
            try:
                # Claims the name, in case something else is about to use it.
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                continue
        try:
            os.replace(temporary, path)
        except OSError:
            os.unlink(path)
            raise
    return path


def replace_file(path, data, before, check):
    """Replace a file's contents in one step, keeping its permissions and owner.

    The original is untouched if anything fails before that step.
    """
    with temporary_file(os.path.dirname(path), data) as temporary:
        check(temporary)
        for owner in ((before.st_uid, -1), (-1, before.st_gid)):
            with contextlib.suppress(OSError):
                os.chown(temporary, *owner)
        with contextlib.suppress(OSError):
            shutil.copystat(path, temporary)
        os.utime(temporary)  # So that Nemo updates the thumbnail.
        now = os.stat(path)
        if (now.st_mtime_ns, now.st_size) != (before.st_mtime_ns, before.st_size):
            raise ImageError("Another program changed the file. Try again.")
        os.replace(temporary, path)


# Converting and resizing


def converted_name(path, format):
    return os.path.splitext(os.path.basename(path))[0] + EXTENSIONS[format]


def resized_name(path, size):
    stem, extension = os.path.splitext(os.path.basename(path))
    return f"{stem} ({size[0]} × {size[1]}){extension}"


def rotated_name(path):
    stem, extension = os.path.splitext(os.path.basename(path))
    return f"{stem} (rotated){extension}"


def load_upright(image):
    """Read the pixels. Return the image as it should be shown."""
    check_depth(image)
    image.load()
    return ImageOps.exif_transpose(image)


def convert(path, format, quality, background, remove_metadata=False):
    """Save an image in another format. Returns the new path."""
    with explained(DAMAGED), open_image(path) as source:
        image = load_upright(source)
        metadata = read_metadata(source, remove_metadata)
        if format != "PNG" or image.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
            if not (format == "JPEG" and image.mode == "L" and not is_transparent(image)):
                image = to_rgb(image, metadata)
        if format == "JPEG" and image.mode == "RGBA":
            image = flatten(image, background)
    with explained(NOT_WRITTEN):
        data = encode(image, format, metadata, quality)
        return save_new(path, converted_name(path, format), data)


def resize(path, rule, remove_metadata=False):
    """Save a resized copy. rule turns the old size into the new one."""
    with explained(DAMAGED), open_image(path) as source:
        image = load_upright(source)
        metadata = read_metadata(source, remove_metadata)
        size = rule(image.size)
        if size[0] * size[1] > LIMIT:
            raise ImageError("The new size is too large.")
        if image.mode in ("P", "PA") or "transparency" in image.info:
            image = to_rgb(image, metadata)
        elif image.mode == "1":
            image = image.convert("L")
        format = file_format(source)
        lossless = format == "WEBP" and is_lossless_webp(path)
        image = image.resize(size, Image.Resampling.LANCZOS)
    with explained(NOT_WRITTEN):
        data = encode(image, format, metadata, RESIZE_QUALITY, lossless)
        return save_new(path, resized_name(path, size), data)


def scaled(size, factor):
    return tuple(max(1, round(side * factor)) for side in size)


def fit_within(size, box):
    """Shrink a size to fit a box, keeping its proportions. Never enlarges."""
    return scaled(size, min(1, box[0] / size[0], box[1] / size[1]))


# Rotating


def rotate(path, clockwise, copy=False):
    """Turn an image by a quarter, as shown. Replaces the file unless copy is set.

    JPEG and TIFF files have a setting for this, so their pixels are not touched.
    """
    if not copy:
        path = os.path.realpath(path)
    with explained(DAMAGED), folder_lock(path):
        before = os.stat(path)
        if not copy and not os.access(path, os.W_OK):
            raise ImageError("You do not have permission to change this file.")
        turn = CLOCKWISE if clockwise else COUNTERCLOCKWISE
        with open_image(path) as source:
            format = file_format(source)
            if format in ("JPEG", "TIFF"):
                with open(path, "rb") as file:
                    data = file.read()
                change = turn_jpeg if format == "JPEG" else turn_tiff
                data, orientation = change(data, turn)
                size = source.size

                def check(result):
                    return result.getexif().get(ORIENTATION) == orientation
            else:
                image = load_upright(source).transpose(
                    Image.Transpose.ROTATE_270
                    if clockwise
                    else Image.Transpose.ROTATE_90
                )
                lossless = format != "WEBP" or is_lossless_webp(path)
                metadata = read_metadata(source)
                data = encode(image, format, metadata, ROTATE_QUALITY, lossless)
                size = image.size

                def check(result):
                    result.load()
                    # Transparency can be stored in different ways.
                    return not lossless or (
                        result.convert("RGBA").tobytes()
                        == image.convert("RGBA").tobytes()
                    )

        def check_file(temporary):
            with Image.open(temporary, formats=READABLE) as result:
                if result.size != size or not check(result):
                    raise ImageError(f"{NOT_WRITTEN} The original is unchanged.")

        if copy:
            save_new(path, rotated_name(path), data, check_file)
        else:
            replace_file(path, data, before, check_file)


@contextlib.contextmanager
def folder_lock(path):
    """Make a second click wait for the first, instead of undoing its work."""
    handle = os.open(os.path.dirname(path), os.O_RDONLY)
    try:
        with contextlib.suppress(OSError):  # Some network drives cannot do this.
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def is_lossless_webp(path):
    with open(path, "rb") as file:
        file.seek(12)
        while len(header := file.read(8)) == 8:
            name, size = struct.unpack("<4sI", header)
            if name in (b"VP8 ", b"VP8L"):
                return name == b"VP8L"
            file.seek(size + size % 2, os.SEEK_CUR)
    return False


def jpeg_segments(data):
    """Yield (marker, start, end) for each part before the picture itself."""
    position = 2
    while data[position] == 0xFF:
        marker = data[position + 1]
        if marker == 0xFF:  # Padding.
            position += 1
            continue
        if marker == 0xDA:
            return
        end = position + 2 + struct.unpack_from(">H", data, position + 2)[0]
        yield marker, position, end
        position = end
    raise ImageError(DAMAGED)


def insert_segment(data, payload):
    """Add a metadata part to a JPEG, after the ones that must come first."""
    position = 2
    for marker, start, end in jpeg_segments(data):
        if marker != 0xE0 and data[start + 4 : start + 10] != EXIF_HEADER:
            break
        position = end
    return data[:position] + segment(payload) + data[position:]


def segment(payload):
    if len(payload) > SEGMENT_LIMIT:
        raise ImageError("Its metadata is too large to change.")
    return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload


def turn_jpeg(data, turn):
    """Return the JPEG with its orientation changed, and the new orientation."""
    parts = list(jpeg_segments(data))
    exif = next(
        (p for p in parts if p[0] == 0xE1 and data[p[1] + 4 : p[1] + 10] == EXIF_HEADER),
        None,
    )
    if exif:
        _marker, start, end = exif
        tiff, orientation = turn_tiff(data[start + 10 : end], turn)
        data = data[:start] + segment(EXIF_HEADER + tiff) + data[end:]
    else:
        orientation = turn[1]
        empty = b"MM\0*\0\0\0\x08\0\0\0\0\0\0"
        data = insert_segment(data, EXIF_HEADER + turn_tiff(empty, turn)[0])
    # Some programs read the copy of this setting in the XMP part.
    for marker, start, end in jpeg_segments(data):
        if marker == 0xE1 and data[start + 4 :].startswith(XMP_HEADER):
            xmp = set_xmp(data[start + 4 : end], b"tiff:Orientation", orientation)
            return data[:start] + segment(xmp) + data[end:], orientation
    return data, orientation


def turn_tiff(data, turn):
    """Change the orientation in TIFF data, which EXIF data also is."""
    order = {b"II": "<", b"MM": ">"}.get(data[:2])
    if order is None or struct.unpack_from(order + "H", data, 2)[0] != 42:
        raise ImageError("Its orientation cannot be changed.")
    (table,) = struct.unpack_from(order + "I", data, 4)
    (count,) = struct.unpack_from(order + "H", data, table)
    entries = [table + 2 + 12 * index for index in range(count)]
    tags = [struct.unpack_from(order + "HHI", data, entry)[0] for entry in entries]
    data = bytearray(data)
    if ORIENTATION in tags:
        entry = entries[tags.index(ORIENTATION)]
        (kind,) = struct.unpack_from(order + "H", data, entry + 2)
        form = order + {3: "H", 4: "I"}[kind]
        (before,) = struct.unpack_from(form, data, entry + 8)
        orientation = turn.get(before, turn[1])
        struct.pack_into(form, data, entry + 8, orientation)
        return bytes(data), orientation
    # There is no room for another entry, so add a longer table at the end. The
    # rest stays in place, because everything is found by its position.
    orientation = turn[1]
    rows = [bytes(data[entry : entry + 12]) for entry in entries]
    rows.append(struct.pack(order + "HHIHH", ORIENTATION, 3, 1, orientation, 0))
    rows.sort(key=lambda row: struct.unpack_from(order + "H", row)[0])
    following = bytes(data[table + 2 + 12 * count :][:4]).ljust(4, b"\0")
    data += b"\0" * (len(data) % 2)
    struct.pack_into(order + "I", data, 4, len(data))
    data += struct.pack(order + "H", len(rows)) + b"".join(rows) + following
    return bytes(data), orientation
