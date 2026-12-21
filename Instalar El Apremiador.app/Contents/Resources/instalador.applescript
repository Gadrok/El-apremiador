-- Asistente de instalación de El Apremiador (sin Terminal).
-- Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
--
-- Lo compila y abre "Instalar El Apremiador.app". Muestra una ventana con barra de progreso,
-- ejecuta instalar.sh en segundo plano (sin Terminal), avisa con una notificación al terminar
-- y abre la app. Si algo falla, explica el motivo y deja el registro en ~/Library/Logs/El Apremiador.

use AppleScript version "2.4"
use scripting additions

property nombreApp : "El Apremiador"
property idCache : "es.benalmadena.rrhh.resumidor.instalador"

on run
	set biblioteca to POSIX path of (path to library folder from user domain)
	set carpetaCache to biblioteca & "Caches/" & idCache & "/"
	set temporal to (do shell script "dirname " & quoted form of (POSIX path of (path to me))) & "/"
	try
		do shell script "test -f " & quoted form of (temporal & "proyecto.txt")
		set carpetaCache to temporal
	end try
	activate
	set carpetaLogs to biblioteca & "Logs/El Apremiador/"
	set proyecto to do shell script "cat " & quoted form of (carpetaCache & "proyecto.txt")
	set fecha to do shell script "date +%Y%m%d-%H%M%S"
	set registro to carpetaLogs & "instalacion-" & fecha & ".log"
	set progreso to do shell script "mktemp " & quoted form of (carpetaCache & "progreso.XXXXXX")
	do shell script "mkdir -p " & quoted form of carpetaLogs & " && : > " & quoted form of progreso
	set laVersion to do shell script "sed -n 's/^__version__ = \"\\(.*\\)\"/\\1/p' " & quoted form of (proyecto & "/resumidor/__init__.py")
	set titulo to "Instalar " & nombreApp

	-- Bienvenida y, si procede, MTPLX
	set bienvenida to "Se va a instalar " & nombreApp & " " & laVersion & " en la carpeta Aplicaciones." & return & return & "Cierra la app antes de continuar. La compilación de respaldo y MTPLX necesitan Internet. Se conservan tus ajustes y tu clave de OpenRouter." & return & return & "Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena."
	set opciones to " --sin-mtplx"
	set ofrecerMtplx to false
	if (do shell script "uname -m") is "arm64" then
		try
			do shell script "test -x \"$HOME/.local/bin/mtplx\" || PATH=/opt/homebrew/bin:/usr/local/bin:$PATH command -v mtplx"
		on error
			set ofrecerMtplx to true
		end try
	end if
	if ofrecerMtplx then
		set respuesta to display dialog bienvenida & return & return & "¿Instalar también MTPLX, el motor de IA local recomendado para el modo Local?" buttons {"Cancelar", "Solo la app", "App y MTPLX"} default button "Solo la app" cancel button "Cancelar" with title titulo with icon note
		if button returned of respuesta is "App y MTPLX" then set opciones to " --mtplx"
	else
		display dialog bienvenida buttons {"Cancelar", "Instalar"} default button "Instalar" cancel button "Cancelar" with title titulo with icon note
	end if

	-- Compilación en segundo plano
	set orden to "cd " & quoted form of proyecto & " || exit 1; /bin/bash ./instalar.sh --no-interactivo" & opciones & " --progreso " & quoted form of progreso & " --registro " & quoted form of registro & " >/dev/null 2>&1 & echo $!"
	set pid to do shell script orden
	set totalPasos to 10
	set progress total steps to totalPasos
	set progress completed steps to 0
	set progress description to "Instalando " & nombreApp & " " & laVersion
	set progress additional description to "Preparando…"
	set resultado to ""
	try
		repeat
			delay 0.5
			set linea to do shell script "tail -n 1 " & quoted form of progreso & " 2>/dev/null || true"
			if linea starts with "PASO|" then
				set campos to my partir(linea, "|")
				set totalPasos to (item 3 of campos) as integer
				set progress total steps to totalPasos
				set progress completed steps to ((item 2 of campos) as integer) - 1
				set progress additional description to "Paso " & (item 2 of campos) & " de " & (item 3 of campos) & ": " & (item 4 of campos)
			else if linea starts with "FIN|" then
				set resultado to linea
				exit repeat
			end if
			try
				do shell script "kill -0 " & pid
			on error
				delay 0.5
				set resultado to do shell script "tail -n 1 " & quoted form of progreso & " 2>/dev/null || true"
				if resultado does not start with "FIN|" then set resultado to "FIN|ERROR|El proceso de instalación se ha detenido sin terminar."
				exit repeat
			end try
		end repeat
	on error mensajeError number numeroError
		if numeroError is -128 then
			-- Botón "Detener" de la ventana de progreso: se cancela y se deshace lo que estuviera a medias
			set progress additional description to "Cancelando…"
			do shell script "kill -TERM " & pid & " 2>/dev/null; true"
			repeat 60 times
				delay 0.5
				try
					do shell script "kill -0 " & pid
				on error
					exit repeat
				end try
			end repeat
			set resultado to "FIN|CANCELADO"
		else
			set resultado to "FIN|ERROR|" & mensajeError
		end if
	end try

	-- Resultado
	set campos to my partir(resultado, "|")
	set estado to item 2 of campos
	if estado is "OK" then
		set progress completed steps to totalPasos
		set progress additional description to "Instalación terminada"
		set rutaApp to item 3 of campos
		set avisos to ""
		if (count of campos) > 3 then set avisos to item 4 of campos
		set mensaje to "Versión " & laVersion & " instalada en Aplicaciones."
		if avisos is not "" then set mensaje to mensaje & " Avisos: " & avisos
		display notification mensaje with title nombreApp subtitle "Instalación terminada" sound name "Glass"
		set dmg to do shell script "sed -n 's/^DMG|//p' " & quoted form of progreso
		set botones to {"Cerrar", "Abrir"}
		if dmg is not "" then set botones to {"Cerrar", "Mostrar .dmg", "Abrir"}
		activate
		set respuesta to display dialog mensaje buttons botones default button "Abrir" with title titulo with icon note
		if button returned of respuesta is "Mostrar .dmg" then do shell script "open -R " & quoted form of dmg
		if button returned of respuesta is "Abrir" then do shell script "open " & quoted form of rutaApp
	else if estado is "CANCELADO" then
		display dialog "Instalación cancelada. La versión que tenías instalada no se ha modificado." buttons {"Cerrar"} default button "Cerrar" with title titulo with icon note
	else
		set motivo to "Error desconocido."
		if (length of resultado) > 10 then set motivo to text 11 thru -1 of resultado
		set respuesta to display dialog "No se ha podido completar la instalación." & return & return & motivo & return & return & "La versión que tenías instalada no se ha modificado. El registro detallado está en:" & return & registro buttons {"Ver registro", "Cerrar"} default button "Cerrar" with title titulo with icon stop
		if button returned of respuesta is "Ver registro" then do shell script "open -R " & quoted form of registro
	end if
end run

on partir(texto, separador)
	set previos to AppleScript's text item delimiters
	set AppleScript's text item delimiters to separador
	set campos to text items of texto
	set AppleScript's text item delimiters to previos
	return campos
end partir
