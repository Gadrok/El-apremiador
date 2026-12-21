"""Robustez de la conexión con los motores de IA (1.4.0).

Un servidor local de guion responde a cada petición según el caso: error 503 con Retry-After,
corte de la conexión a mitad de la respuesta, respuesta cortada por longitud (finish_reason /
done_reason "length"), error 400 por contexto excedido, servidor apagado y cancelación durante
la espera entre reintentos. Comprueba también la caché de respuestas (repetir un análisis tras
un error no vuelve a pagar lo ya hecho) y que nunca se retiran las exigencias de privacidad.

Uso: python tests/prueba_robustez.py
Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OPENROUTER_API_KEY"] = "sk-or-prueba"

from resumidor import ia  # noqa: E402
from resumidor.config import ConfigIA  # noqa: E402

ia.ESPERA_BASE = 0.05  # reintentos rápidos en la prueba
GUION: list[str] = []   # acciones pendientes; cuando se acaba, responde bien
RECIBIDAS: list[dict] = []
fallos: list[str] = []


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    print(("  OK   " if condicion else "  FALLO ") + nombre + (f"  ({detalle})" if detalle else ""))
    if not condicion:
        fallos.append(nombre)


class Guion(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, datos, codigo=200, cabeceras=None):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        for k, v in (cabeceras or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _trozo(self, texto: str):
        datos = texto.encode()
        self.wfile.write(f"{len(datos):x}\r\n".encode() + datos + b"\r\n")
        self.wfile.flush()

    def do_GET(self):
        self._json({"data": [{"id": "modelo"}], "models": [{"name": "modelo"}]})

    def do_POST(self):
        datos = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        RECIBIDAS.append(datos)
        accion = GUION.pop(0) if GUION else "bien"
        ollama = self.path == "/api/chat"
        if accion in ("503", "503-sin-espera"):
            self._json({"error": {"message": "overloaded"}}, 503, {"Retry-After": "0"} if accion == "503" else None)
            return
        if accion == "contexto":
            self._json({"error": {"message": "This model's maximum context length is 8192 tokens. "
                                             "However, you requested 12000 tokens."}}, 400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson" if ollama else "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        if accion == "corte":
            self._trozo('data: {"choices": [{"delta": {"content": "a medias"}}]}\n\n' if not ollama
                        else '{"message": {"content": "a medias"}, "done": false}\n')
            self.wfile.write(b"5\r\nab")  # trozo incompleto y cierre: conexión cortada
            self.wfile.flush()
            self.close_connection = True
            return
        if accion == "lento":
            time.sleep(1.5)
        cortada = accion == "length"
        texto = "respuesta cortada" if cortada else f"respuesta completa {datos.get('max_tokens') or datos.get('options', {}).get('num_predict')}"
        if ollama:
            self._trozo(json.dumps({"message": {"content": texto}, "done": False}) + "\n")
            self._trozo(json.dumps({"message": {"content": ""}, "done": True, "done_reason": "length" if cortada else "stop",
                                    "prompt_eval_count": 10, "eval_count": 5}) + "\n")
        else:
            self._trozo("data: " + json.dumps({"choices": [{"delta": {"content": texto},
                                                            "finish_reason": "length" if cortada else "stop"}]}) + "\n\n")
            self._trozo("data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5,
                                                                        "cost": 0.001}}) + "\n\n")
            self._trozo("data: [DONE]\n\n")
        self._trozo("")


def caso(cliente_cfg: ConfigIA, guion: list[str], usuario: str, cancelar=None):
    GUION[:] = guion
    RECIBIDAS.clear()
    cliente = ia.crear_cliente(cliente_cfg)
    try:
        return cliente, cliente.chat("sistema", usuario, max_salida=100, cancelar=cancelar), None
    except Exception as exc:  # noqa: BLE001
        return cliente, None, exc


def main() -> int:
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Guion)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    puerto = servidor.server_address[1]
    nube = ConfigIA(modo="nube", url_nube=f"http://127.0.0.1:{puerto}/api/v1", esfuerzo_nube="ninguno")
    mtplx = ConfigIA(modo="local", motor_local="mtplx", url_mtplx=f"http://127.0.0.1:{puerto}/v1", modelo_mtplx="m")
    ollama = ConfigIA(modo="local", motor_local="ollama", url_ollama=f"http://127.0.0.1:{puerto}", modelo_ollama="m")

    for nombre, cfg in (("OpenRouter", nube), ("MTPLX", mtplx), ("Ollama", ollama)):
        print(nombre)
        ia.vaciar_cache()
        c, texto, exc = caso(cfg, ["503", "corte"], f"{nombre} uno")
        comprobar("503 y corte a mitad: reintenta y termina bien", texto and texto.startswith("respuesta completa")
                  and len(RECIBIDAS) == 3 and c.uso["reintentos"] == 2, f"{texto!r}, {len(RECIBIDAS)} peticiones, {exc}")
        if nombre == "OpenRouter":
            comprobar("  los reintentos conservan la privacidad (ZDR y sin entrenamiento)",
                      all(r.get("provider") == {"data_collection": "deny", "zdr": True} for r in RECIBIDAS))
        c, texto, exc = caso(cfg, ["503"] * 10, f"{nombre} dos")
        comprobar("Servidor saturado de forma persistente: error claro tras 3 reintentos",
                  isinstance(exc, ia.ErrorIA) and "reintentado 3 veces" in str(exc) and len(RECIBIDAS) == 4, str(exc))
        c, texto, exc = caso(cfg, ["length"], f"{nombre} tres")
        comprobar("Respuesta cortada por longitud: repite con más margen", texto is not None and "completa" in texto
                  and len(RECIBIDAS) == 2 and not c.avisos, f"{texto!r}")
        c, texto, exc = caso(cfg, ["length", "length"], f"{nombre} cuatro")
        comprobar("  si vuelve a cortarse: aviso en el resultado", texto == "respuesta cortada" and c.avisos
                  and "cortada" in c.avisos[0], str(c.avisos))
        if nombre != "Ollama":
            c, texto, exc = caso(cfg, ["contexto"], f"{nombre} cinco")
            comprobar("Error 400 de contexto: mensaje claro y sin retirar parámetros", isinstance(exc, ia.ErrorIA)
                      and "no cabe en el contexto" in str(exc) and len(RECIBIDAS) == 1, str(exc))
        # Caché: el mismo análisis tras un error no repite lo ya hecho
        c1, t1, _ = caso(cfg, [], f"{nombre} seis")
        c2, t2, _ = caso(cfg, [], f"{nombre} seis")
        comprobar("Caché: la misma petición no se vuelve a enviar", t1 == t2 and len(RECIBIDAS) == 0
                  and c2.uso["reutilizadas"] == 1 and "reutilizada" in c2.resumen_uso(), c2.resumen_uso())
        c, t3, _ = caso(cfg, [], f"{nombre} siete")
        comprobar("  una petición distinta sí se envía", len(RECIBIDAS) == 1)

    print("Cancelación y servidor apagado")
    ia.ESPERA_BASE = 5.0
    cancelar = threading.Event()
    threading.Timer(0.3, cancelar.set).start()
    t0 = time.time()
    _, texto, exc = caso(nube, ["503-sin-espera"] * 2, "cancelar", cancelar)
    comprobar("Cancelar durante la espera entre reintentos es inmediato", isinstance(exc, ia.Cancelado)
              and time.time() - t0 < 2, f"{time.time() - t0:.1f} s, {exc!r}")
    ia.ESPERA_BASE = 0.05
    servidor.shutdown()
    servidor.server_close()
    for nombre, cfg in (("MTPLX", mtplx), ("Ollama", ollama)):
        ia.vaciar_cache()
        t0 = time.time()
        _, texto, exc = caso(cfg, [], f"apagado {nombre}")
        comprobar(f"{nombre} apagado: error inmediato que dice cómo arrancarlo", isinstance(exc, ia.ErrorIA)
                  and ("mtplx start" in str(exc) or "Abre Ollama" in str(exc)) and time.time() - t0 < 2, str(exc))

    print("\n" + ("OK: conexión robusta en todos los casos" if not fallos else f"FALLOS: {', '.join(fallos)}"))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
