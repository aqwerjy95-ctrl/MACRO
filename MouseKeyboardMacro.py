import json
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from pynput import mouse, keyboard
from pynput.mouse import Button
from pynput.keyboard import Key, KeyCode

HOTKEYS = {"f8", "f9", "f10"}

def key_to_data(key):
    if isinstance(key, KeyCode):
        return {"kind": "char", "value": key.char} if key.char else None
    return {"kind": "special", "value": str(key).replace("Key.", "")}

def data_to_key(data):
    if data["kind"] == "char":
        return KeyCode.from_char(data["value"])
    return getattr(Key, data["value"])

class MacroApp:
    def __init__(self, root):
        self.root = root
        self.root.title("마우스·키보드 매크로 녹화기")
        self.root.geometry("560x500")
        self.root.minsize(500, 440)
        self.events = []
        self.recording = False
        self.playing = False
        self.stop_event = threading.Event()
        self.start_time = 0.0
        self.last_move_time = 0.0
        self.held_keys = set()
        self.mouse_listener = None
        self.keyboard_listener = None
        self.status = tk.StringVar(value="대기 중")
        self.count = tk.StringVar(value="녹화된 동작: 0개")
        self.repeat = tk.StringVar(value="1")
        self.speed = tk.StringVar(value="1.0")
        self._build_ui()
        self._start_listeners()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _build_ui(self):
        tk.Label(self.root, text="마우스·키보드 매크로 녹화기",
                 font=("맑은 고딕", 16, "bold")).pack(pady=(14, 4))
        tk.Label(self.root, text="마우스 이동·클릭·스크롤과 키보드 입력을 녹화하고 재생합니다.",
                 font=("맑은 고딕", 9)).pack(pady=(0, 10))
        status_box = tk.Frame(self.root, bd=1, relief="groove")
        status_box.pack(fill="x", padx=14, pady=6)
        tk.Label(status_box, text="상태:", font=("맑은 고딕", 10, "bold")).pack(side="left", padx=10, pady=9)
        tk.Label(status_box, textvariable=self.status, fg="#176b36",
                 font=("맑은 고딕", 10, "bold")).pack(side="left")
        tk.Label(status_box, textvariable=self.count).pack(side="right", padx=10)
        buttons = tk.Frame(self.root)
        buttons.pack(pady=12)
        self.record_btn = tk.Button(buttons, text="● 녹화 시작 (F8)", width=18,
                                    height=2, command=self.toggle_record)
        self.record_btn.grid(row=0, column=0, padx=5, pady=5)
        tk.Button(buttons, text="▶ 재생 (F9)", width=18, height=2,
                  command=self.play).grid(row=0, column=1, padx=5, pady=5)
        tk.Button(buttons, text="■ 정지 (F10)", width=18, height=2,
                  command=self.stop).grid(row=1, column=0, padx=5, pady=5)
        tk.Button(buttons, text="초기화", width=18, height=2,
                  command=self.clear).grid(row=1, column=1, padx=5, pady=5)
        settings = tk.LabelFrame(self.root, text="재생 설정", padx=10, pady=8)
        settings.pack(fill="x", padx=14, pady=6)
        tk.Label(settings, text="반복 횟수 (0 = 무한):").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        tk.Entry(settings, textvariable=self.repeat, width=8).grid(row=0, column=1, sticky="w")
        tk.Label(settings, text="재생 속도 배수:").grid(row=0, column=2, sticky="w", padx=(18, 4))
        tk.Entry(settings, textvariable=self.speed, width=8).grid(row=0, column=3, sticky="w")
        files = tk.Frame(self.root)
        files.pack(pady=10)
        tk.Button(files, text="매크로 저장", width=18, command=self.save).grid(row=0, column=0, padx=5)
        tk.Button(files, text="매크로 불러오기", width=18, command=self.load).grid(row=0, column=1, padx=5)
        help_text = (
            "사용 방법\n"
            "1) 녹화 시작 버튼 또는 F8로 녹화합니다.\n"
            "2) 원하는 마우스·키보드 동작을 수행합니다.\n"
            "3) F8로 녹화를 종료한 뒤 재생 버튼 또는 F9를 누릅니다.\n"
            "4) F10 또는 정지 버튼으로 재생을 중단합니다.\n\n"
            "※ F8/F9/F10은 매크로에 기록되지 않습니다.\n"
            "※ 일부 게임/관리자 권한 앱은 관리자 권한 실행이 필요할 수 있습니다."
        )
        tk.Label(self.root, text=help_text, justify="left", anchor="w",
                 font=("맑은 고딕", 9), fg="#444").pack(fill="x", padx=18, pady=6)

    def _start_listeners(self):
        self.mouse_listener = mouse.Listener(
            on_move=self.on_move, on_click=self.on_click, on_scroll=self.on_scroll)
        self.keyboard_listener = keyboard.Listener(
            on_press=self.on_key_press, on_release=self.on_key_release)
        self.mouse_listener.start()
        self.keyboard_listener.start()

    def add_event(self, event):
        if self.recording:
            event["t"] = max(0.0, time.perf_counter() - self.start_time)
            self.events.append(event)
            self.root.after(0, self.update_count)

    def on_move(self, x, y):
        now = time.perf_counter()
        if now - self.last_move_time >= 0.03:
            self.last_move_time = now
            self.add_event({"type": "move", "x": x, "y": y})

    def on_click(self, x, y, button, pressed):
        self.add_event({"type": "click", "x": x, "y": y,
                        "button": button.name, "pressed": pressed})

    def on_scroll(self, x, y, dx, dy):
        self.add_event({"type": "scroll", "x": x, "y": y, "dx": dx, "dy": dy})

    def on_key_press(self, key):
        if isinstance(key, Key) and key.name in HOTKEYS:
            if key.name not in self.held_keys:
                self.held_keys.add(key.name)
                if key.name == "f8":
                    self.root.after(0, self.toggle_record)
                elif key.name == "f9":
                    self.root.after(0, self.play)
                elif key.name == "f10":
                    self.root.after(0, self.stop)
            return
        data = key_to_data(key)
        if data:
            self.add_event({"type": "key", "key": data, "pressed": True})

    def on_key_release(self, key):
        if isinstance(key, Key) and key.name in HOTKEYS:
            self.held_keys.discard(key.name)
            return
        data = key_to_data(key)
        if data:
            self.add_event({"type": "key", "key": data, "pressed": False})

    def update_count(self):
        self.count.set(f"녹화된 동작: {len(self.events)}개")

    def toggle_record(self):
        if self.playing:
            return
        if not self.recording:
            self.events = []
            self.start_time = time.perf_counter()
            self.last_move_time = 0
            self.recording = True
            self.status.set("● 녹화 중")
            self.record_btn.config(text="■ 녹화 종료 (F8)")
            self.update_count()
        else:
            self.recording = False
            self.status.set("녹화 완료")
            self.record_btn.config(text="● 녹화 시작 (F8)")
            self.update_count()

    def play(self):
        if self.recording:
            self.toggle_record()
        if self.playing:
            return
        if not self.events:
            messagebox.showinfo("안내", "먼저 동작을 녹화하거나 매크로 파일을 불러오세요.")
            return
        try:
            repeats = int(self.repeat.get())
            speed = float(self.speed.get())
            if repeats < 0 or speed <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("설정 오류", "반복 횟수는 0 이상, 속도는 0보다 큰 숫자여야 합니다.")
            return
        self.playing = True
        self.stop_event.clear()
        self.status.set("▶ 재생 중")
        threading.Thread(target=self._play_worker, args=(repeats, speed), daemon=True).start()

    def _play_worker(self, repeats, speed):
        m = mouse.Controller()
        k = keyboard.Controller()
        loops = 0
        try:
            while not self.stop_event.is_set() and (repeats == 0 or loops < repeats):
                previous = 0.0
                for event in self.events:
                    if self.stop_event.is_set():
                        break
                    delay = max(0.0, (event["t"] - previous) / speed)
                    if self.stop_event.wait(delay):
                        break
                    typ = event["type"]
                    if typ == "move":
                        m.position = (event["x"], event["y"])
                    elif typ == "click":
                        m.position = (event["x"], event["y"])
                        btn = getattr(Button, event["button"])
                        if event["pressed"]:
                            m.press(btn)
                        else:
                            m.release(btn)
                    elif typ == "scroll":
                        m.position = (event["x"], event["y"])
                        m.scroll(event["dx"], event["dy"])
                    elif typ == "key":
                        key = data_to_key(event["key"])
                        if event["pressed"]:
                            k.press(key)
                        else:
                            k.release(key)
                    previous = event["t"]
                loops += 1
        except Exception as exc:
            self.root.after(0, lambda e=str(exc): messagebox.showerror("재생 오류", e))
        finally:
            self.root.after(0, self._play_finished)

    def _play_finished(self):
        self.playing = False
        self.status.set("재생 중지" if self.stop_event.is_set() else "재생 완료")

    def stop(self):
        self.stop_event.set()
        if self.recording:
            self.recording = False
            self.record_btn.config(text="● 녹화 시작 (F8)")
        if not self.playing:
            self.status.set("정지됨")

    def clear(self):
        if self.playing or self.recording:
            messagebox.showwarning("안내", "재생 또는 녹화를 먼저 정지하세요.")
            return
        self.events = []
        self.status.set("초기화 완료")
        self.update_count()

    def save(self):
        if self.recording:
            messagebox.showwarning("안내", "녹화를 먼저 종료하세요.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json",
            filetypes=[("매크로 파일", "*.json")], initialfile="내_매크로.json")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"version": 1, "events": self.events}, f, ensure_ascii=False, indent=2)
                messagebox.showinfo("저장 완료", "매크로를 저장했습니다.")
            except Exception as exc:
                messagebox.showerror("저장 오류", str(exc))

    def load(self):
        if self.recording or self.playing:
            messagebox.showwarning("안내", "녹화 또는 재생 중에는 불러올 수 없습니다.")
            return
        path = filedialog.askopenfilename(filetypes=[("매크로 파일", "*.json")])
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                events = data["events"]
                if not isinstance(events, list) or any("type" not in e or "t" not in e for e in events):
                    raise ValueError("올바른 매크로 파일 형식이 아닙니다.")
                self.events = events
                self.status.set("매크로 불러오기 완료")
                self.update_count()
            except Exception as exc:
                messagebox.showerror("불러오기 오류", str(exc))

    def close(self):
        self.stop_event.set()
        self.recording = False
        try:
            self.mouse_listener.stop()
            self.keyboard_listener.stop()
        except Exception:
            pass
        self.root.destroy()

def main():
    root = tk.Tk()
    MacroApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
