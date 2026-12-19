# Cambios de Corredor Austral

Una entrada por bloque de mejoras. Lo más nuevo arriba.


## App del celular: botones Volver e Inicio
- La app instalada ("Agregar a inicio") no tiene barra del navegador, así que costaba moverse. Ahora, **solo cuando se abre como
  app instalada**, aparecen abajo a la izquierda dos botones grandes: **Volver** (un paso atrás) e **Inicio** (a la portada).
  En la portada aparece **Actualizar** (recarga con datos nuevos). En el navegador común no se ve nada.
- Lo mismo en la pantalla En vivo (los botones quedan por encima de su barra inferior).
- No hay botón "Salir": una web instalada no puede cerrarse sola; se sale con el gesto o botón de Inicio del celular.

## La web se actualiza sola en el celular (se acabó "Datos atrasados de hace 4 h")
- **Qué pasaba**: los datos sí se recolectaban y publicaban, pero la página abierta en el celular (pestaña o app instalada) se
  congela en segundo plano y su refresco automático (cada 15 min) no corre. Al volver, mostraba la lectura de hace horas y el
  cartel "Datos atrasados" aparecía aunque la web publicada estuviera al día.
- **Arreglo**: al volver a la pantalla (o recuperar la conexión), si la página lleva más de 5 minutos cargada, **se recarga sola**
  con datos nuevos. Lo mismo en la pantalla En vivo. En segundo plano o sin conexión no recarga.
- El service worker ahora pide siempre la versión nueva a la red (saltando la copia que GitHub Pages deja guardada 10 min) y
  cambió de versión de caché (`corredor-v2`) para limpiar las copias viejas del celular.
- Los datos, el modelo y los avisos no se tocaron.

## En vivo de Primera Angostura: viento y mar medidos, en vez de una pantalla vacía
- Antes se entraba a En vivo en Primera Angostura y no había nada que ver (sin ferris, porque no hay AIS ni horario fijo y
  se dejó de simular). Ahora hay un panel con **datos reales y gratuitos** que el recolector ya guarda: viento de Punta Delgada
  (velocidad, ráfaga y una flecha con hacia dónde sopla), altura y período de las olas, el gráfico de ráfagas de las últimas 24 h
  con la línea de 79 km/h, la franja del estado oficial de TABSA de las últimas 24 h (verde normal, rojo suspendido) y un
  enlace al pronóstico completo. El mapa sigue con el oleaje animado según el viento.
- **No se inventa nada**: no hay ferris ni posiciones, y la nota lo explica. No cuesta nada (lee los CSV públicos del repo).
- Punta Arenas–Porvenir y Río Verde quedan como estaban. El modelo y los datos no se tocaron.

## Leyenda de los gráficos más clara
- Se acabó "Medido" y "probable" sin contexto. Ahora la leyenda dice, en tres renglones: cada barra es la ráfaga de una hora;
  **llena = ya pasó (medida)**, **solo contorno = por venir (pronóstico)**; el color es el riesgo de que TABSA suspenda el cruce:
  verde bajo (menos de 20 %), amarillo puede suspenderse (20 a 50 %), rojo suspensión probable (más de 50 %). Los cortes salen de
  `config.RISK_LEVELS`, así que no se desfasan.
- El pronóstico dejó de ser "otro verde": ahora es la misma barra con el color del riesgo, pero solo contorno. Ya no hay dos verdes
  casi iguales. Solo cambió la presentación: el modelo y los datos no se tocaron.

## Semáforo para tu web: se acabó el 404 y ahora se explica solo
- **Arreglo del error 404**: en la página `/semaforo/` la vista previa y el código para copiar se armaban con la dirección de esa
  página (`…/semaforo/embed/…`), que no existe. Ahora se arman desde la portada (`…/embed/…`). **El código que se copiaba también
  salía con la dirección rota**, así que quien lo pegaba en su web veía el error. Pasaba porque en GitHub falta definir la variable
  `CORREDOR_SITE_URL`; con ella definida se usa esa dirección, y sin ella, ahora, también funciona.
- **Explicación breve arriba de todo**: "¿Qué es?" en dos líneas (un cartel que muestra si el cruce está normal, puede suspenderse o
  suspendido, para pegar en tu hotel, agencia o negocio) y 3 pasos: elegí, copiá, pegá.
- Si la página se abre como archivo (sin estar publicada), avisa que el código solo sirve desde la web publicada.
- Solo presentación: no cambia datos ni modelo. Pruebas nuevas (una ejecuta el script con un navegador de mentira parado en
  `…/semaforo/` y comprueba la dirección; con el script viejo falla).


## Orden visual en pantalla grande: cuadros parejos y sin huecos
- **Una sola grilla de botones**: los 4 botones (¿A qué hora salgo?, Antes de cruzar, Próximos zarpes, Semáforo para tu web),
  los avisos de Telegram y "Ver ferris en vivo" tienen el mismo tamaño y forma. En escritorio son 3 columnas, las mismas del panel
  "Hoy" y de las tarjetas de cruce, así todo queda alineado; en tablet, 2; en celular, 2 (Telegram y En vivo a lo ancho). Si falta un
  cuadro (por ejemplo, sin canal de Telegram), el último ocupa el hueco. Las tres barras anchas apiladas de antes ya no están.
- **"Próximos zarpes" y "Más información" miden lo mismo**: ya no queda un vacío debajo de "Más información", y sus enlaces tienen
  ícono y el mismo estilo de los botones (antes quedaban 3 arriba y 2 sueltos abajo).
- **Cada dato una sola vez**: si los tres cruces dan el mismo consejo ("Sin riesgo relevante de suspensión…"), se dice una vez bajo el
  título "Hoy" y no tres veces iguales. Si dicen cosas distintas, cada uno muestra la suya.
- **Páginas internas más limpias**: encabezado compacto (sin repetir la fila de ciudades), las herramientas de la página de un cruce
  van en su misma columna (antes caían sueltas en una grilla de dos columnas), el gráfico no se agranda de más y las casillas de la
  lista de viaje tienen la misma altura por fila.
- Solo presentación: no cambia datos ni modelo. Pruebas nuevas (`tests/test_orden_visual.py`).


## Gráfico de suspensiones reales y temporizador del próximo zarpe
- **Historial: gráfico "Suspensiones por día"** con lo que TABSA registró de verdad (hasta los últimos 90 días), apilado por
  cruce. Cuenta igual que el modelo: un temporal = 1 aunque dure horas, y cada zarpe cancelado = 1 (los totales coinciden con
  `model.events_for`; hay una prueba que lo exige). Cada barra tiene su detalle al pasar el mouse o el dedo, y debajo hay un
  resumen en texto. Dato nuevo en `Snapshot`: `susp_dias` y `tabsa_first` (solo lectura, no toca los CSV).
- **Próximos zarpes: temporizador** con cuenta regresiva hasta el próximo zarpe Punta Arenas ↔ Porvenir, según el horario que
  publica TABSA, con el ferri en su puerto y una línea hasta el destino. Al llegar a cero dice "¡Zarpó!".
  **Si TABSA lo da por suspendido o cancelado no hay cuenta regresiva ni ferri en camino** (regla del proyecto): muestra el estado.
  Aparece en la portada y en la página de Punta Arenas–Porvenir. Primera Angostura y Río Verde no tienen temporizador:
  TABSA no publica sus zarpes en esa lista.
- Solo presentación y lectura de datos: no cambia el modelo ni los CSV. Pruebas nuevas.


## Cada herramienta en su página (la portada deja de ser "una sola página larga")
- **La portada queda corta**: "Hoy", los tres cruces y los **Próximos zarpes** (ahora siempre a la vista, sin plegar).
  Debajo del panel "Hoy" hay **cuatro botones**: ¿A qué hora salgo?, Antes de cruzar, Próximos zarpes y Semáforo para tu web.
- Páginas nuevas, cada una con su título, descripción, enlace canónico y migas para Google: `/a-que-hora-salgo/`,
  `/antes-de-cruzar/`, `/historial/`, `/como-nos-fue/`, `/metodo/`, `/camion/`, `/semaforo/` y `/plan-flota/`.
  En ellas la sección ya no se pliega: el contenido está siempre a la vista.
- La barra de arriba ahora **lleva a cada página** (marca la actual) en vez de saltar dentro de una sola. Abajo de la portada,
  "Más información" enlaza a Historial, Cómo nos fue, Método, Camión y Plan Flota.
- Solo se crean las páginas que tienen algo que mostrar: sin pronóstico no hay planificador ni camión; sin predicciones
  guardadas no hay "Cómo nos fue". El `sitemap.xml` lista solo las que existen.
- Las preguntas frecuentes para Google (FAQPage) ahora van solo en la página donde se ven ("Antes de cruzar").
- Las páginas de cada cruce siguen igual. Solo presentación: no cambia datos ni modelo. Pruebas nuevas
  (`tests/test_paginas_herramientas.py`, incluida una que revisa que ningún enlace interno quede roto).
- **Arreglo de compatibilidad con Python 3.10** (las pruebas automáticas de GitHub estaban en rojo en esa versión desde el 15/12):
  una línea de los datos estructurados para Google usaba una barra invertida dentro de una f-string, que solo acepta Python 3.12 en
  adelante. Se movió a una función (`_jsonld`). El sitio publicado no fallaba (GitHub Pages usa 3.12); fallaba la prueba de 3.10.
  Prueba nueva (`tests/test_compat_python310.py`) que avisa si vuelve a pasar.


## En vivo: Primera Angostura deja de inventar posiciones
- La simulación mostraba los ferris navegando cuando estaban en rampa y al revés (dos capturas del 28/11
  lo mostraron). Sin AIS ni horario fijo no hay forma honesta de ubicarlos, así que **Primera Angostura ya no
  muestra ferris en el mapa ni tiempos de llegada**: solo el estado oficial de TABSA, el viento y la ruta, con
  una nota que explica por qué. Se quitó el cartel "EN VIVO" y el botón "Demo x20" de ese cruce.
- Punta Arenas–Porvenir y Río Verde no cambian (siguen los horarios reales de TABSA). No se usó ningún dato
  de terceros. `fuente-simulada.js` queda en el repo por si se consigue una fuente real.


## Semáforo incrustable para otras webs
- Cuatro semáforos chicos para pegar con un `<iframe>`: `/embed/primera-angostura/`, `/embed/punta-arenas-porvenir/`, `/embed/rio-verde/` y `/embed/todos/`. Muestran el mismo estado, color y consejo que la portada (una sola función decide: `_estado_cruce`), la hora del dato y un enlace a Corredor Austral. Con `?tema=claro` salen en fondo blanco.
- **Nunca muestran un dato viejo como si fuera actual**: si pasan más de 90 min desde el último dato (la recolección se cortó) se atenúan y avisan "Datos desactualizados: confirmá el estado en TABSA". Un cruce suspendido nunca dice "Normal".
- Sección nueva en la portada, "Poné el semáforo en tu web": se elige cruce y tema, se ve cómo queda y se copia el código con un botón. Gratis y sin registro; se pide dejar el enlace.
- Los semáforos no se indexan en Google (`noindex`) ni están en el sitemap, para no competir con las páginas reales; el enlace de vuelta sí cuenta como enlace hacia nosotros.
- Solo presentación: no cambia datos ni modelo. Pruebas nuevas.


## Web pulida: menos repetición y secciones sin huecos
- **Una sola leyenda** para los tres gráficos de la portada (antes se repetía en cada tarjeta). La página de un cruce conserva la suya.
- Se sacó la línea verde "✓ Próximas 48 h: sin riesgo relevante…" de cada tarjeta: ya lo dice el panel "Hoy" de arriba. Cuando hay riesgo, la lista de horarios sigue apareciendo.
- **Orden de las secciones**: primero las abiertas (¿A qué hora salgo?, Próximos zarpes) y después las plegadas (Camión, Antes de cruzar, Historial, Cómo nos fue, Método, Plan Flota). Se acabaron los huecos en pantalla grande. El menú de arriba sigue el mismo orden.
- Solo presentación: no cambia datos ni modelo. Pruebas nuevas.


## Una página por cruce (para que Google nos encuentre por cada búsqueda)
- Tres páginas nuevas: `/primera-angostura/`, `/punta-arenas-porvenir/` y `/rio-verde/`. Cada una tiene su **título** ("Estado de la barcaza Primera Angostura hoy", "Estado del ferry Punta Arenas–Porvenir hoy y próximos zarpes"…), su **descripción diaria** (cómo está hoy ese cruce y qué conviene hacer), migas de pan y datos estructurados.
- Cada página lleva solo lo suyo: el estado "Hoy", el medidor y el gráfico del cruce, el planificador y el camión (Primera Angostura), los próximos zarpes (Punta Arenas ↔ Porvenir), la guía "Antes de cruzar" y "Cómo calculamos", más enlaces a los otros cruces y a la portada.
- En la portada, cada tarjeta tiene "Ver el cruce completo →". El `sitemap.xml` incluye las tres páginas (con `CORREDOR_SITE_URL` cargada).
- La portada no cambia. Solo presentación: no cambia datos ni modelo.


## Web más limpia: cada dato una sola vez
- **Panel "Hoy" único**: el panel de los tres cruces y la tarjeta "Hoy" se unieron. Cada cruce muestra el color, la palabra (Normal / Puede suspenderse / Suspendido) y **una línea con qué hacer** ("Hay riesgo medio hasta las 22:00: si podés esperar, cruzá después"). El porcentaje queda solo en el medidor de cada tarjeta.
- Encabezado sin el viento de Primera Angostura (está en su tarjeta). Se sacó el "Medido hace… (los mismos valores del encabezado)" de cada tarjeta y la frase "Se espera cruce normal" cuando todo está bien. Se sacó el segundo "confirmá con TABSA" (queda el cartel de arriba, el recuadro del % y el pie).
- Solo presentación: no cambia datos ni modelo. Pruebas actualizadas.


## Guía "Antes de cruzar"
- Sección nueva (con atajo en la barra): **lista de viaje para tildar** (documentos, vehículo y seguro, menores, mascotas, alimentos, tanque y abrigo, mirar el estado, avisos de Telegram). Lo tildado queda guardado en el celular (no se envía a ningún lado).
- **8 preguntas frecuentes** (documentos, vehículo, menores, mascotas, comida, horarios, cuándo llegar, qué hacer si suspenden, cómo saber si cruza) y enlaces a fuentes oficiales (TABSA, SAG, Migraciones, ChileAtiende). Las respuestas son generales y mandan a confirmar con las autoridades.
- Dos respuestas usan datos propios: el horario de servicio de cada cruce (`config.SERVICE_HOURS`) y cuánto duraron las suspensiones que registramos.
- Las mismas preguntas van como datos estructurados (FAQPage) para Google. Texto en `corredor/guia.py`; **revisar el contenido con el equipo antes de publicar** (reglas de frontera y sanidad cambian).
- Solo presentación: no cambia datos ni modelo.


## Resumen "Hoy" (qué hacer y cuándo cruzar) + datos para Google
- **Tarjeta "Hoy, martes 15 de diciembre"** arriba de todo: una frase por cruce con cómo está y **cuándo conviene cruzar** ("Conviene cruzar antes de las 17:00: después hay riesgo alto hasta las 22:00"; "Hay riesgo medio hasta las 22:00: si podés esperar, cruzá después"; "Sin riesgo relevante en las próximas 24 h"). Con un cruce suspendido dice cuándo aflojaría el viento según el pronóstico, aclarando que reabre cuando TABSA lo informe. Sale de los mismos cálculos que el resto (`corredor/resumen_hoy.py`); nuevo atajo "Hoy" en la barra.
- **Google**: título "Estado de la barcaza hoy: Primera Angostura, Río Verde y Porvenir"; descripción que cambia a diario con la frase del día (ej. "Hoy, martes 15 de diciembre: Primera Angostura normal; …"); datos estructurados (schema.org), vista previa al compartir (Open Graph / Twitter), `robots.txt` y `sitemap.xml`. El `canonical` y el sitemap solo se generan si está cargada la variable `CORREDOR_SITE_URL` (en pages.yml ya se usa).
- Solo presentación: no cambia datos ni modelo.


## Punta Arenas ↔ Porvenir: color, frase y porcentaje hablan del mismo zarpe
- Antes el porcentaje era el del **próximo zarpe** (ej. 31 %) pero el color y la frase ("Probable suspensión") salían del viento **de este momento** (ej. 51 %): se contradecían.
- Ahora los tres salen de la misma probabilidad (la del próximo zarpe). Vale para la web, Telegram y WhatsApp (`conditions.verdict`).
- Si el viento de ahora da más riesgo que el zarpe, aparece una línea chica: "Ahora el viento es más fuerte: ráfagas de 71 km/h (probabilidad en este momento 51 %)."
- Los otros dos cruces no cambian. Solo presentación: no cambia el modelo ni los datos.


## Web: el panel de arriba ya no dice "Normal" en rojo
- Antes, si TABSA informaba el cruce normal pero nuestro cálculo veía riesgo alto, el recuadro mostraba "Normal" pintado de rojo (dos mensajes distintos en uno).
- Ahora "Normal" aparece solo cuando el riesgo es bajo. Con riesgo medio dice "Puede suspenderse" y con riesgo alto "Probable suspensión", y debajo aclara "TABSA: normal · …".
- Solo presentación: no cambia ningún dato ni el modelo.


## Web más ordenada y con los colores de la bandera (azul y naranja fluor)
- **Menos para leer de un golpe**: barra fija arriba con atajos (Cruces, Salir, Camión, Zarpes, Historial, Cómo nos fue, Método). Al tocar un atajo baja a la sección y la abre. El atajo de la sección en pantalla se marca en naranja.
- **Secciones plegables** (botón + / –): abiertas "¿A qué hora salgo?" y "Próximos zarpes"; cerradas Camión, Historial, Cómo nos fue, Método y Plan Flota. Todo el contenido sigue ahí, solo que a un toque.
- **Colores**: se fue el violeta; ahora azul eléctrico y naranja fluor (los de la bandera de Tierra del Fuego), con brillo neón en reloj, títulos, botones y la barra de atajos. Verde / amarillo / rojo se mantienen solo para el estado de los cruces.
- Solo presentación (`corredor/web.py`): no cambia ningún dato ni el modelo. Prueba nueva: `tests/test_web_estetica.py`.


## La web se puede instalar como app en el celular
- Android/Chrome: aparece el botón "Instalar la app" abajo de todo. iPhone: se muestra la indicación "Compartir → Agregar a inicio". Queda un ícono propio y se abre sin la barra del navegador.
- **Sin señal** (algo común en la ruta), la app muestra la última copia que se cargó y avisa arriba: "Sin conexión… puede estar vieja". Con señal, siempre intenta primero los datos nuevos.
- Nuevo `corredor/pwa.py` (manifiesto, ícono PNG generado sin librerías y service worker). Se escriben solos al armar la web; no hace falta tocar `pages.yml`. La pantalla En vivo no se guarda: siempre va por la red.
- Solo presentación: no cambia ningún dato ni el modelo.

## Web en computadora: diseño de pantalla completa, estilo neón
- En pantallas de más de 1024 px la web usa todo el ancho (hasta 1400 px, y 1560 px en pantallas grandes) en vez de una columna angosta.
- Fondo oscuro con brillos violeta y turquesa, tarjetas con borde luminoso del color del estado (verde, amarillo o rojo), medidores y números mucho más grandes, encabezado con reloj y clima grandes.
- Los tres cruces tienen la misma altura y estructura; las secciones de abajo (planificador, camión, zarpes, historial, "Cómo nos fue") van en dos columnas.
- El celular no cambia. Solo CSS: no cambia ningún dato ni el modelo.

## Web: planificador más corto cuando todo está tranquilo
- Si en las próximas horas el riesgo es bajo (menos de 20 %), el planificador "¿A qué hora salgo?" muestra una frase ("Todo tranquilo… no pasa de X %") y la grilla hora por hora queda plegada en "Ver todas las horas".
- Si hay riesgo medio o alto, sigue como antes: mejor salida y grilla abierta.
- Es solo presentación: los porcentajes son los mismos.

## Web: los tres cruces de un vistazo y mejor en pantalla grande
- Arriba de todo hay un panel con los tres cruces: color, estado (Normal / Suspendido) y probabilidad de suspensión, con el próximo zarpe en Punta Arenas ↔ Porvenir. Al tocar uno baja a su tarjeta. Antes había que bajar por toda la primera tarjeta para ver los otros dos.
- En computadora (más de 1040 px) los tres cruces van lado a lado en vez de una columna angosta con el resto de la pantalla vacía. En el celular no cambia el orden ni el tamaño.
- Los números salen de los mismos cálculos que el resto de la web. No cambia el modelo ni los datos.

## Ola estimada en sombra (Punta Arenas ↔ Porvenir)
- Open-Meteo no mide olas en el interior del Estrecho (devuelve vacío en Punta Arenas y Porvenir), así que se **estima** con el viento medio y los km de mar abierto que recorre según de dónde sopla. Esos km salen de la costa de OpenStreetMap con el nuevo `scripts/calcular_fetch.py` (de 13 km con viento del este a 77 km del sudsudeste).
- Entra al informe de `python -m corredor.sombra` (y de `corredor.evaluacion`): se compara el modelo con y sin la ola, con las mismas protecciones de siempre. **Solo informa**: no se muestra, no cambia ninguna predicción, no escribe datos.
- Primera mirada (no es una conclusión): con el cruce suspendido la ola estimada promedia 0,80 m contra 0,48 m en normal, pero separa algo peor que la ráfaga sola (AUC 0,934 contra 0,953). Todavía no hay suficientes datos nuevos para decidir.

## Mensaje de Telegram más ordenado
- El resumen ahora muestra un bloque por cruce, con viñetas (estado de TABSA, qué se espera, ráfagas y probabilidad de suspensión), una línea en blanco y después "Próximas 24 h". Antes iba todo junto en dos líneas separadas con puntos medios.
- Punta Arenas ↔ Porvenir pone la próxima salida como primera viñeta. Los textos y los números no cambian; solo el orden. Vale para el resumen de las 7:00, los avisos de cambio y `python -m corredor resumen`. WhatsApp y la tarjeta no se tocan.

## Informe mensual para empresas
- Nuevo comando `python -m corredor informe --mes 2026-11` (con `--csv` agrega una planilla): para cada cruce, cuántas suspensiones hubo, desde qué hora hasta cuál, cuánto duraron, qué ráfaga se midió, qué % del tiempo estuvo normal, y los zarpes de Punta Arenas ↔ Porvenir que no salieron (marcando los que se anotaron como "otra causa"). Sale como página lista para imprimir o guardar como PDF.
- Dice cuántas lecturas hay de las esperadas y en qué tramos **no hay datos**, y aclara que es un registro de lo que TABSA publicó (±30 minutos), no un documento oficial.
- La web prometía un "informe mensual de demoras y horas perdidas": no podemos medir demoras de camiones, así que ahora dice lo que sí entrega.
- Solo lee los datos; no cambia el modelo, los avisos ni los datos guardados.

## Menos avisos de riesgo por viento
- Telegram avisa el riesgo por viento **solo cuando sube** respecto de las últimas 6 horas. Ya no manda las bajadas (salen en el resumen de las 7:00) ni repite la misma subida cuando el viento va y viene.
- Con los 24 días guardados: los avisos de viento bajan de 60 a 23. Sumando los cambios de TABSA, el total pasa de unos 3 mensajes por día (máximo 13) a 1,7 (máximo 10, el temporal del 24/11). Las suspensiones y cancelaciones que antes tenían una subida avisada en las 24 h previas la siguen teniendo.
- **Los cambios oficiales de TABSA se avisan siempre**, incluidas las reanudaciones. No cambia el modelo, la web ni los datos.

## Mandar el resumen a mano
- La acción `probar-telegram` ahora deja elegir: **prueba** (como antes) o **resumen**, que manda al canal el estado del momento y la tarjeta. Lo ven los suscriptores. No cambia los avisos automáticos.

## Resumen diario por Telegram
- Con la primera lectura desde las **7:00** (hora local; llega cerca de las 7:05) el canal recibe "☀️ Buenos días" con el estado de los tres cruces y la tarjeta, **aunque no haya cambios**.
- Si en esa misma lectura hubo un cambio, va todo en un solo mensaje. Si TABSA no se pudo leer hasta pasado el mediodía, ese día no se manda.
- No cambia los avisos por cambios, el modelo, los datos ni `collect.yml`.

## Mensaje de prueba de Telegram
- Nueva acción manual **`probar-telegram`** (GitHub → Actions → Run workflow) y comando `python -m corredor prueba-telegram`: manda "🧪 Mensaje de prueba" al canal, **a la vista de los suscriptores**.
- La corrida queda **en rojo** y explica qué revisar si faltan los Secrets, el token no sirve, el bot no puede publicar, o los avisos van a un lado distinto del canal del botón de la web.
- No cambia los avisos reales, el modelo ni los datos; no hace commits.

## Invitación a los avisos por Telegram
- Con la variable `CORREDOR_TELEGRAM_URL` cargada, la web muestra **arriba de todo** "Recibí los avisos en Telegram" (además del botón del final). Acepta `@canal`, `t.me/canal` o el enlace completo; si es otra cosa, no se muestra. Sin la variable, la web queda igual que antes.
- El canal tiene que ser el mismo del Secret `TELEGRAM_CHAT_ID`; si no, quien se suscribe no recibe nada.

## Textos que confundían o prometían de más en la web
- **Historial:** decía "martes 19:05" para una suspensión de hace dos semanas (se leía como de hoy). Ahora: "martes 24/11" (y "ayer" para el día anterior).
- **"Cómo calculamos":** Porvenir decía "hacen falta 8 zarpes cancelados; hay 11". Ahora, si ya hay suficientes, dice que el modelo aprendido todavía no demostró con datos nuevos que predice mejor.
- **Camión:** ya no dice "99 %": arriba de 95 muestra "Más de 95 % de cruzar sin esperar **por viento**". Con 2 temporales en Primera Angostura no tenemos esa precisión.
- Se sacó "si el cruce opera, es seguro" (no lo podemos garantizar) y el "aviso inmediato" del Plan Flota (se revisa cada 30 minutos).
- Al imprimir o guardar como PDF se conservan los colores (antes los títulos salían casi invisibles).
- No cambia el modelo, las probabilidades calculadas ni los datos.

## Una sola leyenda para la probabilidad: "prob. de suspensión"
- Porvenir decía "% próximo zarpe" (web y tarjeta) o "… del próximo zarpe" (Telegram y WhatsApp) y los otros cruces "prob. de suspensión". Ahora **los tres cruces dicen lo mismo, en la web, la tarjeta JPG, Telegram y WhatsApp**. Lo que sigue igual: el número de Porvenir es el del próximo zarpe, y la tarjeta ya lo aclara arriba ("TABSA · próx. zarpe 09:00"). La descripción para lectores de pantalla conserva "del próximo zarpe". No toca el modelo ni los datos.

## Prueba en celular y con 3G lenta
- Se midió la web con Chrome en modo celular (360 px, pantalla 3x) y con red 3G lenta (400 kbps, 400 ms de demora). La página es un solo archivo de ~95 KB (unos 20 KB comprimida en GitHub Pages), sin fuentes ni imágenes externas: **con 3G lenta se ve en 0,9 s y termina de cargar en 2,4 s**. No hay barra de desplazamiento lateral.
- Arreglos: (1) las tablas de "Cómo nos fue" (sobre todo "Día por día") se cortaban a la derecha en el celular: ahora se deslizan de costado dentro de su cuadro; (2) la leyenda chica del reloj ("prob. de suspensión") medía 8,3 px y ahora 9,6 px.
- Pendiente (no se tocó): hay textos de 10–11 px (etiquetas de ejes, leyendas, el mapa de calor) y 3 botones o enlaces menores de 32 px de alto; se pueden agrandar si hace falta.

## Telegram, WhatsApp y la tarjeta dicen el mismo % que la web
- Para Punta Arenas ↔ Porvenir, el texto de Telegram/WhatsApp, el mensaje estructurado de WhatsApp y la tarjeta JPG seguían mostrando el % **del momento**, mientras la web ya mostraba el del **próximo zarpe**. Ahora los cuatro usan una sola función (`conditions.prob_mostrada`) y dicen "del próximo zarpe". Los otros cruces no cambian. No toca el modelo ni los datos.

## Reloj de Punta Arenas–Porvenir = próximo zarpe, y versión 0.5.0
- En la tarjeta de Punta Arenas ↔ Porvenir, el estado de TABSA habla del **próximo zarpe** pero el reloj grande mostraba el % **del momento**: dos datos distintos en la misma tarjeta. Ahora el reloj muestra el % del próximo zarpe (el mismo de la tabla "Próximos zarpes") y dice "prob. próximo zarpe". Si no hay zarpes o no hay pronóstico para ese zarpe, vuelve al % del momento. Los otros cruces no cambian. No toca el modelo ni los datos guardados.
- Versión **0.5.0** (aparece en el pie de la web, en la tarjeta y en el User-Agent).

## El barquito de la portada respeta a TABSA
- El acceso a "En vivo" de la página principal mostraba una barcaza cruzando siempre, con un punto rojo titilante y el texto "EN VIVO". Si TABSA tenía algún cruce suspendido o cancelado, eso contradecía la regla de no mostrar ferris cruzando. Ahora, con algún cruce parado, el barco **queda quieto**, el punto deja de titilar y el cartel dice "DEMO · hay un cruce suspendido". Con todo normal o sin datos, queda igual que antes. Solo cambia la portada; no toca datos ni el modelo.

## Token de cron-job.org renovado
- El token nuevo vence el **05/01/2027** (antes 17/12/2026). Se actualizó `TOKEN_CRON_VENCE` y los textos de CLAUDE.md. El comando `salud` avisa con la fecha nueva. Renovarlo antes de esa fecha.

## Zarpes cancelados por una causa que no es el clima
- TABSA no dice por qué cancela. Si el equipo se entera de que fue otra causa (avería, tripulación...), lo anota
  con `python -m corredor causa-zarpe AAAA-MM-DD HH:MM "Origen" --nota "qué se supo y de dónde"` (con
  `--revertir` se deshace; gana la última nota). Se guarda en la tabla manual de eventos: **no hay formato nuevo**.
- Un zarpe marcado **se saca** del entrenamiento (muestras y conteo de suspensiones), de la evaluación y de
  "Cómo nos fue" y de la prueba en sombra: no cuenta como normal ni como suspensión, porque no enseña nada sobre
  el viento. TABSA lo sigue mostrando cancelado en la web, en los avisos y en el aviso del zarpe anterior.
- `python -m corredor.evaluacion` ahora lista los cancelados con MENOS viento que otro zarpe que salió normal el
  mismo día, con el comando para marcarlos. Solo avisa; no corrige nada solo. Hoy: ninguno.
- No se anotó ningún zarpe (no hay datos manuales): no cambia ninguna predicción. Pruebas nuevas (251 en total).

## En sombra: ¿máximo o promedio de las ráfagas de las dos orillas? (Punta Arenas–Porvenir)
- Hoy la ráfaga del cruce es el **máximo** de Punta Arenas y Porvenir. Cuando una sola orilla marca mucho
  viento y la otra no (03/12: 88–95 km/h en Punta Arenas y 31–34 en Porvenir; 05/12), el máximo dio 3 falsas
  alarmas rojas. `python -m corredor.sombra` ahora compara, con la MISMA regla base, el máximo contra el
  promedio, en todos los zarpes y en cada mitad del tiempo por separado.
- Al 06/12 (46 zarpes, 10 no normales): promedio AUC 0,975 y Brier 0,099 contra máximo 0,915 y 0,122; gana en
  las dos mitades. Contra: con el promedio la regla de 70 km/h marca rojo menos veces (3 de 10 cancelados en
  rojo, 0 falsas alarmas; con el máximo 7 de 10 y 3 falsas alarmas). Son 5 días de temporal: **no es una
  conclusión** y por eso no se cambia el modelo real ni lo que se muestra.
- Solo informa; no cambia ninguna predicción. Pruebas nuevas (241 en total).

## El aviso del zarpe anterior caído también va por Telegram
- El mensaje de Telegram (y `python -m corredor resumen`) agrega, bajo Punta Arenas–Porvenir, el mismo aviso
  de la web. Como una cancelación ya dispara un mensaje, llega junto a ese cambio de estado; no se mandan
  mensajes extra. Mismas condiciones que en la web; no cambia ninguna probabilidad.
- No cambian el texto de WhatsApp ni la tarjeta JPG. Pruebas nuevas (237 en total).

## Aviso en la web: "se cayó el zarpe anterior, confirmá el siguiente"
- En la tarjeta de Punta Arenas–Porvenir: si TABSA informa suspendido o cancelado un zarpe y el siguiente
  del mismo día todavía figura normal, aparece un aviso con las dos horas y el enlace a TABSA.
- Es un hecho publicado por TABSA más "confirmá antes de viajar": **no cambia ninguna probabilidad** ni
  afirma que el siguiente se vaya a cancelar. No aparece con datos de TABSA viejos (más de 2 h), ni para
  zarpes que ya salieron, ni de un día para otro. No cambia Telegram, WhatsApp ni la tarjeta JPG.
- Pruebas nuevas (233 en total).

## En sombra: "el zarpe anterior ya se canceló" (Punta Arenas–Porvenir)
- `python -m corredor.sombra` (y el final de la evaluación) prueba un dato nuevo: si el zarpe anterior del
  mismo día ya figuraba cancelado. **Solo usa lo que se sabía en cada momento**, nunca información posterior.
- **Solo informa**: no se muestra, no avisa y no cambia ninguna predicción ni el modelo real.
- Conteo al 02/12: tras un anterior cancelado, 5 de 5 se cancelaron (2 a 4,6 h de aviso); tras uno normal, 1 de 23.
  Con ráfagas de 60–70 km/h: 2 de 2 contra 0 de 4. Son solo 3 temporales: **no es una conclusión**.
- El veredicto con modelo todavía no sale: falta otro temporal en los datos recientes. Pruebas nuevas (227 en total).

## El entrenamiento ya no pierde lecturas cuando falla el clima
- Cuando Open-Meteo no respondía en una corrida, la lectura de TABSA de ese momento **se descartaba del
  entrenamiento** (incluidas suspensiones reales: una de Primera Angostura el 24/11, una de Río Verde y 3
  lecturas de zarpes cancelados). Ahora usa el clima de la corrida vecina más cercana (hasta 35 min, el mismo
  margen que la evaluación). Más lejos no se inventa nada.
- Muestras: Primera Angostura 624 → 669, Porvenir 134 → 148, Río Verde 624 → 669. Los eventos no cambian
  (2, 8 y 1) y **ninguna predicción cambia**: los 3 cruces siguen con la regla base.
- No toca los datos guardados. Se ajustó una prueba vieja que exigía el descarte. Pruebas nuevas (221 en total).


## La tarjeta también va por Telegram
- Cuando `notify` manda un aviso de texto por Telegram (cambio de estado o de riesgo), manda enseguida la
  **tarjeta en JPG** (la misma de la web) con `sendPhoto` (`telegram.send_photo`, subida `multipart` con la
  biblioteca estándar). Usa el mismo bot y el mismo chat: no hay secretos ni servicios nuevos.
- Es un extra: si Chrome o Telegram fallan al mandar la imagen, el aviso de texto ya salió y la recolección
  **no se corta** (solo queda anotado en el resultado). El token nunca aparece en los errores.
- No se tocó `collect.yml`: ya llama a `notify`. Pruebas nuevas (7; 217 en total).

## Horario de servicio en "Cómo nos fue" y en la evaluación
- De noche TABSA marca "NORMAL" aunque no haya zarpes, y eso contaba como "acertamos" o como falsa alarma
  cuando el viento era fuerte. Ahora las lecturas NORMAL **fuera del horario de servicio** no cuentan
  (`config.SERVICE_HOURS`: Primera Angostura 08:00–24:00, Río Verde 08:00–23:00, hora local). Una suspensión
  siempre cuenta, a la hora que sea. Punta Arenas–Porvenir no cambia: ya se mide por zarpe.
- Los horarios salen de OpenStreetMap (Primera Angostura, **aproximado**) y del horario oficial de Río Verde
  del repo. Hay que confirmarlos con TABSA; se cambian en un solo lugar.
- No cambia ninguna predicción, ni el modelo, ni los datos guardados. Pruebas nuevas (201 en total).

## Mensaje de WhatsApp ordenado y tarjeta en JPG
- **Texto**: nuevo `corredor/mensaje.py` (`python -m corredor whatsapp`). Un bloque por cruce con formato de
  WhatsApp (*negrita*, _cursiva_), separadores, emojis, estado de TABSA, ráfagas, probabilidad con barra
  `▰▰▰▱▱▱▱▱▱▱` y la ventana de riesgo de las próximas 24 h. El botón "Compartir por WhatsApp" de la web lo usa.
  El texto de Telegram y de los avisos **no cambia**.
- **Imagen**: `python -m corredor tarjeta` genera `tarjeta.jpg` (1080×1350, vertical, se ve entera en el chat):
  los 3 cruces con un % grande de color, el estado de TABSA y un gráfico de barras hora a hora de las próximas
  24 h. Se dibuja con el Chrome/Edge que ya se usa para TABSA (`browser.screenshot_jpg`); sin instalar nada
  ni usar internet (sin fuentes ni emojis externos).
- La web publicada genera `tarjeta.jpg` junto a `index.html` y ofrece "Descargar imagen para compartir" (y
  `og:image` si está `CORREDOR_SITE_URL`). Si Chrome falla, la web sale igual, sin el botón.
- El botón de imagen baja el archivo de verdad en la compu y, en el celular, abre el menú de compartir con la imagen
  adjunta (se elige WhatsApp). Si el navegador no puede, abre la imagen. (Probado la descarga en Chrome; el menú
  de compartir del celular no se pudo probar acá.)
- Mismos números que la web (`conditions.snapshot`). Pruebas nuevas (9; 210 en total con el horario de servicio).

## Evaluación con anticipación en los 3 cruces (`predicciones/`)
- `python -m corredor.evaluacion` ahora mide con 3, 12 y 24 h de anticipación usando **lo que de verdad
  predijimos** (`data/auto/predicciones/`, desde el 24/11), para Primera Angostura, Punta Arenas–Porvenir
  (zarpes) y Río Verde. Antes solo medía Primera Angostura y reconstruyéndolo. Si una hora no tiene predicción
  guardada (antes del 24/11), Primera Angostura sigue reconstruyéndose como antes.
- Nuevo `--desde AAAA-MM-DD` para medir solo con la regla actual (las predicciones viejas se hicieron con
  reglas anteriores: PA en 70 hasta el 24/11, Río Verde en 85 hasta el 27/11, y eso infla las falsas alarmas).
- Solo lee datos. Pruebas nuevas (197 en total).

## Rampa de Bahía Azul (punto nuevo de clima, solo se recolecta)
- Lugar nuevo `bahia_azul_rampa` (-52,4946 / -69,5200, la rampa real según OpenStreetMap): cae en otra celda de
  Open-Meteo que `punta_delgada` y `bahia_azul` (que dan siempre lo mismo). Probado en vivo: ráfaga 51,5 contra
  49 y dirección 259° contra 284° en el mismo momento. No se borró ningún lugar.
- **Solo se recolecta**: aparece como filas nuevas en `weather_obs.csv` (mismo formato). Ningún cruce, predicción,
  pantalla, pronóstico guardado ni oleaje lo usa. Una prueba verifica que un viento enorme en ese punto no
  cambia ninguna predicción. Cuando haya datos y temporales se evalúa en la sombra si mejora el modelo.
- Pruebas nuevas (191 en total).

## Pronóstico de 4 días (para el camión desde Buenos Aires)
- El viento se pide a Open-Meteo (y MET Norway) a **96 h** en vez de 48. Lo usa la sección del camión: un
  camión que sale ahora de Buenos Aires (~48 h de viaje) ya recibe probabilidad. Si la llegada cae a más de
  2 días, el resultado avisa que es un pronóstico menos preciso; más allá de 4 días sigue sin dar número.
- **Los datos guardados NO cambian**: `pronosticos/` sigue guardando 48 h (mismo formato y tamaño), oleaje y
  marea siguen en 48 h, y `predicciones/`, el modelo y "Cómo nos fue" no se tocan. El pronóstico largo vive
  solo en memoria/caché. El planificador "¿A qué hora salgo?" y el gráfico siguen con 48 h.
- Probado contra Open-Meteo real (96 horas, sin guardar nada). Pruebas nuevas (188 en total).

## Camión desde Buenos Aires (BETA)
- Sección nueva en la web: se elige cuándo sale (o salió) el camión y cuántas horas tarda hasta Punta Delgada
  (supuesto de 48 h, editable: ~2.750 km con descansos y frontera) y dice la probabilidad de que el cruce
  de Primera Angostura esté funcionando a la hora de llegada ("cruzar sin esperar"), con la peor hora cercana y
  la duración típica de las suspensiones registradas.
- **Honesto con el horizonte**: el pronóstico llega a 48 h. Si el camión llegaría después, NO inventa un número:
  dice desde cuándo se podrá calcular ("volvé a mirar desde...") y muestra el conteo histórico solo si hay 20
  lecturas o más en ese día y hora. No cambia datos ni la recolección. Pruebas nuevas (`tests/test_camion.py`).

## Bloque 5 · Web más firme (contraste y un solo número por dato)
- **Arreglo urgente de un error del Bloque 4**: el cartel "Datos atrasados" usaba una variable con el mismo
  nombre que una función del planificador y lo rompía ("¿A qué hora salgo?" no respondía). Corregido.
- **Un solo número por dato**: el encabezado (viento y ráfagas de Primera Angostura) ahora usa la MISMA
  medición guardada que la tarjeta (antes el encabezado leía el clima "en vivo" de la API y daba 34/54 contra
  32/51). Las tarjetas aclaran "Medido hace X min" y que el gráfico mezcla lo medido con el pronóstico.
- **Contraste AA (4,5:1)**, mismo diseño: se midió con Chrome cada texto de la página. Se corrigieron el texto
  blanco sobre el botón activo celeste del planificador (1,9:1 → oscuro), el degradado del encabezado (más
  oscuro en la esquina clara) y los textos del encabezado con transparencia (reloj, "Datos de hace…", lugares).
- Pruebas nuevas (178 en total).

## Bloque 4 · Salud del sistema
- **`python -m corredor salud`**: última lectura de TABSA, edad del clima, errores de las últimas 24 h,
  corridas que faltaron y días que quedan del token de cron-job.org (vence el 17/12/2026). Solo lee.
- **Aviso al equipo** (`python -m corredor salud --avisar`, workflow nuevo `salud.yml`, cada hora): por
  Telegram a un chat aparte (Secret `TELEGRAM_TEAM_CHAT_ID`; sin él no envía y no falla) si hay 3 corridas
  seguidas sin TABSA, el clima tiene más de 90 min, o faltan 7 días o menos para el token (recuerda 1 vez
  por día). No repite el mismo aviso cada hora. No toca `collect.yml` ni cambia ningún dato.
- **Web**: cartel "Datos atrasados" si el dato más viejo (clima o TABSA) pasa de 90 min; también se
  activa en el navegador si la página queda abierta. Reemplaza al cartel anterior (2 h, solo clima).
- Pruebas nuevas: `tests/test_salud.py` (176 en total).

## Bloque 3 — Modelo en sombra (2026-11-27)
- Módulo nuevo `corredor/sombra.py`: prueba **datos candidatos** sin arriesgar nada. Suma a los de siempre
  el viento **transversal y longitudinal al cruce** (ráfaga × |sen| y × |cos| del ángulo con el eje de los
  ferris en OpenStreetMap) y, solo en Primera Angostura, la **marea** (nivel, cuánto sube o baja por hora y
  su valor absoluto, a partir del nivel del mar que ya se guarda en `pronosticos/`).
- Se evalúa dentro de `python -m corredor.evaluacion` (y solo: `python -m corredor.sombra`). Compara, en el
  20 % más reciente: regla base · el mismo modelo sin los datos nuevos · el modelo sombra, y dice si
  mejora. Usa las mismas protecciones que el modelo real (8 suspensiones distintas, prueba con al menos 2
  temporales). Hoy dice "todavía no se puede evaluar" en los tres cruces.
- **No se muestra en la web, no avisa, no cambia ninguna predicción y no escribe nada en `data/`**
  (una prueba lo verifica). No toca la recolección ni el reentrenamiento diario.
- Pista, no conclusión: con 2 temporales, en Primera Angostura la marea no se ve distinta entre
  suspendido y normal (la corriente a media marea no resulta mayor); lo que separa es el viento, casi todo
  de costado al cruce (eje 158°). Se vuelve a mirar al tener 8 temporales.
- Script nuevo `scripts/comparar_puntos_open_meteo.py` (solo lee): compara celdas y números de Open-Meteo.
  Hallazgo para el punto nuevo de Bahía Azul: `punta_delgada` y `bahia_azul` de `config.py` caen en la
  **misma celda** (-52,478 / -69,424); las rampas reales de los ferris caen en otras, con ráfagas distintas
  (hasta 98 km/h en la rampa de Bahía Azul contra 92 en la celda actual). **No se agregó ningún lugar a
  `config.py`**: queda propuesto, a la espera de OK.

## CLAUDE.md renovado (2026-11-27)
- Se instala el `CLAUDE.md` nuevo del equipo (forma de trabajo de un cambio por rama, cómo funciona el
  modelo hoy, lecciones del 24 al 26/11, hoja de ruta con el vencimiento del token de cron-job.org).
- Únicos agregados míos, para que coincida con lo que ya está en `main`: Río Verde en **95** (no 85),
  el comando `web --fresco`, `resultados.py` en la estructura y 153 pruebas. Sin cambios de código.

## Río Verde: regla base en 95 km/h (2026-11-27)
- La regla base de Río Verde pasa de 85 a **95 km/h = 50 %** (amarillo desde 75), `PRIOR_BY_ROUTE`.
  Motivo: el 26/11 operó normal en horario de servicio con ráfagas de hasta 88 km/h y la regla de 85
  daba 20 falsas alarmas rojas en 379 lecturas normales (con 95 siguen 7).
- Sigue siendo un piso y no una medición (solo hubo 1 suspensión, con 55 km/h). Con 95 todavía hay
  ráfagas de hasta 104 km/h con el cruce normal, así que conviene revisar si Open-Meteo exagera el
  viento en ese punto (Bloque 3) antes de seguir moviendo el umbral.

## Web con datos frescos: `python -m corredor web --fresco` (2026-11-27)
- Hallado el 27/11: una web armada en tu computadora decía "datos de hace 23 h 52 min" aunque el servicio
  andaba bien (52 recolecciones en las últimas 24 h; la web publicada estaba al día). Pasaba porque tu
  carpeta `data/` se queda vieja: el recolector sube datos nuevos a GitHub cada 30 min y no se bajan solos.
- `--fresco` hace `git fetch` y arma la web con los datos más nuevos de GitHub, **sin tocar tu carpeta
  `data/` ni tu rama**. Sin `--fresco`, si los datos locales tienen más de 2 h, el comando lo avisa y
  dice cómo arreglarlo. La web publicada (c-couto.github.io/Corredor_Austral/) no cambia.

## En vivo: el ferry espera en la rampa correcta (2026-11-26)
- Hallado un día de viento: con todos los zarpes de hoy cancelados, el ferry de Punta Arenas–Porvenir
  figuraba en Punta Arenas "esperando" un zarpe de mañana que sale de Porvenir. Ahora, en reposo, el
  ferry está en la rampa desde donde sale el próximo zarpe. Prueba nueva (usa Node.js si está instalado).

## En vivo abierto como archivo: va solo a la versión publicada (2026-11-26)
- Si la pantalla En vivo se abre como archivo (`file://`), ahora **redirige sola** a
  https://c-couto.github.io/Corredor_Austral/en-vivo/ en vez de quedarse en el cartel de aviso
  (el cartel queda solo si no hay internet). Para ver el sitio desde el celular, abrir ese link.

## Botón "Ver ferris en vivo" abierto como archivo (2026-11-25)
- Si la página principal se abre como archivo (file://) en vez de desde el sitio publicado, el botón
  llevaba a una pantalla que no puede cargar. Ahora, en ese caso, va directo a
  https://c-couto.github.io/Corredor_Austral/en-vivo/. En el sitio publicado no cambia nada.

## Río Verde: regla base en 85 km/h (2026-11-25)
- La regla base de Río Verde pasa de 70 a **85 km/h = 50 %** (`PRIOR_BY_ROUTE` en `config.py`).
  Motivo: el 24/11 operó normal con ráfagas de hasta 81 km/h y la regla de 70 daba 27 falsas alarmas.
  Es un piso (lo mínimo que se sabe que aguanta), no una medición: no hay temporales de Río Verde
  para calibrarlo. Primera Angostura y Porvenir siguen en 70.

## Primera Angostura: regla base en 94 / 79 km/h (2026-11-26)
- La regla base de Primera Angostura pasa de 70 a **rojo desde 94 km/h y amarillo desde 79**
  (`PRIOR_BY_ROUTE` en `config.py`): lo que había aprendido el modelo con los datos reales.
  Con 70 daba 32 falsas alarmas rojas en 282 lecturas normales; con 94/79, 0 (y 13 amarillas).
- **Provisional**: sale de solo 2 temporales (los dos del 24/11). El 24/11 las suspensiones fueron con
  ráfagas de 91–92 km/h, así que salen en amarillo y no en rojo. Se revisa al tener 8 temporales.
- Porvenir (70) y Río Verde (85) no cambian.

## Bloque 1 — Modelo honesto (2026-11-25)
- **El modelo ya no se "aprueba" con los mismos datos con los que aprendió.** Para pasar de regla base
  a "aprendido" tiene que ganarle a la regla base en el 20 % más reciente de los datos, y esa prueba
  tiene que incluir al menos 2 temporales distintos (no 2 lecturas del mismo temporal).
  Antes, con pocos datos, se medía con los mismos datos y casi siempre parecía bueno.
- La web ya no dice "acierta el orden en el 98 % de los casos". Ahora dice, por ejemplo,
  "Regla base (hacen falta 8 temporales; hay 2)" o "Aprendido con 9 temporales; probado con datos
  nuevos: X % menos error que la regla base".
- La regla base ahora es **configurable por cruce** (`PRIOR_BY_ROUTE` en `config.py`). Los valores
  son los mismos de siempre (70 km/h = 50 %) para los tres cruces: no cambia ninguna predicción.
- Sin cambios en los CSV ni en `data/`.
