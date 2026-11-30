"""Crane Operator - a native Tkinter learning game.

Run with ``python app.py``.  Run ``python app.py --validate`` for the checks
recorded in spec.md.
"""
from __future__ import annotations

import argparse
import math
import time
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, messagebox, simpledialog
from player_data import STATE_FIELDS, export_records, read_profiles, write_profiles


CHART = ((50, 20000), (75, 13000), (100, 9000), (125, 7000), (150, 5500))
LEVEL_TIME = 90.0
SPEED = 7.0


def capacity_at(radius: float) -> float:
    """Return linearly interpolated example capacity for a 50-150 ft radius."""
    radius = max(50.0, min(150.0, radius))
    for (r1, c1), (r2, c2) in zip(CHART, CHART[1:]):
        if radius <= r2:
            return c1 + (radius - r1) / (r2 - r1) * (c2 - c1)
    return CHART[-1][1]


@dataclass(frozen=True)
class Task:
    weight: int
    pickup_radius: float
    pickup_height: float
    target_radius: float
    target_height: float


LEVELS = (
    ("First Lift", "#e9f7fb", (Task(6000, 55, 11, 85, 17), Task(8000, 65, 11, 90, 18))),
    ("Busy Building", "#edf5fc", (Task(9000, 55, 11, 95, 19), Task(7000, 75, 11, 125, 22))),
    ("High-Rise Finish", "#f0effc", (Task(8200, 60, 11, 105, 22), Task(5000, 70, 11, 145, 24))),
    ("Windy Heights", "#e9f5ef", (Task(6500, 60, 11, 115, 26), Task(4800, 70, 11, 145, 28))),
    ("Two-Crane Tango", "#f7f0e7", (Task(5500, 55, 11, 120, 34), Task(4500, 65, 11, 140, 36))),
)


def validate() -> int:
    cases = ((74.9, 13028.0), (75.1, 12984.0), (100.0, 9000.0))
    ok = True
    for radius, expected in cases:
        actual = capacity_at(radius)
        passed = abs(actual - expected) < 0.51
        print(f"capacity({radius:g}) = {actual:.1f} lb; expected {expected:.1f} lb -> {'PASS' if passed else 'FAIL'}")
        ok &= passed
    property_ok = all(capacity_at(r) >= capacity_at(r + 1) for r in range(50, 150))
    print(f"monotonic capacity property -> {'PASS' if property_ok else 'FAIL'}")
    ok &= property_ok
    print("validation result: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


class CraneApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Crane Operator")
        root.geometry("1180x760")
        root.minsize(900, 650)
        root.configure(bg="#f3f7f9")
        self.mode = "title"
        self.level_index = 0
        self.task_index = 0
        self.radius = 55.0
        self.height = 20.0
        self.time_left = LEVEL_TIME
        self.score = 0
        self.carrying = False
        self.delivered = 0
        self.warning = False
        self.message = ""
        self.last_tick = time.monotonic()
        self.keys: set[str] = set()
        self.tip_progress = 0.0
        self.other_phase = 0.0
        self.swing_offset = 0.0
        self.swing_velocity = 0.0
        self.records = []
        self.peak_utilization = 0.0
        self.task_elapsed = 0.0
        self.failure_recorded = False
        self.profile_name = "Player 1"
        self.storage_ok = True
        try:
            self.profiles = read_profiles()
        except (OSError, ValueError, TypeError) as error:
            self.profiles = {}
            self.storage_ok = False
            messagebox.showerror("Could not load profiles", f"{error}\nExisting data will not be overwritten. Reports can still be exported.", parent=root)
        self.profiles.setdefault(self.profile_name, self.empty_profile())
        self.autosave_elapsed = 0.0
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<KeyPress>", self.key_down)
        root.bind("<KeyRelease>", self.key_up)
        self.draw()
        self.tick()

    @property
    def level(self):
        return LEVELS[self.level_index]

    @property
    def task(self):
        tasks = self.level[2]
        return tasks[self.task_index] if self.task_index < len(tasks) else None

    def _build(self):
        header = tk.Frame(self.root, bg="#f3f7f9")
        header.pack(fill="x", padx=24, pady=(18, 10))
        tk.Label(header, text="🏗  Crane Operator", font=("Arial", 24, "bold"), fg="#20354a", bg="#f3f7f9").pack(side="left")
        tk.Label(header, text="Plan the lift · watch your radius · make the delivery", fg="#64788a", bg="#f3f7f9", font=("Arial", 11)).pack(side="left", padx=14, pady=8)
        tk.Label(header, text="A crane-safety game", fg="#267657", bg="#eefaf3", padx=12, pady=5).pack(side="right")
        toolbar = tk.Frame(self.root, bg="#f3f7f9")
        toolbar.pack(fill="x", padx=24, pady=(0, 10))
        self.profile_label = tk.Label(toolbar, bg="#f3f7f9", fg="#20354a")
        self.profile_label.pack(side="left")
        for text, command in (("Player…", self.choose_player), ("New game", self.new_game),
                              ("Continue game", self.continue_game), ("Export CSV…", self.export_report)):
            tk.Button(toolbar, text=text, command=command).pack(side="left", padx=5)
        body = tk.Frame(self.root, bg="#f3f7f9")
        body.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        left = tk.Frame(body, bg="white", highlightbackground="#dce5eb", highlightthickness=1)
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        self.canvas = tk.Canvas(left, width=800, height=480, bg="#e9f7fb", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=8, pady=8)
        controls = tk.Frame(left, bg="white")
        controls.pack(fill="x", padx=14, pady=(2, 14))
        for text, key in (("←", "left"), ("→", "right"), ("↑", "up"), ("↓", "down")):
            b = tk.Button(controls, text=text, width=4, font=("Arial", 15, "bold"), command=lambda k=key: self.nudge(k), bg="#f5fafc", relief="flat")
            b.pack(side="left", padx=3)
        tk.Button(controls, text="Space · Pick up / drop", command=self.action, bg="#eaf5ee", fg="#286c4f", relief="flat", padx=12, pady=8).pack(side="left", padx=14)
        tk.Button(controls, text="Ⅱ Pause", command=self.pause, bg="#f5f8fa", relief="flat", padx=12, pady=8).pack(side="right")
        tk.Label(left, text="Hold a direction or use arrow keys. Match the highlighted pickup/drop point.", fg="#718392", bg="white", font=("Arial", 9)).pack(pady=(0, 12))
        side = tk.Frame(body, bg="#f3f7f9", width=310)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self.status = tk.Label(side, justify="left", anchor="nw", bg="white", fg="#20354a", padx=16, pady=16, font=("Arial", 11), relief="flat", wraplength=280)
        self.status.pack(fill="x")
        self.chart = tk.Canvas(side, height=250, bg="white", highlightbackground="#dce5eb", highlightthickness=1)
        self.chart.pack(fill="x", pady=14)
        self.feedback = tk.Label(side, text="", justify="left", wraplength=280, bg="#fff8e9", fg="#87530c", padx=12, pady=10)
        self.feedback.pack(fill="x")

    def key_down(self, event):
        if isinstance(event.widget, (tk.Entry, tk.Text)):
            return
        if event.keysym in ("Left", "Right", "Up", "Down"):
            self.keys.add(event.keysym.lower())
        elif event.keysym == "space":
            self.action()
        elif event.keysym == "Escape":
            self.pause()
        elif event.keysym == "Return" and self.mode in ("title", "paused", "won", "lost"):
            self.primary()

    def key_up(self, event):
        self.keys.discard(event.keysym.lower())

    def nudge(self, key):
        if self.mode != "playing": return
        if key == "left": self.radius -= 7
        if key == "right": self.radius += 7
        if key == "up": self.height += 7
        if key == "down": self.height -= 7
        self.radius = max(50, min(150, self.radius)); self.height = max(0, min(50, self.height))
        self.check_safety(); self.check_collision(); self.draw()

    def setup(self, index=0):
        self.level_index = index; self.task_index = 0; self.delivered = 0
        self.radius = self.level[2][0].pickup_radius; self.height = 20; self.time_left = LEVEL_TIME
        self.carrying = False; self.warning = False; self.tip_progress = 0; self.mode = "playing"; self.message = ""
        self.other_phase = 0.0
        self.swing_offset = self.swing_velocity = 0.0
        self.keys.clear()
        self.task_elapsed = self.peak_utilization = 0.0
        self.failure_recorded = False
        if index == 3:
            self.message = "Wind swings the load. Watch the box and time your drop!"
        elif index == 4:
            self.message = "Avoid the red suspended load. Pass above or below it, or wait for a gap."

    def primary(self):
        if self.mode == "title": self.new_game()
        elif self.mode == "paused": self.mode = "playing"
        elif self.mode == "won" and self.level_index < len(LEVELS) - 1: self.setup(self.level_index + 1)
        elif self.mode in ("won", "lost"): self.new_game()
        self.save_progress()
        self.draw()

    def pause(self):
        if self.mode == "playing": self.mode = "paused"; self.keys.clear()
        elif self.mode == "paused": self.mode = "playing"
        self.save_progress()
        self.draw()

    def check_safety(self):
        if not self.carrying or not self.task: return
        ratio = self.task.weight / capacity_at(self.radius)
        self.peak_utilization = max(self.peak_utilization, ratio * 100)
        if ratio > 1:
            self.mode = "lost"; self.message = "🚧 TIP-OVER: the load exceeded chart capacity."; self.keys.clear()
        else:
            self.warning = ratio >= .9

    def aligned(self, target_r, target_h, horizontal=5, vertical=4):
        return abs(self.radius - target_r) <= horizontal and abs(self.height - target_h) <= vertical

    def load_position(self):
        """Shared visible crate center for drawing, delivery, and collisions."""
        return self.sx(self.radius) + self.swing_offset, self.sy(self.height) + 15

    def other_load_position(self):
        return self.sx(108 + 18 * math.sin(self.other_phase * .65)), self.sy(26 + 7 * math.sin(self.other_phase * .9)) + 15

    def advance_environment(self, dt):
        if self.mode != "playing":
            return
        self.other_phase += dt
        if self.level_index == 3 and self.carrying:
            # A damped spring driven by repeatable gusts; offset is in pixels.
            force = 32 * math.sin(self.other_phase * 1.5)
            self.swing_velocity += (force - 2.2 * self.swing_offset - .7 * self.swing_velocity) * dt
            self.swing_offset += self.swing_velocity * dt
        else:
            self.swing_offset = self.swing_velocity = 0.0
        self.check_collision()

    def check_collision(self):
        if self.mode != "playing" or self.level_index != 4 or not self.carrying:
            return
        x, y = self.load_position()
        ox, oy = self.other_load_position()
        if abs(x - ox) < 50 and abs(y - oy) < 30:
            self.mode = "lost"
            self.warning = False
            self.message = "COLLISION! Your box hit the other crane's red load."
            self.keys.clear()

    def delivery_aligned(self):
        x, y = self.load_position()
        return (abs(x - self.sx(self.task.target_radius)) <= (16 if self.level_index == 3 else 27)
                and abs(y + 15 - (self.sy(self.task.target_height) + 34)) <= 8)

    def action(self):
        if self.mode != "playing" or not self.task: return
        self.check_collision()
        if self.mode != "playing":
            self.draw()
            return
        if not self.carrying:
            t = self.task
            if self.aligned(t.pickup_radius, t.pickup_height, 5, 5):
                self.carrying = True; self.warning = False; self.message = f"Attached {t.weight:,} lb load."
                self.swing_offset = self.swing_velocity = 0.0
                self.check_safety()
                self.check_collision()
            else: self.message = "Move the hook over the highlighted load and lower it."
        elif self.delivery_aligned():
            self.record_result("delivered", score=self.score + 100)
            self.score += 100; self.delivered += 1; self.task_index += 1; self.carrying = False; self.warning = False
            self.task_elapsed = self.peak_utilization = 0.0
            self.swing_offset = self.swing_velocity = 0.0
            if self.task is None: self.mode = "won"; self.message = "🎉 Site complete!"
            else: self.message = "Delivery made! Head to the next load."
        else: self.message = "Line up the load with the highlighted platform."
        self.save_progress()
        self.draw()

    def tick(self):
        now = time.monotonic(); dt = min(.1, now - self.last_tick); self.last_tick = now
        if self.mode == "playing":
            self.time_left = max(0, self.time_left - dt)
            self.task_elapsed += dt
            for key, direction in (("left", -1), ("right", 1)):
                if key in self.keys: self.radius += direction * SPEED * dt
            for key, direction in (("up", 1), ("down", -1)):
                if key in self.keys: self.height += direction * SPEED * dt
            self.radius = max(50, min(150, self.radius)); self.height = max(0, min(50, self.height)); self.check_safety()
            self.advance_environment(dt)
            if self.time_left <= 0 and self.mode == "playing": self.mode = "lost"; self.message = "⏱ TIME OUT: restart and try again."
        self.autosave_elapsed += dt
        if self.autosave_elapsed >= 5:
            self.autosave_elapsed = 0.0
            self.save_progress()
        self.draw(); self.root.after(50, self.tick)

    def draw(self):
        if self.mode == "lost" and not self.failure_recorded:
            reason = "collision" if "COLLISION" in self.message else "tip-over" if "TIP-OVER" in self.message else "timeout"
            self.record_result(reason)
            self.failure_recorded = True
            self.save_progress()
        self.draw_scene(); self.draw_chart(); self.update_status()

    @staticmethod
    def empty_profile():
        return {"best_score": 0, "completed_sites": [], "saved_game": None}

    def record_result(self, result, score=None):
        if not self.task:
            return
        self.records.append(dict(player=self.profile_name, site=self.level_index + 1,
                                 load=self.task_index + 1, weight_lb=self.task.weight, result=result,
                                 delivery_time_s=round(self.task_elapsed, 2) if result == "delivered" else "",
                                 site_elapsed_s=round(LEVEL_TIME - self.time_left, 2),
                                 peak_utilization_percent=round(self.peak_utilization, 2),
                                 score=self.score if score is None else score))

    def save_progress(self):
        if not self.storage_ok:
            return
        profile = self.profiles[self.profile_name]
        profile["best_score"] = max(profile["best_score"], self.score)
        if self.mode == "won" and self.level_index + 1 not in profile["completed_sites"]:
            profile["completed_sites"].append(self.level_index + 1)
        if self.mode != "title":
            # Copy mutable report rows so a new run cannot alter the saved run.
            profile["saved_game"] = {key: getattr(self, key) for key in STATE_FIELDS}
            profile["saved_game"]["records"] = [dict(row) for row in self.records]
        try:
            write_profiles(self.profiles)
        except (OSError, ValueError) as error:
            self.storage_ok = False
            messagebox.showerror("Could not save progress", str(error), parent=self.root)

    def new_game(self):
        if self.mode in ("playing", "paused"):
            self.pause_for_dialog()
            if not messagebox.askyesno("New game", "Replace this run with a new game? Your best score and completed sites are kept.", parent=self.root):
                return
        self.records = []
        self.score = 0
        self.setup(0)
        self.save_progress()
        self.draw()

    def pause_for_dialog(self):
        if self.mode == "playing":
            self.mode = "paused"
        self.keys.clear()

    def continue_game(self):
        saved = self.profiles[self.profile_name]["saved_game"]
        if not saved:
            messagebox.showinfo("Continue game", "No saved game for this player yet.", parent=self.root)
            return
        for key in STATE_FIELDS:
            setattr(self, key, [dict(row) for row in saved[key]] if key == "records" else saved[key])
        if self.mode == "playing":
            self.mode = "paused"
        self.keys.clear()
        self.last_tick = time.monotonic()
        self.draw()

    def choose_player(self):
        self.pause_for_dialog()
        self.save_progress()
        name = simpledialog.askstring("Player profile", "Enter an existing or new player name.\nPlayers: " + ", ".join(self.profiles), parent=self.root)
        if name is None or not name.strip():
            return
        name = name.strip()[:40]
        if any(character in name for character in "=+-@\r\n\t"):
            messagebox.showerror("Player name", "Use letters, numbers, and spaces in player names.", parent=self.root)
            return
        self.profile_name = name
        self.profiles.setdefault(name, self.empty_profile())
        self.records = []
        self.score = 0
        self.setup(0)
        self.mode = "title"
        self.save_progress()
        self.draw()

    def export_report(self):
        self.pause_for_dialog()
        if not self.records:
            messagebox.showinfo("Performance report", "Deliver a load or finish a game to create report rows.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="Save performance report", defaultextension=".csv",
                                          initialfile="crane_performance.csv", filetypes=[("CSV spreadsheet", "*.csv")])
        if path:
            try:
                export_records(path, self.records)
            except OSError as error:
                messagebox.showerror("Export failed", str(error), parent=self.root)
            else:
                messagebox.showinfo("Report saved", f"Saved {len(self.records)} result rows.", parent=self.root)

    def close(self):
        self.save_progress()
        self.root.destroy()

    def sx(self, radius): return 90 + (radius - 50) * 5.3
    def sy(self, height): return 420 - height * 6

    def draw_scene(self):
        c = self.canvas; c.delete("all"); w = max(600, c.winfo_width()); h = max(400, c.winfo_height())
        c.create_rectangle(0, 0, w, h, fill=self.level[1], outline="")
        c.create_oval(45, 35, 150, 78, fill="white", outline=""); c.create_oval(125, 20, 220, 78, fill="white", outline="")
        ground = h - 55; c.create_rectangle(0, ground, w, h, fill="#d6e4d0", outline="")
        if self.level_index == 4:
            ox, oy = self.other_load_position()
            base_x = self.sx(150) + 30
            c.create_rectangle(base_x - 10, 65, base_x + 10, ground, fill="#ba6666", outline="#8b3535", width=2)
            for y in range(85, ground - 20, 32):
                c.create_line(base_x - 10, y, base_x + 10, y + 32, fill="#fce2df", width=2)
            c.create_line(self.sx(80), 65, base_x + 15, 65, fill="#ba6666", width=8)
            c.create_rectangle(ox - 12, 57, ox + 12, 73, fill="#8b3535", outline="")
            c.create_line(ox, 73, ox, oy - 15, fill="#8b3535", width=3)
            c.create_rectangle(ox - 25, oy - 15, ox + 25, oy + 15, fill="#d94f4f", outline="#8b3535", width=2)
            c.create_text(ox, oy, text="STOP", fill="white", font=("Arial", 9, "bold"))
        tower_x = self.sx(50); c.create_rectangle(tower_x - 18, 110, tower_x + 18, ground, fill="#2879a8", outline="#185a80", width=3)
        for y in range(130, ground, 35): c.create_line(tower_x - 18, y, tower_x + 18, y + 35, fill="white", width=2); c.create_line(tower_x + 18, y, tower_x - 18, y + 35, fill="white", width=2)
        c.create_line(tower_x, 110, self.sx(150), 110, fill="#2879a8", width=9); c.create_line(tower_x, 95, tower_x, 130, fill="#185a80", width=5)
        t = self.task
        if t:
            px, py = self.sx(t.pickup_radius), self.sy(t.pickup_height) + 14
            tx, ty = self.sx(t.target_radius), self.sy(t.target_height) + 14
            c.create_rectangle(tx - 42, ty + 20, tx + 42, ty + 32, fill="#b8c4ce", outline="#526d80", width=2)
            c.create_text(tx, ty + 44, text="DROP", fill="#526d80", font=("Arial", 9, "bold"))
            if not self.carrying:
                self.crate(c, px, py, t.weight, "#e58b24", True)
            else:
                # A carried load stays attached to the visible hook. It only
                # moves to the platform after the player presses Space while
                # aligned with the delivery point.
                self.crate(c, *self.load_position(), t.weight, "#e58b24", False)
            if not self.carrying: c.create_text(px, py - 28, text="PICK UP", fill="#286c4f", font=("Arial", 9, "bold"))
        trolley_x = self.sx(self.radius); hook_y = self.sy(self.height)
        hook_x = trolley_x + (self.swing_offset if self.carrying else 0)
        c.create_rectangle(trolley_x - 14, 100, trolley_x + 14, 120, fill="#e58b24", outline="#a85d14", width=2); c.create_line(trolley_x, 120, hook_x, hook_y, fill="#334e5f", width=3)
        c.create_arc(hook_x - 8, hook_y - 5, hook_x + 8, hook_y + 12, start=180, extent=180, style="arc", outline="#334e5f", width=3)
        if self.level_index == 3 and self.carrying: c.create_text(w - 105, 34, text="STRONG WIND →", fill="#397f94", font=("Arial", 10, "bold"))
        if self.level_index == 4: c.create_text(w - 110, 65, text="RED LOAD = HAZARD", fill="#b33f3f", font=("Arial", 9, "bold"))
        if self.mode != "playing":
            c.create_rectangle(0, 0, w, h, fill="#15344d", stipple="gray50", outline="")
            titles = {"title": ("Crane Operator", "Move loads to the marked platforms.\nWatch the load chart."), "paused": ("Game paused", "Your timer is stopped."), "won": ("Site complete!", self.message), "lost": ("Lift ended", self.message)}
            title, sub = titles.get(self.mode, ("Crane Operator", "")); c.create_text(w/2, h/2 - 40, text=title, fill="white", font=("Arial", 28, "bold")); c.create_text(w/2, h/2 + 8, text=sub, fill="white", font=("Arial", 13), justify="center"); c.create_text(w/2, h/2 + 65, text="Press Enter to continue", fill="#d9edf5", font=("Arial", 12, "bold"))

    def crate(self, c, x, y, weight, color, stripe):
        c.create_rectangle(x - 25, y - 15, x + 25, y + 15, fill="#f1c979", outline="#b87b2e", width=2); c.create_rectangle(x - 19, y - 10, x - 13, y + 10, fill=color, outline=""); c.create_rectangle(x + 13, y - 10, x + 19, y + 10, fill=color, outline=""); c.create_text(x, y + 27, text=f"{weight:,} lb", fill="#5d513d", font=("Arial", 9, "bold"))

    def draw_chart(self):
        c = self.chart; c.delete("all"); w = max(250, c.winfo_width()); h = 250; left, right, top, bottom = 42, 12, 18, 36
        def x(r): return left + (r - 50) / 100 * (w - left - right)
        def y(v): return top + (1 - v / 22000) * (h - top - bottom)
        c.create_text(10, 10, text="lb", anchor="w", fill="#64788a", font=("Arial", 8)); c.create_line(left, top, left, h-bottom, fill="#a9bac5"); c.create_line(left, h-bottom, w-right, h-bottom, fill="#a9bac5")
        points = [(x(r), y(cap)) for r, cap in CHART]; c.create_line(*[p for xy in points for p in xy], fill="#238363", width=3, smooth=True)
        for r, cap in CHART: c.create_oval(x(r)-3, y(cap)-3, x(r)+3, y(cap)+3, fill="#238363", outline="")
        cx, cy = x(self.radius), y(capacity_at(self.radius)); c.create_line(cx, top, cx, h-bottom, fill="#e58b24", dash=(3, 3)); c.create_oval(cx-5, cy-5, cx+5, cy+5, fill="#e58b24", outline="white", width=2)
        if self.carrying and self.task: c.create_oval(cx-5, y(self.task.weight)-5, cx+5, y(self.task.weight)+5, fill="#c94d4d", outline="white", width=2)
        for r in (50, 75, 100, 125, 150): c.create_text(x(r), h-18, text=str(r), fill="#64788a", font=("Arial", 8))

    def update_status(self):
        profile = self.profiles[self.profile_name]
        self.profile_label.config(text=f"{self.profile_name} · Best: {profile['best_score']} · Sites: {len(profile['completed_sites'])}/5")
        t = self.task; cap = capacity_at(self.radius); util = (t.weight / cap * 100) if self.carrying and t else None
        load = f"{t.weight:,} lb" if t else "—"; state = "NEAR LIMIT" if self.warning else ("CARRYING" if self.carrying else ("COMPLETE" if not t else "WAITING"))
        utilization_text = f"{util:.0f}%" if util is not None else "—"
        self.status.config(text=f"LIVE DASHBOARD\n\nTime left     {max(0, math.ceil(self.time_left)):02d}s\nScore        {self.score}\nRadius       {self.radius:.1f} ft\nHook height  {self.height:.1f} ft\nLoad weight  {load}\nCapacity     {cap:,.0f} lb\nUtilization  {utilization_text}\nLoad state   {state}\n\nSITE {self.level_index+1} · {self.level[0]}\nProgress     {self.delivered} / 2 loads")
        if self.warning: self.feedback.config(text=f"⚠ WARNING: {t.weight:,} lb is {util:.0f}% of capacity ({cap:,.0f} lb).")
        else: self.feedback.config(text=self.message or "Example chart only — never use it for real equipment.", bg="#fff8e9" if self.message else "white")


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--validate", action="store_true"); args = parser.parse_args()
    if args.validate: raise SystemExit(validate())
    root = tk.Tk(); CraneApp(root); root.mainloop()


if __name__ == "__main__": main()
