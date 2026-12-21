"""Configuración del motor de IA y constantes que la ventana necesita al abrir.

Módulo ligero a propósito: la ventana principal lo importa al arrancar, y todo lo
pesado (conexiones de red, PDF, Word, OCR) se carga después y solo cuando se usa.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import sys
lazy import json
lazy import tempfile
lazy import urllib.parse
from dataclasses import dataclass
lazy from dataclasses import asdict, fields

MODOS = {
    "alegaciones": "Alegaciones y reclamaciones (procesos selectivos)",
    "sentencia": "Sentencia o resolución judicial",
    "general": "Resumen general de documentación",
}

MOTORES_LOCALES = {"mtplx": "MTPLX", "ollama": "Ollama"}
ESFUERZOS = {"ninguno": None, "bajo": "low", "medio": "medium", "alto": "high"}
MODELOS_NUBE_SUGERIDOS = [
    "openai/gpt-6.3-astra",          # por defecto desde la 1.4.0 (proveedores sin retención: OpenAI y Azure)
    "anthropic/claude-sonnet-5.5",
    "anthropic/claude-opus-5.5",
    "anthropic/claude-haiku-5.5",
]
MODELO_NUBE_DEFECTO = MODELOS_NUBE_SUGERIDOS[0]
MODELO_OLLAMA_DEFECTO = "qwen3.8:27b"
# Valores por defecto de versiones anteriores: si los ajustes guardados los conservan sin cambiar,
# se actualizan a los nuevos (si el usuario eligió otro modelo, se respeta).
_DEFECTOS_ANTERIORES = {
    "modelo_nube": {"anthropic/claude-sonnet-5.5"},
    "modelo_ollama": {"qwen3.6:35b"},
    "timeout": {1800},
}
VERSION_AJUSTES = 2


@dataclass
class ConfigIA:
    modo: str = "local"              # local | nube
    # Local
    motor_local: str = "mtplx"       # mtplx | ollama
    url_mtplx: str = "http://127.0.0.1:8000/v1"
    modelo_mtplx: str = ""           # vacío: el modelo que tenga cargado MTPLX
    url_ollama: str = "http://localhost:11434"
    modelo_ollama: str = MODELO_OLLAMA_DEFECTO
    ctx_local: int = 32768
    # Nube
    url_nube: str = "https://openrouter.ai/api/v1"
    modelo_nube: str = MODELO_NUBE_DEFECTO
    ctx_nube: int = 200000
    esfuerzo_nube: str = "bajo"
    solo_zdr: bool = True
    seudonimizar: bool = True
    paralelo_nube: int = 4
    # Común
    temperatura: float = 0.2
    timeout: int = 600               # segundos sin recibir nada del servidor antes de reintentar
    usar_ocr: bool = True
    guardar_historial: bool = False
    # Datos de la ventana que se recuerdan
    fin_plazo: str = ""              # fecha de fin del plazo de alegaciones (dd/mm/aaaa), opcional
    version_ajustes: int = VERSION_AJUSTES

    @property
    def en_nube(self) -> bool:
        return self.modo == "nube"

    @property
    def num_ctx(self) -> int:
        return self.ctx_nube if self.en_nube else self.ctx_local

    @property
    def paralelo(self) -> int:
        return max(1, min(8, self.paralelo_nube)) if self.en_nube else 1

    @property
    def url_activa(self) -> str:
        if self.en_nube:
            return self.url_nube
        return self.url_ollama if self.motor_local == "ollama" else self.url_mtplx

    @property
    def es_local(self) -> bool:
        host = urllib.parse.urlparse(self.url_activa).hostname or ""
        return host in ("localhost", "127.0.0.1", "::1")

    def caracteres_por_fragmento(self, reserva_salida: int = 3000) -> int:
        """Caracteres de documento que caben en una llamada (aprox. 3 caracteres por token)."""
        tokens = max(2048, self.num_ctx - reserva_salida - 1200)
        return int(tokens * 3.0)


# ---------------------------------------------------------------------------
# Ajustes persistentes
# ---------------------------------------------------------------------------

def carpeta_config() -> str:
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    ruta = os.path.join(base, "Resumidor Juridico")  # nombre interno: conserva los ajustes de versiones anteriores
    os.makedirs(ruta, exist_ok=True)
    return ruta


def cargar_config(ruta: str | None = None) -> ConfigIA:
    """Lee los ajustes campo a campo: un valor dañado o de otro tipo no hace perder los demás."""
    cfg = ConfigIA()
    try:
        with open(ruta or os.path.join(carpeta_config(), "config.json"), encoding="utf-8") as f:
            datos = json.load(f)
    except Exception:
        return cfg
    if not isinstance(datos, dict):
        return cfg
    for campo in fields(cfg):
        if campo.name not in datos or campo.name == "version_ajustes":
            continue
        actual = getattr(cfg, campo.name)
        valor = datos[campo.name]
        try:
            if isinstance(actual, bool):
                if isinstance(valor, bool):
                    setattr(cfg, campo.name, valor)
            elif isinstance(actual, (int, float)) and not isinstance(valor, bool):
                setattr(cfg, campo.name, type(actual)(valor))
            elif isinstance(actual, str) and isinstance(valor, str):
                setattr(cfg, campo.name, valor)
        except (TypeError, ValueError, OverflowError):
            continue
    version = datos.get("version_ajustes")
    if not isinstance(version, int) or version < VERSION_AJUSTES:
        for nombre, anteriores in _DEFECTOS_ANTERIORES.items():
            if getattr(cfg, nombre) in anteriores:
                setattr(cfg, nombre, getattr(ConfigIA, nombre))
    if cfg.modo not in ("local", "nube"):
        cfg.modo = "local"
    if cfg.motor_local not in MOTORES_LOCALES:
        cfg.motor_local = "mtplx"
    if cfg.esfuerzo_nube not in ESFUERZOS:
        cfg.esfuerzo_nube = "bajo"
    return cfg


def guardar_config(cfg: ConfigIA, ruta: str | None = None) -> None:
    """Escritura segura: primero a un archivo temporal y después se sustituye el definitivo, para que un
    cierre a mitad no deje los ajustes vacíos o dañados."""
    destino = ruta or os.path.join(carpeta_config(), "config.json")
    datos = asdict(cfg)
    datos["version_ajustes"] = VERSION_AJUSTES
    fd, temporal = tempfile.mkstemp(prefix=".config-", suffix=".json", dir=os.path.dirname(destino))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporal, destino)
    except BaseException:
        try:
            os.remove(temporal)
        except OSError:
            pass
        raise
