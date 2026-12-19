"""이슈살림 자동화 GUI.

도스창 없이 설정, 하루 5개 생성, 미리보기, 선택 게시, 매일 자동 실행 등록을 한다.
게시 버튼을 누르기 전에는 인스타그램에 올리지 않는다.
"""
import contextlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

try:
    from PIL import Image, ImageTk
except Exception:  # Pillow가 없어도 앱 자체는 열리게 한다.
    Image = ImageTk = None

import requests  # noqa: E402

from bot import config, publish  # noqa: E402
import main as bot_main  # noqa: E402

ENV_PATH = ROOT / ".env"
EXAMPLE_PATH = ROOT / ".env.example"

COLORS = {
    "bg": "#F6F3EC",
    "panel": "#FFFFFF",
    "ink": "#171A21",
    "muted": "#68707D",
    "accent": "#FFD400",
    "accent2": "#0E7C86",
    "danger": "#D64545",
    "line": "#E4DED2",
}


def read_env():
    values = {}
    source = ENV_PATH if ENV_PATH.exists() else EXAMPLE_PATH
    if source.exists():
        for line in source.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def write_env(updates):
    if not ENV_PATH.exists() and EXAMPLE_PATH.exists():
        ENV_PATH.write_text(EXAMPLE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    lines = ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines() if ENV_PATH.exists() else []
    seen = set()
    out = []
    for line in lines:
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if match and match.group(1) in updates:
            key = match.group(1)
            out.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")


class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(("log", text))
        return len(text)

    def flush(self):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("이슈살림 자동화")
        self.geometry("1180x780")
        self.minsize(980, 680)
        self.configure(bg=COLORS["bg"])
        self.log_queue = queue.Queue()
        self.busy = False
        self.results = []
        self.preview_image = None
        self.env = read_env()
        self.vars = {}
        self._style()
        self._build()
        self.refresh_results()
        self.after(120, self._drain_log)
        if not self.env.get("GEMINI_API_KEY") or not self.env.get("IG_ACCESS_TOKEN"):
            self.after(500, self.open_setup)
        self.log("준비됐어요. 먼저 설정을 확인하고 ‘오늘 5개 만들기’를 눌러보세요.\n")

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Panel.TFrame", background=COLORS["panel"], relief="flat")
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["ink"], font=("Malgun Gothic", 10))
        style.configure("Panel.TLabel", background=COLORS["panel"], foreground=COLORS["ink"], font=("Malgun Gothic", 10))
        style.configure("Muted.TLabel", background=COLORS["panel"], foreground=COLORS["muted"], font=("Malgun Gothic", 9))
        style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["ink"], font=("Malgun Gothic", 24, "bold"))
        style.configure("Sub.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=("Malgun Gothic", 10))
        style.configure("TEntry", fieldbackground="#FFFDF7", foreground=COLORS["ink"], padding=7)
        style.configure("TButton", font=("Malgun Gothic", 10, "bold"), padding=(14, 9), background="#ECE7DA", foreground=COLORS["ink"])
        style.configure("Primary.TButton", font=("Malgun Gothic", 11, "bold"), padding=(18, 12), background=COLORS["accent"], foreground=COLORS["ink"])
        style.configure("Teal.TButton", font=("Malgun Gothic", 10, "bold"), padding=(14, 10), background=COLORS["accent2"], foreground="white")
        style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", font=("Malgun Gothic", 10, "bold"), padding=(18, 9))

    def _field(self, parent, row, label, key, default="", secret=False, width=42):
        ttk.Label(parent, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="w", padx=16, pady=6)
        var = tk.StringVar(value=self.env.get(key, default))
        self.vars[key] = var
        entry = ttk.Entry(parent, textvariable=var, width=width, show="•" if secret else "")
        entry.grid(row=row, column=1, sticky="ew", padx=(4, 16), pady=6)
        parent.columnconfigure(1, weight=1)
        return entry

    def _build(self):
        header = ttk.Frame(self)
        header.pack(fill="x", padx=24, pady=(20, 8))
        ttk.Label(header, text="이슈살림 자동화", style="Title.TLabel").pack(side="left")
        self.status = ttk.Label(header, text="● 준비됨", style="Sub.TLabel")
        self.status.pack(side="right", pady=10)
        ttk.Label(self, text="뉴스 소재 수집부터 카드뉴스 생성, 미리보기, 선택 게시까지 한 화면에서 관리해요.", style="Sub.TLabel").pack(anchor="w", padx=24, pady=(0, 12))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        make_tab = ttk.Frame(notebook)
        result_tab = ttk.Frame(notebook)
        setting_tab = ttk.Frame(notebook)
        notebook.add(make_tab, text="오늘 만들기")
        notebook.add(result_tab, text="미리보기 · 게시")
        notebook.add(setting_tab, text="설정 · 자동 실행")
        self.notebook = notebook
        self.result_tab = result_tab

        # 만들기 탭
        left = ttk.Frame(make_tab, style="Panel.TFrame")
        left.pack(side="left", fill="y", padx=(0, 14), pady=14, ipadx=8, ipady=10)
        ttk.Label(left, text="오늘 작업", style="Panel.TLabel", font=("Malgun Gothic", 15, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        ttk.Label(left, text="구글뉴스에서 후보를 모아\n점수 높은 주제부터 카드뉴스를 만들어요.\n네이버 키는 없어도 됩니다.", style="Muted.TLabel", justify="left").pack(anchor="w", padx=16, pady=(0, 14))
        self.generate_btn = ttk.Button(left, text="오늘 5개 만들기", style="Primary.TButton", command=self.generate)
        self.generate_btn.pack(fill="x", padx=16, pady=5)
        ttk.Button(left, text="인스타 계정 연결 · 설정", style="Teal.TButton", command=self.open_setup).pack(fill="x", padx=16, pady=5)
        ttk.Button(left, text="결과 폴더 열기", command=self.open_out).pack(fill="x", padx=16, pady=5)
        ttk.Button(left, text="미리보기 새로고침", command=self.refresh_results).pack(fill="x", padx=16, pady=5)
        ttk.Label(left, text="생성만으로는 인스타에 올라가지 않아요.\n미리보기에서 고른 것만 게시됩니다.", style="Muted.TLabel", justify="left").pack(anchor="w", padx=16, pady=(16, 12))

        log_panel = ttk.Frame(make_tab, style="Panel.TFrame")
        log_panel.pack(side="right", fill="both", expand=True, pady=14)
        ttk.Label(log_panel, text="진행 상황", style="Panel.TLabel", font=("Malgun Gothic", 13, "bold")).pack(anchor="w", padx=16, pady=(12, 6))
        self.log_box = tk.Text(log_panel, wrap="word", bg="#171A21", fg="#F6F3EC", insertbackground="white",
                               font=("Consolas", 10), relief="flat", padx=14, pady=12)
        self.log_box.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.log_box.configure(state="disabled")

        # 결과 탭
        result_left = ttk.Frame(result_tab, style="Panel.TFrame")
        result_left.pack(side="left", fill="y", padx=(0, 14), pady=14)
        ttk.Label(result_left, text="생성된 게시물", style="Panel.TLabel", font=("Malgun Gothic", 14, "bold")).pack(anchor="w", padx=16, pady=(12, 6))
        ttk.Label(result_left, text="Ctrl을 누른 채 여러 개 선택할 수 있어요.", style="Muted.TLabel").pack(anchor="w", padx=16, pady=(0, 8))
        self.result_list = tk.Listbox(result_left, width=42, height=24, selectmode="extended", font=("Malgun Gothic", 10),
                                      bg="#FFFDF7", fg=COLORS["ink"], selectbackground=COLORS["accent"], relief="flat")
        self.result_list.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self.result_list.bind("<<ListboxSelect>>", lambda _e: self.show_selected())
        ttk.Button(result_left, text="선택한 게시물 인스타에 올리기", style="Teal.TButton", command=self.publish_selected).pack(fill="x", padx=16, pady=(0, 8))
        ttk.Button(result_left, text="새로고침", command=self.refresh_results).pack(fill="x", padx=16, pady=(0, 16))

        preview = ttk.Frame(result_tab, style="Panel.TFrame")
        preview.pack(side="right", fill="both", expand=True, pady=14)
        self.preview_title = ttk.Label(preview, text="게시물을 선택하세요", style="Panel.TLabel", font=("Malgun Gothic", 14, "bold"), wraplength=620)
        self.preview_title.pack(anchor="w", padx=18, pady=(14, 8))
        body = ttk.Frame(preview, style="Panel.TFrame")
        body.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        self.preview_label = tk.Label(body, text="미리보기", bg="#ECE7DA", fg=COLORS["muted"], width=34, height=22)
        self.preview_label.pack(side="left", fill="y", padx=(0, 16))
        self.caption_box = tk.Text(body, wrap="word", bg="#FFFDF7", fg=COLORS["ink"], font=("Malgun Gothic", 10),
                                   relief="flat", padx=12, pady=12)
        self.caption_box.pack(side="right", fill="both", expand=True)
        self.caption_box.configure(state="disabled")

        # 설정 탭
        settings = ttk.Frame(setting_tab, style="Panel.TFrame")
        settings.pack(fill="x", padx=14, pady=14)
        ttk.Label(settings, text="계정 · API 설정", style="Panel.TLabel", font=("Malgun Gothic", 15, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(14, 8))
        self._field(settings, 1, "Gemini API 키", "GEMINI_API_KEY", secret=True)
        self._field(settings, 2, "인스타 액세스 토큰", "IG_ACCESS_TOKEN", secret=True)
        self._field(settings, 3, "인스타 아이디", "ACCOUNT_HANDLE", "issue.salim")
        self._field(settings, 4, "인스타 사용자 ID", "IG_USER_ID", "me")
        self._field(settings, 5, "GitHub 저장소 주소", "GITHUB_REPO_URL")
        self._field(settings, 6, "이미지 공개 주소", "PUBLIC_IMAGE_BASE")
        self._field(settings, 7, "하루 생성 수", "POSTS_PER_RUN", "5")
        self._field(settings, 8, "후보 기사 수", "CANDIDATES", "30")
        self._field(settings, 9, "우선 선정 기준", "MIN_SCORE", "3")
        ttk.Label(settings, text="이미지 공개 주소는 GitHub 저장소의 raw 주소처럼 인스타가 이미지를 가져갈 수 있는 주소예요. 생성 테스트만 할 때는 비워둬도 됩니다.",
                  style="Muted.TLabel", wraplength=760, justify="left").grid(row=10, column=0, columnspan=2, sticky="w", padx=16, pady=(8, 4))
        ttk.Button(settings, text="설정 저장", style="Primary.TButton", command=self.save_settings).grid(row=11, column=1, sticky="e", padx=16, pady=(8, 16))

        schedule = ttk.Frame(setting_tab, style="Panel.TFrame")
        schedule.pack(fill="x", padx=14, pady=(0, 14))
        ttk.Label(schedule, text="매일 자동 실행", style="Panel.TLabel", font=("Malgun Gothic", 15, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=16, pady=(14, 8))
        ttk.Label(schedule, text="실행 시간", style="Panel.TLabel").grid(row=1, column=0, sticky="w", padx=16, pady=6)
        self.schedule_time = tk.StringVar(value="09:00")
        ttk.Entry(schedule, textvariable=self.schedule_time, width=12).grid(row=1, column=1, sticky="w", pady=6)
        self.auto_publish = tk.BooleanVar(value=False)
        ttk.Checkbutton(schedule, text="생성 후 자동 게시까지 하기", variable=self.auto_publish).grid(row=1, column=2, sticky="w", padx=16, pady=6)
        ttk.Button(schedule, text="자동 실행 등록", style="Teal.TButton", command=self.register_schedule).grid(row=1, column=3, padx=16, pady=6)
        ttk.Label(schedule, text="자동 게시는 이미지 공개 주소와 인스타 토큰이 준비된 뒤에만 켜세요. 컴퓨터가 켜져 있어야 실행됩니다.",
                  style="Muted.TLabel", wraplength=820, justify="left").grid(row=2, column=0, columnspan=4, sticky="w", padx=16, pady=(4, 14))

    def log(self, text):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _drain_log(self):
        try:
            while True:
                kind, payload = self.log_queue.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "done":
                    self.busy = False
                    self.generate_btn.configure(state="normal")
                    self.status.configure(text="● 준비됨")
                    self.refresh_results()
                    if payload:
                        self.notebook.select(self.result_tab)
                elif kind == "error":
                    self.busy = False
                    self.generate_btn.configure(state="normal")
                    self.status.configure(text="● 오류 확인 필요")
                    self.log(f"\n[오류] {payload}\n")
                    messagebox.showerror("실행 오류", str(payload))
        except queue.Empty:
            pass
        self.after(120, self._drain_log)

    def collect_updates(self):
        updates = {key: var.get().strip() for key, var in self.vars.items()}
        repo_url = updates.get("GITHUB_REPO_URL", "").rstrip("/")
        match = re.match(r"https://github\.com/([^/]+)/([^/]+?)(?:\.git)?$", repo_url)
        if match and not updates.get("PUBLIC_IMAGE_BASE"):
            updates["PUBLIC_IMAGE_BASE"] = f"https://raw.githubusercontent.com/{match.group(1)}/{match.group(2)}/main"
            if "PUBLIC_IMAGE_BASE" in self.vars:
                self.vars["PUBLIC_IMAGE_BASE"].set(updates["PUBLIC_IMAGE_BASE"])
        updates.setdefault("GEMINI_MODEL", self.env.get("GEMINI_MODEL", "gemini-3.5-flash-lite"))
        updates["NAVER_CLIENT_ID"] = self.env.get("NAVER_CLIENT_ID", "")
        updates["NAVER_CLIENT_SECRET"] = self.env.get("NAVER_CLIENT_SECRET", "")
        return updates

    def apply_settings(self):
        updates = self.collect_updates()
        write_env(updates)
        self.env.update(updates)
        config.GEMINI_API_KEY = updates.get("GEMINI_API_KEY", "")
        config.GEMINI_MODEL = updates.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
        config.IG_ACCESS_TOKEN = updates.get("IG_ACCESS_TOKEN", "")
        config.IG_USER_ID = updates.get("IG_USER_ID", "me") or "me"
        config.ACCOUNT_HANDLE = updates.get("ACCOUNT_HANDLE", "issue.salim").lstrip("@") or "issue.salim"
        config.PUBLIC_IMAGE_BASE = updates.get("PUBLIC_IMAGE_BASE", "").rstrip("/")
        config.POSTS_PER_RUN = int(updates.get("POSTS_PER_RUN") or 5)
        config.CANDIDATES = int(updates.get("CANDIDATES") or 30)
        config.MIN_SCORE = int(updates.get("MIN_SCORE") or 3)
        config.NAVER_ID = updates.get("NAVER_CLIENT_ID", "")
        config.NAVER_SECRET = updates.get("NAVER_CLIENT_SECRET", "")
        return updates

    def open_setup(self):
        """버튼을 누르면 계정 입력창을 열고, 저장값은 .env에 계속 보관한다."""
        win = tk.Toplevel(self)
        win.title("인스타 계정 연결")
        win.geometry("620x560")
        win.resizable(False, False)
        win.configure(bg=COLORS["bg"])
        win.transient(self)
        win.grab_set()
        ttk.Label(win, text="인스타 계정 연결", style="Title.TLabel", font=("Malgun Gothic", 20, "bold")).pack(anchor="w", padx=24, pady=(22, 4))
        ttk.Label(win, text="한 번 저장하면 다음 실행부터 자동으로 불러옵니다. 비밀번호는 입력하지 마세요.", style="Sub.TLabel").pack(anchor="w", padx=24, pady=(0, 14))
        panel = ttk.Frame(win, style="Panel.TFrame")
        panel.pack(fill="both", expand=True, padx=24, pady=(0, 14))
        fields = [
            ("인스타 아이디", "ACCOUNT_HANDLE", "issue.salim", False),
            ("인스타 액세스 토큰", "IG_ACCESS_TOKEN", "", True),
            ("인스타 사용자 ID", "IG_USER_ID", "me", False),
            ("Gemini API 키", "GEMINI_API_KEY", "", True),
            ("GitHub 저장소 주소", "GITHUB_REPO_URL", "", False),
        ]
        local_vars = {}
        for row, (label, key, default, secret) in enumerate(fields):
            ttk.Label(panel, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="w", padx=16, pady=8)
            var = tk.StringVar(value=self.vars[key].get() if key in self.vars else self.env.get(key, default))
            local_vars[key] = var
            ttk.Entry(panel, textvariable=var, width=42, show="•" if secret else "").grid(row=row, column=1, sticky="ew", padx=(4, 16), pady=8)
        panel.columnconfigure(1, weight=1)
        status = ttk.Label(panel, text="토큰을 넣고 ‘연결 확인’을 누르면 아이디와 사용자 ID를 자동으로 채워요.", style="Muted.TLabel", wraplength=520, justify="left")
        status.grid(row=len(fields), column=0, columnspan=2, sticky="w", padx=16, pady=(8, 4))

        def sync_to_main():
            for key, var in local_vars.items():
                if key in self.vars:
                    self.vars[key].set(var.get().strip())

        def test_connection():
            token = local_vars["IG_ACCESS_TOKEN"].get().strip()
            if not token:
                messagebox.showwarning("토큰 필요", "인스타 액세스 토큰을 먼저 넣어주세요.", parent=win)
                return
            status.configure(text="인스타 계정을 확인하는 중...")
            win.update_idletasks()
            try:
                response = requests.get(
                    f"{config.GRAPH_BASE}/me",
                    params={"fields": "id,username", "access_token": token},
                    timeout=20,
                )
                data = response.json()
                if not response.ok:
                    raise RuntimeError(data.get("error", {}).get("message", response.text))
                if data.get("username"):
                    local_vars["ACCOUNT_HANDLE"].set(data["username"])
                if data.get("id"):
                    local_vars["IG_USER_ID"].set(str(data["id"]))
                status.configure(text=f"연결 확인 완료: @{local_vars['ACCOUNT_HANDLE'].get()}")
            except Exception as exc:
                status.configure(text="연결 확인에 실패했어요. 토큰과 테스터 수락 상태를 확인하세요.")
                messagebox.showerror("연결 실패", str(exc), parent=win)

        def save_and_close():
            sync_to_main()
            try:
                self.apply_settings()
            except Exception as exc:
                messagebox.showerror("설정 오류", str(exc), parent=win)
                return
            self.log("계정 설정을 저장했어요. 다음 실행부터 자동으로 불러옵니다.\n")
            win.destroy()
            messagebox.showinfo("저장 완료", "계정 설정을 저장했어요. 다음부터 자동으로 불러옵니다.")

        buttons = ttk.Frame(win)
        buttons.pack(fill="x", padx=24, pady=(0, 20))
        ttk.Button(buttons, text="연결 확인", command=test_connection).pack(side="left")
        ttk.Button(buttons, text="취소", command=win.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="저장하고 닫기", style="Primary.TButton", command=save_and_close).pack(side="right")

    def save_settings(self):
        try:
            self.apply_settings()
        except Exception as exc:
            messagebox.showerror("설정 오류", str(exc))
            return
        self.log("설정을 저장했어요. 키와 토큰 값은 화면에 표시하지 않습니다.\n")
        messagebox.showinfo("저장 완료", "설정을 저장했어요.")

    def run_worker(self, func, success_to_results=False):
        if self.busy:
            messagebox.showinfo("실행 중", "지금 작업이 끝나면 다시 눌러주세요.")
            return
        try:
            self.apply_settings()
        except Exception as exc:
            messagebox.showerror("설정 오류", str(exc))
            return
        self.busy = True
        self.generate_btn.configure(state="disabled")
        self.status.configure(text="● 작업 중")

        def target():
            writer = QueueWriter(self.log_queue)
            try:
                with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                    func()
                self.log_queue.put(("done", success_to_results))
            except Exception as exc:
                self.log_queue.put(("error", exc))

        threading.Thread(target=target, daemon=True).start()

    def generate(self):
        if not self.vars["GEMINI_API_KEY"].get().strip():
            messagebox.showwarning("Gemini 키 필요", "설정 탭에서 Gemini API 키를 먼저 넣어주세요.")
            return
        self.log("\n오늘 카드뉴스 생성을 시작합니다.\n")
        self.run_worker(bot_main.generate, success_to_results=True)

    def refresh_results(self):
        self.results = []
        self.result_list.delete(0, "end")
        out_dir = ROOT / "out"
        if out_dir.exists():
            for meta_file in sorted(out_dir.glob("*/post.json"), reverse=True):
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                self.results.append((meta_file, meta))
                mark = "게시 완료" if meta.get("published") else "미게시"
                self.result_list.insert("end", f"[{mark}] {meta.get('topic', meta_file.parent.name)}")
        if self.results:
            self.result_list.selection_set(0)
            self.show_selected()

    def show_selected(self):
        selection = self.result_list.curselection()
        if not selection:
            return
        meta_file, meta = self.results[selection[0]]
        self.preview_title.configure(text=meta.get("topic", "제목 없음"))
        self.caption_box.configure(state="normal")
        self.caption_box.delete("1.0", "end")
        self.caption_box.insert("1.0", meta.get("caption", ""))
        self.caption_box.configure(state="disabled")
        images = meta.get("images", [])
        if images and Image is not None:
            image_path = ROOT / images[0]
            if image_path.exists():
                img = Image.open(image_path)
                img.thumbnail((300, 375))
                self.preview_image = ImageTk.PhotoImage(img)
                self.preview_label.configure(image=self.preview_image, text="", width=300, height=375)
                return
        self.preview_label.configure(image="", text="미리보기 이미지가 없어요")

    def publish_selected(self):
        selection = list(self.result_list.curselection())
        if not selection:
            messagebox.showwarning("선택 필요", "게시할 게시물을 먼저 선택하세요.")
            return
        try:
            updates = self.apply_settings()
        except Exception as exc:
            messagebox.showerror("설정 오류", str(exc))
            return
        if not updates.get("IG_ACCESS_TOKEN"):
            messagebox.showwarning("인스타 토큰 필요", "설정 탭에서 인스타 액세스 토큰을 넣어주세요.")
            return
        if not updates.get("PUBLIC_IMAGE_BASE"):
            messagebox.showwarning("이미지 공개 주소 필요", "인스타가 이미지를 가져갈 수 있는 공개 주소를 설정 탭에 넣어주세요.")
            return
        if not messagebox.askyesno("게시 확인", f"선택한 {len(selection)}개 게시물을 인스타그램에 올릴까요?"):
            return

        chosen = [self.results[i] for i in selection]

        def work():
            for meta_file, meta in chosen:
                if meta.get("published"):
                    print(f"이미 게시됨: {meta.get('topic')}")
                    continue
                urls = [f"{config.PUBLIC_IMAGE_BASE}/{p}" for p in meta["images"]]
                print(f"게시 중: {meta.get('topic')}")
                meta["media_id"] = publish.publish_carousel(urls, meta["caption"])
                meta["published"] = True
                meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                print("게시 완료")

        self.log("\n선택한 게시물 업로드를 시작합니다.\n")
        self.run_worker(work, success_to_results=True)

    def open_out(self):
        out_dir = ROOT / "out"
        out_dir.mkdir(exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(out_dir)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(out_dir)])
        else:
            subprocess.Popen(["xdg-open", str(out_dir)])

    def register_schedule(self):
        time_text = self.schedule_time.get().strip()
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time_text):
            messagebox.showwarning("시간 형식", "시간을 09:00처럼 입력하세요.")
            return
        try:
            self.apply_settings()
        except Exception as exc:
            messagebox.showerror("설정 오류", str(exc))
            return
        if self.auto_publish.get() and not messagebox.askyesno(
            "자동 게시 확인", "매일 생성 후 검토 없이 인스타에 자동 게시합니다. 계속할까요?"
        ):
            return
        python_exe = sys.executable
        command = f'"{python_exe}" "{ROOT / "main.py"}" generate'
        if self.auto_publish.get():
            command += f' && "{python_exe}" "{ROOT / "main.py"}" publish'
        task_name = "IssueSalimBotDaily"
        result = subprocess.run(
            ["schtasks", "/Create", "/TN", task_name, "/TR", command, "/SC", "DAILY", "/ST", time_text, "/F"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
        )
        if result.returncode != 0:
            messagebox.showerror("등록 실패", result.stderr or result.stdout or "Windows 작업 스케줄러 등록에 실패했어요.")
            return
        self.log(f"매일 {time_text} 자동 실행을 등록했어요. 자동 게시: {'켜짐' if self.auto_publish.get() else '꺼짐'}\n")
        messagebox.showinfo("등록 완료", f"매일 {time_text}에 자동 실행됩니다.")


if __name__ == "__main__":
    App().mainloop()
