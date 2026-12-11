#!/usr/bin/env python3
"""Desktop macro recorder + reroll tracker.

Records synthetic mouse/keyboard input and replays it, while logging reroll
attempts and Keep/Reroll decisions. No game memory reading, no anti-cheat
bypass, no process injection -- just ordinary input events.

USE AT YOUR OWN RISK: automating a game client can violate its Terms of Service.
"""
from __future__ import annotations

import csv
import ctypes
import json
import os
import queue
import sys
import threading
import time
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from pynput import keyboard, mouse

APP_TITLE = "Reroll Assistant (macro + tracker)"
VERSION = "0.1.0"
DEFAULT_TARGETS = "Tushan Xiaoyu, Minamoto Chiyo, Shalle, Ruby, Pei Pei, Cathbelle"
JP_CHECKLIST = (
    "JP client quick steps:\n"
    "1. Finish tutorial → claim mail / pre-registration rewards / codes\n"
    "2. Spend the beginner pulls on the recommended banner\n"
    "3. Check result against targets; mark KEEP or REROLL\n"
    "4. Do NOT bind the account until you decide to keep it\n"
    "5. Reset method (guest data / delete) was unconfirmed at launch — verify in-game"
)


def key_to_str(key) -> str:
    if isinstance(key, keyboard.KeyCode):
        if key.char is not None:
            return "char:" + key.char
        return "vk:" + str(key.vk)
    return key.name


def key_from_str(value: str):
    if value.startswith("char:"):
        return keyboard.KeyCode.from_char(value[5:])
    if value.startswith("vk:"):
        return keyboard.KeyCode.from_vk(int(value[3:]))
    return getattr(keyboard.Key, value)


class RerollAssistant:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(f"{APP_TITLE} v{VERSION}")
        root.geometry("960x680")
        root.minsize(820, 560)

        # --- state -------------------------------------------------------
        self.events: list[dict] = []
        self.events_lock = threading.Lock()
        self.events_dirty = False
        self.last_event_ts: float | None = None

        self.recording = False
        self.recording_pending = False
        self.countdown_left = 0

        self.playing = False          # playback scheduled or running
        self.loop_active = False      # worker actually replaying
        self.stop_event = threading.Event()
        self.speed = 1.0

        self.msg_queue: queue.Queue = queue.Queue()

        self.attempt = 0
        self.keeps = 0
        self.rerolls = 0
        self.attempt_start = time.monotonic()
        self.session_start = time.monotonic()

        self.mouse_ctl = mouse.Controller()
        self.key_ctl = keyboard.Controller()

        self._build_ui()

        # Always-on input listeners: callbacks ignore input unless recording.
        self.mouse_listener = mouse.Listener(
            on_click=self._on_mouse_click,
            on_scroll=self._on_mouse_scroll,
            on_move=self._on_mouse_move,
        )
        self.key_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
        )
        self.mouse_listener.start()
        self.key_listener.start()

        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = self.root
        main = ttk.Frame(root, padding=10)
        main.pack(fill="both", expand=True)

        head = ttk.Frame(main)
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(head, text=APP_TITLE, font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Label(
            head,
            text="  Synthetic input only • no memory reads or anti-cheat bypass • use at your own risk",
            foreground="#9a6700",
        ).pack(side="left")

        self.status_var = tk.StringVar(value="Ready. F9 = emergency stop / stop recording.")
        ttk.Label(main, textvariable=self.status_var, foreground="#0b5cab").pack(fill="x")

        nb = ttk.Notebook(main)
        nb.pack(fill="both", expand=True, pady=(8, 0))
        macro_tab = ttk.Frame(nb, padding=8)
        log_tab = ttk.Frame(nb, padding=8)
        nb.add(macro_tab, text="Macro recorder")
        nb.add(log_tab, text="Reroll log")

        self._build_macro_tab(macro_tab)
        self._build_log_tab(log_tab)

    def _build_macro_tab(self, parent):
        ctrl = ttk.LabelFrame(parent, text="Recording & playback", padding=8)
        ctrl.pack(fill="x")

        btn_row = ttk.Frame(ctrl)
        btn_row.pack(fill="x")
        self.rec_btn = ttk.Button(btn_row, text="Record macro", command=self.start_recording)
        self.rec_btn.pack(side="left", padx=(0, 4))
        ttk.Button(btn_row, text="Stop record (F9)", command=self.stop_recording).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Play once", command=lambda: self.start_playback(1)).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Start loop", command=lambda: self.start_playback(0)).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Stop loop (F9)", command=self.stop_playback).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Clear", command=self.clear_events).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Save…", command=self.save_macro).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Load…", command=self.load_macro).pack(side="left", padx=4)

        settings = ttk.Frame(ctrl)
        settings.pack(fill="x", pady=(8, 0))
        self.start_delay = tk.StringVar(value="3")
        self.repeat_var = tk.StringVar(value="10")
        self.loop_delay = tk.StringVar(value="800")
        self.speed_var = tk.StringVar(value="1.0")
        self.record_moves = tk.BooleanVar(value=False)

        def labeled(label, var, width=8):
            f = ttk.Frame(settings)
            f.pack(side="left", padx=(0, 14))
            ttk.Label(f, text=label).pack(side="left")
            ttk.Entry(f, textvariable=var, width=width).pack(side="left", padx=(4, 0))

        labeled("Start delay (s):", self.start_delay)
        labeled("Repeat (0=∞):", self.repeat_var)
        labeled("Between loops (ms):", self.loop_delay, 10)
        labeled("Speed ×:", self.speed_var, 6)
        ttk.Checkbutton(settings, text="Record mouse moves", variable=self.record_moves).pack(side="left")

        ttk.Label(
            ctrl,
            text="Tip: click Record, switch to your game window during the countdown, perform the steps, press F9 to stop.",
            foreground="#555",
        ).pack(anchor="w", pady=(6, 0))

        ev_frame = ttk.LabelFrame(parent, text="Recorded events", padding=8)
        ev_frame.pack(fill="both", expand=True, pady=(8, 0))
        cols = ("num", "delay", "action", "details")
        self.ev_tree = ttk.Treeview(ev_frame, columns=cols, show="headings", height=14)
        for c, text, width in zip(cols, ("#", "Delay (ms)", "Action", "Details"), (45, 95, 120, 520)):
            self.ev_tree.heading(c, text=text)
            self.ev_tree.column(c, width=width, anchor="w")
        ev_sb = ttk.Scrollbar(ev_frame, orient="vertical", command=self.ev_tree.yview)
        self.ev_tree.configure(yscrollcommand=ev_sb.set)
        self.ev_tree.pack(side="left", fill="both", expand=True)
        ev_sb.pack(side="right", fill="y")
        self.ev_tree.bind("<Delete>", lambda _e: self.delete_selected_event())

        ttk.Button(parent, text="Delete selected event (Del)", command=self.delete_selected_event).pack(anchor="w", pady=(4, 0))

    def _build_log_tab(self, parent):
        top = ttk.LabelFrame(parent, text="Targets", padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Wanted units (for your notes):").pack(anchor="w")
        self.targets_var = tk.StringVar(value=DEFAULT_TARGETS)
        ttk.Entry(top, textvariable=self.targets_var).pack(fill="x", pady=(4, 0))
        ttk.Label(top, text=JP_CHECKLIST, justify="left", foreground="#555").pack(anchor="w", pady=(6, 0))

        stats = ttk.LabelFrame(parent, text="Session", padding=8)
        stats.pack(fill="x", pady=(8, 0))
        self.attempt_var = tk.StringVar(value="0")
        self.elapsed_var = tk.StringVar(value="00:00")
        self.session_var = tk.StringVar(value="00:00")
        self.tally_var = tk.StringVar(value="Keep 0  •  Reroll 0")
        for label, var in (("Attempt #", self.attempt_var), ("This attempt", self.elapsed_var),
                           ("Session", self.session_var), ("Tally", self.tally_var)):
            f = ttk.Frame(stats)
            f.pack(side="left", padx=(0, 28))
            ttk.Label(f, text=label, foreground="#555").pack(anchor="w")
            ttk.Label(f, textvariable=var, font=("Segoe UI", 11, "bold")).pack(anchor="w")

        actions = ttk.Frame(parent)
        actions.pack(fill="x", pady=(8, 4))
        ttk.Button(actions, text="Next attempt", command=self.next_attempt).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="MARK KEEP", command=lambda: self.mark("KEEP")).pack(side="left", padx=6)
        ttk.Button(actions, text="MARK REROLL", command=lambda: self.mark("REROLL")).pack(side="left", padx=6)
        ttk.Button(actions, text="Undo last", command=self.undo_last).pack(side="left", padx=6)
        ttk.Button(actions, text="Export CSV…", command=self.export_csv).pack(side="left", padx=6)
        self.note_var = tk.StringVar()
        ttk.Entry(actions, textvariable=self.note_var, width=24).pack(side="left", padx=(12, 0))

        log_frame = ttk.LabelFrame(parent, text="Results", padding=8)
        log_frame.pack(fill="both", expand=True)
        cols = ("attempt", "time", "result", "note")
        self.log_tree = ttk.Treeview(log_frame, columns=cols, show="headings", height=14)
        for c, text, width in zip(cols, ("Attempt", "At", "Result", "Note"), (80, 90, 100, 600)):
            self.log_tree.heading(c, text=text)
            self.log_tree.column(c, width=width, anchor="w")
        sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_tree.yview)
        self.log_tree.configure(yscrollcommand=sb.set)
        self.log_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.log_tree.tag_configure("keep", foreground="#137333")
        self.log_tree.tag_configure("reroll", foreground="#b3261e")

    # ------------------------------------------------------------ status/poll
    def status(self, text: str):
        self.status_var.set(text)

    def _poll(self):
        # Drain worker messages.
        drained = False
        while True:
            try:
                kind, payload = self.msg_queue.get_nowait()
            except queue.Empty:
                break
            drained = True
            if kind == "attempt":
                self.next_attempt()
            elif kind == "error":
                self.status("Playback error: " + str(payload))
            elif kind == "done":
                self.status("Playback finished.")
        if drained:
            pass

        # Refresh labels.
        now = time.monotonic()
        self.attempt_var.set(str(self.attempt))
        self.elapsed_var.set(self._fmt(now - self.attempt_start))
        self.session_var.set(self._fmt(now - self.session_start))
        self.tally_var.set(f"Keep {self.keeps}  •  Reroll {self.rerolls}")

        if self.events_dirty:
            self._refresh_events()

        if self.recording:
            self.rec_btn.configure(text="● RECORDING")
        elif self.recording_pending:
            self.rec_btn.configure(text=f"Starting in {self.countdown_left}…")
        elif self.loop_active:
            self.rec_btn.configure(text="Loop running…")
        else:
            self.rec_btn.configure(text="Record macro")

        self.root.after(100, self._poll)

    @staticmethod
    def _fmt(seconds: float) -> str:
        seconds = max(0, int(seconds))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    # ------------------------------------------------------------- recording
    def _note_event(self, ev: dict):
        if not self.recording:
            return
        now = time.perf_counter()
        with self.events_lock:
            if self.last_event_ts is None:
                delay = 0
            else:
                delay = min(20000, int((now - self.last_event_ts) * 1000))
            self.last_event_ts = now
            ev["t"] = delay
            self.events.append(ev)
            self.events_dirty = True

    def _on_mouse_click(self, x, y, button, pressed):
        if pressed:
            self._note_event({"type": "click", "x": x, "y": y, "button": button.name})

    def _on_mouse_scroll(self, x, y, dx, dy):
        self._note_event({"type": "scroll", "dx": dx, "dy": dy})

    def _on_mouse_move(self, x, y):
        if self.record_moves.get():
            self._note_event({"type": "move", "x": x, "y": y})

    def _on_key_press(self, key):
        if key == keyboard.Key.f9:
            self.root.after(0, self._hotkey_action)
            return
        if self.recording:
            self._note_event({"type": "key_down", "key": key_to_str(key)})

    def _on_key_release(self, key):
        if key == keyboard.Key.f9:
            return
        if self.recording:
            self._note_event({"type": "key_up", "key": key_to_str(key)})

    def _hotkey_action(self):
        if self.recording or self.recording_pending:
            self.stop_recording()
        elif self.playing:
            self.stop_playback()

    def start_recording(self):
        if self.playing:
            messagebox.showwarning(APP_TITLE, "Stop playback before recording.")
            return
        if self.recording or self.recording_pending:
            return
        if not messagebox.askokcancel(APP_TITLE, "Clear the current macro and start a new recording?"):
            return
        with self.events_lock:
            self.events.clear()
            self.events_dirty = True
        self.recording_pending = True
        self.countdown_left = 3
        self.status("Recording in 3s — switch to your game window now. F9 cancels.")
        self.root.after(1000, self._record_countdown)

    def _record_countdown(self):
        if not self.recording_pending:
            return
        self.countdown_left -= 1
        if self.countdown_left > 0:
            self.status(f"Recording in {self.countdown_left}s — switch to your game window. F9 cancels.")
            self.root.after(1000, self._record_countdown)
        else:
            self._begin_capture()

    def _begin_capture(self):
        self.recording_pending = False
        self.recording = True
        self.last_event_ts = None
        self._minimize_window()
        self.status("RECORDING… perform your steps, then press F9 to stop.")

    def stop_recording(self):
        if self.recording_pending:
            self.recording_pending = False
            self.status("Recording cancelled.")
            return
        if not self.recording:
            return
        self.recording = False
        self._restore_window()
        with self.events_lock:
            count = len(self.events)
        self.status(f"Recording stopped — {count} events captured.")

    def _minimize_window(self):
        try:
            hwnd = int(self.root.winfo_id())
            ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        except Exception:
            pass

    def _restore_window(self):
        try:
            hwnd = int(self.root.winfo_id())
            ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            self.root.attributes("-topmost", True)
            self.root.after(400, lambda: self.root.attributes("-topmost", False))
        except Exception:
            pass

    # -------------------------------------------------------------- playback
    def start_playback(self, repeat: int):
        if self.playing:
            messagebox.showwarning(APP_TITLE, "Playback already running.")
            return
        with self.events_lock:
            if not self.events:
                messagebox.showinfo(APP_TITLE, "No events recorded yet.")
                return
            events = [dict(e) for e in self.events]
        try:
            self.speed = float(self.speed_var.get())
            if self.speed <= 0:
                raise ValueError
            start_delay = max(0.0, float(self.start_delay.get()))
            loop_delay = max(0.0, float(self.loop_delay.get()) / 1000.0)
            if repeat == 0:
                repeat = int(self.repeat_var.get())
                if repeat < 0:
                    raise ValueError
        except ValueError:
            messagebox.showerror(APP_TITLE, "Check numeric settings (speed > 0, repeat ≥ 0).")
            return

        self.stop_event.clear()
        self.playing = True
        self.status(f"Starting in {start_delay:g}s — focus the game window. F9 aborts.")
        self.root.after(int(start_delay * 1000), lambda: self._launch_worker(events, repeat, loop_delay))

    def _launch_worker(self, events, repeat, loop_delay):
        if not self.playing:
            return
        self.loop_active = True
        t = threading.Thread(target=self._playback_worker, args=(events, repeat, loop_delay), daemon=True)
        t.start()

    def _playback_worker(self, events, repeat, loop_delay):
        iteration = 0
        try:
            while not self.stop_event.is_set() and (repeat == 0 or iteration < repeat):
                for ev in events:
                    if self.stop_event.is_set():
                        break
                    delay = max(0.0, ev.get("t", 0) / 1000.0 / self.speed)
                    if not self._sleep_interruptible(delay):
                        break
                    self._execute_event(ev)
                if self.stop_event.is_set():
                    break
                iteration += 1
                self.msg_queue.put(("attempt",))
                if not self._sleep_interruptible(loop_delay):
                    break
        except Exception as exc:  # noqa: BLE001
            self.msg_queue.put(("error", repr(exc)))
        finally:
            self.loop_active = False
            self.playing = False
            self.msg_queue.put(("done", None))

    def _sleep_interruptible(self, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while True:
            if self.stop_event.is_set():
                return False
            remaining = end - time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(0.05, remaining))

    def _execute_event(self, ev: dict):
        typ = ev.get("type")
        if typ == "click":
            self.mouse_ctl.position = (int(ev["x"]), int(ev["y"]))
            self.mouse_ctl.click(getattr(mouse.Button, ev["button"]))
        elif typ == "key_down":
            self.key_ctl.press(key_from_str(ev["key"]))
        elif typ == "key_up":
            self.key_ctl.release(key_from_str(ev["key"]))
        elif typ == "scroll":
            self.mouse_ctl.scroll(int(ev.get("dx", 0)), int(ev.get("dy", 0)))
        elif typ == "move":
            self.mouse_ctl.position = (int(ev["x"]), int(ev["y"]))

    def stop_playback(self):
        if not self.playing:
            return
        self.stop_event.set()
        self.playing = False
        self.status("Stopping playback…")

    # ------------------------------------------------------------ event list
    def _refresh_events(self):
        self.ev_tree.delete(*self.ev_tree.get_children())
        with self.events_lock:
            snapshot = list(self.events)
            self.events_dirty = False
        for i, ev in enumerate(snapshot, 1):
            typ = ev.get("type", "?")
            if typ == "click":
                action = f"Click {ev['button']}"
                detail = f"x={ev['x']}, y={ev['y']}"
            elif typ in ("key_down", "key_up"):
                action = "Key down" if typ == "key_down" else "Key up"
                detail = ev["key"]
            elif typ == "scroll":
                action = "Scroll"
                detail = f"dx={ev.get('dx', 0)}, dy={ev.get('dy', 0)}"
            elif typ == "move":
                action = "Move"
                detail = f"x={ev['x']}, y={ev['y']}"
            else:
                action, detail = typ, ""
            self.ev_tree.insert("", "end", values=(i, ev.get("t", 0), action, detail))

    def delete_selected_event(self):
        sel = self.ev_tree.selection()
        if not sel:
            return
        idx = self.ev_tree.index(sel[0])
        with self.events_lock:
            if 0 <= idx < len(self.events):
                self.events.pop(idx)
                self.events_dirty = True
        self.status("Event deleted.")

    def clear_events(self):
        with self.events_lock:
            self.events.clear()
            self.events_dirty = True
        self.status("Macro cleared.")

    def save_macro(self):
        with self.events_lock:
            data = {"version": 1, "events": [dict(e) for e in self.events]}
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            self.status(f"Saved {len(data['events'])} events to {os.path.basename(path)}")
        except OSError as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def load_macro(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            events = data["events"]
            if not isinstance(events, list):
                raise ValueError("Invalid macro file")
            with self.events_lock:
                self.events = events
                self.events_dirty = True
            self.status(f"Loaded {len(events)} events from {os.path.basename(path)}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, str(exc))

    # ------------------------------------------------------------ reroll log
    def next_attempt(self):
        self.attempt += 1
        self.attempt_start = time.monotonic()

    def mark(self, result: str):
        delay = time.monotonic() - self.attempt_start
        note = self.note_var.get().strip()
        if result == "KEEP":
            self.keeps += 1
        else:
            self.rerolls += 1
        self.log_tree.insert(
            "", "end",
            values=(self.attempt, self._fmt(delay), result, note),
            tags=("keep" if result == "KEEP" else "reroll",),
        )
        self.note_var.set("")

    def undo_last(self):
        children = self.log_tree.get_children()
        if not children:
            return
        values = self.log_tree.item(children[-1], "values")
        self.log_tree.delete(children[-1])
        if values[2] == "KEEP":
            self.keeps = max(0, self.keeps - 1)
        else:
            self.rerolls = max(0, self.rerolls - 1)

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Attempt", "Elapsed", "Result", "Note", "Targets"])
                targets = self.targets_var.get()
                for child in self.log_tree.get_children():
                    row = list(self.log_tree.item(child, "values"))
                    w.writerow(row + [targets])
            self.status("Results exported to " + os.path.basename(path))
        except OSError as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    # ----------------------------------------------------------------- close
    def _on_close(self):
        self.stop_event.set()
        self.playing = False
        self.recording = False
        try:
            self.mouse_listener.stop()
            self.key_listener.stop()
        except Exception:
            pass
        self.root.destroy()


def selftest():
    assert key_to_str(keyboard.KeyCode.from_char("a")) == "char:a"
    assert key_from_str("char:a").char == "a"
    assert key_from_str("f9") == keyboard.Key.f9
    sample = [
        {"type": "click", "x": 100, "y": 200, "button": "left", "t": 0},
        {"type": "key_down", "key": "char:a", "t": 120},
        {"type": "key_up", "key": "char:a", "t": 40},
    ]
    for ev in sample:
        if ev["type"] in ("key_down", "key_up"):
            key_from_str(ev["key"])
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        root = tk.Tk()
        app = RerollAssistant(root)
        root.mainloop()
