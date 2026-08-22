import argparse

from PIL import Image, ImageDraw

from image_processor import DEFAULT_COLORS, generate_pixel_data
from layout import build_cell_positions, group_by_color, load_config

CONFIG_PATH = "config.json"
OUTPUT_PATH = "trajectory.png"
MARGIN = 20
POINT_RADIUS = 3
MARKER_RADIUS = 8


def build_click_order(image_path, config_path):
    config = load_config(config_path)
    colors = config.get("colors", DEFAULT_COLORS)
    pixel_data = generate_pixel_data(image_path, colors=colors)
    positions = build_cell_positions(config)
    groups = group_by_color(pixel_data)

    click_order = []
    for hex_color, coords in groups.items():
        for coord in coords:
            click_order.append((positions[coord], hex_color))
    return click_order


def render_trajectory(image_path, config_path=CONFIG_PATH, output_path=OUTPUT_PATH):
    """軌跡画像を書き出し、結果メッセージを返す。描画対象がない場合は
    ValueErrorを送出する(呼び出し側でCLI表示・GUIダイアログなどに使う)。
    """
    click_order = build_click_order(image_path, config_path)
    if not click_order:
        raise ValueError("描画対象のピクセルがありません。")

    xs = [point[0] for point, _ in click_order]
    ys = [point[1] for point, _ in click_order]
    min_x, max_x = min(xs) - MARGIN, max(xs) + MARGIN
    min_y, max_y = min(ys) - MARGIN, max(ys) + MARGIN

    canvas = Image.new("RGB", (max_x - min_x, max_y - min_y), "white")
    draw = ImageDraw.Draw(canvas)

    def to_local(point):
        return (point[0] - min_x, point[1] - min_y)

    # クリック順の軌跡
    for i in range(1, len(click_order)):
        p1 = to_local(click_order[i - 1][0])
        p2 = to_local(click_order[i][0])
        draw.line([p1, p2], fill=(200, 200, 200), width=1)

    # 各クリック位置(実際に塗る色で描画)
    for point, hex_color in click_order:
        x, y = to_local(point)
        draw.ellipse(
            [x - POINT_RADIUS, y - POINT_RADIUS, x + POINT_RADIUS, y + POINT_RADIUS],
            fill=hex_color,
            outline="black",
        )

    # 開始点(青)・終了点(赤)を強調
    start_x, start_y = to_local(click_order[0][0])
    draw.ellipse(
        [start_x - MARKER_RADIUS, start_y - MARKER_RADIUS, start_x + MARKER_RADIUS, start_y + MARKER_RADIUS],
        outline="blue", width=2,
    )
    end_x, end_y = to_local(click_order[-1][0])
    draw.ellipse(
        [end_x - MARKER_RADIUS, end_y - MARKER_RADIUS, end_x + MARKER_RADIUS, end_y + MARKER_RADIUS],
        outline="red", width=2,
    )

    canvas.save(output_path)
    return f"{len(click_order)} 件のクリック位置を {output_path} に書き出しました。(青=開始点, 赤=終了点)"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image_path")
    parser.add_argument("--config", default=CONFIG_PATH)
    parser.add_argument("--output", default=OUTPUT_PATH)
    args = parser.parse_args()
    print(render_trajectory(args.image_path, args.config, args.output))
