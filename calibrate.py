import json
import threading

from pynput import mouse

CONFIG_PATH = "config.json"

CALIBRATION_POINTS = [
    ("hex_input", "HEXコード入力欄"),
    ("pencil_tool", "鉛筆(描画)ツールのアイコン"),
    ("canvas_top_left", "キャンバス左上のマス (0, 0) の中心"),
    ("canvas_bottom_right", "キャンバス右下のマス (63, 63) の中心"),
]


def capture_point(label):
    print(f"\n[{label}] を左クリックしてください。")
    result = {}
    captured = threading.Event()

    def on_click(x, y, button, pressed):
        if pressed and button == mouse.Button.left:
            result["x"], result["y"] = x, y
            captured.set()
            return False

    listener = mouse.Listener(on_click=on_click)
    listener.start()
    captured.wait()
    listener.join()

    print(f"  -> 取得: ({result['x']}, {result['y']})")
    return result["x"], result["y"]


def main():
    config = {}
    for key, label in CALIBRATION_POINTS:
        x, y = capture_point(label)
        config[key] = {"x": x, "y": y}

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    print(f"\n{CONFIG_PATH} に保存しました。")


if __name__ == "__main__":
    main()
