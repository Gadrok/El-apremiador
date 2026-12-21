"""El Apremiador (resumidor jurídico): interfaz gráfica.

Ejecutar:  python app.py
Opciones:  --selftest [archivo]   autoprueba de la app compilada
           --medir-arranque       muestra la ventana, mide el tiempo hasta verla y sale

Arranque rápido: al abrir solo se carga lo imprescindible para dibujar la ventana. Las
librerías pesadas (PDF, Word, OCR, red, IA) usan la carga diferida de Python 3.15
("lazy import") y se cargan la primera vez que se necesitan; la comprobación del motor
de IA y el arrastrar y soltar se activan justo después de mostrar la ventana.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import time

T_INICIO = time.perf_counter()  # para --medir-arranque

import os  # noqa: E402
import queue  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import tkinter as tk  # noqa: E402
from tkinter import ttk  # noqa: E402

from resumidor import AUTORIA, COPYRIGHT, LEMA, NOMBRE, __version__  # noqa: E402
from resumidor.config import (ESFUERZOS, MODELOS_NUBE_SUGERIDOS, MODOS, MOTORES_LOCALES, ConfigIA,  # noqa: E402,F401
                              carpeta_config, cargar_config)

# Carga diferida (Python 3.15): nada de esto se importa hasta que se usa por primera vez
lazy import traceback
lazy from dataclasses import replace
lazy from datetime import date
lazy from tkinter import filedialog, messagebox
lazy from resumidor import historial, secretos
lazy from resumidor.config import guardar_config as _guardar_config
lazy from resumidor.exportar import a_texto, guardar_csv, guardar_docx, guardar_txt
lazy from resumidor.extraccion import EXTENSIONES, motor_ocr
lazy from resumidor.ia import Cancelado, ErrorIA, crear_cliente
lazy from resumidor.limpieza import leer_fecha_usuario
lazy from resumidor.procesos import Bloque, analizar
lazy from resumidor.registro import configurar as registro, ruta_registro

if sys.platform == "darwin":
    FAMILIA = "Helvetica Neue"
elif os.name == "nt":
    FAMILIA = "Segoe UI"
else:
    FAMILIA = "DejaVu Sans"

FONDO = "#F6F6F3"
TARJETA = "#FFFFFF"
TINTA = "#1D1D1F"
SUAVE = "#6E6E73"
ACENTO = "#1F4E79"
NUBE = "#A85E00"
LINEA = "#E2E2DE"


# ---------------------------------------------------------------------------
# Configuración persistente
# ---------------------------------------------------------------------------

# La carpeta conserva el nombre interno "Resumidor Juridico" (ver resumidor/config.py)

def guardar_config(cfg: ConfigIA) -> None:
    try:
        _guardar_config(cfg)
    except Exception:
        registro().exception("No se han podido guardar los ajustes")


def _mensaje_guardado(exc: Exception, ruta: str) -> str:
    """Error al guardar explicado sin jerga."""
    if isinstance(exc, IsADirectoryError):
        return f"No se ha podido guardar: ya existe una carpeta llamada «{os.path.basename(ruta)}». Elige otro nombre."
    if isinstance(exc, PermissionError):
        return (f"No se ha podido guardar «{os.path.basename(ruta)}»: el archivo está abierto en Word u otro programa, "
                "o no tienes permiso para escribir en esa carpeta. Ciérralo o elige otro nombre o carpeta.")
    if isinstance(exc, FileNotFoundError):
        return f"No se ha podido guardar: la carpeta de destino ya no existe ({os.path.dirname(ruta)})."
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == 28:
        return "No se ha podido guardar: no queda espacio libre en el disco."
    return f"No se ha podido guardar: {exc}"


def _duracion(segundos: float) -> str:
    m, s = divmod(int(segundos), 60)
    return f"{m} min {s} s" if m else f"{s} s"


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------

class Aplicacion:
    def __init__(self, raiz: tk.Tk):
        self.raiz = raiz
        self.cfg = cargar_config()
        self.rutas: list[str] = []
        self.referencia = ""
        self.borrador = tk.BooleanVar(master=raiz, value=False)
        self.cola: queue.Queue = queue.Queue()
        self.cancelar = threading.Event()
        self.trabajando = False
        self.inicio = 0.0
        self.estados: dict[int, str] = {}      # estado de cada documento en la lista
        self.sin_guardar = False              # hay un resultado que no se ha guardado ni copiado
        self.modo_resultado = ""              # tipo de análisis del resultado mostrado
        raiz.report_callback_exception = self._error_inesperado

        raiz.title(NOMBRE)
        raiz.geometry("1180x760")
        raiz.minsize(940, 600)
        raiz.configure(bg=FONDO)
        self._estilos()
        self._construir()
        self._menus()
        raiz.protocol("WM_DELETE_WINDOW", self._diferir(self.salir))
        self.raiz.after(150, self._sondear)
        self._actualizar_modo_ui()
        self.arrastre = False
        # Lo que no hace falta para ver la ventana, después de mostrarla
        self.raiz.after(60, self._tras_mostrar)

    def _error_inesperado(self, tipo, valor, rastro) -> None:
        """Error no previsto en la ventana: se anota en el registro y se avisa sin cerrar la app."""
        registro().error("Error en la ventana:\n%s", "".join(traceback.format_exception(tipo, valor, rastro)))
        try:
            messagebox.showerror(NOMBRE, f"Se ha producido un error inesperado: {valor}\n\nLos detalles se han "
                                         f"anotado en {ruta_registro()}.")
        except Exception:
            pass

    def _diferir(self, orden):
        """Ejecuta la orden cuando Tk termina de procesar el evento actual. En macOS 27 los menús que
        abren diálogos pueden bloquearse si el diálogo se abre dentro del propio evento del menú."""
        return lambda *_: self.raiz.after_idle(orden)

    def _tras_mostrar(self) -> None:
        self.comprobar_ia()
        self._activar_arrastre()
        # Precarga en segundo plano de las librerías del primer análisis, cuando la ventana ya está visible
        self.raiz.after(1500, lambda: threading.Thread(target=_precargar, daemon=True).start())

    def _activar_arrastre(self) -> None:
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD._require(self.raiz)
            for w in (self.lista, self.vacio, self.marco_lista):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._soltar)
            self.arrastre = True
        except Exception:
            self.arrastre = False  # queda el botón Añadir

    def _menus(self) -> None:
        """Barra de menús nativa. Todas las órdenes se aplazan con after_idle (ver _diferir)."""
        mac = sys.platform == "darwin"
        mod, tecla = ("Command", "Cmd") if mac else ("Control", "Ctrl")
        barra = tk.Menu(self.raiz)
        if mac:
            menu_app = tk.Menu(barra, name="apple", tearoff=False)
            menu_app.add_command(label=f"Acerca de {NOMBRE}", command=self._diferir(self.acerca_de))
            menu_app.add_separator()
            barra.add_cascade(menu=menu_app)
            # Elementos estándar de macOS: "Ajustes…" (Cmd+,) y "Salir" (Cmd+Q)
            self.raiz.createcommand("tk::mac::ShowPreferences", self._diferir(self.ajustes))
            self.raiz.createcommand("tk::mac::Quit", self._diferir(self.salir))
        archivo = tk.Menu(barra, tearoff=False)
        archivo.add_command(label="Añadir documentos…", accelerator=f"{tecla}+O", command=self._diferir(self.anadir))
        archivo.add_separator()
        archivo.add_command(label="Guardar resultado en Word…", accelerator=f"{tecla}+S",
                            command=self._diferir(lambda: self.guardar("docx")))
        archivo.add_command(label="Guardar resultado en texto…", command=self._diferir(lambda: self.guardar("txt")))
        archivo.add_command(label="Guardar cuadro de escritos en CSV (Excel)…",
                            command=self._diferir(lambda: self.guardar("csv")))
        archivo.add_separator()
        archivo.add_command(label="Resultados anteriores…", command=self._diferir(self.ver_historial))
        if not mac:
            archivo.add_separator()
            archivo.add_command(label="Ajustes…", command=self._diferir(self.ajustes))
            archivo.add_command(label="Salir", accelerator=f"{tecla}+Q", command=self._diferir(self.salir))
        barra.add_cascade(label="Archivo", menu=archivo)
        opciones = tk.Menu(barra, tearoff=False)
        opciones.add_command(label="Adjuntar bases o plantilla…", command=self._diferir(self.adjuntar_referencia))
        opciones.add_command(label="Quitar referencia", command=self.quitar_referencia)
        opciones.add_checkbutton(label="Añadir borrador de contestación por cuestión", variable=self.borrador)
        barra.add_cascade(label="Alegaciones", menu=opciones)
        edicion = tk.Menu(barra, tearoff=False)
        edicion.add_command(label="Copiar todo el resultado", command=self._diferir(self.copiar))
        barra.add_cascade(label="Edición", menu=edicion)
        if not mac:
            ayuda = tk.Menu(barra, tearoff=False)
            ayuda.add_command(label=f"Acerca de {NOMBRE}", command=self._diferir(self.acerca_de))
            barra.add_cascade(label="Ayuda", menu=ayuda)
        self.raiz.configure(menu=barra)
        self.raiz.bind_all(f"<{mod}-o>", self._diferir(self.anadir))
        self.raiz.bind_all(f"<{mod}-s>", self._diferir(lambda: self.guardar("docx")))
        if not mac:
            self.raiz.bind_all(f"<{mod}-q>", self._diferir(self.salir))

    def salir(self) -> None:
        if self.trabajando and not messagebox.askyesno(NOMBRE, "Hay un análisis en curso. ¿Cancelarlo y salir?"):
            return
        if self.sin_guardar:
            respuesta = messagebox.askyesnocancel(
                NOMBRE, "El resultado no se ha guardado. ¿Guardarlo en Word antes de salir?")
            if respuesta is None:
                return
            if respuesta and not self.guardar("docx"):
                return
        guardar_config(self.cfg)
        self.cancelar.set()
        self.raiz.destroy()

    # -- estilos ------------------------------------------------------------
    def _estilos(self) -> None:
        # Colores explícitos: en macOS con modo oscuro, Tk pinta por defecto el texto en blanco
        for patron, valor in (("*Listbox.foreground", TINTA), ("*Listbox.background", TARJETA),
                              ("*Listbox.selectBackground", "#C7D8EE"), ("*Listbox.selectForeground", TINTA),
                              ("*TCombobox*Listbox.foreground", TINTA), ("*TCombobox*Listbox.background", "white"),
                              ("*TCombobox*Listbox.selectBackground", "#C7D8EE"),
                              ("*TCombobox*Listbox.selectForeground", TINTA),
                              ("*Menu.foreground", TINTA), ("*Menu.background", "white")):
            self.raiz.option_add(patron, valor)
        e = ttk.Style(self.raiz)
        e.theme_use("clam")
        e.configure(".", background=FONDO, foreground=TINTA, font=(FAMILIA, 11))
        e.configure("Tarjeta.TFrame", background=TARJETA)
        e.configure("TLabel", background=FONDO)
        e.configure("Tarjeta.TLabel", background=TARJETA)
        e.configure("Titulo.TLabel", font=(FAMILIA, 18, "bold"))
        e.configure("Sub.TLabel", foreground=SUAVE, font=(FAMILIA, 10))
        e.configure("Paso.TLabel", background=TARJETA, font=(FAMILIA, 11, "bold"))
        e.configure("Ayuda.TLabel", background=TARJETA, foreground=SUAVE, font=(FAMILIA, 9))
        e.configure("Estado.TLabel", foreground=SUAVE, font=(FAMILIA, 10))
        e.configure("TButton", padding=(10, 5), relief="flat", background="#ECECE8", bordercolor=LINEA)
        e.map("TButton", background=[("active", "#E0E0DB"), ("disabled", "#F1F1EE")])
        e.configure("Acento.TButton", background=ACENTO, foreground="white", font=(FAMILIA, 12, "bold"), padding=(14, 9))
        e.map("Acento.TButton", background=[("active", "#173B5C"), ("disabled", "#9DB0C4")], foreground=[("disabled", "#EEF2F6")])
        e.configure("TRadiobutton", background=TARJETA, padding=(0, 3))
        e.map("TRadiobutton", background=[("active", TARJETA)])
        e.configure("TCheckbutton", background=TARJETA)
        e.configure("Horizontal.TProgressbar", troughcolor="#ECECE8", background=ACENTO, bordercolor=LINEA, lightcolor=ACENTO, darkcolor=ACENTO)
        e.configure("TEntry", fieldbackground="white", bordercolor=LINEA, padding=6)
        for nombre, color in (("SegLocal", ACENTO), ("SegNube", NUBE)):
            e.configure(f"{nombre}.Toolbutton", padding=(16, 6), background="#E6E6E1", foreground=TINTA,
                        font=(FAMILIA, 10, "bold"), relief="flat", borderwidth=0, anchor="center")
            e.map(f"{nombre}.Toolbutton", background=[("selected", color), ("active", "#DADAD4")],
                  foreground=[("selected", "white")])
        e.configure("TNotebook", background=TARJETA, borderwidth=0)
        e.configure("TNotebook.Tab", padding=(14, 6), font=(FAMILIA, 10))

    # -- construcción ---------------------------------------------------------
    def _construir(self) -> None:
        cab = ttk.Frame(self.raiz, padding=(22, 16, 22, 8))
        cab.pack(fill="x")
        izq = ttk.Frame(cab)
        izq.pack(side="left")
        ttk.Label(izq, text=NOMBRE, style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(izq, text=LEMA, style="Sub.TLabel").pack(anchor="w")
        self.subtitulo = ttk.Label(izq, text="", style="Sub.TLabel")
        self.subtitulo.pack(anchor="w")
        der = ttk.Frame(cab)
        der.pack(side="right")
        fila_sup = ttk.Frame(der)
        fila_sup.pack(anchor="e")
        ttk.Button(fila_sup, text="Acerca de", command=self._diferir(self.acerca_de)).pack(side="right")
        ttk.Button(fila_sup, text="Ajustes", command=self._diferir(self.ajustes)).pack(side="right", padx=(0, 6))
        conmutador = ttk.Frame(fila_sup)
        conmutador.pack(side="right", padx=(0, 14))
        self.modo_ia = tk.StringVar(value=self.cfg.modo)
        ttk.Radiobutton(conmutador, text="Local", value="local", variable=self.modo_ia, style="SegLocal.Toolbutton",
                        command=self._diferir(self._cambiar_modo)).pack(side="left")
        ttk.Radiobutton(conmutador, text="Nube", value="nube", variable=self.modo_ia, style="SegNube.Toolbutton",
                        command=self._diferir(self._cambiar_modo)).pack(side="left")
        self.estado_ia = ttk.Label(der, text="● Comprobando la IA…", style="Estado.TLabel")
        self.estado_ia.pack(anchor="e", pady=(6, 0))

        pie = ttk.Frame(self.raiz, padding=(22, 0, 22, 10))
        pie.pack(side="bottom", fill="x")
        creditos = ttk.Label(pie, text=f"{COPYRIGHT} · Versión {__version__}", style="Estado.TLabel", cursor="hand2")
        creditos.pack(side="left")
        creditos.bind("<Button-1>", lambda _e: self.acerca_de())

        cuerpo = ttk.Frame(self.raiz, padding=(22, 6, 22, 8))
        cuerpo.pack(fill="both", expand=True)
        cuerpo.columnconfigure(1, weight=1)
        cuerpo.rowconfigure(0, weight=1)

        # Panel izquierdo
        panel = ttk.Frame(cuerpo, style="Tarjeta.TFrame", padding=16)
        panel.grid(row=0, column=0, sticky="nsw", padx=(0, 14))

        # Bloque inferior (acción y progreso): se coloca primero para que nunca quede oculto
        inferior = ttk.Frame(panel, style="Tarjeta.TFrame")
        inferior.pack(side="bottom", fill="x")
        self.boton = ttk.Button(inferior, text="Resumir", style="Acento.TButton", command=self.iniciar)
        self.boton.pack(fill="x", pady=(16, 6))
        self.boton_cancelar = ttk.Button(inferior, text="Cancelar", command=self.detener, state="disabled")
        self.boton_cancelar.pack(fill="x")
        self.barra = ttk.Progressbar(inferior, mode="determinate", maximum=1.0)
        self.barra.pack(fill="x", pady=(12, 4))
        self.estado = ttk.Label(inferior, text="Listo.", style="Ayuda.TLabel", wraplength=330, justify="left")
        self.estado.pack(anchor="w")

        cab_docs = ttk.Frame(panel, style="Tarjeta.TFrame")
        cab_docs.pack(fill="x")
        ttk.Label(cab_docs, text="1. Documentos", style="Paso.TLabel").pack(side="left")
        self.contador = ttk.Label(cab_docs, text="", style="Ayuda.TLabel")
        self.contador.pack(side="right")
        marco = tk.Frame(panel, bg=TARJETA, highlightbackground=LINEA, highlightthickness=1)
        marco.pack(fill="both", expand=True, pady=(6, 6))
        self.marco_lista = marco
        self.lista = tk.Listbox(marco, width=40, height=5, relief="flat", bd=0, highlightthickness=0, fg=TINTA,
                                selectmode="extended", activestyle="none", font=(FAMILIA, 10),
                                selectbackground="#DCE6F0", selectforeground=TINTA, bg=TARJETA)
        self.lista.pack(fill="both", expand=True, padx=4, pady=4)
        self.vacio = tk.Label(marco, text="Arrastra aquí los archivos\no pulsa Añadir\n\nPDF, Word, ODT, TXT e imágenes",
                              bg=TARJETA, fg=SUAVE, font=(FAMILIA, 10), justify="center")
        self.vacio.place(relx=0.5, rely=0.5, anchor="center")
        botones = ttk.Frame(panel, style="Tarjeta.TFrame")
        botones.pack(fill="x")
        ttk.Button(botones, text="Añadir…", command=self._diferir(self.anadir)).pack(side="left")
        ttk.Button(botones, text="Quitar", command=self.quitar).pack(side="left", padx=6)
        ttk.Button(botones, text="Vaciar", command=self.vaciar).pack(side="left")

        ttk.Label(panel, text="2. Tipo de análisis", style="Paso.TLabel").pack(anchor="w", pady=(16, 4))
        self.modo = tk.StringVar(value="alegaciones")
        for clave, texto in MODOS.items():
            ttk.Radiobutton(panel, text=texto, value=clave, variable=self.modo).pack(anchor="w")

        ttk.Label(panel, text="3. Contexto (opcional)", style="Paso.TLabel").pack(anchor="w", pady=(16, 4))
        self.contexto = ttk.Entry(panel, width=42)
        self.contexto.pack(fill="x")
        ttk.Label(panel, text="Ej.: alegaciones a la plantilla provisional del primer\nejercicio, Auxiliar Administrativo (OEP 2025).",
                  style="Ayuda.TLabel", justify="left").pack(anchor="w", pady=(3, 0))
        fila_plazo = ttk.Frame(panel, style="Tarjeta.TFrame")
        fila_plazo.pack(fill="x", pady=(10, 0))
        ttk.Label(fila_plazo, text="Fin del plazo (alegaciones, opcional):", style="Tarjeta.TLabel").pack(side="left")
        self.plazo = ttk.Entry(fila_plazo, width=12)
        self.plazo.insert(0, self.cfg.fin_plazo)
        self.plazo.pack(side="right")
        ttk.Label(panel, text="dd/mm/aaaa. Marca en el cuadro los escritos registrados después.",
                  style="Ayuda.TLabel", justify="left").pack(anchor="w", pady=(3, 0))


        # Panel derecho: resultado
        derecha = ttk.Frame(cuerpo, style="Tarjeta.TFrame", padding=16)
        derecha.grid(row=0, column=1, sticky="nsew")
        derecha.rowconfigure(1, weight=1)
        derecha.columnconfigure(0, weight=1)
        barra_res = ttk.Frame(derecha, style="Tarjeta.TFrame")
        barra_res.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(barra_res, text="Resultado", style="Paso.TLabel").pack(side="left")
        self.boton_csv = ttk.Button(barra_res, text="Cuadro CSV", command=self._diferir(lambda: self.guardar("csv")),
                                    state="disabled")
        self.boton_csv.pack(side="right", padx=(6, 0))
        ttk.Button(barra_res, text="Guardar texto", command=self._diferir(lambda: self.guardar("txt"))).pack(side="right")
        ttk.Button(barra_res, text="Guardar Word", command=self._diferir(lambda: self.guardar("docx"))).pack(side="right", padx=6)
        ttk.Button(barra_res, text="Copiar", command=self.copiar).pack(side="right")

        self.texto = tk.Text(derecha, wrap="word", relief="flat", bd=0, padx=18, pady=14, undo=True,
                             font=(FAMILIA, 12), fg=TINTA, bg="#FCFCFB", spacing1=0, spacing2=3, spacing3=0,
                             selectbackground="#C7D8EE", selectforeground=TINTA, inactiveselectbackground="#DCE6F2",
                             exportselection=True,
                             highlightthickness=1, highlightbackground=LINEA, insertbackground=TINTA)
        self.texto.grid(row=1, column=0, sticky="nsew")
        barra_v = ttk.Scrollbar(derecha, orient="vertical", command=self.texto.yview)
        barra_v.grid(row=1, column=1, sticky="ns")
        self.texto.configure(yscrollcommand=barra_v.set)
        self.texto.tag_configure("titulo", font=(FAMILIA, 15, "bold"), spacing1=14, spacing3=14, foreground=ACENTO)
        self.texto.tag_configure("seccion", font=(FAMILIA, 12, "bold"), spacing1=18, foreground=SUAVE)
        self.texto.tag_configure("nota", font=(FAMILIA, 10, "italic"), foreground=SUAVE)
        self.texto.tag_configure("literal", font=(FAMILIA, 11), lmargin1=24, lmargin2=24, foreground="#333333")
        self.texto.tag_configure("subtitulo", font=(FAMILIA, 13, "bold"), foreground=ACENTO, spacing1=4, spacing3=4)
        self.texto.tag_configure("cabeza", font=(FAMILIA, 12, "bold"))
        self.texto.tag_configure("tabla", font=(FAMILIA, 10), tabs=("1c", "6c", "11c", "21c", "27c", "31.5c"),
                                 lmargin1=4, lmargin2=4, spacing1=2, foreground="#333333")
        self.texto.bind("<<Modified>>", self._modificado)
        self._menu_resultado()
        self.texto.tag_configure("parrafo")
        self._ayuda_inicial()

    def _ayuda_inicial(self) -> None:
        self.texto.delete("1.0", "end")
        self.texto.insert("end", "Cómo funciona\n", "titulo")
        for linea in (
            "Alegaciones y reclamaciones: adjunta todos los escritos a la vez. La aplicación descarta firmas, "
            "cabeceras y párrafos repetidos, detecta los escritos copiados de una misma plantilla y agrupa por "
            "cuestión impugnada (por ejemplo, cada pregunta del examen), con quién la plantea y por qué.",
            "Sentencia: localiza el fallo y los fundamentos de derecho y explica quién gana, en qué medida y por qué, "
            "además de costas, recursos y consecuencias prácticas. Incluye el texto literal del fallo para comprobarlo.",
            "Resumen general: ideas clave de cualquier documentación en párrafos claros.",
            "En alegaciones se añade un cuadro con una fila por escrito (interesado, cuestiones, petición y fecha de "
            "registro). Si indicas el fin del plazo, se marcan los presentados fuera de plazo. El cuadro se puede "
            "guardar en CSV para Excel. En el menú Alegaciones puedes adjuntar las bases y pedir un borrador de contestación.",
            "Botón Local / Nube (arriba a la derecha): en Local los documentos no salen del equipo (MTPLX u Ollama); en Nube "
            "se usa OpenRouter con un modelo más potente, seudonimizando antes los datos identificativos.",
            "El resultado es editable antes de copiarlo o guardarlo en Word (Book Antiqua 11, justificado). Puedes activar el "
            "historial local en Ajustes > General y consultarlo en Archivo > Resultados anteriores.",
        ):
            self.texto.insert("end", linea + "\n\n", "parrafo")

    # -- documentos -----------------------------------------------------------
    def _anadir_rutas(self, rutas) -> None:
        ignorados: list[str] = []
        self._recoger(rutas, ignorados)
        self.estados.clear()
        self._refrescar_lista()
        visibles = [os.path.basename(r) for r in ignorados if not os.path.basename(r).startswith((".", "~$"))]
        if visibles:
            antiguos = [n for n in visibles if n.lower().endswith(".doc")]
            texto = f"{len(visibles)} archivo(s) no admitido(s) y no añadido(s): " + ", ".join(visibles[:6])
            texto += "…" if len(visibles) > 6 else "."
            self.estado.configure(text=texto)
            if antiguos:
                messagebox.showinfo(NOMBRE, "Los documentos .doc (Word antiguo) no se pueden leer directamente: "
                                            "ábrelos en Word y guárdalos como .docx o PDF.\n\n" + "\n".join(antiguos[:10]))

    def _recoger(self, rutas, ignorados: list[str]) -> None:
        for r in rutas:
            if os.path.isdir(r):
                for raiz, _, archivos in os.walk(r):
                    self._recoger(sorted(os.path.join(raiz, a) for a in archivos), ignorados)
                continue
            if not r.lower().endswith(EXTENSIONES):
                ignorados.append(r)
            elif r not in self.rutas:
                self.rutas.append(r)

    def _refrescar_lista(self) -> None:
        self.lista.delete(0, "end")
        for i, r in enumerate(self.rutas):
            estado = self.estados.get(i)
            self.lista.insert("end", "  " + os.path.basename(r) + (f"  ·  {estado}" if estado else ""))
            if estado and estado.startswith("⚠"):
                self.lista.itemconfigure(i, foreground="#B23B3B")
        if self.rutas:
            self.vacio.place_forget()
        else:
            self.vacio.place(relx=0.5, rely=0.5, anchor="center")
        self.contador.configure(text=("Bases: " + os.path.basename(self.referencia)[:23]) if self.referencia
                                else (f"{len(self.rutas)} archivo(s)" if self.rutas else ""))

    def _soltar(self, evento) -> None:
        self._anadir_rutas(self.raiz.tk.splitlist(evento.data))

    def adjuntar_referencia(self) -> None:
        if self.trabajando:
            return
        ruta = filedialog.askopenfilename(title="Bases o plantilla de referencia",
                                          filetypes=[("Documentos", " ".join("*" + e for e in EXTENSIONES))])
        if ruta:
            self.referencia = ruta
            self.contador.configure(text="Bases: " + os.path.basename(ruta)[:23])

    def quitar_referencia(self) -> None:
        if not self.trabajando:
            self.referencia = ""
            self._refrescar_lista()

    def anadir(self) -> None:
        tipos = [("Documentos", " ".join("*" + e for e in EXTENSIONES)), ("Todos", "*.*")]
        self._anadir_rutas(filedialog.askopenfilenames(title="Selecciona los documentos", filetypes=tipos))

    def quitar(self) -> None:
        if self.trabajando:
            return
        for i in reversed(self.lista.curselection()):
            del self.rutas[i]
        self.estados.clear()
        self._refrescar_lista()

    def vaciar(self) -> None:
        if self.trabajando:
            return
        self.rutas.clear()
        self.referencia = ""
        self.borrador.set(False)
        self.estados.clear()
        self._refrescar_lista()

    # -- motor de IA -----------------------------------------------------------
    def comprobar_ia(self) -> None:
        cfg = replace(self.cfg)

        def tarea():
            try:
                ok, mensaje = crear_cliente(cfg).comprobar()
            except Exception as exc:
                ok, mensaje = False, str(exc)
            self.cola.put(("estado_ia", ok, mensaje, cfg.modo))
        self.estado_ia.configure(text="● Comprobando la IA…", foreground=SUAVE)
        threading.Thread(target=tarea, daemon=True).start()

    def _actualizar_modo_ui(self) -> None:
        if self.cfg.en_nube:
            seudo = "seudonimización activada" if self.cfg.seudonimizar else "SIN seudonimizar"
            self.subtitulo.configure(text=f"Modo nube: los documentos se envían a OpenRouter ({seudo}).", foreground=NUBE)
        else:
            self.subtitulo.configure(text="Modo local: los documentos no salen de este equipo.", foreground=SUAVE)

    def _cambiar_modo(self) -> None:
        nuevo = self.modo_ia.get()
        if nuevo == self.cfg.modo:
            return
        if self.trabajando:
            self.modo_ia.set(self.cfg.modo)
            messagebox.showinfo(NOMBRE, "Espera a que termine el análisis en curso para cambiar de modo.")
            return
        if nuevo == "nube":
            aviso = (
                "En modo nube el texto de los documentos se envía a OpenRouter y al proveedor del modelo elegido.\n\n"
                f"Seudonimización: {'activada' if self.cfg.seudonimizar else 'DESACTIVADA'}. Sustituye nombres y "
                "apellidos, DNI y NIE, cuentas bancarias, correos, teléfonos, domicilios y otros datos personales con "
                "las reglas del Anonimizador, pero un nombre poco común sin tratamiento ni contexto puede escaparse.\n\n"
                "Para expedientes con datos personales sensibles, pásalos antes por el Anonimizador o usa el modo "
                "local.\n\n¿Cambiar a modo nube?"
            )
            if not messagebox.askyesno(NOMBRE, aviso, icon="warning"):
                self.modo_ia.set(self.cfg.modo)
                return
        self.cfg.modo = nuevo
        guardar_config(self.cfg)
        self._actualizar_modo_ui()
        self.comprobar_ia()
        if nuevo == "nube" and not secretos.leer_clave():
            self.ajustes("nube")

    # -- proceso ----------------------------------------------------------------
    def iniciar(self) -> None:
        if self.trabajando:
            return
        if not self.rutas:
            messagebox.showinfo(NOMBRE, "Añade al menos un documento.")
            return
        alegaciones = self.modo.get() == "alegaciones"
        referencia = self.referencia if alegaciones else ""
        borrador = alegaciones and self.borrador.get()
        if referencia and referencia in self.rutas:
            messagebox.showinfo(NOMBRE, "Quita las bases de la lista de escritos para que no se cuenten como alegación.")
            return
        plazo = self.plazo.get().strip() if alegaciones else ""
        if plazo and leer_fecha_usuario(plazo) is None:
            messagebox.showinfo(NOMBRE, "Escribe el fin del plazo como dd/mm/aaaa (por ejemplo, 15/11/2026) o déjalo vacío.")
            return
        if self.sin_guardar and not messagebox.askyesno(
                NOMBRE, "El resultado actual no se ha guardado y se sustituirá por el nuevo análisis. Los cambios manuales se perderán. ¿Continuar?"):
            return
        if alegaciones and plazo != self.cfg.fin_plazo:
            self.cfg.fin_plazo = plazo
            guardar_config(self.cfg)
        if not self.cfg.en_nube and not self.cfg.es_local and not messagebox.askyesno(
            NOMBRE, f"La dirección del motor local ({self.cfg.url_activa}) no es este equipo. Los documentos saldrían "
                    "del ordenador. ¿Continuar?"):
            return
        if self.cfg.en_nube and (referencia or borrador):
            detalle = ("También se enviará la referencia " + os.path.basename(referencia) + ". " if referencia else "")
            if not messagebox.askyesno(NOMBRE, detalle + "Las opciones de alegaciones pueden aumentar el coste en OpenRouter. ¿Continuar?"):
                return
        cfg = replace(self.cfg)
        self.trabajando = True
        self.cancelar.clear()
        self.inicio = time.time()
        self.boton.configure(state="disabled")
        self.boton_cancelar.configure(state="normal")
        self.barra["value"] = 0
        modo, rutas, contexto = self.modo.get(), list(self.rutas), self.contexto.get()

        self.estados.clear()
        self._refrescar_lista()

        def progreso(fraccion: float, mensaje: str) -> None:
            self.cola.put(("progreso", fraccion, mensaje))

        def estado(indice: int, texto: str) -> None:
            self.cola.put(("estado_doc", indice, texto))

        def tarea():
            try:
                ok, mensaje = crear_cliente(cfg).comprobar()
                if not ok:
                    raise ErrorIA(mensaje)
                bloques = analizar(modo, rutas, cfg, contexto, progreso, self.cancelar, estado,
                                   referencia=referencia, borrador=borrador)
                try:
                    if cfg.guardar_historial:
                        historial.guardar(bloques, modo, [os.path.basename(r) for r in rutas])
                except Exception:
                    registro().exception("No se ha podido guardar el resultado en el historial")
                self.cola.put(("fin", bloques, modo))
            except Cancelado:
                self.cola.put(("cancelado",))
            except ErrorIA as exc:
                registro().warning("Análisis interrumpido (%s)", type(exc).__name__)
                self.cola.put(("error", str(exc)))
            except Exception as exc:
                registro().exception("Error inesperado durante el análisis")
                self.cola.put(("error", f"{exc}\n\nLos detalles se han anotado en {ruta_registro()}."))

        threading.Thread(target=tarea, daemon=True).start()

    def detener(self) -> None:
        self.cancelar.set()
        self.estado.configure(text="Cancelando…")

    def _terminar(self) -> None:
        self.trabajando = False
        self.boton.configure(state="normal")
        self.boton_cancelar.configure(state="disabled")

    def _sondear(self) -> None:
        try:
            while True:
                msg = self.cola.get_nowait()
                tipo = msg[0]
                if tipo == "estado_ia":
                    _, ok, texto, modo = msg
                    if modo == self.cfg.modo:
                        color = (NUBE if modo == "nube" else "#2E7D32") if ok else "#B23B3B"
                        self.estado_ia.configure(text=("● " if ok else "○ ") + texto, foreground=color)
                elif tipo == "progreso":
                    _, fraccion, texto = msg
                    self.barra["value"] = fraccion
                    self.estado.configure(text=f"{texto}  ({_duracion(time.time() - self.inicio)})")
                elif tipo == "estado_doc":
                    _, indice, texto = msg
                    self.estados[indice] = texto
                    self._refrescar_lista()
                elif tipo == "fin":
                    self.mostrar(msg[1], msg[2])
                    self.barra["value"] = 1.0
                    self.estado.configure(text=f"Terminado en {_duracion(time.time() - self.inicio)}.")
                    self._terminar()
                elif tipo == "cancelado":
                    self.barra["value"] = 0
                    self.estado.configure(text="Cancelado.")
                    self._terminar()
                elif tipo == "error":
                    self.estado.configure(text="Error. Lo ya analizado no se repetirá si vuelves a pulsar Resumir.")
                    self._terminar()
                    messagebox.showerror(NOMBRE, msg[1])
        except queue.Empty:
            pass
        self.raiz.after(150, self._sondear)

    # -- resultado ----------------------------------------------------------------
    def mostrar(self, bloques: list[Bloque], modo: str = "", guardado: bool = False) -> None:
        self.texto.delete("1.0", "end")
        for b in bloques:
            # El encabezado va pegado a su párrafo; entre párrafos, una línea en blanco
            final = "\n" if b.tipo in ("subtitulo", "titulo", "seccion") else "\n\n"
            self.texto.insert("end", b.texto + final, b.tipo)
        self.texto.edit_reset()
        self.texto.yview_moveto(0)
        self.texto.edit_modified(False)
        self.modo_resultado = modo
        self.sin_guardar = not guardado
        self.boton_csv.configure(state="normal" if any(b.tipo == "tabla" for b in bloques) else "disabled")

    def _modificado(self, _evento=None) -> None:
        if self.texto.edit_modified():
            if self.modo_resultado:
                self.sin_guardar = True
            self.texto.edit_modified(False)

    def bloques_actuales(self) -> list[Bloque]:
        bloques: list[Bloque] = []
        ultima = int(self.texto.index("end-1c").split(".")[0])
        anterior_tabla = False
        for i in range(1, ultima + 1):
            bruta = self.texto.get(f"{i}.0", f"{i}.end")
            linea = bruta.strip()
            if not linea:
                anterior_tabla = False
                continue
            etiquetas = set(self.texto.tag_names(f"{i}.0"))
            if "tabla" in etiquetas:
                fila = bruta.strip(" \r\n")
                if anterior_tabla:
                    bloques[-1] = Bloque("tabla", bloques[-1].texto + "\n" + fila)
                else:
                    bloques.append(Bloque("tabla", fila))
                anterior_tabla = True
                continue
            anterior_tabla = False
            tipo = next((t for t in ("titulo", "seccion", "subtitulo", "nota", "literal") if t in etiquetas), "parrafo")
            bloques.append(Bloque(tipo, linea))
        return bloques

    def _menu_resultado(self) -> None:
        """Seleccionar todo con Cmd/Ctrl+A y menú contextual con copiar."""
        def seleccionar_todo(_evento=None):
            self.texto.tag_add("sel", "1.0", "end-1c")
            self.texto.mark_set("insert", "1.0")
            self.texto.focus_set()
            return "break"

        def copiar_seleccion():
            try:
                texto = self.texto.get("sel.first", "sel.last")
            except tk.TclError:
                return
            self.raiz.clipboard_clear()
            self.raiz.clipboard_append(texto)

        menu = tk.Menu(self.texto, tearoff=False)
        menu.add_command(label="Copiar selección", command=self._diferir(copiar_seleccion))
        menu.add_command(label="Seleccionar todo", command=self._diferir(seleccionar_todo))
        menu.add_separator()
        menu.add_command(label="Copiar todo el resultado", command=self._diferir(self.copiar))

        def abrir_menu(evento):
            menu.tk_popup(evento.x_root, evento.y_root)
            return "break"

        for secuencia in ("<Command-a>", "<Control-a>"):
            try:
                self.texto.bind(secuencia, seleccionar_todo)
            except tk.TclError:
                pass
        botones = ("<Button-2>", "<Button-3>", "<Control-Button-1>") if sys.platform == "darwin" else ("<Button-3>",)
        for b in botones:
            self.texto.bind(b, abrir_menu)

    def copiar(self) -> None:
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(a_texto(self.bloques_actuales()))
        self.estado.configure(text="Resultado copiado al portapapeles.")
        self.sin_guardar = False

    def _nombre_propuesto(self, extension: str) -> str:
        base = {"alegaciones": "Alegaciones", "sentencia": "Sentencia", "general": "Resumen"}.get(self.modo_resultado, "Resumen")
        if extension == ".csv":
            base = "Cuadro de escritos"
        if self.modo_resultado == "sentencia" and len(self.rutas) == 1:
            base += " " + os.path.splitext(os.path.basename(self.rutas[0]))[0]
        base = "".join(c for c in base if c not in '\\/:*?"<>|').strip()[:80]
        return f"{base} {date.today().strftime('%Y-%m-%d')}{extension}"

    def guardar(self, formato: str) -> bool:
        bloques = self.bloques_actuales()
        if not bloques:
            return False
        if formato == "csv" and not any(b.tipo == "tabla" for b in bloques):
            messagebox.showinfo(NOMBRE, "Este resultado no tiene cuadro de escritos (solo lo tienen los análisis de "
                                        "alegaciones).")
            return False
        tipos = {"docx": [("Documento Word", "*.docx")], "txt": [("Texto", "*.txt")],
                 "csv": [("CSV para Excel", "*.csv")]}[formato]
        ruta = filedialog.asksaveasfilename(defaultextension="." + formato, initialfile=self._nombre_propuesto("." + formato),
                                            filetypes=tipos)
        if not ruta:
            return False
        try:
            if formato == "csv":
                guardar_csv(bloques, ruta)
            else:
                (guardar_docx if formato == "docx" else guardar_txt)(bloques, ruta)
            self.estado.configure(text=f"Guardado: {os.path.basename(ruta)}")
            if formato != "csv":
                self.sin_guardar = False
            return True
        except Exception as exc:
            registro().warning("No se ha podido guardar %s: %r", os.path.basename(ruta), exc)
            messagebox.showerror(NOMBRE, _mensaje_guardado(exc, ruta))
            return False

    def ver_historial(self) -> None:
        elementos = historial.listar()
        if not elementos:
            messagebox.showinfo(NOMBRE, "Todavía no hay resultados anteriores.")
            return
        v = tk.Toplevel(self.raiz)
        v.title("Resultados anteriores")
        v.configure(bg=TARJETA)
        v.transient(self.raiz)
        marco = ttk.Frame(v, style="Tarjeta.TFrame", padding=16)
        marco.pack(fill="both", expand=True)
        ttk.Label(marco, text="Últimos análisis (se guardan solos en este equipo; se conservan los 20 últimos)",
                  style="Ayuda.TLabel").pack(anchor="w", pady=(0, 6))
        lista = tk.Listbox(marco, width=90, height=12, font=(FAMILIA, 10), fg=TINTA, bg=TARJETA,
                           selectbackground="#DCE6F0", selectforeground=TINTA, activestyle="none")
        lista.pack(fill="both", expand=True)
        for e in elementos:
            fecha = e["fecha"].replace("T", " ")[:16]
            docs = e["documentos"]
            descripcion = ", ".join(docs[:3]) + (f" y {len(docs) - 3} más" if len(docs) > 3 else "")
            lista.insert("end", f"  {fecha}  ·  {MODOS.get(e['modo'], e['modo'])}  ·  {descripcion}")
        lista.selection_set(0)

        def abrir(_evento=None):
            sel = lista.curselection()
            if not sel:
                return
            if self.sin_guardar and not messagebox.askyesno(
                    NOMBRE, "El resultado actual no se ha guardado y se sustituirá. ¿Continuar?", parent=v):
                return
            e = elementos[sel[0]]
            try:
                self.mostrar(historial.cargar(e["ruta"]), e["modo"], guardado=True)
            except Exception as exc:
                messagebox.showerror(NOMBRE, f"No se ha podido abrir ese resultado: {exc}", parent=v)
                return
            self.estado.configure(text=f"Resultado anterior recuperado ({e['fecha'].replace('T', ' ')[:16]}).")
            v.destroy()

        lista.bind("<Double-Button-1>", abrir)
        pie = ttk.Frame(marco, style="Tarjeta.TFrame")
        pie.pack(fill="x", pady=(10, 0))
        ttk.Button(pie, text="Cerrar", command=v.destroy).pack(side="right")
        ttk.Button(pie, text="Abrir", style="Acento.TButton", command=abrir).pack(side="right", padx=(0, 8))
        self._centrar(v)
        v.grab_set()

    # -- diálogos -------------------------------------------------------------------
    def ajustes(self, pestana: str = "") -> None:
        v = tk.Toplevel(self.raiz)
        v.title("Ajustes")
        v.configure(bg=TARJETA)
        v.resizable(False, False)
        v.transient(self.raiz)
        cuaderno = ttk.Notebook(v)
        cuaderno.pack(fill="both", expand=True, padx=16, pady=(16, 8))

        def fila(marco, n, etiqueta, widget):
            ttk.Label(marco, text=etiqueta, style="Tarjeta.TLabel").grid(row=n, column=0, sticky="w", pady=5, padx=(0, 12))
            widget.grid(row=n, column=1, sticky="ew", pady=5)
            return widget

        def ayuda(marco, n, texto):
            ttk.Label(marco, text=texto, style="Ayuda.TLabel", justify="left", wraplength=470).grid(
                row=n, column=0, columnspan=2, sticky="w", pady=(8, 0))

        # -- Local ----------------------------------------------------------------
        loc = ttk.Frame(cuaderno, style="Tarjeta.TFrame", padding=16)
        cuaderno.add(loc, text="Local")
        nombres_motor = {v_: k for k, v_ in MOTORES_LOCALES.items()}
        motor = tk.StringVar(value=MOTORES_LOCALES.get(self.cfg.motor_local, "MTPLX"))
        url_m, mod_m = tk.StringVar(value=self.cfg.url_mtplx), tk.StringVar(value=self.cfg.modelo_mtplx)
        url_o, mod_o = tk.StringVar(value=self.cfg.url_ollama), tk.StringVar(value=self.cfg.modelo_ollama)
        ctx_l = tk.StringVar(value=str(self.cfg.ctx_local))
        fila(loc, 0, "Motor", ttk.Combobox(loc, textvariable=motor, values=list(MOTORES_LOCALES.values()),
                                           state="readonly", width=40))
        e_url = fila(loc, 1, "Dirección", ttk.Entry(loc, width=42))
        e_mod = fila(loc, 2, "Modelo", ttk.Combobox(loc, width=40))
        fila(loc, 3, "Contexto (tokens)", ttk.Combobox(loc, textvariable=ctx_l, width=40,
                                                       values=["16384", "32768", "65536", "131072"]))

        def sincronizar(*_):
            if motor.get() == "Ollama":
                e_url.configure(textvariable=url_o)
                e_mod.configure(textvariable=mod_o)
            else:
                e_url.configure(textvariable=url_m)
                e_mod.configure(textvariable=mod_m)
            e_mod["values"] = []
        motor.trace_add("write", sincronizar)
        sincronizar()

        def en_segundo_plano(boton, consulta, al_terminar):
            """Consulta de red sin congelar la ventana; el resultado vuelve al hilo de Tk."""
            boton.configure(state="disabled")
            resultado: dict = {}

            def trabajo():
                try:
                    resultado["lista"] = consulta()
                except Exception as exc:  # noqa: BLE001
                    resultado["error"] = exc

            hilo = threading.Thread(target=trabajo, daemon=True)
            hilo.start()

            def comprobar_fin():
                if hilo.is_alive():
                    v.after(100, comprobar_fin)
                    return
                if v.winfo_exists():
                    boton.configure(state="normal")
                    al_terminar(resultado.get("lista"), resultado.get("error"))
            v.after(100, comprobar_fin)

        def cargar_local():
            prueba = replace(self.cfg, modo="local", motor_local=nombres_motor[motor.get()], url_mtplx=url_m.get(),
                             url_ollama=url_o.get())
            nombre_motor, url = motor.get(), e_url.get()

            def fin(lista, error):
                if error is not None:
                    messagebox.showerror(NOMBRE, f"{nombre_motor} no responde en {url}.", parent=v)
                    return
                e_mod["values"] = lista
                messagebox.showinfo(NOMBRE, f"{len(lista)} modelo(s) disponibles en {nombre_motor}.", parent=v)
            en_segundo_plano(boton_local, lambda: crear_cliente(prueba).modelos(), fin)
        boton_local = ttk.Button(loc, text="Cargar modelos disponibles", command=cargar_local)
        boton_local.grid(row=4, column=1, sticky="w", pady=4)
        ayuda(loc, 5, "MTPLX: deja el modelo vacío para usar el que tengas cargado en la app MTPLX. En un M5 Pro de "
                      "64 GB: Qwen 3.8 27B o Gemma 4 en sus variantes \"Optimized\", con contexto 32768 (65536 si "
                      "trabajas con expedientes muy largos y no te importa esperar algo más).")

        # -- Nube -----------------------------------------------------------------
        nub = ttk.Frame(cuaderno, style="Tarjeta.TFrame", padding=16)
        cuaderno.add(nub, text="Nube (OpenRouter)")
        clave_actual = secretos.leer_clave()
        clave = tk.StringVar(value=clave_actual)
        mod_n = tk.StringVar(value=self.cfg.modelo_nube)
        ctx_n = tk.StringVar(value=str(self.cfg.ctx_nube))
        esfuerzo = tk.StringVar(value=self.cfg.esfuerzo_nube)
        paralelo = tk.StringVar(value=str(self.cfg.paralelo_nube))
        zdr = tk.BooleanVar(value=self.cfg.solo_zdr)
        seudo = tk.BooleanVar(value=self.cfg.seudonimizar)
        fila(nub, 0, "Clave de OpenRouter", ttk.Entry(nub, textvariable=clave, show="•", width=42))
        c_mod = fila(nub, 1, "Modelo", ttk.Combobox(nub, textvariable=mod_n, values=MODELOS_NUBE_SUGERIDOS, width=40))
        fila(nub, 2, "Contexto (tokens)", ttk.Combobox(nub, textvariable=ctx_n, width=40,
                                                       values=["65536", "131072", "200000", "500000", "1000000"]))
        fila(nub, 3, "Razonamiento", ttk.Combobox(nub, textvariable=esfuerzo, values=list(ESFUERZOS), state="readonly",
                                                  width=40))
        fila(nub, 4, "Peticiones simultáneas", ttk.Spinbox(nub, from_=1, to=8, textvariable=paralelo, width=40))

        def cargar_nube():
            prueba = replace(self.cfg, modo="nube")

            def fin(lista, error):
                if error is not None:
                    messagebox.showerror(NOMBRE, "No se ha podido obtener la lista de modelos de OpenRouter.", parent=v)
                    return
                c_mod["values"] = MODELOS_NUBE_SUGERIDOS + [m for m in lista if m not in MODELOS_NUBE_SUGERIDOS]
                messagebox.showinfo(NOMBRE, f"{len(lista)} modelos disponibles en OpenRouter.", parent=v)
            en_segundo_plano(boton_nube, lambda: crear_cliente(prueba).modelos(), fin)
        boton_nube = ttk.Button(nub, text="Cargar todos los modelos", command=cargar_nube)
        boton_nube.grid(row=5, column=1, sticky="w", pady=4)
        ttk.Checkbutton(nub, text="Solo proveedores sin retención de datos (ZDR)", variable=zdr).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(8, 2))
        ttk.Checkbutton(nub, text="Seudonimizar nombres, DNI, NIE, IBAN, correos, teléfonos y domicilios antes de enviar",
                        variable=seudo).grid(row=7, column=0, columnspan=2, sticky="w", pady=2)
        ayuda(nub, 8, "La clave se guarda en el Llavero de macOS (en Windows, en el Administrador de credenciales). "
                      "Siempre se exige que el proveedor no use los datos para entrenar. Modelo por defecto: GPT 6.3 "
                      "(openai/gpt-6.3-astra). Consulta las tarifas del modelo y tu saldo en OpenRouter. "
                      "El razonamiento puede aumentar el coste y la duración de cada llamada.")

        # -- General --------------------------------------------------------------
        gen = ttk.Frame(cuaderno, style="Tarjeta.TFrame", padding=16)
        cuaderno.add(gen, text="General")
        ocr = tk.BooleanVar(value=self.cfg.usar_ocr)
        temp = tk.StringVar(value=str(self.cfg.temperatura))
        nombre_ocr = motor_ocr()[0]
        texto_ocr = "Leer documentos escaneados con OCR (" + {
            "Apple Vision": "motor de Apple", "OCR de Windows": "motor de Windows", "": "no instalado"}.get(nombre_ocr, nombre_ocr) + ")"
        ttk.Checkbutton(gen, text=texto_ocr, variable=ocr).grid(row=0, column=0, columnspan=2, sticky="w", pady=4)
        fila(gen, 1, "Temperatura", ttk.Combobox(gen, textvariable=temp, values=["0.1", "0.2", "0.3", "0.5"], width=40))
        ayuda(gen, 2, "Temperatura baja (0,1 a 0,3) = resúmenes más literales y estables. (Algunos modelos, como GPT 6.3, "
                      "no la admiten y la ignoran.)")

        conservar = tk.BooleanVar(value=self.cfg.guardar_historial)
        ttk.Checkbutton(gen, text="Guardar los 20 últimos resultados con datos reales en este equipo",
                        variable=conservar).grid(row=3, column=0, columnspan=2, sticky="w", pady=6)

        def vaciar_historial():
            if messagebox.askyesno(NOMBRE, "¿Borrar todas las copias de resultados anteriores guardadas en este equipo?",
                                   parent=v):
                n = historial.vaciar()
                messagebox.showinfo(NOMBRE, f"Se han borrado {n} resultado(s) anteriores.", parent=v)
        ttk.Button(gen, text="Borrar resultados anteriores", command=vaciar_historial).grid(row=4, column=1, sticky="w",
                                                                                            pady=(12, 0))
        ayuda(gen, 5, f"Registro de errores: {ruta_registro()}")

        def entero(valor: str, defecto: int, minimo: int) -> int:
            try:
                return max(minimo, int(valor))
            except ValueError:
                return defecto

        def aceptar():
            c = self.cfg
            c.motor_local = nombres_motor.get(motor.get(), "mtplx")
            c.url_mtplx = url_m.get().strip() or "http://127.0.0.1:8000/v1"
            c.modelo_mtplx = mod_m.get().strip()
            c.url_ollama = url_o.get().strip() or "http://localhost:11434"
            c.modelo_ollama = mod_o.get().strip() or c.modelo_ollama
            c.ctx_local = entero(ctx_l.get(), c.ctx_local, 4096)
            c.modelo_nube = mod_n.get().strip() or c.modelo_nube
            c.ctx_nube = entero(ctx_n.get(), c.ctx_nube, 8192)
            c.esfuerzo_nube = esfuerzo.get()
            c.paralelo_nube = min(8, entero(paralelo.get(), c.paralelo_nube, 1))
            c.solo_zdr = zdr.get()
            c.seudonimizar = seudo.get()
            c.usar_ocr = ocr.get()
            c.guardar_historial = conservar.get()
            try:
                c.temperatura = min(1.0, max(0.0, float(temp.get().replace(",", "."))))
            except ValueError:
                pass
            if clave.get().strip() != clave_actual:
                try:
                    secretos.guardar_clave(clave.get())
                except Exception as exc:
                    messagebox.showerror(NOMBRE, f"No se ha podido guardar la clave: {exc}", parent=v)
                    return
            guardar_config(c)
            self._actualizar_modo_ui()
            self.comprobar_ia()
            v.destroy()

        pie = ttk.Frame(v, style="Tarjeta.TFrame", padding=(16, 0, 16, 16))
        pie.pack(fill="x")
        ttk.Button(pie, text="Cancelar", command=v.destroy).pack(side="right")
        ttk.Button(pie, text="Guardar", style="Acento.TButton", command=aceptar).pack(side="right", padx=(0, 8))
        cuaderno.select({"nube": 1, "general": 2}.get(pestana, 1 if self.cfg.en_nube else 0))
        self._centrar(v)
        v.grab_set()

    def _centrar(self, v: tk.Toplevel) -> None:
        v.update_idletasks()
        x = self.raiz.winfo_rootx() + (self.raiz.winfo_width() - v.winfo_width()) // 2
        y = self.raiz.winfo_rooty() + (self.raiz.winfo_height() - v.winfo_height()) // 3
        v.geometry(f"+{max(0, x)}+{max(0, y)}")

    def acerca_de(self) -> None:
        v = tk.Toplevel(self.raiz)
        v.title("Acerca de")
        v.configure(bg=TARJETA)
        v.resizable(False, False)
        v.transient(self.raiz)
        marco = ttk.Frame(v, style="Tarjeta.TFrame", padding=(28, 22))
        marco.pack()
        ttk.Label(marco, text=NOMBRE, style="Paso.TLabel", font=(FAMILIA, 16, "bold")).pack()
        ttk.Label(marco, text=f"Versión {__version__}", style="Ayuda.TLabel").pack(pady=(0, 14))
        ttk.Label(marco, text="Autor", style="Ayuda.TLabel").pack()
        ttk.Label(marco, text=AUTORIA[0], style="Paso.TLabel").pack()
        for linea in AUTORIA[1:]:
            ttk.Label(marco, text=linea, style="Tarjeta.TLabel").pack()
        ttk.Label(marco, style="Ayuda.TLabel", justify="center", text=(
            "\nModo local: los documentos se procesan íntegramente en este equipo\n"
            "(MTPLX u Ollama) y ningún contenido sale a Internet.\n"
            "Modo nube: se envían a OpenRouter, seudonimizando antes los datos\n"
            "identificativos y solo a proveedores sin retención de datos."
        )).pack()
        ttk.Button(marco, text="Cerrar", command=v.destroy).pack(pady=(14, 0))
        self._centrar(v)
        v.grab_set()


def _precargar() -> None:
    """Carga en segundo plano lo que usará el primer análisis (lectura de PDF, Word y red)."""
    try:
        import pymupdf  # noqa: F401

        import resumidor.exportar  # noqa: F401
        import resumidor.procesos  # noqa: F401
        import docx  # noqa: F401
    except Exception:
        pass


def _medir_arranque(raiz: tk.Tk) -> None:
    def medir():
        raiz.update()
        t0 = os.environ.get("APREMIADOR_T0")
        if t0:  # instante de lanzamiento pasado por el instalador o el medidor
            segundos = time.time() - float(t0)
        else:
            segundos = time.perf_counter() - T_INICIO
        print(f"ARRANQUE {segundos:.3f}", flush=True)
        if archivo := os.environ.get("APREMIADOR_ARRANQUE_ARCHIVO"):  # Windows: la app no tiene consola
            with open(archivo, "w", encoding="utf-8") as f:
                f.write(f"ARRANQUE {segundos:.3f}\n")
        if "--medir-arranque" in sys.argv:
            raiz.after(200, raiz.destroy)
    raiz.after_idle(medir)


def main() -> None:
    if "--selftest" in sys.argv:
        from resumidor.autoprueba import autoprueba  # noqa: I001
        i = sys.argv.index("--selftest")
        sys.exit(autoprueba(sys.argv[i + 1] if len(sys.argv) > i + 1 else None))
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    def error_en_hilo(argumentos):
        registro().error("Error en un hilo:\n%s", "".join(traceback.format_exception(
            argumentos.exc_type, argumentos.exc_value, argumentos.exc_traceback)))
    threading.excepthook = error_en_hilo
    raiz = tk.Tk()
    Aplicacion(raiz)
    if "--medir-arranque" in sys.argv or os.environ.get("APREMIADOR_T0"):
        _medir_arranque(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
