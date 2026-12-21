"""SoloDeck's desktop results and win messages."""

import subprocess
import sys
import tkinter as tk


def animations_enabled():
    """Read the desktop motion preference once, with a manual override in Appearance."""
    try:
        if sys.platform == "win32":
            import ctypes
            enabled = ctypes.c_int()
            # SPI_GETCLIENTAREAANIMATION
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
                return bool(enabled.value)
            return True
        if sys.platform == "darwin":
            command = ["defaults", "read", "com.apple.universalaccess", "reduceMotion"]
            disabled = "1"
        else:
            command = ["gsettings", "get", "org.gnome.desktop.interface", "enable-animations"]
            disabled = "false"
        value = subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL, timeout=1)
        return value.strip() != disabled
    except (OSError, subprocess.SubprocessError):
        return True


def duration(seconds):
    return "—" if seconds is None else f"{seconds // 60}:{seconds % 60:02d}"


def victory_lines(title, victory):
    if not victory:
        return ["Deal complete!"]
    streak, previous = victory["streak"], victory["previous_best"]
    lines = [f"A new winning streak in {title}!" if streak == 1
             else f"{streak} wins in a row in {title}!"]
    for threshold, message in [(20, "An extraordinary run. Take a bow!"),
                               (10, "Double digits! That takes real consistency."),
                               (5, "You’re on a roll. Keep it going!"),
                               (3, "You’ve got momentum!")]:
        if streak >= threshold:
            lines.append(message)
            break
    if streak > previous:
        lines.append("Your first win in this mode!" if previous == 0
                     else f"New personal best! You beat your longest streak of {previous}.")
    elif streak > 1 and streak == previous:
        lines.append("You matched your longest winning streak!")
    return lines


def show_statistics(root, data):
    window = tk.Toplevel(root, bg="#102923")
    window.title("SoloDeck · Statistics")
    window.transient(root)
    window.bind("<Escape>", lambda event: window.destroy())
    summaries = [("All games", data["overall"])]
    summaries.extend((game["title"], game["summary"]) for game in data["games"])
    selected = tk.StringVar(master=window, value=summaries[0][0])
    panels = {}
    def select(name):
        panels[name].tkraise()

    picker = tk.OptionMenu(window, selected, *(name for name, _ in summaries), command=select)
    picker.grid(row=0, column=0, padx=12, pady=10, sticky="ew")
    for title, stats in summaries:
        panel = tk.Frame(window, bg="#234a3d", padx=18, pady=10)
        panel.grid(row=1, column=0, sticky="nsew", padx=6, pady=6)
        panels[title] = panel
        panel.columnconfigure(0, weight=1)
        tk.Label(panel, text=title, bg=panel["bg"], fg="#f8f4e9",
                 font=("DejaVu Sans", 12, "bold")).grid(row=0, columnspan=2, sticky="w")
        rows = [
            ("Win rate", f"{stats['win_percent']:.1f}%"),
            ("Played", stats["played"]), ("Won", stats["won"]),
            ("Abandoned", stats["abandoned"]), ("Current streak", stats["current_streak"]),
            ("Longest streak", stats["longest_streak"]),
            ("Best time", duration(stats["best_seconds"])),
            ("Fewest moves", stats["best_moves"] if stats["best_moves"] is not None else "—"),
            ("Total time", duration(stats["total_seconds"])),
        ]
        for row, (label, value) in enumerate(rows, 1):
            tk.Label(panel, text=label, bg=panel["bg"], fg="#d2ded0").grid(
                row=row, column=0, sticky="w", padx=(0, 36))
            tk.Label(panel, text=value, bg=panel["bg"], fg="#e6c68b").grid(
                row=row, column=1, sticky="e")
    select(selected.get())
    tk.Button(window, text="Close", command=window.destroy).grid(
        row=2, pady=8)
    window.grab_set()
