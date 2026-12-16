"""Configuración del motor de IA y constantes que la ventana necesita al abrir.

Módulo ligero a propósito: la ventana principal lo importa al arrancar, y todo lo
pesado (conexiones de red, PDF, Word, OCR) se carga después y solo cuando se usa.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

lazy import urllib.parse
from dataclasses import dataclass

MODOS = {
    "alegaciones": "Alegaciones y reclamaciones (procesos selectivos)",
    "sentencia": "Sentencia o resolución judicial",
    "general": "Resumen general de documentación",
}

MOTORES_LOCALES = {"mtplx": "MTPLX", "ollama": "Ollama"}
ESFUERZOS = {"ninguno": None, "bajo": "low", "medio": "medium", "alto": "high"}
MODELOS_NUBE_SUGERIDOS = [
    "anthropic/claude-sonnet-5.5",
    "anthropic/claude-opus-5.5",
]


@dataclass
class ConfigIA:
    modo: str = "local"              # local | nube
    # Local
    motor_local: str = "mtplx"       # mtplx | ollama
    url_mtplx: str = "http://127.0.0.1:8000/v1"
    modelo_mtplx: str = ""           # vacío: el modelo que tenga cargado MTPLX
    url_ollama: str = "http://localhost:11434"
    modelo_ollama: str = "qwen3.6:35b"
    ctx_local: int = 32768
    # Nube
    url_nube: str = "https://openrouter.ai/api/v1"
    modelo_nube: str = "anthropic/claude-sonnet-5.5"
    ctx_nube: int = 200000
    esfuerzo_nube: str = "bajo"
    solo_zdr: bool = True
    seudonimizar: bool = True
    paralelo_nube: int = 4
    # Común
    temperatura: float = 0.2
    timeout: int = 1800
    usar_ocr: bool = True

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
