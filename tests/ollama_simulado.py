# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""Servidor que imita las API de Ollama, MTPLX (OpenAI en /v1) y OpenRouter (/api/v1).

Uso: python ollama_simulado.py PUERTO [--estricto]
--estricto: rechaza con 400 los parámetros "chat_template_kwargs" y "response_format",
como haría un servidor que no los admite. Registra las peticiones en
/tmp/peticiones_simulador.jsonl.
"""

import json
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ESTRICTO = "--estricto" in sys.argv


def respuesta_modelo(usuario: str, quiere_json: bool) -> str:
    if quiere_json:
        preguntas = sorted(set(re.findall(r"pregunta (\d+)", usuario, re.IGNORECASE)), key=int)
        nombre = re.search(r"(\[PERSONA_\d+\]|(?:Dña\. )[A-ZÁÉÍÓÚ][a-záéíóú]+ [A-ZÁÉÍÓÚ][a-záéíóú]+ [A-ZÁÉÍÓÚ][a-záéíóú]+)", usuario)
        return json.dumps({
            "autor": nombre.group(1).replace("Dña. ", "") if nombre else "No consta",
            "tipo_escrito": "reclamación",
            "objeto": "plantilla provisional del primer ejercicio",
            "cuestiones": [{"cuestion": f"Pregunta {p} del primer ejercicio", "argumento": "Respuesta incorrecta según la norma citada.",
                            "fundamento": "Ley 39/2015", "peticion": "Corregir o anular"} for p in preguntas]
            or [{"cuestion": "Motivación de la calificación", "argumento": "Falta de criterios de corrección.",
                 "fundamento": "art. 35 LPACAP", "peticion": "Revisión"}],
            "peticion_general": "Rectificación de la plantilla",
            "relleno": "Invocaciones genéricas a igualdad, mérito y capacidad.",
        }, ensure_ascii=False)
    if "FALLO (texto literal)" in usuario:
        return ("<think>razonando...</think>**Quién gana:** El recurrente gana parcialmente — se anula la exclusión y se reconoce "
                "su derecho a la bolsa, pero se rechaza la indemnización.\n\nIdentificación: Juzgado de lo Contencioso-"
                "Administrativo n.º 3 de Málaga.\n\n- Por qué: el resguardo del título acredita la titulación.\n\nCostas: sin imposición.")
    marcadores = sorted(set(re.findall(r"\[PERSONA_\d+\]", usuario)))
    quienes = ", ".join(marcadores[:3]) if marcadores else "García, Ruiz y Moreno"
    return ("Visión general: se han presentado varios escritos.\n\n"
            f"Pregunta 23 del primer ejercicio (3 escritos): los aspirantes {quienes} sostienen que la respuesta es la D.\n\n"
            "Contenido descartado: invocaciones genéricas.")


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _json(self, datos, codigo=200):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path == "/api/tags":
            self._json({"models": [{"name": "qwen3.6:35b"}, {"name": "qwen3.8:27b"}, {"name": "gemma4:26b"}]})
        elif self.path == "/v1/models":
            self._json({"object": "list", "data": [{"id": "Youssofal/Qwen3.8-27B-MTPLX-Optimized-Speed"}]})
        elif self.path == "/api/v1/models":
            self._json({"data": [{"id": "openai/gpt-6.3-astra"}, {"id": "anthropic/claude-sonnet-5.5"}, {"id": "anthropic/claude-opus-5.5"},
                                 {"id": "google/gemini-4-carbon"}]})
        elif self.path == "/api/v1/key":
            if self.headers.get("Authorization") != "Bearer sk-or-prueba":
                self._json({"error": {"message": "No auth"}}, 401)
            else:
                self._json({"data": {"label": "prueba", "usage": 0}})
        else:
            self._json({"error": "no"}, 404)

    def do_POST(self):
        datos = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with open("/tmp/peticiones_simulador.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ruta": self.path, "auth": self.headers.get("Authorization", ""), "cuerpo": datos},
                               ensure_ascii=False) + "\n")
        usuario = datos["messages"][-1]["content"]

        if self.path == "/api/chat":  # Ollama
            texto = respuesta_modelo(usuario, bool(datos.get("format")))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for i in range(0, len(texto), 40):
                self._trozo(json.dumps({"message": {"content": texto[i:i + 40]}, "done": False}) + "\n")
            self._trozo(json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 100, "eval_count": 50}) + "\n")
            self._trozo("")
            return

        # OpenAI / OpenRouter
        nube = self.path.startswith("/api/v1")
        if nube and self.headers.get("Authorization") != "Bearer sk-or-prueba":
            self._json({"error": {"message": "User not found", "code": 401}}, 401)
            return
        if not nube and ESTRICTO:
            for campo in ("chat_template_kwargs", "response_format"):
                if campo in datos:
                    self._json({"error": {"message": f"Unsupported field: {campo}"}}, 400)
                    return
        quiere_json = "response_format" in datos or "Responde solo con el JSON" in usuario
        texto = respuesta_modelo(usuario, quiere_json)
        time.sleep(0.3 if nube else 0.05)  # para comprobar el paralelismo
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        if nube:
            self._trozo(": OPENROUTER PROCESSING\n\n")
        for i in range(0, len(texto), 40):
            ev = {"choices": [{"index": 0, "delta": {"content": texto[i:i + 40]}}]}
            if nube and i == 0:
                ev["choices"][0]["delta"]["reasoning"] = "pensamiento interno que no debe aparecer"
            self._trozo("data: " + json.dumps(ev, ensure_ascii=False) + "\n\n")
        uso = {"prompt_tokens": 1000, "completion_tokens": 200}
        if nube:
            uso["cost"] = 0.0075
        self._trozo("data: " + json.dumps({"choices": [], "usage": uso}) + "\n\n")
        self._trozo("data: [DONE]\n\n")
        self._trozo("")

    def _trozo(self, texto: str):
        datos = texto.encode()
        self.wfile.write(f"{len(datos):x}\r\n".encode() + datos + b"\r\n")
        self.wfile.flush()


if __name__ == "__main__":
    puerto = int(sys.argv[1]) if len(sys.argv) > 1 else 11435
    ThreadingHTTPServer(("127.0.0.1", puerto), Manejador).serve_forever()
