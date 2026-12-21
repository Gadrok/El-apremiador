"""Listas de apoyo para la detección de nombres y apellidos (procedentes del Anonimizador).

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

Todas las entradas se guardan normalizadas (minúsculas y sin tildes)."""

import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, conservando la longitud carácter a carácter."""
    salida = []
    for c in texto:
        base = unicodedata.normalize("NFD", c)[0] if c not in "ñÑ" else c
        bajo = base.lower()
        salida.append(bajo[0] if bajo else c)
    return "".join(salida)


_NOMBRES = """
aaron abel abigail abraham adela adelaida adolfo adoracion adrian adriana africa agustin agustina aida aitana aitor
alba albert alberto alejandra alejandro alexander alexandra alexis alfonso alfredo alicia alma almudena alonso alvaro
amador amalia amaya amelia amparo ana anabel anastasia andrea andres angel angela angeles angelica angustias anibal
anna antonia antonio aranzazu araceli arantxa ariadna ariel armando arturo asuncion aurelia aurelio aurora azucena
barbara bartolome basilio beatriz begoña belen benedicto benito benjamin bernabe bernardo blanca borja bruno
camila candela candelaria caridad carla carles carlos carmela carmen carolina casimiro catalina cayetana cayetano
cecilia celia cesar charo chloe cindy ciro clara claudia claudio clemente concepcion conchi conchita consolacion
consuelo cristian cristina cristobal cruz custodia dalia damian dana daniel daniela dario david debora diana diego
dolores domingo dominga dora dorotea edgar eduardo efren elena eli elias elisa elisabet elizabeth eloisa eloy elsa
elvira emilia emiliano emilio emma encarnacion encarna enrique enriqueta eric erica erika ernesto esperanza esteban
estefania estela ester esther eugenia eugenio eulalia eusebio eva evaristo ezequiel fabian fabiola fatima faustino
federico felipe felisa felix fermin fernanda fernando fidel filomena flor florencio florentina francesc francesca
francisca francisco gabriel gabriela gaspar gema gemma genaro gerardo german gertrudis gilberto gines gisela gloria
gonzalo gracia graciela gregorio guadalupe guillermo gustavo hector helena heriberto hilario hipolito horacio hugo
humberto ignacio ines inigo inmaculada inma irene iris isaac isabel isaias isidoro isidro ismael israel ivan izan
jacinto jacobo jaime javier jesus joan joaquin joaquina joel jonathan jordi jorge jose josefa josefina joseph josep
juan juana julia julian juliana julio justo laia lara laura lazaro leandro leire leo leocadia leon leonardo leonor
leticia lidia lilian liliana lola lorena lorenzo lourdes lucas lucia luciano lucrecia luis luisa luna macarena
magdalena manuel manuela marc marcelino marcelo marco marcos margarita maria mariana mariano marina mario marisa
marisol marta martin martina mateo matias matilde mauricio maximo mercedes miguel milagros mireia miriam modesto
moises monica montserrat montse nacho natalia natividad nazaret nerea nicolas nieves noa noelia norma nuria octavio
olga oliver olivia omar oriol oscar pablo paloma pascual patricia patricio paula paulino pedro pelayo pilar placido
pol prudencio purificacion quintin rafael rafaela raimundo ramiro ramon raquel raul rebeca regina reinaldo remedios
renata reyes ricardo roberto rocio rodolfo rodrigo rogelio rolando roman romualdo rosa rosalia rosario ruben rufino
ruth sabina salome salvador samuel sandra santiago sara sebastian sergio severino silvia simon sofia soledad sonia
susana tamara tania teodoro teresa tomas tomasa trinidad ulises urbano valentin valentina valeria vanesa vanessa
vicenta vicente victor victoria vidal vilma violeta virginia xavier ximena yaiza yolanda zacarias zoe
mohamed mohammed muhammad ahmed ahmad ali hassan hamza youssef yousef karim rachid said omar fatima fatma khadija
aicha amina malika nadia samira yasmina ion ioana elena mihai andrei vasile gheorghe nicolae alexandru maria
petra wei li yan jing hui ming xin anna olga irina svetlana natalia tatiana sergei dmitri
john james michael william david richard thomas mark paul peter george sarah emily jessica jennifer anne mary
""".split()

_APELLIDOS = """
abad acosta aguado aguilar aguilera alarcon alba alcaide alcala alcantara alonso alvarez amador amaya andres
aparicio aragon arias arroyo avila ayala baena ballesteros barba barrera barrientos barrios bautista becerra bejarano
bello benitez bermudez bernal blanco blazquez bravo bueno bustos caballero cabello cabrera calderon calvo camacho
campos cano cantero carmona carrasco carrillo casado casas castaño castillo castro cervantes cid cisneros conde
contreras cordero cortes cruz cuenca cuesta delgado diaz diez dominguez duran escobar escudero espinosa esteban
estevez exposito fajardo fernandez ferrer figueroa flores franco fuentes galan gallardo gallego galvez garcia
garrido gil gimenez giron godoy gomez gonzalez guerra guerrero gutierrez guzman heredia hernandez herrera herrero
hidalgo huertas ibañez iglesias jimenez jurado lara leon lopez lorenzo lozano lucas luque macias madrid manzano
marin marquez martin martinez mateo mateos medina mejias mendez mendoza merino mesa miranda molina montero montes
mora morales moreno muñoz navarro nieto nuñez ojeda olmedo ortega ortiz otero pacheco padilla palacios palomo
pardo paredes parra pascual pastor peña perea perez pineda pino plaza ponce porras prieto puerto quesada quintana
quintero ramirez ramos redondo reina rey reyes rincon rios rivas rivera robles rodriguez rojas roldan roman romero
rosa rosado rubio ruiz saez salas salazar salgado salinas sanchez sanz santana santiago santos sanz segura serrano
sierra silva soler soria soriano sosa soto suarez tapia toledo torres trujillo valencia valero vargas vazquez vega
vela velasco velazquez vera vicente vidal vila villa villalba villar zamora zapata
""".split()

NOMBRES_PILA = frozenset(normalizar(n) for n in _NOMBRES)
APELLIDOS = frozenset(normalizar(a) for a in _APELLIDOS)

# Partículas que pueden aparecer dentro de un nombre compuesto.
PARTICULAS = frozenset({"de", "del", "la", "las", "los", "y", "i", "da", "das", "do", "dos", "van", "von", "di", "e",
                        "der", "den", "du", "le", "ter", "ten", "mac", "o"})

# Palabras que, si encabezan una secuencia en mayúscula, indican que no es una
# persona sino una institución, lugar o norma (p. ej. "San Pedro", "Colegio Juan XXIII").
PREFIJOS_NO_PERSONA = frozenset(normalizar(p) for p in """
san santa santo santos virgen nuestra señora nuestro señor rey reina principe princesa infanta infante papa
colegio ceip ies instituto escuela universidad facultad hospital centro clinica parque jardin jardines plaza calle
avenida avda paseo barriada urbanizacion urb camino carretera ctra glorieta pasaje ronda travesia edificio residencial
fundacion asociacion club teatro auditorio museo biblioteca pabellon polideportivo estadio estacion aeropuerto
puerto premio catedra beca cofradia hermandad parroquia iglesia ermita capilla real ilustre excmo excma ilmo ilma
""".split())

# Palabras que nunca forman parte de un nombre de persona en documentos administrativos.
PALABRAS_NO_NOMBRE = frozenset(normalizar(p) for p in """
dice digo expone expongo solicita solicito suplica suplico alega alego manifiesta manifiesto derecho otrosi otrosí
ayuntamiento benalmadena malaga andalucia españa espana junta gobierno local pleno alcaldia alcalde alcaldesa
concejal concejala concejalia delegado delegada delegacion teniente secretario secretaria secretaría interventor
interventora intervencion tesorero tesorera tesoreria tecnico tecnica administracion general seccion servicio
servicios recursos humanos personal mesa negociacion comision tribunal juzgado sala audiencia fiscalia ministerio
consejeria diputacion provincial provincia estado comunidad autonoma union europea ley leyes real decreto
legislativo orden resolucion acuerdo decreto boletin oficial bop boe boja doue constitucion articulo articulos
capitulo titulo disposicion adicional transitoria derogatoria final anexo apartado reglamento estatuto basico
empleado empleada publico publica municipal municipio registro expediente procedimiento recurso reposicion alzada
contencioso administrativo administrativa sentencia auto informe juridico propuesta asunto referencia fecha firma
firmado fdo atentamente saludo saludos cordialmente lunes martes miercoles jueves viernes sabado domingo enero
febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre sede electronica csv
codigo seguro verificacion pagina hoja documento total importe euros iva irpf nif cif dni nie nss iban tel telefono
fax email correo direccion domicilio calle numero piso puerta portal bloque escalera planta codigo postal cp
departamento area unidad jefe jefa jefatura negociado oficina atencion ciudadania policia bomberos proteccion civil
deportes cultura urbanismo hacienda economia contratacion compras patrimonio medio ambiente turismo educacion
juventud igualdad bienestar social sanidad salud vivienda obras infraestructuras mantenimiento limpieza
seguridad social mutua inss sepe agencia tributaria aeat tgss muface sindicato ccoo ugt csif sppme cgt
plaza plazas convocatoria bases proceso selectivo oposicion concurso libre turno promocion interna bolsa trabajo
lista admitidos excluidos provisional definitiva aspirantes calificacion puntuacion ejercicio prueba fase
funcionario funcionaria laboral interino interina eventual carrera grupo subgrupo nivel complemento especifico destino
rpt puesto puestos plantilla presupuesto partida anualidad ejercicio
sr sra srta d dña don doña señor señora excmo excma ilmo ilma
el lo los las que por para con en al a su sus un una unos unas este esta estos estas ese esa dicho dicha quien
cuyo cuya visto vista dado dada segun conforme asimismo mediante sobre tras desde hasta entre ante bajo contra
durante se le les mi tu nos usted ustedes don excelentisimo ilustrisimo considerando resultando fundamentos
antecedentes consideraciones conclusiones hechos nombre nombres apellido apellidos dni telefono movil correo firma primero segundo tercero cuarto quinto sexto unico
the and of for in on
""".split())

# Topónimos que contienen nombres de pila y no deben confundirse con personas.
TOPONIMOS = tuple(normalizar(t) for t in (
    "Rincón de la Victoria", "Villanueva del Rosario", "Arroyo de la Miel", "Alhaurín de la Torre",
    "San Pedro Alcántara", "San Pedro de Alcántara", "Torre del Mar", "Puerto de la Torre",
    "Benalmádena Costa", "Benalmádena Pueblo", "Santa Fe", "Ciudad Real", "Ciudad Rodrigo",
    "Santiago de Compostela", "San Sebastián", "Santa Cruz", "Isla Cristina", "Los Remedios",
    "Mar Menor", "Costa del Sol", "Sierra Nevada", "Puerto Banús", "Nueva Andalucía",
))
