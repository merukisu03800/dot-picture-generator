from PIL import Image

CANVAS_SIZE = 64
DEFAULT_COLORS = 32
DEFAULT_WHITE_THRESHOLD = 230


def generate_pixel_data(image_path, size=CANVAS_SIZE, colors=DEFAULT_COLORS, white_threshold=DEFAULT_WHITE_THRESHOLD):
    """Resize an image to size x size and map each opaque, non-white pixel's
    (x, y) coordinate to its HEX color code (#RRGGBB).

    - Pixels with alpha == 0 are skipped.
    - colors: if set, the color palette is quantized to at most this many
      colors, so more pixels share the exact same color (fewer color
      switches when drawing). Pass None to keep the original colors.
    - white_threshold: pixels whose R, G and B are all >= this value are
      treated as white and skipped. Pass None to disable this.
    """
    image = Image.open(image_path).convert("RGBA")
    image = image.resize((size, size), Image.LANCZOS)

    if colors:
        alpha = image.getchannel("A")
        quantized_rgb = image.convert("RGB").quantize(colors=colors).convert("RGB")
        image = Image.merge("RGBA", (*quantized_rgb.split(), alpha))

    pixel_data = {}
    for y in range(size):
        for x in range(size):
            r, g, b, a = image.getpixel((x, y))
            if a == 0:
                continue
            if white_threshold is not None and r >= white_threshold and g >= white_threshold and b >= white_threshold:
                continue
            pixel_data[(x, y)] = f"#{r:02X}{g:02X}{b:02X}"

    return pixel_data


if __name__ == "__main__":
    data = generate_pixel_data("./sample.jpg")
    print(f"{len(data)} pixels generated")
    for coord, hex_color in list(data.items())[:10]:
        print(coord, hex_color)
