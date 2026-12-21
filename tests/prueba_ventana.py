"""Prueba funcional de la ventana (1.4.0) contra el simulador, sin intervención.

Maneja la app como lo haría el usuario: añade documentos (y un .doc que debe rechazar con aviso),
escribe el fin del plazo, lanza un análisis de alegaciones en modo nube contra el simulador y
comprueba el estado de cada documento en la lista, el cuadro de escritos (en pantalla, Word y CSV),
el historial de resultados, el aviso antes de perder un resultado sin guardar y que un error
inesperado en la ventana se anota en el registro sin cerrar la app.

Requiere pantalla (en Linux, Xvfb) y el simulador en marcha:
  python tests/ollama_simulado.py 11435
Uso: python tests/prueba_ventana.py
Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import glob
import os
import shutil
import sys
import tempfile
import time
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
CARPETA = tempfile.mkdtemp(prefix="ventana-")
os.environ.update({"OPENROUTER_API_KEY": "sk-or-prueba", "XDG_CONFIG_HOME": CARPETA, "XDG_STATE_HOME": CARPETA,
                   "APPDATA": CARPETA, "LOCALAPPDATA": CARPETA})

import app  # noqa: E402
from resumidor import config, historial  # noqa: E402

fallos: list[str] = []
preguntas: list[str] = []
respuestas: list = []


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    print(("  OK   " if condicion else "  FALLO ") + nombre + (f"  ({detalle})" if detalle else ""))
    if not condicion:
        fallos.append(nombre)


def responder(*args, **kwargs):
    preguntas.append(str(args[1] if len(args) > 1 else kwargs.get("message", "")))
    return respuestas.pop(0) if respuestas else True


def main() -> int:
    muestras = os.path.join(AQUI, "muestras")
    docs = os.path.join(CARPETA, "docs")
    os.makedirs(docs)
    for r in glob.glob(os.path.join(muestras, "*.pdf")):
        if "sentencia" not in r:
            shutil.copy(r, docs)
    open(os.path.join(docs, "antiguo.doc"), "wb").close()

    config.guardar_config(config.ConfigIA(modo="nube", usar_ocr=False, guardar_historial=True, url_nube="http://127.0.0.1:11435/api/v1"))
    app.messagebox.askyesno = responder
    app.messagebox.askyesnocancel = responder
    app.messagebox.showinfo = responder
    app.messagebox.showerror = responder
    raiz = app.tk.Tk()
    a = app.Aplicacion(raiz)
    raiz.update()

    def esperar(condicion, maximo=60.0):
        limite = time.time() + maximo
        while time.time() < limite and not condicion():
            raiz.update()
            time.sleep(0.05)
        raiz.update()
        return condicion()

    print("Ajustes")
    a.ajustes()
    raiz.update()
    ventana = next(w for w in raiz.winfo_children() if isinstance(w, app.tk.Toplevel))
    pestanas, pie = ventana.winfo_children()
    selector = next(w for w in pestanas.winfo_children()[0].winfo_children() if isinstance(w, app.ttk.Combobox))
    selector.set("Ollama")
    next(w for w in pie.winfo_children() if w.cget("text") == "Guardar").invoke()
    raiz.update()
    comprobar("Cambiar y guardar motor local", config.cargar_config().motor_local == "ollama" and not ventana.winfo_exists())

    print("Documentos")
    a._anadir_rutas([docs])
    comprobar("Añade la carpeta: 6 PDF", len(a.rutas) == 6, str(len(a.rutas)))
    comprobar("  avisa del .doc no admitido", any("Word antiguo" in p for p in preguntas)
              and "no admitido" in a.estado.cget("text"), a.estado.cget("text"))

    print("Plazo")
    a.plazo.delete(0, "end")
    a.plazo.insert(0, "31/02/2026")
    preguntas.clear()
    a.iniciar()
    comprobar("Fecha de plazo imposible: lo dice y no empieza", not a.trabajando and any("dd/mm/aaaa" in p for p in preguntas))
    a.plazo.delete(0, "end")
    a.plazo.insert(0, "09/11/2026")

    print("Análisis")
    a.modo.set("alegaciones")
    a.iniciar()
    comprobar("Empieza el análisis", a.trabajando)
    comprobar("Termina", esperar(lambda: not a.trabajando, 90))
    lista = [a.lista.get(i) for i in range(a.lista.size())]
    comprobar("Estado de cada documento en la lista", all("·" in l for l in lista), " | ".join(lista))
    comprobar("  el escaneado sin OCR aparece marcado", any("escaneado" in l and "⚠" in l for l in lista))
    comprobar("  los idénticos indican con cuál", sum("igual que" in l for l in lista) == 2)
    bloques = a.bloques_actuales()
    tablas = [b for b in bloques if b.tipo == "tabla"]
    comprobar("Cuadro de escritos en pantalla (una fila por documento)", len(tablas) == 1
              and len(tablas[0].texto.splitlines()) == 7, str([len(t.texto.splitlines()) for t in tablas]))
    comprobar("  el plazo se recuerda en los ajustes", config.cargar_config().fin_plazo == "09/11/2026")
    comprobar("  botón CSV activo", str(a.boton_csv.cget("state")) == "normal")
    comprobar("Hay resultado sin guardar", a.sin_guardar)
    comprobar("Copia en el historial", len(historial.listar()) == 1)
    comprobar("Nombre de archivo propuesto", a._nombre_propuesto(".docx").startswith("Alegaciones 20"),
              a._nombre_propuesto(".docx"))

    print("Guardar")
    destino_docx = os.path.join(CARPETA, "resultado.docx")
    destino_csv = os.path.join(CARPETA, "cuadro.csv")
    app.filedialog.asksaveasfilename = lambda **k: destino_csv
    a.guardar("csv")
    contenido = open(destino_csv, encoding="utf-8-sig").read()
    comprobar("CSV del cuadro (punto y coma, cabecera y 6 filas)", contenido.startswith("N.º;Documento;Interesado")
              and len(contenido.strip().splitlines()) == 7)
    comprobar("  guardar el CSV no cuenta como guardar el resultado", a.sin_guardar)
    app.filedialog.asksaveasfilename = lambda **k: destino_docx
    a.guardar("docx")
    with zipfile.ZipFile(destino_docx) as z:
        documento = z.read("word/document.xml").decode()
    comprobar("Word con la tabla del cuadro en Book Antiqua", "<w:tbl>" in documento and "Book Antiqua" in documento)
    comprobar("  ya no hay resultado sin guardar", not a.sin_guardar)
    os.makedirs(os.path.join(CARPETA, "bloqueado.docx"))
    app.filedialog.asksaveasfilename = lambda **k: os.path.join(CARPETA, "bloqueado.docx")
    preguntas.clear()
    a.guardar("docx")
    comprobar("Error de guardado explicado sin jerga", any("ya existe una carpeta" in p for p in preguntas), str(preguntas))

    print("Resultado sin guardar")
    a.texto.insert("1.0", "Edición manual. ")
    raiz.update()
    comprobar("Editar el resultado lo marca como no guardado", a.sin_guardar)
    preguntas.clear()
    respuestas[:] = [False]
    a.iniciar()
    comprobar("Nuevo análisis: avisa antes de sustituirlo y respeta el no", not a.trabajando
              and any("no se ha guardado" in p for p in preguntas))
    preguntas.clear()
    respuestas[:] = [None]
    a.salir()
    comprobar("Salir con resultado sin guardar: pregunta y Cancelar no cierra", raiz.winfo_exists()
              and any("antes de salir" in p for p in preguntas))

    print("Historial")
    a.mostrar([app.Bloque("titulo", "Otro")], "general", guardado=True)
    a.ver_historial()
    raiz.update()
    ventana = [w for w in raiz.winfo_children() if isinstance(w, app.tk.Toplevel)][-1]
    boton = [w for w in ventana.winfo_children()[0].winfo_children()[-1].winfo_children() if w.cget("text") == "Abrir"][0]
    boton.invoke()
    raiz.update()
    comprobar("Recupera el resultado anterior", any(b.tipo == "tabla" for b in a.bloques_actuales()))

    print("Errores inesperados")
    preguntas.clear()
    a._error_inesperado(ValueError, ValueError("fallo de prueba"), None)
    registro = os.path.join(CARPETA, "El Apremiador", "app.log")
    comprobar("Se anota en el registro y se avisa sin cerrar", os.path.exists(registro)
              and "fallo de prueba" in open(registro, encoding="utf-8").read() and raiz.winfo_exists()
              and any("registro" in p or "app.log" in p for p in preguntas))

    respuestas[:] = [False]
    a.salir()
    shutil.rmtree(CARPETA, ignore_errors=True)
    print("\n" + ("OK: ventana correcta" if not fallos else f"FALLOS: {', '.join(fallos)}"))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
