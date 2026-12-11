"""Soporte TI - interfaz grafica (tkinter). Ejecutar: python app.py  (mejor como administrador)."""
import csv
import datetime
import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import backend as be

NAVY, PANEL, PANEL2, LINE = "#0B1F3A", "#12294A", "#183457", "#24456F"
CYAN, TXT, MUTED = "#06B6D4", "#E6F1FB", "#8FA8C8"
OK, WARN, ERR = "#22C55E", "#F59E0B", "#EF4444"
FONT = "Arial"
APP = "Soporte TI"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} · Centro de mantenimiento")
        self.geometry("1200x780")
        self.minsize(1000, 680)
        self.configure(bg=NAVY)
        self.q = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.info = None
        self.oem = None
        self.pending = []
        self.upg_ids = {}
        self._btns = []
        self.var_unknown = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Listo")
        self._style()
        self._build()
        self.after(100, self._pump)
        self.after(400, self.refresh_info)

    # ------------------------------------------------------------------ estilo
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=NAVY, foreground=TXT, font=(FONT, 10), bordercolor=LINE)
        s.configure("TFrame", background=NAVY)
        s.configure("TLabel", background=NAVY, foreground=TXT)
        s.configure("TNotebook", background=NAVY, borderwidth=0, tabmargins=(0, 4, 0, 0))
        s.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(20, 9), borderwidth=0,
                    font=(FONT, 10, "bold"))
        s.map("TNotebook.Tab", background=[("selected", PANEL2)], foreground=[("selected", CYAN)])
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TXT, rowheight=27,
                    borderwidth=0)
        s.configure("Treeview.Heading", background=PANEL2, foreground=CYAN, font=(FONT, 10, "bold"),
                    relief="flat", padding=(8, 6))
        s.map("Treeview", background=[("selected", CYAN)], foreground=[("selected", NAVY)])
        s.map("Treeview.Heading", background=[("active", LINE)])
        s.configure("Accent.TButton", background=CYAN, foreground=NAVY, font=(FONT, 10, "bold"),
                    padding=(14, 7), borderwidth=0)
        s.map("Accent.TButton", background=[("active", "#22D3EE"), ("disabled", LINE)],
              foreground=[("disabled", MUTED)])
        s.configure("Ghost.TButton", background=PANEL2, foreground=TXT, padding=(14, 7), borderwidth=0)
        s.map("Ghost.TButton", background=[("active", LINE), ("disabled", PANEL)],
              foreground=[("disabled", MUTED)])
        s.configure("TCheckbutton", background=NAVY, foreground=TXT)
        s.map("TCheckbutton", background=[("active", NAVY)])
        s.configure("Horizontal.TProgressbar", troughcolor=PANEL, background=CYAN, borderwidth=0)
        s.configure("Vertical.TScrollbar", background=PANEL2, troughcolor=PANEL, borderwidth=0,
                    arrowcolor=MUTED)

    # ------------------------------------------------------------------ construccion
    def btn(self, parent, text, cmd, accent=False, needs=None):
        b = ttk.Button(parent, text=text, command=cmd, style="Accent.TButton" if accent else "Ghost.TButton")
        self._btns.append((b, needs))
        return b

    def _sync_buttons(self):
        for b, needs in self._btns:
            ok = (not self.busy) and (needs() if needs else True)
            b.state(["!disabled"] if ok else ["disabled"])

    def tree(self, parent, cols, mode="extended"):
        wrap = ttk.Frame(parent)
        t = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", selectmode=mode)
        for key, title, w in cols:
            t.heading(key, text=title)
            t.column(key, width=w, anchor="w", stretch=(w >= 200))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.tag_configure("odd", background=PANEL2)
        t.tag_configure("sec", background=NAVY, foreground=CYAN, font=(FONT, 10, "bold"))
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return wrap, t

    def _build(self):
        head = tk.Frame(self, bg=PANEL, padx=22, pady=14)
        head.pack(fill="x")
        left = tk.Frame(head, bg=PANEL)
        left.pack(side="left")
        tk.Label(left, text=APP.upper(), bg=PANEL, fg=CYAN, font=(FONT, 20, "bold")).pack(anchor="w")
        tk.Label(left, text="Inventario, drivers y actualizaciones en un solo lugar", bg=PANEL, fg=MUTED,
                 font=(FONT, 10)).pack(anchor="w")
        right = tk.Frame(head, bg=PANEL)
        right.pack(side="right")
        adm = be.is_admin()
        self.lbl_admin = tk.Label(right, text="ADMINISTRADOR" if adm else "SIN PRIVILEGIOS DE ADMIN",
                                  bg=OK if adm else WARN, fg=NAVY, font=(FONT, 9, "bold"), padx=10, pady=4)
        self.lbl_admin.pack(side="left", padx=(0, 8))
        wg = bool(be.winget_path())
        tk.Label(right, text="winget OK" if wg else "winget no encontrado", bg=OK if wg else ERR, fg=NAVY,
                 font=(FONT, 9, "bold"), padx=10, pady=4).pack(side="left")
        if be.IS_WIN and not adm:
            ttk.Button(right, text="Reiniciar como administrador", style="Ghost.TButton",
                       command=self.relaunch_admin).pack(side="left", padx=(8, 0))

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=16, pady=(10, 0))
        self._tab_equipo()
        self._tab_drivers()
        self._tab_programas()
        self._tab_oem()

        logf = tk.Frame(self, bg=NAVY)
        logf.pack(fill="x", padx=16, pady=(8, 0))
        bar = tk.Frame(logf, bg=NAVY)
        bar.pack(fill="x")
        tk.Label(bar, text="REGISTRO", bg=NAVY, fg=CYAN, font=(FONT, 9, "bold")).pack(side="left")
        for txt, cmd in (("Limpiar", lambda: self.txt.delete("1.0", "end")), ("Copiar", self.copy_log)):
            tk.Button(bar, text=txt, command=cmd, bg=NAVY, fg=MUTED, bd=0, activebackground=NAVY,
                      activeforeground=CYAN, cursor="hand2", font=(FONT, 9)).pack(side="right", padx=6)
        self.txt = tk.Text(logf, height=8, bg="#07162B", fg="#B6E3F0", insertbackground=CYAN, bd=0,
                           font=("Consolas", 9), wrap="word", padx=8, pady=6)
        self.txt.pack(fill="x")
        for tag, col in (("err", ERR), ("ok", OK), ("head", CYAN)):
            self.txt.tag_configure(tag, foreground=col)

        sb = tk.Frame(self, bg=PANEL, padx=16, pady=7)
        sb.pack(fill="x", pady=(8, 0))
        tk.Label(sb, textvariable=self.status, bg=PANEL, fg=TXT, font=(FONT, 9)).pack(side="left")
        self.btn_cancel = ttk.Button(sb, text="Cancelar", style="Ghost.TButton", command=self.cancel.set)
        self.btn_cancel.pack(side="right")
        self.btn_cancel.state(["disabled"])
        self.pb = ttk.Progressbar(sb, mode="indeterminate", length=160)
        self.pb.pack(side="right", padx=10)
        self._sync_buttons()

    def _tab_equipo(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="Equipo")
        cards = tk.Frame(f, bg=NAVY)
        cards.pack(fill="x")
        self.cards = {}
        for i, (key, title) in enumerate((("name", "Nombre del equipo"), ("bios", "Version de BIOS"),
                                          ("os", "Sistema operativo"))):
            c = tk.Frame(cards, bg=PANEL, padx=16, pady=12, highlightbackground=LINE, highlightthickness=1)
            tk.Label(c, text=title.upper(), bg=PANEL, fg=CYAN, font=(FONT, 9, "bold")).pack(anchor="w")
            v = tk.Label(c, text="-", bg=PANEL, fg=TXT, font=(FONT, 16, "bold"), anchor="w", justify="left",
                         wraplength=330)
            v.pack(anchor="w", pady=(2, 0))
            sub = tk.Label(c, text="", bg=PANEL, fg=MUTED, font=(FONT, 9), anchor="w", justify="left",
                           wraplength=330)
            sub.pack(anchor="w")
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            cards.columnconfigure(i, weight=1, uniform="c")
            self.cards[key] = (v, sub)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=10)
        self.btn(row, "Actualizar datos", self.refresh_info, accent=True).pack(side="left")
        self.btn(row, "Copiar al portapapeles", self.copy_info, needs=lambda: bool(self.info)).pack(side="left", padx=8)
        self.btn(row, "Exportar informe (.txt)", self.export_info, needs=lambda: bool(self.info)).pack(side="left")
        self.btn(row, "Enviar a Bitacora TI", self.send_bitacora, accent=True,
                 needs=lambda: bool(self.info)).pack(side="right")
        self.btn(row, "Exportar ficha (.json)", self.export_json,
                 needs=lambda: bool(self.info)).pack(side="right", padx=8)
        w, self.t_info = self.tree(f, [("campo", "Caracteristica", 230), ("valor", "Detalle", 700)], "browse")
        w.pack(fill="both", expand=True)

    def _tab_drivers(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="Drivers pendientes")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(0, 10))
        self.btn(row, "Buscar pendientes", self.scan_drivers, accent=True).pack(side="left")
        self.btn(row, "Instalar seleccionados", lambda: self.install_drivers(False),
                 needs=lambda: bool(self.pending)).pack(side="left", padx=8)
        self.btn(row, "Instalar todos (Windows Update)", lambda: self.install_drivers(True),
                 needs=lambda: any(r["iid"].startswith("wu:") for r in self.pending)).pack(side="left")
        self.btn(row, "Exportar CSV", self.export_drivers, needs=lambda: bool(self.pending)).pack(side="right")
        tk.Label(f, text="Los drivers de Windows Update se instalan desde aqui. Los dispositivos del Administrador "
                         "de dispositivos sin driver se resuelven en la pestana Drivers del fabricante.",
                 bg=NAVY, fg=MUTED, font=(FONT, 9), wraplength=1100, justify="left").pack(anchor="w", pady=(0, 8))
        w, self.t_drv = self.tree(f, [("origen", "Origen", 190), ("dispositivo", "Dispositivo / paquete", 420),
                                      ("clase", "Clase", 100), ("fabricante", "Fabricante", 150),
                                      ("fecha", "Fecha driver", 100), ("mb", "MB", 60)])
        w.pack(fill="both", expand=True)

    def _tab_programas(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="Programas (winget)")
        has = lambda: bool(be.winget_path())
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(0, 10))
        self.btn(row, "Buscar actualizaciones", self.scan_upgrades, accent=True, needs=has).pack(side="left")
        self.btn(row, "Actualizar seleccionados", lambda: self.upgrade(False),
                 needs=lambda: has() and bool(self.upg_ids)).pack(side="left", padx=8)
        self.btn(row, "Actualizar todo", lambda: self.upgrade(True),
                 needs=lambda: has() and bool(self.upg_ids)).pack(side="left")
        ttk.Checkbutton(row, text="Incluir programas de version desconocida", variable=self.var_unknown
                        ).pack(side="right")
        w, self.t_upg = self.tree(f, [("name", "Programa", 320), ("id", "Id", 260), ("version", "Instalada", 120),
                                      ("available", "Disponible", 120), ("source", "Origen", 90)])
        w.pack(fill="both", expand=True)

    def _tab_oem(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="Drivers del fabricante")
        box = tk.Frame(f, bg=PANEL, padx=18, pady=14, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="x")
        self.oem_lbl = {}
        for i, (k, t) in enumerate((("equipo", "Equipo detectado"), ("tool", "Herramienta oficial"),
                                    ("estado", "Estado"), ("modo", "Modo"))):
            tk.Label(box, text=t.upper(), bg=PANEL, fg=CYAN, font=(FONT, 9, "bold")).grid(row=0, column=i, sticky="w", padx=(0, 30))
            l = tk.Label(box, text="-", bg=PANEL, fg=TXT, font=(FONT, 11, "bold"), anchor="w")
            l.grid(row=1, column=i, sticky="w", padx=(0, 30))
            self.oem_lbl[k] = l
        o = lambda k: (lambda: bool(self.oem and self.oem.get(k)))
        row = ttk.Frame(f)
        row.pack(fill="x", pady=12)
        self.btn(row, "Abrir pagina de drivers del fabricante", self.oem_page, accent=True,
                 needs=o("url")).pack(side="left")
        self.btn(row, "Instalar herramienta oficial", self.oem_install,
                 needs=lambda: bool(self.oem and self.oem.get("winget_id") and be.winget_path())).pack(side="left", padx=8)
        self.btn(row, "Abrir herramienta", self.oem_launch, needs=o("gui_exe")).pack(side="left")
        row2 = ttk.Frame(f)
        row2.pack(fill="x")
        ready = lambda: bool(self.oem and self.oem.get("auto") and self.oem.get("exe"))
        self.btn(row2, "Buscar (solo consulta)", lambda: self.oem_run("scan"), needs=ready).pack(side="left")
        self.btn(row2, "Aplicar actualizaciones del fabricante", lambda: self.oem_run("apply"),
                 needs=ready).pack(side="left", padx=8)
        self.btn(row2, "Indicar ejecutable...", self.oem_browse, needs=lambda: bool(self.oem)).pack(side="left")
        self.oem_note = tk.Label(f, text="", bg=NAVY, fg=MUTED, font=(FONT, 10), justify="left", anchor="w",
                                 wraplength=1100)
        self.oem_note.pack(anchor="w", pady=16)

    # ------------------------------------------------------------------ hilos y log
    def log(self, text):
        self.q.put(("log", text))

    def _write(self, text):
        tag = "err" if text.startswith(("X ", "Error")) else "ok" if text.startswith("OK ") else \
            "head" if text.startswith("---") else None
        self.txt.insert("end", f"[{datetime.datetime.now():%H:%M:%S}] {text}\n", tag)
        self.txt.see("end")

    def _pump(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._write(payload)
                else:
                    done, res, err, label = payload
                    self.busy = False
                    self.pb.stop()
                    self.btn_cancel.state(["disabled"])
                    self._sync_buttons()
                    if err:
                        self.status.set("Error: " + label)
                        self._write(f"X {label}: {err}")
                    else:
                        self.status.set("Listo")
                        if done:
                            done(res)
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def run_task(self, label, fn, done=None):
        if self.busy:
            messagebox.showinfo(APP, "Hay una tarea en curso. Espera a que termine o cancelala.")
            return
        self.busy = True
        self.cancel.clear()
        self.status.set(label)
        self._write("--- " + label)
        self.pb.start(12)
        self.btn_cancel.state(["!disabled"])
        self._sync_buttons()

        def work():
            try:
                res, err = fn(), None
            except Exception as e:  # el error se muestra en el log
                res, err = None, e
            self.q.put(("done", (done, res, err, label)))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ equipo
    def refresh_info(self):
        self.run_task("Leyendo informacion del equipo...", be.collect_sysinfo, self._info_done)

    def _info_done(self, d):
        self.info = d
        h = be.headline(d)
        self.cards["name"][0].config(text=h["name"])
        self.cards["name"][1].config(text=h["name_sub"])
        self.cards["bios"][0].config(text=h["bios"])
        self.cards["bios"][1].config(text=h["bios_sub"])
        self.cards["os"][0].config(text=h["os"])
        self.cards["os"][1].config(text=h["os_build"])
        self.t_info.delete(*self.t_info.get_children())
        for title, rows in be.sysinfo_sections(d):
            self.t_info.insert("", "end", values=(title.upper(), ""), tags=("sec",))
            for i, (k, v) in enumerate(rows):
                self.t_info.insert("", "end", values=(k, v), tags=("odd",) if i % 2 else ())
        self.refresh_oem()
        self._write(f"OK Equipo {h['name']} · BIOS {h['bios']} · {h['os']}")

    def copy_info(self):
        self.clipboard_clear()
        self.clipboard_append(be.sysinfo_text(self.info))
        self.status.set("Informe copiado al portapapeles")

    def export_info(self):
        name = (self.info or {}).get("Name", "equipo")
        p = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=f"Informe_{name}_{datetime.date.today()}.txt",
                                         filetypes=[("Texto", "*.txt")])
        if p:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(f"Informe tecnico - {datetime.datetime.now():%Y-%m-%d %H:%M}\n\n" + be.sysinfo_text(self.info))
            self._write(f"OK Informe guardado en {p}")

    def export_json(self):
        name = (self.info or {}).get("Name", "equipo")
        p = filedialog.asksaveasfilename(defaultextension=".json", initialfile=f"Ficha_{name}_{datetime.date.today()}.json",
                                         filetypes=[("Ficha SoporteTI", "*.json")])
        if p:
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"ficha": self.info}, fh, ensure_ascii=False, indent=2)
            self._write(f"OK Ficha guardada en {p} (importela en Bitacora TI > Equipos)")

    def send_bitacora(self):
        cfg = be.load_config()
        win = tk.Toplevel(self)
        win.title("Enviar a Bitacora TI")
        win.configure(bg=NAVY)
        win.transient(self)
        win.grab_set()
        win.resizable(False, False)
        frm = ttk.Frame(win, padding=18)
        frm.pack(fill="both", expand=True)
        campos = [("server", "Servidor (ej. http://10.0.0.5:5000)", cfg.get("server", "")),
                  ("token", "Token de SoporteTI", cfg.get("token", "")),
                  ("numero_activo", "N\u00b0 de activo *", ""), ("area", "Area / servicio", ""),
                  ("ubicacion", "Ubicacion fisica", ""), ("responsable", "Responsable / usuario", ""),
                  ("tecnico", "Tecnico", cfg.get("tecnico", "")), ("nota", "Nota para la bitacora (opcional)", "")]
        ent = {}
        for i, (k, lbl, val) in enumerate(campos):
            ttk.Label(frm, text=lbl).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 12))
            e = ttk.Entry(frm, width=44, show="*" if k == "token" else "")
            e.insert(0, val)
            e.grid(row=i, column=1, sticky="ew", pady=4)
            ent[k] = e
        (ent["numero_activo"] if cfg.get("server") else ent["server"]).focus_set()

        def enviar():
            d = {k: e.get().strip() for k, e in ent.items()}
            if not d["server"] or not d["token"] or not d["numero_activo"]:
                messagebox.showwarning(APP, "Servidor, token y numero de activo son obligatorios.", parent=win)
                return
            be.save_config({"server": d["server"], "token": d["token"], "tecnico": d["tecnico"]})
            server, token = d.pop("server"), d.pop("token")
            payload = {k: v for k, v in d.items() if v}
            payload["ficha"] = self.info
            win.destroy()
            self.run_task(f"Enviando ficha de {payload['numero_activo']} a Bitacora TI...",
                          lambda: be.send_to_bitacora(server, token, payload), self._bitacora_done)

        row = ttk.Frame(frm)
        row.grid(row=len(campos), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(row, text="Cancelar", style="Ghost.TButton", command=win.destroy).pack(side="right")
        ttk.Button(row, text="Enviar", style="Accent.TButton", command=enviar).pack(side="right", padx=8)
        win.bind("<Return>", lambda _e: enviar())
        win.bind("<Escape>", lambda _e: win.destroy())

    def _bitacora_done(self, r):
        msg = f"Equipo {r['numero_activo']} {r['accion']} en Bitacora TI."
        self._write("OK " + msg)
        messagebox.showinfo(APP, msg)

    # ------------------------------------------------------------------ drivers
    def scan_drivers(self):
        self.run_task("Buscando drivers pendientes...", lambda: be.list_pending_drivers(self.log), self._drivers_done)

    def _drivers_done(self, rows):
        self.pending = rows
        self.t_drv.delete(*self.t_drv.get_children())
        for i, r in enumerate(rows):
            self.t_drv.insert("", "end", iid=r["iid"], tags=("odd",) if i % 2 else (),
                              values=(r["origen"], r["dispositivo"], r["clase"], r["fabricante"], r["fecha"], r["mb"]))
        self._sync_buttons()
        self._write(f"OK {len(rows)} elemento(s) pendiente(s)." if rows else "OK No hay drivers pendientes.")

    def install_drivers(self, everything):
        sel = [r["iid"] for r in self.pending] if everything else list(self.t_drv.selection())
        ids = [i[3:] for i in sel if i.startswith("wu:")]
        if not ids:
            messagebox.showinfo(APP, "Selecciona al menos un driver de Windows Update.")
            return
        if not messagebox.askyesno(APP, f"Se instalaran {len(ids)} driver(s). Puede requerir reiniciar el equipo. Continuar?"):
            return

        def done(rc):
            self._write("OK Instalacion terminada. Vuelve a buscar para confirmar." if rc == 0
                        else f"X Instalacion termino con codigo {rc}.")
        self.run_task("Instalando drivers...", lambda: be.install_wu_drivers(ids, self.log, self.cancel), done)

    def export_drivers(self):
        p = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=f"drivers_pendientes_{datetime.date.today()}.csv",
                                         filetypes=[("CSV", "*.csv")])
        if not p:
            return
        with open(p, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["Origen", "Dispositivo", "Clase", "Fabricante", "Fecha driver", "MB"])
            for r in self.pending:
                w.writerow([r["origen"], r["dispositivo"], r["clase"], r["fabricante"], r["fecha"], r["mb"]])
        self._write(f"OK CSV guardado en {p}")

    # ------------------------------------------------------------------ winget
    def scan_upgrades(self):
        inc = self.var_unknown.get()
        self.run_task("Buscando actualizaciones de programas...", lambda: be.winget_list_upgrades(inc), self._upgrades_done)

    def _upgrades_done(self, rows):
        self.t_upg.delete(*self.t_upg.get_children())
        self.upg_ids = {}
        for i, r in enumerate(rows):
            iid = f"p{i}"
            self.upg_ids[iid] = r["id"]
            self.t_upg.insert("", "end", iid=iid, tags=("odd",) if i % 2 else (),
                              values=(r["name"], r["id"], r["version"], r["available"], r["source"]))
        self._sync_buttons()
        self._write(f"OK {len(rows)} programa(s) con actualizacion." if rows else "OK Todos los programas estan al dia.")

    def upgrade(self, everything):
        ids = None if everything else [self.upg_ids[i] for i in self.t_upg.selection()]
        if ids is not None and not ids:
            messagebox.showinfo(APP, "Selecciona al menos un programa.")
            return
        what = "todos los programas" if ids is None else f"{len(ids)} programa(s)"
        if not messagebox.askyesno(APP, f"Se actualizaran {what} con winget. Los programas abiertos pueden cerrarse. Continuar?"):
            return
        inc = self.var_unknown.get()

        def done(fails):
            self._write("OK Actualizacion terminada." if not fails else f"X {fails} actualizacion(es) con error.")
            self.scan_upgrades()
        self.run_task("Actualizando programas...", lambda: be.winget_upgrade(ids, self.log, self.cancel, inc), done)

    # ------------------------------------------------------------------ fabricante
    def refresh_oem(self):
        d = self.info or {}
        self.oem = be.oem_profile(d.get("Manufacturer", ""), d.get("Model", ""), d.get("Serial", ""))
        p = self.oem
        found = bool(p.get("exe") or p.get("gui_exe"))
        self.oem_lbl["equipo"].config(text=f"{d.get('Manufacturer', '-')} {d.get('Model', '')}".strip())
        self.oem_lbl["tool"].config(text=p["tool"] or "No disponible")
        self.oem_lbl["estado"].config(text="Instalada" if found else "No instalada", fg=OK if found else WARN)
        self.oem_lbl["modo"].config(text="Automatico" if p["auto"] else "Guiado")
        notes = {
            "dell": "Dell: con Dell Command | Update instalado se puede buscar y aplicar drivers, BIOS y firmware sin abrir la interfaz.",
            "hp": "HP: con HP Image Assistant se buscan y aplican drivers de forma automatica. Si no lo encuentra, usa 'Indicar ejecutable'.",
            "lenovo": "Lenovo: instala Lenovo System Update y abrelo desde aqui; la pagina oficial se abre con el numero de serie.",
            "acer": "Acer: no hay herramienta con linea de comandos; usa la pagina oficial de drivers con el modelo del equipo.",
        }
        self.oem_note.config(text=notes.get(p["vendor"], "Fabricante sin herramienta propia: se abre una busqueda de drivers para este modelo."))
        self._sync_buttons()

    def oem_page(self):
        webbrowser.open(self.oem["url"])

    def oem_install(self):
        wid = self.oem["winget_id"]
        self.run_task(f"Instalando {self.oem['tool']}...", lambda: be.winget_install(wid, self.log, self.cancel),
                      lambda rc: (self.refresh_oem(), self._write("OK Herramienta instalada." if rc == 0 else f"X winget devolvio {rc}")))

    def oem_launch(self):
        subprocess.Popen([self.oem["gui_exe"]])

    def oem_run(self, mode):
        if mode == "apply" and not messagebox.askyesno(APP, f"Se aplicaran las actualizaciones de {self.oem['tool']}. Continuar?"):
            return
        prof = self.oem
        self.run_task(f"{self.oem['tool']}: {'buscando' if mode == 'scan' else 'aplicando'}...",
                      lambda: be.run_oem(prof, mode, self.log, self.cancel),
                      lambda rc: self._write(f"OK {prof['tool']} termino (codigo {rc})."))

    def oem_browse(self):
        p = filedialog.askopenfilename(title="Selecciona el ejecutable de la herramienta", filetypes=[("Ejecutable", "*.exe")])
        if p:
            self.oem["gui_exe" if self.oem["vendor"] == "lenovo" else "exe"] = p
            self.refresh_oem()

    # ------------------------------------------------------------------ varios
    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.txt.get("1.0", "end"))
        self.status.set("Registro copiado")

    def relaunch_admin(self):
        import ctypes
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(f'"{a}"' for a in args), None, 1)
        if r > 32:
            self.destroy()


def main():
    if be.IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()


if __name__ == "__main__":
    main()
