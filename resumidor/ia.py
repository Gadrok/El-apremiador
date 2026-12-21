"""Conexión con los motores de IA.

Modo local:
  * MTPLX (recomendado en Apple Silicon): servidor compatible con OpenAI en
    http://127.0.0.1:8000/v1, con decodificación por predicción multitoken.
  * Ollama: http://localhost:11434.
Modo nube:
  * OpenRouter (https://openrouter.ai/api/v1), compatible con OpenAI. Se exige el
    enrutado a proveedores que no guardan ni usan los datos y se seudonimizan los
    identificadores antes del envío.

Solo usa la biblioteca estándar.

Robustez (1.4.0): reintentos ante cortes de red y errores temporales del servidor (respetando
Retry-After y con una espera que se puede cancelar), aviso y reintento con más margen cuando una
respuesta llega cortada por el límite de salida, mensaje claro si el texto no cabe en el contexto
del modelo, y caché en memoria de las respuestas completas durante la sesión: si un análisis falla
a mitad, al repetirlo no se vuelve a pagar lo que ya estaba hecho.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re
import threading
lazy import hashlib
lazy import http.client
lazy import json
lazy import time
lazy import urllib.error
lazy import urllib.request
lazy from collections import OrderedDict

lazy from . import secretos
lazy from .seudonimos import AVISO_MODELO, Seudonimizador
from .config import ESFUERZOS, MODELOS_NUBE_SUGERIDOS, MODOS, MOTORES_LOCALES, ConfigIA  # noqa: F401


class Cancelado(Exception):
    pass


class ErrorIA(Exception):
    pass


class _Transitorio(Exception):
    """Fallo de red o del servidor que merece reintento."""

    def __init__(self, mensaje: str, espera: float | None = None):
        super().__init__(mensaje)
        self.espera = espera


REINTENTOS = 3                 # reintentos ante fallos transitorios (4 intentos en total)
ESPERA_BASE = 3.0              # segundos: 3, 6, 12
_CODIGOS_TRANSITORIOS = (408, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529)
_RE_CONTEXTO = re.compile(r"context(?:\s|_)?(?:length|window|size)|maximum context|too (?:long|many tokens)|"
                          r"prompt is too long|reduce the length|exceeds? the (?:model'?s? )?(?:context|maximum)", re.I)

# Caché de respuestas completas para toda la sesión (clave: huella de la petición)
_CACHE: OrderedDict[str, str] = OrderedDict()
_CACHE_MAX = 400
_CERROJO_CACHE = threading.Lock()


def vaciar_cache() -> None:
    with _CERROJO_CACHE:
        _CACHE.clear()


def _cache_leer(clave: str) -> str | None:
    with _CERROJO_CACHE:
        if clave in _CACHE:
            _CACHE.move_to_end(clave)
            return _CACHE[clave]
    return None


def _cache_guardar(clave: str, texto: str) -> None:
    with _CERROJO_CACHE:
        _CACHE[clave] = texto
        _CACHE.move_to_end(clave)
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)


def esperar(segundos: float, cancelar: threading.Event | None) -> None:
    """Pausa entre reintentos que se interrumpe al pulsar Cancelar."""
    if cancelar is None:
        time.sleep(segundos)
    elif cancelar.wait(segundos):
        raise Cancelado()


def _retry_after(cabeceras) -> float | None:
    try:
        valor = cabeceras.get("Retry-After") if cabeceras is not None else None
        return min(60.0, max(0.0, float(valor))) if valor else None
    except (TypeError, ValueError):
        return None


def _es_fallo_red(exc: BaseException) -> bool:
    return isinstance(exc, (ConnectionError, TimeoutError, http.client.IncompleteRead,
                            http.client.RemoteDisconnected)) or (
        isinstance(exc, urllib.error.URLError) and not isinstance(exc, urllib.error.HTTPError)
        and not isinstance(getattr(exc, "reason", None), ConnectionRefusedError))


_RE_PENSAMIENTO = re.compile(r"<think>.*?(?:</think>|$)", re.DOTALL)


def limpiar_pensamiento(texto: str) -> str:
    return _RE_PENSAMIENTO.sub("", texto).strip()


def interpretar_json(texto: str) -> dict:
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    try:
        datos = json.loads(texto)
        return datos if isinstance(datos, dict) else {}
    except json.JSONDecodeError:
        ini, fin = texto.find("{"), texto.rfind("}")
        if ini >= 0 and fin > ini:
            try:
                datos = json.loads(texto[ini:fin + 1])
                return datos if isinstance(datos, dict) else {}
            except json.JSONDecodeError:
                pass
    return {}


# ---------------------------------------------------------------------------
# Base común
# ---------------------------------------------------------------------------

class ClienteBase:
    nombre = ""

    def __init__(self, config: ConfigIA):
        self.config = config
        self.uso = {"entrada": 0, "salida": 0, "coste": 0.0, "llamadas": 0, "reutilizadas": 0, "reintentos": 0}
        self._cerrojo = threading.Lock()
        self.seudonimizador: Seudonimizador | None = None
        self.avisos: list[str] = []

    def avisar(self, texto: str) -> None:
        with self._cerrojo:
            if texto not in self.avisos:
                self.avisos.append(texto)

    def _clave_cache(self, *partes) -> str:
        datos = json.dumps([self.nombre, self.config.url_activa, self.modelo, self.config.temperatura,
                            self.config.esfuerzo_nube if self.config.en_nube else "", *partes],
                           ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(datos.encode()).hexdigest()

    def _con_reintentos(self, funcion, cancelar: threading.Event | None):
        """Ejecuta `funcion` reintentando ante fallos transitorios (red cortada, servidor saturado)."""
        for intento in range(REINTENTOS + 1):
            try:
                return funcion()
            except _Transitorio as exc:
                if intento >= REINTENTOS:
                    raise ErrorIA(f"{exc} Se ha reintentado {REINTENTOS} veces sin éxito; vuelve a intentarlo en unos "
                                  "minutos (lo ya analizado no se repetirá).") from exc
                with self._cerrojo:
                    self.uso["reintentos"] += 1
                esperar(exc.espera if exc.espera is not None else ESPERA_BASE * 2 ** intento, cancelar)
        raise AssertionError("inalcanzable")

    @property
    def modelo(self) -> str:
        return ""

    @property
    def descripcion(self) -> str:
        donde = "nube" if self.config.en_nube else "local"
        return f"{self.nombre} ({donde}), modelo {self.modelo or 'cargado en el servidor'}"

    def _sumar_uso(self, entrada: int = 0, salida: int = 0, coste: float = 0.0) -> None:
        with self._cerrojo:
            self.uso["entrada"] += int(entrada or 0)
            self.uso["salida"] += int(salida or 0)
            self.uso["coste"] += float(coste or 0.0)
            self.uso["llamadas"] += 1

    def resumen_uso(self) -> str:
        u = self.uso
        if not u["llamadas"] and not u.get("reutilizadas"):
            return ""
        miles = lambda n: f"{n:,}".replace(",", ".")  # noqa: E731
        if u["llamadas"]:
            texto = f"{u['llamadas']} llamada{'s' if u['llamadas'] != 1 else ''} al modelo, {miles(u['entrada'])} tokens de entrada y {miles(u['salida'])} de salida"
        else:
            texto = "ninguna llamada nueva al modelo"
        if u["coste"]:
            texto += f", coste aproximado {u['coste']:.3f} $".replace(".", ",")
        if u.get("reutilizadas"):
            n = u["reutilizadas"]
            texto += f"; {n} respuesta{'s' if n != 1 else ''} reutilizada{'s' if n != 1 else ''} de un intento anterior"
        return texto

    def registrar_archivos(self, nombres: list[str]) -> None:
        if self.seudonimizador is not None:
            self.seudonimizador.registrar_archivos(nombres)

    def chat(self, sistema: str, usuario: str, esquema: dict | None = None, max_salida: int = 2048,
             cancelar: threading.Event | None = None) -> str:
        raise NotImplementedError

    def chat_json(self, sistema: str, usuario: str, esquema: dict, max_salida: int = 2048,
                  cancelar: threading.Event | None = None) -> dict:
        return interpretar_json(self.chat(sistema, usuario, esquema, max_salida, cancelar))

    def comprobar(self) -> tuple[bool, str]:
        raise NotImplementedError

    def modelos(self) -> list[str]:
        return []


# ---------------------------------------------------------------------------
# Servidores compatibles con OpenAI: MTPLX (local) y OpenRouter (nube)
# ---------------------------------------------------------------------------

class ClienteOpenAI(ClienteBase):
    def __init__(self, config: ConfigIA, nube: bool):
        super().__init__(config)
        self.nube = nube
        self.nombre = "OpenRouter" if nube else "MTPLX"
        self.base = (config.url_nube if nube else config.url_mtplx).rstrip("/")
        self.clave = secretos.leer_clave() if nube else ""
        self._modelo = config.modelo_nube if nube else config.modelo_mtplx
        self._rechazados: set[str] = set()
        if nube and config.seudonimizar:
            self.seudonimizador = Seudonimizador()

    @property
    def modelo(self) -> str:
        return self._modelo

    def _cabeceras(self) -> dict:
        c = {"Content-Type": "application/json"}
        if self.clave:
            c["Authorization"] = f"Bearer {self.clave}"
        if self.nube:
            c["X-Title"] = "El Apremiador"
        return c

    def _get(self, ruta: str, timeout: int = 10):
        req = urllib.request.Request(self.base + ruta, headers=self._cabeceras())
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def modelos(self) -> list[str]:
        datos = self._get("/models", timeout=20)
        return sorted(m["id"] for m in datos.get("data", []) if isinstance(m, dict) and m.get("id"))

    def comprobar(self) -> tuple[bool, str]:
        if self.nube:
            if not self.clave:
                return False, "Falta la clave de OpenRouter: ponla en Ajustes > Nube."
            try:
                self._get("/key")
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    return False, "La clave de OpenRouter no es válida."
            except Exception:
                return False, "No hay conexión con OpenRouter."
            return True, f"Nube · {self.modelo}"
        try:
            disponibles = self.modelos()
        except Exception:
            return False, "MTPLX no responde. Abre la app MTPLX o ejecuta: mtplx start"
        if not disponibles:
            return False, "MTPLX no tiene ningún modelo cargado."
        if not self._modelo:
            self._modelo = disponibles[0]
        return True, f"Local · MTPLX · {self._modelo}"

    def _resolver_modelo(self) -> str:
        if not self._modelo and not self.nube:
            try:
                disponibles = self.modelos()
                self._modelo = disponibles[0] if disponibles else "mtplx"
            except Exception:
                self._modelo = "mtplx"
        return self._modelo

    def _mensaje_error(self, codigo: int, detalle: str) -> str:
        d = detalle.lower()
        if codigo in (400, 413) and _RE_CONTEXTO.search(detalle):
            if self.nube:
                return ("El texto enviado no cabe en el contexto del modelo de la nube. Analiza menos documentos a la "
                        "vez o elige un modelo con más contexto en Ajustes > Nube.")
            return (f"El texto enviado no cabe en el contexto del modelo de {self.nombre}. Analiza menos documentos a "
                    "la vez o carga el modelo con más contexto.")
        if self.nube:
            if codigo == 401:
                return "La clave de OpenRouter no es válida (error 401)."
            if codigo == 402:
                return "La cuenta de OpenRouter no tiene saldo suficiente (error 402)."
            if codigo == 403:
                return f"OpenRouter ha rechazado la petición (error 403): {detalle[:300]}"
            if codigo == 404 and ("endpoint" in d or "provider" in d):
                return ("Ningún proveedor de este modelo cumple los requisitos de privacidad exigidos (sin retención de "
                        "datos). Elige otro modelo o, bajo tu responsabilidad, desactiva esa opción en Ajustes > Nube.")
            if codigo == 404:
                return f"OpenRouter no encuentra el modelo {self.modelo} (error 404). Revisa el nombre en Ajustes > Nube."
        return f"{self.nombre} devolvió un error {codigo}: {detalle[:300]}"

    def chat(self, sistema: str, usuario: str, esquema: dict | None = None, max_salida: int = 2048,
             cancelar: threading.Event | None = None) -> str:
        self._resolver_modelo()  # La caché de MTPLX debe distinguir el modelo cargado.
        clave = self._clave_cache(sistema, usuario, esquema, max_salida, self.config.solo_zdr,
                                  self.seudonimizador is not None)
        guardada = _cache_leer(clave)
        if guardada is not None:
            with self._cerrojo:
                self.uso["reutilizadas"] += 1
            if self.seudonimizador is not None:
                self.seudonimizador.proteger(usuario)  # mantiene el recuento de datos protegidos
            return guardada

        seudo = self.seudonimizador
        if seudo is not None:
            usuario = seudo.proteger(usuario)
            if seudo.total:
                sistema = sistema + "\n" + AVISO_MODELO

        datos: dict = {
            "model": self._resolver_modelo(),
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            "stream": True,
            "temperature": self.config.temperatura,
            "max_tokens": max_salida,
        }
        opcionales: dict = {}
        margen = 0
        if self.nube:
            if self.modelo == "openai/gpt-6.3-astra":
                datos.pop("temperature")
            esfuerzo = ESFUERZOS.get(self.config.esfuerzo_nube)
            if esfuerzo:
                datos["reasoning"] = {"effort": esfuerzo, "exclude": True}
                margen = 8000  # margen para el razonamiento interno
                datos["max_tokens"] = max_salida + margen
            proveedor: dict = {"data_collection": "deny"}
            if self.config.solo_zdr:
                proveedor["zdr"] = True
            datos["provider"] = proveedor
            datos["usage"] = {"include": True}
        else:
            # Desactiva el modo "pensamiento" de Qwen y similares: para resumir no aporta y ralentiza
            opcionales["chat_template_kwargs"] = {"enable_thinking": False}
            opcionales["stream_options"] = {"include_usage": True}
        if esquema is not None:
            opcionales["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "ficha", "strict": True, "schema": esquema},
            }
        for c, valor in opcionales.items():
            if c not in self._rechazados:
                datos[c] = valor

        texto, cortada = self._con_reintentos(lambda: self._enviar(datos, opcionales, cancelar), cancelar)
        if cortada:
            # Respuesta cortada por el límite de salida: se repite una vez con el doble de margen
            datos["max_tokens"] = min(max(2 * max_salida, max_salida + 4096), 32000) + margen
            texto, cortada = self._con_reintentos(lambda: self._enviar(datos, opcionales, cancelar), cancelar)
        texto = limpiar_pensamiento(texto)
        if cortada:
            self.avisar("Alguna respuesta del modelo llegó cortada por el límite de longitud de salida: revisar que "
                        "el resumen esté completo.")
        if seudo is not None:
            texto = seudo.restaurar(texto)
        if not cortada and texto:
            _cache_guardar(clave, texto)
        return texto

    def _enviar(self, datos: dict, opcionales: dict, cancelar: threading.Event | None) -> tuple[str, bool]:
        """Una petición. Devuelve (texto, cortada por longitud). Lanza _Transitorio si merece reintento."""
        while True:
            if cancelar is not None and cancelar.is_set():
                raise Cancelado()
            req = urllib.request.Request(self.base + "/chat/completions", data=json.dumps(datos).encode(),
                                         headers=self._cabeceras())
            try:
                respuesta = urllib.request.urlopen(req, timeout=self.config.timeout)
            except urllib.error.HTTPError as exc:
                detalle = exc.read().decode(errors="ignore")
                espera = _retry_after(exc.headers)
                exc.close()
                if exc.code in (400, 413) and _RE_CONTEXTO.search(detalle):
                    raise ErrorIA(self._mensaje_error(exc.code, detalle)) from exc
                # Parámetros opcionales que el servidor no admite: se retiran y se reintenta.
                # Nunca se retiran las exigencias de privacidad ("provider").
                enviados = [k for k in opcionales if k in datos]
                if exc.code in (400, 422) and enviados:
                    culpables = [k for k in enviados if k in detalle] or enviados
                    with self._cerrojo:
                        self._rechazados.update(culpables)
                    for k in culpables:
                        datos.pop(k, None)
                    continue
                if exc.code in _CODIGOS_TRANSITORIOS:
                    raise _Transitorio(f"{self.nombre} no está disponible ahora mismo (error {exc.code}).", espera) from exc
                raise ErrorIA(self._mensaje_error(exc.code, detalle)) from exc
            except urllib.error.URLError as exc:
                if _es_fallo_red(exc):
                    raise _Transitorio(f"Se ha perdido la conexión con {self.nombre} ({exc.reason}).") from exc
                raise ErrorIA(self._sin_conexion(exc.reason)) from exc
            except (ConnectionError, TimeoutError) as exc:
                if isinstance(exc, ConnectionRefusedError):
                    raise ErrorIA(self._sin_conexion(exc)) from exc
                raise _Transitorio(f"Se ha perdido la conexión con {self.nombre} ({exc}).") from exc
            try:
                return self._leer_respuesta(respuesta, cancelar)
            except (ConnectionError, TimeoutError, http.client.IncompleteRead, http.client.HTTPException,
                    OSError) as exc:
                raise _Transitorio(f"La conexión con {self.nombre} se cortó a mitad de la respuesta.") from exc

    def _sin_conexion(self, motivo) -> str:
        if self.nube:
            return f"No se puede conectar con OpenRouter ({motivo}). Comprueba la conexión a Internet."
        return (f"No se puede conectar con {self.nombre} en {self.base}: {motivo}. "
                + ("Abre la app MTPLX o ejecuta: mtplx start" if self.nombre == "MTPLX" else ""))

    def _leer_respuesta(self, respuesta, cancelar: threading.Event | None) -> tuple[str, bool]:
        partes: list[str] = []
        bruto: list[str] = []
        estado = {"cortada": False}
        with respuesta:
            for linea_b in respuesta:
                if cancelar is not None and cancelar.is_set():
                    raise Cancelado()
                linea = linea_b.decode("utf-8", errors="ignore").strip()
                if not linea or linea.startswith(":"):  # comentarios SSE (": OPENROUTER PROCESSING")
                    continue
                bruto.append(linea)
                if linea.startswith("data:"):
                    linea = linea[5:].strip()
                if linea == "[DONE]":
                    break
                try:
                    trozo = json.loads(linea)
                except json.JSONDecodeError:
                    continue
                if isinstance(trozo, dict):
                    self._procesar_trozo(trozo, partes, estado)
        if not partes and bruto:
            # Servidor que ignora "stream" y devuelve la respuesta completa de una vez
            try:
                trozo = json.loads("\n".join(bruto))
                if isinstance(trozo, dict):
                    self._procesar_trozo(trozo, partes, estado)
            except json.JSONDecodeError:
                pass
        return "".join(partes), estado["cortada"]

    def _procesar_trozo(self, trozo: dict, partes: list[str], estado: dict) -> None:
        if "error" in trozo:
            error = trozo["error"]
            mensaje = error.get("message", error) if isinstance(error, dict) else error
            codigo = error.get("code") if isinstance(error, dict) else None
            if codigo in _CODIGOS_TRANSITORIOS or "overloaded" in str(mensaje).lower():
                raise _Transitorio(f"{self.nombre} está saturado ahora mismo ({mensaje}).")
            raise ErrorIA(f"{self.nombre}: {mensaje}")
        for opcion in trozo.get("choices", []) or []:
            delta = opcion.get("delta") or opcion.get("message") or {}
            contenido = delta.get("content")  # se ignora "reasoning"/"reasoning_content"
            if isinstance(contenido, str):
                partes.append(contenido)
            if opcion.get("finish_reason") == "length":
                estado["cortada"] = True
        uso = trozo.get("usage")
        if isinstance(uso, dict):
            self._sumar_uso(uso.get("prompt_tokens", 0), uso.get("completion_tokens", 0), uso.get("cost", 0) or 0)


# ---------------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------------

class ClienteOllama(ClienteBase):
    nombre = "Ollama"

    def __init__(self, config: ConfigIA):
        super().__init__(config)
        self._sin_think = False

    @property
    def modelo(self) -> str:
        return self.config.modelo_ollama

    def _peticion(self, ruta: str, datos: dict | None = None, timeout: int | None = None):
        url = self.config.url_ollama.rstrip("/") + ruta
        cuerpo = json.dumps(datos).encode() if datos is not None else None
        req = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": "application/json"})
        return urllib.request.urlopen(req, timeout=timeout or self.config.timeout)

    def modelos(self) -> list[str]:
        with self._peticion("/api/tags", timeout=5) as r:
            datos = json.load(r)
        return sorted(m["name"] for m in datos.get("models", []))

    def comprobar(self) -> tuple[bool, str]:
        try:
            modelos = self.modelos()
        except Exception:
            return False, "Ollama no responde. Ábrelo o instálalo desde ollama.com."
        if not modelos:
            return False, "Ollama no tiene modelos. Ejecuta: ollama pull " + self.modelo
        if self.modelo not in modelos and f"{self.modelo}:latest" not in modelos:
            return False, f"El modelo {self.modelo} no está instalado (ollama pull {self.modelo})."
        return True, f"Local · Ollama · {self.modelo}"

    def chat(self, sistema: str, usuario: str, esquema: dict | None = None, max_salida: int = 2048,
             cancelar: threading.Event | None = None) -> str:
        clave = self._clave_cache(sistema, usuario, esquema, max_salida, self.config.ctx_local)
        guardada = _cache_leer(clave)
        if guardada is not None:
            with self._cerrojo:
                self.uso["reutilizadas"] += 1
            return guardada
        datos = {
            "model": self.modelo,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            "stream": True,
            "keep_alive": "15m",
            "options": {"num_ctx": self.config.ctx_local, "temperature": self.config.temperatura,
                        "num_predict": max_salida},
        }
        if esquema is not None:
            datos["format"] = esquema
        texto, cortada = self._con_reintentos(lambda: self._enviar(datos, cancelar), cancelar)
        if cortada:
            datos["options"]["num_predict"] = min(max(2 * max_salida, max_salida + 4096), 32000)
            texto, cortada = self._con_reintentos(lambda: self._enviar(datos, cancelar), cancelar)
        if cortada:
            self.avisar("Alguna respuesta del modelo llegó cortada por el límite de longitud de salida: revisar que "
                        "el resumen esté completo.")
        texto = limpiar_pensamiento(texto)
        if not cortada and texto:
            _cache_guardar(clave, texto)
        return texto

    def _enviar(self, datos: dict, cancelar: threading.Event | None) -> tuple[str, bool]:
        while True:
            if cancelar is not None and cancelar.is_set():
                raise Cancelado()
            if not self._sin_think:
                datos["think"] = False
            else:
                datos.pop("think", None)
            try:
                respuesta = self._peticion("/api/chat", datos)
            except urllib.error.HTTPError as exc:
                detalle = exc.read().decode(errors="ignore")
                exc.close()
                if "think" in detalle.lower() and not self._sin_think:
                    self._sin_think = True
                    continue
                if exc.code == 404 and "not found" in detalle.lower():
                    raise ErrorIA(f"El modelo {self.modelo} no está instalado en Ollama (ollama pull {self.modelo}).") from exc
                if exc.code in _CODIGOS_TRANSITORIOS:
                    raise _Transitorio(f"Ollama no está disponible ahora mismo (error {exc.code}).") from exc
                raise ErrorIA(f"Ollama devolvió un error {exc.code}: {detalle[:300]}") from exc
            except urllib.error.URLError as exc:
                if _es_fallo_red(exc):
                    raise _Transitorio(f"Se ha perdido la conexión con Ollama ({exc.reason}).") from exc
                raise ErrorIA(f"No se puede conectar con Ollama en {self.config.url_ollama}: {exc.reason}. "
                              "Abre Ollama o instálalo desde ollama.com.") from exc
            except (ConnectionError, TimeoutError) as exc:
                raise _Transitorio(f"Se ha perdido la conexión con Ollama ({exc}).") from exc
            try:
                return self._leer(respuesta, cancelar)
            except (ConnectionError, TimeoutError, http.client.IncompleteRead, http.client.HTTPException,
                    OSError) as exc:
                raise _Transitorio("La conexión con Ollama se cortó a mitad de la respuesta.") from exc

    def _leer(self, respuesta, cancelar: threading.Event | None) -> tuple[str, bool]:
        partes: list[str] = []
        cortada = False
        with respuesta:
            for linea in respuesta:
                if cancelar is not None and cancelar.is_set():
                    raise Cancelado()
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    trozo = json.loads(linea)
                except json.JSONDecodeError:
                    continue
                if not isinstance(trozo, dict):
                    continue
                if "error" in trozo:
                    raise ErrorIA(f"Ollama: {trozo['error']}")
                partes.append((trozo.get("message") or {}).get("content", "") or "")
                if trozo.get("done"):
                    cortada = trozo.get("done_reason") == "length"
                    self._sumar_uso(trozo.get("prompt_eval_count", 0), trozo.get("eval_count", 0))
                    break
        return "".join(partes), cortada


def crear_cliente(config: ConfigIA) -> ClienteBase:
    if config.en_nube:
        return ClienteOpenAI(config, nube=True)
    if config.motor_local == "ollama":
        return ClienteOllama(config)
    return ClienteOpenAI(config, nube=False)
