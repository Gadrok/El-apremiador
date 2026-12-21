# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
import os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))))
import tesseract_comun
from winrt.runtime import es_mta
class Rect:
    __match_args__ = ("x", "y", "width", "height")
    def __init__(self, x, y, w, h): self.x, self.y, self.width, self.height = float(x), float(y), float(w), float(h)
class OcrWord:
    def __init__(self, t, r): self.text, self.bounding_rect = t, r
class OcrLine:
    def __init__(self, ws): self.words = ws; self.text = " ".join(w.text for w in ws)
class OcrResult:
    def __init__(self, ls): self.lines = ls; self.text = "\n".join(l.text for l in ls); self.text_angle = None
class IAsyncOperation:
    def __init__(self, f): self._f = f
    def get(self):
        if not es_mta():
            raise RuntimeError("WinRT: get() no se puede llamar desde un apartamento de un solo hilo (STA)")
        return self._f()
    def __await__(self):
        yield
        return self._f()
class OcrEngine_Static(type):
    @property
    def max_image_dimension(cls): return 2600
    @property
    def available_recognizer_languages(cls): return []
class OcrEngine(metaclass=OcrEngine_Static):
    def __init__(self, idioma="es-ES"):
        from winrt.windows.globalization import Language
        self.recognizer_language = Language(idioma)
    def recognize_async(self, bitmap, /):
        if os.environ.get("SIM_OCR_FALLA") == "1":
            raise OSError("fallo simulado del OCR de Windows")
        if max(bitmap.pixel_width, bitmap.pixel_height) > 2600:
            raise ValueError("imagen mayor que max_image_dimension")
        def hacer():
            img = Image.frombytes("RGBA", (bitmap.pixel_width, bitmap.pixel_height), bitmap.datos)
            return OcrResult([OcrLine([OcrWord(t, Rect(x, y, w, h)) for t, x, y, w, h in linea])
                              for linea in tesseract_comun.leer(img)])
        return IAsyncOperation(hacer)
    @staticmethod
    def is_language_supported(language, /):
        return language.language_tag in os.environ.get("SIM_IDIOMAS_OCR", "es-ES").split(",")
    @staticmethod
    def try_create_from_language(language, /):
        return OcrEngine(language.language_tag) if OcrEngine.is_language_supported(language) else None
    @staticmethod
    def try_create_from_user_profile_languages():
        return OcrEngine(os.environ.get("SIM_IDIOMA_PERFIL", "en-US"))
