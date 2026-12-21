# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""Abre la interfaz contra los simuladores y guarda capturas de los modos local y nube."""

import glob
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["OPENROUTER_API_KEY"] = "sk-or-prueba"

import app  # noqa: E402

app.cargar_config = lambda: app.ConfigIA(url_mtplx="http://127.0.0.1:11436/v1",
                                         url_nube="http://127.0.0.1:11435/api/v1")
app.guardar_config = lambda cfg: None
app.messagebox.askyesno = lambda *a, **k: True
raiz = app.tk.Tk()
a = app.Aplicacion(raiz)


def captura(nombre):
    raiz.update()
    subprocess.run(["import", "-window", "root", nombre], check=True)


def paso1():
    captura("/tmp/gui_local.png")
    a._anadir_rutas(sorted(glob.glob("/tmp/muestras/*.pdf")))
    a.lista.selection_set(6)
    a.quitar()
    a.contexto.insert(0, "Alegaciones a la plantilla provisional, Auxiliar Administrativo")
    a.modo_ia.set("nube")
    a._cambiar_modo()
    raiz.after(1500, paso2)


def paso2():
    a.iniciar()
    raiz.after(1500, paso3)


def paso3():
    if a.trabajando:
        raiz.after(400, paso3)
        return
    captura("/tmp/gui_nube.png")
    a.ajustes("nube")
    raiz.after(700, paso4)


def paso4():
    captura("/tmp/gui_ajustes_nube.png")
    raiz.destroy()


raiz.after(1500, paso1)
raiz.mainloop()
print("capturas listas")
