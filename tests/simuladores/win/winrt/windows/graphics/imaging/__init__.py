# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
import enum
class BitmapAlphaMode(enum.IntEnum):
    PREMULTIPLIED = 0
    STRAIGHT = 1
    IGNORE = 2
class BitmapPixelFormat(enum.IntEnum):
    UNKNOWN = 0
    RGBA16 = 12
    RGBA8 = 30
    GRAY16 = 57
    GRAY8 = 62
    BGRA8 = 87
class SoftwareBitmap:
    def __init__(self, datos, formato, ancho, alto, alfa):
        self.datos, self.formato, self.pixel_width, self.pixel_height, self.alfa = datos, formato, ancho, alto, alfa
    @classmethod
    def create_copy_from_buffer(cls, source, format, width, height, alpha=BitmapAlphaMode.PREMULTIPLIED, /):
        datos = bytes(memoryview(source))
        if format != BitmapPixelFormat.RGBA8:
            raise ValueError("el simulador solo admite RGBA8")
        if len(datos) != width * height * 4:
            raise ValueError(f"tamaño de búfer incorrecto: {len(datos)} != {width}*{height}*4")
        return cls(datos, format, width, height, alpha)
