"""
claude_continue_app.py  -  Claude Continue, desktop window version.

Keep this file in the SAME folder as claude_continue_real.py, then run:
    python claude_continue_app.py
(or double-click the Claude Continue icon).

What you see: every Chrome profile with its email / name, tick the ones to use,
press "Run selected profiles". First time (or for a new profile) press
"Log in to profiles" once. Files Claude creates are saved to your Downloads folder.
"""
import json
import queue
import re
import threading
import time
import tkinter as tk
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)   # sharp text on Windows
except Exception:
    pass

try:
    import claude_continue_real as eng
    from playwright.sync_api import sync_playwright
except Exception as e:
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror(
        "Claude Continue",
        f"Could not start.\n\n{e}\n\n1) Run:  pip install playwright\n"
        "2) Keep claude_continue_real.py in the same folder as this file.")
    raise SystemExit

BG, CARD, BORDER, INK = "#FAF9F5", "#FFFFFF", "#E8E6DC", "#141413"
MUTED, ACCENT, HEAD = "#5E5D59", "#D97757", "#F5F4ED"
HERE = Path(__file__).parent
SETTINGS_FILE = HERE / "claude_continue_settings.json"
DEFAULT_MSG = "continue, and give me the complete project as a ZIP file again"

STATUS_TEXT = {
    "Ready": "○ Ready", "Copying": "↻ Copying", "Opening": "↻ Opening",
    "Sent": "➤ Sent", "Waiting": "… Waiting", "Downloaded": "✔ Downloaded",
    "Needs login": "⚠ Needs login", "Failed": "✖ Failed", "No file": "– No file",
    "Stopped": "■ Stopped", "Log in now": "✎ Log in now",
}
STATUS_TAG = {
    "Downloaded": "ok", "Waiting": "wait", "Opening": "wait", "Copying": "wait",
    "Log in now": "wait", "Sent": "sent", "Needs login": "bad", "Failed": "bad",
}


class QueueWriter:
    """Sends everything the engine print()s to the activity log."""
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(("log", s))
        return len(s) if s else 0

    def flush(self):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Claude Continue")
        self.geometry("1200x800")
        self.minsize(1040, 720)
        self.configure(bg=BG)
        try:
            self.iconbitmap(str(HERE / "claude_continue.ico"))
        except Exception:
            pass
        self.q = queue.Queue()
        self.worker = None
        self.stop = threading.Event()
        self.finish = threading.Event()
        self.mode = "run"
        self.labels = {}
        self.label_to_n = {}
        self.running = False
        self.settings = self.load_settings()
        self.load_profiles()
        self.build_ui()
        for n in self.profiles:
            self.tree.insert("", "end", iid=str(n))
            self.update_row(n)
        self.update_stats()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(150, self.poll)

    # ---------- settings & profiles ----------
    def load_settings(self):
        d = {"message": DEFAULT_MSG, "chats": 1, "wait": 30, "auto": True,
             "folder": str(eng.DOWNLOAD_DIR), "use": list(eng.PROFILE_NUMBERS)}
        try:
            d.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
        return d

    def save_settings(self):
        try:
            d = {"message": self.var_msg.get(), "chats": self.var_chats.get(),
                 "wait": self.var_wait.get(), "auto": self.var_auto.get(),
                 "folder": self.var_folder.get(),
                 "use": [n for n, p in self.profiles.items() if p["use"]]}
            SETTINGS_FILE.write_text(json.dumps(d, indent=2), encoding="utf-8")
        except Exception:
            pass

    def load_profiles(self):
        self.profiles = {}
        try:
            info = eng.profile_info()
        except Exception as e:
            messagebox.showerror("Chrome profiles", f"Could not read your Chrome profiles.\n\n{e}")
            info = {}
        for folder, d in info.items():
            if folder == "Default":
                n = 0
            elif re.fullmatch(r"Profile \d+", folder):
                n = int(folder.split()[1])
            else:
                continue
            email = d.get("user_name") or ""
            full = d.get("gaia_name") or d.get("name") or folder
            self.profiles[n] = {
                "email": email, "name": full,
                "account": email or full,           # email first, else the person's name
                "use": n in self.settings["use"],
                "status": "Ready", "chat": "–", "file": "–",
            }
        self.profiles = dict(sorted(self.profiles.items()))

    # ---------- UI ----------
    def card(self, parent):
        return tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)

    def button(self, parent, text, cmd, primary=False):
        b = tk.Button(parent, text=text, command=cmd, relief="flat", bd=0, cursor="hand2",
                      font=("Segoe UI", 10, "bold"), padx=16, pady=9,
                      bg=ACCENT if primary else CARD, fg=INK,
                      activebackground="#C8664A" if primary else HEAD, activeforeground=INK,
                      highlightthickness=0 if primary else 1, highlightbackground="#D9D6C8",
                      disabledforeground="#A3A097")
        return b

    def entry(self, parent, var, **kw):
        return tk.Entry(parent, textvariable=var, relief="flat", bg=BG, fg=INK,
                        highlightthickness=1, highlightbackground="#D9D6C8",
                        highlightcolor=ACCENT, font=("Segoe UI", 10), **kw)

    def build_ui(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=INK,
                     rowheight=36, borderwidth=0, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background=HEAD, foreground=MUTED, relief="flat",
                     font=("Segoe UI", 9, "bold"), padding=(8, 9))
        st.map("Treeview", background=[("selected", "#F1E3DC")], foreground=[("selected", INK)])
        st.configure("A.Horizontal.TProgressbar", troughcolor="#EFEDE4", background=ACCENT,
                     borderwidth=0, thickness=7)

        root = tk.Frame(self, bg=BG, padx=28, pady=22)
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)

        # header
        head = tk.Frame(root, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        logo = tk.Canvas(head, width=44, height=44, bg=BG, highlightthickness=0)
        logo.pack(side="left")
        for dx, dy in ((0, 20), (20, 0), (14, 14), (14, -14)):
            logo.create_line(22 - dx, 22 - dy, 22 + dx, 22 + dy, fill=ACCENT, width=4, capstyle="round")
        titles = tk.Frame(head, bg=BG)
        titles.pack(side="left", padx=12)
        tk.Label(titles, text="Claude Continue", bg=BG, fg=INK,
                 font=("Georgia", 22, "bold")).pack(anchor="w")
        tk.Label(titles, text="Continues the latest chat in each Chrome profile and saves the ZIPs it creates.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w")
        btns = tk.Frame(head, bg=BG)
        btns.pack(side="right")
        self.btn_stop = self.button(btns, "Stop", self.on_stop)
        self.btn_finish = self.button(btns, "Close windows", self.on_finish)
        self.btn_login = self.button(btns, "Log in to profiles", lambda: self.start("login"))
        self.btn_run = self.button(btns, "Run selected profiles", lambda: self.start("run"), True)
        for b in (self.btn_stop, self.btn_finish, self.btn_login, self.btn_run):
            b.pack(side="right", padx=(10, 0))
        self.btn_stop.config(state="disabled")
        self.btn_finish.config(state="disabled")

        # stats
        stats = tk.Frame(root, bg=BG)
        stats.grid(row=1, column=0, sticky="ew", pady=18)
        self.sv = {k: tk.StringVar(value="0") for k in ("profiles", "sent", "files", "pct")}
        for i, (key, label) in enumerate((("profiles", "Profiles selected"), ("sent", "Messages sent"),
                                          ("files", "Files saved"), ("pct", "Overall progress"))):
            stats.columnconfigure(i, weight=1, uniform="s")
            c = self.card(stats)
            c.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0 if i == 3 else 8))
            tk.Label(c, text=label, bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(12, 0))
            tk.Label(c, textvariable=self.sv[key], bg=CARD, fg=INK,
                     font=("Georgia", 22, "bold")).pack(anchor="w", padx=16, pady=(0, 12))
            if key == "pct":
                self.pb = ttk.Progressbar(c, style="A.Horizontal.TProgressbar", maximum=100)
                self.pb.pack(fill="x", padx=16, pady=(0, 12))

        # body
        body = tk.Frame(root, bg=BG)
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        left = self.card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        top = tk.Frame(left, bg=CARD)
        top.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(top, text="Chrome profiles", bg=CARD, fg=INK, font=("Segoe UI", 11, "bold")).pack(side="left")
        for text, val in (("None", False), ("All", True)):
            tk.Button(top, text=text, relief="flat", bd=0, bg=CARD, fg=ACCENT, cursor="hand2",
                      activebackground=CARD, font=("Segoe UI", 9, "bold"),
                      command=lambda v=val: self.select_all(v)).pack(side="right", padx=6)
        cols = ("use", "num", "account", "name", "chat", "status", "file")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="none")
        for c, t, w, a in (("use", "Use", 44, "center"), ("num", "No.", 44, "center"),
                           ("account", "Account (email or name)", 220, "w"), ("name", "Name", 130, "w"),
                           ("chat", "Latest chat", 170, "w"), ("status", "Status", 120, "w"),
                           ("file", "File saved", 140, "w")):
            self.tree.heading(c, text=t, anchor="w" if a == "w" else "center")
            self.tree.column(c, width=w, anchor=a, stretch=c in ("account", "chat", "file"))
        for tag, bgc in (("ok", "#EEF7F1"), ("wait", "#FDF6E3"), ("sent", "#EDF3FB"), ("bad", "#FCEEEC")):
            self.tree.tag_configure(tag, background=bgc)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Button-1>", self.on_click)

        right = tk.Frame(body, bg=BG, width=370)
        right.grid(row=0, column=1, sticky="ns")
        right.pack_propagate(False)
        self.build_settings(right)
        logc = tk.Frame(right, bg=INK)
        logc.pack(fill="both", expand=True, pady=(14, 0))
        tk.Label(logc, text="Activity", bg=INK, fg="#B8B5A8", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(10, 0))
        self.log = tk.Text(logc, bg=INK, fg="#E8E6DC", relief="flat", wrap="word", state="disabled",
                           font=("Consolas", 9), padx=14, pady=6, height=8)
        self.log.pack(fill="both", expand=True)

    def build_settings(self, parent):
        c = self.card(parent)
        c.pack(fill="x")
        s = self.settings
        self.var_msg = tk.StringVar(value=s["message"])
        self.var_chats = tk.IntVar(value=int(s["chats"]))
        self.var_wait = tk.IntVar(value=int(s["wait"]))
        self.var_auto = tk.BooleanVar(value=bool(s["auto"]))
        self.var_folder = tk.StringVar(value=s["folder"])
        pad = {"padx": 16}
        tk.Label(c, text="Settings", bg=CARD, fg=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(12, 8), **pad)
        tk.Label(c, text="Message sent in each chat", bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
        self.entry(c, self.var_msg).pack(fill="x", ipady=6, pady=(4, 10), **pad)
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", **pad)
        for i, (text, var, hi) in enumerate((("Chats per profile", self.var_chats, 5),
                                             ("Wait up to (min)", self.var_wait, 240))):
            f = tk.Frame(row, bg=CARD)
            f.pack(side="left", fill="x", expand=True, padx=(0, 8 if i == 0 else 0))
            tk.Label(f, text=text, bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Spinbox(f, from_=1, to=hi, textvariable=var, relief="flat", bg=BG, fg=INK,
                       highlightthickness=1, highlightbackground="#D9D6C8",
                       font=("Segoe UI", 10)).pack(fill="x", ipady=5, pady=(4, 0))
        tk.Checkbutton(c, text="Download ZIPs automatically", variable=self.var_auto, bg=CARD, fg=INK,
                       activebackground=CARD, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(10, 0), **pad)
        tk.Label(c, text="Save files to", bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 0), **pad)
        fr = tk.Frame(c, bg=CARD)
        fr.pack(fill="x", pady=(4, 6), **pad)
        tk.Button(fr, text="Browse", relief="flat", bd=0, bg=HEAD, fg=INK, cursor="hand2",
                  command=self.browse).pack(side="right", padx=(6, 0), ipady=4, ipadx=6)
        self.entry(fr, self.var_folder).pack(side="left", fill="x", expand=True, ipady=6)
        self.btn_copy = tk.Button(c, text="Re-copy logins from Chrome (erases saved logins)", relief="flat", bd=0,
                                  bg=CARD, fg=MUTED, cursor="hand2", font=("Segoe UI", 9, "underline"),
                                  activebackground=CARD, command=self.on_recopy)
        self.btn_copy.pack(anchor="w", pady=(2, 12), **pad)

    # ---------- table helpers ----------
    def update_row(self, n):
        p = self.profiles[n]
        self.tree.item(str(n), values=("☑" if p["use"] else "☐", n, p["account"], p["name"],
                                       p["chat"], STATUS_TEXT.get(p["status"], p["status"]), p["file"]),
                       tags=(STATUS_TAG.get(p["status"], ""),))

    def update_stats(self):
        sel = [p for p in self.profiles.values() if p["use"]]
        sent = sum(p["status"] in ("Sent", "Waiting", "Downloaded", "No file") for p in sel)
        done = sum(p["status"] in ("Downloaded", "No file", "Needs login", "Failed", "Stopped") for p in sel)
        pct = int(100 * done / len(sel)) if sel else 0
        self.sv["profiles"].set(str(len(sel)))
        self.sv["sent"].set(str(sent))
        self.sv["files"].set(str(sum(p["file"] != "–" for p in sel)))
        self.sv["pct"].set(f"{pct}%")
        self.pb["value"] = pct

    def set_status(self, n, text):
        if n in self.profiles:
            self.profiles[n]["status"] = text
            self.update_row(n)
            self.update_stats()

    def on_click(self, e):
        if self.running or self.tree.identify_region(e.x, e.y) != "cell":
            return
        if self.tree.identify_column(e.x) != "#1":
            return
        iid = self.tree.identify_row(e.y)
        if iid:
            n = int(iid)
            self.profiles[n]["use"] = not self.profiles[n]["use"]
            self.update_row(n)
            self.update_stats()

    def select_all(self, value):
        if self.running:
            return
        for n, p in self.profiles.items():
            p["use"] = value
            self.update_row(n)
        self.update_stats()

    def browse(self):
        d = filedialog.askdirectory(initialdir=self.var_folder.get() or str(Path.home()))
        if d:
            self.var_folder.set(d)

    def log_write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.config(state="disabled")

    # ---------- buttons ----------
    def set_running(self, flag):
        self.running = flag
        for b in (self.btn_run, self.btn_login, self.btn_copy):
            b.config(state="disabled" if flag else "normal")
        self.btn_stop.config(state="normal" if flag else "disabled")
        if not flag:
            self.btn_finish.config(state="disabled")

    def on_stop(self):
        self.stop.set()
        self.finish.set()

    def on_finish(self):
        self.btn_finish.config(state="disabled")
        self.finish.set()

    def on_recopy(self):
        if messagebox.askyesno("Re-copy logins",
                               "This replaces the saved copies of the selected profiles with fresh ones "
                               "from Chrome.\n\nLogins you made inside the copies will be erased and you "
                               "will need to log in again.\n\nContinue?"):
            self.start("copy")

    def apply_settings(self):
        try:
            eng.CHATS_PER_PROFILE = max(1, int(self.var_chats.get()))
            eng.MAX_WAIT_MINUTES = max(1, int(self.var_wait.get()))
        except Exception:
            eng.CHATS_PER_PROFILE, eng.MAX_WAIT_MINUTES = 1, 30
        eng.MESSAGE = self.var_msg.get().strip() or DEFAULT_MSG
        eng.AUTO_DOWNLOAD = bool(self.var_auto.get())
        eng.DOWNLOAD_DIR = Path(self.var_folder.get().strip() or str(Path.home() / "Downloads"))

    def start(self, mode):
        if self.running:
            return
        numbers = [n for n, p in self.profiles.items() if p["use"]]
        if not numbers:
            messagebox.showinfo("Claude Continue", "Tick at least one profile first.")
            return
        self.apply_settings()
        self.save_settings()
        self.mode = mode
        self.stop.clear()
        self.finish.clear()
        seen, self.labels = {}, {}
        for n in numbers:                       # names shown in the log: email or name
            base = self.profiles[n]["account"]
            seen[base] = seen.get(base, 0) + 1
            self.labels[n] = base if seen[base] == 1 else f"{base} #{n}"
        self.label_to_n = {v: k for k, v in self.labels.items()}
        for n in numbers:
            self.profiles[n].update(status="Ready", chat="–", file="–")
            self.update_row(n)
        self.update_stats()
        self.set_running(True)
        self.worker = threading.Thread(target=self.work, args=(numbers, mode), daemon=True)
        self.worker.start()

    # ---------- background work ----------
    def work(self, numbers, mode):
        with redirect_stdout(QueueWriter(self.q)):
            try:
                self.run_profiles(numbers, mode)
            except Exception:
                print("Error:\n" + traceback.format_exc())
            finally:
                self.q.put(("finished",))

    def run_profiles(self, numbers, mode):
        q, labels = self.q, self.labels
        need_copy = mode == "copy" or any(not (eng.COPY_DIR / f"p{n}").exists() for n in numbers)
        if need_copy:
            ev, holder = threading.Event(), {}
            q.put(("confirm", "Chrome must be closed to copy your logins.\n\nClick OK to close ALL "
                   "Chrome windows now (save your work first).", holder, ev))
            ev.wait()
            if not holder.get("ans"):
                print("Cancelled.")
                return
            eng.close_chrome()
            eng.COPY_DIR.mkdir(exist_ok=True)
            for n in numbers:
                if mode == "copy" or not (eng.COPY_DIR / f"p{n}").exists():
                    q.put(("status", n, "Copying"))
                    print(f"Copying {labels[n]} ...")
                    eng.copy_profile(n)
                    q.put(("status", n, "Ready"))
            print("Copy done.")
            if mode == "copy":
                return

        contexts, jobs = [], []
        with sync_playwright() as p:
            for n in numbers:
                if self.stop.is_set():
                    break
                label = labels[n]
                q.put(("status", n, "Opening"))
                try:
                    ctx = eng.launch_profile(p, n)
                except Exception as e:
                    print(f"[{label}] could not launch Chrome: {str(e).splitlines()[0]}")
                    q.put(("status", n, "Failed"))
                    continue
                contexts.append(ctx)
                eng.attach_download_saver(ctx, label)
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                if mode == "login":
                    eng.safe_goto(page, "https://claude.ai/new")
                    q.put(("status", n, "Log in now"))
                    continue
                try:
                    links = eng.get_chat_links(page)[:eng.CHATS_PER_PROFILE]
                except Exception:
                    print(f"[{label}] no chats found - not logged in to Claude? Use 'Log in to profiles'.")
                    q.put(("status", n, "Needs login"))
                    continue
                print(f"[{label}] continuing {len(links)} chat(s)")
                for url in links:
                    tab = ctx.new_page()
                    try:
                        before = eng.send_message(tab, url)
                        title = (tab.title() or "").replace(" - Claude", "").replace(" | Claude", "").strip()
                        q.put(("chat", n, title or "–"))
                        q.put(("status", n, "Sent"))
                        jobs.append({"page": tab, "name": label, "before": before, "num": n})
                    except Exception as e:
                        print(f"[{label}] chat failed: {str(e).splitlines()[0]}")
                        q.put(("status", n, "Failed"))
                    time.sleep(eng.DELAY_BETWEEN_CHATS)

            if mode == "login":
                print("Log in to Claude in every window, then click 'Done logging in'.")
                q.put(("ready", "Done logging in"))
            else:
                if eng.AUTO_DOWNLOAD and jobs and not self.stop.is_set():
                    for j in jobs:
                        q.put(("status", j["num"], "Waiting"))
                    eng.wait_and_download(jobs,
                                          on_status=lambda job, t: q.put(("status", job["num"], t)),
                                          should_stop=self.stop.is_set)
                print("All done. Click 'Close windows' when you are finished.")
                q.put(("ready", "Close windows"))
            self.finish.wait()
            for c in contexts:
                try:
                    c.close()
                except Exception:
                    pass

    # ---------- queue from the worker ----------
    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "log":
                    self.log_write(msg[1])
                    m = re.match(r"\[(.+?)\] saved file: (.+)", msg[1].strip())
                    if m and m.group(1) in self.label_to_n:
                        p = self.profiles[self.label_to_n[m.group(1)]]
                        name = Path(m.group(2)).name
                        p["file"] = name if p["file"] == "–" else f"{p['file']}, {name}"
                        self.update_row(self.label_to_n[m.group(1)])
                        self.update_stats()
                elif kind == "status":
                    self.set_status(msg[1], msg[2])
                elif kind == "chat":
                    self.profiles[msg[1]]["chat"] = msg[2]
                    self.update_row(msg[1])
                elif kind == "ready":
                    self.btn_finish.config(text=msg[1], state="normal")
                elif kind == "confirm":
                    msg[2]["ans"] = messagebox.askokcancel("Close Chrome?", msg[1])
                    msg[3].set()
                elif kind == "finished":
                    self.set_running(False)
                    if self.mode in ("login", "copy"):
                        for n, p in self.profiles.items():
                            if p["status"] in ("Log in now", "Copying"):
                                self.set_status(n, "Ready")
        except queue.Empty:
            pass
        self.after(150, self.poll)

    def on_close(self):
        self.save_settings()
        if self.running:
            if not messagebox.askyesno("Claude Continue", "Stop and close the app?"):
                return
            self.stop.set()
            self.finish.set()
            if self.worker:
                self.worker.join(timeout=8)
        self.destroy()


if __name__ == "__main__":
    try:
        App().mainloop()
    except SystemExit:
        pass
    except Exception:
        messagebox.showerror("Claude Continue", traceback.format_exc())
