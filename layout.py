import json

from image_processor import CANVAS_SIZE


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_cell_positions(config, size=CANVAS_SIZE):
    top_left = config["canvas_top_left"]
    bottom_right = config["canvas_bottom_right"]
    step_x = (bottom_right["x"] - top_left["x"]) / (size - 1)
    step_y = (bottom_right["y"] - top_left["y"]) / (size - 1)

    positions = {}
    for y in range(size):
        for x in range(size):
            screen_x = round(top_left["x"] + x * step_x)
            screen_y = round(top_left["y"] + y * step_y)
            positions[(x, y)] = (screen_x, screen_y)
    return positions


def group_by_color(pixel_data):
    groups = {}
    for coord, hex_color in pixel_data.items():
        groups.setdefault(hex_color, []).append(coord)
    return groups
