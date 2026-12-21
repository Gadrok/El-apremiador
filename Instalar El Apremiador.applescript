-- Pulsa ▶ (Ejecutar) en el Editor de Scripts para abrir el asistente de instalación.
-- Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

on run
    set documento to missing value
    try
        tell application "Script Editor" to set documento to path of front document
    end try
    if documento is missing value or documento is "" then
        display alert "Abre este archivo desde la carpeta descomprimida y pulsa ▶."
        return
    end if
    set proyecto to do shell script "dirname " & quoted form of documento
    try
        set base to quoted form of proyecto
        do shell script "cd " & base & " && test -f instalar.sh && test -f resumidor/__init__.py"
        set fuente to proyecto & "/recursos/instalador.applescript"
        try
            do shell script "test -f " & quoted form of fuente
        on error
            set fuente to proyecto & "/Instalar El Apremiador.app/Contents/Resources/instalador.applescript"
        end try
        set carpeta to do shell script "mktemp -d -t apremiador"
        set asistente to quoted form of (carpeta & "/Instalar El Apremiador.app")
        do shell script "printf %s " & base & " > " & quoted form of (carpeta & "/proyecto.txt")
        do shell script "/usr/bin/osacompile -o " & asistente & " " & quoted form of fuente
        do shell script "cp " & quoted form of (proyecto & "/recursos/instalador.icns") & " " & asistente & "/Contents/Resources/applet.icns"
        do shell script "/usr/bin/codesign --force --sign - " & asistente & " && /usr/bin/open -n " & asistente
    on error motivo
        display alert "No se ha podido abrir el asistente" message "Comprueba que has descomprimido el ZIP completo." & return & motivo as warning
    end try
end run
