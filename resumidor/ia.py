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

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re
import threading
lazy import json
lazy import time
lazy import urllib.error
lazy import urllib.request

lazy from . import secretos
lazy from .seudonimos import AVISO_MODELO, Seudonimizador
from .config import ESFUERZOS, MODELOS_NUBE_SUGERIDOS, MODOS, MOTORES_LOCALES, ConfigIA  # noqa: F401


class Cancelado(Exception):
    pass


class ErrorIA(Exception):
    pass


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
        self.uso = {"entrada": 0, "salida": 0, "coste": 0.0, "llamadas": 0}
        self._cerrojo = threading.Lock()
        self.seudonimizador: Seudonimizador | None = None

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
        if not u["llamadas"]:
            return ""
        miles = lambda n: f"{n:,}".replace(",", ".")  # noqa: E731
        texto = f"{u['llamadas']} llamada{'s' if u['llamadas'] != 1 else ''} al modelo, {miles(u['entrada'])} tokens de entrada y {miles(u['salida'])} de salida"
        if u["coste"]:
            texto += f", coste aproximado {u['coste']:.3f} $".replace(".", ",")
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
        if self.nube:
            if codigo == 401:
                return "La clave de OpenRouter no es válida (error 401)."
            if codigo == 402:
                return "La cuenta de OpenRouter no tiene saldo suficiente (error 402)."
            if codigo == 404 and ("endpoint" in d or "provider" in d):
                return ("Ningún proveedor de este modelo cumple los requisitos de privacidad exigidos (sin retención de "
                        "datos). Elige otro modelo o, bajo tu responsabilidad, desactiva esa opción en Ajustes > Nube.")
        return f"{self.nombre} devolvió un error {codigo}: {detalle[:300]}"

    def chat(self, sistema: str, usuario: str, esquema: dict | None = None, max_salida: int = 2048,
             cancelar: threading.Event | None = None) -> str:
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
        if self.nube:
            esfuerzo = ESFUERZOS.get(self.config.esfuerzo_nube)
            if esfuerzo:
                datos["reasoning"] = {"effort": esfuerzo, "exclude": True}
                datos["max_tokens"] = max_salida + 8000  # margen para el razonamiento interno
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
        for clave, valor in opcionales.items():
            if clave not in self._rechazados:
                datos[clave] = valor

        texto = limpiar_pensamiento(self._enviar(datos, opcionales, cancelar))
        if seudo is not None:
            texto = seudo.restaurar(texto)
        return texto

    def _enviar(self, datos: dict, opcionales: dict, cancelar: threading.Event | None, intento: int = 0) -> str:
        if cancelar is not None and cancelar.is_set():
            raise Cancelado()
        req = urllib.request.Request(self.base + "/chat/completions", data=json.dumps(datos).encode(),
                                     headers=self._cabeceras())
        try:
            respuesta = urllib.request.urlopen(req, timeout=self.config.timeout)
        except urllib.error.HTTPError as exc:
            detalle = exc.read().decode(errors="ignore")
            exc.close()
            # Parámetros opcionales que el servidor no admite: se retiran y se reintenta.
            # Nunca se retiran las exigencias de privacidad ("provider").
            enviados = [k for k in opcionales if k in datos]
            if exc.code in (400, 422) and enviados:
                culpables = [k for k in enviados if k in detalle] or enviados
                with self._cerrojo:
                    self._rechazados.update(culpables)
                for k in culpables:
                    datos.pop(k, None)
                return self._enviar(datos, opcionales, cancelar, intento)
            if exc.code in (429, 500, 502, 503, 504) and intento < 3:
                time.sleep(3 * 2 ** intento)
                return self._enviar(datos, opcionales, cancelar, intento + 1)
            raise ErrorIA(self._mensaje_error(exc.code, detalle)) from exc
        except urllib.error.URLError as exc:
            raise ErrorIA(f"No se puede conectar con {self.nombre} en {self.base}: {exc.reason}") from exc

        partes: list[str] = []
        bruto: list[str] = []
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
                self._procesar_trozo(trozo, partes)
        if not partes and bruto:
            # Servidor que ignora "stream" y devuelve la respuesta completa de una vez
            try:
                self._procesar_trozo(json.loads("\n".join(bruto)), partes)
            except json.JSONDecodeError:
                pass
        return "".join(partes)

    def _procesar_trozo(self, trozo: dict, partes: list[str]) -> None:
        if "error" in trozo:
            error = trozo["error"]
            mensaje = error.get("message", error) if isinstance(error, dict) else error
            raise ErrorIA(f"{self.nombre}: {mensaje}")
        for opcion in trozo.get("choices", []) or []:
            delta = opcion.get("delta") or opcion.get("message") or {}
            contenido = delta.get("content")  # se ignora "reasoning"/"reasoning_content"
            if isinstance(contenido, str):
                partes.append(contenido)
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
        if not self._sin_think:
            datos["think"] = False
        try:
            respuesta = self._peticion("/api/chat", datos)
        except urllib.error.HTTPError as exc:
            detalle = exc.read().decode(errors="ignore")
            exc.close()
            if "think" in detalle.lower() and not self._sin_think:
                self._sin_think = True
                return self.chat(sistema, usuario, esquema, max_salida, cancelar)
            raise ErrorIA(f"Ollama devolvió un error {exc.code}: {detalle[:300]}") from exc
        except urllib.error.URLError as exc:
            raise ErrorIA(f"No se puede conectar con Ollama en {self.config.url_ollama}: {exc.reason}") from exc

        partes: list[str] = []
        with respuesta:
            for linea in respuesta:
                if cancelar is not None and cancelar.is_set():
                    raise Cancelado()
                linea = linea.strip()
                if not linea:
                    continue
                trozo = json.loads(linea)
                if "error" in trozo:
                    raise ErrorIA(str(trozo["error"]))
                partes.append(trozo.get("message", {}).get("content", ""))
                if trozo.get("done"):
                    self._sumar_uso(trozo.get("prompt_eval_count", 0), trozo.get("eval_count", 0))
                    break
        return limpiar_pensamiento("".join(partes))


def crear_cliente(config: ConfigIA) -> ClienteBase:
    if config.en_nube:
        return ClienteOpenAI(config, nube=True)
    if config.motor_local == "ollama":
        return ClienteOllama(config)
    return ClienteOpenAI(config, nube=False)
