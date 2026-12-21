"""Custodia de la clave de OpenRouter.

macOS: Llavero del sistema (comando `security`), servicio "Resumidor Juridico - OpenRouter".
Windows (desde la 1.4.0): Administrador de credenciales de Windows, credencial genérica con
el mismo nombre, cifrada con la cuenta del usuario. La clave que las versiones anteriores
guardaban en un archivo (%APPDATA%/Resumidor Juridico/clave_openrouter) se traslada sola la
primera vez que se lee, y el archivo solo se borra después de comprobar que la credencial se ha
guardado y se lee bien. Si el Administrador de credenciales no está disponible, se sigue usando
el archivo. Otros sistemas: archivo con permisos restringidos. La variable de entorno
OPENROUTER_API_KEY, si existe, tiene preferencia.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import sys

lazy import subprocess

SERVICIO = "Resumidor Juridico - OpenRouter"  # nombre interno anterior: conserva la clave ya guardada
CUENTA = "openrouter"


def _archivo() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    carpeta = os.path.join(base, "Resumidor Juridico")
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, "clave_openrouter")


# ---------------------------------------------------------------------------
# Administrador de credenciales de Windows (advapi32, mediante ctypes)
# ---------------------------------------------------------------------------

_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2   # solo este usuario, en este equipo (no viaja con el perfil itinerante)
_ERROR_NOT_FOUND = 1168


def _advapi():
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class CREDENTIALW(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                    ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
                    ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
    advapi.CredReadW.restype = wintypes.BOOL
    advapi.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
    advapi.CredWriteW.restype = wintypes.BOOL
    advapi.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    advapi.CredDeleteW.restype = wintypes.BOOL
    advapi.CredFree.argtypes = [ctypes.c_void_p]
    advapi.CredFree.restype = None
    return ctypes, advapi, CREDENTIALW


def _cred_leer(destino: str = SERVICIO) -> str | None:
    """Clave guardada en el Administrador de credenciales; None si no hay ninguna."""
    ctypes, advapi, CREDENTIALW = _advapi()
    puntero = ctypes.POINTER(CREDENTIALW)()
    if not advapi.CredReadW(destino, _CRED_TYPE_GENERIC, 0, ctypes.byref(puntero)):
        error = ctypes.get_last_error()
        if error == _ERROR_NOT_FOUND:
            return None
        raise OSError(error, f"CredReadW falló ({error})")
    try:
        cred = puntero.contents
        datos = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
    finally:
        advapi.CredFree(puntero)
    return datos.decode("utf-16-le").strip()


def _cred_escribir(clave: str, destino: str = SERVICIO) -> None:
    ctypes, advapi, CREDENTIALW = _advapi()
    datos = clave.encode("utf-16-le")
    blob = (ctypes.c_ubyte * len(datos)).from_buffer_copy(datos)
    cred = CREDENTIALW()
    cred.Type = _CRED_TYPE_GENERIC
    cred.TargetName = destino
    cred.Comment = "Clave de OpenRouter de El Apremiador"
    cred.CredentialBlobSize = len(datos)
    cred.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
    cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = CUENTA
    if not advapi.CredWriteW(ctypes.byref(cred), 0):
        error = ctypes.get_last_error()
        raise OSError(error, f"CredWriteW falló ({error})")


def _cred_borrar(destino: str = SERVICIO) -> None:
    ctypes, advapi, _ = _advapi()
    if not advapi.CredDeleteW(destino, _CRED_TYPE_GENERIC, 0):
        error = ctypes.get_last_error()
        if error != _ERROR_NOT_FOUND:
            raise OSError(error, f"CredDeleteW falló ({error})")


def _leer_archivo() -> str:
    try:
        with open(_archivo(), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _borrar_archivo() -> None:
    try:
        os.remove(_archivo())
    except OSError:
        pass


def _guardar_en_credenciales(clave: str) -> bool:
    """Guarda y comprueba leyendo de vuelta. Solo entonces se borra el archivo antiguo."""
    try:
        _cred_escribir(clave)
        if _cred_leer() != clave:
            return False
    except Exception:
        return False
    _borrar_archivo()
    return True


def leer_clave() -> str:
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"].strip()
    if sys.platform == "win32":
        try:
            clave = _cred_leer()
        except Exception:
            return _leer_archivo()
        if clave:
            return clave
        antigua = _leer_archivo()
        if antigua:
            _guardar_en_credenciales(antigua)  # traslado desde la versión anterior
        return antigua
    if sys.platform == "darwin":
        try:
            r = subprocess.run(["security", "find-generic-password", "-s", SERVICIO, "-a", CUENTA, "-w"],
                               capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""
    return _leer_archivo()


def guardar_clave(clave: str) -> None:
    clave = clave.strip()
    if sys.platform == "win32":
        if not clave:
            try:
                _cred_borrar()
            except Exception:
                pass
            _borrar_archivo()
            return
        if _guardar_en_credenciales(clave):
            return
        # Sin Administrador de credenciales: se usa el archivo de siempre, y se retira la credencial anterior
        # para que no tenga preferencia sobre la clave nueva
        try:
            _cred_borrar()
        except Exception:
            pass
    if sys.platform == "darwin":
        if not clave:
            subprocess.run(["security", "delete-generic-password", "-s", SERVICIO, "-a", CUENTA],
                           capture_output=True, timeout=10)
        else:
            subprocess.run(["security", "add-generic-password", "-s", SERVICIO, "-a", CUENTA, "-w", clave, "-U"],
                           capture_output=True, timeout=10, check=True)
        return
    ruta = _archivo()
    if not clave:
        try:
            os.remove(ruta)
        except OSError:
            pass
        return
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(clave)
    try:
        os.chmod(ruta, 0o600)
    except OSError:
        pass
