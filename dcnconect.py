#!/usr/bin/env python3
import os
import re
import sys
import json
import glob
import shutil
import subprocess
import datetime
import time
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import serial
from serial.tools import list_ports

APP_NAME = "DCNConect"

def obtener_directorio_datos():
    """Directorio de datos por usuario, compatible con Windows, Linux y macOS."""
    if os.name == "nt":
        raiz = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    elif sys.platform == "darwin":
        raiz = os.path.expanduser("~/Library/Application Support")
    else:
        raiz = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    return os.path.join(raiz, APP_NAME)

BASE_DIR = obtener_directorio_datos()
FOLDERS_ROOT = os.path.join(BASE_DIR, "carpetas")
META_FILE = os.path.join(BASE_DIR, "carpetas_cnc.json")
HIST_FILE = os.path.join(BASE_DIR, "historial_envios.json")
DIAG_FILE = os.path.join(BASE_DIR, "diagnostico_transmisiones.jsonl")
TOTAL_SLOTS = 30

XON = b"\x11"
XOFF = b"\x13"
PAUSA_ENTRE_LINEAS = 0.035

def ruta_recurso(nombre):
    """Localiza recursos junto al script o dentro del paquete PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nombre)

COMANDOS_FADAL = [
    ("TA,1", "Recibir programa desde Raspberry Pi (puerto RS232)"),
    ("TA,1,1", "Recibir programa conservando número Oxxxx"),
    ("PU,2", "Enviar programa desde la Fadal hacia la Raspberry"),
    ("CD,8", "Configurar puerto serie a 9600 baudios (7E1)"),
    ("CD,10", "Configurar puerto serie a 19200 baudios"),
    ("CD,11", "Configurar puerto serie a 38400 baudios"),
    ("PR", "Listar programas guardados en memoria de la Fadal"),
    ("PA,Oxxxx", "Activar programa específico (ej. PA,O1001)"),
    ("DE,Oxxxx", "Borrar programa de la memoria de la Fadal"),
    ("ME", "Entrar al menú principal / modo manual"),
    ("AU", "Modo automático (ejecución de programa)"),
    ("SL", "Modo línea por línea (Single Step)"),
    ("HO", "Enviar todos los ejes a Home (Cero máquina)"),
    ("CS", "Home rápido / Cold Start en marcas"),
    ("SETX / SETY / SETZ", "Fijar cero de pieza en X, Y o Z"),
    ("DF", "Ver tabla de compensación de herramientas (Offsets)"),
    ("DT", "Ver tabla de diámetros de herramientas"),
    ("G00 / G01", "Posicionamiento rápido / Interpolación lineal"),
    ("G02 / G03", "Interpolación circular horaria / antihoraria"),
    ("M03 / M04 / M05", "Husillo horario / antihorario / detener husillo"),
    ("M06 Txx", "Cambio automático de herramienta número xx"),
    ("M08 / M09", "Encender / apagar refrigerante (Coolant)"),
    ("M30", "Fin de programa y rebobinado al inicio"),
]


class DCNConectApp:
    def __init__(self, root, icon_path=""):
        self.root = root
        self.icon_path = icon_path
        self.root.title("DCNConect — Control RS-232 para CNC Fadal")
        self.root.geometry("1120x720")
        self.root.minsize(900, 600)
        self.root.protocol("WM_DELETE_WINDOW", self.cerrar_aplicacion)
        self.root.configure(bg="#141820")

        self.icon_img = None
        self.folder_img = None
        if icon_path and os.path.isfile(icon_path):
            try:
                self.icon_img = tk.PhotoImage(file=icon_path)
                ancho = max(1, self.icon_img.width())
                alto = max(1, self.icon_img.height())
                factor = max(1, (max(ancho, alto) + 95) // 96)
                if factor > 1:
                    self.icon_img = self.icon_img.subsample(factor, factor)
                self.root.iconphoto(True, self.icon_img)
            except Exception:
                self.icon_img = None
        self.folder_img = self.crear_icono_carpeta()

        self.ser = None
        self.puerto_seleccionado = None
        self.baudios_seleccionados = 9600
        self.modo_prueba = False
        self.slot_activo = 1
        self.archivo_seleccionado = None
        self.lineas_preparadas = []
        self.enviando = False
        self.detener_flag = False
        self.pausado_xonxoff = False
        self.alerta_activa = False
        self.alerta_parpadeo_estado = False
        self.ventana_comandos = None
        self.ventana_historial = None
        self.diagnostico_actual = None
        self.ultimo_diagnostico = None

        os.makedirs(FOLDERS_ROOT, exist_ok=True)
        self.meta = self.cargar_json(META_FILE, {})
        self.normalizar_meta()
        for i in range(1, TOTAL_SLOTS + 1):
            os.makedirs(self.ruta_slot(i), exist_ok=True)

        self.historial = self.cargar_json(HIST_FILE, [])

        self.frame_conexion = tk.Frame(self.root, bg="#141820")
        self.frame_operacion = tk.Frame(self.root, bg="#141820")

        self.construir_pantalla_1()
        self.construir_pantalla_2()

        self.seleccionar_slot(1, abrir_panel=False)
        self.frame_conexion.pack(fill="both", expand=True)
        self.verificar_conexion_loop()
        self.loop_parpadeo_alerta()

    def crear_icono_carpeta(self):
        """Crea un icono ligero para que cada memoria visual parezca una carpeta."""
        try:
            img = tk.PhotoImage(width=52, height=40)
            img.put("#f5c542", to=(5, 10, 47, 36))
            img.put("#ffd866", to=(9, 6, 25, 13))
            img.put("#e1a928", to=(5, 31, 47, 36))
            img.put("#fff0a6", to=(9, 13, 44, 16))
            return img
        except Exception:
            return None

    def cargar_json(self, ruta, defecto):
        if os.path.exists(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return defecto
        return defecto

    def guardar_json(self, ruta, data):
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def normalizar_meta(self):
        for i in range(1, TOTAL_SLOTS + 1):
            key = f"{i:02d}"
            if key not in self.meta:
                self.meta[key] = {"nombre": f"Carpeta {i:02d}", "archivo": ""}
        self.guardar_json(META_FILE, self.meta)

    def registrar_historial(self, estado, detalle):
        entrada = {
            "fecha": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "carpeta": f"{self.slot_activo:02d}",
            "archivo": os.path.basename(self.archivo_seleccionado) if self.archivo_seleccionado else "Sin archivo",
            "baudios": self.baudios_seleccionados,
            "estado": estado,
            "detalle": detalle,
        }
        self.historial.insert(0, entrada)
        self.historial = self.historial[:120]
        self.guardar_json(HIST_FILE, self.historial)

    def iniciar_diagnostico(self, lineas):
        """Prepara un registro detallado sin alterar el protocolo Fadal."""
        self.diagnostico_actual = {
            "inicio": datetime.datetime.now().isoformat(timespec="seconds"),
            "archivo": os.path.basename(self.archivo_seleccionado) if self.archivo_seleccionado else "Sin archivo",
            "ruta_archivo": self.archivo_seleccionado or "",
            "puerto": self.puerto_seleccionado or "PRUEBA_SIMULADA",
            "baudios": self.baudios_seleccionados,
            "formato_serial": "7E1",
            "xonxoff": {
                "configurado": not self.modo_prueba,
                "modo": "automático gestionado por pyserial" if not self.modo_prueba else "simulación",
                "eventos_observados": [],
                "nota": "El driver gestiona XON/XOFF y no expone cada carácter recibido."
            },
            "lineas_preparadas": len(lineas),
            "lineas_enviadas": 0,
            "bytes_preparados": 0,
            "bytes_escritos": 0,
            "ultimo_numero_linea": 0,
            "ultimo_contenido": "",
            "pausa_entre_lineas_segundos": PAUSA_ENTRE_LINEAS,
            "estado": "EN_CURSO",
        }
        self._inicio_diagnostico_monotonic = time.monotonic()

    def actualizar_diagnostico_linea(self, numero, contenido, preparados, escritos):
        if not self.diagnostico_actual:
            return
        self.diagnostico_actual["lineas_enviadas"] = numero
        self.diagnostico_actual["bytes_preparados"] += preparados
        self.diagnostico_actual["bytes_escritos"] += escritos
        self.diagnostico_actual["ultimo_numero_linea"] = numero
        self.diagnostico_actual["ultimo_contenido"] = contenido[:120]

    def finalizar_diagnostico(self, estado, detalle=""):
        if not self.diagnostico_actual:
            return
        registro = dict(self.diagnostico_actual)
        registro["fin"] = datetime.datetime.now().isoformat(timespec="seconds")
        registro["duracion_segundos"] = round(time.monotonic() - self._inicio_diagnostico_monotonic, 3)
        registro["estado"] = estado
        registro["detalle"] = detalle
        os.makedirs(BASE_DIR, exist_ok=True)
        with open(DIAG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.ultimo_diagnostico = registro
        self.diagnostico_actual = None

    def ruta_slot(self, idx):
        return os.path.join(FOLDERS_ROOT, f"{idx:02d}")

    def archivo_en_slot(self, idx):
        key = f"{idx:02d}"
        guardado = self.meta.get(key, {}).get("archivo", "")
        if guardado and os.path.isfile(guardado):
            return guardado
        carpeta = self.ruta_slot(idx)
        archivos = [
            os.path.join(carpeta, fn) for fn in os.listdir(carpeta)
            if os.path.isfile(os.path.join(carpeta, fn))
        ]
        return archivos[0] if archivos else None

    def activar_alerta_amarilla(self, motivo):
        self.alerta_activa = True
        self.lbl_alerta.config(text=f"⚠️ ALERTA: {motivo}", fg="#f1c40f")
        self.lbl_progreso.config(text=motivo, fg="#f1c40f")

    def limpiar_alerta_amarilla(self, mensaje_ok="Listo para enviar"):
        self.alerta_activa = False
        self.alerta_parpadeo_estado = False
        self.lbl_alerta.config(text="", bg="#141820")
        self.lbl_progreso.config(text=mensaje_ok, fg="#00d4ff")

    def loop_parpadeo_alerta(self):
        if self.alerta_activa:
            self.alerta_parpadeo_estado = not self.alerta_parpadeo_estado
            if self.alerta_parpadeo_estado:
                self.lbl_alerta.config(bg="#7d6608", fg="#fff200")
                self.btn_detener.config(bg="#f1c40f", fg="#11141a")
            else:
                self.lbl_alerta.config(bg="#141820", fg="#f1c40f")
                if self.btn_detener.cget("text") == "DETENIDO":
                    self.btn_detener.config(bg="#9a7d0a", fg="#11141a")
                else:
                    self.btn_detener.config(bg="#c0392b", fg="white")
        else:
            self.lbl_alerta.config(bg="#141820")
            if self.btn_detener.cget("text") == "DETENIDO":
                self.btn_detener.config(bg="#d68910", fg="#11141a")
            else:
                self.btn_detener.config(bg="#c0392b", fg="white")

        self.root.after(400, self.loop_parpadeo_alerta)

    def abrir_lista_comandos(self):
        if self.ventana_comandos and tk.Toplevel.winfo_exists(self.ventana_comandos):
            self.ventana_comandos.lift()
            return

        win = tk.Toplevel(self.root)
        win.title("📑 Lista de Comandos Fadal")
        win.geometry("700x500")
        win.configure(bg="#141820")
        self.ventana_comandos = win

        tk.Label(
            win, text="📑 Comandos Rápidos Fadal CNC 88 / VMC 4020",
            font=("Sans", 14, "bold"), fg="#00d4ff", bg="#141820"
        ).pack(pady=(12, 8))

        cont = tk.Frame(win, bg="#141820")
        cont.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        canvas = tk.Canvas(cont, bg="#141820", highlightthickness=0)
        scrollbar = tk.Scrollbar(cont, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg="#141820")

        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        for idx, (cmd, desc) in enumerate(COMANDOS_FADAL):
            fila_bg = "#1c222d" if idx % 2 == 0 else "#181e28"
            fila = tk.Frame(scroll_frame, bg=fila_bg)
            fila.pack(fill="x", pady=2)

            tk.Label(
                fila, text=cmd, width=20, anchor="w",
                font=("Monospace", 11, "bold"), fg="#2ecc71", bg=fila_bg, padx=10, pady=6
            ).pack(side="left")

            tk.Label(
                fila, text=desc, anchor="w",
                font=("Sans", 10), fg="#ecf0f1", bg=fila_bg, padx=8, pady=6
            ).pack(side="left", fill="x", expand=True)

    def abrir_historial(self):
        if self.ventana_historial and tk.Toplevel.winfo_exists(self.ventana_historial):
            self.ventana_historial.lift()
            return

        win = tk.Toplevel(self.root)
        win.title("🕒 Historial de Envíos — DCNConect")
        win.geometry("760x440")
        win.configure(bg="#141820")
        self.ventana_historial = win

        tk.Label(
            win, text="🕒 Historial de Envíos y Eventos RS-232",
            font=("Sans", 14, "bold"), fg="#00d4ff", bg="#141820"
        ).pack(pady=(12, 8))

        txt = tk.Text(win, bg="#1c222d", fg="#ecf0f1", font=("Monospace", 10), wrap="word")
        txt.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        if not self.historial:
            txt.insert("end", "Sin registros aún.\n")
        else:
            for item in self.historial:
                linea = (
                    f"[{item['fecha']}] Carpeta {item['carpeta']} | "
                    f"{item['archivo']} ({item['baudios']} bps) -> "
                    f"{item['estado']}: {item['detalle']}\n"
                )
                txt.insert("end", linea)
        txt.config(state="disabled")

    def cerrar_aplicacion(self):
        if self.enviando:
            if not messagebox.askyesno("Envío en curso", "Hay una transmisión activa. ¿Deseas cerrar la aplicación?"):
                return
            self.detener_flag = True
        self.cerrar_puerto_actual()
        self.root.destroy()

    def abrir_terminal(self):
        if os.name == "nt":
            try:
                subprocess.Popen(["cmd.exe", "/K", f"cd /d {BASE_DIR}"])
                return
            except Exception as exc:
                messagebox.showerror("Terminal", f"No se pudo abrir la terminal: {exc}")
                return
        terminales = [
            ["xfce4-terminal", "--working-directory", BASE_DIR],
            ["x-terminal-emulator", "--working-directory", BASE_DIR],
            ["konsole", "--workdir", BASE_DIR], ["lxterminal"], ["xterm"]
        ]
        for cmd in terminales:
            if shutil.which(cmd[0]):
                try:
                    subprocess.Popen(cmd); return
                except OSError:
                    pass
        messagebox.showerror("Terminal", "No se encontró un emulador de terminal instalado.")

    def construir_encabezado_comun(self, parent, es_pantalla_2=False):
        top = tk.Frame(parent, bg="#1c222d")
        top.pack(fill="x", padx=12, pady=(10, 6))

        tk.Button(
            top, text="📑 Comandos",
            font=("Sans", 11, "bold"), bg="#2980b9", fg="white",
            activebackground="#3498db", bd=0, padx=12, pady=7,
            command=self.abrir_lista_comandos
        ).pack(side="left", padx=6, pady=7)

        tk.Button(
            top, text="🕒 Historial",
            font=("Sans", 11, "bold"), bg="#34495e", fg="white",
            activebackground="#4b6584", bd=0, padx=10, pady=7,
            command=self.abrir_historial
        ).pack(side="left", padx=4, pady=7)

        if self.icon_img:
            tk.Label(top, image=self.icon_img, bg="#1c222d").pack(side="left", padx=(12, 4))

        tk.Label(
            top, text="DCNConect · Control RS-232",
            font=("Segoe UI", 17, "bold"), fg="#00d4ff", bg="#1c222d"
        ).pack(side="left", expand=True, pady=7)

        tk.Button(
            top, text="⬛",
            font=("Sans", 13, "bold"), bg="#11141a", fg="#2ecc71",
            activebackground="#2c3e50", bd=1, relief="solid", padx=12, pady=5,
            command=self.abrir_terminal
        ).pack(side="right", padx=6, pady=7)

        if es_pantalla_2:
            tk.Button(
                top, text="← Carpetas", font=("Sans", 10, "bold"),
                bg="#2c3e50", fg="white", bd=0, padx=11, pady=6,
                command=self.ir_a_pantalla_1
            ).pack(side="right", padx=6, pady=7)

    def construir_pantalla_1(self):
        self.construir_encabezado_comun(self.frame_conexion, es_pantalla_2=False)

        estado_bar = tk.Frame(self.frame_conexion, bg="#141820")
        estado_bar.pack(fill="x", padx=16, pady=(2, 4))

        info_izq = tk.Frame(estado_bar, bg="#141820")
        info_izq.pack(side="left")

        self.lbl_estado = tk.Label(
            info_izq, text="Buscando adaptador USB RS232...",
            font=("Sans", 11, "bold"), fg="#f1c40f", bg="#141820"
        )
        self.lbl_estado.pack(anchor="w")

        self.lbl_puerto = tk.Label(
            info_izq, text="Puerto: Ninguno | 9600 7E1 XON/XOFF",
            font=("Sans", 9), fg="#95a5a6", bg="#141820"
        )
        self.lbl_puerto.pack(anchor="w")

        controles_der = tk.Frame(estado_bar, bg="#141820")
        controles_der.pack(side="right")

        tk.Label(controles_der, text="Puerto:", font=("Sans", 9, "bold"), fg="#bdc3c7", bg="#141820").pack(side="left", padx=(0, 3))
        self.combo_puerto = ttk.Combobox(controles_der, values=["Auto"], width=12, state="readonly")
        self.combo_puerto.set("Auto")
        self.combo_puerto.pack(side="left", padx=(0, 8))
        self.combo_puerto.bind("<<ComboboxSelected>>", self.cambio_config_serial)

        tk.Label(controles_der, text="Baudios:", font=("Sans", 9, "bold"), fg="#bdc3c7", bg="#141820").pack(side="left", padx=(0, 3))
        self.combo_baud = ttk.Combobox(controles_der, values=["9600", "19200", "38400"], width=8, state="readonly")
        self.combo_baud.set("9600")
        self.combo_baud.pack(side="left", padx=(0, 8))
        self.combo_baud.bind("<<ComboboxSelected>>", self.cambio_config_serial)

        self.var_prueba = tk.BooleanVar(value=False)
        tk.Checkbutton(
            controles_der, text="Modo prueba", variable=self.var_prueba,
            font=("Sans", 9, "bold"), fg="#f1c40f", bg="#141820", selectcolor="#1c222d",
            activebackground="#141820", activeforeground="#f1c40f",
            command=self.toggle_modo_prueba
        ).pack(side="left", padx=(0, 8))

        self.btn_conectado = tk.Button(
            controles_der, text="ESPERANDO CNC...",
            font=("Sans", 11, "bold"), bg="#34495e", fg="#bdc3c7",
            state="disabled", bd=0, padx=14, pady=8,
            command=self.ir_a_pantalla_2
        )
        self.btn_conectado.pack(side="left")

        grid_container = tk.Frame(self.frame_conexion, bg="#141820")
        grid_container.pack(fill="both", expand=True, padx=14, pady=6)

        self.slot_buttons = {}
        idx = 1
        for r in range(5):
            grid_container.rowconfigure(r, weight=1)
            for c in range(6):
                grid_container.columnconfigure(c, weight=1)
                btn = tk.Button(
                    grid_container,
                    font=("Segoe UI", 9, "bold"),
                    bg="#1e2634", fg="#ecf0f1",
                    activebackground="#2c3e50", activeforeground="white",
                    bd=0, relief="flat", image=self.folder_img, compound="top",
                    command=lambda s=idx: self.seleccionar_slot(s, abrir_panel=False)
                )
                btn.bind("<Double-Button-1>", lambda e, s=idx: self.seleccionar_slot(s, abrir_panel=True))
                btn.bind("<Button-3>", lambda e, s=idx: self.menu_slot(e, s))
                btn.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
                self.slot_buttons[idx] = btn
                idx += 1

        acciones_slot = tk.Frame(self.frame_conexion, bg="#1c222d")
        acciones_slot.pack(fill="x", padx=12, pady=(4, 10))

        self.lbl_slot_info = tk.Label(
            acciones_slot, text="Carpeta 01 seleccionada",
            font=("Sans", 11, "bold"), fg="#ecf0f1", bg="#1c222d"
        )
        self.lbl_slot_info.pack(side="left", padx=12, pady=8)

        tk.Button(
            acciones_slot, text="Ir a envío →",
            font=("Sans", 10, "bold"), bg="#16a085", fg="white", bd=0, padx=12, pady=6,
            command=self.ir_a_pantalla_2
        ).pack(side="right", padx=6, pady=8)

        tk.Button(
            acciones_slot, text="Guardar archivo aquí",
            font=("Sans", 10, "bold"), bg="#2980b9", fg="white", bd=0, padx=10, pady=6,
            command=self.guardar_archivo_en_slot_actual
        ).pack(side="right", padx=6, pady=8)

        tk.Button(
            acciones_slot, text="Renombrar",
            font=("Sans", 10, "bold"), bg="#8e44ad", fg="white", bd=0, padx=10, pady=6,
            command=self.renombrar_slot_actual
        ).pack(side="right", padx=6, pady=8)

        self.refrescar_slots()

    def construir_pantalla_2(self):
        self.construir_encabezado_comun(self.frame_operacion, es_pantalla_2=True)

        self.lbl_top_info = tk.Label(
            self.frame_operacion, text="Panel de envío CNC", font=("Sans", 10, "bold"),
            fg="#2ecc71", bg="#141820"
        )
        self.lbl_top_info.pack(pady=(2, 2))

        self.lbl_archivo = tk.Label(
            self.frame_operacion,
            text="Ningún archivo seleccionado",
            font=("Sans", 13, "bold"), fg="#ecf0f1", bg="#141820"
        )
        self.lbl_archivo.pack(pady=(6, 4))

        self.lbl_progreso = tk.Label(
            self.frame_operacion,
            text="En Fadal escribe TA,1 y pulsa ENVIAR DATOS",
            font=("Sans", 11, "bold"), fg="#00d4ff", bg="#141820"
        )
        self.lbl_progreso.pack(pady=(0, 6))

        self.barra_progreso = ttk.Progressbar(
            self.frame_operacion, orient="horizontal", length=660, mode="determinate", maximum=100
        )
        self.barra_progreso.pack(pady=(0, 6))

        self.lbl_alerta = tk.Label(
            self.frame_operacion,
            text="",
            font=("Sans", 11, "bold"), fg="#f1c40f", bg="#141820", padx=14, pady=3
        )
        self.lbl_alerta.pack(pady=(0, 6))

        vista_frame = tk.Frame(self.frame_operacion, bg="#1c222d")
        vista_frame.pack(fill="both", expand=True, padx=24, pady=(0, 8))

        barra_vista = tk.Frame(vista_frame, bg="#1c222d")
        barra_vista.pack(fill="x", padx=8, pady=(6, 4))

        tk.Label(
            barra_vista, text="Vista previa / Preparación código G (7E1 + XON/XOFF + %)",
            font=("Sans", 10, "bold"), fg="#bdc3c7", bg="#1c222d"
        ).pack(side="left")

        tk.Button(
            barra_vista, text="Limpiar y preparar %",
            font=("Sans", 9, "bold"), bg="#8e44ad", fg="white", bd=0, padx=10, pady=4,
            command=self.preparar_archivo_actual
        ).pack(side="right")

        self.txt_preview = tk.Text(
            vista_frame, height=6, bg="#11141a", fg="#2ecc71",
            font=("Monospace", 9), wrap="none", state="disabled"
        )
        self.txt_preview.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        btn_frame = tk.Frame(self.frame_operacion, bg="#141820")
        btn_frame.pack(fill="x", padx=24, pady=(4, 14))

        for col in range(3):
            btn_frame.columnconfigure(col, weight=1)
        btn_frame.rowconfigure(0, weight=1)

        tk.Button(
            btn_frame, text="VER USB", font=("Segoe UI", 17, "bold"),
            bg="#2980b9", fg="white", activebackground="#3498db",
            bd=0, height=2, command=self.seleccionar_usb
        ).grid(row=0, column=0, sticky="nsew", padx=8, pady=4)

        self.btn_enviar = tk.Button(
            btn_frame, text="ENVIAR DATOS", font=("Segoe UI", 17, "bold"),
            bg="#27ae60", fg="white", activebackground="#2ecc71",
            bd=0, height=2, command=self.iniciar_envio
        )
        self.btn_enviar.grid(row=0, column=1, sticky="nsew", padx=8, pady=4)

        self.btn_detener = tk.Button(
            btn_frame, text="DETENER", font=("Segoe UI", 17, "bold"),
            bg="#c0392b", fg="white", activebackground="#e74c3c",
            bd=0, height=2, command=self.detener_envio
        )
        self.btn_detener.grid(row=0, column=2, sticky="nsew", padx=8, pady=4)

    def limpiar_lineas_gcode(self, ruta_archivo):
        with open(ruta_archivo, "r", errors="ignore") as f:
            crudas = f.readlines()

        limpias = []
        for raw in crudas:
            sin_ctrl = re.sub(r"[^\x20-\x7E\t]", "", raw).strip().upper()
            if sin_ctrl:
                limpias.append(sin_ctrl)

        if not limpias:
            return []

        if not limpias[0].startswith("%"):
            limpias.insert(0, "%")
        if not limpias[-1].startswith("%"):
            limpias.append("%")
        return limpias

    def preparar_archivo_actual(self):
        if not self.archivo_seleccionado or not os.path.isfile(self.archivo_seleccionado):
            self.lineas_preparadas = []
            self.actualizar_preview_ui([])
            return

        self.lineas_preparadas = self.limpiar_lineas_gcode(self.archivo_seleccionado)
        self.actualizar_preview_ui(self.lineas_preparadas)
        self.lbl_progreso.config(
            text=f"Preparado: {len(self.lineas_preparadas)} líneas listas (encapsulado %)",
            fg="#00d4ff"
        )

    def actualizar_preview_ui(self, lineas):
        self.txt_preview.config(state="normal")
        self.txt_preview.delete("1.0", "end")
        if not lineas:
            self.txt_preview.insert("end", "Sin líneas cargadas.\n")
        else:
            muestra = lineas[:40]
            self.txt_preview.insert("end", "\n".join(muestra))
            if len(lineas) > 40:
                self.txt_preview.insert("end", f"\n... ({len(lineas) - 40} líneas más)")
        self.txt_preview.config(state="disabled")

    def toggle_modo_prueba(self):
        self.modo_prueba = bool(self.var_prueba.get())
        self.cerrar_puerto_actual()
        self.verificar_conexion_loop()

    def cambio_config_serial(self, _event=None):
        try:
            self.baudios_seleccionados = int(self.combo_baud.get())
        except Exception:
            self.baudios_seleccionados = 9600
        self.cerrar_puerto_actual()

    def cerrar_puerto_actual(self):
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

    def refrescar_slots(self):
        for i in range(1, TOTAL_SLOTS + 1):
            key = f"{i:02d}"
            nombre = self.meta.get(key, {}).get("nombre", f"Carpeta {key}")
            arch = self.archivo_en_slot(i)
            sub = os.path.basename(arch) if arch else "(vacía)"
            texto = f"{key}\n{nombre}\n{sub}"

            if i == self.slot_activo:
                bg = "#1f618d"
            elif arch:
                bg = "#1e3a2f"
            else:
                bg = "#1e2634"

            self.slot_buttons[i].config(text=texto, bg=bg)

        key_act = f"{self.slot_activo:02d}"
        nom_act = self.meta[key_act]["nombre"]
        arch_act = self.archivo_en_slot(self.slot_activo)
        estado_arch = os.path.basename(arch_act) if arch_act else "sin archivo guardado"
        self.lbl_slot_info.config(text=f"Carpeta {key_act} ({nom_act}) — {estado_arch}")

    def seleccionar_slot(self, idx, abrir_panel=False):
        self.slot_activo = idx
        arch = self.archivo_en_slot(idx)
        if arch:
            self.archivo_seleccionado = arch
            self.lbl_archivo.config(text=f"Archivo: {os.path.basename(arch)}", fg="#2ecc71")
            self.preparar_archivo_actual()
        else:
            self.archivo_seleccionado = None
            self.lineas_preparadas = []
            self.actualizar_preview_ui([])
            self.lbl_archivo.config(text=f"Carpeta {idx:02d} vacía (usa VER USB o Guardar archivo aquí)", fg="#f1c40f")
        self.refrescar_slots()
        if abrir_panel:
            self.ir_a_pantalla_2()

    def menu_slot(self, event, idx):
        self.seleccionar_slot(idx, abrir_panel=False)
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Renombrar carpeta", command=self.renombrar_slot_actual)
        menu.add_command(label="Guardar archivo en esta carpeta", command=self.guardar_archivo_en_slot_actual)
        menu.add_command(label="Abrir panel de envío", command=self.ir_a_pantalla_2)
        menu.tk_popup(event.x_root, event.y_root)

    def renombrar_slot_actual(self):
        key = f"{self.slot_activo:02d}"
        actual = self.meta[key]["nombre"]
        nuevo = simpledialog.askstring("Renombrar carpeta", f"Nombre para carpeta {key}:", initialvalue=actual)
        if nuevo and nuevo.strip():
            self.meta[key]["nombre"] = nuevo.strip()[:22]
            self.guardar_json(META_FILE, self.meta)
            self.refrescar_slots()

    def guardar_archivo_en_slot_actual(self):
        origen = filedialog.askopenfilename(
            initialdir=os.path.expanduser("~"),
            title=f"Guardar programa en carpeta {self.slot_activo:02d}",
            filetypes=[("Programas CNC", "*.nc *.NC *.tap *.TAP *.txt *.TXT *.cnc *.CNC"), ("Todos", "*.*")]
        )
        if origen:
            destino = os.path.join(self.ruta_slot(self.slot_activo), os.path.basename(origen))
            shutil.copy2(origen, destino)
            key = f"{self.slot_activo:02d}"
            self.meta[key]["archivo"] = destino
            self.guardar_json(META_FILE, self.meta)
            self.seleccionar_slot(self.slot_activo, abrir_panel=False)
            messagebox.showinfo("Guardado", f"Archivo guardado en carpeta {key}.")

    def listar_puertos(self):
        """Devuelve puertos COM de Windows y ttyUSB/ttyACM de Linux."""
        try:
            puertos = [p.device for p in list_ports.comports()]
        except Exception:
            puertos = []
        if not puertos and os.name != "nt":
            puertos = glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")
        return sorted(set(puertos), key=lambda x: x.lower())

    def verificar_conexion_loop(self):
        puertos = self.listar_puertos()
        valores_combo = ["Auto"] + puertos
        if list(self.combo_puerto["values"]) != valores_combo:
            actual = self.combo_puerto.get()
            self.combo_puerto["values"] = valores_combo
            if actual not in valores_combo:
                self.combo_puerto.set("Auto")

        if self.modo_prueba:
            self.puerto_seleccionado = "PRUEBA_SIMULADA"
            self.lbl_estado.config(text="Modo prueba activo (simulación sin enviar a máquina)", fg="#f1c40f")
            self.lbl_puerto.config(text=f"Modo prueba | {self.baudios_seleccionados} 7E1 XON/XOFF")
            self.btn_conectado.config(text="CNC CONECTADO (PRUEBA) →", bg="#27ae60", fg="white", state="normal")
            if self.alerta_activa and not self.enviando and self.btn_detener.cget("text") != "DETENIDO":
                self.limpiar_alerta_amarilla("Modo prueba listo.")
            self.root.after(1500, self.verificar_conexion_loop)
            return

        sel = self.combo_puerto.get()
        puerto = puertos[0] if (sel == "Auto" and puertos) else (sel if sel in puertos else None)

        if puerto:
            try:
                if (
                    self.ser is None
                    or not self.ser.is_open
                    or self.ser.port != puerto
                    or self.ser.baudrate != self.baudios_seleccionados
                ):
                    self.cerrar_puerto_actual()
                    self.ser = serial.Serial(
                        port=puerto,
                        baudrate=self.baudios_seleccionados,
                        bytesize=serial.SEVENBITS,
                        parity=serial.PARITY_EVEN,
                        stopbits=serial.STOPBITS_ONE,
                        xonxoff=True,
                        timeout=0.1,
                        write_timeout=None,
                    )
                self.puerto_seleccionado = puerto
                self.lbl_estado.config(text="¡Conexión RS232 verificada con éxito!", fg="#2ecc71")
                self.lbl_puerto.config(text=f"Adaptador: {puerto} | {self.baudios_seleccionados} 7E1 XON/XOFF")
                self.btn_conectado.config(
                    text="CNC CONECTADO →",
                    bg="#27ae60", fg="white", state="normal"
                )
                if self.alerta_activa and not self.enviando and self.btn_detener.cget("text") != "DETENIDO":
                    self.limpiar_alerta_amarilla("Conexión restablecida. Listo para enviar.")
            except Exception:
                self.lbl_estado.config(text=f"Puerto {puerto} sin permiso o en uso", fg="#e67e22")
                self.btn_conectado.config(text="REVISAR PERMISOS", bg="#7f8c8d", fg="white", state="disabled")
                if self.enviando:
                    self.detener_flag = True
                self.activar_alerta_amarilla("Sin comunicación RS232 o puerto ocupado")
        else:
            self.cerrar_puerto_actual()
            self.puerto_seleccionado = None
            self.lbl_estado.config(text="Cable o adaptador USB RS232 no conectado", fg="#f1c40f")
            self.lbl_puerto.config(text=f"Puerto: Desconectado | {self.baudios_seleccionados} 7E1 XON/XOFF")
            self.btn_conectado.config(text="ESPERANDO CNC...", bg="#34495e", fg="#bdc3c7", state="disabled")
            if self.enviando:
                self.detener_flag = True
            self.activar_alerta_amarilla("Cable desconectado o no hay comunicación con el CNC")

        self.root.after(1500, self.verificar_conexion_loop)

    def ir_a_pantalla_2(self):
        puerto_txt = self.puerto_seleccionado if self.puerto_seleccionado else "Sin puerto activo"
        modo_txt = "PRUEBA" if self.modo_prueba else f"{self.baudios_seleccionados} 7E1"
        self.lbl_top_info.config(text=f"Estado: {puerto_txt} ({modo_txt}) | Carpeta {self.slot_activo:02d}")
        if self.archivo_seleccionado and not self.lineas_preparadas:
            self.preparar_archivo_actual()
        self.frame_conexion.pack_forget()
        self.frame_operacion.pack(fill="both", expand=True)

    def ir_a_pantalla_1(self):
        if self.enviando:
            messagebox.showwarning("Ocupado", "Detén el envío antes de regresar.")
            return
        self.frame_operacion.pack_forget()
        self.refrescar_slots()
        self.frame_conexion.pack(fill="both", expand=True)

    def seleccionar_usb(self):
        # El diálogo nativo funciona con memorias USB en Windows y Linux.
        archivo = filedialog.askopenfilename(
            initialdir=os.path.expanduser("~"),
            title="Seleccionar programa CNC",
            filetypes=[("Programas CNC", "*.nc *.NC *.tap *.TAP *.txt *.TXT *.cnc *.CNC"), ("Todos", "*.*")]
        )
        if archivo:
            self.archivo_seleccionado = archivo
            self.btn_detener.config(text="DETENER", bg="#c0392b", fg="white")
            self.barra_progreso["value"] = 0
            self.lbl_archivo.config(text=f"Archivo: {os.path.basename(archivo)}", fg="#2ecc71")
            self.preparar_archivo_actual()
            if self.modo_prueba or (self.ser and self.ser.is_open):
                self.limpiar_alerta_amarilla("Archivo listo. Pon la Fadal en TA,1 y pulsa ENVIAR DATOS.")

    def iniciar_envio(self):
        if self.enviando:
            return
        if not self.archivo_seleccionado or not os.path.isfile(self.archivo_seleccionado):
            self.activar_alerta_amarilla("No hay archivo seleccionado para enviar")
            messagebox.showinfo("Sin archivo", "Elige un archivo con 'VER USB' o selecciona una carpeta con archivo.")
            return

        if not self.modo_prueba and (not self.ser or not self.ser.is_open):
            self.activar_alerta_amarilla("Cable no conectado o no hay comunicación con el CNC")
            messagebox.showerror("Sin conexión", "No hay conexión activa con el adaptador RS232.")
            return

        lineas = self.limpiar_lineas_gcode(self.archivo_seleccionado)
        if not lineas:
            self.activar_alerta_amarilla("El archivo no contiene líneas válidas de código G")
            return

        self.lineas_preparadas = lineas
        self.actualizar_preview_ui(lineas)

        if not self.modo_prueba:
            confirmar = messagebox.askyesno(
                "Confirmar envío a Fadal",
                f"Enviar '{os.path.basename(self.archivo_seleccionado)}' ({len(lineas)} líneas) "
                f"a {self.puerto_seleccionado} ({self.baudios_seleccionados} baudios 7E1)?\n\n"
                "Verifica que la Fadal esté en modo TA,1."
            )
            if not confirmar:
                return

        self.enviando = True
        self.detener_flag = False
        self.pausado_xonxoff = False
        self.iniciar_diagnostico(lineas)
        self.alerta_activa = False
        self.barra_progreso["value"] = 0
        self.btn_detener.config(text="DETENER", bg="#c0392b", fg="white")
        self.btn_enviar.config(text="ENVIANDO...", bg="#1e8449", state="disabled")
        self.lbl_alerta.config(text="⚡ ENVIANDO ARCHIVO AL CNC...", fg="#2ecc71", bg="#141820")
        self.lbl_progreso.config(text="Iniciando transmisión de datos al CNC...", fg="#2ecc71")

        threading.Thread(target=self.proceso_envio, args=(lineas,), daemon=True).start()

    def detener_envio(self):
        self.detener_flag = True
        self.enviando = False
        self.btn_enviar.config(text="ENVIAR DATOS", bg="#27ae60", state="normal")
        self.btn_detener.config(text="DETENIDO", bg="#f1c40f", fg="#11141a")
        self.registrar_historial("DETENIDO", "Detenido manualmente por el usuario")
        self.activar_alerta_amarilla("Envío detenido por el usuario")

    def proceso_envio(self, lineas):
        linea_actual = 0
        try:
            total = len(lineas)

            for i, linea in enumerate(lineas, start=1):
                linea_actual = i
                if self.detener_flag:
                    self.finalizar_diagnostico("DETENIDO", "Detenido por el usuario")
                    self.root.after(0, lambda: self.btn_detener.config(text="DETENIDO", bg="#f1c40f", fg="#11141a"))
                    self.root.after(0, lambda: self.activar_alerta_amarilla("Envío detenido"))
                    return

                if not self.modo_prueba:
                    if not self.ser or not self.ser.is_open:
                        detalle = f"Línea {i}/{total}: conexión perdida durante el envío"
                        self.finalizar_diagnostico("ERROR", detalle)
                        self.root.after(0, lambda: self.registrar_historial("ERROR", "Conexión perdida durante envío"))
                        self.root.after(0, lambda: self.activar_alerta_amarilla("Conexión perdida: cable desconectado o sin comunicación"))
                        return

                    dato = (linea + "\r\n").encode("ascii", errors="ignore")
                    bytes_escritos = self.ser.write(dato)
                    if bytes_escritos is None:
                        bytes_escritos = 0
                    self.ser.flush()
                    # pyserial gestiona XON/XOFF en el controlador. No se leen
                    # manualmente esas señales porque podrían consumirse antes
                    # de que el controlador las procese. La pausa evita llenar
                    # el búfer de entrada de controles Fadal más lentos.
                    time.sleep(PAUSA_ENTRE_LINEAS)
                else:
                    dato = (linea + "\r\n").encode("ascii", errors="ignore")
                    bytes_escritos = len(dato)
                    time.sleep(0.01)

                self.actualizar_diagnostico_linea(i, linea, len(dato), bytes_escritos)

                pct = int((i / total) * 100)
                if i % 3 == 0 or i == total:
                    self.root.after(0, lambda p=pct, c=i, t=total, ln=linea: self.actualizar_progreso_ui(p, c, t, ln))

            self.finalizar_diagnostico("OK", f"{total} líneas procesadas correctamente")
            self.root.after(0, lambda t=total: self.envio_completado_ui(t))

        except Exception as e:
            err_txt = f"Línea {linea_actual}/{len(lineas)}: {e}"
            self.finalizar_diagnostico("ERROR", err_txt)
            self.root.after(0, lambda m=err_txt: self.registrar_historial("ERROR", m))
            self.root.after(0, lambda m=err_txt: self.activar_alerta_amarilla(f"Falla de comunicación: {m}"))
        finally:
            self.enviando = False
            self.root.after(0, lambda: self.btn_enviar.config(text="ENVIAR DATOS", bg="#27ae60", state="normal"))

    def actualizar_progreso_ui(self, pct, actual, total, linea):
        if self.detener_flag:
            return
        self.barra_progreso["value"] = pct
        prefijo = "⚡ [PRUEBA] ENVIANDO" if self.modo_prueba else "⚡ ENVIANDO ARCHIVO"
        self.lbl_alerta.config(text=f"{prefijo} ({pct}%)", fg="#2ecc71", bg="#141820")
        self.lbl_progreso.config(
            text=f"Enviando línea {actual}/{total} ({pct}%): {linea[:34]}", fg="#2ecc71"
        )

    def envio_completado_ui(self, total_lineas):
        self.barra_progreso["value"] = 100
        self.alerta_activa = False
        self.btn_detener.config(text="DETENER", bg="#c0392b", fg="white")
        estado_lbl = "PRUEBA COMPLETADA" if self.modo_prueba else "ARCHIVO ENVIADO COMPLETAMENTE"
        self.lbl_alerta.config(text=f"✅ {estado_lbl}", fg="#2ecc71", bg="#141820")
        self.lbl_progreso.config(text="Programa cargado en el CNC con éxito.", fg="#2ecc71")
        bytes_txt = self.ultimo_diagnostico.get("bytes_escritos", 0) if self.ultimo_diagnostico else 0
        self.registrar_historial(
            "OK",
            f"{total_lineas} líneas transmitidas, {bytes_txt} bytes. Diagnóstico guardado en {DIAG_FILE}"
        )


if __name__ == "__main__":
    root = tk.Tk()
    icono = sys.argv[1] if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]) else ruta_recurso("iconapp.png")
    app = DCNConectApp(root, icon_path=icono)
    root.mainloop()
