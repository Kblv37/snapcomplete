"""On-demand settings editor; its Tk thread exits when the window is closed."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

if __package__:
    from .constants import APP_NAME, APP_VERSION, asset_path
    from .updater import check_for_update
else:
    from constants import APP_NAME, APP_VERSION, asset_path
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
    if getattr(sys, "frozen", False):
        target = Path(sys.executable).resolve()
        args = ""
        working_directory = target.parent
    else:
        target = Path(sys.executable).with_name("pythonw.exe")
        if not target.exists():
            target = ROOT / ".venv" / "Scripts" / "pythonw.exe"
        if not target.exists():
            raise FileNotFoundError(f"pythonw.exe not found: {target}")
        args = '"' + str(ROOT / "src" / "main.py") + '"'
        working_directory = ROOT

    def psquote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    command = (
        "$shell=New-Object -ComObject WScript.Shell;"
        f"$link=$shell.CreateShortcut({psquote(str(shortcut))});"
        f"$link.TargetPath={psquote(str(target))};"
        f"$link.Arguments={psquote(args)};"
        f"$link.WorkingDirectory={psquote(str(working_directory))};"
        "$link.WindowStyle=7;$link.Save()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", command],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
    )


class SettingsWindow:
    def __init__(self, config, predictor=None, on_reload=None, get_paused=None, set_paused=None):
        self.config = config
        self.predictor = predictor
        self.on_reload = on_reload
        self.get_paused = get_paused or (lambda: False)
        self.set_paused = set_paused or (lambda value: None)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def open(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="autocomplete-settings", daemon=True)
            self._thread.start()

    def _run(self):
        root = None
        app_icon = None
        tk_module = None
        try:
            import tkinter as tk
            from tkinter import colorchooser, messagebox, ttk
            tk_module = tk

            initial = self.config.snapshot()
            if sys.platform == "win32":
                try:
                    import ctypes
                    ctypes.windll.shcore.SetProcessDpiAwareness(2)
                except Exception:
                    pass
            root = tk.Tk()
            style = ttk.Style(root)
            try:
                style.theme_use("vista")
            except tk.TclError:
                for fallback_theme in ("default", "clam"):
                    try:
                        style.theme_use(fallback_theme)
                        break
                    except tk.TclError:
                        continue
            surface = "#f3f5f7"
            style.configure("TFrame", background=surface)
            style.configure("TLabel", background=surface, foreground="#202a35", padding=2)
            style.configure("TCheckbutton", background=surface, foreground="#202a35", padding=2)
            style.map("TCheckbutton", background=[("active", surface), ("!disabled", surface)])
            style.configure("TLabelframe", background=surface)
            style.configure("TLabelframe.Label", background=surface, foreground="#202a35")
            style.configure("TNotebook", background="#f3f5f7", borderwidth=0)
            style.configure("TNotebook.Tab", padding=(12, 7))
            style.configure("Treeview", rowheight=27, background="#ffffff", fieldbackground="#ffffff")
            style.configure("Treeview.Heading", padding=(7, 6), font=("Segoe UI", 9, "bold"))
            style.configure("Accent.TButton", padding=(14, 8), font=("Segoe UI", 10, "bold"))
            root.title(f"{APP_NAME} v{APP_VERSION} Settings")
            root.geometry("780x700")
            root.resizable(False, False)
            try:
                root.iconbitmap(str(asset_path("assets", "snapcomplete.ico")))
            except (tk.TclError, OSError, RuntimeError):
                try:
                    app_icon = tk.PhotoImage(master=root, width=16, height=16)
                    for y in range(16):
                        for x in range(16):
                            color = "#f3f5f7"
                            if 2 <= x <= 13 and 2 <= y <= 13:
                                color = "#2563EB"
                            if 5 <= x <= 10 and y in (5, 6, 9, 10):
                                color = "#ffffff"
                            if 5 <= y <= 10 and x in (5, 6, 9, 10):
                                color = "#ffffff"
                            app_icon.put(color, (x, y))
                    root.iconphoto(True, app_icon)
                    root._snapcomplete_icon = app_icon
                except (tk.TclError, RuntimeError):
                    log.debug("Could not set a settings icon", exc_info=True)
            root.attributes("-topmost", True)
            root.protocol("WM_DELETE_WINDOW", root.destroy)
            root.columnconfigure(0, weight=1)
            root.rowconfigure(1, weight=1)
            lang = initial.get("language", "en")
            try:
                from .i18n import LANGUAGES, localized_choice_mapping, translate as tr
            except ImportError:
                from i18n import LANGUAGES, localized_choice_mapping, translate as tr
            def t(key, **values):
                return tr(lang, key, **values)

            pause_bar = ttk.Frame(root, padding=(14, 12), style="TFrame")
            pause_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 0))
            pause_bar.columnconfigure(1, weight=1)
            pause_status = tk.StringVar()
            pause_badge = ttk.Label(pause_bar, textvariable=pause_status, font=("Segoe UI", 11, "bold"))
            pause_badge.grid(row=0, column=0, sticky="w", padx=(0, 18))
            pause_button = ttk.Button(pause_bar, style="Accent.TButton")
            pause_button.grid(row=0, column=1, sticky="w")
            def sync_pause():
                paused = bool(self.get_paused())
                pause_status.set(("[!] " + t("paused")) if paused else ("[+] " + t("running")))
                pause_button.configure(text=t("resume") if paused else t("pause"),
                                       command=lambda: self.set_paused(not bool(self.get_paused())))
                try:
                    pause_badge.configure(foreground="#a33a32" if paused else "#24734c")
                    root.after(250, sync_pause)
                except tk.TclError:
                    pass
            sync_pause()

            notebook = ttk.Notebook(root)
            notebook.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
            general = ttk.Frame(notebook, padding=0)
            snippets_tab = ttk.Frame(notebook, padding=12)
            dictionary_tab = ttk.Frame(notebook, padding=12)
            notebook.add(general, text=t("general_tab"))
            notebook.add(snippets_tab, text=t("snippets_tab"))
            notebook.add(dictionary_tab, text=t("dictionary_tab"))

            general.columnconfigure(0, weight=1)
            general.rowconfigure(0, weight=1)
            scroll_canvas = tk.Canvas(general, highlightthickness=0, background="#f3f5f7")
            scroll_bar = ttk.Scrollbar(general, orient="vertical", command=scroll_canvas.yview)
            scroll_canvas.configure(yscrollcommand=scroll_bar.set)
            scroll_canvas.grid(row=0, column=0, sticky="nsew")
            scroll_bar.grid(row=0, column=1, sticky="ns")
            content = ttk.Frame(scroll_canvas, padding=12)
            content_id = scroll_canvas.create_window((0, 0), window=content, anchor="nw")
            content.columnconfigure(0, weight=1)
            def update_scrollregion(_event=None):
                scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all"))
            def fit_content(event):
                scroll_canvas.itemconfigure(content_id, width=event.width)
                update_scrollregion()
            content.bind("<Configure>", update_scrollregion)
            scroll_canvas.bind("<Configure>", fit_content)
            def wheel_on(_event):
                scroll_canvas.bind_all("<MouseWheel>", scroll_mousewheel, add="+")
            def wheel_off(_event):
                scroll_canvas.unbind_all("<MouseWheel>")
            def scroll_mousewheel(event):
                scroll_canvas.yview_scroll(int(-event.delta / 120), "units")
            scroll_canvas.bind("<Enter>", wheel_on)
            scroll_canvas.bind("<Leave>", wheel_off)
            content.bind("<Enter>", wheel_on)
            content.bind("<Leave>", wheel_off)

            def section_frame(title):
                return tk.LabelFrame(
                    content, text=title, background=surface, foreground="#202a35",
                    borderwidth=1, relief="solid", highlightbackground="#C5CBD3",
                    highlightthickness=1, padx=10, pady=10)

            general_section = section_frame(t("general_language"))
            behavior_section = section_frame(t("behavior"))
            appearance_section = section_frame(t("appearance"))
            blocked_section = section_frame(t("blocked"))
            for section in (general_section, behavior_section, appearance_section, blocked_section):
                section.grid(sticky="ew", pady=(0, 9))
                for col in range(4):
                    section.columnconfigure(col, weight=1 if col in (1, 3) else 0,
                                            uniform="field" if col in (1, 3) else "")

            def add_choice(section, row, col, label, value, options):
                ttk.Label(section, text=label).grid(row=row, column=col, sticky="w", padx=(0, 6), pady=4)
                variable = tk.StringVar(value=value)
                ttk.Combobox(section, textvariable=variable, values=options, state="readonly", width=17).grid(
                    row=row, column=col + 1, sticky="ew", padx=(0, 12), pady=4)
                return variable
            def add_number(section, row, col, label, value, low, high):
                ttk.Label(section, text=label).grid(row=row, column=col, sticky="w", padx=(0, 6), pady=4)
                variable = tk.IntVar(value=value)
                ttk.Spinbox(section, from_=low, to=high, textvariable=variable, width=9).grid(
                    row=row, column=col + 1, sticky="w", pady=4)
                return variable
            def add_check(section, row, col, label, value, span=2):
                variable = tk.BooleanVar(value=value)
                row_frame = ttk.Frame(section, style="TFrame")
                row_frame.grid(row=row, column=col, columnspan=span, sticky="w", pady=4)
                ttk.Checkbutton(row_frame, variable=variable).pack(side="left", padx=(0, 6))
                label_widget = ttk.Label(row_frame, text=label, wraplength=290, justify="left")
                label_widget.pack(side="left")
                label_widget.bind("<Button-1>", lambda _event: variable.set(not variable.get()))
                return variable

            language_var = add_choice(general_section, 0, 0, t("language"), lang,
                                      tuple(LANGUAGES.keys()))
            language_var.set(lang)
            language_combo = general_section.grid_slaves(row=0, column=1)[0]
            language_combo.configure(values=tuple(LANGUAGES.values()),
                                     postcommand=lambda: None)
            language_var.set(LANGUAGES.get(lang, "English"))
            language_by_label = {label: code for code, label in LANGUAGES.items()}
            start_windows = add_check(general_section, 1, 0, t("start_windows"), initial.get("start_with_windows", False))
            startup_updates = add_check(general_section, 1, 2, t("check_startup"), initial.get("check_updates_on_startup", True))
            ttk.Label(general_section, text=t("version", version=APP_VERSION)).grid(row=2, column=0, columnspan=2, sticky="w", pady=5)
            update_status = tk.StringVar(value="")
            update_status_label = ttk.Label(general_section, textvariable=update_status)
            update_status_label.grid(row=2, column=2, columnspan=2, sticky="w")
            update_status_label.grid_remove()
            def set_update_status(value):
                update_status.set(value)
                if value:
                    update_status_label.grid()
                else:
                    update_status_label.grid_remove()
            release_url = {"value": None}
            release_button = ttk.Button(general_section, text=t("open_release"), state="disabled")
            release_button.grid(row=3, column=0, sticky="w", padx=(0, 6), pady=4)
            check_button = ttk.Button(general_section, text=t("check_updates"))
            check_button.grid(row=3, column=1, sticky="w", pady=4)

            def open_release_page():
                if release_url["value"]:
                    import webbrowser
                    webbrowser.open(release_url["value"])
            release_button.configure(command=open_release_page)
            def check_updates():
                check_button.configure(state="disabled")
                set_update_status(t("checking"))
                def check_in_background():
                    release = check_for_update()
                    def show_result():
                        check_button.configure(state="normal")
                        if release is None:
                            set_update_status(t("check_failed"))
                            release_button.configure(state="disabled")
                        elif release.get("update_available"):
                            release_url["value"] = release.get("html_url")
                            set_update_status(t("update_available", version=release["version"]))
                            release_button.configure(state="normal")
                        else:
                            set_update_status(t("up_to_date"))
                            release_url["value"] = release.get("html_url")
                            release_button.configure(state="normal" if release_url["value"] else "disabled")
                    try:
                        root.after(0, show_result)
                    except (tk.TclError, RuntimeError):
                        pass
                threading.Thread(target=check_in_background, name="snapcomplete-update-check", daemon=True).start()
            check_button.configure(command=check_updates)

            append_space = add_check(behavior_section, 0, 0, t("append_space"), initial["append_space_on_accept"])
            use_ngrams = add_check(behavior_section, 0, 2, t("learn_context"), initial["use_ngrams"])
            min_commits = add_number(behavior_section, 1, 0, t("min_commits"), initial["min_word_commits"], 1, 20)
            max_suggestions = add_number(behavior_section, 1, 2, t("max_suggestions"), initial.get("max_suggestions", 3), 1, 3)
            debounce = add_number(behavior_section, 2, 0, t("debounce"), initial["debounce_ms"], 30, 2000)

            display_mapping = localized_choice_mapping(lang, "display")
            fallback_mapping = localized_choice_mapping(lang, "fallback")
            display_label = next(label for label, value in display_mapping.items()
                                 if value == initial["display_mode"])
            fallback_label = next(label for label, value in fallback_mapping.items()
                                  if value == initial["fallback_corner"])
            display = add_choice(appearance_section, 0, 0, t("display"), display_label,
                                 tuple(display_mapping))
            corner = add_choice(appearance_section, 0, 2, t("fallback"), fallback_label,
                                tuple(fallback_mapping))
            show_hint = add_check(appearance_section, 1, 0, t("tab_hint"), initial["show_tab_hint"])
            ttk.Label(appearance_section, text=t("opacity")).grid(row=2, column=0, sticky="w", pady=4)
            opacity = tk.DoubleVar(value=initial["overlay_opacity"])
            ttk.Scale(appearance_section, from_=0.2, to=1.0, variable=opacity, orient="horizontal").grid(
                row=2, column=1, columnspan=3, sticky="ew", pady=4)
            font_size = add_number(appearance_section, 3, 0, t("font_size"), initial["font_size"], 9, 28)
            padding_x = add_number(appearance_section, 3, 2, t("padding_x"), initial["padding_x"], 0, 60)
            padding_y = add_number(appearance_section, 4, 0, t("padding_y"), initial["padding_y"], 0, 40)
            border_enabled = add_check(appearance_section, 4, 2, t("border"), initial["border_enabled"])
            border_width = add_number(appearance_section, 5, 0, t("border_width"), initial["border_width"], 0, 4)
            color_vars = {}
            for index, (key, label_key) in enumerate((("border_color", "border_color"), ("bg_color", "bg_color"), ("text_color", "text_color"))):
                row, col = 6 + index, 0
                ttk.Label(appearance_section, text=t(label_key)).grid(row=row, column=col, sticky="w", pady=3)
                variable = tk.StringVar(value=initial[key])
                color_vars[key] = variable
                ttk.Entry(appearance_section, textvariable=variable, width=12).grid(row=row, column=1, sticky="ew", padx=(0, 6))
                ttk.Button(appearance_section, text=t("choose"), command=lambda v=variable: choose_color(v)).grid(row=row, column=2, sticky="w")

            ttk.Label(blocked_section, text=t("blocked_names")).grid(row=0, column=0, columnspan=3, sticky="w")
            blacklist = tk.Text(blocked_section, height=4, wrap="none", undo=True)
            blacklist_scroll = ttk.Scrollbar(blocked_section, orient="vertical", command=blacklist.yview)
            blacklist.configure(yscrollcommand=blacklist_scroll.set)
            blacklist.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(4, 0))
            blacklist_scroll.grid(row=1, column=3, sticky="ns", pady=(4, 0))
            blacklist.insert("1.0", "\n".join(initial["blacklist"]))
            language_note = tk.StringVar(value="")
            ttk.Label(general_section, textvariable=language_note).grid(row=4, column=0, columnspan=4, sticky="w")
            language_var.trace_add("write", lambda *_: language_note.set(t("reload_note"))
                                   if language_by_label.get(language_var.get(), lang) != lang else language_note.set(""))
            snippets = dict(initial.get("snippets", {}))
            snippets_tab.columnconfigure(1, weight=1)
            snippets_tab.rowconfigure(2, weight=1)
            ttk.Label(snippets_tab, text=t("trigger")).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
            trigger_var = tk.StringVar()
            ttk.Entry(snippets_tab, textvariable=trigger_var).grid(row=0, column=1, sticky="ew", pady=3)
            ttk.Label(snippets_tab, text=t("expansion")).grid(row=1, column=0, sticky="nw", padx=(0, 8), pady=3)
            expansion_var = tk.StringVar()
            ttk.Entry(snippets_tab, textvariable=expansion_var).grid(row=1, column=1, sticky="ew", pady=3)
            snippet_list = tk.Listbox(snippets_tab, height=12)
            snippet_scroll = ttk.Scrollbar(snippets_tab, orient="vertical", command=snippet_list.yview)
            snippet_list.configure(yscrollcommand=snippet_scroll.set)
            snippet_list.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=8)
            snippet_scroll.grid(row=2, column=2, sticky="ns", pady=8)
            snippet_status = tk.StringVar(value=t("select_edit"))
            ttk.Label(snippets_tab, textvariable=snippet_status).grid(row=3, column=0, columnspan=2, sticky="w")
            snippet_buttons = ttk.Frame(snippets_tab)
            snippet_buttons.grid(row=4, column=0, columnspan=2, sticky="w", pady=6)

            def refresh_snippets(select_trigger=None):
                snippet_list.delete(0, "end")
                ordered = sorted(snippets.items())
                for key, value in ordered:
                    snippet_list.insert("end", f"{key}    ->    {value}")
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
                    snippet_status.set(t("enter_trigger"))
                    return
                snippets[trigger] = expansion
                refresh_snippets(trigger)
                snippet_status.set(t("staged"))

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
            ttk.Button(snippet_buttons, text=t("add_update"), command=save_snippet).pack(side="left", padx=(0, 6))
            ttk.Button(snippet_buttons, text=t("delete"), command=delete_snippet).pack(side="left")
            refresh_snippets()

            dictionary_tab.columnconfigure(0, weight=1)
            dictionary_tab.rowconfigure(1, weight=1)
            dictionary_book = ttk.Notebook(dictionary_tab)
            dictionary_book.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
            tables = {}
            searches = {}
            dictionary_pages = {}
            delete_buttons = {}
            for kind, title in (("words", t("words")), ("bigrams", t("bigrams")), ("trigrams", t("trigrams"))):
                page = ttk.Frame(dictionary_book, padding=8)
                page.columnconfigure(0, weight=1)
                page.rowconfigure(1, weight=1)
                dictionary_book.add(page, text=title)
                dictionary_pages[kind] = page
                query = tk.StringVar()
                searches[kind] = query
                ttk.Label(page, text=t("search")).grid(row=0, column=0, sticky="w")
                ttk.Entry(page, textvariable=query).grid(row=0, column=0, sticky="ew", padx=(55, 0))
                columns = ("entry", "count")
                table = ttk.Treeview(page, columns=columns, show="headings", height=15, selectmode="extended")
                table.heading("entry", text=t("word") if kind == "words" else t("phrase"))
                table.heading("count", text=t("count"))
                table.column("entry", width=430, anchor="w")
                table.column("count", width=80, anchor="center", stretch=False)
                scrollbar = ttk.Scrollbar(page, orient="vertical", command=table.yview)
                table.configure(yscrollcommand=scrollbar.set)
                table.grid(row=1, column=0, sticky="nsew", pady=8)
                scrollbar.grid(row=1, column=1, sticky="ns", pady=8)
                tables[kind] = table
            word_var = tk.StringVar()
            ttk.Entry(dictionary_pages["words"], textvariable=word_var).grid(row=2, column=0, sticky="ew", pady=(0, 6))
            dict_status = tk.StringVar(value=t("saved_immediately"))
            ttk.Label(dictionary_tab, textvariable=dict_status).grid(row=2, column=0, sticky="w", pady=6)

            def refresh_dictionary(*_args):
                for kind, table in tables.items():
                    table.delete(*table.get_children())
                    query = searches[kind].get().casefold()
                    for entry, count in sorted(self.predictor.list_user_entries(kind, query),
                                               key=lambda item: (-item[1], item[0].casefold())) if self.predictor else []:
                        table.insert("", "end", values=(entry, count))

            def add_word():
                if self.predictor is None or not self.predictor.add_custom_word(word_var.get()):
                    dict_status.set(t("valid_word"))
                    return
                word_var.set("")
                refresh_dictionary()
                if self.on_reload:
                    self.on_reload()
                dict_status.set(t("word_saved"))

            def delete_selected():
                kind = ("words", "bigrams", "trigrams")[dictionary_book.index(dictionary_book.select())]
                return delete_selected_for(kind)

            def reload_data():
                if self.on_reload:
                    self.on_reload()
                elif self.predictor is not None:
                    self.predictor.reload()
                refresh_dictionary()
                dict_status.set(t("reloaded"))

            word_buttons = ttk.Frame(dictionary_pages["words"])
            word_buttons.grid(row=3, column=0, sticky="w")
            ttk.Button(word_buttons, text=t("add_word"), command=add_word).pack(side="left", padx=(0, 6))
            ttk.Button(word_buttons, text=t("reload"), command=reload_data).pack(side="left")
            for kind in ("bigrams", "trigrams"):
                delete_button = ttk.Button(dictionary_pages[kind], text=t("delete_selected"), command=delete_selected, state="disabled")
                delete_button.grid(row=2, column=0, sticky="w")
                delete_buttons[kind] = delete_button
            word_delete_button = ttk.Button(word_buttons, text=t("delete_selected"), command=delete_selected, state="disabled")
            word_delete_button.pack(side="left", padx=(0, 6))
            delete_buttons["words"] = word_delete_button
            def selection_changed(kind, _event=None):
                delete_buttons[kind].configure(state="normal" if tables[kind].selection() else "disabled")
            for kind, table in tables.items():
                table.bind("<<TreeviewSelect>>", lambda event, k=kind: selection_changed(k, event))
                table.bind("<Delete>", lambda _event, k=kind: delete_selected_for(k))

            def delete_selected_for(kind):
                # The tree key binding uses its originating page even if focus changes quickly.
                selected = [tables[kind].item(item, "values")[0] for item in tables[kind].selection()]
                if not selected or self.predictor is None:
                    return "break"
                for entry in selected:
                    if kind == "words":
                        self.predictor.delete_user_word(entry)
                    elif kind == "bigrams":
                        self.predictor.delete_user_bigram(*entry.split())
                    else:
                        self.predictor.delete_user_trigram(*entry.split())
                refresh_dictionary()
                delete_buttons[kind].configure(state="disabled")
                dict_status.set(t("word_deleted", count=len(selected), kind=kind))
                return "break"
            for query in searches.values():
                query.trace_add("write", refresh_dictionary)
            refresh_dictionary()
            footer = ttk.Frame(root, padding=(10, 0, 10, 10))
            footer.grid(row=2, column=0, sticky="ew")
            status = tk.StringVar(value="")
            status_label = ttk.Label(footer, textvariable=status)
            status_label.pack(side="left")
            status_label.pack_forget()
            def set_feedback(value):
                status.set(value)
                if value:
                    status_label.pack(side="left")
                else:
                    status_label.pack_forget()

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
                        "language": language_by_label.get(language_var.get(), lang),
                        "fallback_corner": fallback_mapping[corner.get()],
                        "display_mode": display_mapping[display.get()],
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
                    set_feedback(t("saved"))
                except (tk.TclError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    messagebox.showerror("Settings not saved", str(exc), parent=root)

            ttk.Button(footer, text=t("save"), command=save_all).pack(side="right")
            root.deiconify()
            root.lift()
            root.focus_force()
            root.mainloop()
        except Exception:
            log.exception("Settings window failed")
        finally:
            import gc
            variables = []
            if root is not None and tk_module is not None:
                try:
                    interpreter = root.tk
                    variables = [
                        item for item in gc.get_objects()
                        if isinstance(item, tk_module.Variable)
                        and getattr(item, "_tk", None) is interpreter
                    ]
                except Exception:
                    variables = []
                if app_icon is not None:
                    try:
                        app_icon.tk.call("image", "delete", app_icon.name)
                        app_icon.name = ""
                    except Exception:
                        pass
                    app_icon = None
                try:
                    if root.winfo_exists():
                        root.destroy()
                except Exception:
                    pass
                try:
                    root._snapcomplete_icon = None
                except Exception:
                    pass
            # Detach surviving Python variables from Tcl so their eventual __del__
            # cannot call into an interpreter owned by this thread.
            for variable in variables:
                try:
                    variable._tk = None
                    variable._root = None
                except Exception:
                    pass
            variables.clear()
            gc.collect()
