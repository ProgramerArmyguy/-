import tkinter as tk
import threading
import time
import mss
import numpy as np
import easyocr
import sys
import os
import cv2
from PIL import Image
import translators as ts
from queue import Queue

class ScreenOCRTranslatorApp:
    def __init__(self, master):
        self.master = master
        master.title("螢幕 OCR 翻譯器 v14 - 極速對話流")
        
        # 初始位置與大小
        self.width, self.height = 600, 120
        master.geometry(f"{self.width}x{self.height}+300+750")
        master.attributes("-topmost", True)
        master.overrideredirect(True)
        
        # 透明設定
        self.transparent_color = "#abcdef"
        master.attributes("-transparentcolor", self.transparent_color)
        
        self.is_running = False
        self.stop_event = threading.Event()
        self.reader = None
        self.last_text = ""
        self.task_queue = Queue(maxsize=1) # 任務佇列，確保不積壓

        # 介面佈局
        self.main_container = tk.Frame(master, bg=self.transparent_color)
        self.main_container.pack(fill="both", expand=True)

        self.border_frame = tk.Frame(self.main_container, bg="red")
        self.border_frame.place(relx=0, rely=0, relwidth=1, relheight=0.5)
        
        self.hollow_area = tk.Frame(self.border_frame, bg=self.transparent_color)
        self.hollow_area.place(relx=0.01, rely=0.1, relwidth=0.98, relheight=0.8)

        self.sub_frame = tk.Frame(self.main_container, bg="black")
        self.sub_frame.place(relx=0, rely=0.5, relwidth=1, relheight=0.5)
        
        self.translation_label = tk.Label(self.sub_frame, text="【極速模式】請對準字幕後點擊開始",
                                          font=("Microsoft JhengHei", 14, "bold"), bg="black", fg="#00FF00")
        self.translation_label.pack(expand=True, fill="both")

        # 右上角控制
        self.btn_frame = tk.Frame(self.main_container, bg="#333")
        self.btn_frame.place(relx=0.9, rely=0)
        self.start_btn = tk.Button(self.btn_frame, text="開始", command=self.on_click_start, bg="green", fg="white", font=("Arial", 8))
        self.start_btn.pack(side=tk.LEFT)
        self.exit_btn = tk.Button(self.btn_frame, text="X", command=self.safe_exit, bg="red", fg="white", font=("Arial", 8))
        self.exit_btn.pack(side=tk.LEFT)

        self.setup_controls()

    def setup_controls(self):
        self.border_frame.bind("<Button-1>", self.start_move)
        self.border_frame.bind("<B1-Motion>", self.do_move)
        self.resizer = tk.Label(self.main_container, text="◢", bg="red", fg="white", cursor="size_nw_se")
        self.resizer.place(relx=1.0, rely=0.5, anchor="se")
        self.resizer.bind("<Button-1>", self.start_resize)
        self.resizer.bind("<B1-Motion>", self.do_resize)

    def start_move(self, event):
        self.move_x, self.move_y = event.x, event.y

    def do_move(self, event):
        x = self.master.winfo_x() + (event.x - self.move_x)
        y = self.master.winfo_y() + (event.y - self.move_y)
        self.master.geometry(f"+{x}+{y}")

    def start_resize(self, event):
        self.start_w, self.start_h = self.master.winfo_width(), self.master.winfo_height()
        self.mouse_x, self.mouse_y = event.x_root, event.y_root

    def do_resize(self, event):
        dw, dh = event.x_root - self.mouse_x, event.y_root - self.mouse_y
        self.master.geometry(f"{max(200, self.start_w + dw)}x{max(80, self.start_h + dh)}")

    def on_click_start(self):
        self.is_running = True
        self.start_btn.config(state=tk.DISABLED, text="ON")
        if self.reader is None:
            self.translation_label.config(text="啟動中...")
            threading.Thread(target=self._init_engine, daemon=True).start()
        else:
            self._start_threads()

    def _init_engine(self):
        self.reader = easyocr.Reader(['ja'], gpu=False)
        self.master.after(0, self._start_threads)

    def _start_threads(self):
        self.translation_label.config(text="")
        # 啟動辨識執行緒
        threading.Thread(target=self._ocr_worker, daemon=True).start()
        # 啟動翻譯執行緒
        threading.Thread(target=self._translation_worker, daemon=True).start()

    def _ocr_worker(self):
        """專門負責截圖與辨識的執行緒"""
        with mss.mss() as sct:
            while not self.stop_event.is_set() and self.is_running:
                try:
                    mon = {"top": self.master.winfo_y(), "left": self.master.winfo_x(), 
                           "width": self.master.winfo_width(), "height": int(self.master.winfo_height() * 0.5)}
                    img_sct = sct.grab(mon)
                    img_np = np.array(Image.frombytes("RGB", img_sct.size, img_sct.rgb))
                    
                    # 極速辨識：不進行複雜預處理，直接縮放
                    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                    resized = cv2.resize(gray, None, fx=1.5, fy=1.5)
                    
                    results = self.reader.readtext(resized, detail=0)
                    text = "".join(results).strip()

                    if text and text != self.last_text:
                        self.last_text = text
                        if not self.task_queue.full():
                            self.task_queue.put(text)
                    elif not text:
                        self.master.after(0, self.translation_label.config, {"text": ""})
                        self.last_text = ""
                    
                    time.sleep(0.5) # 掃描間隔，對話不需要太快但要穩
                except:
                    time.sleep(1)

    def _translation_worker(self):
        """專門負責翻譯的執行緒，不影響掃描速度"""
        while not self.stop_event.is_set() and self.is_running:
            try:
                text = self.task_queue.get(timeout=1)
                # 使用 google 翻譯
                translated = ts.translate_text(text, from_language='ja', to_language='zh-TW', translator='google')
                self.master.after(0, self.translation_label.config, {"text": translated})
            except:
                continue

    def safe_exit(self):
        self.is_running = False
        self.stop_event.set()
        self.master.destroy()
        os._exit(0)

if __name__ == "__main__":
    root = tk.Tk()
    app = ScreenOCRTranslatorApp(root)
    root.mainloop()