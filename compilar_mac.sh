#!/bin/bash
# Compila "El Apremiador.app" con créditos y versión, sin instalarla.
# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
# Para la instalación completa (dependencias, app en Aplicaciones, clave de OpenRouter) usa ./instalar.sh
exec "$(dirname "$0")/instalar.sh" --solo-compilar "$@"
