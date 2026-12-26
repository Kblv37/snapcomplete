"""On-demand settings editor; its Tk thread exits when the window is closed."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

if __package__:
    from .constants import APP_NAME, APP_VERSION
    from .updater import check_for_update
else:
    from constants import APP_NAME, APP_VERSION
    from updater import check_for_update

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]


def set_start_with_windows(enabled: bool):
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise RuntimeError("APPDATA is not available")
    startup = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    shortcut = startup / f"{APP_NAME}.lnk"
    if not enabled:
        try:
            shortcut.unlink()
        except FileNotFoundError:
            pass
        return
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        raise FileNotFoundError(f"pythonw.exe not found: {pythonw}")
    script = ROOT / "src" / "main.py"

    def psquote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    args = '"' + str(script) + '"'
    command = (
        "$shell=New-Object -ComObject WScript.Shell;"
        f"$link=$shell.CreateShortcut({psquote(str(shortcut))});"
        f"$link.TargetPath={psquote(str(pythonw))};"
        f"$link.Arguments={psquote(args)};"
        f"$link.WorkingDirectory={psquote(str(ROOT))};"
        "$link.WindowStyle=7;$link.Save()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", command],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
    )


class SettingsWindow:
    def __init__(self, config, predictor=None, on_reload=None):
        self.config = config
        self.predictor = predictor
        self.on_reload = on_reload
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def open(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="autocomplete-settings", daemon=True)
            self._thread.start()

    def _run(self):
        try:
            import tkinter as tk
            from tkinter import colorchooser, messagebox, ttk

            initial = self.config.snapshot()
            root = tk.Tk()
            root.title(f"{APP_NAME} v{APP_VERSION} Settings")
            root.geometry("640x760")
            root.minsize(560, 620)
            root.attributes("-topmost", True)
            root.protocol("WM_DELETE_WINDOW", root.destroy)
            root.columnconfigure(0, weight=1)
            root.rowconfigure(0, weight=1)

            notebook = ttk.Notebook(root)
            notebook.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
            general = ttk.Frame(notebook, padding=12)
            snippets_tab = ttk.Frame(notebook, padding=12)
            dictionary_tab = ttk.Frame(notebook, padding=12)
            notebook.add(general, text="General & Overlay")
            notebook.add(snippets_tab, text="Snippets")
            notebook.add(dictionary_tab, text="Dictionary")
            general.columnconfigure(1, weight=1)
            row = 0

            def checkbox(parent, label, value):
                variable = tk.BooleanVar(value=value)
                ttk.Checkbutton(parent, text=label, variable=variable).grid(
                    row=next_row(), column=0, columnspan=2, sticky="w", pady=2)
                return variable

            def next_row():
                nonlocal row
                current = row
                row += 1
                return current

            def choice(parent, label, value, options):
                current = next_row()
                ttk.Label(parent, text=label).grid(row=current, column=0, sticky="w", padx=(0, 10), pady=3)
                variable = tk.StringVar(value=value)
                ttk.Combobox(parent, textvariable=variable, values=options, state="readonly").grid(
                    row=current, column=1, sticky="ew", pady=3)
                return variable

            def number(parent, label, value, low, high):
                current = next_row()
                ttk.Label(parent, text=label).grid(row=current, column=0, sticky="w", padx=(0, 10), pady=3)
                variable = tk.IntVar(value=value)
                ttk.Spinbox(parent, from_=low, to=high, textvariable=variable, width=10).grid(
                    row=current, column=1, sticky="w", pady=3)
                return variable

            append_space = checkbox(general, "Append space after Tab", initial["append_space_on_accept"])
            start_windows = checkbox(general, "Start with Windows", initial.get("start_with_windows", False))
            startup_updates = checkbox(general, "Check for updates on startup", initial.get("check_updates_on_startup", True))
            corner = choice(general, "Fallback position", initial["fallback_corner"],
                            ("bottom-left", "bottom-right", "top-left", "top-right", "mouse"))
            display = choice(general, "Overlay display", initial["display_mode"], ("full", "suffix"))
            show_hint = checkbox(general, "Show [Tab] hint", initial["show_tab_hint"])
            debounce = number(general, "Debounce (ms)", initial["debounce_ms"], 30, 2000)
            min_commits = number(general, "Unknown word commits to learn", initial["min_word_commits"], 1, 20)
            use_ngrams = checkbox(general, "Learn and use phrase context", initial["use_ngrams"])
            max_suggestions = number(general, "Maximum suggestions", initial.get("max_suggestions", 3), 1, 3)

            version_row = next_row()
            ttk.Label(general, text=f"Current version: v{APP_VERSION}").grid(
                row=version_row, column=0, sticky="w", pady=3)
            update_status = tk.StringVar(value="")
            ttk.Label(general, textvariable=update_status).grid(row=version_row, column=1, sticky="w", pady=3)
            release_url = {"value": None}
            update_buttons = ttk.Frame(general)
            update_buttons.grid(row=next_row(), column=0, columnspan=2, sticky="w", pady=(0, 4))
            release_button = ttk.Button(update_buttons, text="Open release page", state="disabled")
            release_button.pack(side="left", padx=(0, 6))
            check_button = ttk.Button(update_buttons, text="Check for updates")
            check_button.pack(side="left")

            def open_release_page():
                if release_url["value"]:
                    import webbrowser
                    webbrowser.open(release_url["value"])

            release_button.configure(command=open_release_page)

            def check_updates():
                check_button.configure(state="disabled")
                update_status.set("Checking...")

                def check_in_background():
                    release = check_for_update()

                    def show_result():
                        check_button.configure(state="normal")
                        if release is None:
                            update_status.set("Check failed")
                            release_button.configure(state="disabled")
                        elif release.get("update_available"):
                            release_url["value"] = release.get("html_url")
                            update_status.set(f"Update available: v{release['version']}")
                            release_button.configure(state="normal")
                        else:
                            update_status.set("Up to date")
                            release_url["value"] = release.get("html_url")
                            release_button.configure(state="normal" if release_url["value"] else "disabled")

                    try:
                        root.after(0, show_result)
                    except (tk.TclError, RuntimeError):
                        pass

                threading.Thread(target=check_in_background, name="snapcomplete-update-check", daemon=True).start()

            check_button.configure(command=check_updates)

            current = next_row()
            ttk.Label(general, text="Overlay opacity").grid(row=current, column=0, sticky="w", pady=3)
            opacity = tk.DoubleVar(value=initial["overlay_opacity"])
            ttk.Scale(general, from_=0.2, to=1.0, variable=opacity, orient="horizontal").grid(
                row=current, column=1, sticky="ew", pady=3)
            font_size = number(general, "Font size", initial["font_size"], 9, 28)
            padding_x = number(general, "Horizontal padding (px)", initial["padding_x"], 0, 60)
            padding_y = number(general, "Vertical padding (px)", initial["padding_y"], 0, 40)
            border_enabled = checkbox(general, "Draw overlay border", initial["border_enabled"])
            border_width = number(general, "Border width (px)", initial["border_width"], 0, 4)
            color_vars = {}
            for label, key in (("Border color", "border_color"), ("Background color", "bg_color"),
                               ("Text color", "text_color")):
                current = next_row()
                ttk.Label(general, text=label).grid(row=current, column=0, sticky="w", pady=3)
                variable = tk.StringVar(value=initial[key])
                color_vars[key] = variable
                ttk.Entry(general, textvariable=variable, width=14).grid(row=current, column=1, sticky="w")
                ttk.Button(general, text="Choose…", command=lambda v=variable: choose_color(v)).grid(
                    row=current, column=1, sticky="e")

            current = next_row()
            ttk.Label(general, text="Blocked process names, one per line").grid(
                row=current, column=0, columnspan=2, sticky="w", pady=(8, 2))
            blacklist = tk.Text(general, height=4, wrap="none")
            blacklist.grid(row=next_row(), column=0, columnspan=2, sticky="ew")
            blacklist.insert("1.0", "\n".join(initial["blacklist"]))

            snippets = dict(initial.get("snippets", {}))
            snippets_tab.columnconfigure(1, weight=1)
            snippets_tab.rowconfigure(1, weight=1)
            ttk.Label(snippets_tab, text="Trigger").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
            trigger_var = tk.StringVar()
            ttk.Entry(snippets_tab, textvariable=trigger_var).grid(row=0, column=1, sticky="ew", pady=3)
            ttk.Label(snippets_tab, text="Expansion").grid(row=1, column=0, sticky="nw", padx=(0, 8), pady=3)
            expansion_var = tk.StringVar()
            ttk.Entry(snippets_tab, textvariable=expansion_var).grid(row=1, column=1, sticky="ew", pady=3)
            snippet_list = tk.Listbox(snippets_tab, height=18)
            snippet_list.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=8)
            snippet_status = tk.StringVar(value="Select an item to edit it. Save applies changes immediately.")
            ttk.Label(snippets_tab, textvariable=snippet_status).grid(row=3, column=0, columnspan=2, sticky="w")
            snippet_buttons = ttk.Frame(snippets_tab)
            snippet_buttons.grid(row=4, column=0, columnspan=2, sticky="w", pady=6)

            def refresh_snippets(select_trigger=None):
                snippet_list.delete(0, "end")
                ordered = sorted(snippets.items())
                for key, value in ordered:
                    snippet_list.insert("end", f"{key}    →    {value}")
                if select_trigger is not None:
                    for index, (key, _) in enumerate(ordered):
                        if key == select_trigger:
                            snippet_list.selection_set(index)
                            break

            def select_snippet(_event=None):
                selection = snippet_list.curselection()
                if selection:
                    key = sorted(snippets)[selection[0]]
                    trigger_var.set(key)
                    expansion_var.set(snippets[key])

            def save_snippet():
                trigger = trigger_var.get().strip()
                expansion = expansion_var.get()
                if not trigger:
                    snippet_status.set("Enter a trigger first")
                    return
                snippets[trigger] = expansion
                refresh_snippets(trigger)
                snippet_status.set("Snippet staged; press Save to persist")

            def delete_snippet():
                selection = snippet_list.curselection()
                if not selection:
                    return
                key = sorted(snippets)[selection[0]]
                snippets.pop(key, None)
                trigger_var.set("")
                expansion_var.set("")
                refresh_snippets()

            snippet_list.bind("<<ListboxSelect>>", select_snippet)
            ttk.Button(snippet_buttons, text="Add / Update", command=save_snippet).pack(side="left", padx=(0, 6))
            ttk.Button(snippet_buttons, text="Delete", command=delete_snippet).pack(side="left")
            refresh_snippets()

            dictionary_tab.columnconfigure(0, weight=1)
            dictionary_tab.rowconfigure(1, weight=1)
            search_var = tk.StringVar()
            ttk.Label(dictionary_tab, text="Search personal dictionary").grid(row=0, column=0, sticky="w")
            ttk.Entry(dictionary_tab, textvariable=search_var).grid(row=0, column=0, sticky="e", padx=(150, 0))
            dictionary = ttk.Treeview(dictionary_tab, columns=("word", "count"), show="headings", height=18)
            dictionary.heading("word", text="Word")
            dictionary.heading("count", text="Count")
            dictionary.column("word", width=340)
            dictionary.column("count", width=80, anchor="center")
            dictionary.grid(row=1, column=0, sticky="nsew", pady=8)
            word_var = tk.StringVar()
            ttk.Entry(dictionary_tab, textvariable=word_var).grid(row=2, column=0, sticky="ew", pady=(0, 6))
            dict_buttons = ttk.Frame(dictionary_tab)
            dict_buttons.grid(row=3, column=0, sticky="w")
            dict_status = tk.StringVar(value="Changes are saved immediately")
            ttk.Label(dictionary_tab, textvariable=dict_status).grid(row=4, column=0, sticky="w", pady=6)

            def refresh_dictionary(*_args):
                dictionary.delete(*dictionary.get_children())
                if self.predictor is None:
                    return
                with self.predictor._lock:
                    entries = list(self.predictor.user_words.values())
                query = search_var.get().casefold()
                for word, count in sorted(entries, key=lambda item: (-item[1], item[0].casefold())):
                    if query in word.casefold():
                        dictionary.insert("", "end", values=(word, count))

            def add_word():
                if self.predictor is None or not self.predictor.add_custom_word(word_var.get()):
                    dict_status.set("Enter a valid word (at least 3 letters)")
                    return
                word_var.set("")
                refresh_dictionary()
                if self.on_reload:
                    self.on_reload()
                dict_status.set("Word saved")

            def delete_word():
                selection = dictionary.selection()
                if not selection or self.predictor is None:
                    return
                word = dictionary.item(selection[0], "values")[0]
                self.predictor.delete_user_word(word)
                refresh_dictionary()
                if self.on_reload:
                    self.on_reload()
                dict_status.set("Word deleted")

            def reload_data():
                if self.on_reload:
                    self.on_reload()
                elif self.predictor is not None:
                    self.predictor.reload()
                refresh_dictionary()
                dict_status.set("Dictionaries reloaded")

            ttk.Button(dict_buttons, text="Add word", command=add_word).pack(side="left", padx=(0, 6))
            ttk.Button(dict_buttons, text="Delete selected", command=delete_word).pack(side="left", padx=(0, 6))
            ttk.Button(dict_buttons, text="Reload", command=reload_data).pack(side="left")
            search_var.trace_add("write", refresh_dictionary)
            refresh_dictionary()

            footer = ttk.Frame(root, padding=(10, 0, 10, 10))
            footer.grid(row=1, column=0, sticky="ew")
            status = tk.StringVar(value="")
            ttk.Label(footer, textvariable=status).pack(side="left")

            def choose_color(variable):
                chosen = colorchooser.askcolor(color=variable.get(), parent=root)[1]
                if chosen:
                    variable.set(chosen.upper())

            def save_all():
                try:
                    startup_enabled = bool(start_windows.get())
                    if startup_enabled != bool(self.config.get("start_with_windows", False)):
                        set_start_with_windows(startup_enabled)
                    updated = {
                        "append_space_on_accept": append_space.get(),
                        "start_with_windows": startup_enabled,
                        "check_updates_on_startup": startup_updates.get(),
                        "fallback_corner": corner.get(),
                        "display_mode": display.get(),
                        "show_tab_hint": show_hint.get(),
                        "debounce_ms": debounce.get(),
                        "min_word_commits": min_commits.get(),
                        "use_ngrams": use_ngrams.get(),
                        "max_suggestions": max_suggestions.get(),
                        "overlay_opacity": opacity.get(),
                        "font_size": font_size.get(),
                        "padding_x": padding_x.get(),
                        "padding_y": padding_y.get(),
                        "border_enabled": border_enabled.get(),
                        "border_width": border_width.get(),
                        "blacklist": blacklist.get("1.0", "end").splitlines(),
                        "snippets": snippets,
                    }
                    updated.update({key: variable.get() for key, variable in color_vars.items()})
                    self.config.update(updated)
                    status.set("Saved and applied")
                except (tk.TclError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    messagebox.showerror("Settings not saved", str(exc), parent=root)

            ttk.Button(footer, text="Save", command=save_all).pack(side="right")
            root.deiconify()
            root.lift()
            root.focus_force()
            root.mainloop()
        except Exception:
            log.exception("Settings window failed")
