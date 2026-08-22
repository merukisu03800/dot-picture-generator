import argparse
import logging
import sys
import threading
import time

import pyautogui
import pyperclip
from pynput import mouse

from image_processor import DEFAULT_COLORS, generate_pixel_data
from layout import build_cell_positions, group_by_color, load_config

CONFIG_PATH = "config.json"
CLICK_INTERVAL = 0.02  # マスを塗るクリックの間隔(速度優先)
COLOR_CHANGE_INTERVAL = 0.1  # HEX入力〜Enterまでの各操作の間隔(確実性優先)
PENCIL_MOVE_DURATION = 0.2  # 鉛筆ツールへのマウス移動にかける時間
PENCIL_HOLD_INTERVAL = 0.15  # 鉛筆ツールを押してから離すまでの間隔
LOG_PATH = "draw.log"

# 個別の待機はCLICK_INTERVAL/COLOR_CHANGE_INTERVALで制御するため、
# pyautogui自体の自動待機は無効化する。
pyautogui.PAUSE = 0

logger = logging.getLogger("draw")
_logging_configured = False


def setup_logging():
    """コンソール・ファイルへのログ出力を1度だけ設定する。GUIから複数回
    draw()を呼んでもハンドラが重複登録されないようにする。"""
    global _logging_configured
    if _logging_configured:
        return
    _logging_configured = True

    logger.setLevel(logging.DEBUG)

    if sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(console_handler)

    file_handler = logging.FileHandler(LOG_PATH, mode="w", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(file_handler)


def set_color(config, hex_color):
    hex_input = config["hex_input"]
    pencil_tool = config["pencil_tool"]
    hex_digits = hex_color.lstrip("#")

    logger.info("色を変更: %s", hex_color)
    logger.debug(
        "HEX入力欄クリック: screen=(%s, %s) 入力値=%s",
        hex_input["x"], hex_input["y"], hex_digits,
    )
    pyautogui.click(hex_input["x"], hex_input["y"])
    time.sleep(COLOR_CHANGE_INTERVAL)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(COLOR_CHANGE_INTERVAL)
    # 1文字ずつ送るtypewriteはゲーム側の入力処理が追いつかず文字を
    # 取りこぼすことがあるため、クリップボード経由で一括貼り付けする。
    pyperclip.copy(hex_digits)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(COLOR_CHANGE_INTERVAL)
    pyautogui.press("enter")
    time.sleep(COLOR_CHANGE_INTERVAL)

    click_pencil_tool(pencil_tool)


def click_pencil_tool(pencil_tool):
    """鉛筆ツールのクリックだけは、移動→押下→離すを個別のステップに分けて
    確実に反映させる。"""
    logger.debug("鉛筆ツールクリック: screen=(%s, %s)", pencil_tool["x"], pencil_tool["y"])
    pyautogui.moveTo(pencil_tool["x"], pencil_tool["y"], duration=PENCIL_MOVE_DURATION)
    time.sleep(COLOR_CHANGE_INTERVAL)
    pyautogui.mouseDown()
    time.sleep(PENCIL_HOLD_INTERVAL)
    pyautogui.mouseUp()
    time.sleep(COLOR_CHANGE_INTERVAL)


def start_abort_listener(abort_event=None):
    """右クリックを検知したら abort_event をセットするリスナーを起動する。
    描画処理は左クリックしか行わないため、右クリックはユーザーからの
    中止指示として区別できる。abort_eventを渡すと、GUIの中止ボタンなど
    他の経路からも同じイベントをセットできる。
    """
    if abort_event is None:
        abort_event = threading.Event()

    def on_click(x, y, button, pressed):
        if pressed and button == mouse.Button.right:
            abort_event.set()
            return False

    listener = mouse.Listener(on_click=on_click)
    listener.start()
    return abort_event, listener


def draw(image_path, config_path=CONFIG_PATH, abort_event=None):
    setup_logging()

    config = load_config(config_path)
    logger.debug("設定読み込み: %s", config)

    colors = config.get("colors", DEFAULT_COLORS)
    pixel_data = generate_pixel_data(image_path, colors=colors)
    positions = build_cell_positions(config)
    groups = group_by_color(pixel_data)

    abort_event, listener = start_abort_listener(abort_event)
    logger.info("%d 色, %d ピクセルを描画します。右クリックで中止できます。", len(groups), len(pixel_data))

    try:
        for hex_color, coords in groups.items():
            if abort_event.is_set():
                break
            set_color(config, hex_color)
            for coord in coords:
                if abort_event.is_set():
                    break
                screen_x, screen_y = positions[coord]
                logger.debug(
                    "クリック: canvas=(%d, %d) screen=(%d, %d) color=%s",
                    coord[0], coord[1], screen_x, screen_y, hex_color,
                )
                pyautogui.click(screen_x, screen_y)
                time.sleep(CLICK_INTERVAL)
    finally:
        listener.stop()

    logger.info("右クリックにより中止しました。" if abort_event.is_set() else "描画が完了しました。")
    logger.info("詳細なログは %s を参照してください。", LOG_PATH)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image_path")
    parser.add_argument("--config", default=CONFIG_PATH)
    args = parser.parse_args()
    draw(args.image_path, args.config)
