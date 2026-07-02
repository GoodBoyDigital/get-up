"""Generate `icon.icns` for the Get Up app.

Renders a rounded blue square with the 🏃 emoji at multiple sizes using PyObjC,
then assembles them into an .icns bundle via the built-in `iconutil` tool.
No extra dependencies required.
"""

import os
import shutil
import subprocess

from AppKit import (
    NSAttributedString,
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSImage,
    NSMakeRect,
    NSMakeSize,
)

EMOJI = "🏃"
BG_COLOR = (0.10, 0.55, 0.95, 1.0)  # bright blue
ICONSET_DIR = "icon.iconset"
OUTPUT = "icon.icns"
PNG_TYPE = 4  # NSBitmapImageFileTypePNG

# Standard naming convention iconutil expects.
PAIRS = [
    (16, "icon_16x16.png"),
    (32, "icon_16x16@2x.png"),
    (32, "icon_32x32.png"),
    (64, "icon_32x32@2x.png"),
    (128, "icon_128x128.png"),
    (256, "icon_128x128@2x.png"),
    (256, "icon_256x256.png"),
    (512, "icon_256x256@2x.png"),
    (512, "icon_512x512.png"),
    (1024, "icon_512x512@2x.png"),
]


def render_png(size: int, path: str) -> None:
    img = NSImage.alloc().initWithSize_(NSMakeSize(size, size))
    img.lockFocus()

    # Rounded square background.
    NSColor.colorWithRed_green_blue_alpha_(*BG_COLOR).setFill()
    radius = size * 0.22
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        NSMakeRect(0, 0, size, size), radius, radius
    ).fill()

    # Centered emoji.
    font = (
        NSFont.fontWithName_size_("Apple Color Emoji", size * 0.62)
        or NSFont.systemFontOfSize_(size * 0.62)
    )
    attrs = {NSFontAttributeName: font}
    string = NSAttributedString.alloc().initWithString_attributes_(EMOJI, attrs)
    text_size = string.size()
    x = (size - text_size.width) / 2
    y = (size - text_size.height) / 2
    string.drawAtPoint_((x, y))

    img.unlockFocus()

    tiff = img.TIFFRepresentation()
    rep = NSBitmapImageRep.imageRepWithData_(tiff)
    png_data = rep.representationUsingType_properties_(PNG_TYPE, {})
    png_data.writeToFile_atomically_(path, True)


def main() -> None:
    if os.path.exists(ICONSET_DIR):
        shutil.rmtree(ICONSET_DIR)
    os.makedirs(ICONSET_DIR)

    for size, name in PAIRS:
        render_png(size, os.path.join(ICONSET_DIR, name))

    subprocess.run(
        ["iconutil", "-c", "icns", ICONSET_DIR, "-o", OUTPUT],
        check=True,
    )
    shutil.rmtree(ICONSET_DIR)
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    main()
