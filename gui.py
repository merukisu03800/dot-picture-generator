import json
import logging
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from pynput import mouse

import draw
import visualize
from image_processor import DEFAULT_COLORS

# --noconsole でビルドしたexeではsys.stdout/stderrがNoneになり、
# print()やlogging.StreamHandlerがそのままだと例外で落ちるため、
# ここで無害な書き込み先に差し替えておく。
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")


def get_base_dir():
    """exe化した場合はexe本体のあるフォルダ、スクリプト実行時はこのファイルの
    あるフォルダを基準ディレクトリとする(PyInstallerのonefileは一時展開先が
    実行のたびに変わるため、config.json等はそこに保存してはいけない)。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
TRAJECTORY_PATH = os.path.join(BASE_DIR, "trajectory.png")

draw.LOG_PATH = os.path.join(BASE_DIR, "draw.log")

CALIBRATION_POINTS = [
    ("hex_input", "HEXコード入力欄"),
    ("pencil_tool", "鉛筆(描画)ツールのアイコン"),
    ("canvas_top_left", "キャンバス左上のマス (0, 0)"),
    ("canvas_bottom_right", "キャンバス右下のマス (63, 63)"),
]


class TextHandler(logging.Handler):
    """logging のメッセージをTkinterのText欄に流し込むハンドラ。
    別スレッドから呼ばれるためwidget.after()でメインスレッドに委譲する。"""

    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        message = self.format(record)
        self.text_widget.after(0, self._append, message)

    def _append(self, message):
        self.text_widget.configure(state="normal")
        self.text_widget.insert("end", message + "\n")
        self.text_widget.see("end")
        self.text_widget.configure(state="disabled")


class App:
    def __init__(self, root):
        self.root = root
        root.title("ドット絵自動描画ツール")

        self.image_path = None
        self.calibration = {}
        self.capturing = False
        self.abort_event = None
        self.worker_thread = None

        self._build_widgets()
        self._load_config()
        self._attach_log_handler()

    def _build_widgets(self):
        padding = {"padx": 8, "pady": 4}

        image_frame = ttk.LabelFrame(self.root, text="1. 画像")
        image_frame.pack(fill="x", **padding)
        self.image_label = ttk.Label(image_frame, text="未選択")
        self.image_label.pack(side="left", padx=8, pady=8)
        ttk.Button(image_frame, text="画像を選択", command=self.select_image).pack(side="right", padx=8, pady=8)

        color_frame = ttk.LabelFrame(self.root, text="2. 色数")
        color_frame.pack(fill="x", **padding)
        self.colors_var = tk.IntVar(value=DEFAULT_COLORS)
        ttk.Label(color_frame, text="量子化後の色数:").pack(side="left", padx=8, pady=8)
        colors_spin = ttk.Spinbox(
            color_frame, from_=1, to=256, textvariable=self.colors_var, width=6,
            command=self._save_config,
        )
        colors_spin.pack(side="left", pady=8)
        colors_spin.bind("<FocusOut>", lambda e: self._save_config())

        calib_frame = ttk.LabelFrame(self.root, text="3. ゲーム画面のキャリブレーション")
        calib_frame.pack(fill="x", **padding)

        self.calib_buttons = {}
        self.calib_status_labels = {}
        for key, label in CALIBRATION_POINTS:
            row = ttk.Frame(calib_frame)
            row.pack(fill="x", padx=8, pady=2)
            ttk.Label(row, text=label, width=24).pack(side="left")
            status_label = ttk.Label(row, text="未設定", foreground="gray")
            status_label.pack(side="left", padx=8)
            button = ttk.Button(row, text="設定", command=lambda k=key, l=label: self.start_capture(k, l))
            button.pack(side="right")
            self.calib_buttons[key] = button
            self.calib_status_labels[key] = status_label

        action_frame = ttk.Frame(self.root)
        action_frame.pack(fill="x", **padding)
        self.visualize_button = ttk.Button(action_frame, text="軌跡を確認", command=self.on_visualize)
        self.visualize_button.pack(side="left", padx=4)
        self.start_button = ttk.Button(action_frame, text="描画開始", command=self.on_start)
        self.start_button.pack(side="left", padx=4)
        self.abort_button = ttk.Button(action_frame, text="中止", command=self.on_abort, state="disabled")
        self.abort_button.pack(side="left", padx=4)

        log_frame = ttk.LabelFrame(self.root, text="ログ")
        log_frame.pack(fill="both", expand=True, **padding)
        self.log_text = scrolledtext.ScrolledText(log_frame, height=12, state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=4, pady=4)

    def _attach_log_handler(self):
        handler = TextHandler(self.log_text)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(message)s"))
        draw.logger.addHandler(handler)

    # --- 設定の読み書き ---

    def _load_config(self):
        if not os.path.exists(CONFIG_PATH):
            return
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                config = json.load(f)
        except (OSError, json.JSONDecodeError):
            return

        for key, _label in CALIBRATION_POINTS:
            if key in config:
                self.calibration[key] = config[key]
                self._update_calib_label(key)

        if "colors" in config:
            self.colors_var.set(config["colors"])

    def _save_config(self):
        config = dict(self.calibration)
        config["colors"] = self.colors_var.get()
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

    def _update_calib_label(self, key):
        point = self.calibration[key]
        self.calib_status_labels[key].config(text=f"({point['x']}, {point['y']})", foreground="black")

    # --- 画像選択 ---

    def select_image(self):
        path = filedialog.askopenfilename(
            title="画像を選択",
            filetypes=[("画像ファイル", "*.png *.jpg *.jpeg *.bmp *.gif"), ("すべてのファイル", "*.*")],
        )
        if path:
            self.image_path = path
            self.image_label.config(text=os.path.basename(path))

    # --- キャリブレーション ---

    def start_capture(self, key, label):
        if self.capturing:
            return
        self.capturing = True
        for button in self.calib_buttons.values():
            button.config(state="disabled")
        self.calib_status_labels[key].config(text="クリック待ち...", foreground="blue")

        def worker():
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
            self.root.after(0, self._on_captured, key, result)

        threading.Thread(target=worker, daemon=True).start()

    def _on_captured(self, key, result):
        self.calibration[key] = {"x": result["x"], "y": result["y"]}
        self._update_calib_label(key)
        self._save_config()
        self.capturing = False
        for button in self.calib_buttons.values():
            button.config(state="normal")

    def _calibration_complete(self):
        return all(key in self.calibration for key, _label in CALIBRATION_POINTS)

    # --- 軌跡確認・描画 ---

    def _validate_ready(self):
        if not self.image_path:
            messagebox.showerror("エラー", "画像を選択してください。")
            return False
        if not self._calibration_complete():
            messagebox.showerror("エラー", "キャリブレーションが完了していない項目があります。")
            return False
        self._save_config()
        return True

    def on_visualize(self):
        if not self._validate_ready():
            return

        def worker():
            try:
                message = visualize.render_trajectory(self.image_path, CONFIG_PATH, TRAJECTORY_PATH)
            except ValueError as e:
                self.root.after(0, lambda: messagebox.showerror("エラー", str(e)))
                return
            self.root.after(0, self._on_visualize_done, message)

        threading.Thread(target=worker, daemon=True).start()

    def _on_visualize_done(self, message):
        messagebox.showinfo("完了", message)
        if hasattr(os, "startfile"):
            try:
                os.startfile(TRAJECTORY_PATH)
            except OSError:
                pass

    def on_start(self):
        if not self._validate_ready():
            return
        if self.worker_thread and self.worker_thread.is_alive():
            return

        self.abort_event = threading.Event()
        self.start_button.config(state="disabled")
        self.visualize_button.config(state="disabled")
        self.abort_button.config(state="normal")

        def worker():
            try:
                draw.draw(self.image_path, CONFIG_PATH, abort_event=self.abort_event)
            except Exception as e:
                draw.logger.error("エラーが発生しました: %s", e)

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()
        self.root.after(200, self._poll_worker)

    def on_abort(self):
        if self.abort_event:
            self.abort_event.set()

    def _poll_worker(self):
        if self.worker_thread and self.worker_thread.is_alive():
            self.root.after(200, self._poll_worker)
            return
        self.start_button.config(state="normal")
        self.visualize_button.config(state="normal")
        self.abort_button.config(state="disabled")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
