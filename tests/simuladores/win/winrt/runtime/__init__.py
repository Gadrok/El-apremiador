# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
import threading, os
from enum import IntEnum
class ApartmentType(IntEnum):
    SINGLE_THREADED = 0
    MULTI_THREADED = 1
ESTADO = threading.local()
def init_apartment(tipo, /):
    if threading.current_thread() is threading.main_thread() and os.environ.get("SIM_HILO_PRINCIPAL_STA") == "1":
        raise OSError("RPC_E_CHANGED_MODE: el hilo ya es STA (lo ha inicializado Qt)")
    if getattr(ESTADO, "tipo", None) is not None:
        raise OSError("RPC_E_CHANGED_MODE: apartamento ya inicializado")
    ESTADO.tipo = tipo
def uninit_apartment():
    ESTADO.tipo = None
def es_mta():
    if threading.current_thread() is threading.main_thread() and os.environ.get("SIM_HILO_PRINCIPAL_STA") == "1":
        return False
    return getattr(ESTADO, "tipo", None) == ApartmentType.MULTI_THREADED
