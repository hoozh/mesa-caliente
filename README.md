# Mesa Caliente v2

Barrido diario de noticias de poker. Todos los días, de forma automática:

1. Lee las fuentes de `config/fuentes.json` (RSS cuando existe, si no la portada de noticias). Esta parte no usa inteligencia artificial.
2. Toma solo lo publicado desde la última corrida exitosa y descarta lo que ya se vio en corridas anteriores.
3. Hace **una sola consulta** al modelo de Claude más económico (por defecto `claude-haiku-4-5`) con titulares, fecha, fuente y primera línea. El modelo elige hasta 12 hechos, los agrupa, los clasifica como **Confirmado**, **En discusión** o **Rumor** y escribe un resumen corto. También llena la sección **Escena argentina y latinoamericana**.
4. Guarda el resultado del día en `data/dias/AAAA-MM-DD.json` y regenera la página `docs/index.html`, que publica GitHub Pages.

El costo es de unos US$ 0,53 por día (promedio del 21 al 27 dic 2026, con el flujo de NOTAS y la investigación; alrededor de US$ 16 por mes). El pie de la página muestra los tokens y el costo de la última corrida y del mes.

## Administrador (desde el 26 nov 2026)

Página: https://hoozh.github.io/mesa-caliente/admin/ (no la indexan los buscadores y no está enlazada desde la portada). Funciona con una clave personal de GitHub (fine-grained token) que queda guardada **solo en el navegador** de quien la carga: sin esa clave la página no muestra ni cambia nada. Compartir Mesa Caliente no da acceso al administrador ni a correr barridos.

Clave: en GitHub, foto → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**; **Repository access**: *Only select repositories* → `hoozh/mesa-caliente` y `hoozh/mesa-caliente-privado`; **Permissions** → *Contents*: Read and write, *Actions*: Read and write.

| Sección | Qué edita |
|---|---|
| Herramientas | Todas las pantallas por grupo (la lista del menú sale de `GRUPOS`). El tema (automático, claro u oscuro) se elige arriba y se recuerda en el navegador. |
| Menú y secciones | `config/sitio.json`: marca, secciones (nombre, orden, en el menú, en portada, cantidad, regla por sección del barrido, región, tipo o palabras) y botones con enlace. |
| Instagram | Repositorio privado (`instagram/`): marca de prueba, cuentas y accesos (sin contraseñas), posteos con vista previa 1080×1350 e imagen descargable. Sin fotos de medios. |
| Videos | Repositorio privado (`videos/`): noticias propuestas para video, guion por escenas editable a mano con vista previa instantánea (`docs/video/reproductor.html`), «Pedirle cambios a Claude» y versiones en MP4 1080×1920. Los genera el flujo **Generar video** (`mesa/video.py`): Claude escribe o corrige el guion (unos US$ 0,01; las cifras se controlan contra la noticia) y Chromium + ffmpeg lo renderizan. Voz en off con Piper (voces libres en español, sin costo), música propia, videos propios de fondo, marca y formato de video (`instagram/formatos.json`, lista editable) por video; botón «+ Nuevo video» para elegir cualquier noticia. Fotos propias en `instagram/imagenes/`. |
| Marcas | Repositorio privado (`instagram/marcas.json`): varias marcas (por ejemplo thin.value para pruebas y GipsyTeam), cada una con colores, fuentes, logo, voz y cuentas; una activa por defecto. |
| Biblioteca | Fotos, videos y música propios en `instagram/imagenes/`, `instagram/videos/` y `instagram/audio/` (privado). |
| Propuestas | Botón «+ Propuesta» en todas las vistas; base de ideas en el repositorio privado (`propuestas/propuestas.json`). |
| Noticias | Panel único por noticia con pestañas Leer, Editar, Preparar y Versiones (el título abre «Leer»; «Editar» y «Preparar» abren su pestaña; cambiar de pestaña no pide ni guarda nada). Acciones de un clic en cada fila (destacar, Instagram, video, ocultar, revisada): los clics seguidos van en un solo guardado de `data/ediciones.json`, con «Deshacer». Ocho filtros combinables (fecha, sección, tipo, sala, jugador, país, clasificación, estado) sobre `docs/datos/tarjetas.json` y `data/base/noticias.json`; vistas guardadas en el navegador. Edita `data/ediciones.json`: título, bajada, texto de la noticia, imágenes con fuente, secciones (y secciones nuevas), encabezado, destacar, ocultar, marcar para Instagram. Guarda el texto original y el historial con el motivo de cada corrección (material para que SEI aprenda). Al guardar, el flujo **Aplicar ediciones** regenera la página sin usar el modelo (sin costo). El dato del día (`data/dias/`) no se toca. |
| Palabras clave prioritarias | `config/temas_calientes.json` (los temas calientes). |
| Búsquedas activas | `config/busquedas.json`: consulta, alta, hasta, estado. |
| Correr el barrido | Dispara **Barrido diario**, con confirmación y el costo promedio de los últimos días (`data/costos.json`; unos US$ 0,53 al 28 dic 2026). |
| Personalidades | `config/personalidades.json` (público): id, nombre, alias, histórica, resumen corto. Perfil completo en el repositorio privado (`personalidades/<id>.md`), con sus resultados archivados y sus noticias publicadas. |
| Consultar registros | Búsqueda en el archivo de resultados (privado), `hechos.jsonl` y `cambios_salas.jsonl`. |
| Archivos de SEI | Sube .md, .txt, .csv o .json a `archivos/` del repositorio privado. |

### Repositorio privado

`hoozh/mesa-caliente-privado` guarda lo que no se publica: perfiles completos, el archivo de resultados (`resultados/archivo.jsonl`) y los archivos de SEI. El barrido lo descarga en `privado/` con el secreto `MESA_PRIVADO_TOKEN` (clave de GitHub con *Contents*: Read and write solo sobre ese repositorio) y guarda allí el archivo de resultados. Si falta el secreto, el archivo vuelve a `data/registro/resultados_archivo.jsonl` (público) y la corrida lo avisa en el registro.

Cada guardado es un commit en `main` con un mensaje que dice qué se cambió, así que todo cambio queda en el historial y se puede deshacer.

---

## Puesta en marcha (una sola vez)

### 1. Cargar la clave de Anthropic como secreto

1. Consiga una clave de API en <https://console.anthropic.com/> (menú **API Keys** → **Create Key**). Copie la clave completa (empieza con `sk-ant-`).
2. En GitHub, abra este repositorio y vaya a **Settings** (Configuración).
3. En el menú de la izquierda, entre a **Secrets and variables** → **Actions**.
4. Pulse **New repository secret**.
5. En **Name** escriba exactamente: `ANTHROPIC_API_KEY`
6. En **Secret** pegue la clave y pulse **Add secret**.

Si la clave falta o es inválida, la página igual se publica y ese día queda registrado como "Corrida fallida" con el motivo.

### 2. Activar la página (GitHub Pages)

1. En el repositorio, vaya a **Settings** → **Pages**.
2. En **Build and deployment** → **Source**, elija **Deploy from a branch**.
3. En **Branch**, elija `main` y la carpeta `/docs`. Pulse **Save**.
4. Después de uno o dos minutos, la misma pantalla muestra la dirección pública (algo como `https://USUARIO.github.io/mesa-caliente/`).

### 3. Permitir que el flujo guarde los resultados

1. Vaya a **Settings** → **Actions** → **General**.
2. En **Workflow permissions**, marque **Read and write permissions** y pulse **Save**.

---

## Uso diario

### Corrida automática

El flujo **Barrido diario** corre solo todos los días a las **12:45 UTC** (9:45 en Argentina). No hace falta hacer nada.

GitHub a veces atrasa o salta los horarios programados. Por eso hay dos horarios de respaldo, a las **13:25** y a las **15:45 UTC**: si ese día ya hubo una corrida exitosa, el respaldo no hace nada (no consulta al modelo ni cambia la página). Las corridas manuales siempre corren.

### Correrlo a mano

1. Abra la pestaña **Actions** del repositorio.
2. A la izquierda, elija **Barrido diario**.
3. Pulse **Run workflow** → **Run workflow**.
4. En unos minutos aparece un nuevo commit en `main` y la página se actualiza. Si ya hubo una corrida ese día, la nueva se agrega al mismo día sin borrar la anterior.

### Entrada opcional «origen» (para corridas que dispara otro sistema)

Al pulsar **Run workflow** aparece un campo opcional, **origen**:

- **Vacío** (lo normal al correrlo a mano): la corrida siempre se hace, aunque ese día ya haya habido otra.
- **`externo`**: pensado para un sistema externo (otro programa, un recordatorio automático) que dispara el flujo. Si ese día (en hora UTC) ya hubo una corrida exitosa, la corrida termina sin consultar al modelo y sin cambiar nada, igual que los horarios de respaldo. Si todavía no hubo ninguna, corre normalmente y en la página figura como "Corrida externa". No importan las mayúsculas ni los espacios.

Cualquier otro valor se trata como una corrida manual.

### Cómo se arma cada corrida: selección y redacción (desde el 19 oct 2026)

Cada corrida hace **dos llamadas cortas** al modelo:

1. **Selección** (solo titulares y primera línea, sin extractos): el modelo elige y agrupa todos los hechos relevantes, hasta `max_hechos_general` (14) y `max_hechos_latam` (6). Recibe la ventana de la corrida (`max_titulares_enviados`, 120) y, además, las notas **pendientes** de las últimas 48 horas que todavía no se publicaron (`ventana_pendientes_horas`, `max_pendientes_enviados`: 40), marcadas "(pendiente)". Las notas de temas calientes no pasan por la selección: van directo a la redacción.
2. **Apertura de artículos**: el programa abre el artículo de cada hecho elegido (una nota por hecho, de un medio u oficial si la hay; como máximo `max_articulos_abiertos`, 20, con `max_caracteres_extracto`, 1200).
3. **Redacción**: el modelo recibe solo las notas elegidas, con su extracto, y escribe una tarjeta por hecho. Como escribe con el texto real de la nota, los controles pueden rastrear cada cifra y cada nombre, y se descartan menos tarjetas por "sin respaldo".

Si la selección falla (error o respuesta inválida), la redacción recibe la ventana como antes y la página lo indica. Si la salida de la redacción se corta por el tope de tokens, se conservan las tarjetas que llegaron completas.

Esto reemplaza a la antigua "recuperación" (una segunda llamada que se hacía solo si el día no llegaba a la meta y que a menudo se cortaba por falta de tokens).

### Qué entra y qué no (desde el 26 nov 2026)

- **Resultados de torneos:** solo (a) la definición de un circuito o torneo nacional de América Latina, o (b) una mesa final o mejor de un jugador latinoamericano en una serie de marca mundial (WSOP en todas sus variantes, WPT, LAPT, EPT, Triton). Se publican en la escena latina.
- **Los demás resultados** no se publican: la selección los manda a la sección "archivo" y quedan guardados con título y fuentes en el repositorio privado (`resultados/archivo.jsonl`), para tenerlos a mano en una investigación. Si la redacción igual escribe un resultado fuera de la escena latina, el programa lo pasa al archivo.
- **Escena mundial:** polémicas, personalidades, cambios de reglas o políticas, temas del momento, regulación, novedades de salas, entrevistas, opinión y artículos interesantes.
- **Ofertas de salas de poker** (bonos, promociones, rakeback): se publican, con tipo "oferta". Los satélites y los calendarios comerciales, no.
- **Europa:** los hechos de España y de la escena europea llevan la etiqueta "Europa" (los resultados siguen la misma regla).
- **Figuras históricas y récords:** un resultado de una figura histórica (`"historica": true` en `config/personalidades.json`, por ejemplo Negreanu o Hellmuth) o un resultado que bate un récord o mueve una lista histórica (all-time money list, cantidad de brazaletes) sí lleva tarjeta, en la escena mundial.
- **Personalidades:** `config/personalidades.json` se envía a la selección; sus noticias tienen prioridad. Cada persona tiene `id` (fijo, aunque se corrija el nombre), `nombre`, `alias`, `historica` y `resumen` (público, corto). El perfil completo está en el repositorio privado; SEI puede leerlo en otros trabajos.
- **Búsquedas activas:** cada consulta vigente de `config/busquedas.json` se busca en Google Noticias (últimos 3 días) y sus titulares se suman como una fuente más, sin quitar lugar a las fuentes habituales. Los sitios de GipsyTeam se descartan.
- **Documentos de SEI en la redacción:** el barrido descarga en cada corrida `guia-traduccion-poker.md`, `reglas-comunes-sei.md`, `estandar-editorial-notas.md` y `redaccion-natural-anti-ia.md` de `hoozh/SEO-Articles` (`docs/estandares/`) con el secreto `SEI_LECTURA_TOKEN` (solo lectura) a una carpeta temporal fuera del repositorio. Van primero en las instrucciones de la redacción, con caché de prompt; la selección no los recibe. Su contenido nunca se imprime ni se guarda (el repositorio y los registros son públicos): solo se registra qué archivos se usaron o faltaron. Sin secreto o sin algún archivo, el barrido sigue y lo avisa en el pie y en `data/costos.json`. Medición: «Run workflow» con «medir_sei» redacta dos veces (sin y con documentos) y registra el costo de cada una.
- **Controles de estilo** (`mesa/revision.py`, sin modelo): comillas « », frases que hablan de la fuente («la fuente no precisa», «según la información disponible») y citas en inglés marcan la tarjeta «para revisar» en el administrador.
- **Tope de costo:** `max_costo_usd_por_dia` US$ 0,21 (y por corrida, el mismo valor; Hoozh, 26 nov: con los documentos de SEI un día cuesta unos US$ 0,20).
- **El tope cuenta solo los barridos (27 nov 2026):** el gasto del día que se compara con el tope suma únicamente selección y redacción de los barridos (`gasto_de_barridos` en `mesa/corrida.py`). Las tarjetas creadas a mano («Crear tarjeta», unos US$ 0,05 a 0,18 cada una, con el flujo de NOTAS desde el 28 dic), los videos, los briefs y las mediciones quedan registrados pero no le quitan presupuesto al barrido. «Crear tarjeta» sigue sin mirar el tope.
- **Vista «Costos» del administrador:** por día, el gasto del barrido, las tarjetas manuales y otros, el total, una barra contra el tope, los tokens de salida, las tarjetas publicadas, si hubo documentos de SEI y los cortes (salida cortada por tokens o acortada por el tope de costo, anotados en `data/costos.json` como `truncado` y `salida_limitada`). Lee `data/costos.json`; no usa el modelo. También muestra las mediciones con y sin documentos.
- **Medición semanal:** los lunes (UTC), en barridos programados o disparados desde afuera, el barrido redacta dos veces (sin y con los documentos de SEI) y registra el costo de cada una (unos US$ 0,06 más que un barrido normal; ese día el barrido puede pasar el tope porque la medición no recorta la salida). Se apaga con `"medicion_semanal_lunes": false` en `config/ajustes.json`; a mano sigue disponible «medir_sei».
- **Candidatos del día (27 nov 2026):** cada barrido arma `data/candidatos.json` con el registro de noticias (`mesa/candidatos.py`, sin modelo y sin costo). Personalidades: jugadores que el registro nombra al menos 2 veces (o en 2 fuentes) en los últimos 30 días y que no están en `config/personalidades.json`. Palabras clave: torneos o series y nombres propios de 2 a 4 palabras que se repiten en titulares (2 notas o más, en 2 días o más; los torneos con 2 notas alcanzan) y que no son una personalidad, una sala vigilada, un término de `config/temas_generales.json`, una palabra clave vigilada, una búsqueda activa ni una frase solo de formato («Main Event», «High Roller»). En el administrador, «Candidatos del día»: **Agregar** suma la personalidad a `config/personalidades.json` o la palabra clave a `config/temas_calientes.json` como tema activo; **Descartar** la guarda en `config/candidatos_descartados.json` y no vuelve a proponerse. Son heurísticas: pueden proponer lugares («Las Vegas») que conviene descartar; con los descartes los filtros se afinan.
- **Candidatos: columnas, ficha y archivo privado (27 nov 2026, 10:51):** cada candidato muestra menciones (publicadas más las del archivo privado), desde cuándo empezó a notarse, última vez, días y fuentes. «Agregar» una personalidad abre su ficha: nombre, alias, «Figura histórica» y resumen. **Resumen sugerido (4 dic 2026, reemplaza a Gemini):** ver «Resumen de perfil» más abajo. **Archivo privado:** el barrido escribe `resultados/candidatos_privados.json` en el repositorio privado con las menciones de cada candidato en los resultados sin publicar y con los nombres y torneos que se repiten allí sin estar en las listas («Del archivo privado: ¿merecen una tarjeta?», con «Crear tarjeta» S/M/L sobre el resultado más reciente). Nada del archivo va al repositorio público: sin repositorio privado conectado, esa parte no se genera.
- **Gráficos del administrador (27 nov 2026), con controles en vivo:** SVG propio, sin librerías ni modelo ni costo, calculados en el navegador con datos que ya están en los registros. «Costos»: período (14, 30, 60, 90 días o todo), agrupación (día, semana, mes) y series visibles (barrido, tarjetas manuales, otros); costo con el tope, tarjetas publicadas, costo del barrido por tarjeta y tokens de salida. «Consultar registros»: período, «Contar por» (día, semana, mes, sección, tipo, sala, torneo, fuente, jugador, país del evento), «Desglosar por» (barras apiladas por categoría) y cuántos mostrar; siguen los filtros de la tabla.
- **Resumen de perfil (4 dic 2026):** «Sugerir resumen» (ficha de Personalidades y «Agregar» en Candidatos) dispara el flujo `perfil.yml` (`workflow_dispatch` con el id de la personalidad). `mesa/perfil.py` reúne solo lo que Mesa Caliente ya tiene sobre la persona (registro de noticias, textos publicados en `docs/datos/tarjetas.json` y, con repositorio privado, el archivo de resultados) y hace una llamada a Claude Haiku con `ANTHROPIC_API_KEY`, sin búsqueda web: 2 o 3 oraciones, o «sin datos suficientes» con el motivo (sin menciones no llama al modelo). Un control sin modelo avisa si el resumen trae cifras que no están en los datos. La sugerencia va a `personalidades/sugerencias/<id>.json` del repositorio privado (o a `data/perfiles_sugeridos/` si no está) y el administrador la carga en el campo editable; se publica solo cuando Hoozh guarda la ficha. Ninguna clave de modelo en el navegador. Costo en `data/costos.json` con tipo `perfil` (unos US$ 0,005), fuera del tope del barrido. Se quitó todo el código de Gemini.
- **Estilo sin modelo (31 dic 2026):** `mesa/estilo.py`, después de redactar y antes de publicar, en el barrido y en «Crear tarjeta», sobre la tarjeta y su versión de NOTAS: «póker» → «poker», miles en montos («$81.645» → «$81,645», en cualquier moneda) y en cantidades («54,000 fichas» → «54.000 fichas»), comillas rectas y « » → “ ”. No toca direcciones web. Registro en `data/registro/correcciones_estilo.jsonl`; se apaga con `estilo_automatico.activo` en `config/ajustes.json`. `python -m mesa.antes_despues --desde … --hasta …` muestra el antes y después sobre tarjetas publicadas sin cambiar nada.
- **Otras monedas y horarios (31 dic 2026):** `mesa/monedas.py` suma la conversión a dólares con el formato del estándar de notas («€1,5M ($1,6M)»; monedas en `config/monedas.json`). El tipo de cambio se consulta una vez por día en el barrido, sin clave ni costo (Frankfurter, tipos de referencia de bancos centrales; respaldo: ExchangeRate-API), y queda en `data/tipo_cambio.json` con fecha y fuente; si falla, vale el guardado hasta 7 días. Los pesos argentinos se convierten con el tipo oficial y la tarjeta queda para revisar. `mesa/horarios.py` pasa los horarios con huso a UTC-3 («20:00 GMT» → «17:00 (UTC-3)»); si cruza la medianoche, la tarjeta queda para revisar.
- **Dato faltante fuera del texto público (31 dic 2026):** `mesa/faltantes.py`. Las marcas «[nacionalidad a confirmar]», «(moneda a confirmar)» y los corchetes «[… a confirmar]» siguen en el dato del día, porque el barrido las usa para completar el país desde la base; al armar la página se quitan del título, la bajada y el texto (también en `docs/datos/tarjetas.json`) y el faltante queda en `revisar`, que sólo ve el administrador. Vale también para las tarjetas ya publicadas, desde la siguiente generación de la página.
- **Repetidas entre días y datos que no cierran (31 dic 2026):** `mesa/repetidas.py` compara cada tarjeta nueva con las publicadas en los 10 días anteriores, sin modelo y antes del flujo de NOTAS: si el título es casi el mismo y no trae cifras nuevas, no se publica (queda en los controles de la corrida); si sólo se parece, se publica, queda para revisar y lleva el id de la anterior en `repite` (también en `docs/datos/tarjetas.json`). `mesa/coherencia.py` marca en `revisar` las tarjetas cuyo monto del título no aparece en el texto o aparece junto al subcampeón, las que dan dos nombres para el subcampeón y las que no tienen texto o tienen menos de tres oraciones. Interruptores en `config/ajustes.json` (`repetidas`, `coherencia`).
- **Formato de dólares (4 dic 2026):** `mesa/dolares.py`, sin modelo, después de la redacción del barrido y de «Crear tarjeta»: «US$ N», «USD N» y «N USD» pasan a «$N» con las reglas comunes §4 (montos completos con coma de miles y punto decimal: «US$ 1.516.801» → «$1,516,801», «US$ 5.50» → «$5.50»; abreviados con coma decimal: «US$ 1.4M» → «$1,4M», «USD 1,2 millones» → «$1,2 millones»). Otras monedas y el «$» ya escrito no se tocan. Cada corrección queda en `data/registro/correcciones_dolares.jsonl` (fecha, corrida, título, campo, antes, después). No corrige tarjetas ya publicadas.
- **Aviso del mismo día (10 dic 2026):** si la redacción de un barrido se hizo sin los cuatro estándares de SEI, el paso «Avisar si faltaron los estándares de SEI» (`mesa/aviso_sei.py`, sin modelo) abre el issue «Estándares de SEI: falló la descarga», que llega por correo. Hay un solo issue abierto por falla: si ya existe uno abierto con ese título, agrega un comentario. Solo mira lo que agregó esa corrida a `data/costos.json`, así que un barrido omitido no repite el aviso. El issue se cierra a mano cuando el barrido vuelve a descargarlos. El flujo tiene permiso `issues: write`.
- **Aviso en el brief semanal (10 dic 2026):** si entre el lunes de la semana del brief y el día en que se genera hubo barridos que redactaron sin todos los documentos de SEI (`documentos_sei` distinto de «completos» en `data/costos.json`), el brief abre con un aviso que dice cuántos días, qué archivos no se descargaron y qué revisar (`SEI_LECTURA_TOKEN`). Sin modelo. Sale en el `.md`, que es el cuerpo del issue que llega por correo.
- **Base de datos de SEI (10 dic 2026):** `mesa/base.py`, sin modelo y sin costo, corre al final de cada barrido y cuando cambia `data/ediciones.json` (también a mano: `python -m mesa.base`). No cambia el registro. Escribe en `data/base/`:
  - `noticias.json`: una ficha por noticia publicada (sin los «Tema:»), con `fecha`, `semana`, `titulo` (con la corrección de Hoozh si la hay), `tipo`, `tipo_nota` (A a I según el estándar de notas §1.6 y §1.7; `tipo_nota_origen` dice si sale del registro o es una sugerencia «a revisar»), `clasificacion`, `seccion`, `salas` (las del registro más las vigiladas que nombra el texto), `jugadores` (con `pais` y el id de la personalidad si coincide por nombre o alias), `torneo`, `pais_evento`, `paises`, `cifras` (texto, valor numérico, moneda o unidad y campo; los dólares se leen con las reglas comunes §4), `fuentes` (nombre, url, dominio, clase y estado en el barrido), `duplicado_de` y `faltan` (qué le falta para su tipo de nota).
  - `fuentes.json`: confiabilidad por fuente (alta, media, baja o sin datos) con la regla escrita en el mismo archivo: noticias, % corroboradas por otra fuente, % en discusión o rumor, % corregidas por Hoozh, estado y días sin responder.
  - `auditoria.json`: huecos del registro (sin texto, sin país, una sola fuente, fuente que es una portada), duplicados, fuentes caídas y cobertura por sección, tipo de nota y país.
  - En el repositorio privado, `resultados/base_archivo.json`: el archivo de resultados con una ficha por nota (una línea del archivo puede traer varias notas sin relación), sin enlaces repetidos, con salas, personalidades y cifras detectadas. Al repositorio público solo van los conteos.
  - **Duplicados:** se marcan (`duplicado_de`, `duplicado_motivo`: mismo titular, mismo artículo de origen o titulares casi iguales con hasta 3 días de diferencia) y las estadísticas no los cuentan; nada se borra. Además, `archivar_resultados` ya no guarda en el archivo una nota cuyo enlace ya está.
  - **Administrador:** vista «Estadísticas» (estado de la base, gráficos por semana, sala, jugador, país, fuente, tipo de nota, torneo, con período, desglose y filtro; tabla de confiabilidad por fuente) y botón **«Preparar»** en cada noticia: arma, sin modelo, un paquete con los hechos (las oraciones publicadas, con sus fuentes), el tipo de nota, salas, jugadores, cifras y lo que falta; muestra el pedido listo para pegar en NOTAS y un borrador de `pieza.json` para MULTI (mismo esquema que `piezas/ejemplos/` de MULTI, con el id de la noticia), y lo guarda en `paquetes/<id>.json` del repositorio privado.
- **Crear tarjeta desde el registro** (`mesa/crear_tarjeta.py`, flujo **Crear tarjeta desde el registro**): en «Consultar registros» (registro de noticias y archivo de resultados), botones S, M y L (titular y bajada; más un párrafo; más dos párrafos). Una sola llamada al modelo por tarjeta, con los documentos de SEI y solo con los datos del registro y el texto de las notas que cita; pasa los controles del barrido y los de estilo. Queda oculta (`data/ediciones.json`) para revisarla y publicarla desde «Noticias». Costo en `data/costos.json` (tipo `tarjeta_registro`).
- **Portada:** `docs/index.html` es un portal con menú y secciones de `config/sitio.json` (nota principal, «Lo último», bloques por sección, buscador, claro y oscuro). La vista completa por día, con salud de fuentes y costos, quedó en `docs/historial.html`.
- **Texto de la noticia:** la redacción escribe además un `cuerpo` de 2 a 4 párrafos, solo con datos del texto recibido; cada párrafo pasa los mismos controles que la bajada y el que no tiene respaldo se quita. Las imágenes (`imagenes`) son la foto que declara cada medio, con su nombre y enlace. Topes: `max_tokens_salida` 9000 y `max_costo_usd_por_corrida` US$ 0,08.
- **Noticia propia:** el título de cada tarjeta abre `docs/n/<id>.html`, una página dentro de Mesa Caliente con el resumen de la noticia, la foto con su crédito y, al final, las fuentes. El id es el mismo del registro.
- **Foto de la nota:** al abrir el artículo de cada hecho se guarda la imagen que el medio declara para compartir (`og:image`) en el campo `imagen` de la tarjeta, para el diseño nuevo.
- **Respaldos de GitHub:** un respaldo programado que llega antes de las 12:00 UTC (pasada la medianoche) se omite, para que no le quite su lugar al barrido de la mañana que dispara cron-job.org.

### Menú «Preparar» (rama `preparar-menu`, 12 dic 2026)

«Preparar» abre un menú: cada opción se pide sola, corre en GitHub con su propio costo (fuera del tope del barrido) y deja el resultado en el repositorio privado. Nada se publica. Las opciones están en `config/preparar.json`; las que todavía no están hechas aparecen como «propuesta».

- **Nota** (única activa): un modelo barato (Haiku 5.5) extrae los hechos de cada fuente; el mejor modelo (Opus 5.5) redacta con los documentos de voz de la instalación; el revisor (TOOL) corre sin modelo y, si marca errores, el redactor corrige solo eso (hasta dos rondas); el conversor de finales arma el `.docx`. Las fuentes van nombradas y enlazadas en el texto, como pide el estándar de notas; lo no confirmado se marca. Queda «lista» con TOOL sin errores y el `.docx`. Resultado en `notas/<id>/` del privado: `.docx`, texto y revisión (con lo que queda por confirmar). Tope por nota: US$ 0,60.
- Flujo: `.github/workflows/preparar.yml`. Necesita los secretos `ANTHROPIC_API_KEY_PREPARAR` (clave propia «preparar», para ver su gasto aparte del barrido), `MESA_PRIVADO_TOKEN` y `SEI_LECTURA_TOKEN`, y la plantilla del conversor en `plantillas/plantilla_final.docx` del privado.
- Para otra instalación: se cambian los documentos de voz, el revisor, el conversor, los modelos y los topes en `config/preparar.json` → `instalacion`; el código de `mesa/preparar/` no nombra a ningún sitio.
- Sumar una opción: entrada en `config/preparar.json` y módulo `mesa/preparar/<id>.py` con `preparar(...)`; se agrega su id a las opciones del flujo.

### Completar la base por lotes (rama `completar-base`, 16 dic 2026)

`mesa/completar.py` y `.github/workflows/completar-base.yml`: país del evento, jugadores (con país), serie, festival, evento, salas, premio y tipo de nota de cada noticia del registro y de cada nota del archivo privado, con Haiku 5.5 por la API Batch (mitad de precio). País y premio solo valen con un fragmento literal del texto que los respalde; si no, se descartan y queda anotado. La serie se normaliza con `config/series.json`; las que faltan quedan como propuestas. Resultado en `data/base/completado.json` (registro) y `resultados/completado_archivo.json` del privado (archivo). `mesa/base.py` lo usa solo donde el registro está vacío o el tipo de nota estaba «a revisar». Acciones: `estimar` (sin costo), `enviar` (con tope, default US$ 1) y `recoger`. Todos los días a las 16:17 UTC recoge lo del día anterior y envía lo nuevo con tope de US$ 0,10.

### Radar de temas (rama `radar-temas`, 16 dic 2026)

`mesa/radar.py`, dentro del flujo del brief semanal: con la base completada y el índice de URLs del sitio, una llamada a Opus 5.5 propone notas, temas SEO y LB, y páginas del sitio que una noticia pudo dejar viejas. El programa descarta toda referencia que no exista. Resultado en `resultados/radar/<semana>.md` y `.json` del repositorio privado (no se publica); costo en `data/costos.json` (tipo «radar»). Configuración en `config/radar.json`. Costo estimado: unos US$ 0,09 por semana.

### Meta diaria de 10 notas

El objetivo es publicar 10 tarjetas por día, sumando todas las corridas del día (las tarjetas de la escena latina cuentan, y cada tema caliente cuenta una vez). La meta es solo una medida del pie: **la selección no la conoce** y elige todos los hechos relevantes que haya, sin apuntar a un número. Desde el 20 de octubre de 2026 ya no hay "segundo nivel" (relleno con torneos menores para completar la meta); las tarjetas viejas con esa etiqueta se siguen mostrando como estaban.

Las reglas fijas no cambian nunca: se siguen descartando las promociones, los avances de día 1 fuera de `config/torneos_relevantes.json`, las tarjetas sin dato concreto, los datos que no figuran en el texto enviado al modelo y las repeticiones sin dato nuevo. **Nada se inventa ni se completa para llegar a la meta.** Si no se llega, se publica lo que hay y el pie dice "N notas hoy" con el motivo: titulares que la recolección dejó fuera, cuántos hechos eligió la selección y los descartes por regla y por fuente.

Topes de costo (`config/ajustes.json`): `max_tokens_seleccion` (1800), `max_tokens_salida` (5500, redacción; era 4500 hasta que la redacción empezó a devolver la ficha del registro). Si la salida igual se corta, se conservan las tarjetas completas y el pie de la página y `controles` avisan cuántas tarjetas se perdieron (hechos elegidos sin tarjeta completa) y `max_costo_usd_por_corrida` (US$ 0,05): si hace falta, la redacción achica su salida para no pasar el tope. El costo de cada llamada se guarda aparte en `data/costos.json` (`"tipo": "seleccion"` y `"tipo": "redaccion"`). Con Haiku y las notas del 19 de octubre de 2026, la estimación es de unos US$ 0,009 para la selección y US$ 0,023 a 0,028 para la redacción: alrededor de US$ 0,03 por corrida.

### Cambiar el modelo (opcional)

Por defecto se usa `claude-haiku-4-5`. Para usar otro, en **Settings** → **Secrets and variables** → **Actions** → pestaña **Variables**, cree la variable `MESA_MODELO` con el nombre del modelo. Si el modelo no figura en `config/ajustes.json`, agregue allí su precio para que el costo estimado sea correcto.

---

## Registro permanente, cambios en salas y brief semanal (desde el 30 oct 2026)

Mesa Caliente deja un registro para el resto de SEI, **sin llamadas extra en el barrido**: la misma llamada de redacción devuelve, junto con cada tarjeta, una ficha breve, y el programa la verifica contra el texto enviado al modelo. Lo que no figura ahí queda vacío.

### `data/registro/hechos.jsonl`

Una línea JSON por tarjeta publicada (también las de temas calientes), con estos campos:

| Campo | Contenido |
|---|---|
| `fecha`, `id` | Día de la corrida e identificador estable (`AAAA-MM-DD-xxxxxxxx`) |
| `titulo`, `clasificacion` | Los de la tarjeta publicada |
| `tipo` | `resultado`, `anuncio_evento`, `industria_polemica`, `software`, `obituario` u `otro` |
| `seccion` | `general`, `latam` o `tema` (tarjeta de tema caliente) |
| `salas` | Salas nombradas en las notas |
| `jugadores` | `[{"nombre", "pais"}]`. El país solo si una nota de la fuente lo vincula de forma explícita con esa persona («el argentino X», «Argentine pro X», «X (Argentina)», «X, de Brasil»). Si el país aparece sin ese vínculo, queda vacío con `pais_pendiente` (`valor` candidato y `fuente`); cuando una línea posterior trae a ese jugador con ese país explícito, se confirma (`pais` lleno y `pais_confirmado_por`: fecha e id del hecho). |
| `torneo`, `pais_evento` | Solo si están escritos en las notas |
| `temas_calientes` | Temas cuyas palabras clave aparecen en la tarjeta o sus notas |
| `fuentes` | `[{"nombre", "url", "clase"}]` |

**Historial**: para cargar una sola vez lo publicado desde el 21 sep 2026 (hace falta el modelo, porque las tarjetas viejas no tienen esos campos):

1. Abra **Actions** → **Cargar historial del registro** → **Run workflow** (solo tiene botón, no corre sola).
2. Usa la clave `ANTHROPIC_API_KEY` del repositorio, registra el costo en `data/costos.json` (`"tipo": "historial"`, unos US$ 0,28) y guarda en `main`.
3. Si el historial ya está cargado, no llama al modelo ni cambia nada. Si algún lote falló, al volver a correrlo carga solo lo que falta.

En una computadora con Python: `python -m mesa.historial_registro` informa el costo estimado sin llamar al modelo; con `--confirmar`, carga.

En el historial, el país de un jugador queda casi siempre pendiente: el resumen publicado no es texto de la fuente, y antes del 7 oct no se guardaba el titular original.

### Cambios en salas

Las salas vigiladas están en `config/salas_vigiladas.json` (se edita con el lápiz ✏️; cada sala tiene `alias` para otras formas de nombrarla; Ignition figura solo como «Ignition Poker», nunca «Ignition» suelto; KKPoker también se reconoce como «KK Poker» y Black Chip Poker como «BlackChip Poker»). Si una nota trae un cambio de una sala vigilada sobre bonos y promociones, rake y rakeback, HUD y software permitido, pagos y retiros, app y plataformas, licencia o países, o series y torneos insignia, se agrega a `data/registro/cambios_salas.jsonl` (`fecha`, `sala`, `tema`, `dato`, `fuente`).

- El `dato` debe estar copiado **tal cual** del texto de la nota (en su idioma) y la sala debe estar nombrada en esa nota; si no, se descarta y queda anotado en `controles`.
- Las promociones siguen fuera de las tarjetas. La selección las puede elegir en una sección aparte, «salas» (hasta `max_hechos_salas`, 6), que solo alimenta este registro.
- La página muestra la sección **Cambios en salas** con los últimos 30 días (`dias_cambios_salas_en_pagina`).

### Brief semanal

El flujo **Brief semanal** corre los **lunes a las 12:30 UTC** (y con el botón **Run workflow**, con una semana opcional `AAAA-Wnn`). Lee el registro de la semana anterior (lunes a domingo) y hace **una sola llamada** al modelo. Trae: temas de la semana, cambios en salas, jugadores y torneos latinos destacados, fuentes nuevas que rindieron e ideas de artículos.

- **Ideas de artículos** y **fuentes nuevas** las decide el programa con el registro. Es idea, con su motivo, un hecho o tema que en la semana tuvo 3 o más fuentes distintas, o apareció en 2 o más días (el mismo tema caliente, el mismo torneo o un título casi igual), o un tema caliente que siguió 2 semanas seguidas o más. Una fuente es nueva si aparece por primera vez en el registro esa semana. El modelo solo agrega una oración a cada idea.
- **Grupos**: dos hechos van juntos si comparten un tema caliente que agrupa, si su campo `torneo` es el mismo (sin distinguir mayúsculas ni tildes) o si tienen un título casi igual **y** el mismo campo `torneo` (los dos vacíos cuentan como iguales). Dos torneos distintos nunca se juntan por el título. Las tarjetas de tema caliente tienen por título el nombre del tema, así que no se agrupan por título.
- **Origen de cada tema**: se decide por el archivo, no por el nombre. Es manual si está en `config/temas_calientes.json` y automático si está en `data/temas_auto.json`. Un tema automático no agrupa ni da nombre a una idea si es **general** (su nombre es un juego, un formato, una base, una herramienta o una sala; ver «Temas demasiado generales») o si es **de jugador** (su nombre figura en el campo `jugadores` del registro).
- **Nombre de cada idea**: un tema manual conserva su nombre. Con un tema automático que agrupa, la idea se nombra por el torneo del registro (el más repetido) o, si es un solo hecho, por su título; sin torneo y con varios hechos, por el nombre del tema. Si el nombre resultante es el de un tema general o de jugador (el título de su tarjeta), se usa el torneo y, si no hay, no es idea.
- **Cambios en salas** del brief: las líneas de `data/registro/cambios_salas.jsonl` de esa semana, con el dato tal cual. Las escribe el programa, no el modelo, así que el encabezado («N cambios en salas») y la sección cuentan siempre lo mismo.
- **Lo que recibe el modelo**: por hecho, solo fecha, título, clasificación (si no es «confirmado») y los campos con dato (salas, jugadores, torneo, país del evento, temas calientes). Sin fuentes, tipo ni sección.
- **Reintento**: si la respuesta no es un JSON válido o la llamada falla, se reintenta **una vez**. Si la salida se cortó por el tope (`max_tokens_brief`, 2000), el reintento tiene el doble de tope, siempre que las dos llamadas juntas no pasen `max_costo_usd_por_corrida`. Si el reintento también falla, el brief sale solo con lo que arma el programa y la nota dice el motivo. Cada intento (tope, tokens de salida, si se cortó y el error) queda en `intentos` del JSON del brief y en el registro de la ejecución.
- Cada texto del modelo debe citar líneas del registro y se quitan las oraciones con datos que no figuren en ellas.
- La página principal tiene un enlace **Brief semanal** a `docs/semanal/`.
- Guarda `data/semanal/AAAA-Wnn.json` y `.md`, publica `docs/semanal/` (https://hoozh.github.io/mesa-caliente/semanal/) y abre el issue «Brief semanal AAAA-Wnn» con el texto (si ya existe, no abre otro). El costo queda en `data/costos.json` con `"tipo": "brief"`.

Las secciones nuevas se dibujan con plantillas aparte del diseño actual: `templates/secciones/` (con su propio `secciones.css`, que usa los colores de `templates/estilo.css`).

## Agregar o quitar una fuente

Todas las fuentes están en `config/fuentes.json`. Se puede editar desde GitHub mismo (abra el archivo y pulse el lápiz ✏️).

**Para agregar una fuente**, copie un bloque existente, péguelo dentro de la lista (cuidando las comas) y cambie:

- `nombre`: cómo aparecerá en la página.
- `url`: la dirección del RSS. Para encontrarla, pruebe agregando `/feed/` o `/rss/` al final del sitio. Si no hay RSS, ponga la página de noticias.
- `tipo`: `rss` si es un RSS, `html` si es una página de noticias.
- `idioma`: `es`, `en` o `pt`.
- `region`: `internacional`, `latam`, `argentina`, `espana` u otra.
- `clase`: `oficial` (organizador o circuito), `medio` (medio especializado) o `comunidad` (Reddit, foros). Lo que solo informa una fuente `comunidad` nunca se publica como CONFIRMADO.
- Opcionales: `max_titulares` (tope propio por corrida, en lugar de los 10 generales); `uso`: `descubrimiento` para una fuente de fuentes como Reddit (aporta pocas notas, también en temas calientes, y los sitios que comparten sus usuarios suman como menciones para las fuentes candidatas); `tematica`: `juego` para medios de juego en general (como GamblingNews), de los que solo entran las notas que hablan de poker.
- `estado`: `activa`. Deje `fallos_consecutivos` en `0` y `ultimo_ok` en `null`.

Ejemplo:

```json
{"nombre": "Nuevo Medio", "url": "https://nuevomedio.com/feed/", "portada": "https://nuevomedio.com/", "tipo": "rss", "idioma": "es", "region": "latam", "estado": "activa", "fallos_consecutivos": 0, "ultimo_ok": null}
```

Para páginas `html` se puede agregar `"incluir"` o `"excluir"` con un patrón de direcciones, para tomar solo las notas (ver los ejemplos de WSOP.com y Código Poker).

**Para quitar una fuente**, borre su bloque completo (y la coma sobrante).

**Para pausar una fuente a mano**, cambie su `estado` a `en_pausa`.

> Los sitios de GipsyTeam (gipsyteam.com, gipsyteam.com.br, gipsyteam.ru, latam.gipsyteam.com y cualquier subdominio) están prohibidos: el programa nunca los consulta, nunca los cita y nunca los propone como candidatos, aunque alguien los agregue a la lista.

---

## Temas calientes

Un **tema caliente** es una historia que se sigue de cerca, por ejemplo el caso Paul Gregg. Las notas que mencionan una de sus palabras clave entran siempre, van primero y no cuentan para los topes ni para los filtros. Cada día, todas sus novedades aparecen juntas en una sola tarjeta con la etiqueta **Tema caliente**. Arriba de la página, la sección **Temas en vigilancia** muestra los temas activos.

Hay dos clases de temas:
- **Manuales:** los elige usted, en `config/temas_calientes.json`.
- **Automáticos:** el programa los crea solo cuando un mismo hecho aparece en 3 o más medios distintos en los últimos 3 días. Se apagan solos tras 7 días sin novedades y se guardan en `data/temas_auto.json`.

### Temas demasiado generales

Un tema automático nunca se arma con un nombre de juego o formato (No-Limit Hold'em, PLO, MTT, Spin & Go…), de base de datos o herramienta (Hendon Mob, PokerCraft, SharkScope…) ni de sala. Las listas están en `config/temas_generales.json` (se editan con el lápiz ✏️; las salas son las de `config/salas_vigiladas.json` más `otras_salas`). Se comparan sin mayúsculas, tildes ni signos y como palabras completas.

- Esas palabras no se usan como palabras clave de un tema nuevo.
- En cada barrido, a los temas automáticos ya creados se les quitan esas palabras. Si el nombre del tema es general, o no le queda ninguna palabra, pasa a inactivo con el motivo en `excluido` y no se vuelve a activar. Sus tarjetas ya publicadas no cambian.
- Los temas de **jugadores** se siguen creando: agrupan las notas de esa persona en una tarjeta de la página. Solo quedan fuera de las ideas de artículos del brief.
- Los temas **manuales** no se tocan.

### Agregar, desactivar o quitar un tema con el botón (recomendado)

1. En GitHub, abra la pestaña **Actions** del repositorio.
2. A la izquierda, elija **Gestionar tema caliente**.
3. Pulse el botón **Run workflow**. Se abre un pequeño formulario:
   - **Acción:** elija `agregar`, `desactivar` o `quitar`.
   - **Nombre del tema:** por ejemplo `Caso Paul Gregg`.
   - **Palabras clave:** solo para agregar, separadas por coma. Por ejemplo: `Paul Gregg, MeshAgent, superuser`.
4. Pulse el botón verde **Run workflow**.
5. En uno o dos minutos el tema queda guardado y la página se actualiza.

Algunos detalles:
- Si agrega un tema que ya existe, se suman las palabras nuevas y el tema vuelve a quedar activo.
- **Desactivar** deja el tema guardado pero sin efecto; **quitar** lo borra.
- Si algo falla (por ejemplo, falta el nombre), el registro de esa ejecución dice el motivo.

### Editarlo a mano en la web de GitHub (alternativa)

1. Abra el archivo `config/temas_calientes.json` y pulse el lápiz ✏️ (Edit).
2. Cada tema es un bloque como este:
   ```json
   {
     "nombre": "Caso Paul Gregg (malware MeshAgent)",
     "palabras_clave": ["Paul Gregg", "MeshAgent", "superuser"],
     "alta": "2026-10-06",
     "estado": "activo"
   }
   ```
3. Para agregar un tema, copie un bloque, péguelo después del último (separado por una coma) y cambie los datos. Para desactivarlo, cambie `"activo"` por `"inactivo"`. Para quitarlo, borre el bloque completo y la coma sobrante.
4. Pulse **Commit changes** (abajo o arriba a la derecha) y confirme.
5. La sección **Temas en vigilancia** se actualiza en la próxima corrida. Si lo quiere ver antes, use el botón del punto anterior con la acción `agregar` y el mismo nombre.

## Avances de "día 1"

Las notas de avance de día 1 ("X lidera el día 1", "Day 1A", "chip leader tras el día 1") se descartan, salvo que sean de un torneo de `config/torneos_relevantes.json`. Ese archivo trae dos grupos:
- **Internacionales:** WSOP en todas sus variantes, EPT, WPT, Triton, WCOOP, SCOOP y PokerGO Tour.
- **Regionales:** CAP Circuito Argentino de Poker, LAPT y BSOP.

Para sumar un torneo, edite el archivo con el lápiz ✏️, copie un bloque y cambie el nombre y las claves (las palabras que aparecen en los titulares). El día 2 en adelante, las mesas finales, los resultados y los ganadores pasan siempre. Cada descarte queda anotado en el archivo del día, con el torneo y el motivo.

## Regla máxima: nunca inventar datos

Toda cifra, nombre, cargo, edad, nacionalidad, fecha, lugar, cita o hecho de una tarjeta debe estar escrito en el texto que se envió al modelo para esa tarjeta. El programa lo comprueba oración por oración:
- Lo que no puede rastrear, lo quita.
- Si falla el título o el "qué cambió", o si el resumen queda vacío, descarta la tarjeta.

Todo queda anotado en el campo `controles` del archivo de cada día. Para auditar, en `data/entradas/AAAA-MM-DD.json` se guarda, por nota, lo que se envió al modelo: fuente, dirección, titular y primera frase (hasta 200 caracteres).

## Cómo editar el diseño

El diseño está separado de la recolección: cambiar colores o letras nunca afecta a las noticias ni al historial. Todo se puede hacer desde GitHub, sin instalar nada: abra el archivo, pulse el lápiz ✏️, cambie el valor y pulse **Commit changes**.

Los colores se escriben como códigos hexadecimales, por ejemplo `#a8792f`. Para elegir uno, busque "selector de color" en internet, elija el tono y copie el código que empieza con `#`.

### Página actual (la que se publica todos los días)

- **Archivo que se edita:** `templates/estilo.css`. Todas las variables de color están en las primeras líneas, dentro de `:root`.
- **Modo oscuro:** más abajo, en el mismo archivo, los colores se repiten para el modo oscuro, en los dos bloques que empiezan con `@media (prefers-color-scheme: dark)` y `:root[data-theme="dark"]`. Si cambia un color y quiere que también cambie en modo oscuro, cámbielo en esos bloques.

| Variable | Qué colorea |
|---|---|
| `--bg` | Fondo de toda la página |
| `--surface` | Fondo de cada tarjeta |
| `--surface-2` | Fondo de la leyenda, de los títulos de cada día y de la lista de fuentes |
| `--ink` | Texto principal y titulares |
| `--ink-dim` | Textos secundarios: resúmenes, fechas, pie |
| `--line` | Bordes y líneas separadoras |
| `--accent` | Detalles de acento |
| `--accent-ink` | Enlaces "Leer nota", flechas y antetítulo |
| `--ok-bg`, `--ok-ink`, `--ok-dot` | Etiqueta CONFIRMADO: fondo, texto y punto |
| `--discuss-bg`, `--discuss-ink`, `--discuss-dot` | Etiqueta EN DISCUSIÓN: fondo, texto y punto |
| `--rumor-bg`, `--rumor-ink`, `--rumor-dot` | Etiqueta RUMOR: fondo, texto y punto |
| `--font-display` | Letra de los títulos |
| `--font-body` | Letra del texto |

**Cómo ver el cambio:** la página se vuelve a generar con cada corrida. Puede esperar a la corrida del día siguiente, o correr el flujo a mano (pestaña **Actions** → **Barrido diario** → **Run workflow**). Correrlo a mano también hace una consulta al modelo, de unos US$ 0,02.

Si quiere verlo al instante, haga el mismo cambio también en `docs/estilo.css`; GitHub Pages lo publica en 1 o 2 minutos. Ese archivo se reemplaza en cada corrida por una copia de `templates/estilo.css`, así que el cambio debe estar siempre en `templates/estilo.css`.

### Propuestas de diseño (pruebas)

- Propuesta A, editorial: `templates/propuestas/propuesta-a.css`. Se ve en https://hoozh.github.io/mesa-caliente/propuestas/propuesta-a.html
- Propuesta B, compacta: `templates/propuestas/propuesta-b.css`. Se ve en https://hoozh.github.io/mesa-caliente/propuestas/propuesta-b.html

Al principio de cada archivo hay un bloque `:root` donde cada variable tiene al lado una explicación de qué colorea. En ambas propuestas:

| Variable | Qué colorea |
|---|---|
| `--fondo` | Fondo de la página |
| `--superficie` | Fondo de las tarjetas o filas |
| `--tinta` | Texto principal y titulares |
| `--tinta-suave` | Fechas y resúmenes |
| `--acento` | Enlaces y botones |
| `--confirmado…`, `--discusion…`, `--rumor…` | Colores de cada clasificación |
| `--degradado-…` (A) o `--miniatura-…` (B) | Color que reemplaza a la imagen cuando no hay o no carga |
| `--latam…` | Sección "Escena argentina y latinoamericana" |

**Cómo ver el cambio:** las páginas de prueba usan una copia del CSS que está en `docs/propuestas/`. Para verlo al instante, haga el mismo cambio en `docs/propuestas/propuesta-a.css` (o `-b.css`); se publica en 1 o 2 minutos.

Quien tenga Python puede regenerar las propuestas con los datos del día. Esto copia los CSS de `templates/propuestas/` a `docs/propuestas/` y no toca la página oficial:

```bash
python scripts/probar_imagenes.py      # busca las imágenes de los últimos 2 días (no usa el modelo)
python scripts/generar_propuestas.py   # crea docs/propuestas/propuesta-a.html y propuesta-b.html
python scripts/verificar_propuestas.py # opcional (requiere Playwright): las abre en Chromium y revisa imágenes y filtros
```

**Consejo de legibilidad:** si cambia un color de texto o de fondo, compruebe el contraste con un verificador en línea ("contrast checker"). Debe dar al menos **4.5:1** para el texto normal.

## Cómo funciona por dentro

| Parte | Archivo |
|---|---|
| Fuentes y su salud | `config/fuentes.json` |
| Topes fijos y precios | `config/ajustes.json` |
| Un archivo por día | `data/dias/AAAA-MM-DD.json` |
| Direcciones ya vistas | `data/vistos.json` |
| Fuentes candidatas | `data/candidatas.json` |
| Tokens y costo por corrida (selección y redacción) | `data/costos.json` |
| Lo enviado al modelo, por nota (auditoría) | `data/entradas/AAAA-MM-DD.json` |
| Registro permanente y cambios en salas | `data/registro/hechos.jsonl` y `data/registro/cambios_salas.jsonl` |
| Salas vigiladas | `config/salas_vigiladas.json` |
| Brief semanal | `data/semanal/AAAA-Wnn.json` y `.md`, `docs/semanal/` |
| Plantillas de las secciones nuevas | `templates/secciones/` |
| Diseño de la página | `templates/index.html.j2` y `templates/estilo.css` |
| Página publicada | `docs/index.html` |

- **Salud de fuentes**: si una fuente falla 3 días seguidos (error, bloqueo, 403, sin contenido), pasa a `en_pausa`. Las pausadas se reintentan una vez por semana y vuelven a `activa` si responden. La página las lista en "Salud de fuentes" con el motivo.
- **Filtro por día**: cada corrida toma lo publicado desde la última corrida exitosa, con 3 horas de margen (`margen_horas`), y nunca mira más de 3 días hacia atrás (`dias_maximos_atras`). Si una fuente no trae fecha, o pone la misma a todas sus notas (como Poker.org), se usa el orden de la lista: se toma desde arriba hasta la primera nota ya vista. Una fuente nueva aporta como máximo 10 notas. Después de cada corrida exitosa, todo lo recogido (elegido o no) queda como visto; si la corrida falla, no se marca nada y la siguiente lo vuelve a intentar.
- **Topes fijos** (en `config/ajustes.json`): 10 titulares por fuente (Reddit, 3), 120 de la ventana más 40 pendientes en la selección, 20 artículos abiertos como máximo, 5500 tokens de salida en la redacción, 14 tarjetas generales y 6 latinas. El pie de la página muestra cuántos titulares se descartaron en la última corrida por fecha, por orden de la lista y por tope, con el detalle por fuente.
- **Artículos abiertos**: se abre el artículo de cada hecho elegido en la selección (y de las notas de temas calientes con titular insuficiente), como máximo 20 por corrida.
- **Candidatas**: el programa cuenta los dominios enlazados dentro de los artículos que abre y los que comparten los usuarios de las fuentes de descubrimiento (Reddit). Si un dominio aparece en al menos 3 artículos distintos en 14 días, no está en las fuentes y no es una red social, se agrega a "Fuentes candidatas". Nunca se agrega solo a la lista de fuentes y nunca se borra solo.
- **Robustez**: una corrida solo escribe el archivo de su propio día; nunca modifica días anteriores. Si el modelo falla, el día queda como "Corrida fallida" con el motivo y los titulares se vuelven a intentar al día siguiente.
- **Controles sobre el resumen**: el programa revisa lo que escribe el modelo. Conserva el premio que nombra la fuente (brazalete para la WSOP, anillo para el WSOP Circuit, trofeo), agrega la nacionalidad cuando el titular o la primera línea la indican y, en la escena latina, marca "[nacionalidad a confirmar]" si nadie la indica. Todo nombre de persona debe figurar en lo enviado al modelo: si el modelo agrega un nombre de pila, apellido o alias que no está, el programa lo quita, y si el nombre completo no figura, descarta la tarjeta. Además, el modelo recibe los títulos de las tarjetas de los últimos 5 días (`dias_titulos_previos` en `config/ajustes.json`) y no repite un hecho salvo que haya un desarrollo nuevo; en ese caso la tarjeta muestra "Qué cambió". Las tarjetas ya publicadas ese mismo día llegan al modelo con su resumen, y una "qué cambió" que no agrega nada nuevo se descarta.
- **Reglas de calidad** (`mesa/calidad.py`):
  - CONFIRMADO exige al menos una fuente oficial o un medio especializado; lo que se apoya solo en Reddit o foros queda EN DISCUSIÓN. Si una fuente no da la fecha, cuenta la fecha de la barrida. La hora se muestra solo cuando la fuente la da.
  - Cargos, posiciones, edades y nacionalidades de personas solo si figuran en el texto enviado al modelo; si no, se quitan.
  - Se descartan las notas sin relación con el poker, las puramente promocionales (satélites, promociones, ofertas, anuncios de garantizados) y las que no traen un dato concreto (un resultado sin el nombre del ganador, por ejemplo). Los titulares vagos se abren primero para buscar ese dato.
  - Se quitan los superlativos copiados de la fuente ("el más prestigioso del mundo", "espectacular").
  - "[nacionalidad a confirmar]" solo aparece junto al nombre de una persona (no junto a un torneo o una marca con sigla, como "Triton ONE") y nunca si la tarjeta o su fuente ya dicen de dónde es (por ejemplo, "el español").
  - Títulos en español con la jerga del poker y los nombres propios en inglés (score, runner-up, chip leader, bounty, Purple Jacket, Main Event).
  - Un hecho publicado en la sección general no se repite en la escena latina, aunque venga de otra fuente.
  - Las cifras se comparan por valor: "US$ 800.000" coincide con "$800K", "US$ 1 millón" con "$1,000,000" y "270.000" con "270 mil". El año en curso agregado al nombre de una temporada ("Fall 2026") no cuenta como dato inventado. Las traducciones habituales ("Damas" por "Ladies", "Jugador del Año" por "Player of the Year", "Gales" por "Wales") y los nombres con apóstrofo o guion ("King's", "Mix-Max") tampoco. Las abreviaturas ("St. Louis") no cortan las oraciones.
  - Si una fuente latinoamericana solo pone "$", el monto se publica como "$ N (moneda a confirmar)".

  Lo que el programa corrige o descarta queda anotado en el archivo del día (campo `controles`).
- **Diseño**: para cambiar el aspecto basta con editar `templates/`. La recolección no se toca.

### Comandos útiles (en una computadora con Python 3.10 o superior)

```bash
pip install -r requirements.txt
python -m pytest -q                         # pruebas (sin red ni API)
python -m mesa.corrida --solo-recoleccion   # prueba qué fuentes responden, sin guardar nada
python -m mesa.pagina                       # regenera docs/index.html con los datos actuales
python -m mesa.corrida                      # corrida completa (necesita ANTHROPIC_API_KEY)
```

El historial de la versión anterior (`mesa_caliente_historial.json`, 21 bloques y 159 tarjetas) ya está importado en `data/dias/`. El comando `python -m mesa.importar` no pisa días existentes.


## Editor de imágenes y videos: en pausa, pasa a SEI (26 nov 2026)

Hoozh decidió (26 nov) que el creador y editor de imágenes y videos se desarrolle aparte, como herramienta de SEI; Mesa Caliente la tomará cuando esté lista. Aquí no se sigue construyendo. Lo hecho ya está en `main` (PR #26 y #27, fusionados antes de la decisión) y funciona; no se quitó para no romper el administrador.

**Qué quedó hecho**
- Posteos de Instagram 4:5 y stories 9:16 en el navegador (canvas), con foto propia de fondo (zoom, encuadre, oscurecido) y descarga en PNG. Tres diseños: noticia, dato destacado, cita.
- Videos verticales 1080 × 1920 (`mesa/video.py`, flujo **Generar video**, `docs/video/reproductor.html`): guion por escenas (portada, texto, dato, cierre) que Claude escribe o corrige con un pedido de cambios, con cifras controladas contra la noticia; vista previa instantánea en el administrador; render con Chromium (30 cuadros por segundo) y ffmpeg; versiones guardadas en el repositorio privado (`videos/`).
- Voz en off con Piper (voces libres: `es_MX-claude-high`, `es_MX-ald-medium`, `es_AR-daniela-high`), música propia con fundido, videos propios de fondo por escena, formatos de video editables (`instagram/formatos.json`) y marcas intercambiables (`instagram/marcas.json`: colores, fuentes, logo, voz, cuentas).
- Biblioteca de fotos, videos y música propios en el repositorio privado (`instagram/`).

**Decisiones tomadas**
- Sin fotos de medios en redes (sin permiso); solo fotos y videos propios o con licencia, y música con licencia para redes.
- Marca de prueba ficticia (cuenta `thin.value`, antes de FELT) para no exponer a GipsyTeam; GipsyTeam será otra marca con su logo y colores.
- Claude escribe solo con datos de la noticia; cifras que no están se quitan con aviso. Un video cuesta unos US$ 0,01 por versión con Claude; renderizar es gratis.
- Todo lo de Instagram y videos vive en el repositorio privado `hoozh/mesa-caliente-privado`.

**Qué falta**
- Probar la voz en Actions (la descarga de voces no se pudo probar fuera de GitHub) y revisar la calidad de las voces libres.
- Publicación automática en Instagram (cuenta profesional, app de Meta, secreto en GitHub).
- Editor de imágenes más completo (capas, recortes, textos libres) y edición de video real (cortes, transiciones, subtítulos).
- Que Mesa Caliente use la herramienta de SEI cuando exista, en lugar de este prototipo.
