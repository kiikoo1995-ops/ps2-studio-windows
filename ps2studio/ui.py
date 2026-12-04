"""Native Windows desktop GUI using standard-library tkinter/ttk."""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from .config import AppConfig, ConfigError, ConfigStore
from .cover_art import CoverError, validate_cover, suggested_cover
from .play_engine import LaunchError, find_bundled_play, find_legacy_mesa, start_play, start_play_settings
from .library import Game, favorite_key, filter_games, scan_games


class PS2StudioApp:
    def __init__(self, root: tk.Tk, config_store: ConfigStore | None = None):
        self.root = root
        self.store = config_store or ConfigStore()
        try:
            self.settings = self.store.load()
        except ConfigError as exc:
            messagebox.showwarning("Ajustes dañados", f"{exc}\nSe usarán valores iniciales; el archivo original no ha sido reemplazado.")
            self.settings = AppConfig()
        self.games: list[Game] = []
        self.visible: dict[str, Game] = {}
        self.search_var = tk.StringVar()
        self.favorite_paths = set(self.settings.favorites)
        self.favorites_only_var = tk.BooleanVar(value=False)
        self.fullscreen_var = tk.BooleanVar(value=self.settings.fullscreen)
        self.recursive_var = tk.BooleanVar(value=self.settings.recursive)
        self.status_var = tk.StringVar(value="Listo")
        self.cover_photo = None
        self.details_title = tk.StringVar(value="Selecciona un juego")
        self.details_text = tk.StringVar(value="No hay juego seleccionado.")
        self.native_engine = find_bundled_play()
        self.software_engine = find_bundled_play(software=True) or find_legacy_mesa()
        self.software_var = tk.BooleanVar(value=self.native_engine is None and self.software_engine is not None)
        self.engine_path = self.software_engine if self.software_var.get() else self.native_engine
        self.play_process = None
        self.profile_var = tk.StringVar(value="auto")
        self.vulkan_var = tk.BooleanVar(value=False)
        self._configure_window()
        self._build_widgets()
        self.refresh_games()

    def _configure_window(self) -> None:
        self.root.title("PS2 Studio — Biblioteca PS2")
        self.root.geometry("1240x760")
        self.root.minsize(950, 650)
        self.root.configure(bg="#080e20")
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), background="#0b1329", foreground="#e1ebff")
        style.configure("TFrame", background="#0b1329")
        style.configure("TLabel", background="#0b1329", foreground="#e1ebff")
        style.configure("TButton", padding=(10, 7), background="#182946", foreground="#dbe9ff", borderwidth=0)
        style.map("TButton", background=[("pressed", "#1e3a64"), ("focus", "#294c82"), ("active", "#274d87")])
        style.configure("TCheckbutton", background="#0b1329", foreground="#b7c8e8")
        style.configure("TRadiobutton", background="#0b1329", foreground="#d9e9ff")
        style.map("TRadiobutton", foreground=[("disabled", "#526580")])
        style.configure("TEntry", fieldbackground="#14223d", foreground="#e8efff", insertcolor="#ffffff")
        style.configure("TCombobox", fieldbackground="#14223d", foreground="#e8efff", arrowcolor="#83c7ff")
        style.map("TCombobox", fieldbackground=[("readonly", "#14223d")], foreground=[("readonly", "#e8efff")])
        style.configure("Treeview", rowheight=38, font=("Segoe UI", 10), background="#101c33",
                        fieldbackground="#101c33", foreground="#e1ebff", borderwidth=0)
        style.map("Treeview", background=[("selected", "#234f91")], foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background="#1b3157",
                        foreground="#b9d7ff", relief="flat")
        style.map("Treeview.Heading", background=[("active", "#284d81")])
        style.configure("Title.TLabel", font=("Segoe UI", 30, "bold"), foreground="#bde6ff", background="#101d40")
        style.configure("Hero.TLabel", background="#101d40", foreground="#a1c9f9")
        style.configure("HeroKicker.TLabel", font=("Segoe UI", 10, "bold"), background="#101d40", foreground="#9dcbff")
        style.configure("Empty.TLabel", background="#101c33", foreground="#c9ddfa", font=("Segoe UI", 11))
        style.configure("Empty.TFrame", background="#101c33")
        style.configure("Sub.TLabel", font=("Segoe UI", 10), foreground="#91a8cd")
        style.configure("Section.TLabel", font=("Segoe UI", 11, "bold"), foreground="#79bfff")
        style.configure("Play.TButton", padding=(22, 10), background="#2463d2", foreground="#ffffff",
                        font=("Segoe UI", 11, "bold"))
        style.map("Play.TButton", background=[("pressed", "#194b9b"), ("focus", "#3471df"), ("active", "#3983f8")])

    def _build_widgets(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)
        # Original vector artwork: no Sony marks, images, or runtime assets.
        hero = tk.Frame(outer, bg="#101d40", highlightbackground="#294477", highlightthickness=1)
        hero.pack(fill="x", pady=(0, 12))
        copy = tk.Frame(hero, bg="#101d40")
        copy.pack(side="left", padx=18, pady=(8, 10))
        ttk.Label(copy, text="BIBLIOTECA  /  WINDOWS", style="HeroKicker.TLabel").pack(anchor="w")
        ttk.Label(copy, text="PS2 Studio", style="Title.TLabel").pack(anchor="w")
        ttk.Label(copy, text="Tu colección local · Motor independiente Play!", style="Hero.TLabel").pack(anchor="w")
        art = tk.Canvas(hero, width=328, height=92, bg="#101d40", highlightthickness=0, takefocus=False)
        art.pack(side="right", padx=(0, 14), fill="y")
        art.create_line(16, 48, 309, 48, fill="#344d83")
        for pos, rise, tint in ((0, 35, "#527ff5"), (52, 48, "#6659de"), (103, 27, "#479bdc"),
                                (155, 54, "#8274ff"), (206, 39, "#3b7cba"), (257, 29, "#478efe")):
            x = pos + 15
            y = 68 - rise
            art.create_polygon(x, y, x + 24, y - 10, x + 43, y + 1, x + 19, y + 11,
                               outline=tint, fill="#1c3262")
            art.create_polygon(x, y, x + 19, y + 11, x + 19, 76, x, 64,
                               outline=tint, fill="#17264d")
            art.create_polygon(x + 19, y + 11, x + 43, y + 1, x + 43, 66, x + 19, 76,
                               outline=tint, fill="#213869")
        art.create_line(16, 80, 310, 80, fill="#29497f")

        toolbar = ttk.Frame(outer)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Button(toolbar, text="Añadir carpeta", command=self.add_folder).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Quitar carpeta", command=self.remove_folder).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Actualizar", command=self.refresh_games).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="★ Favorito", command=self.toggle_favorite).pack(side="left")

        paths_frame = ttk.Frame(outer)
        paths_frame.pack(fill="x", pady=(0, 8))
        self.exe_label = ttk.Label(paths_frame, text="", wraplength=860)
        self.exe_label.pack(anchor="w")
        self.paths_label = ttk.Label(paths_frame, text="", wraplength=860)
        self.paths_label.pack(anchor="w")
        self._refresh_path_labels()
        graphics = ttk.Frame(outer)
        graphics.pack(fill="x", pady=(0, 5))
        ttk.Label(graphics, text="Gráficos:").pack(side="left")
        ttk.Radiobutton(graphics, text="GPU nativa (OpenGL)", variable=self.software_var,
                        value=False, command=self._change_graphics,
                        state="normal" if self.native_engine else "disabled").pack(side="left", padx=8)
        ttk.Radiobutton(graphics, text="Mesa (alternativa de software)", variable=self.software_var,
                        value=True, command=self._change_graphics,
                        state="normal" if self.software_engine else "disabled").pack(side="left")
        self.video_settings_button = ttk.Button(graphics, text="Ajustes de vídeo", command=self.open_video_settings)
        self.video_settings_button.pack(side="right", padx=(8, 0))
        profiles = ttk.Frame(outer)
        profiles.pack(fill="x", pady=(0, 8))
        ttk.Label(profiles, text="Perfil:").pack(side="left")
        self.profile_box = ttk.Combobox(profiles, textvariable=self.profile_var, state="readonly",
                                       values=("auto", "speed", "balanced", "quality", "ultra"), width=12)
        self.profile_box.pack(side="left", padx=8)
        self.vulkan_box = ttk.Checkbutton(profiles, text="Vulkan experimental (1x)", variable=self.vulkan_var)
        self.vulkan_box.pack(side="left", padx=8)
        ttk.Label(profiles, text="Auto: GPU 1x / Mesa 1x · speed 1x · balanced 2x · quality 4x · ultra 8x",
                  style="Sub.TLabel").pack(side="left")
        self._refresh_profiles()

        options = ttk.Frame(outer)
        options.pack(fill="x", pady=(3, 9))
        ttk.Label(options, text="Buscar:").pack(side="left")
        self.search_entry = ttk.Entry(options, textvariable=self.search_var)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(8, 14))
        self.root.bind("<Control-f>", self._focus_search)
        self.root.bind("<F5>", self._refresh_from_key)
        self.search_entry.bind("<Escape>", self._clear_search)
        self.search_var.trace_add("write", lambda *_: self._render_games())
        filters = ttk.Frame(outer)
        filters.pack(fill="x", pady=(0, 5))
        ttk.Checkbutton(filters, text="Pantalla completa", variable=self.fullscreen_var, command=self._save_options).pack(side="left", padx=(0, 9))
        ttk.Checkbutton(filters, text="Subcarpetas", variable=self.recursive_var, command=self._change_recursive).pack(side="left", padx=(0, 9))
        self.favorites_filter = ttk.Checkbutton(filters, text="Solo favoritos",
                                                variable=self.favorites_only_var, command=self._render_games)
        self.favorites_filter.pack(side="left")
        ttk.Label(filters, text="Ctrl+F Buscar  ·  F5 Actualizar", style="Sub.TLabel").pack(side="right")

        ttk.Label(outer, text="BIBLIOTECA DE JUEGOS", style="Section.TLabel").pack(anchor="w", pady=(2, 8))
        horizontal = ttk.Panedwindow(outer, orient="horizontal")
        panel = ttk.Frame(horizontal)
        horizontal.add(panel, weight=3)
        details = ttk.Frame(horizontal, padding=(12, 4))
        horizontal.add(details, weight=1)
        columns = ("favorite", "title", "format", "size", "folder")
        self.tree = ttk.Treeview(panel, columns=columns, show="headings", selectmode="browse")
        for key, caption in [("favorite", "★"), ("title", "Juego"), ("format", "Formato"), ("size", "Tamaño"), ("folder", "Carpeta")]:
            self.tree.heading(key, text=caption)
        self.tree.column("favorite", width=42, minwidth=36, stretch=False, anchor="center")
        self.tree.column("title", width=310, minwidth=180, stretch=True)
        self.tree.column("format", width=90, minwidth=70, stretch=False)
        self.tree.column("size", width=100, minwidth=80, stretch=False)
        self.tree.column("folder", width=260, minwidth=150, stretch=True)
        scroll = ttk.Scrollbar(panel, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.tag_configure("odd", background="#152440")
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.empty_title = tk.StringVar()
        self.empty_hint = tk.StringVar()
        self.empty_panel = ttk.Frame(panel, style="Empty.TFrame", padding=(18, 12))
        ttk.Label(self.empty_panel, textvariable=self.empty_title, style="Empty.TLabel").pack()
        ttk.Label(self.empty_panel, textvariable=self.empty_hint, style="Empty.TLabel",
                  wraplength=350, justify="center").pack(pady=(5, 10))
        self.empty_action = ttk.Button(self.empty_panel)
        self.empty_action.pack()
        self.tree.bind("<Double-1>", lambda _: self.play_selected())
        self.tree.bind("<Return>", lambda _: self.play_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda _: self._show_preview())

        ttk.Label(details, text="CARÁTULA Y DETALLES", font=("Segoe UI", 11, "bold"), foreground="#79bfff").pack(anchor="w", pady=(0, 9))
        self.cover_label = tk.Label(details, text="SIN CARÁTULA", bg="#172c4b", fg="#d9e9ff",
                                    font=("Segoe UI", 11, "bold"), width=29, height=7)
        self.cover_label.pack(fill="both", pady=(0, 10))
        ttk.Label(details, textvariable=self.details_title, font=("Segoe UI", 13, "bold"),
                  wraplength=235).pack(anchor="w")
        ttk.Label(details, textvariable=self.details_text, wraplength=235,
                  justify="left").pack(anchor="w", pady=(8, 12))
        image_buttons = ttk.Frame(details)
        image_buttons.pack(anchor="w")
        ttk.Button(image_buttons, text="Elegir carátula", command=self.choose_cover).pack(side="left", padx=(0, 6))
        ttk.Button(image_buttons, text="Quitar", command=self.remove_cover).pack(side="left")
        ttk.Label(details, text="PNG o GIF local · Sin descargas de Internet",
                  foreground="#91a8cd", wraplength=235).pack(anchor="w", pady=(12, 0))

        footer = ttk.Frame(outer)
        # Reserve the launch controls before the expandable library takes the remaining height.
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(footer, text="Web oficial Play!", command=lambda: webbrowser.open("https://purei.org/")).pack(side="right", padx=(8, 0))
        self.play_button = ttk.Button(footer, text="Iniciar juego", style="Play.TButton", command=self.play_selected)
        self.play_button.pack(side="right")
        ttk.Label(footer, textvariable=self.status_var).pack(side="left", fill="x", expand=True)
        horizontal.pack(fill="both", expand=True)

    def _focus_search(self, _event) -> str:
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, "end")
        return "break"

    def _refresh_from_key(self, _event) -> str:
        self.refresh_games()
        return "break"

    def _clear_search(self, _event) -> str:
        self.search_var.set("")
        return "break"

    def _clear_filters(self) -> None:
        self.favorites_only_var.set(False)
        self.search_var.set("")

    def _show_empty_library(self, has_visible_games: bool) -> None:
        if has_visible_games:
            if self.empty_action.focus_get() == self.empty_action:
                self.tree.focus_set()
            self.empty_panel.place_forget()
            return
        if not self.settings.game_directories:
            title, hint = "Tu biblioteca está vacía", "Añade una carpeta con tus archivos de juego o software casero."
            action, command = "Añadir carpeta", self.add_folder
        elif not self.games:
            title, hint = "No se encontraron archivos", "Comprueba la carpeta, los formatos y la opción Subcarpetas."
            action, command = "Actualizar biblioteca", self.refresh_games
        else:
            title, hint = "No hay resultados", "Borra la búsqueda o el filtro de favoritos para ver toda la biblioteca."
            action, command = "Quitar filtros", self._clear_filters
        self.empty_title.set(title)
        self.empty_hint.set(hint)
        self.empty_action.configure(text=action, command=command)
        self.empty_panel.place(relx=0.5, rely=0.55, anchor="center")

    def open_video_settings(self) -> None:
        if self.play_process is not None and self.play_process.poll() is None:
            messagebox.showinfo("Ajustes de vídeo", "Abre Options → Settings → Video en la ventana de Play! actual.")
            return
        if self.engine_path is None:
            messagebox.showerror("Ajustes de vídeo", "No se encuentra el motor seleccionado.")
            return
        messagebox.showinfo("Calidad gráfica",
                            "En Play!: Options → Settings → Video → Resolution.\n"
                            "1x: resolución nativa; 2x y 4x: mayor nitidez y carga gráfica.\n"
                            "Usa la GPU nativa para resoluciones altas. Cierra Play! antes de iniciar un juego.")
        try:
            self.play_process = start_play_settings(self.engine_path)
        except LaunchError as exc:
            messagebox.showerror("No se pudo iniciar", str(exc))
            return
        self.status_var.set("Ajustes de Play! abiertos · cierra la ventana antes de jugar.")
        process = self.play_process
        software = self.software_var.get()
        self.root.after(12000, lambda: self._check_startup(process, software))

    def _refresh_profiles(self) -> None:
        supported = self.engine_path is not None and (self.engine_path.parent / "ps2studio-profile-v1.txt").is_file()
        self.profile_box.configure(state="readonly" if supported else "disabled")
        self.vulkan_box.configure(state="normal" if supported and not self.software_var.get() else "disabled")
        if not supported or self.software_var.get():
            self.vulkan_var.set(False)

    def _change_graphics(self) -> None:
        self.engine_path = self.software_engine if self.software_var.get() else self.native_engine
        if self.software_var.get() and self.profile_var.get() in {"balanced", "quality", "ultra"}:
            self.profile_var.set("auto")
        self._refresh_path_labels()
        self._refresh_profiles()
        self.status_var.set("Modo gráfico para el próximo inicio del juego.")

    def _refresh_path_labels(self) -> None:
        self.exe_label.configure(text=f"Emulador: {self.engine_path or '(motor integrado no encontrado)'}")
        self.paths_label.configure(text="Juegos: " + (" | ".join(self.settings.game_directories) or "(añade una carpeta)") )

    def _save_options(self) -> None:
        self.settings.fullscreen = self.fullscreen_var.get()
        self.settings.recursive = self.recursive_var.get()
        try:
            self.store.save(self.settings)
        except ConfigError as exc:
            messagebox.showerror("Error guardando ajustes", str(exc))

    def _change_recursive(self) -> None:
        self._save_options()
        self.refresh_games()

    def add_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Carpeta de juegos PS2")
        if not chosen or chosen in self.settings.game_directories:
            return
        self.settings.game_directories.append(chosen)
        self._save_options()
        self._refresh_path_labels()
        self.refresh_games()

    def remove_folder(self) -> None:
        if not self.settings.game_directories:
            messagebox.showinfo("Carpetas", "No hay carpetas configuradas.")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Quitar carpeta")
        dialog.configure(bg="#0b1329")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x250")
        ttk.Label(dialog, text="Selecciona la carpeta que quieres quitar:").pack(anchor="w", padx=15, pady=12)
        chooser = ttk.Combobox(dialog, values=self.settings.game_directories, state="readonly")
        chooser.pack(fill="x", padx=15)
        chooser.current(0)

        def confirm() -> None:
            folder = chooser.get()
            self.settings.game_directories.remove(folder)
            self._save_options()
            self._refresh_path_labels()
            self.refresh_games()
            dialog.destroy()

        ttk.Button(dialog, text="Quitar (no borra archivos)", command=confirm).pack(pady=20)

    def _selected_game(self) -> Game | None:
        selected = self.tree.selection()
        return self.visible.get(selected[0]) if selected else None

    def choose_cover(self) -> None:
        game = self._selected_game()
        if game is None:
            messagebox.showinfo("Carátulas", "Selecciona un juego de la lista.")
            return
        path = filedialog.askopenfilename(
            title="Seleccionar carátula local",
            filetypes=[("Carátulas PNG/GIF", "*.png *.gif"), ("PNG", "*.png"), ("GIF", "*.gif")],
        )
        if not path:
            return
        try:
            cover = validate_cover(path)
            # Verify that Tk can decode this file before storing its path.
            probe = tk.PhotoImage(file=str(cover))
            del probe
        except (CoverError, tk.TclError) as exc:
            messagebox.showerror("Carátula no válida", str(exc))
            return
        self.settings.covers[favorite_key(game.path)] = str(cover)
        self._save_options()
        self._show_preview()

    def remove_cover(self) -> None:
        game = self._selected_game()
        if game is None:
            return
        self.settings.covers.pop(favorite_key(game.path), None)
        self._save_options()
        self._show_preview()

    def _show_preview(self) -> None:
        game = self._selected_game()
        self.cover_photo = None
        if game is None:
            self.details_title.set("Selecciona un juego")
            self.details_text.set("Las carátulas se guardan como rutas locales.")
            self.cover_label.configure(image="", text="SIN CARÁTULA", width=29, height=7)
            return
        self.details_title.set(game.title)
        self.details_text.set(
            f"Formato: {game.format}\nTamaño: {game.size_label}\nCarpeta: {game.path.parent}"
        )
        requested = self.settings.covers.get(favorite_key(game.path))
        try:
            cover = validate_cover(requested) if requested else suggested_cover(game.path)
            if cover is not None:
                photo = tk.PhotoImage(file=str(cover))
                scale = max(1, (photo.width() + 239) // 240, (photo.height() + 189) // 190)
                if scale > 1:
                    photo = photo.subsample(scale, scale)
                self.cover_photo = photo
                self.cover_label.configure(image=photo, text="", width=240, height=190)
                return
        except (CoverError, tk.TclError, OSError):
            pass
        self.cover_label.configure(image="", text="SIN CARÁTULA", width=29, height=7)

    def toggle_favorite(self) -> None:
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Favoritos", "Selecciona un juego de la lista.")
            return
        game = self.visible.get(selection[0])
        if game is None:
            return
        key = favorite_key(game.path)
        if key in self.favorite_paths:
            self.favorite_paths.remove(key)
        else:
            self.favorite_paths.add(key)
        self.settings.favorites = sorted(self.favorite_paths)
        self._save_options()
        self._render_games()

    def refresh_games(self) -> None:
        self.games = scan_games(self.settings.game_directories, recursive=self.recursive_var.get())
        self._render_games()

    def _render_games(self) -> None:
        filtered = filter_games(
            self.games, self.search_var.get(),
            favorite_paths=self.favorite_paths,
            favorites_only=self.favorites_only_var.get(),
        )
        previous = self._selected_game()
        previous_path = previous.path if previous else None
        self.visible.clear()
        for item in self.tree.get_children():
            self.tree.delete(item)
        for index, game in enumerate(filtered):
            item_id = str(index)
            self.visible[item_id] = game
            symbol = "★" if favorite_key(game.path) in self.favorite_paths else ""
            self.tree.insert("", "end", iid=item_id, values=(symbol, game.title, game.format, game.size_label, str(game.path.parent)), tags=("odd",) if index % 2 else ())
            if previous_path == game.path:
                self.tree.selection_set(item_id)
        self._show_empty_library(bool(filtered))
        self.status_var.set(f"{len(filtered)} juegos visibles · {len(self.games)} encontrados · {len(self.favorite_paths)} favoritos")
        self._show_preview()

    def play_selected(self) -> None:
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Selecciona un juego", "Elige un juego de la lista.")
            return
        game = self.visible.get(selection[0])
        if game is None:
            return
        try:
            if self.engine_path is None:
                raise LaunchError("Falta el motor Play! integrado en esta distribución experimental.")
            if self.play_process is not None and self.play_process.poll() is None:
                messagebox.showinfo("Play!", "Cierra el juego actual antes de iniciar otro.")
                return
            supported = (self.engine_path.parent / "ps2studio-profile-v1.txt").is_file()
            self.play_process = start_play(self.engine_path, game.path, fullscreen=self.fullscreen_var.get(),
                                           profile=self.profile_var.get() if supported else None,
                                           vulkan=self.vulkan_var.get() if supported else False)
        except LaunchError as exc:
            messagebox.showerror("No se pudo iniciar", str(exc))
            return
        self.status_var.set(f"Proceso iniciado: {game.title} · imagen no verificada")
        process = self.play_process
        software = self.software_var.get()
        self.root.after(12000, lambda: self._check_startup(process, software))

    def _check_startup(self, process, software: bool) -> None:
        if process is not self.play_process:
            return
        code = process.poll()
        if code is not None and code != 0:
            self.status_var.set(f"Play! terminó durante el arranque (código {code}).")
            if not software and self.software_engine is not None:
                messagebox.showwarning("Error de arranque",
                                       "Play! terminó con la GPU nativa. Prueba el modo Mesa. "
                                       "No se ha comprobado la compatibilidad del juego.")
            else:
                messagebox.showwarning("Error de arranque", f"Play! terminó con código {code}.")



def main() -> None:
    root = tk.Tk()
    PS2StudioApp(root)
    root.mainloop()
