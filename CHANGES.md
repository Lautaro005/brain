# CHANGES

Registro de todos los cambios del proyecto, del más viejo al más nuevo. **Cada cambio nuevo se agrega al final**, con fecha, qué cambió, en qué archivos y por qué.

---

## 2026-09-26 — Construcción inicial según BUILD.md

**Qué se hizo**
- Scaffold completo: `pyproject.toml`, `.gitignore`, `start.sh`, `server.py` y el paquete `brain_mcp/` (`vault.py`, `embeddings.py`, `chroma_store.py`, `chunking.py`, `scrape.py`).
- Vault inicial: `vault/BRAIN.md` más `projects/`, `skills/` y `knowledge/sources/` con `.gitkeep`. `vault/` se inicializó como repo git propio.
- Las 11 tools de la sección 5 de BUILD.md.

**En qué se apartó de BUILD.md y por qué**
- **`mcp` 2.x**: la versión que se instaló (2.2.0) renombró `FastMCP` a `MCPServer`. `server.py` usa `from mcp.server.mcpserver import MCPServer`, y `pyproject.toml` fija `mcp[cli]>=2`.
- **Python 3.12** fijado en `.python-version`, porque el del sistema es 3.9. uv lo instala solo.
- **`[tool.uv] package = false`** en `pyproject.toml`: el proyecto no se instala como paquete, solo se usa su venv.
- **Git solo en `vault/`**, no en la raíz, para no tener un repo anidado dentro de otro.
- **Slug de las fuentes** = dominio y path "slugificados" (máximo 60 caracteres) más los primeros 6 caracteres del sha1 de la URL. Es determinístico, así que guardar de nuevo la misma URL actualiza el mismo `.md`. Antes de insertar se borran de Chroma los `chroma_ids` viejos.
- **Colección Chroma con distancia coseno** (`hnsw:space: cosine`). `search_knowledge` devuelve `score = 1 - distance`.
- **Seguridad de paths** en `vault.py`: rechaza paths vacíos, absolutos, con `..`, que apunten a `.git/`, o que después de resolver symlinks queden fuera de `vault/`.
- **Errores** devueltos como texto `"Error: ..."` en vez de excepciones. Si Ollama está caído, el mensaje es "Ollama no está corriendo…".

**Verificado**
- Cliente MCP real por stdio contra `./start.sh`: aparecen las 11 tools y responden. stdout queda limpio.
- Vault: write, append, replace, delete y sus commits funcionan. Se probó el rechazo de `../`, `/etc/passwd`, `.git/config` y de un symlink hacia `/tmp`.
- `save_url` con la página de Wikipedia sobre estoicismo: 16 chunks. Al guardarla de nuevo se actualizó y siguió en 16, sin duplicar. `search_knowledge` devolvió resultados relevantes. Después esa fuente de prueba se borró del vault y de Chroma.

## 2026-09-26 — Registro en clientes MCP

- **Claude Code**: `claude mcp add -s user brain -- <path absoluto de uv> run --directory <path del proyecto> python server.py`. Se usó scope `user` para que esté en todos los proyectos, y `uv` con path absoluto porque las apps no heredan el PATH del shell.
- **Claude Desktop**: se agregó `mcpServers.brain` a `claude_desktop_config.json`, con backup en `claude_desktop_config.json.bak-brain-mcp`.
- **Problema encontrado**: Claude Desktop reescribe ese archivo al cerrarse y borró la entrada. Solución: `register-desktop.sh`, que se corre con Claude cerrado. El script verifica que Claude no esté abierto, hace backup, agrega la entrada y vuelve a abrir la app. El usuario lo corrió y funcionó.
- `.DS_Store` agregado a `.gitignore` y a `vault/.gitignore`, para que el `git add -A` del vault no los commitee.

## 2026-09-26 — Vista de grafo de conexiones

**Archivos nuevos**: `brain_mcp/graph.py`, `brain_mcp/graph.html`, `graph_server.py`, `graph.sh`.

- `./graph.sh [puerto]` levanta un server HTTP de stdlib en `127.0.0.1:8765` y abre el navegador. Endpoints: `/`, `/api/graph` (nodos y links) y `/api/file?path=` (lee pasando por `vault.read_file`, con la misma validación de paths).
- **Relaciones que detecta `graph.py`**: `[[wikilinks]]`, links Markdown a `.md`, paths entre backticks que existen en el vault, `related:` y `tags:` del frontmatter, y la jerarquía de carpetas. Deja una sola línea por par de nodos, con prioridad link > related > mention > tag > folder.
- **UI** (d3 v7, marked y DOMPurify desde jsdelivr): filtros por tipo, búsqueda, panel lateral con conexiones y contenido renderizado, `[[links]]` clickeables, botón "Centrar", modo oscuro automático, y actualización cada 3 segundos si cambia el vault. El contenido se sanitiza con DOMPurify: se probó que un `<img onerror>` scrapeado queda neutralizado.
- El layout inicial se calcula de forma sincrónica (300 ticks) y se ajusta a la vista. Antes quedaba descentrado cuando la pestaña estaba en segundo plano, porque el navegador pausa la animación.
- Si el puerto está ocupado, el server sale con un mensaje claro. El 8799 lo usaba otra app en la Mac donde se desarrolló.
- **`server.py`**: se agregó a las `instructions` del server que el modelo use `[[nombre]]`, `tags` y `related` al escribir notas, para que el grafo muestre relaciones.

## 2026-09-26 — Documentación

- Se crearon `README.md` (resumen del proyecto, con instrucción de leer `CHANGES.md` y registrar ahí cada cambio) y este `CHANGES.md`.

## 2026-09-26 — Scraping con Playwright + Chroma en modo server + lock de git en el vault

**Qué se hizo**
- **Fallback a Playwright** (`brain_mcp/scrape.py`): si trafilatura no saca texto útil, la URL se renderiza en Chromium headless. Se usa `domcontentloaded`, después se espera `networkidle` hasta 15 s (si no llega, sigue igual), se toma `page.content()` y ese HTML renderizado se le pasa a `trafilatura.extract`. Si tampoco sale texto, se levanta `ScrapeError`. El resultado de `scrape()` suma el campo `rendered_js`.
- **Parámetro `render_js: bool = False`** en `scrape()` y en la tool `save_url`, para ir directo a Playwright. Cuando se usó Playwright, `save_url` lo indica en su respuesta ("…, renderizado con Playwright").
- **Un solo Chromium reusado**, lazy, que vive en un thread daemon dedicado con cola de trabajos. Se cierra prolijo con `atexit`: probado, no quedan procesos `headless_shell` huérfanos.
- **`playwright`** agregado a `pyproject.toml`. Instalación única: `uv run playwright install chromium`.
- **Chroma en modo server**: `chroma_server.sh` corre `uv run chroma run --path ./chroma_db --host 127.0.0.1 --port 8055`. `chroma_store.py` pasó a `chromadb.HttpClient(host="127.0.0.1", port=8055)` y mantiene la misma API pública (`get_collection`, `upsert`, `delete`, `query`).
- **`ChromaUnavailable`**, con el mismo patrón que `OllamaUnavailable`: "El server de Chroma no está corriendo (./chroma_server.sh) en 127.0.0.1:8055." `server.py` lo captura en `save_url` y `search_knowledge`. Si el server se cae a mitad de sesión, se resetea la colección cacheada y se reconecta en la próxima llamada.
- **Lock de git en el vault** (`brain_mcp/vault.py`): `_git_commit(message, rel_path)` corre dentro de un `fcntl.flock` sobre `vault/.brain-git.lock` (ignorado en `vault/.gitignore`) y commitea solo `rel_path` (`git add -A -- path` + `git commit -- path`).
- **Documentación**: BUILD.md (prerrequisitos, estructura, stack, pasos 5 y 6, tabla de tools y gotchas; se sacaron los dos puntos de la sección 9) y README.md.

**En qué se apartó del pedido / de BUILD.md y por qué**
- **El fallback se activa con menos de 30 palabras (`MIN_WORDS`), no solo con texto vacío.** Se probaron 6 sitios con JS (quotes.toscrape.com/js, excalidraw, tldraw, entre otros) y trafilatura nunca devolvió `None`: devuelve el esqueleto ("You need to enable JavaScript…", menú, footer) con 5 a 16 palabras. Con la regla literal, el fallback no se habría activado nunca. Si Playwright saca menos texto que trafilatura, se queda el de trafilatura.
- **El fallback también se activa si falla la descarga** (`fetch_url` devuelve `None`, por ejemplo un 403 anti-bot). Excalidraw le devuelve 403 a trafilatura y con Chromium real entra bien.
- **Si Playwright falla pero trafilatura ya había sacado algo de texto**, se usa ese texto (con warning en el log) en vez de devolver error. Con `render_js=True` el error de Playwright sí se propaga.
- **Thread daemon propio y no `ThreadPoolExecutor`**: la API sync de Playwright queda atada al thread que la creó, y MCPServer 2.x corre las tools sync con `anyio.to_thread.run_sync`, cada vez en un thread distinto. Hace falta un thread fijo. No se usa `ThreadPoolExecutor` porque `concurrent.futures` apaga sus executors antes de los handlers de `atexit` y no se podría cerrar Chromium (pasó en la primera versión: "cannot schedule new futures after shutdown").
- **Puerto 8055**: `lsof` mostró libres el 8001 y el 8055. Se eligió 8055 porque el rango 8000/8001 es el default de muchos servidores de desarrollo. Se puede cambiar con `BRAIN_CHROMA_PORT`, que leen tanto `chroma_server.sh` como `chroma_store.py`. El server escucha solo en `127.0.0.1`.
- **Embeddings calculados antes de la llamada HTTP** en `upsert()`: se pasan con `embeddings=` en vez de dejar que Chroma llame a la embedding function. Así, si Ollama está caído, sigue saliendo `OllamaUnavailable` y no se confunde con un error de Chroma.
- **Lock de git (no estaba pedido)**: la prueba de concurrencia mostró que el problema de dos procesos también existía en el git del vault. Stress test con 2 procesos × 8 escrituras simultáneas: **1 commit de 16** (todos los archivos en un commit con el mensaje de uno solo) más varios errores de `index.lock`. El rollback que promete BUILD.md quedaba roto. Con el lock: 16 commits de 16, cada uno con su archivo.

**Verificado**
- **Sitio server-rendered** (`quotes.toscrape.com`): 212 palabras en 0,7 s sin tocar Playwright (`rendered_js: False`), igual que antes.
- **Sitio con JS** (`quotes.toscrape.com/js/`): trafilatura sacó 6 palabras y Playwright 192. `render_js=True` sobre `/js/page/2/`: 382 palabras en 1,5 s, reusando el Chromium ya abierto (el log "Chromium headless iniciado" aparece una sola vez).
- **URL inexistente**: `ScrapeError` legible (`net::ERR_NAME_NOT_RESOLVED`).
- **Chroma apagado**: `save_url` y `search_knowledge` devuelven el error claro, y `save_url` no deja un `.md` a medio escribir en el vault.
- **Concurrencia real**: dos procesos de `server.py` por stdio (simulando Claude Code y Claude Desktop) arrancaron a la vez, con 2 `save_url` en paralelo cada uno (Wikipedia de estoicismo y epicureísmo, quotes y quotes/js, esta última por Playwright dentro del proceso MCP). Resultado: sin errores de lock ni de conexión, 35 chunks (16+1+17+1) y búsqueda OK desde los dos. Se repitió con las mismas URLs (updates concurrentes): siguieron siendo 35 chunks, sin duplicados, y un commit por archivo.
- **`curl http://127.0.0.1:8055/api/v2/heartbeat`** responde (es el chequeo que quedó documentado en BUILD.md).
- Las fuentes de prueba se borraron del vault y de Chroma (0 chunks). Quedan en el historial de git.

## 2026-09-26 — Dashboard unificado (`./brain.sh`)

**Qué se hizo**
- **Un solo comando, `./brain.sh`**, abre un dashboard en `http://127.0.0.1:8765` y reemplaza a `graph.sh`, `graph_server.py` y las terminales sueltas. Opciones: `--port`, `--no-autostart` y `--no-browser`.
- **Archivos nuevos**:
  - `dashboard.py`: server HTTP de stdlib; sirve las páginas, la API y las acciones.
  - `brain_mcp/services.py`: administrador de procesos.
  - `brain_mcp/stats.py`: estadísticas y chequeos de salud.
  - `brain_mcp/dashboard.html`: la UI.
- **Archivos borrados**: `graph_server.py` y `graph.sh`. Sus endpoints (`/api/graph`, `/api/file`) pasaron a `dashboard.py`, y `graph.html` se sirve en `/graph`, embebido en la pestaña Grafo.
- **Servicios con switch**: Chroma, Ollama e Inspector MCP. Cada uno corre como subproceso en su propio grupo de procesos, y su salida se guarda en memoria (últimas 500 líneas) para la pestaña Logs. Estados: Corriendo, Iniciando, Externo, Apagado y Error.
  - Si un servicio ya estaba corriendo por fuera (por ejemplo la app Ollama), aparece como "Externo" con el switch bloqueado, y el dashboard nunca lo mata.
  - Al arrancar, el dashboard prende Ollama y Chroma si no están corriendo. Con Ctrl+C o SIGTERM apaga solo lo que prendió él (SIGTERM al grupo, y SIGKILL si no responde en 6 s).
- **Pestaña Panel**:
  - Tarjetas de servicios con puerto, tiempo encendido y botones "Abrir" (el Inspector, con su token) y "Logs".
  - Métricas: archivos y palabras, proyectos, skills, fuentes, chunks en Chroma, conexiones y tags.
  - Gráficos: cambios por día en los últimos 30 días (con vista de tabla), fuentes por dominio (top 8) y operaciones del git (creados, actualizados, editados, agregados, borrados).
  - Salud del sistema: Ollama, modelo `nomic-embed-text`, Chroma, Chromium de Playwright y registro en Claude Code y Claude Desktop, cada uno con el comando para arreglarlo.
  - Últimos 12 commits del vault.
- **Otras pestañas**:
  - Grafo: el de antes, embebido.
  - Conocimiento: guardar URL (con opción de forzar render JS), búsqueda semántica con barra de score y tabla de fuentes. Usa las mismas funciones que las tools MCP de `server.py`.
  - Logs: salida en vivo por servicio.
- **Diseño**:
  - Tokens claros y oscuros, con selector de tema (sistema, claro, oscuro) que también se aplica al grafo embebido vía `?theme=`. Tipografías Inter y JetBrains Mono.
  - Gráficos en SVG a mano: una sola serie en el azul de la paleta de referencia, barras con el extremo de datos redondeado y apoyadas en la base, tooltips al pasar el mouse, grilla discreta. Los estados usan ícono y texto, nunca solo color.
  - Responsive: debajo de 760 px el menú lateral pasa arriba.

**En qué se apartó de BUILD.md / de lo anterior y por qué**
- **Seguridad**: el dashboard puede lanzar procesos y escribir en el vault, así que tiene dos defensas.
  - Rechaza todo pedido cuyo `Host` no sea `127.0.0.1:<puerto>` o `localhost:<puerto>`, contra DNS rebinding.
  - Los POST exigen el header `X-Brain: 1`. Un header propio obliga al navegador a hacer un preflight CORS que este server nunca aprueba, así que otra página abierta no puede disparar acciones.
- **Chroma lanzado con `RUST_LOG=warn`**: sin eso loguea una línea INFO por cada request, y como el panel consulta cada pocos segundos, los logs se llenaban de ruido. Además, el conteo de chunks se cachea 10 s y se invalida al guardar una URL.
- **URL del Inspector**: la versión actual imprime `http://127.0.0.1:6274?MCP_INSPECTOR_API_TOKEN=…`, no el `localhost:6274/?MCP_PROXY_AUTH_TOKEN=…` documentado en versiones anteriores. El regex acepta los dos formatos. Se lanza con `MCP_AUTO_OPEN_ENABLED=false` para que no abra su propia pestaña; se abre con el botón "Abrir".
- **Ejes con números redondos y pares** (`niceMax` con 1, 2, 4, 6, 8, 10 × 10ⁿ): son conteos, y la primera versión mostraba "12,5" en la línea del medio.
- **Los gráficos se redibujan al mostrar el Panel**: se dibujan con el ancho real del contenedor, y si se dibujaban con la pestaña oculta (ancho 0) quedaban escalados, con texto enorme.
- **Tradeoff**: si cerrás el dashboard, Chroma se apaga (si lo prendió él), y las tools `save_url` y `search_knowledge` de Claude devuelven "El server de Chroma no está corriendo…" hasta que lo vuelvas a abrir. Para un Chroma que sobreviva al dashboard, sigue existiendo `./chroma_server.sh` (el dashboard lo detecta como "Externo").

**Verificado**
- Arranque: prendió Chroma solo, detectó Ollama como "Externo" y las 6 comprobaciones de salud dieron OK.
- Desde la UI: guardar `quotes.toscrape.com/js/` (entró solo por Playwright), buscar ("thinking and changing the world" dio 62 %), ver la fuente en la tabla, y prender el Inspector con el switch (el link sale con el token). Se revisaron Panel, Grafo y Logs en claro y en oscuro.
- Seguridad: POST sin `X-Brain` da 403, `Host: evil.com` da 403, y `/api/file?path=../BUILD.md` es rechazado por la validación del vault.
- Ctrl+C: 8055, 6274 y 8765 quedan libres, sin procesos huérfanos, y Ollama (externo) sigue vivo.
- La fuente de prueba se borró del vault y de Chroma (0 chunks).

## 2026-09-26 — Perfil y memoria, ES/EN, historial sin git, repo listo para GitHub

**Qué se hizo**
- **Sidebar**: el texto "Tema: sistema" pasó a ser un botón con ícono (monitor, sol o luna según el tema), y al lado hay uno de idioma (globo + ES/EN). Ambos tienen tooltip y `aria-label`.
- **Traducción ES/EN de toda la interfaz**: diccionarios `I18N` en `dashboard.html` y `graph.html`; el dashboard le pasa el idioma al grafo con `?lang=`. El idioma por defecto es español y la elección queda guardada en `localStorage`.
  - Para poder traducir, la API ahora devuelve claves y datos en vez de textos: salud (`key` + `cmd`), operaciones (`key`) y errores de `save_url` y `search` (`code`: `bad_url`, `ollama`, `chroma`, `scrape`, `other`, más `detail`).
  - `server.py` separa `save_url_core()` (devuelve un dict), que usan tanto la tool como el dashboard.
- **Vista Perfil** (`brain_mcp/memory.py` + `/api/profile`, `/api/memory/*`):
  - Formulario "Sobre vos" (nombre, en una línea, sobre mí) que se guarda en `vault/profile.md`.
  - "Importar memoria" en 3 pasos: elegir el origen (Claude, ChatGPT, Gemini u Otro), copiar un prompt que le pide al chatbot su memoria en formato `## Categoría` / `- dato`, y pegar la respuesta o subir un `.txt`, `.md` o `.json`. Hay previsualización, donde se pueden sacar ítems antes de importar.
  - "Tu memoria": lista filtrable, con botón para borrar cada ítem.
- **Parser de memorias** (`memory.parse`): acepta encabezados markdown, líneas `**Etiqueta**` o `Etiqueta:`, viñetas `-`, `*`, `•` o numeradas, líneas planas y JSON (listas, dicts con `content`/`memory`/`text`/`fact`, categorías por clave). Quita prefijos de fecha tipo `[2025-03-02] -`, deduplica sin importar mayúsculas ni acentos, y descarta la línea de introducción del chatbot cuando termina en ":".
- **Memoria en el vault**: un archivo por categoría (`memory/<categoría>.md`, una viñeta por hecho) con `sources` (de qué chatbot vino) y `related`. Este último se calcula solo: si una memoria menciona por nombre un proyecto, skill o fuente del vault, la categoría queda relacionada con ese nodo.
- **Grafo**:
  - Tipos nuevos `profile` (rosa) y `memory` (verde azulado). El perfil muestra el nombre del usuario, cuelga de `BRAIN.md`, y cada categoría de memoria cuelga del perfil (tipo de relación `memory`).
  - Controles fijos abajo a la derecha: acercar, alejar y **volver al centro**. También tecla `0`, teclas `+`/`-` y doble click en el fondo. Se sacó el chip "Centrar" de la barra.
- **Tool nueva `add_memory(fact, category)`**, para que Claude guarde hechos nuevos del usuario. Las `instructions` del server ahora le piden leer `profile.md` y `memory/` y usar `add_memory`.
- **Historial sin git** (`brain_mcp/history.py`): SQLite en `data/history.sqlite3` (tabla `changes`: id, ts, op, path, before, after).
  - `vault.py` ya no usa git: cada operación registra el contenido anterior y el nuevo.
  - Tools nuevas `file_history(path)` y `restore_file(path, version_id)`. La restauración también queda en el historial, así que se puede deshacer, y recupera archivos borrados.
  - El panel toma de ahí la actividad, las operaciones y los últimos cambios.
- **Repo listo para GitHub**:
  - `.gitignore` excluye `vault/` y `data/`.
  - El vault se crea solo desde una plantilla (`vault.ensure_vault()`: `BRAIN.md` genérico + carpetas), que llaman `server.py` y `dashboard.py` al arrancar.
  - Chroma pasó de `./chroma_db` a `./data/chroma`.
  - `register-desktop.sh` calcula solo el path del proyecto y de `uv`, sin rutas personales.
  - Se inicializó git en la raíz, **sin commitear**: `git add --dry-run .` lista solo código y docs.
- **Datos borrados**: el vault anterior con su `.git` (el historial de commits de las pruebas), `chroma_db/` y el contexto personal. `BRAIN.md` ahora es una plantilla genérica. Se sacaron nombres, rutas `/Users/…` y referencias personales de BUILD.md, README.md, CHANGES.md y `server.py`.
- Se silenció el logger de `httpx` en `dashboard.py` y `server.py`, que escribía una línea por cada request a Chroma.

**En qué se apartó de BUILD.md y por qué**
- **Historial en SQLite, no en git**: BUILD.md pedía `git commit` automático en `vault/`. Pero un repo git anidado dentro del repo de la app rompe el push a GitHub (queda como submódulo sin URL) y además es el lugar donde viven los datos personales. SQLite da el mismo rollback, por archivo y con restauración explícita, sin depender de `git` instalado. Para concurrencia: un `flock` sobre `data/.vault.lock` hace atómico leer, escribir y registrar, y SQLite corre en WAL con `busy_timeout`.
- **Una categoría por archivo, no una memoria por archivo**: con cientos de memorias el grafo quedaría ilegible, y para el modelo es más útil `read_file("memory/trabajo.md")` que 40 archivos sueltos.
- **Importar con un prompt en lugar de leer exports propietarios**: ni ChatGPT ni Gemini exportan la memoria en un archivo estable, y los formatos cambian. Pedirle al propio chatbot la lista con un formato fijo funciona igual con Claude, ChatGPT, Gemini u otro. Para quien ya tenga un archivo, el parser acepta además texto libre y JSON.
- **Relaciones memoria → proyecto por coincidencia de nombre**, no por embeddings: es determinístico, no depende de que Ollama esté prendido y no agrega latencia al importar.
- **Mensajes de error de detalle**: los errores con código (`ollama`, `chroma`, `bad_url`) se muestran traducidos. El detalle técnico de un scrape fallido queda en el idioma original, porque viene de la excepción.

**Verificado**
- **Parser** con 4 formatos: markdown que responde al prompt (con intro y un duplicado), lista plana con prefijo de fecha, `**Etiqueta**` con numeradas, y JSON. Categorías, deduplicado y limpieza correctos.
- **API**: guardar perfil; importar 3 memorias; reimportar la misma (0 nuevas); `add_memory` por tool MCP. En el grafo: perfil → 2 categorías, `BRAIN.md` → perfil, y "Trabajo" relacionada sola con el proyecto `tienda-online`, que la memoria mencionaba.
- **Historial**: crear, editar y borrar dan versiones 6, 7 y 8; `restore_file` a la 6 recupera el archivo borrado con "versión 1"; una versión ajena y `../x` se rechazan. Concurrencia: 2 procesos × 10 appends simultáneos dan 20 líneas y 20 entradas de historial, sin pérdidas.
- **UI** (en otro puerto, porque había un dashboard viejo abierto en el 8765):
  - Perfil en ES y EN; importar desde la UI (origen Gemini, previsualizar, sacar un ítem con ×, importar) funciona.
  - Grafo: se arrastró fuera de la vista y el botón de centrar lo trajo de vuelta entero; el cambio de idioma llega al grafo (filtros, contador, tooltips).
  - El Panel muestra el KPI de memorias y la actividad desde el historial.
- **Server MCP por stdio**: 14 tools; `read_file("BRAIN.md")` devuelve la plantilla nueva.
- Los datos de prueba se borraron de nuevo: el vault quedó con solo la plantilla y `data/` no existe hasta el primer cambio.

## 2026-09-26 — Conectar agente, instalador de un comando y README para GitHub

**Qué se hizo**
- **`README.md` → `CLAUDE.md`** (con `git mv`): la guía técnica pasó a ser el contexto para agentes que trabajen en el repo, con un encabezado nuevo que apunta al README y a CHANGES.
- **`README.md` nuevo, para GitHub**: qué es, instalación de un comando, primeros pasos, cada pestaña del dashboard, tabla de agentes con sus archivos de config, arquitectura (diagrama mermaid), el flujo de `save_url` y del import de memoria, referencia de tools y del comando `brain`, privacidad y seguridad, solución de problemas, desinstalación y desarrollo.
- **Vista "Conectar agente"** (sidebar, `brain_mcp/agents.py`, `/api/agents`, `/api/agents/<key>/connect|disconnect`):
  - Pestaña **Conectar**: "Apps de escritorio" (Claude Desktop, ChatGPT), "Otros agentes e IAs" (Claude Code, Codex CLI, Cursor, VS Code/Copilot, Windsurf, Gemini CLI) y "Cualquier otro cliente MCP", con la config lista para copiar en JSON, TOML y como comando.
  - Pestaña **Mis conexiones**: los agentes conectados, su archivo de config, si apuntan a esta instalación o a otra carpeta (en ese caso se puede reconectar), y botón para desconectar.
  - Cada tarjeta muestra el estado (Conectado / No conectado / No instalado / Apunta a otra carpeta), la descripción, el path de config y, después de actuar, qué hacer (reiniciar la app, etc.). Todo traducido ES/EN.
- **`agents.py`**:
  - Escritura por tipo de archivo: JSON (`mcpServers`, o `servers` con `"type": "stdio"` para VS Code), TOML (`[mcp_servers.brain]` en `~/.codex/config.toml`) y CLI (`claude mcp add/remove -s user`).
  - Hace backup `.bak-brain`, conserva el resto del archivo y valida el TOML antes de escribirlo.
  - Detecta si el cliente está instalado (app en /Applications, CLI en el PATH o config existente) y si la app está abierta.
- **Salud del sistema**: los chequeos "Registrado en Claude Code/Desktop" se reemplazaron por "Al menos un agente conectado", calculado con `agents.py`.
- **Instalador `install.sh`** (`curl -fsSL https://raw.githubusercontent.com/Lautaro005/brain/main/install.sh | bash`):
  - Instala uv si falta, clona en `~/.brain` (o `git pull` si ya existe), corre `uv sync` e instala Chromium.
  - Instala Ollama con Homebrew si falta, levanta Ollama temporalmente para bajar `nomic-embed-text` si no está, y crea `~/.local/bin/brain`, agregándolo al PATH en `~/.zshrc` si hace falta.
  - Es idempotente. Variables: `BRAIN_HOME`, `BRAIN_REPO`, `BRAIN_BRANCH`, `BRAIN_BIN`.
- **`brain.sh` con subcomandos**: `update` (git pull + uv sync), `path`, `uninstall` (saca solo el comando generado por el instalador y avisa que los datos siguen en la carpeta) y `help`. Sin argumento, o con flags, abre el dashboard. Busca uv también en `~/.local/bin`, porque el wrapper puede correr con un PATH mínimo.

**En qué se apartó y por qué**
- **ChatGPT se conecta por `~/.codex/config.toml`**, no por un archivo propio: la documentación de OpenAI indica que la app de escritorio solo usa servers MCP locales (stdio) en los modos Codex y ChatGPT Work, y que comparte esa config con Codex CLI. En el chat común de ChatGPT un server local no funciona sin un túnel; la UI lo aclara en vez de prometer algo que no anda.
- **Claude Desktop con la app abierta**: como reescribe su config al salir, el dashboard pide confirmación, la cierra con `osascript`, espera a que termine, escribe y la vuelve a abrir. La confirmación avisa que, si brain corre desde la terminal de Claude, se corta.
- **Claude Code usa su CLI** en vez de editar `~/.claude.json` directamente: ese archivo guarda mucho más que los servers MCP y lo maneja el propio CLI.
- **URL del repo sin `.git`** (`https://github.com/Lautaro005/brain`), a pedido del usuario. `git clone` funciona igual.
- **`uninstall` no borra la carpeta**: ahí viven `vault/` y `data/`. Borrar datos del usuario tiene que ser un paso explícito (`rm -rf ~/.brain`), que se indica.

**Verificado**
- **`agents.py` contra un HOME falso** (sin tocar las configs reales): conectar ChatGPT, Cursor y Gemini; Codex figura conectado por compartir el TOML; se conservan las otras entradas (`otro`, `profiles`, `model`, `theme`); un `mcp.json` de VS Code con comentarios devuelve `bad_config` sin escribir nada; desconectar deja los archivos como estaban; se generan los backups.
- **Instalador** con un remoto local (`BRAIN_REPO=file://…`), en una carpeta y un bin temporales: instala, `brain help` y `brain path` funcionan, el dashboard instalado responde, detecta 8 agentes, la config manual apunta a la carpeta de la instalación y el vault se crea desde la plantilla. `brain update` trae un commit nuevo, reinstalar encima actualiza sin error, y `brain uninstall` saca solo el comando.
- **UI "Conectar agente"** contra las configs reales, en modo solo lectura: Claude Desktop y Claude Code aparecen conectados ("apuntan a esta instalación"), ChatGPT instalado sin conectar, Cursor/Windsurf/Gemini no instalados. "Mis conexiones" lista los 2. La config manual se ve correcta.
- **No probado en vivo**: conectar Claude Desktop con la app abierta (cierre y reapertura), porque cerraría la app donde se estaba trabajando. La lógica usa `osascript quit` + `pgrep`, igual que la detección que sí se probó.

## 2026-09-26 — README en inglés, licencia MIT, apps con formulario "Add MCP server" y landing page

**Qué se hizo**
- **`README.md` traducido al inglés** (es la cara del repo en GitHub). Suma: link a la web, la sección "Apps with an 'Add MCP server' form", una fila de troubleshooting para el `403`, la sección License, y la aclaración de que las docs internas siguen en español.
- **`LICENSE`: MIT**, a nombre de Lautaro Silva, 2026. Es la licencia más usada en open source y permite usar, modificar y redistribuir manteniendo el aviso de copyright.
- **Apps con formulario "Add MCP server"** ("Run a command" / "Connect to a URL"): el usuario probó "Connect to a URL" con la dirección del dashboard y recibió `403`. brain es un server stdio y no expone una URL MCP; el dashboard rechaza cualquier POST sin su header propio, que es lo esperado. `agents.manual_snippets()` suma `form` (nombre, comando y argumentos uno por línea), y la vista "Conectar agente" muestra esos valores campo por campo, con botón de copiar y la indicación de usar "Run a command". Traducido ES/EN.
- **Landing page `docs/index.html`**: un solo HTML sin build, blanco y negro, EN/ES (se detecta del navegador y queda guardado), servido por GitHub Pages desde `main /docs` (Pages activado con `gh api`: https://lautaro005.github.io/brain/). `docs/.nojekyll` hace que se sirva sin Jekyll.
  - Dirección: fichero Zettelkasten. Fichas tipeadas con numeración de referencia (1, 1a, 3.1…); cada agente es una ficha que apunta a la ficha 1, la memoria.
  - Hero: comando de instalación copiable y una disposición de fichas donde se entinta, por turnos o al pasar el mouse, la referencia de cada agente y las memorias que lee.
  - Secciones: por qué (memorias aisladas vs compartida), qué hay en el fichero (pestañas con perfil, memoria, notas, páginas guardadas e historial), tres pasos, catálogo de agentes, mockup del dashboard, privacidad ("Reglas del fichero") y cierre con la instalación.
  - Todo el producto está recreado en HTML/SVG, sin imágenes. Las demos (Ana Ruiz, tienda online) están marcadas como ejemplo.
- **`PRODUCT.md`** (contexto de producto para el skill de diseño) y el brief de la superficie en `.impeccable/surfaces/`. `.gitignore` excluye las capturas y el trabajo temporal de `.impeccable/`.

**Cómo se diseñó**
- **Skill impeccable, en modo code-led** (no hay generación de imágenes). Público y tipo de visual se decidieron con el usuario. La dirección se sorteó con `concept-seed` (seed f9010b46) y el usuario eligió el "Fichero de notas" (la elección propia del skill) por sobre la asignada ("láminas de tinta" de Cajal).
- **Detector**: se corrigieron sombras de borde fino con blur ancho y textos de menos de 11 px. El resto fueron falsos positivos del análisis estático.
- **Revisión final** con el revisor independiente (disposición `fix`, 8 correcciones), aplicadas en una sola tanda:
  - líneas de referencia también en celular;
  - pestañas de ficha en el menú, la activa según la sección;
  - fichas divisorias con número en cada sección;
  - grafo propio para pantallas angostas;
  - pestañas del fichero como divisorias escalonadas;
  - marca de lápiz con tilde en lugar de bloques negros;
  - Courier solo para texto tipeado;
  - privacidad como ficha tipeada y demos marcadas como ejemplo.

- **Segunda ronda del revisor**: las 8 correcciones quedaron resueltas y aparecieron 2 regresiones, que se corrigieron: en celular la leyenda "sample memory" quedaba tachada por una línea de referencia (ahora va arriba de la ficha), y al menú le faltaba la pestaña 6 (Dashboard). Con eso se cerraron las dos rondas del presupuesto de revisión.
- **`DESIGN.md` y `.impeccable/design.json`**, escritos por el documentador del skill a partir de la página construida: paleta monocromo, rampa tipográfica, fichas, sellos, pestañas y reglas (Ink-Only, Pencil Floor, Typed-Only-When-Typed…). El dashboard de la app queda fuera de ese sistema.

**Verificado**
- **Capturas de página completa** a 1440 y 390 px (Playwright): sin desborde horizontal; el cambio EN/ES funciona en todas las secciones; el hero entinta referencias y memorias.
- **Pages** responde el alta con `html_url` https://lautaro005.github.io/brain/, fuente `main /docs`. Publica después del push.

## 2026-09-26 — Conexiones (brain como cliente MCP, con Composio opcional), dashboard con el estilo de la landing y rutas por instalación

**Qué se hizo**
- **Conexiones** (`brain_mcp/connectors.py`, vista "Conexiones" en el sidebar, endpoints `/api/connections*` y `/api/composio/*`):
  - brain ahora también es cliente MCP. Se conecta a otros servers MCP y re-expone sus tools a todos los agentes conectados, con el prefijo de la conexión (`<prefijo>__<tool>`).
  - Tres tipos: **comando local** (stdio; los tokens quedan en la máquina), **URL** (server remoto, con headers) y **Composio** (opcional).
  - Cada conexión tiene dos switches, **Activa** y **Guardar en memoria**, más los botones "Actualizar tools", "Editar" y "Eliminar".
  - `server.py` pasa a usar `BrainServer`, una subclase de `MCPServer` que sobrescribe `list_tools`/`call_tool`. Las tools proxeadas se leen en cada pedido, así que desactivar una conexión la saca de los agentes sin reiniciar; llamarla desactivada devuelve un error claro.
  - Tools nuevas: `list_connections` y `refresh_connectors`.
- **Auto-captura**: el resultado de cada tool proxeada se guarda en `vault/knowledge/connections/<conexión>/<tool>-<fecha>-<hash>.md` (o `knowledge/composio/<app>/…` para Composio), con frontmatter (`tool`, `connection`, `args`, `fetched_at`, `chroma_ids`, `indexed`), y se indexa en Chroma con `source_md_path`. Queda buscable con `search_knowledge` y aparece en el grafo. Corre en un thread para no trabar el event loop y nunca rompe la llamada: sin Chroma u Ollama, el `.md` se guarda igual con `indexed: false`.
- **Secretos**: los valores de env y headers, la API key y el user_id de Composio van a `ROOT/.env` (permisos 600, en `.gitignore`), y la config guarda solo referencias `$env:CLAVE`. El dashboard nunca devuelve secretos: muestra qué claves están cargadas y la URL con los parámetros enmascarados. Al editar, un valor vacío conserva el guardado; al borrar una conexión, se limpian sus secretos. La lista de conexiones está en `data/connections.json` y el caché de tools en `data/connections_tools.json`.
- **Composio (opcional)**: se carga la API key y el user ID, "Elegir apps" lista las auth configs (`GET /api/v3.1/auth_configs`) y "Crear conexión" crea el server MCP (`POST /api/v3.1/mcp/servers` con `auth_config_ids`). Después arma la URL con `user_id` y la guarda como conexión `composio` con el header `x-api-key`.
- **Dashboard con el sistema de la landing**, en versión de trabajo:
  - Monocromo, Archivo + Courier Prime, esquinas de 3–4 px, encabezados de tarjeta con regla de tinta y títulos en Courier caps, estados como sellos, switches y navegación activa en tinta, KPIs en Archivo condensado y logo de ficha.
  - Tema oscuro que invierte tinta y papel. Rojo solo para errores y acciones destructivas.
  - Grafo monocromo: cada tipo de nodo se distingue por relleno, contorno y trazo (perfil con anillo grueso, memoria hueca, fuentes punteadas…).
  - DESIGN.md amplía su alcance al dashboard.
- **Rutas por instalación**: los valores de "Conectar agente" (comando `uv`, `--directory`) siempre se calcularon en cada Mac a partir de la carpeta instalada y del `uv` del usuario. Ahora la vista lo dice explícitamente y muestra la carpeta de esta instalación (`install_path`, con `~`).
- La métrica "Conexiones" del Panel pasó a llamarse "Enlaces" (cuenta enlaces del grafo) para no confundirse con la vista nueva.
- `httpx` agregado a `pyproject.toml`, porque la API de Composio lo usa directamente.

**En qué se apartó del pedido y por qué**
- **Composio no se puede hostear local** en sus planes self-serve: guarda los tokens OAuth de las cuentas conectadas en su nube, y la versión self-hosted es una oferta paga para empresas, sin código abierto. La spec que pasó el usuario usaba igualmente `backend.composio.dev`. Con el acuerdo del usuario se implementó un **hub local** (conexiones por comando local, con tokens en la máquina) donde Composio es un tipo de conexión opcional, y la UI y el README avisan dónde quedan sus tokens.
- **Una sesión por llamada** en lugar de sesiones persistentes: es más simple y robusto con varios procesos de `server.py` (uno por agente). El costo es que un server stdio se relanza en cada llamada.
- **El grafo no usa color**, ni siquiera por tipo de nodo, para respetar la regla Ink-Only del sistema; lo reemplazan relleno, contorno y trazo.

**Verificado**
- **Server MCP de prueba por stdio** (vault, `data/` y `.env` temporales):
  - alta con un secreto: queda solo en `.env` (600), nunca en la config;
  - descubrimiento de 2 tools, que aparecen como `mail__fetch_emails` y `mail__send_email` en `list_tools` de brain;
  - llamada proxeada con el resultado real, auto-captura en `knowledge/connections/mail/…md`, y `search_knowledge` la encuentra;
  - desactivada: desaparece de la lista y llamarla da error;
  - borrada: el secreto sale del `.env`.
- **El mismo server por HTTP** (`run_streamable_http_async`) con header `Authorization`: descubre, llama y muestra la URL enmascarada.
- **UI con Playwright**: alta desde la API y tarjeta con tools; el switch "Activa" apaga y atenúa la tarjeta; "Editar" precarga las claves sin valores y muestra "Cancelar"; "Elegir apps" sin API key da el error claro; "Eliminar" borra. Capturas del Panel, Conexiones, Conectar agente y Grafo en claro y oscuro, y de Conexiones a 390 px sin desborde.
- **Server real por stdio**: 16 tools, con `list_connections` y `refresh_connectors`.
- **No probado en vivo**: el provisioning contra la API real de Composio, porque no hay API key en esta máquina. El código sigue la documentación de `/api/v3.1/auth_configs` y `/api/v3.1/mcp/servers` y maneja los errores HTTP con mensajes claros.

## 2026-09-26 — Composio con consumer keys (`ck_`), errores HTTP legibles y release v0.01.0

**Qué se hizo**
- **Soporte de consumer keys de Composio** (`ck_…`): el usuario cargó una y recibió `401 Invalid API key`, porque el código mandaba cualquier key como `x-api-key` a la API de desarrollador (`backend.composio.dev/api/v3.1`), que solo acepta keys de proyecto (`ak_…`).
  - Ahora `composio_configure()` detecta el tipo por el prefijo. Con `ck_` crea directamente la conexión `composio` contra `https://connect.composio.dev/mcp` con el header `x-consumer-api-key`: no hace falta user ID ni elegir apps, porque vienen las que el usuario vinculó en Composio.
  - Con `ak_` sigue el flujo anterior (auth configs + `POST /api/v3.1/mcp/servers` con `x-api-key`).
  - `_composio()` rechaza una consumer key con `composio_consumer_key` y un mensaje claro, en vez de dejar que la API devuelva 401.
- **Dashboard (Composio)**: "Guardar y conectar" con una `ck_` conecta y descubre las tools en un paso. "Elegir apps" se oculta con consumer keys. Hay un botón nuevo "Desconectar" (con confirmación) que borra la conexión y la key/user ID del `.env`, más un texto que explica los dos tipos de key. Todo en ES/EN. Endpoint nuevo: `POST /api/composio/disconnect`.
- **Errores de conexión legibles**: el cliente MCP solo devolvía "Server returned an error response", sin el status HTTP. Si falla una conexión por URL, `_http_probe()` repite el `initialize` a mano y muestra, por ejemplo, `HTTP 401 de connect.composio.dev: {…}`.
- **`.env` vacío**: a pedido del usuario se borraron del `.env` la API key y el user ID que había cargado para probar; quedó solo el comentario de cabecera. El archivo sigue en `.gitignore` y nunca se subió.
- **Release `v0.01.0`** en GitHub, con el número exacto que pidió el usuario.
- README (Composio, troubleshooting del 401) y CLAUDE.md actualizados.

**Verificado**
- Con una `ck_` falsa, en carpetas temporales:
  - la conexión se crea con la URL `connect.composio.dev/mcp` y el header `x-consumer-api-key`, y la key no queda en la config;
  - la API de desarrollador se rechaza con `composio_consumer_key`;
  - el descubrimiento contra el endpoint real devuelve un error legible (`HTTP 401 de connect.composio.dev: {"error":"Authorization required",…}`);
  - "Desconectar" deja el `.env` vacío y sin conexiones.
- No se probó con una key real válida, porque no hay ninguna en esta máquina.

## 2026-09-27 — Ajustes con colores del grafo, sidebar plegable, "Mis conexiones" con apps por formulario, Chat con Ollama, widget en la landing y licencia sin reventa

**Qué se hizo**
- **Ajustes (colores del grafo)** (`dashboard.html`, `graph.html`): ícono de engranaje al final de la fila de tema e idioma. Abre un modal con un selector de color por tipo de nodo (Brain, Perfil, Memoria, Proyectos, Skills, Fuentes, Notas, Carpetas, Tags), un botón "Usar colores distintos" (paleta predefinida) y "Volver a blanco y negro". Se guarda en localStorage (`brain-graph-colors`). El grafo lo lee al cargar y escucha el evento `storage`, así el cambio se ve al instante sin recargar. Los tipos huecos (perfil, memoria, tags) llevan un relleno suave del color para no perder la diferencia de forma.
- **Sidebar plegable** (`dashboard.html`): botón en la fila del logo, entre el ícono y el nombre, como pidió el usuario. Plegado, el sidebar queda en un riel de 64 px con los íconos de cada vista (con tooltip), y los botones de tema, idioma y ajustes. El estado se recuerda (`brain-side-min`). En celular no aplica: ahí el menú ya va arriba.
- **"Mis conexiones" muestra las apps agregadas por formulario** (`brain_mcp/clients.py` nuevo, `server.py`, `dashboard.py`, `stats.py`):
  - Antes solo listaba los agentes cuya config lee `agents.py`. Las apps con formulario "Add MCP server" guardan la config donde quieren y nunca aparecían.
  - Ahora `BrainServer` anota el `clientInfo` (nombre y versión) que manda cada cliente en el handshake MCP, en `data/clients.json`, con la fecha del último uso. Cualquier app que use brain aparece sola.
  - Si el nombre corresponde a un agente conocido (claude-code, claude-ai, cursor…), se muestra con su nombre y se suma a su fila.
  - Card nueva "¿Lo agregaste en otra app?" para anotar una app a mano antes de usarla. Botón "Quitar de la lista" (no toca la app; si vuelve a usar brain, reaparece).
  - El chequeo de salud "Al menos un agente conectado" cuenta también los detectados y los anotados.
  - Endpoints: `GET /api/agents` suma `mine`; `POST /api/clients/add` y `/api/clients/remove`.
- **Chat** (`brain_mcp/chat.py` y `brain_mcp/chat.html` nuevos, vista "Chat" en el sidebar, página `/chat`):
  - Habla con un modelo de chat de Ollama por `/api/chat` con streaming. El system prompt incluye `profile.md`, todas las memorias (hasta ~12k caracteres), `BRAIN.md` y los fragmentos de chats anteriores más parecidos a la pregunta.
  - Recibe las mismas tools MCP que los agentes (`server.mcp.list_tools()`/`call_tool()`, incluidas las de conexiones), así puede consultar, agregar, modificar y borrar notas, guardar memorias, buscar y guardar URLs. Cada acción aparece como un chip con su estado. Todo queda en el historial de versiones. Hasta 6 vueltas de tools por respuesta.
  - Si el modelo no soporta tools, reintenta sin ellas y avisa.
  - Selector con los modelos instalados (sin los de embeddings). Si no hay ninguno, botón "Descargar llama3.2" (`/api/pull`) y el comando para la terminal.
  - **Historial en ChromaDB**, colección `chats`: un registro `<id>:meta` con título y fechas, y uno por mensaje (`<id>:00000`…) con su embedding. Lista con búsqueda por título, abrir y borrar. Sin Chroma el chat funciona igual y avisa que no se guarda. Si la respuesta falla sin generar nada, no se guarda el mensaje suelto; si el usuario corta la respuesta, se guarda lo parcial.
  - **Ventana flotante**: botón "Ventana flotante". En Chrome, Edge y Arc usa Document Picture-in-Picture (queda arriba de todas las apps). En Safari y Firefox abre una ventana emergente común (`/chat?mode=pop`, con el historial como panel lateral).
  - Endpoints: `GET /api/chat/models|list|get`, `POST /api/chat/send` (NDJSON), `/api/chat/delete` y `/api/chat/pull`. Todos pasan por la misma validación de Host y de `X-Brain` que el resto.
  - `chroma_store.py`: `get_collection(name)` y `call(fn, name)` ahora sirven para cualquier colección (antes solo "sources").
- **Landing** (`docs/index.html`): el script del widget de DokBot antes de `</body>`, con el `data-bot-id` que pasó el usuario. El Dashboard de la landing menciona el chat (texto, mock del sidebar y sello "Chat local"), en EN y ES.
- **Licencia** (`LICENSE`): de MIT a **MIT + Commons Clause**. Se puede usar, modificar y compartir gratis, también en el trabajo, pero no vender: no se puede cobrar por un producto o servicio (incluidos hosting, soporte o consultoría) cuyo valor venga entera o sustancialmente de brain. README, PRODUCT.md, CLAUDE.md y la landing (EN/ES) pasaron de "open source · MIT" a "source available" / "código a la vista".
- README: sección de la pestaña Chat, "Mis conexiones", Ajustes, sidebar plegable y dos filas nuevas de troubleshooting del chat.

**En qué se apartó del pedido y por qué**
- **Licencia**: se eligió Commons Clause sobre MIT y no una licencia "no comercial" como PolyForm Noncommercial. El pedido era que no se pueda vender la herramienta, y PolyForm también prohíbe usarla en un trabajo pago, cosa que el pedido no incluía. Las versiones publicadas antes (por ejemplo `v0.01.0`) siguen bajo MIT para quien ya las tenga: una licencia no se puede revocar hacia atrás.
- **Detección de apps por formulario**: no hay forma de leer la config de cualquier app. Por eso se detectan por uso (handshake MCP) y aparecen la primera vez que usan brain, no apenas se guarda el formulario. Para ese hueco existe la opción de anotarlas a mano.
- **Modelo del chat**: no se fija ninguno, porque depende de lo que el usuario tenga instalado. Se sugiere `llama3.2` (liviano y con soporte de tools).
- **Registro en el vault del usuario**: el pedido incluía anotar los cambios en el conector `brain` (proyecto brain). Esta sesión corre en la nube sin acceso al vault local ni a ese conector, así que queda para hacerlo desde un agente conectado.

**Verificado**
- **Detección de clientes**: con clientes MCP reales por stdio (`ClientSession` con `client_info` "LM Studio" y "claude-code"), `data/clients.json` registró ambos. `/api/agents` los devuelve en `mine` ("Claude Code" con su nombre conocido), junto con uno anotado a mano.
- **Chat** contra un Ollama falso (mismo protocolo NDJSON de `/api/chat`, `/api/tags` y `/api/embeddings`) y un Chroma real:
  - el system prompt trae el perfil, la memoria y, en un chat nuevo, fragmentos de chats anteriores;
  - un tool call `add_memory` se ejecutó y escribió `memory/preferencias.md`;
  - continuar un chat manda el historial;
  - un modelo sin tools cae al modo sin tools con aviso;
  - un modelo inexistente da `no_model` y no deja un chat vacío;
  - listar, abrir y borrar funcionan;
  - con Chroma apagado responde igual con `saved: false`.
- **UI con Playwright**, sin errores de consola: sidebar desplegado y plegado; modal de ajustes; "Usar colores distintos" cambia el relleno del nodo Brain del grafo en vivo (`#e11d48`); "Mis conexiones" con detectados y manuales; chat con streaming y chip de tool; cambio a EN y a tema oscuro propagado al iframe del chat; modo `pop` a 440 px; dashboard a 390 px sin desborde horizontal.
- **Landing** a 1440 y 390 px: sin desborde y con el script de DokBot presente.
- **No probado**: un modelo real de Ollama (no hay Ollama en esta máquina) y la ventana Picture-in-Picture en un Chrome con interfaz, porque Playwright headless no la abre. El código cae a `window.open` si la API falla.

## 2026-09-27 — Release v0.02.0 (borrador de notas)

**Qué se hizo**
- Se escribieron las notas del release **`v0.02.0`**, con el mismo formato que `v0.01.0`: instalación, novedades (Chat, Ajustes con colores del grafo, sidebar plegable, apps por formulario en "Mis conexiones", widget en la web) y el cambio de licencia a MIT + Commons Clause, aclarando que `v0.01.0` y anteriores siguen bajo MIT. El release apunta a `main`, así que el tag se crea al publicarlo, después de mergear el PR.

**En qué se apartó del pedido y por qué**
- El pedido era dejar el release como borrador en GitHub, pero la API respondió "Creating, editing, or deleting releases is not permitted for this session type". Por eso las notas quedaron listas para pegar y el borrador lo crea el usuario en GitHub (Releases → Draft a new release, tag `v0.02.0` sobre `main`).

## 2026-09-27 — v0.02.1: perfil que no cargaba, frontmatter validado, tools del chat para cualquier modelo y chat rediseñado

**Qué se hizo**
- **Perfil que no cargaba ("list index out of range")** (`memory.py`): `get_profile()` suponía que el cuerpo de `profile.md` era siempre "# Nombre", una línea en blanco y el "Sobre mí". Si un agente reescribía el archivo sin esa línea (o solo con el título), `split("\n", 2)[2]` rompía. Eso tiraba abajo `/api/profile` (el Perfil y las memorias no cargaban) y el contexto del chat. Ahora saca el título sin asumir cuántas líneas hay.
- **Frontmatter inválido** (`vault.py`, más los lectores en `graph.py`, `stats.py`, `memory.py`, `server.py` y `dashboard.py`):
  - En los logs aparecía `yaml.scanner.ScannerError: mapping values are not allowed` en `/api/file`: un agente había escrito una description sin comillas con ": " adentro.
  - El grafo tragaba ese error en silencio y mostraba el nodo sin description. Por eso el chat "ya lo había cambiado" pero el grafo no lo mostraba.
  - Ahora toda escritura de un `.md` pasa por `vault.check_frontmatter()`: repara el YAML (pone entre comillas los valores problemáticos) o rechaza la escritura con un error claro que el agente ve.
  - Todas las lecturas usan `vault.parse()`, que nunca se rompe y también repara al leer, así los archivos ya rotos vuelven a mostrar su description.
- **Tool nueva `set_frontmatter(path, fields)`** (`vault.py`, `server.py`): cambia metadatos sin reescribir el archivo (`null` borra un campo). El chat tiene la instrucción de usarla para metadatos.
- **Tools del chat con cualquier modelo** (`chat.py`):
  - El error del modelo bajado de Hugging Face (`HTTP 400 … Unable to generate parser for this template … properties must be an object`) viene de Ollama/llama.cpp cuando el template del GGUF no puede convertir las tools nativas.
  - Ahora los esquemas se limpian (`_clean_schema`: sin `anyOf`/`title`/`default: null`, todo objeto con `properties`).
  - Si Ollama igual rechaza las tools, el chat pasa al **modo texto**: las tools van descritas en el system prompt y el modelo las pide con `<tool_call>{…}</tool_call>`. Esos bloques no se muestran en la respuesta, y los resultados vuelven como un mensaje. El modo se recuerda por modelo.
  - En cualquier modo también se aceptan `<tool_call>` o bloques ```json``` escritos en el texto.
  - Si el modelo inventa una tool que no existe, recibe la lista de tools válidas.
  - El system prompt pide verificar con `read_file` antes de decir que algo "ya está" y no dar por hecho un cambio si la tool no respondió OK.
- **Todas las tool calls a la vista** (`chat.html`): cada llamada es una fila con estado, nombre y argumentos resumidos, y se despliega para ver los argumentos completos y el resultado. El resultado (hasta 1500 caracteres) también se guarda en el historial, así se ve al reabrir el chat.
- **Chat rediseñado** (`chat.html`, `dashboard.html`, DESIGN.md), con el sistema de diseño del proyecto (ver abajo):
  - El chat ocupa toda el área de trabajo, sin encabezado ni tarjeta gris, en una sola superficie con el sidebar.
  - Controles en píldora y contenedores con radio blando: burbuja del usuario a la derecha, compositor flotante con botón redondo de enviar/parar, historial sin panel gris.
  - Nombres de modelos de Hugging Face abreviados en el selector, y placeholder corto en la ventana flotante y en pantallas angostas.
  - La excepción de forma quedó documentada en DESIGN.md.
- **Botón de plegar el sidebar** (`dashboard.html`): ahora va después del logo y el nombre, alineado a la derecha, como pidió el usuario. Plegado queda debajo del logo.
- README (tabla de tools, Chat, troubleshooting, validación de frontmatter) y CLAUDE.md actualizados.

**En qué se apartó del pedido y por qué**
- **Skill de diseño**: el usuario pidió usar la skill `impeccable`, pero no está instalada en esta sesión. Se usó `design-taste-frontend` sobre el sistema que impeccable había dejado en el repo (DESIGN.md, `.impeccable/`).
- **Registro en el conector `brain` y release `v0.02.1`**: esta sesión en la nube no tiene acceso al vault local ni al conector, y la API de GitHub no permite crear releases desde este tipo de sesión. Quedaron las notas del release para pegar.

**Verificado**
- Contra un Ollama falso que reproduce el error exacto del modelo de Hugging Face, con un Chroma real:
  - el modelo `hf.co/…` pasa solo al modo texto y cambia la description con `set_frontmatter`;
  - `llama3.2` con tools nativas hace 3 llamadas (una a una tool inexistente, que falla con la lista de tools válidas) y las tres aparecen;
  - un modelo que pide la tool con un bloque ```json``` la ejecuta y el bloque se saca de la respuesta.
- Un `profile.md` como el del usuario (solo "# Lautaro", sin línea en blanco) y un proyecto con `description: Proyecto: brain` sin comillas: `/api/profile` y `/api/file` responden bien, y el grafo muestra la description.
- UI con Playwright, sin errores de consola: Perfil carga; Chat en claro y oscuro con la traza desplegada; sidebar plegado; ventana flotante a 440 px; celular a 390 px sin desborde.

## 2026-09-28 — v0.02.5: 6 mejoras de memoria, sidebar sin tagline, licencia detectable, SECURITY.md, Docs y Changelog en la web

**Qué se hizo** (según `MEMORY_UPGRADES_SPEC.md`, en el orden que pedía)
1. **Búsqueda híbrida** (`brain_mcp/keyword_store.py` nuevo, `server.py`, `connectors.py`, `dashboard.py`):
   - Índice FTS5 en `data/search.sqlite3` (tabla `chunks_fts`, BM25 nativo), mismo patrón de conexión que `history.py` (WAL + busy_timeout) y misma interfaz que `chroma_store` (`upsert`, `delete`, `query`).
   - Cada `chroma_store.upsert/delete` de `save_url_core()` y de la auto-captura de conexiones tiene al lado su `keyword_store.upsert/delete` con los mismos argumentos.
   - `server.search_core()` pide 3×`top_k` a cada lado y fusiona con reciprocal rank fusion (`1/(60+rank)`). Cada hit trae `score` (similitud semántica o `None`), `rrf` y `match` (`both`/`semantic`/`keyword`). Con Chroma u Ollama caídos devuelve solo lo de palabra y una nota; solo falla si fallan los dos. La usan la tool `search_knowledge` y `/api/search`.
   - Tool `reindex_keyword_search()` (+ botón "Reindexar búsqueda por palabra" en Conocimiento, `/api/search/reindex`): reconstruye el índice desde los `.md` de `knowledge/` sin re-scrapear ni embeber.
   - Dashboard: los resultados que solo matchean por palabra muestran un sello "por palabra" en vez de la barra de score, y un aviso si la semántica está caída.
2. **Hechos con vigencia** (`memory.py`, `server.py`): cada viñeta activa lleva `<!-- since:YYYY-MM-DD -->`. `add(..., supersede=)` pasa el hecho viejo a `## Historial` al final de su archivo con `(desde …, superado el …, ver: "…")`. `_load()` devuelve `(meta, [{text, since}], historial)`; `list_all()` sigue dando solo los activos. Tool `add_memory(fact, category, supersede)` y tool nueva `memory_history(category)`.
3. **Resúmenes** (`brain_mcp/summarize.py` nuevo): `summarize(text, max_words=120)` con `/api/generate` de Ollama; `None` si no hay Ollama o modelo de chat. Fuentes de más de 800 palabras (y capturas largas) guardan `abstract` en el frontmatter (no se toca `description`); `list_sources()` lo devuelve.
4. **Entidades** (`brain_mcp/entities.py` nuevo, `graph.py`, `graph.html`, `dashboard.html`): `extract(text)` pide una lista JSON y parsea con tolerancia (JSON, array dentro de texto, objeto con lista, líneas con guión). Se llama en los call sites de `server.py`, `connectors.py` y `memory.py` (no en `vault.py`) y va a `entities`. `graph.py` crea nodos `entity:<slug>` con relación `entity` (rango entre `related` y `mention`). En el grafo: nodo chico con anillo de puntos, filtro "Entidades", y color propio en Ajustes.
5. **`distill_skill(topic)`** (`server.py`): devuelve `chunks` de la búsqueda híbrida, `memory` (hechos cuyo texto o categoría contiene el tema), `sources`, `skill_path`, `existing_skill` e `instructions`. No escribe nada.
6. **Reflect** (`brain_mcp/reflect.py` nuevo, `/api/reflect`, card "Reflect" en Perfil): sugiere `posible_duplicado`, `posible_contradiccion` y `entidades_faltantes` (archivos de `knowledge/`/`memory/` de los últimos 200 cambios sin `entities`), cada una con `accion_sugerida`. Nunca escribe.

**Además**
- **Sidebar** (`dashboard.html`): se sacó "knowledge server" (y su clave `tagline` de ES/EN); logo y nombre quedan en una fila, centrados en vertical (verificado: mismo centro en y).
- **Licencia que GitHub detecta**: `LICENSE` tenía la Commons Clause arriba del MIT, y licensee (lo que usa GitHub) no lo reconoce. Ahora `LICENSE` es el MIT tal cual y la condición está en `COMMONS-CLAUSE.md`, referenciada desde README, la landing y las docs.
- **`SECURITY.md`**: versiones soportadas, reporte privado por GitHub Security Advisories, qué entra en el alcance (dashboard, validación de paths, secretos, configs de agentes, instalador, renderizado) y qué no.
- **Web**: `docs/docs/index.html` (documentación con la estructura de las docs de Vercel: sidebar agrupado con números de ficha y filtro con `/`, migas, "En esta página" con resaltado al scrollear, anterior/siguiente, "Editar en GitHub"; 19 páginas en EN y ES) y `docs/changelog/index.html` (v0.02.5, v0.02.1, v0.02.0 y v0.01.0 con fecha y cambios). Comparten `docs/assets/pages.css` y `pages.js`. La landing suma los links Docs y Changelog arriba y en el pie.
- **`install.sh`**: al final, si no hay un modelo de chat en Ollama, avisa que `ollama pull llama3.2` es opcional y qué activa. No lo baja solo.
- README (tools, flujo de `save_url`, búsqueda, memoria en el tiempo, entidades, Reflect, troubleshooting, licencia, seguridad) y CLAUDE.md actualizados.

**En qué se apartó del spec y por qué**
- **Tokenizer `unicode61 remove_diacritics 2`, sin `porter`**: porter es un stemmer para inglés y el vault es mayormente en español; así "nunez" encuentra "Núñez" sin romper palabras en español. Columna extra `chunk_index` (UNINDEXED) para devolver lo mismo que Chroma.
- **`INSERT OR REPLACE` → `DELETE` + `INSERT`**: una tabla FTS5 no tiene clave única sobre `chunk_id`, así que `OR REPLACE` duplicaría.
- **La captura indexa por palabra aunque Chroma falle** (antes de intentar Chroma): la búsqueda por palabra es justamente lo que tiene que andar cuando Chroma no está.
- **Timeout de 45 s en vez de ~20 s** (`BRAIN_LLM_TIMEOUT`): con un modelo local en CPU, resumir ~12k caracteres suele pasar los 20 s y el resumen se perdería siempre. Sigue siendo best-effort y sin reintentos.
- **Modelo**: `BRAIN_SUMMARY_MODEL`; si no está, `llama3.2` si está instalado, si no el primer modelo de chat instalado (así funciona con el que ya use el Chat). `off` apaga resúmenes y entidades. No se agregó el pull al instalador (~2 GB): queda documentado como opcional y el instalador lo sugiere.
- **`supersede` busca también en otras categorías** si no está en la misma, y el hecho viejo va al historial de *su* archivo. Si no hay coincidencia exacta, se acepta el único hecho que contiene el texto (o está contenido en él).
- **Reflect detecta duplicados y contradicciones por texto** (difflib: ≥0,9 por caracteres = duplicado; mismas dos primeras palabras y ≥0,6 por palabras = contradicción) en vez de con `search_knowledge`: las memorias no están en el índice de fuentes, y así no depende de Ollama. Procesa hasta 20 archivos sin entidades por corrida (cada uno es una llamada al modelo). Las sugerencias traen `tipo` + `data` para que el dashboard las traduzca (regla de i18n), además de `descripcion`/`accion_sugerida` en español para agentes.
- **`search_core` en `server.py`** en vez de meter la fusión adentro de la tool: la usan la tool, `distill_skill` y el dashboard.
- **Release `v0.02.5`**: la sesión no tiene una tool para crear releases en GitHub (igual que en v0.02.0/v0.02.1); quedaron las notas listas para pegar. La fecha del changelog para v0.02.5 es la de hoy: si se publica otro día, hay que corregirla. Las fechas de las versiones anteriores son las de `published_at` en GitHub (UTC): v0.01.0 figura el 2026-09-27 porque se publicó a las 00:30 UTC (26/9 a la noche en Argentina).

**Verificado**
- Script contra un vault, `data/` y Chroma (puerto 8056) temporales y un Ollama falso (mismo protocolo de `/api/tags`, `/api/embeddings` y `/api/generate`): 33 chequeos OK. Entre ellos: FTS ignora acentos y encuentra `INC-4821`; `supersede` mueve el hecho al historial (también entre categorías), `list_all` ya no lo muestra, el dedupe sigue igual y sin coincidencia guarda con aviso; `abstract` solo en la fuente de >800 palabras y `list_sources` lo devuelve; dos fuentes que nombran a "Ana Ruiz" quedan unidas por `entity:ana-ruiz` en `build_graph()`; búsqueda por término exacto (`match: both`) y por tema; con Chroma apagado devuelve lo de palabra con la nota; `reindex` reconstruye con los mismos ids; `distill_skill` devuelve material y no escribe; Reflect detecta duplicado, contradicción y nota sin entidades sin agregar ninguna entrada al historial; sin Ollama `save_url` guarda igual sin `abstract` ni `entities`.
- Captura de conexión: `.md` con `abstract` y `entities`, y el ID `FAC-2291` encontrable por palabra.
- Server real por stdio: 20 tools, con `distill_skill`, `memory_history`, `reindex_keyword_search` y `supersede` en el esquema de `add_memory`.
- Dashboard con Playwright: logo y nombre en una fila; Reflect muestra una contradicción y un duplicado; el grafo dibuja los nodos de entidad y el chip "Entidades"; textos en ES y EN; POST sin `X-Brain` sigue dando 403.
- Web a 1440 y 390 px: landing, docs y changelog sin desborde horizontal (se corrigieron un desborde de 25 px en el changelog, el menú de docs en celular que quedaba bajo la barra, y los links Docs/Changelog de la landing que desaparecían en celular); cambio de idioma, filtro, "En esta página" y anterior/siguiente funcionan.
- **No probado**: un modelo real de Ollama (no hay Ollama en esta máquina; la calidad de resúmenes y entidades depende del modelo) ni la mejora de la búsqueda sobre embeddings reales de `nomic-embed-text` (el Ollama falso usa bolsa de palabras). Que GitHub muestre "MIT" se ve recién después de mergear a `main`.

## 2026-09-28 — v0.02.5 (sigue): header de la web más limpio y Ajustes como vista, con versión y actualizaciones

**Qué se hizo**
- **Landing (`docs/index.html`)**:
  - El header deja solo el logo de GitHub (sin texto, con `aria-label`) al lado de EN/ES. Docs y Changelog salieron del header: corrían las pestañas y no parecían centradas.
  - El header pasó de `flex` con `space-between` a una grilla `1fr auto 1fr`, así las pestañas quedan centradas en la página sin importar el ancho del logo o del lado derecho (verificado: centro de las pestañas = centro de la página a 1440 y 1000 px). En celular, donde las pestañas se ocultan, la grilla pasa a `1fr auto`.
  - El pie tiene Docs, Changelog y **GitHub con el logo y el texto** (antes era el link `github.com/Lautaro005/brain`).
- **Ajustes es una vista del dashboard** (`#ajustes`, antes un modal). El engranaje del sidebar lleva ahí y queda marcado como activo. Secciones:
  1. **Versión**: archivo `VERSION` nuevo (`v0.02.5`) y `brain_mcp/updates.py`. El botón "Buscar actualizaciones" (`POST /api/version/check`) le pregunta a GitHub por `/releases/latest` y compara números. Si hay una versión nueva, Ajustes muestra un aviso en verde con `brain update` y un link a las novedades, y **el engranaje del sidebar se pone en verde** (con un punto). El resultado queda en `localStorage` (`brain-update`), así el verde sigue después de recargar y se apaga solo cuando la versión instalada la alcanza. `GET /api/version` da la versión instalada.
  2. **Sidebar**: orden con flechas ↑/↓ y un check "Visible" por vista, más "Restablecer orden". Se guarda en `brain-nav` (`{order, hidden}`) y se aplica moviendo los botones del sidebar. Al menos una vista tiene que quedar visible. Ajustes no está en la lista: es el engranaje, siempre visible.
  3. **Chat**: modelo por defecto (`brain-chat-default`), de los modelos instalados en Ollama, o "El último que usé" (el comportamiento de antes). `chat.html` lo elige al cargar y en cada chat nuevo.
  4. **Colores del grafo**: lo mismo que había en el modal.
- **Celular**: el sidebar de arriba ahora muestra la fila de tema, idioma y Ajustes (antes se ocultaba, y Ajustes no se podía abrir en celular).
- README, CLAUDE.md, las docs (Dashboard → Ajustes, EN/ES) y el changelog de v0.02.5 actualizados.

**En qué se apartó del pedido y por qué**
- **El chequeo de actualizaciones es manual**, no automático al abrir: brain promete no salir a internet solo (README, SECURITY.md, docs). El botón en verde se mantiene entre sesiones con el último resultado guardado.
- **Verde**: el sistema del dashboard es monocromo con rojo solo para errores; el verde se agregó solo para "hay una versión nueva" (variables `--update`/`--update-soft`, con versión oscura), como pidió el usuario.
- **La vista no instala la actualización**: muestra `brain update`. Actualizar desde el dashboard implicaría reiniciar el proceso que lo sirve (y los servers MCP de los agentes siguen con el código viejo hasta reiniciarlos).
- **Una clase `.links` rompía el ícono de GitHub del pie**: la landing ya usa `.links path` para las líneas punteadas del hero, así que el contenedor del pie se llama `foot-links`.
- La rama se rehízo desde `main` porque el PR anterior (#5) ya estaba mergeado; estos cambios van en un PR nuevo.

**Verificado**
- `updates.check()` contra GitHub real: con `VERSION` = v0.02.5 da "al día" (el último publicado es v0.02.1); con `VERSION` = v0.02.0 da `update_available: true` con v0.02.1.
- Playwright (dashboard con un Ollama falso): el engranaje abre `#ajustes`; bajar Panel y ocultar Logs cambia el sidebar y persiste al recargar; elegir `llama3.2` como default hace que el chat lo use al abrir; con v0.02.0, "Buscar actualizaciones" muestra el aviso y pone el engranaje en verde, y sigue verde después de recargar y con el sidebar plegado; textos en EN; a 390 px sin desborde y con Ajustes accesible; sin errores de JS.
- Landing a 1440, 1000 y 390 px sin desborde; pie con el logo de GitHub bien dibujado.

## 2026-09-29 — v0.02.8: chat configurable, comandos, /organize, diálogos propios y licencia en un archivo

**Qué cambió**
- **System prompt del usuario** (Ajustes → System prompt, `dashboard.html`): textarea de hasta 4000 caracteres guardado en `localStorage` (`brain-chat-system`). `chat.html` lo manda en cada mensaje y `chat._context()` lo suma como "Instrucciones del usuario" al final, sin reemplazar las reglas de las tools.
- **Ventanas propias** (`brain_mcp/ui.js`, nuevo, servido en `/ui.js` por `dashboard.py`): `BrainUI.confirm` reemplaza los 6 `confirm()` (borrar memoria, quitar cliente, reiniciar app, borrar conexión, desconectar Composio, borrar chat); lo destructivo va en rojo y con el foco en Cancelar. `BrainUI.select` reemplaza los dos `<select>` (modelo del chat y modelo por defecto) con un dropdown propio con teclado.
- **Modelo fijo por chat** (`chat.html`): el selector aparece solo en un chat nuevo; al enviar el primer mensaje pasa a una etiqueta con candado. Al reabrir un chat se usa su modelo (ya se guardaba en el meta).
- **Medidor de contexto** (`chat.py`, `chat.html`): `models()` devuelve `ctx`/`ctx_max` por modelo desde `/api/show`; el chat manda `num_ctx` y emite el evento `usage`; el círculo (una "O" que se llena) a la izquierda de enviar muestra el uso, con tooltip y rojo desde 90%. `BRAIN_CHAT_CTX` (16384) topea la ventana.
- **Renombrar chats**: lápiz al lado del título → input inline; `POST /api/chat/rename` → `chat.rename_chat()` (actualiza el meta en Chroma).
- **Comandos** (`/`): lista arriba del compositor con descripción en es/en; `/organize`, `/reflect`, `/new`. `chat.parse_command()`, `COMMANDS`, `CMD_TITLES`, `_command_prompt()`; el comando queda en el meta del chat. `reflect.run(use_llm=False)` para no llamar al modelo local mientras ya hay uno respondiendo.
- **/organize**: skill integrada `brain_mcp/skills/organize.md`, adaptada de *file-organizer* de davila7/claude-code-templates (MIT, atribución y copyright en su frontmatter) para el vault: preguntar alcance → analizar → plan → ejecutar solo lo aprobado → resumen. `brain_mcp/organize.py` arma el panorama (sueltas, sin conexiones, sin descripción, variantes de tags, nombres parecidos). Tools nuevas `move_file` (`vault.move_file`, historial `move` en origen y destino, borra carpetas vacías) y `vault_overview`.
- **Sidebar**: Chroma, Ollama e Inspector pasaron a un popover del botón **i** a la izquierda del engranaje (punto rojo si algún servicio falla, link a "Administrar en el Panel").
- **Licencia**: `LICENSE` vuelve a tener la Commons Clause arriba del MIT; se borró `COMMONS-CLAUSE.md`. README, docs, landing, changelog y CLAUDE.md actualizados.
- `VERSION` → `v0.02.8`; changelog, docs (Dashboard, Chat, Tools, Configuración) y README.

**Por qué**
- Pedido del usuario (8 puntos). Sobre la licencia: el usuario vio "MIT" en GitHub y entendió que se había perdido la restricción de venta. Los términos nunca cambiaron, pero el badge "MIT" comunica lo contrario, y eso importa más que el autodetectado de GitHub: ahora aparece "Other" / "View license", que es lo correcto para MIT + Commons Clause.
- `num_ctx`: sin él Ollama usa su default (2-4k tokens) y el system prompt con memoria + tools lo supera, así que se cortaba en silencio. El tope de 16k evita pedir 128k de caché en una Mac.
- `/organize` no borra ni mueve sin confirmación y no toca lo que maneja brain (`memory/`, `knowledge/sources/`: moverlas rompería los ids de Chroma/FTS).

**Verificado**: 24 pruebas nuevas de backend (panorama, move_file, restauración, protecciones, reflect sin LLM, ventana de contexto, rename) + las 35 anteriores; 38 chequeos en Chromium con Ollama falso y Chroma real (dropdown con teclado, comandos, organize/system prompt llegan al modelo con `num_ctx`, anillo, modelo fijo al reabrir, renombrar persiste, confirmaciones propias sin `confirm()` nativo, popover de servicios arriba/plegado/celular, 390 px sin scroll horizontal, sin errores JS). No probado con un Ollama real.

## 2026-09-29 — v0.02.8.1: contexto configurable, /compact, licencia sin excepción para versiones viejas

**Qué cambió**
- **Ajustes → Contexto** (`dashboard.html`, `chat.py`, `dashboard.py`): tabla con los modelos detectados, cuánto soporta cada uno y cuánto va a usar (se recalcula al tocar los controles). Regla general: el máximo de cada modelo con un tope para todos (16k por defecto) o todo lo que soporta cada uno; valor propio por modelo opcional. Se guarda en `data/chat_settings.json` (`ctx_settings`/`save_ctx_settings`, valida 2048 a 1.048.576 tokens) y lo usa `context_window()`; ya no se lee el `num_ctx` del Modelfile. `GET/POST /api/chat/context`. Aviso de RAM si algún modelo pasa de 32k.
- **/compact** (`chat.py`, `chat.html`): resume la conversación con el mismo modelo (sin tools, con streaming) y guarda el resumen como mensaje `compact`; desde ahí el modelo recibe el resumen en el system prompt más los mensajes posteriores. En el chat se ve como un bloque punteado "Conversación compactada". Chat sin respuestas: aviso sin llamar al modelo.
- **Licencia**: se sacó de `LICENSE` el párrafo que dejaba las versiones anteriores a v0.02.0 bajo MIT, y las menciones equivalentes en README, docs y changelog. La Commons Clause aplica a todas las versiones.
- **SECURITY.md**: versión soportada `v0.02.8.1`; alcance con `move_file`, el render del chat y `ui.js`, y los ajustes locales del chat.
- `VERSION` → `v0.02.8.1`; changelog, docs (Ajustes, Chat, Configuración), README y CLAUDE.md.

**Por qué**
- Pedido del usuario. El contexto pasa a `data/` y no a localStorage porque lo necesita el server al armar cada pedido a Ollama.
- Licencia: GitHub (licensee) solo reconoce plantillas estándar; MIT + Commons Clause no es una, así que no hay forma de que la detecte sin quitar la condición. Se dejó así a propósito. Quitar la excepción cambia el texto de acá en adelante; las copias de v0.01.0 que alguien ya bajó con el MIT de ese momento conservan esa licencia (una licencia otorgada no se puede revocar hacia atrás).

**Verificado**: 35 pruebas de backend (incluye ajustes de contexto y validación, `_split_compact`, `_transcript`) + 35 anteriores; 18 chequeos nuevos en Chromium (tabla y reglas de contexto, rango inválido, `num_ctx` que llega a Ollama, `/compact` sin tools con la transcripción, pedido siguiente con solo system + mensaje nuevo, persistencia, chat vacío, 390 px sin scroll) y los 38 de v0.02.8 siguen pasando. No probado con un Ollama real.
- **Actualizaciones automáticas** (agregado a v0.02.8.1): el dashboard chequea el último release al abrirse y cada 3 horas mientras está abierto (`autoCheck` en `dashboard.html`); se saltea si hubo un chequeo hace menos de 10 minutos (`brain-update-checked`), así varias pestañas o recargas no gastan el límite de la API de GitHub (60 pedidos por hora sin token). El resultado se comparte entre pestañas por el evento `storage`. README, docs, `updates.py` y CLAUDE.md ya no dicen que brain solo sale a internet con el botón. Pedido del usuario.

## 2026-09-30 — v0.02.9: Windows y Linux, login OAuth en conexiones, /add-mcp, backup, frescura de fuentes, CI

Pedido del usuario: las seis mejoras de un mail ("Brain — lista limpia de mejoras confirmadas"), más actualizar SECURITY.md y el changelog, y que los workflows corran junto con los checks de la landing en cada commit a main.

**Qué cambió**
1. **Conexiones por URL con login (OAuth)** — `brain_mcp/oauth.py` (nuevo), `connectors.py`, `dashboard.py`, `dashboard.html`. Una conexión `http` sin headers usa `OAuthClientProvider` del SDK de MCP (descubrimiento RFC 9728/8414, registro dinámico RFC 7591, PKCE, refresh). El 401 pasa a `needs_auth` y la tarjeta muestra "Iniciar sesión": `POST /api/connections/<id>/authorize` devuelve la URL del servicio, la pestaña se abre en el click (para que no la bloquee el navegador) y el código vuelve por `GET /oauth/callback` (validado por `state`). Tokens en `data/oauth.json` (600). "Cerrar sesión" los borra. Sin login, las llamadas de agentes dan un error claro en vez de 401.
2. **`/add-mcp` y `propose_connection`** — `server.py` (tools `propose_connection` y `read_url`), `connectors.py` (propuestas en `data/connection_proposals.json`, 600), `chat.py` (comando + `ADD_MCP_PROMPT`, `parse_command` acepta guiones), `chat.html` (tarjeta Agregar/Descartar e Iniciar sesión), `dashboard.html` (propuestas pendientes en Conexiones). El agente no puede crear la conexión: siempre la aprueba el usuario viendo el comando o la URL (una conexión stdio ejecuta un comando en la máquina, y la documentación que lee el modelo puede traer instrucciones escondidas).
3. **Windows y Linux** — `brain_mcp/locks.py` (nuevo: flock/msvcrt) en `vault.py` y `clients.py`; `services.py` (grupo de procesos y cierre por plataforma, ejecutables con `shutil.which`, Ollama en Windows); `agents.py` (`_app_data()` para las configs de Claude Desktop y VS Code, detectar/cerrar/reabrir apps con tasklist/taskkill o pgrep/pkill); `install.sh` (macOS + Linux: rc por shell, Ollama por el script oficial solo si sudo no pide contraseña, aviso de librerías de Chromium, `BRAIN_SKIP_OLLAMA`/`BRAIN_SKIP_CHROMIUM`); `install.ps1` y `brain.ps1` (nuevos: Windows con winget, `brain.cmd` en el PATH de usuario); `installers/windows/brain_setup.py` → `brain-setup.exe`.
4. **Backup y restauración** — `brain_mcp/backup.py` (nuevo), Ajustes → Backup. Zip con vault, historial (API de backup de SQLite), ajustes, conexiones y export de Chroma (`sources` y `chats`, con embeddings). Credenciales solo con la casilla. Restaurar valida el zip (rutas, tamaño, manifest), hace antes `before-restore-*.zip`, reemplaza el vault bajo el lock, carga Chroma sin Ollama y reconstruye lo que falte (índice por palabra siempre; fuentes en Chroma desde el vault si no venían). Subida por `POST /api/backup/upload` (streaming, hasta 8 GB), descarga por `GET /api/backup/download`.
5. **Frescura de fuentes** — `server.py` (`refresh_source_core`, tool `refresh_sources`, `checked_at`/`refresh_error`), `stats.py`, `dashboard.py` (`/api/sources/refresh`, `refresh_all` en un thread con `refresh_status`), `dashboard.html` (columnas "Contenido de" con reciente/vieja y "Revisada", error en rojo, Actualizar y Actualizar todas). `save_url_core` ahora indexa lo nuevo antes de borrar chunks sobrantes y reescribir el .md.
6. **Contexto en el selector del chat** — `chat.html` recarga los modelos en cada chat nuevo y cuando Ajustes guarda el contexto (`brain-ctx-changed` por `storage`); antes quedaban los valores de cuando se abrió el chat.
7. **CI** — `.github/workflows/ci.yml`: en cada commit a main (a la par del deploy de Pages) y en cada PR, pytest + smoke de `server.py` en macOS/Linux/Windows, los instaladores de los tres sistemas (con `BRAIN_REPO` apuntando al checkout) y `scripts/check_site.py` (estructura y links de docs/, versión = changelog = SECURITY.md, páginas bilingües). `.github/workflows/release.yml`: al publicar un release sube `brain-setup.exe`, `brain-install-linux.sh` y el código. `tests/` (pytest, aislado en tmp, sin red) y `pytest` como dependencia de desarrollo.
- `VERSION` → `v0.02.9`; SECURITY.md (versión y alcance nuevo: OAuth, propuestas, backups, instaladores), changelog de la landing, landing (macOS · Linux · Windows, "tu compu", texto de privacidad corregido: brain sale a internet también para el chequeo de versión), docs (Instalación, Conexiones, Chat, Dashboard, Guardar y buscar, Tools, Seguridad), README y CLAUDE.md.

**Decisiones**
- El `.exe` no empaqueta brain: trae `install.ps1` y lo corre, así el .exe y el comando instalan igual y no hay que regenerarlo por cada cambio de código. No está firmado: SmartScreen pide confirmación (documentado).
- Para Linux el "archivo" es `brain-install-linux.sh` (el mismo instalador) más el tar.gz del código; no se armó un .deb/AppImage porque brain necesita uv, Ollama y Chromium de todas formas.
- Pages sigue publicando desde la rama (no se cambió a deploy por Actions, que requiere tocar la configuración del repo): el workflow de CI corre en el mismo push a main junto con el deploy.

**Verificado**
- 16 pruebas de pytest (las que corre el CI), 33 chequeos de backend nuevos (refresh con cambios, sin cambios, con error y con Ollama cayéndose a mitad; propuestas; backup con y sin credenciales; restauración con Chroma sin Ollama; zip slip) y los anteriores (35 + 35).
- OAuth de punta a punta contra un server MCP de prueba con autorización real (SDK: `auth_server_provider`): 401 → Iniciar sesión → callback → tools, y un proceso aparte (como un agente) llamando la tool con el token guardado.
- 21 chequeos en Chromium: `/add-mcp` con propuesta, aprobación e inicio de sesión desde el chat; cerrar y volver a iniciar sesión en Conexiones; propuesta pendiente; backup descargado y restaurado desde archivo con la confirmación propia; 390 px sin scroll. Los 38 + 18 + 6 de las versiones anteriores siguen pasando.
- `install.sh` corrido de verdad en Linux desde un clon local. Windows no se pudo probar acá: lo prueba el CI (pytest, smoke, `install.ps1` y el armado del .exe en `windows-latest`).
- El primer CI en Windows encontró un bug real: `services.py` usaba `signal.SIGKILL`, que no existe en Windows (`/api/status` daba 500). Ahora los códigos de "cerrado a propósito" dependen de la plataforma, y un servicio que cierra el dashboard queda como "apagado" y no como "error" (en Windows `terminate()` deja código 1).

## 2026-09-30 — v0.02.9.1: política de privacidad, llms.txt, sitemap.xml y un solo footer en el sitio

**Qué cambió**
- `docs/privacy/index.html` (nuevo, EN/ES, mismo layout que el changelog): qué manda el sitio (GitHub Pages, Google Fonts, sin analytics; solo el idioma en localStorage), que **el chat de la home es provisto por DokBot (www.dokbot.app)** y lo que se escribe ahí lo procesa DokBot (el dueño del sitio puede ver las conversaciones), y qué hace la app (todo local; sale a internet solo para URLs pedidas, conexiones, el chequeo de versión y la instalación).
- `docs/llms.txt`, `docs/sitemap.xml` y `docs/robots.txt`, generados por `scripts/build_site_files.py` desde las páginas de las docs (título + primera línea de cada una) y la fecha del último release. `check_site.py` falla si están desactualizados o si una URL del sitemap no existe.
- Footer único (`footer.site-foot`) en home, docs, changelog y privacidad: licencia a la izquierda; una columna con Docs y Changelog; otra con Política de privacidad, llms.txt y sitemap.xml; GitHub (logo + texto) al final. El de docs y changelog tiene el mismo ancho y estilos que el de la home. Estilos en `docs/index.html` y `docs/assets/pages.css`.
- Docs: la intro y "Privacidad y seguridad" ya no dicen "tu Mac"; la segunda enlaza la política de privacidad.
- Landing: el comando de Windows (`irm …/install.ps1 | iex`, agregado en v0.02.9) no cortaba y daba scroll horizontal en celular (574 px en un viewport de 390); ahora corta (`overflow-wrap: anywhere`).
- `VERSION` → `v0.02.9.1`, SECURITY.md y changelog.

**Por qué**
- Pedido del usuario. El pedido listaba "changelog" en las dos columnas del footer; se dejó Docs + Changelog en la primera y en la segunda política de privacidad, llms.txt y sitemap.xml (que también pidió sumar al footer), para no repetir el link.

**Verificado**: `check_site.py` en verde (4 páginas, archivos generados al día, URLs del sitemap existentes); en Chromium, las 4 páginas con los 7 links del footer, el texto en español en docs, y 0 px de scroll horizontal a 1440 y 390 px; pytest sigue en 16/16.

## 2026-10-01 — v0.03.0: acceso remoto por URL (Cloudflare), Manus y OpenMausBot, skills con "/", contexto fijo, notificaciones, actualizar y reiniciar

Pedido del usuario, siete puntos: exponer el MCP por URL con Cloudflare; Manus Studio y OpenMausBot en Conectar agente; los skills guardados en el vault con "/" en el chat, distinguidos de los de brain; un contexto fijo sobre la app (oculto en Ajustes) más instrucciones propias; notificaciones del sistema configurables (cargas, modificaciones, eliminaciones); un botón verde para cerrar, actualizar y volver a abrir; y versión, SECURITY.md y changelog.

**Qué cambió**
1. **Acceso remoto por URL** — `brain_mcp/remote.py` (nuevo), `services.py`, `server.py`, `scrape.py`, `dashboard.py`, `dashboard.html`, `backup.py`.
   - `server.py --http` sirve el mismo `BrainServer` por streamable HTTP (`json_response`) en `127.0.0.1:8770`, envuelto por `remote.protect()`: sin el token (en `/<token>/mcp` o `Authorization: Bearer`) responde 404 a todo. El token vive en `data/remote.json` (600) y se lee en cada pedido: **Generar otra URL** corta la vieja sin reiniciar. Sin access log (llevaría el token).
   - `cloudflared` publica ese puerto: túnel rápido (`*.trycloudflare.com`, sin cuenta, la URL cambia en cada arranque) o con nombre (token del túnel + hostname propio, URL fija; el token va por la variable `TUNNEL_TOKEN`). Si no está instalado, **Instalar cloudflared** lo baja del release oficial de GitHub a `data/bin/` y lo verifica con el SHA256 que Cloudflare publica en las notas del release; sin checksum no instala.
   - Dos servicios nuevos (`RemoteMCP`, `Tunnel`, `group = "remote"`) que el Panel y el popover no muestran; sí Logs. Tarjeta en Conectar agente → Por URL: switch, estado (con la última línea de error de cloudflared), URL para copiar y variante con header, solo lectura, regenerar, y el formulario del túnel con nombre. Queda prendido entre reinicios (`enabled`).
   - **Solo lectura**: con `BRAIN_REMOTE=1` solo se listan y se pueden llamar `server.READ_ONLY_TOOLS` (sin tools proxeadas).
   - **SSRF**: por la URL, `save_url`/`read_url`/refresh rechazan direcciones no públicas (`scrape.check_public`).
   - `remote.json` va al backup solo con *Incluir credenciales*.
2. **Agentes** — `agents.py`, `clients.py`, `dashboard.html`. OpenMausBot (`~/.openmausbot/config.json`, `mcpServers`, como Claude: se escribe con la app cerrada y se vuelve a abrir). Manus Studio como `kind: "url"`: no hay archivo de config (corre en la nube), la tarjeta muestra los pasos de Manus y copia la URL del acceso remoto. `_open_app` en Windows usa `win_exe` por cliente.
3. **Skills con "/"** — `chat.py`, `chat.html`, `dashboard.py`. `chat.skills()` lista `skills/**.md`; `/<nombre>` deja el chat en modo `skill:<nombre>` y suma el skill al system prompt; al modelo le llega "Aplicá mi skill «…» a esto: …". El menú muestra "Comandos de brain" y "Tus skills" (con etiqueta *skill* y la description del frontmatter), filtra mientras escribís y hace scroll.
4. **Contexto fijo de la app** — `chat.APP_GUIDE` (es/en) va siempre en el system prompt, antes del perfil y de las instrucciones del usuario. Ajustes → System prompt lo muestra plegado y de solo lectura debajo de las instrucciones propias (que ya existían).
5. **Notificaciones del sistema** — `history.since()`, `GET /api/activity`, Ajustes → Notificaciones (activar pide permiso al navegador; cargas, modificaciones y eliminaciones por separado; botón Probar). El dashboard consulta cada 5 s; agrupa si hay más de 3 cambios.
6. **Actualizar y reiniciar** — `dashboard.py`, `brain.sh`, `brain.ps1`, `dashboard.html`. Botón verde al lado de "Buscar actualizaciones" cuando hay versión nueva. El dashboard apaga su server y sale con código 75; el lanzador corre `git pull --ff-only` + `uv sync` y lo vuelve a abrir en la misma terminal con `--no-browser`; la página muestra "Actualizando…", espera a que vuelva y se recarga, y después dice cómo salió (versión nueva, ya al día o error).
7. `VERSION` → `v0.03.0`; SECURITY.md (alcance: acceso remoto, actualizar y reiniciar; fuera de alcance: compartir la URL); changelog; docs (página nueva "Acceso remoto por URL", más Conectar agentes, Chat, Dashboard/Ajustes, comando brain, Configuración y Privacidad); landing (OpenMausBot, grupo "En la nube, por URL", privacidad); README; CLAUDE.md; `llms.txt`/`sitemap.xml` regenerados.
- Arreglos de paso: Conectar agente (la grilla del formulario manual) y Logs (pestañas) se desbordaban a lo ancho en celular.

**Decisiones**
- El token va en la URL (además del header) porque Manus, Claude.ai y ChatGPT aceptan una URL sin auth o con OAuth, y no todos dejan poner headers. Se descartó OAuth propio para esta versión (necesitaría un authorization server en brain).
- Protección de DNS rebinding del SDK apagada a propósito en `--http` (el Host es el del túnel); compensa el token y escuchar solo en 127.0.0.1.
- `cloudflared` se baja a pedido (un click) en vez de en el instalador: es opcional, pesa ~40 MB y así no hay que tocar `install.sh`/`install.ps1`.
- "Actualizar y reiniciar" depende del lanzador (código 75) en vez de un proceso aparte: así el dashboard vuelve en la misma terminal y Ctrl+C sigue funcionando.
- Notificaciones con la Notification API del navegador (llegan como notificaciones del sistema) mientras el dashboard está abierto; no hay un proceso en segundo plano aparte.
- OpenMausBot se trata como Claude Desktop (escribir con la app cerrada) porque su documentación pide reiniciar la app al editar la config a mano.

**Verificado**
- pytest 27/27 (11 nuevos: token y reescritura de la URL, regenerar, validación de ajustes, URL del túnel y comando sin el token, parseo del SHA256 con el formato real de Cloudflare, solo lectura, SSRF, backup sin/con `remote.json`, OpenMausBot con backup y sin pisar entradas, Manus `url_only`, skills y contexto fijo, `history.since`, API del dashboard incluida "Actualizar y reiniciar" con y sin lanzador).
- `scripts/smoke_mcp.py` ahora también arranca `server.py --http`: 404 sin token, 26 tools con el token (lo corre el CI en los tres sistemas).
- En Chromium contra el dashboard real (lanzado con `brain.sh`): tarjeta de acceso remoto, túnel con nombre (validación y normalización del hostname y del token pegado como comando), solo lectura, estados apagado → abriendo → error → apagado; menú de "/" con los dos grupos, filtro, teclado; un skill llega al modelo (Ollama falso) en el system prompt junto con el contexto fijo; notificación al cambiar el vault; "Actualizar y reiniciar" de punta a punta (el dashboard se cerró, `brain.sh` hizo el pull, lo reabrió y la página se recargó sola); 390 px sin scroll horizontal; EN/ES.
- No se pudo probar acá un túnel real: la red del sandbox bloquea la creación de quick tunnels (Cloudflare responde 403) y la API/página de releases de cloudflared (por eso el checksum se probó con un test); el binario bajado coincide con el SHA256 publicado. Tampoco OpenMausBot ni Manus reales.

**Revisión del PR (v0.03.0)** — arreglos sobre lo de arriba, antes del merge:
- **SSRF por redirecciones** (`scrape.fetch_public`): por el acceso remoto, la descarga ya no usa trafilatura ni Playwright. Cada salto (redirecciones incluidas) pasa por `check_public`, y la conexión va a la IP validada (con el hostname para TLS/SNI): ni una redirección a 127.0.0.1, ni un DNS que cambia entre la validación y la conexión, ni el JS de la página llegan a direcciones locales. Tope de 5 MB y 5 redirecciones.
- **Puerto 8770 ocupado** por otro programa: prender el acceso remoto da `busy` en vez de publicar ese programa con el túnel (sin el token de brain).
- **`history.since`**: con más de 50 cambios entre dos consultas ya no se pierden. Devuelve `total` y `max_id`, y el dashboard avisa una vez con el total.
- **`brain.sh`**: el dashboard corre como hijo y el script le pasa INT/TERM/HUP. Un `kill` a `brain` ya no deja huérfanos el dashboard, Ollama, Chroma y el túnel. Probado con SIGINT al grupo (Ctrl+C), SIGTERM y SIGHUP.
- **Actualizar**: `BRAIN_UPDATE_FAILED` distingue `pull` (sigue la versión instalada) de `sync` (se bajó la versión nueva pero faltan dependencias), con mensajes distintos en Ajustes. Igual en `brain.ps1`.
- **Comandos con puntuación pegada** ("/organize.", "/compact,") se reconocen otra vez. Los nombres de skill tienen que ser ASCII sin espacios (`chat.SKILL_NAME`); los demás no se listan porque no se pueden invocar. El front usa la misma regla (`cmdOf`).
- **Rendimiento y limpieza**: `skills()` se calcula una vez por mensaje. `remote.load()` se cachea por inodo, mtime y tamaño. Una descarga fallida de cloudflared ya no deja el archivo a medias en `data/bin/`.
- 6 tests nuevos (33 en total), entre ellos una redirección a localhost bloqueada y la conexión a la IP validada con el Host original.

## 2026-10-01 — v0.03.0.1: cloudflared en macOS, Manus en local, DeepSeek Harness

Pedido del usuario: el error "The downloaded file doesn't match the published SHA256" al instalar cloudflared, Manus Studio de nuevo en local (lo tenía configurado así y lo usaba) y DeepSeek Harness con un botón como el resto.

**Qué cambió**
1. **cloudflared en macOS** (`remote.py`).
   - **Causa**: en las notas del release, Cloudflare publica para `cloudflared-darwin-*.tgz` el SHA256 del binario que viene adentro, no el del `.tgz`. Linux y Windows publican el del archivo. Por eso en macOS siempre fallaba.
   - Comprobado con el release 2026.9.3: el `.tgz` de arm64 da `587c2c…` y el binario de adentro da `5472c1…`, que es lo publicado. En Linux y Windows coincide el archivo.
   - **Arreglo**: para un `.tgz` se acepta el hash del archivo o el del binario de adentro. El binario se extrae a `cloudflared.part`, se verifica y recién ahí reemplaza al instalado. Un `.tgz` roto da `checksum`, no un error 500.
2. **Manus Studio en local** (`agents.py`, `dashboard.html`).
   - Pasa de `kind: "url"` (v0.03.0) a `kind: "form"` en "Apps de escritorio".
   - Manus agrega servers locales con su formulario "Run a command" y no tiene un archivo de config documentado. Por eso la tarjeta muestra el comando y los argumentos para copiar, y pasa a "Detectado" cuando Manus usa brain (clientInfo del handshake).
   - Se sacó todo lo de "Manus por URL": `urlAgentCard`, `url_only` y la grilla vacía de la sección Por URL. El acceso remoto sigue para Manus en la web, Claude.ai y ChatGPT.
3. **DeepSeek Harness** (`agents.py`, `kind: "dsh"`).
   - Un click agrega brain a `~/.dsh/cordis.patch.yml` (o `$DSH_HOME/cordis.patch.yml`). Es la capa de parches del usuario que dsh compone sobre todos los perfiles (escritorio `~/.dsh/profiles/desktop`, CLI y web) y que su HMR recarga sin reiniciar.
   - Formato: un `- insert:` con la fila `brain-mcp` de `@deepseek-ai/dsh-mcp-client` (`serverName: brain`, `transport: stdio`, `command`/`args` absolutos). Las tools aparecen como `mcp__brain__…`.
   - El bloque va entre marcas y desconectar saca solo eso, con backup `.bak-brain`.
   - Se valida antes y después con un loader YAML que no evalúa `!!js`. Si dsh no podría leer el archivo, `bad_config` y no se toca.
   - Detección: `DeepSeek Harness.app`, el comando `dsh` o que exista `~/.dsh`.
4. **Textos**: `chat.APP_GUIDE` (es/en), la tarjeta del acceso remoto ("Manus en la web"), docs (Conectar agentes y Acceso remoto), README, landing (DeepSeek Harness en un click, Manus en escritorio con "Copiar y pegar"), changelog, SECURITY.md (`v0.03.0.1`), `VERSION` y CLAUDE.md.

**Por qué así**
- Lo de DeepSeek Harness salió de leer su código (repo `deepseek-ai/deepseek-harness`), porque las docs no se podían abrir desde acá:
  - `packages/util/home-paths`: `$DSH_HOME` o `~/.dsh`, igual en los tres sistemas;
  - `apps/desktop/src/paths.ts`: el perfil de escritorio vive en `~/.dsh/profiles/desktop`;
  - `packages/boot/app-boot/src/profile-context.ts`: suma `$DSH_HOME/cordis.patch.yml` como capa del usuario;
  - `packages/boot/hmr`: lo vigila;
  - el template `templates/mcp/cordis.patch.yml` y el README de `packages/mcp/mcp-client` (stdio: `command`/`args`/`env`/`cwd`).
- Se edita como texto entre marcas (como el TOML de Codex) porque el usuario y dsh pueden tener `!!js` y comentarios en ese archivo.

**Verificado**
- pytest 35/35. Dos tests nuevos:
  - DeepSeek Harness: agrega sin tocar `!!js` ni comentarios, no duplica, al sacar queda idéntico, rechaza YAML inválido o que no es lista, y acepta `[]`.
  - cloudflared en macOS: acepta el hash del binario interno o el del `.tgz`; con un hash que no coincide no deja nada.
- Instalación real del `.tgz` de macOS arm64 desde GitHub con el SHA256 publicado: instala, y con un hash falso no instala.
- Tarjetas en Chromium.
- No probado con la app real de DeepSeek Harness ni con Manus.

## 2026-10-04 — v0.03.1: harness del chat, cambios del grafo con aprobación, formato OKF y Fact check

Pedido del usuario: (1) mejorar el harness para que el chat entienda el pedido y lo resuelva sin dar vueltas, y que las respuestas soporten HTML, aplicando lo que sirva del informe `mejora-harness-brain-grafico.md`; (2) sacar de la tarjeta de Manus Studio el comando y los argumentos, que se repetían más abajo; (3) adaptar el informe de formato (OKF) y sumar fecha de creación y de última actualización; (4) implementar completo el informe de Fact check; (5) docs, changelog, nota `brain-project` por el conector `brain (cloud)`, PR, revisión y merge.

**Qué cambió**
1. **Harness del chat** (`chat.py`, `chat.html`).
   - `HARNESS`: reglas de trabajo cortas al principio del system prompt (entender el resultado buscado, una sola pregunta y solo si cambia el resultado, tools justas, no decir que cambió algo sin OK, responder con el resultado primero y una línea de qué cambió).
   - En el loop: una tool con los mismos argumentos no se vuelve a ejecutar en la misma respuesta (tres repeticiones cortan), y si se acaban las vueltas o el modelo usó tools sin decir nada, hay una vuelta final sin tools para que conteste.
   - **HTML en las respuestas**: tablas, `<details>`, `<mark>`, `<kbd>`, colores y `<svg>` simples, con DOMPurify más estricto: sin formularios, iframes ni `<style>`, sin imágenes de otros orígenes (una página guardada con instrucciones escondidas no puede hacer que el modelo filtre datos en la URL de una imagen) y sin estilos con `url()` o `position: fixed`. `.body` con `contain: content`.
2. **Cambios del grafo con propuesta, imagen y aprobación** (`graph_proposals.py`, tools `propose_graph_change` e `inspect_graph_region`, `/api/graph/proposals/*`).
   - Del informe se tomó la primera entrega que recomienda: agregar y sacar conexiones (`related`). Validación contra el grafo real, SVG propio con verde/rojo punteado y leyenda, aprobación por id (no se reinterpreta el texto), versión por sha de cada archivo (`stale` si cambió), todo o nada, doble aprobación sin efecto, `undo`, historial con op `graph`.
   - Tarjeta en el chat (Aprobar / Rechazar / Deshacer / Ver en el grafo) y panel de pendientes arriba de la vista Grafo (para las que proponen los agentes por MCP).
   - No se tomó: render de la imagen con el D3 del navegador (un SVG generado en Python sale igual en el chat, en Grafo y para un agente, y es exactamente la versión validada), OpenTelemetry, ni cambios de layout/clustering.
3. **Manus Studio** (`dashboard.html`): la tarjeta queda con los pasos y el estado; el comando y los argumentos se copian de «Cualquier otro cliente MCP», más abajo. Textos y docs actualizados.
4. **Formato de las notas, perfil OKF** (`vault.py`, `chunking.py`, `scrape.py`, `server.py`).
   - `type`, `created` y `updated` en cada nota, completados por `vault.stamp()` en cada escritura editando solo esas líneas. `created` sobrevive a reescrituras sin el campo; `updated` no se mueve por `checked_at`/`refresh_error`.
   - Ajustes → Formato de las notas: `backfill_metadata()` para las notas viejas (fechas del historial o del archivo, op `format`).
   - Plantilla de `BRAIN.md` con `type`/`title`/fechas, link Markdown estándar y una sección que explica el formato. El grafo ya aceptaba links `[x](ruta.md)`.
   - Fuentes: `type: Source`, `title`, `resource`, y `author`/`published` si la página los trae (`scrape.page_meta`).
   - Chunking por estructura (`chunk_sections`): título pegado a su primer bloque, bloques de código enteros, el chunk que arranca a mitad de sección lleva `[Sección]` adelante; la sección, el tipo y el título van a la metadata del chunk.
   - `set_frontmatter` conserva el orden de las claves (`sort_keys=False`).
   - No se tomó: `index.md` por carpeta ni `log.md` por proyecto (el informe los marca opcionales; `BRAIN.md` y el historial SQLite cumplen esa función), `sources`/`generated`/`verified` en cada nota, y el benchmark de recuperación (queda pendiente medirlo con preguntas reales).
5. **Fact check** (`factcheck.py`, vista `#factcheck`, tool `fact_check`, comando `/factcheck`, `/api/factcheck/*`).
   - Flujo del informe: afirmaciones verificables (o "no verificable" con el porqué) → búsqueda en brain con fecha y fuente → decisión de salir a internet con motivos (`no_local`, `stale`, `conflict`, `insufficient`, `no_primary`, `current`) y aviso → consultas neutral, de evidencia, de contraevidencia y de fuente primaria → lectura completa de cada página (si no, "no inspeccionada") → tipo de fuente por lo que es → independencia (mismo sitio o texto copiado = una línea) → postura con cita que tiene que estar en la página → veredicto por reglas (7 estados) → explicación del modelo sin cambiar el veredicto → limitaciones.
   - Preferencias en `data/factcheck.json` (600): Básico (nivel, actualidad, fuente primaria, contraevidencia) y Avanzado (mín./máx. de fuentes, tipos de afirmación, temas de riesgo con más rigor, regiones, idiomas, fuentes extranjeras, prioridad local, preferencia por tipo de fuente, buscador DuckDuckGo/SearXNG/Brave, dominios bloqueados, permitir internet, chat automático). "Restaurar valores recomendados" no toca la conexión con el buscador. `updated_at` visible.
   - Informe: veredicto, líneas independientes, explicación, partes, qué vino de brain y qué de internet, fuentes a favor/en contra/con límites con señales (fuente primaria, autor, fecha, vieja, republicada, no inspeccionada, solo pista, otro alcance), limitaciones, aviso de temas sensibles. Acciones: copiar (Markdown), volver a verificar, borrar, guardar una fuente en brain, bloquear un dominio. Últimos 30 en `data/factchecks.json`.
   - Chat: `/factcheck` y, si el usuario lo activa (`chat_auto`, apagado), el chat lo usa solo para datos que no están en brain.
   - Las páginas de los resultados se abren con `scrape.scrape_public` (nueva; la usa también el acceso remoto): solo direcciones públicas, validadas en cada redirección, y sin Playwright, así una página encontrada por el buscador no ejecuta JavaScript en tu máquina ni lleva a la red local. Una página que solo funciona con JS queda "no inspeccionada".
   - Para el acceso remoto, `fact_check` no está en las tools de solo lectura.
6. **Docs**: README (sección Fact check, tabla del dashboard, tools, formato, privacidad), docs (página nueva Fact check; El vault, El grafo, Chat, Tools MCP, Conectar agentes, Privacidad y seguridad), changelog v0.03.1, landing (Fact check, notas con fecha, privacidad), política de privacidad (Fact check y túnel), SECURITY.md (`v0.03.1`, propuestas del grafo, Fact check, HTML del chat), `VERSION`, CLAUDE.md, `chat.APP_GUIDE` (es/en), instrucciones del server MCP, `llms.txt`/`sitemap.xml`.

**Por qué así**
- Privacidad: brain promete no salir a internet por su cuenta. Por eso Fact check sale solo cuando el usuario verifica algo (o activa `chat_auto`), lo avisa, y nunca guarda solo. DuckDuckGo HTML por defecto porque no pide cuenta ni clave; SearXNG para quien quiere su propia instancia.
- El veredicto por reglas y la cita verificada contra el texto evitan que un modelo local chico "invente" confirmaciones: si no puede mostrar dónde lo dice la página, no cuenta.
- La aprobación del grafo sigue el mismo modelo que `propose_connection`: el agente propone, el usuario decide con un click viendo el detalle.

**Verificado**
- pytest 51/51 (16 nuevos en `tests/test_v031.py`: fechas y tipo, campos de control, backfill, chunks por estructura, ciclo de vida de propuestas del grafo con stale/undo/validaciones, tool + API, loop del chat sin repetir y con vuelta final, `/factcheck`, clasificación de fuentes e independencia, reglas del veredicto, preferencias (clave oculta, 600, reset), parser de DuckDuckGo, verificación completa con red y modelo simulados (dominio bloqueado, cita inventada que no cuenta, modo sin internet) la API en streaming y que nunca abre direcciones locales).
- Revisión propia antes del PR: resultados de búsqueda abiertos sin JS y con IP validada (antes usaban `scrape()` con Playwright), deshacer un cambio del grafo deja el archivo byte a byte (`write_file(stamp_meta=False)`), un buscador que falla con otro error no corta la verificación, `fact_check` dentro del server por stdio no importa `server.py` otra vez, etiquetas para las operaciones `graph` y `format` del historial.
- En Chromium contra el dashboard real (vault y data/ aislados, Ollama falso, SearXNG falso con tres páginas: oficial, diario y blog que contradice): propuesta en el chat con imagen, aprobar, deshacer; HTML con tabla/details/kbd/svg y sin script, imagen externa, formulario ni overlay; propuesta de un agente en la vista Grafo; Fact check completo ("probablemente respaldada": 2 líneas a favor con primaria y 1 en contra; la opinión "no verificable"; aviso de fuentes externas), preferencias, restaurar, historial, ES/EN, 390 px sin scroll horizontal; Ajustes → Formato; tarjeta de Manus. Sin errores de JS.
- No se probó contra DuckDuckGo real (la red del sandbox no lo permite) ni con un modelo real de Ollama.

## 2026-10-05 — v0.03.1.1: Fact check para todos los agentes, buscador desde Conexiones, "Sobre mí" automático, SubProject y File

Pedido del usuario: (1) que la preferencia de Fact check (verificar lo que no está en brain) valga para todos los agentes, no solo el chat del dashboard; (2) revisar si ya había otros mecanismos de búsqueda en internet además de DuckDuckGo/SearXNG/Brave; (3) que el "Sobre mí" del perfil se vaya actualizando con lo que brain aprende del usuario; (4) en el grafo, distinguir Sub-Project y File dentro de los proyectos (antes todo `projects/` era Proyecto); (5) un archivo o texto en el system prompt de los agentes con qué significa cada tipo; (6) docs, changelog, `brain (cloud)`, PR, revisión y merge.

**Qué cambió**
1. **Fact check para todos los agentes** (`server.py`): las instrucciones del server MCP (`INSTRUCTIONS`) suman `FACTCHECK_AUTO` cuando la preferencia está prendida, y `search_knowledge` agrega la sugerencia de `fact_check` en cada llamada (sin resultados, o como `note` junto a los resultados). La preferencia se llama ahora «Que el chat y todos tus agentes verifiquen…» (sigue siendo `chat_auto` en `data/factcheck.json`). `fact_check` pasó a `async` con `anyio.to_thread` para no frenar el server mientras verifica.
2. **Buscador desde las Conexiones** (`factcheck.py`, `connectors.py`, `dashboard.html`): en el repo no había otro buscador web (lo único eran `read_url`/`save_url`, que leen una URL dada), pero en el brain del usuario hay conexiones que buscan en la web (OpenSEO `get_serp_results`, Composio). Nuevo provider `connection`: se elige la tool en una lista (`GET /api/factcheck/tools`), con argumentos fijos en JSON (ej. `{"projectId": "…"}` para OpenSEO); la consulta va en el campo del esquema y las URLs se sacan del resultado. `connectors.call(..., capture_result=False)`: lo que devuelve no se captura en `knowledge/`.
3. **"Sobre mí" automático** (`memory.py`, `dashboard.py`, `dashboard.html`, `chat.py`): bloque «Lo que brain sabe de vos» al final de `profile.md`, entre marcas, que se reescribe cuando cambia la memoria activa (cualquier escritura de memoria lo agenda en segundo plano; el dashboard también lo pone al día si quedó desactualizado). Con el modelo de chat local es un párrafo; sin modelo, viñetas por categoría. El texto del usuario nunca se toca y `save_profile` conserva el bloque. En Perfil: el resumen, «Actualizar ahora» y un switch (prendido por defecto, `data/profile_settings.json`). El chat lo recibe en el contexto y los agentes lo leen en `profile.md`.
4. **Project / SubProject / File** (`vault.py`, `graph.py`, `graph.html`, `dashboard.html`, `stats.py`): el tipo dentro de `projects/` sale de la ubicación (nota principal de un proyecto, de una subcarpeta, o cualquier otra). El grafo los dibuja distinto (proyecto relleno, subproyecto hueco con contorno grueso, archivo chico y claro), con chips y colores propios, y une cada archivo y subproyecto a su proyecto con una relación «parte de». El `type: Project` que v0.03.1 puso a todos los archivos de adentro se ignora en el grafo y se corrige con Ajustes → Formato de las notas.
5. **FORMAT.md** (`vault.ensure_format_note`): guía en la raíz del vault con cada tipo, dónde va, los campos y los links; la mantiene brain (`managed: brain`, `format_version`). Además, las instrucciones del server MCP y `chat.APP_GUIDE` (es/en) explican Project/SubProject/File y apuntan a FORMAT.md. La plantilla de `BRAIN.md` también lo enlaza.
6. Docs (El vault, El grafo, Memoria, Fact check), changelog, README, CLAUDE.md, SECURITY.md (`v0.03.1.1`), `VERSION`, `llms.txt`/`sitemap.xml`.

**Por qué así**
- Las instrucciones del server MCP solo se leen al conectar; por eso la sugerencia también va en `search_knowledge`, que es justo donde un agente descubre que algo no está en brain.
- El resumen va en un bloque aparte de `profile.md` (y no reescribe el "Sobre mí"): así el texto del usuario es suyo y el resumen llega igual a todos los agentes sin una tool nueva.
- Para no romper notas existentes, la ubicación manda sobre el `Project` estampado por v0.03.1, pero cualquier otro `type` explícito gana.

**Verificado**
- pytest 60/60 (9 nuevos en `tests/test_v0311.py`: tipos por ubicación y legado, backfill que corrige, kinds y links «parte de» del grafo, FORMAT.md y respeto de `managed`, resumen automático con y sin modelo y switch, endpoint del perfil, sugerencia en `search_knowledge` según la preferencia, `fact_check` async con las preferencias, buscador por Conexiones con argumentos de OpenSEO y sin captura).
- Chromium contra el dashboard real: resumen en Perfil (y «Actualizar ahora»), buscador de Conexiones en Fact check (lista, argumentos, guardar), chips Subproyectos/Archivos en el grafo, colores en Ajustes, 390 px sin scroll horizontal, sin errores de JS.
- No probado con OpenSEO real (cobra créditos por búsqueda) ni con un modelo real de Ollama.

## 2026-10-06 — v0.03.1.2: backup automático, acceso remoto que sobrevive a que la compu se duerma, vista previa de HTML y /compact como el de Claude

Pedido del usuario (con el contexto de la nota `projects/brain-project.md` del conector `brain (cloud)`): (1) un botón en Ajustes → Backup para configurar el backup automático (carpeta, cada cuánto, nombre/versión, etc.); (2) en Conectar agente → Por URL, cuando la compu se duerme sola, al despertar la URL de Cloudflare desaparece y aparece como regenerándose, «Generar otra URL» no sirve y hay que apagarlo y prenderlo: que la URL siga viva y solo se corte si se cierra la app; (3) en el chat, mostrar el HTML generado como vista previa renderizada, con un toggle arriba a la derecha para ver el código; (4) arreglar `/compact` para que funcione como el de Claude, que el indicador de contexto se actualice y sacar la demora en responder después de compactar; (5) versión, SECURITY.md, changelog, docs, PR, merge, nota en `brain (cloud)` y base de conocimiento de DokBot.

**Qué cambió**
1. **Backup automático** (`brain_mcp/autobackup.py` nuevo, `backup.py`, `dashboard.py`, `dashboard.html`).
   - Botón «Backup automático…» en la tarjeta Backup que abre un panel: switch, carpeta (texto + «Elegir…» con un explorador de carpetas que lista el server, «Usar la de brain»), cada cuánto (cada X horas / todos los días / una vez por semana + hora y día), nombre con `{date}`, `{time}`, `{version}`, `{n}` y vista previa del próximo nombre, cuántos conservar (0 = todos), saltear si no cambió nada, incluir credenciales, «Guardar» y «Hacer uno ahora». Estado: dónde se guardan, último, próximo, errores, cuántos hay. Debajo de los botones, una línea con el resumen («Automático: los lunes a las 21:45 · próximo…»).
   - Lo corre un thread del dashboard cada 30 s. Si tocaba con la compu apagada, hace uno al abrir. Después de un error reintenta a los 15 min.
   - `backup.create()` acepta carpeta y nombre, escribe un `.part` y lo renombra al final, y nunca pisa otro archivo (`-2`, `-3`…). El manifest lleva `auto`. La lista de backups muestra también los de la carpeta del automático, con la etiqueta *auto*, y se pueden descargar, restaurar y borrar.
   - La limpieza solo borra archivos que hizo el automático (anotados en `data/backup_auto.json`), nunca otros `.zip` de la carpeta.
2. **Acceso remoto que no se cae al dormir** (`services.py`, `remote.py`, `dashboard.py`, `dashboard.html`).
   - Causa: la URL quick se buscaba en los últimos 500 renglones del log de cloudflared; al despertar, cloudflared escribe cientos de reintentos, la URL salía del buffer y el túnel quedaba en «Abriendo el túnel…» aunque siguiera vivo o se reconectara. «Generar otra URL» solo cambiaba el token y no tocaba el túnel. Si Cloudflare había borrado el quick tunnel, nada lo reabría.
   - `Tunnel.on_line()` guarda la URL cuando aparece y sigue las conexiones con Cloudflare (`connIndex`). Nuevo `RemoteWatchdog` (cada 5 s mientras el acceso está prendido): detecta que la compu durmió, espera 45 s a que cloudflared se reconecte solo (misma URL) y si no, o si el túnel ya no existe («Tunnel not found»), lo reabre; también vuelve a prender el server `--http` o cloudflared si se cerraron. Con un límite de un reinicio por minuto (cada 5 min después de 3 fallos).
   - `KeepAwake`: mientras está prendido, la compu no se duerme sola (`caffeinate -i -s -w <pid>` en macOS, `systemd-inhibit` en Linux, `SetThreadExecutionState` en Windows); la pantalla sí se puede apagar. Opción «Que la compu no se duerma sola…» (prendida por defecto, `keep_awake` en `remote.json`). Si el sistema no lo permite, lo dice y no reintenta en cada vuelta.
   - Tarjeta: estado «Reconectando…» (con la URL todavía visible), botón «Reconectar», aviso «La URL cambió» si un quick tunnel se tuvo que reabrir (con «Entendido»), y «Generar otra URL» reabre el túnel si estaba caído. Apagar pone `enabled=False` antes de cerrar los procesos para que el watchdog no los vuelva a prender.
3. **Vista previa de HTML en el chat** (`chat.html`): cuando termina la respuesta, cada bloque `html`/`svg` se muestra en un iframe `sandbox` (sin `allow-same-origin`) con `srcdoc` y una CSP propia (sin scripts ni recursos de internet). Barra con «HTML/SVG», «Copiar» y el toggle «Vista previa | Código» arriba a la derecha; si trae JavaScript, «Ejecutar scripts» lo corre en el mismo marco aislado (scripts/estilos/imágenes https, sin `fetch`). Se puede agrandar arrastrando la esquina.
4. **/compact como el de Claude** (`chat.py`, `chat.html`).
   - Prompt con secciones fijas (pedido principal, mensajes del usuario, decisiones, datos concretos, cambios con tools, pendientes, trabajo en curso). Instrucciones opcionales: `/compact enfocate en…`.
   - Antes: la transcripción se cortaba por el final (`[-num_ctx*3:]`), así que en chats largos se perdía el principio **y el resumen anterior**; y de las tools solo iba el nombre. Ahora: resumen por tramos que siempre arrastra lo acumulado (eventos `compact_progress`), y las tools con argumentos y un pedazo del resultado.
   - Auto-compact al 85% de la ventana (`BRAIN_AUTO_COMPACT`), como Claude: guarda `/compact` + resumen antes del mensaje actual y el chat lo muestra (evento `compacted`).
   - Demora después de compactar: el pedido del resumen reemplazaba el caché de Ollama, y el mensaje siguiente tenía que volver a procesar todo el system prompt (perfil, memoria, BRAIN.md, tools). Ahora `_warm()` lo precarga en segundo plano apenas termina el resumen; los fragmentos de otros chats (lo único que cambia en cada mensaje) pasaron al final del system para que Ollama reuse el resto del caché en todos los mensajes; y `keep_alive` 30m (`BRAIN_CHAT_KEEP_ALIVE`) para que el modelo no se descargue mientras se lee.
   - Indicador de contexto: el evento `usage` del compact trae el tamaño real del próximo pedido (system + resumen + tools); el chat solo deja compactar si hubo respuestas después del último resumen.
5. Docs: README (Settings, Remote access, Chat), docs del sitio (Dashboard → Backup, Chat → Vista previa y Compactar, Acceso remoto → Cuando la compu se duerme, Configuración: `BRAIN_AUTO_COMPACT` y `BRAIN_CHAT_KEEP_ALIVE`), changelog v0.03.1.2, landing (EN/ES), SECURITY.md (`v0.03.1.2`, backup automático, watchdog/keep-awake, vista previa), `chat.APP_GUIDE` (es/en), CLAUDE.md, `VERSION`, `sitemap.xml`.

**Por qué así**
- Una compu dormida no puede responder: «que la URL siga viva» se resolvió por los dos lados: evitar que se duerma sola mientras el acceso está prendido, y recuperarse sola si se durmió igual (tapa cerrada). Con un quick tunnel Cloudflare puede borrar el túnel mientras la compu duerme y la URL cambia sí o sí; por eso el aviso y la recomendación del túnel con nombre.
- El watchdog decide por el log de cloudflared (local y confiable) y no probando la URL pública desde la misma compu: una red que bloquea `trycloudflare.com` localmente haría reiniciar el túnel en loop y cambiar la URL todo el tiempo. Y no actúa hasta ver el primer `Registered tunnel connection`, así un cambio de formato del log no dispara reinicios.
- El backup automático vive en el dashboard (como el resto de los servicios) y no en un cron del sistema: no hace falta instalar nada en los tres sistemas, y se pone al día al abrir.
- La vista previa sin scripts por defecto mantiene la regla anti-exfiltración del HTML del chat (una página guardada con instrucciones escondidas no puede hacer que el modelo mande datos afuera); correr scripts es un click explícito y aun así no tiene acceso a brain.

**Verificado**
- pytest 73/73 (13 nuevos en `tests/test_v0312.py`: validación y horarios del backup automático, tick/salteo sin cambios/limpieza que no toca otros archivos/listado en la otra carpeta/carpeta desaparecida, API (`auto`, `auto_run`, `dirs`), URL que sobrevive a 800 líneas de reintentos, watchdog (dormir → espera → reabre, túnel borrado, procesos caídos, apagado), `keep_awake`, KeepAwake que no reintenta si el sistema no deja, transcripción con tools y tramos, `/compact` con instrucciones + usage + precarga, resumen por partes que arrastra el anterior, auto-compact y orden de los guardados, parte variable del system al final, sandbox/CSP de la vista previa). `scripts/smoke_mcp.py` y `scripts/check_site.py` OK; ruff (F, E9) sin errores.
- Integración real contra el dashboard con un `cloudflared` falso que publica una URL, se conecta y a los 8 s pierde la conexión con 1400 líneas de error: la tarjeta pasó a «Reconectando…» con la misma URL, a los ~50 s el watchdog reabrió el túnel (URL nueva, `prev_url` anotada) y al apagarlo no se volvió a prender.
- Chromium (1280 y 390 px, claro y oscuro): panel del backup automático (guardar, explorador de carpetas, «Hacer uno ahora», lista con *auto*), tarjeta del acceso remoto (Reconectando, Reconectar, aviso de URL cambiada, keep-awake), vista previa de HTML y SVG (sin JS: el script no corre y la imagen externa la bloquea la CSP; con «Ejecutar scripts» corre; toggle a Código). Sin errores de JS ni scroll horizontal.
- No probado: túnel real de Cloudflare ni dormir una compu real (el sandbox bloquea los quick tunnels), `caffeinate`/`SetThreadExecutionState` (en el sandbox no hay systemd: se vio el caso «este sistema no lo permite»), ni `/compact` con un modelo real de Ollama.

## 2026-10-17 — v0.03.2: archivos centrales que solo edita el usuario, editor del grafo, FACT-CHECK.md, estructura del vault, Obsidian y colores del tema automático

Pedido del usuario: (1) que la IA no pueda tocar BRAIN.md, las carpetas por defecto ni FORMAT.md, y que para editarlos haya un ícono que abra una ventana flotante; (2) un botón a la altura del título en el panel del grafo que abra una ventana flotante para editar el Markdown, para todos los .md (no carpetas ni tags); (3) en el grafo, un título corto para las fuentes en vez de la URL; (4) FORMAT.md predefinido como BRAIN.md y una estructura bien definida (de BRAIN.md salen las carpetas base, FORMAT, profile; cada proyecto con sus carpetas y archivos; archivos y proyectos unidos por tags) para que la IA sepa cómo conectar; (5) corregir los colores al cambiar solo entre tema claro y oscuro; (6) un acceso ocultable en el sidebar para abrir el vault en Obsidian, ordenado; (7) un FACT-CHECK.md que salga de BRAIN.md (al nivel de FORMAT.md), unido a la vista Fact check y más detallado, que lean las IAs cuando el vault no alcanza y tienen que ir a internet; (8) docs, changelog, SECURITY, README, nota en `brain (cloud)`, PR y merge.

**Qué cambió**
1. **Archivos centrales** (`vault.py`, `server.py`, `graph_proposals.py`, `organize.py`): `CORE_FILES` (BRAIN.md, FORMAT.md, FACT-CHECK.md) y `BASE_DIRS` (projects, skills, memory, knowledge, knowledge/sources). `vault.agent_guard()` en todas las tools que escriben (también el chat, que usa las mismas tools, y el acceso remoto): no se pueden escribir, editar, cambiar el frontmatter, borrar, restaurar, mover ni pisar moviendo otra nota encima; una carpeta tampoco se trata como nota. El error le dice al agente que se lo pida al usuario. `propose_graph_change` no acepta un archivo central como origen. `move_file` ya no borra una carpeta base que queda vacía.
2. **Editor del grafo** (`graph.html`, `vault.raw_file/user_save`, `GET /api/vault/raw`, `POST /api/vault/save`): lápiz al lado del título (candado en los archivos centrales, con una nota que lo explica; las carpetas base muestran que la IA no las puede mover) que abre una ventana flotante con el Markdown entero, pestaña de vista previa, Guardar (`Ctrl/⌘+S`), Cancelar/Esc (avisa una vez si hay cambios), y control de versión (`stale` si la nota cambió mientras se editaba). Editar FORMAT.md o FACT-CHECK.md los pasa a `managed: user`, así brain no pisa lo del usuario en una versión nueva de la plantilla (lo avisa antes y después).
3. **Fuentes con título corto** (`graph.short_label`): el título de la página sin el nombre del sitio, o dominio · final de la URL (o solo el final si no entra), recortado a ~30 caracteres en una palabra. El panel muestra el título completo y la búsqueda también lo usa.
4. **Estructura** (`vault.py`, `graph.py`):
   - BRAIN.md con un bloque de brain entre marcas (links a FORMAT.md, FACT-CHECK.md, profile.md y las carpetas base); en un BRAIN.md existente se agrega sin tocar el texto del usuario y se sacan solo las líneas de plantillas viejas que el bloque reemplaza.
   - FORMAT.md v3: árbol de la estructura, qué no se puede tocar, dónde va cada nota nueva, tipos, campos con un ejemplo y cómo conectar (el proyecto y sus archivos llevan el tag del proyecto; links; `related` al crear y `propose_graph_change` después).
   - Grafo: nodos `core` (FORMAT.md, FACT-CHECK.md) unidos a BRAIN.md («estructura»), carpetas base siempre visibles aunque estén vacías, y sin «menciones» duplicadas desde BRAIN.md o las guías.
5. **Tema automático** (`graph.html`, `dashboard.html`): el grafo calculaba los colores de los nodos al dibujar y no se enteraba del cambio de tema del sistema (quedaban nodos negros sobre fondo oscuro). Ahora repinta con `matchMedia` y con el evento `storage` de `brain-theme` (el dashboard ya no recarga el iframe), tiene `color-scheme`, y Ajustes → colores del grafo muestra los valores por defecto del tema actual (`GRAPH_MONO_DARK`).
6. **Abrir en Obsidian** (`obsidian.py` nuevo, `GET /api/obsidian`, `POST /api/obsidian/open`, ítem `obsidian` del sidebar): detecta Obsidian (macOS, Windows, Linux con Flatpak/Snap), agrega el vault a `obsidian.json` (backup `.bak-brain`, escritura atómica, solo con la app cerrada; nunca toca otros vaults; JSON inválido → no escribe), crea una vez `vault/.obsidian/` (links Markdown estándar y colores del grafo por carpeta) y abre `obsidian://open?path=<vault>/BRAIN.md`. Sin Obsidian: diálogo con la descarga y la carpeta a abrir; con la app abierta y el vault sin registrar: pide cerrarla (o «Probar igual»). Se ordena y oculta en Ajustes → Sidebar como las vistas. `.obsidian/` no cuenta en la firma del backup automático ni aparece en el grafo.
7. **FACT-CHECK.md** (`vault.py`, `factcheck.py`, `server.py`, `chat.py`): guía detallada (primero brain; cuándo salir a internet y sin datos personales en las búsquedas; consultas neutral/evidencia/contraevidencia/fuente primaria; jerarquía de fuentes, independencia, citas de ≥4 palabras, alcance; las 7 palabras del veredicto y sus reglas; cómo responder sin guardar nada) más un bloque con las preferencias de la vista Fact check en palabras, que `factcheck.save_prefs()` reescribe (`prefs_summary`, sin la clave de Brave). Se lo señalan a los agentes `server.INSTRUCTIONS`, la doc de `fact_check` y `search_knowledge` sin resultados; el chat lleva un recordatorio en cada respuesta y la guía entera con `/factcheck` o la verificación automática; el harness del chat suma las reglas de los archivos centrales y de FORMAT.md.
8. Docs: README (Graph, Open in Obsidian, tema, Fact check con FACT-CHECK.md, estructura y archivos centrales, privacidad), docs del sitio (El vault: estructura y archivos centrales; El grafo: tipos, fuentes, editar una nota; Dashboard: tema y Abrir en Obsidian; Fact check: FACT-CHECK.md; Seguridad), changelog v0.03.2, landing (EN/ES), SECURITY.md (`v0.03.2`, archivos centrales, editor, Obsidian), `chat.APP_GUIDE` (es/en), CLAUDE.md, `VERSION`, `sitemap.xml`. `ui.js`: los diálogos cortan textos largos (rutas).

**Por qué así**
- La protección va en las tools (`agent_guard`) y no en `vault.write_file`: brain mismo mantiene esos archivos, y el dashboard es el usuario. Así ninguna vía de IA (agentes locales, chat, URL remota) los toca y la edición del usuario sigue en el historial.
- BRAIN.md se migra agregando un bloque entre marcas en vez de reescribirlo: es el índice del usuario y suele tener cosas suyas.
- FACT-CHECK.md repite el método de la vista como texto porque los agentes por MCP leen el vault, no el dashboard; el bloque de preferencias generado evita que la guía y la vista digan cosas distintas.
- Obsidian: el registro se hace en su `obsidian.json` porque `obsidian://open?path=` solo abre vaults que Obsidian ya conoce; con la app abierta no se escribe porque la reescribe al cerrar.

**Verificado**
- pytest 86/86 (13 nuevos en `tests/test_v032.py`: archivos centrales y bloque de BRAIN.md idempotentes, migración que conserva el texto del usuario, las 7 tools rechazan los centrales y carpetas, mover la última nota no borra la carpeta base, propuestas del grafo, editor (`stale`, `managed: user`, solo .md) y su API, sincronización de preferencias en FACT-CHECK.md (y sin marcas no se toca), chat y server señalan FACT-CHECK.md, estructura del grafo con carpetas vacías, títulos cortos, Obsidian (no instalado, registro sin tocar otros vaults + backup + `.obsidian/` una sola vez, app abierta, JSON inválido) y su API). `scripts/smoke_mcp.py` y `check_site.py` OK; ruff F/E9 sin errores nuevos.
- Chromium contra el dashboard real: cambio del tema del sistema claro → oscuro → claro con el grafo abierto (antes nodos negros sobre fondo oscuro; ahora repinta), editor de BRAIN.md y FORMAT.md (guardar, vista previa, `managed: user`, Esc), candado y nota en los centrales, títulos cortos de fuentes, Obsidian sin instalar (diálogo con la carpeta), ocultar el ítem desde Ajustes, colores de Ajustes en oscuro, 390 px sin scroll horizontal, sin errores de JS.
- No probado con Obsidian real (no está en el sandbox): el registro se probó con un `obsidian.json` falso.

## 2026-10-18 — v0.03.3: barra de menú macOS, notch y LM Studio

**Qué cambió**
- **Barra de menú (macOS)** (`brain_mcp/menubar_mac.py`, `dashboard.py`): proceso aparte al arrancar el dashboard; menú con nombre + versión, Open (panel web), Notifications, Settings, Updates y Close (`POST /api/quit` con `X-Brain: 1`). Dependencias opcionales `uv sync --group macos` (`rumps`, `pyobjc-framework-Cocoa`). `BRAIN_NO_MENUBAR=1` lo apaga.
- **Notch**: el mismo proceso consulta `/api/activity`, avisa con `NSUserNotification` y abre un panel oscuro centrado arriba (AppKit) con accesos al panel, grafo y chat.
- **LM Studio** (`brain_mcp/lmstudio.py`, `brain_mcp/llm_providers.py`, `services.LmStudio`, Ajustes → LM Studio): URL en `data/lmstudio.json` (solo localhost / `*.local`), servicio en el Panel y popover de servicios; modelos vía `/v1/models` y chat por `/v1/chat/completions`. En el selector del chat y en Ajustes → Contexto se muestran como `Ollama · …` / `LM Studio · …` (`name` interno `proveedor:id`). Embeddings y `nomic-embed-text` siguen en Ollama.
- Docs: README, changelog v0.03.3, SECURITY.md (LM Studio URL, menubar), `chat.APP_GUIDE`, `VERSION` v0.03.3, `tests/test_v033.py`.

**Por qué**
- Pedido del usuario: app más nativa en macOS y modelos locales sin depender solo de Ollama para el chat.

**Verificado**
- `pytest tests/test_v033.py` (validación de URL LM Studio y refs de proveedor).

## 2026-10-18 — CI: servicio lmstudio en test del dashboard

- **`tests/test_dashboard.py`**: el set de servicios en `/api/status` incluye `lmstudio` (v0.03.3); el test seguía esperando solo chroma, ollama, inspector, remote_mcp y tunnel.

## 2026-10-18 — v0.03.3.1: app de escritorio (barra de menú / bandeja, avisos del sistema, notch y logs propios) y descargas por sistema en la landing

Pedido del usuario: la barra de menú y el notch de la v0.03.3 (pedidos a Cursor) no aparecían. Que en lugar de eso brain tenga una **app de escritorio** como OpenCue (Rust + Tauri): se sigue pudiendo usar `brain` en la consola, pero el instalador también instala la app, y al cerrarla queda el ícono en la barra de menú (macOS) o la bandeja (Linux, Windows), para que funcionen las notificaciones del sistema y el menú. Los logs tienen que incluir los de la app. Al final: actualizar el proyecto brain-project en brain, changelog, README, docs; explicar en la página y en GitHub que hay versión de terminal con dashboard web y versión app, y que la landing detecte el sistema y muestre la descarga de cada uno.

**Por qué no aparecía en la v0.03.3** (causas probables, sin poder probarlo en una Mac)
- Era un proceso auxiliar de Python (`menubar_mac.py`, `rumps` + `pyobjc`) en el grupo opcional `macos`. `brain update` / «Actualizar y reiniciar» corrían `uv sync` sin `--group macos`, que **desinstala** esas librerías; el proceso hacía `sys.exit(0)` sin decir nada (y con `stderr` a `DEVNULL`).
- `rumps.notification` necesita un bundle con identificador (un `python` suelto no lo tiene) y el panel del notch se tocaba desde un thread que no era el principal (AppKit no lo permite); los «accesos» del panel eran etiquetas sin acción, no botones.
- Se reemplaza todo por una app de verdad. Se borró `brain_mcp/menubar_mac.py`, el grupo `macos` de `pyproject.toml`/`uv.lock` (se regeneró) y `BRAIN_NO_MENUBAR`.

**Qué cambió**
1. **App de escritorio** (`apps/desktop/`, Tauri 2 + Rust, binario `brain-app`, identificador `app.brain.desktop`):
   - `backend.rs`: busca la instalación (`BRAIN_HOME`, `~/.brain` o un clon sobre el ejecutable); si no hay dashboard en el puerto (`BRAIN_PORT`, 8765) corre `brain.sh --no-browser` (`brain.ps1` en Windows) con `BRAIN_APP=1` en su propio grupo de procesos, con el PATH arreglado (una app GUI de macOS arranca con un PATH mínimo); espera a que responda (hasta 3 min, la primera vez se baja todo) y lo apaga al salir **solo si lo prendió ella** (`POST /api/quit`, y si no sale en 12 s mata el grupo). Si ya había un dashboard (terminal), lo usa y lo deja.
   - `lib.rs`: ventana principal (pantalla de arranque local → `location.replace` al dashboard), `window.__BRAIN_APP__ = true`, ícono en la bandeja con el menú pedido: versión (deshabilitado) · divisor · **Open, Notifications, Settings, Updates**, Notch… · divisor · **Close**; Notifications y Updates abren Ajustes y llevan a la tarjeta / pulsan «Buscar actualizaciones». Cerrar la ventana la esconde (`close_to_tray`; en macOS también saca el ícono del Dock). Instancia única. SIGTERM/SIGINT/SIGHUP cierran igual que Close. Links a otros sitios y `target=_blank` se abren en el navegador del sistema.
   - `watch.rs`: cada 5 s `GET /api/app` + `GET /api/activity?after=`; mismos criterios que el dashboard (un `move` cuenta una vez, más de 3 cambios en un solo aviso, una avalancha en uno con el total, al arrancar no avisa de lo viejo). Manda la notificación del sistema, pone `●` en el ícono 8 s (título en macOS, tooltip en Linux/Windows) y abre el notch. Idioma del aviso: el del sistema.
   - `notch.rs` + `ui/notch.*`: ventana oscura sin bordes, siempre arriba, arriba al centro del monitor, con los últimos cambios y **botones** Dashboard / Graph / Chat / Settings que abren esa vista en la ventana principal; se cierra sola a los 9 s si el puntero no está encima (Esc o × también).
   - `applog.rs`: `data/logs/app.log` (rota a 1 MB) con el arranque, las acciones de la bandeja, los avisos, los errores y la salida del dashboard (prefijo `[dashboard]`).
   - Permisos: `capabilities/local.json` (páginas propias: `core:default`) y `capabilities/dashboard.json` (el dashboard en `127.0.0.1`: solo `core:app:allow-version`; los comandos propios son `test_notification`, `open_view`, `hide_notch`, `notch_lines`, `retry_start`). CSP estricta para las páginas locales.
   - Pantalla de error con el comando de instalación si brain no está instalado.
2. **Python** (`brain_mcp/appmode.py` nuevo, `dashboard.py`, `dashboard.html`, `backup.py`):
   - `data/app_settings.json` (avisos por tipo, notch, cerrar a la bandeja; validado, solo booleanos) con `GET/POST /api/app` (POST con `X-Brain`), incluido en los backups. `/api/version` suma `app`.
   - **Logs → App**: `GET /api/logs/app` y una entrada «App» en `/api/status` (solo si corre dentro de la app o ya hubo un log); no aparece en el Panel ni cuenta para la salud.
   - Ajustes → Notificaciones, dentro de la app (`window.__BRAIN_APP__`): las preferencias van al server, no se usa la Notification API (la página no consulta nada: lo hace la app), y aparecen los interruptores del notch y de «cerrar a la bandeja». Textos en es y en.
3. **Instaladores**: `install.sh` e `install.ps1` bajan la app del último release después de las dependencias (macOS: `.dmg` montado con `hdiutil` → `~/Applications/brain.app` y se saca la cuarentena; Linux x86_64: `.AppImage` + entrada `.desktop` + ícono; Windows: `x64-setup.exe` en silencio, instalación de usuario). Best-effort: si el release no la trae, avisa y sigue. `--no-app` / `BRAIN_NO_APP=1` la saltea (el CI la usa). `brain app` (`brain.sh` y `brain.ps1`) la abre con `BRAIN_HOME` puesto; `brain uninstall` la saca (en Windows, desde Aplicaciones).
4. **CI y release**: `ci.yml` suma el job «App de escritorio» (fmt, clippy `-D warnings` y tests en Ubuntu, macOS y Windows); `release.yml` suma el job que arma `.dmg` (universal), `.AppImage` + `.deb` y `setup.exe` con `cargo tauri build` y los sube al release que se publica. `scripts/check_site.py` comprueba que `tauri.conf.json` y `Cargo.toml` tengan la versión de `VERSION` sin ceros (`v0.03.3.1` → `0.3.3-1`).
5. **Landing** (`docs/index.html`): la tarjeta de instalación pasó a «Descargar brain»: detecta el sistema en el navegador (macOS / Windows / Linux; en celular avisa que se abra en la compu), muestra primero el botón de descarga de ese sistema con el nombre real del archivo (`api.github.com/.../releases/latest`; si falla, enlaza a la página de releases), pestañas para cambiar de sistema, el comando de terminal de ese sistema con «Copiar», la nota del sistema (firma, git, AppIndicator) y la explicación de las dos formas de usarlo (app o versión de terminal con dashboard web). EN/ES. La política de privacidad lo menciona (el pedido a la API de GitHub).
6. **Docs**: README (qué es, instalación, «The desktop app», `brain app`, solución de problemas), docs del sitio (página nueva «Desktop app» / «App de escritorio», instalación, comando, configuración, dashboard), changelog v0.03.3.1, `llms.txt` y `sitemap.xml` regenerados, SECURITY.md (versión, la app y sus permisos, ajustes), `chat.APP_GUIDE` (es/en, reemplaza lo de macOS), CLAUDE.md, `VERSION`, tests.

**Por qué así**
- La app es un **shell** y no una reescritura: el dashboard, las tools y los datos siguen siendo Python; así hay un solo comportamiento y la versión de terminal no cambia. Es el mismo patrón que OpenCue (ventana + bandeja que sigue al cerrar), pero con el dashboard local en la ventana en vez de una UI propia.
- Los ajustes de avisos viven en el server (no en `localStorage`) porque con la ventana cerrada el shell no puede leer el almacenamiento de la página, y es el shell quien avisa.
- El contenido que carga la ventana (el dashboard, que muestra notas y respuestas de modelos) no recibe ningún permiso de plugins ni de shell; solo los comandos propios de la app.
- El menú de la bandeja está en inglés (los nombres que pidió el usuario) y no se traduce: el shell no ve el idioma elegido en el dashboard.
- El instalador baja un `.dmg` y no un `.app.tar.gz` porque sin el updater de Tauri (no hay claves de firma) el release no trae el `.tar.gz`; además el `.dmg` se monta sin root.
- La app no se actualiza sola: lo que cambia seguido (todo el Python) se actualiza con «Actualizar y reiniciar»; el shell cambia poco y se actualiza volviendo a correr el instalador.

**Verificado**
- `pytest` 94/94 (7 nuevos en `tests/test_v0331.py`: valores por omisión y validación de `app_settings.json`, archivo corrupto, cola del log y entrada «App», API `/api/app`, `/api/logs/app`, `/api/version.app`, POST sin `X-Brain` rechazado, ajustes en el backup). `check_site.py` y `build_site_files.py` OK; `bash -n` de `install.sh` y `brain.sh`; YAML de los workflows.
- App en Linux (Ubuntu 24.04, WebKitGTK, bajo Xvfb): `cargo clippy -D warnings` y 4 tests de `watch.rs` (qué se avisa, agrupar, `move`, avalancha); corrida real: arranca el dashboard con `BRAIN_APP=1`, lo espera, carga el dashboard en la ventana, un cambio en el vault dispara la notificación y el notch (captura de pantalla: panel arriba al centro con los cambios y los 4 botones), con SIGTERM apaga el dashboard y Chroma sin dejar procesos, y si ya había un dashboard lo usa y no lo toca. Logs → App y Ajustes → Notificaciones en modo app revisados con Chromium (sin errores de JS). Landing con user agents de macOS, Windows, Linux y iPhone y la API de GitHub simulada: detecta bien, el botón apunta al archivo correcto, sin errores de JS; capturas en 1280 y 390 px.
- Empaquetado en Linux: `cargo tauri build --bundles deb,appimage` arma `brain_0.3.3-1_amd64.deb` (3 MB) y `brain_0.3.3-1_amd64.AppImage` (78 MB), con los nombres que busca el instalador (`amd64.AppImage`). Probando el AppImage de verdad apareció un error que el binario suelto no mostraba: el runtime del AppImage exporta `PYTHONHOME`, `PYTHONPATH`, `LD_LIBRARY_PATH`, `GTK_*`, `APPDIR`… y el dashboard heredaba eso (`No module named 'encodings'`: Python buscaba su biblioteca estándar dentro del AppImage; también habría roto Chroma, Ollama y git). `backend.rs` ahora le saca al proceso hijo esas variables y las entradas de `PATH` / `LD_LIBRARY_PATH` / `XDG_DATA_DIRS` que apuntan al AppImage (con test). Con eso el AppImage arranca el dashboard, avisa, abre el notch y cierra sin dejar procesos.
- **No probado**: macOS y Windows (la app compila y corre los tests en el CI de los tres sistemas, pero no se vio una ventana, un ícono de bandeja ni una notificación reales ahí), el ícono de la bandeja en Linux (Xvfb no tiene bandeja), el panel pegado al notch físico de un MacBook, el `.dmg` y el `setup.exe` (solo se armaron `.deb` y `.AppImage`; el workflow de release no corrió) y los pasos de app de `install.sh` / `install.ps1` contra un release real (todavía no existe uno con la app). Hasta que se publique el release con los instaladores, `install.sh` dice que «el release todavía no trae la app» y sigue.

## 2026-10-18 — v0.03.3.1 (arreglo del CI + pasar de la terminal a la app)

Pedido del usuario: el CI de `main` falló tras el merge (Tests y App de escritorio en Windows) y pidió una opción en Ajustes, para la versión de terminal con dashboard web, que traslade a la app de escritorio.

**Qué falló y cómo se arregló**
- `tests/test_v0331.py::test_log_tail_and_service_entry` (Windows): el test escribía el log con la codificación por omisión (cp1252) y `appmode.log_lines` lo lee en UTF-8; los tests ahora escriben en `utf-8` (el log real lo escribe la app en UTF-8).
- `backend::tests::appimage_entries…` (Rust, Windows): el test armaba el PATH con `:` y rutas Unix; ahora arma los valores con `std::env::join_paths`, válido en los tres sistemas. El código no cambió.

**Nuevo: Ajustes → App de escritorio (solo en el dashboard web)**
- `GET /api/app` suma `installed`; `POST /api/app/handoff` (con `X-Brain`): si la app está instalada (`appmode.installed_path()`), lanza un proceso aparte (`appmode.handoff`) que espera a que el puerto del dashboard quede libre y recién ahí corre `brain.sh app` (`brain.ps1 app`), y cierra el dashboard (`/api/quit`). Así la app arranca su propio dashboard y no usa el de la terminal justo cuando se apaga. `already_app` dentro de la app, `not_installed` si falta.
- La tarjeta pide confirmación; si la app no está instalada muestra el enlace al release. Textos es/en; README, docs del sitio y `chat.APP_GUIDE` lo mencionan.
- Verificado: pytest 95/95; Chromium (tarjeta y diálogo, sin errores de JS); traspaso real con una «app» falsa en `~/.local/opt/brain`: el dashboard se cerró y la app se lanzó. No probado con la app real ni en macOS/Windows.

## 2026-10-18 — v0.03.3.1: el instalador moría en silencio si el release no trae la app

Reporte del usuario (Mac): después de actualizar, `brain app` decía que la app no estaba instalada y el instalador terminaba sin avisar nada (sin «brain instalado» ni aviso de la app).
- **Causa**: en `install_app` (`install.sh`), cuando el último release existe pero no tiene archivos (la v0.03.3 de Cursor), `grep -o` no encuentra nada y devuelve 1; con `set -euo pipefail` eso termina el script. Se agregó `|| true` a los cuatro pipelines de `tag`, `urls` y `url`. Verificado ejecutando la función con un release sin archivos: avisa «el release todavía no trae la app» y el instalador llega al final. `install.ps1` no tenía el problema (usa `try/catch`).
- **Lo que falta para que la app se instale**: publicar el release v0.03.3.1 en GitHub; `release.yml` arma y sube los instaladores al publicarlo. Hasta entonces el instalador avisa y sigue.

## 2026-10-19 — v0.03.3.2: el notch sale de la barra, con el grafo, y el aviso es del sistema o del notch

Pedido del usuario: el notch se veía como un cuadrado debajo de la barra de menú. Que al abrirse crezca desde el notch (el negro lo tapa, como en la referencia de notchi), que un clic en el ícono de brain lo abra y el clic derecho muestre el menú (sin la opción Notch), que el panel no tenga los botones y muestre el grafo, con un ícono de notificaciones en el encabezado, y que en Ajustes haya un switch entre notificación del sistema y notch. El aviso del notch tiene que animarse y ocupar mucho menos que el grafo.

**Qué cambió**
1. **Notch** (`apps/desktop/src-tauri/src/notch.rs`, `ui/notch.html`, `notch.css`, `notch.js`): ventana transparente, arriba al centro. En macOS queda por encima de la barra de menú (`NSStatusWindowLevel`) para que el negro del panel coincida con el del notch y la animación crezca hacia abajo (el borde de arriba es recto; abajo, redondeado). Dos tamaños: el aviso (~308×76) y el grafo (~460×312). El aviso se cierra solo a los 7 s; el grafo, con Escape, al perder el foco o con otro clic en el ícono. El encabezado del grafo tiene una campana que vuelve al aviso chico. Un doble clic en un nodo abre la vista Grafo. El grafo lo pide la app a `GET /api/graph` (`notch_graph`) y la página no tiene red: se quedan proyectos, archivos, memoria, skills y perfil (hasta 42 nodos), sin el índice ni tags.
2. **Ícono** (`lib.rs`): clic izquierdo abre o cierra el notch con el grafo; clic derecho, el menú (Open, Notifications, Settings, Updates, Close). Se sacó «Notch…». En Linux la bandeja no distingue el clic y el menú sigue saliendo con el izquierdo.
3. **Un solo canal** (`appmode.py`, `watch.rs`, Ajustes → Notificaciones): `channel` es `"system"` o `"notch"` (en macOS, notch si no hay nada guardado; un `notch: true/false` de la v0.03.3.1 se lee una vez). El aviso del sistema y el del notch no salen juntos. «Probar» respeta el canal.
4. Docs: README, docs del sitio (App de escritorio), changelog v0.03.3.2, SECURITY.md (`v0.03.3.2`, el notch lee `/api/graph` por el proceso de la app), `chat.APP_GUIDE` (es/en), CLAUDE.md, `VERSION` → `v0.03.3.2` (`0.3.3-2` en Tauri), `llms.txt`.

**Por qué así**
- El cuadrado de antes estaba debajo de la barra porque la ventana no la tapaba: el negro del notch y el del panel quedaban separados. Subir la ventana y animar el tamaño hace que se vea una sola pieza.
- El grafo en el notch reemplaza a los cuatro botones: el clic ya eligió «ver brain», y la campana es el camino de vuelta a los cambios, en chico.

**Verificado**
- `pytest -q` 95 passed (`test_handoff_api` se dejó afuera en esta Mac porque `~/Applications/brain.app` existe y el test espera `installed is False`; el resto de `tests/test_v0331.py` cubre el canal `system`/`notch` y la migración del booleano viejo). `scripts/check_site.py`: 4 páginas, versión v0.03.3.2, OK.
- App: `cargo clippy --tests -- -D warnings` y `cargo test` (6 tests, entre ellos el grafo del notch que deja proyectos y saca el índice).
- Chromium: vista previa del aviso (franja negra chica, dos renglones, punto que pulsa) y del grafo (encabezado con la campana, nodos en abanico). Ajustes → Notificaciones muestra «Avisos en» Sistema / Notch; `POST /api/app` con `channel` system y de vuelta notch responde y queda persistido.
- **No probado**: el notch sobre la barra de menú real de un MacBook (la ventana se posiciona en Rust; la vista previa es HTML), el clic de la bandeja, ni una notificación del sistema en macOS. Linux sigue abriendo el menú con el clic izquierdo.
- El CI de `596d043` falló solo en `cargo fmt --check` (los tres sistemas). `cargo fmt` dejó `lib.rs` y `notch.rs` en el formato que pide el workflow; el resto de los jobs (tests, instaladores, sitio) ya estaba en verde.
- El segundo CI falló en Clippy de Linux y Windows: al sumar `objc2` las dependencias comunes (plugins de Tauri, `serde_json`, `ureq`, `chrono`, `sys-locale`) habían quedado bajo `target_os = "macos"`. Vuelven a `[dependencies]`; `objc2` queda solo en macOS.

## 2026-10-19 — v0.03.3.3: la app se actualiza con brain, el notch con animación de verdad y el ícono con la versión correcta

Reporte del usuario (Mac): los cambios de la v0.03.3.2 «no se aplicaron»: el notch seguía siendo el cuadrado con los cuatro botones, el aviso del notch saltaba junto con el del sistema, un clic en el ícono abría el menú, y después de «Actualizar y reiniciar» el ícono quedaba en la versión vieja y la app en la nueva (había que cerrarla y abrirla a mano).

**Causa raíz** (no era el código de la v0.03.3.2, que está en `main` y compila en los tres sistemas): la app de escritorio son dos cosas, el Python (dashboard) y el binario Rust (bandeja, notch, avisos). «Actualizar y reiniciar» y `brain update` hacen `git pull` y reabren el dashboard, pero el binario de la app sigue siendo el instalado: la ventana mostraba el Python nuevo (la tarjeta de Ajustes con el switch Sistema/Notch ya estaba) y el shell viejo seguía avisando con los dos canales, con el notch viejo y con el título del menú de la versión anterior.

**Qué cambió**
1. **La app se actualiza sola** (`selfupdate.rs`, `lib.rs::sync_version`, `Backend::spawn_app_update`): `GET /api/app` trae `version`; en cada vuelta de `watch.rs` el shell actualiza el título del menú y, si la versión del código es mayor que la suya (`0.3.3-3` ↔ `v0.03.3.3`), lanza `brain app-update <pid>`, avisa («Actualizando la app de brain…») y se cierra. `brain app-update` (`brain.sh` / `brain.ps1`) espera a que el pid termine, corre `BRAIN_APP_ONLY=1 install.sh` / `install.ps1` (nuevo: solo baja la app del último release, no toca el código ni las dependencias) y vuelve a abrir la app: ícono y ventana quedan en la misma versión. A mano (sin pid) cierra antes la app abierta. Guardas: `data/app_update.json` no reintenta la misma versión antes de 6 h (el release puede no traer la app todavía: en ese caso reabre la que había y no entra en un bucle), no toca una app corrida desde `target/` (desarrollo) y `BRAIN_NO_APP_UPDATE` lo apaga.
2. **Notch con animación por CSS** (`notch.rs`, `ui/notch.*`): antes Rust cambiaba el tamaño de la ventana 13 veces (a saltos y con el WebView redibujando). Ahora la ventana es transparente, arriba al centro, del tamaño de la isla + 20 px de margen (para el rebote del resorte), y la página anima `width/height/border-radius` con un resorte suave en la GPU; Rust la achica cuando se asienta y la esconde después del cierre (`notch-hide`). En macOS la isla sale del notch físico (`notch_height()` = `safeAreaInsets` de la primera pantalla) con los hombros cóncavos donde se une al borde; sin notch (o en otra pantalla) se dibuja sola desde arriba; en Windows/Linux baja debajo del panel. El encabezado es una fila de la altura de la barra con el nombre a la izquierda y la campana (con globito) a la derecha, dejando libre el centro donde está el notch. El aviso es una tira de 2 renglones; el grafo, 500×300.
3. **Con vida**: el punto del encabezado respira y late con un cambio nuevo, la campana suena, las líneas entran deslizándose (verbo + ruta), y el grafo entra nodo por nodo, se mueve apenas, late en lo que acaba de cambiar (halo) y manda una chispa por un enlace. Un clic en un nodo abre el grafo completo (antes doble clic). Se cierra solo: 6,5 s el aviso, 14 s el grafo, y nunca con el puntero encima. Respeta `prefers-reduced-motion`.
4. **Dónde**: se abre en la pantalla del puntero (`cursor_position` + `monitor_from_point`). En Linux la bandeja no da eventos de clic: el menú suma «Notch…» (solo ahí; en macOS y Windows el menú sigue sin esa opción, como se pidió).
5. **Ventana del notch `resizable(true)`**: GTK ignora `set_size` en una ventana no redimensionable (en Linux quedaba un rectángulo transparente de 540×354 sobre la pantalla durante el aviso). El margen transparente aleja los bordes de agarre.
6. Versión `v0.03.3.3` (`0.3.3-3` en Tauri), changelog, docs del sitio, README, SECURITY.md, CLAUDE.md, `chat.APP_GUIDE`, tests.

**Verificado**
- `pytest -q tests`: 97 passed (nuevos: `version` en `/api/app`, `brain app-update` y `BRAIN_APP_ONLY` presentes). `check_site.py` y `build_site_files.py` OK; `bash -n` de `install.sh` y `brain.sh`.
- Rust: `cargo fmt --check`, `cargo clippy --all-targets -D warnings` y `cargo test` (8: grafo del notch, `describe` y las versiones de `selfupdate`) en Linux; `cargo check --target x86_64-pc-windows-msvc` OK. El código de macOS (`notch_height`, `lift_over_menu_bar`) no se puede compilar desde Linux: lo cubre el CI de macOS.
- Vista previa de la página en Chromium (macOS con y sin notch, Windows): hombros cóncavos, campana con globito, animación sin errores de JS.
- App real bajo Xvfb (binario de depuración, dashboard real, `channel: notch`): un cambio en el vault abre el aviso en el notch (y no sale notificación del sistema), la ventana se achica a 392×118, un clic en el aviso lo pasa al grafo con los nodos reales (los recién cambiados con halo) y crece a 540×354. Con `VERSION` = `v0.03.3.9` y la app copiada fuera de `target/`: detecta que está atrás, se cierra, `brain app-update` baja el AppImage del último release real, lo instala y reabre (todo en `app.log`), sin bucle.
- **No probado**: macOS y Windows con ventana real (la animación sobre el notch físico, el clic izquierdo/derecho de la bandeja, el nivel por encima de la barra), `brain.ps1 app-update` y la actualización de la app en macOS (`.dmg`).
- **Para actualizar una app vieja** (anterior a esta versión, que no sabe actualizarse): publicar el release `v0.03.3.3` (el workflow arma los instaladores) y volver a correr el instalador una vez; de ahí en adelante se actualiza sola.

## 2026-10-25 — v0.03.3.4: tool `web_search` y vista Prompts para configurar agentes

Pedido del usuario: (1) una herramienta local, alojada en brain, que use el buscador web incorporado y figure en la lista de tools MCP; (2) con el archivo `file.md` (guía de prompts probados en una VM Ubuntu con Mistral y Manus), una vista nueva en el sidebar con los prompts y un explicativo, y lo mismo en las docs.

**1. `web_search(query, max_results=8, freshness="any")`** (`server.py` → `factcheck.web_results()`): usa el proveedor configurado en Fact check (DuckDuckGo, SearXNG propio, Brave o una tool de las Conexiones) y devuelve título, url, fragmento, fecha, sitio y tipo de fuente. No lee las páginas ni escribe en el vault. Respeta `enabled`, `blocked_domains` y las fuentes `exclude`; sin repetidos y solo `http(s)`. **No está en `READ_ONLY_TOOLS`**: sale a internet con la clave de Brave o una conexión del usuario, así que el acceso remoto de solo lectura no la expone. «Autoalojada» se interpretó como: vive dentro de brain y reutiliza su buscador (con SearXNG propio sigue siendo todo local); brain no levanta un SearXNG por su cuenta.

**2. Vista Prompts**
- `brain_mcp/prompts.json` (es/en): 5 prompts de configuración (instrucciones de proyecto en los dos idiomas, agentes de código, sin tools, arranque de tema, «que el agente se configure solo») y 10 de uso diario (los 9 de la guía + «buscar en internet» con `web_search`, sin probar en ningún cliente). Cada uno trae la tool que debería usar, lo que se espera y `tested` (Mistral, Manus, «tool directa»; vacío si no se probó). Se corrigió «Leyé»→«Leé» del original; el 3.2 (inglés) pasó a ser el texto en inglés del item «Instrucciones de proyecto» y los demás se tradujeron.
- Dashboard: pestaña `prompts` (entre Fact check y Logs; en `VIEWS` y `NAV_DEFAULT`), `GET /api/prompts`, cómo usarlos en 5 pasos, tarjetas con botón de copiar en el idioma de la UI y en el otro. Textos en `I18N.es/en.prompts`.
- Docs: página `#prompts` («Prompts para agentes») generada por `scripts/build_prompts_page.py` desde el mismo JSON, con la sección «Qué se probó» (2026-10-25) y lo que falta (HuggingChat, tool que falla); fila nueva en la tabla de pestañas del dashboard; `web_search` en la tabla de tools (en/es); changelog v0.03.3.4; README (tabla de tools y de vistas); mock del dashboard de la landing; `chat.APP_GUIDE`; `llms.txt`/`sitemap.xml` regenerados.
- Versión `v0.03.3.4` (`0.3.3-4` en Tauri y Cargo.lock), SECURITY.md. La app instalada (`0.3.3-3`) se actualizará sola al publicar el release.

**Del informe de la VM que se deja anotado** (no se tocó, es trabajo aparte): `search_knowledge` no ve las notas de `projects/` (solo indexa `knowledge/`; indexar el vault sería el cambio más grande que sale de la prueba), `fact_check` necesita un modelo de chat en Ollama para dar veredicto, `save_url` necesita `nomic-embed-text`, y Mistral no deja editar la URL del conector si el túnel cambia.

**Verificado**: `pytest -q tests` 100 passed (nuevos: `web_search` y `tests/test_v0334.py`); `check_site.py` OK; la vista en Chromium (es y en, sin errores de JS). No probado: la vista dentro de la app de escritorio, ni los prompts nuevos («buscar en internet») en un cliente real.

## 2026-10-28 — v0.03.3.5: brain se integra con OpenCue, Lumina y AI WorkStudio

Pedido del usuario: (1) leer el proyecto «workspace» del vault (es `projects/workstudio`: AI WorkStudio, el hub de la familia) y OpenCue y Lumina, y integrarlos con brain de forma nativa y fluida; (2) en el chat, elegir un agente de OpenCue en el selector de modelo para hablar con todo el contexto de brain, un botón **+** al inicio de la caja de mensaje que muestre las skills (`/`), y uno para habilitar la búsqueda en la base de Lumina.

**Cómo se decidió integrar** (leído en el vault y en los repos `opencue`, `lumina` y `workstudio`, solo lectura): WorkStudio no copia el código de las apps, las usa instaladas por su comando, su puerto local y su base de datos (`integracion-de-apps.md`), y su chat habla con un agente de OpenCue con `opencue mcp-serve --agent <otro agente>` + la tool `send_to_agent` (`chat.rs::run_opencue`). brain hace lo mismo, sin sumar dependencias (el cliente stdio es el del SDK `mcp`) y sin tocar los datos de las otras apps. Lumina ya tiene `GET /api/search` en `127.0.0.1:47770`.

**Qué cambió**
- `brain_mcp/family.py` (nuevo): `lumina_search/lumina_status` (solo loopback, errores `lumina_down` / `lumina_not_ready`), `opencue_agents` (de `opencue.db` en `mode=ro`, ruta por SO y `OPENCUE_HOME`), `opencue_chat` (abre la app si no está —el puente `bridge` lo atiende la app—, arranca `mcp-serve` con otro agente como remitente y llama a `send_to_agent`), `workstudio_status`, `open_app`, ajustes en `data/family.json` (`opencue_agents`, `lumina_url`; la URL de Lumina solo puede ser `http://127.0.0.1|localhost:<puerto>`).
- **Chat** (`chat.py`): los agentes aparecen en `chat.models()` como `opencue:<nombre>` («OpenCue · 🟡 nombre»); `run()` los manda por `_run_agent`: el primer mensaje del chat lleva `_agent_brain_context()` (perfil, memoria, BRAIN.md; los siguientes, solo el texto) y la respuesta llega entera, con la tarjeta de tool «OpenCue → agente». Refactor: `_profile_block` y `_memory_block` salen de `_context`. Nuevo parámetro `lumina` en `run()` y en `/api/chat/send`: `_lumina_prefetch` busca con el texto del mensaje, muestra la llamada `lumina_search` y mete los fragmentos (con título y fecha) en el contexto o en el mensaje al agente; sin el botón la tool se saca de las del chat. Si Lumina falla es un aviso, nunca un error.
- **Botón +** (`chat.html`, menú `#pmenu`): interruptor «Buscar en Lumina» (con su estado: corriendo / no está corriendo / no instalada; etiqueta *Lumina* arriba de la caja para apagarlo), filtro y lista de comandos y skills (un clic escribe `/nombre`, igual que `/`). El estado se recuerda en `brain-chat-lumina` (localStorage). Textos es/en, errores nuevos (`opencue_missing`, `opencue_start`, `agent_not_found`, `agent_timeout`, `agent_error`).
- **Tool MCP `lumina_search(query, limit?, scope?)`** (`server.py`): lo mismo para todos los agentes; fuera de `READ_ONLY_TOOLS`; línea nueva en `INSTRUCTIONS`.
- **Ajustes → Familia de apps** (`dashboard.html`, `GET/POST /api/family`, `POST /api/family/open`): estado de OpenCue (cantidad de agentes), Lumina (versión) y AI WorkStudio, botón Abrir, interruptor de los agentes en el chat y URL de Lumina.
- Docs: página nueva «OpenCue, Lumina y WorkStudio» (en/es), secciones en Chat, `lumina_search` en la tabla de tools, changelog v0.03.3.5, README, `chat.APP_GUIDE`, `CLAUDE.md`, `llms.txt`/`sitemap.xml`. Versión `v0.03.3.5` (`0.3.3-5` en Tauri y Cargo.lock), SECURITY.md.

**Decisiones**
- No se hizo ningún cambio en los repos de WorkStudio, OpenCue ni Lumina (solo se leyeron): la integración vive entera en brain. Con el MCP único de WorkStudio, `lumina_search` de brain y `lumina__search_knowledge` de Lumina aparecen los dos (hacen lo mismo); se dejó así en vez de apagar uno según quién lo lance.
- Los agentes de OpenCue **no** reciben las tools de brain por el chat (la respuesta es la de OpenCue con su contexto); si el usuario quiere que un agente use el vault, lo conecta a brain por MCP desde OpenCue.
- La respuesta del agente llega entera: el puente `send_to_agent` de OpenCue devuelve el texto final, no deltas.

**Verificado**: `pytest -q tests` 115 passed (nuevos: `tests/test_v0335.py`, con un `opencue mcp-serve` falso por stdio real, la base de agentes de juguete, el chat con agente y Lumina, y la API); `check_site.py` OK; en Chromium contra un Lumina falso en el puerto 47770 y un `opencue` falso: el selector lista los agentes, el + abre el menú con el interruptor y el filtro, y el mensaje llegó al agente con el perfil, la memoria y el fragmento de Lumina; Ajustes → Familia de apps en es y en.
**No probado**: OpenCue, Lumina y WorkStudio reales (no están en este entorno; el contrato salió de su código), la app de OpenCue abriéndose desde brain en macOS/Windows (`pgrep`/`tasklist` y el comando `opencue`), aprobaciones que pida un agente (se responden en OpenCue), y la vista en la app de escritorio.

## 2026-10-28 — v0.03.3.5: arreglo del CI en Windows

El CI de `main` (`f037966`) falló solo en `Tests (windows-latest)`: `tests/test_v0335.py::test_send_to_agent_over_stdio` escribía el `opencue mcp-serve` falso con `write_text` sin codificación (cp1252 en Windows) y el script traía una «ó» ("falló"); Python lo leía como UTF-8 → `SyntaxError` y el cliente MCP veía «Connection closed». Ahora el test lo escribe en `utf-8` y el mensaje del falso server es ASCII. No cambia código de la app (`family.py` no se tocó): los otros 12 jobs ya estaban en verde.

## 2026-10-31 — v0.03.3.6: notch sin huecos, grafo con «Atrás», archivos centrales sin links y logo nuevo

**Qué cambió**
- **Notch** (`apps/desktop/ui/notch.js`, `notch.css`): una línea sin «Verbo: ruta» («N cambios en tu vault», «Actualizando la app…») dibujaba igual la columna del verbo (`.v`, `min-width: 56px`) vacía y dejaba un hueco. `renderLines` ahora separa verbo y ruta con una regex y las líneas sin verbo son `li.plain` (solo texto, ancho completo).
- **Grafo** (`brain_mcp/graph.html`): los `<a href="FORMAT.md">` del texto de una nota navegaban el iframe a `/FORMAT.md` («not found», pantalla en blanco). `wireLinks()` ahora intercepta todos los links del contenido y del preview del editor: http(s)/mailto → pestaña nueva; el resto → `nodeFor()` (busca el nodo, relativo a la nota) y, si no existe, no hace nada. Botón **Atrás** arriba a la derecha (`#back`, `trail`, `goBack`; también `Esc` sin editor abierto): vuelve a la nota anterior y después a la vista completa.
- **Archivos centrales sin links** (`graph.py`, `graph_proposals.py`): `build_graph` descarta todo link, mención o `related` de una nota hacia `BRAIN.md`/`FORMAT.md`/`FACT-CHECK.md` (salvo que el origen sea otro central); solo queda la estructura `core`. `propose_graph_change` rechaza un archivo central como **destino** (antes solo como origen). Con esto desaparece la línea de `projects/workstudio/lumina/version-0-1-7.md` a `BRAIN.md` (el nombre «brain» del índice coincidía con un nombre/mención del texto).
- **Logo nuevo** (docs ×4, `dashboard.html`, `apps/desktop/assets/make_icons.py` → `src-tauri/icons/*`): la ficha del fichero ahora lleva un grafo adentro (un nodo central unido a tres), monocromo. Favicon SVG de las cuatro páginas, marca del sidebar (usa `currentColor`) e íconos de la app y la bandeja regenerados.
- `VERSION` v0.03.3.6; Tauri/Cargo `0.3.3-6`; changelog, README, CLAUDE.md, docs.

**Verificado**: `pytest -q tests` 119 passed (nuevo `tests/test_v0336.py`). **No probado**: el notch dentro de la app de escritorio ni el ícono nuevo en la bandeja de macOS/Windows; el botón Atrás en un navegador real (solo se revisó la sintaxis del script).

## 2026-10-31 — v0.03.3.6: security fixes

Dependencias actualizadas (`uv.lock`) y revisadas con `pip-audit`. `pytest` 119 passed, `scripts/smoke_mcp.py` OK, Chroma real levantado con las dependencias nuevas. Va dentro de la v0.03.3.6 (sin versión nueva).

## 2026-11-03 — v0.03.4: actualizaciones que terminan, OpenBlocks, agentes fuera de projects/ y Familia WorkStudio

**1. La app no se actualizaba** (se cerraba, se abría y seguía la misma versión). No se pudo reproducir en esta máquina; se cerraron los caminos que lo producen y se hizo visible el motivo:
- `brain.sh` / `brain.ps1` / `install.sh` / `install.ps1`: `pull_code` / `Pull-Code` — pull, si falla `git stash` + reintento, y en una instalación (`data/.brain-install` o `~/.brain`) `fetch` + `reset --hard` al upstream; en un clon de desarrollo nunca se pisa nada. Antes un `pull --ff-only` fallido (cambio local, rama que no seguía a main) hacía que «Actualizar» reabriera la versión vieja sin explicación. Log en `data/logs/update.log`.
- `brain update` reinicia el dashboard abierto (`/api/update/apply`) para que no siga corriendo el código viejo.
- `dashboard.py`: `RUNNING_VERSION`, `_update_diag()` → `/api/version` suma `running`, `stale`, `last_update`, `app_install`; Ajustes → Versión muestra el diagnóstico (`#update-diag`) y un botón «Reiniciar brain».
- `install.sh` (`install_app`): escribe `data/app_install.json` (ok / motivo, y avisa si el último release es más viejo que el código: la app se vuelve a ofrecer sola cuando se publique); en macOS reemplaza la app que se abrió (`BRAIN_APP_TARGET`, que pasa `backend.rs::spawn_app_update`) y `brain.sh app` la abre primero. Rust sin compilar acá (faltan las libs de GTK): lo compila el CI.

**2. OpenBlocks** (`family.py`, `server.py`, `chat.py`, `chat.html`, `dashboard.py`): estado, abrir, `openblocks_search` (tool MCP para todos los agentes + interruptor en el botón + del chat), ajuste para apagarlo.

**3. Agentes ≠ proyectos** (`vault.py`, `graph.py`, `graph.html`, `dashboard.html`, `stats.py`, `notch.js`, `server.py`, `chat.py`): carpeta base `agents/`, tipo `Agent`, kind `agent` en el grafo, FORMAT.md v4 y BRAIN.md core v2, `migrate_agents()` y el botón «Mover a agents/». Falta que OpenCue cambie su `brain_root` por defecto a `agents` (otro repo).

**4. Ajustes → Familia WorkStudio** (`dashboard.html`, `dashboard.py`, `brain_mcp/assets/family/*.svg`): tarjetas con los logos de AI WorkStudio, brain, OpenCue, Lumina y OpenBlocks (los SVG que mandó el usuario: se asumió que el de cuadros de colores es WorkStudio y el de barras con tinta y marcador amarillo es OpenBlocks).

Logo, docs, README, changelog, CLAUDE.md. `VERSION` v0.03.4; Tauri/Cargo `0.3.4`.

**Verificado**: `pytest -q tests` (nuevo `tests/test_v034.py`: pull_code sobre repos reales, agentes, migración, OpenBlocks por stdio real con un server falso, API y logos), `check_site.py`, captura de la tarjeta en Chromium. **No probado**: OpenBlocks, OpenCue y WorkStudio reales; el flujo de actualización en la máquina del usuario; la compilación de Rust.

## 2026-11-03 — v0.03.4: arreglo del CI en Windows

`tests/test_v034.py`: las dos pruebas de `pull_code` (brain.sh) corren solo en macOS/Linux (`skipif win32`): en Windows `bash` es el de WSL y el equivalente es `Pull-Code` de brain.ps1. Solo cambia el test.

## 2026-11-08 — v0.03.4.1: acceso remoto con la nube por el túnel de Cloudflare

**Síntoma**: Claude Code en la nube mostraba «Couldn't reach brain (cloud)» con la URL del túnel; por stdio local andaba. El POST a la URL contestaba bien (probado con curl y con el cliente MCP del SDK contra `server.py --http`), pero con `stateless_http=False` el server abría sesiones y el cliente, después de `initialize`, abría el `GET` de eventos (SSE) que los túneles rápidos de Cloudflare no soportan. No se pudo probar con un túnel real desde el sandbox: la causa es la más probable, no confirmada.

**Cambios**
- `brain_mcp/remote.py`: `stateless_http=True` + `405` para `GET`/`DELETE` en `protect()`; la barra final de la URL se normaliza en vez de dar un 307 a `http://127.0.0.1:8770/mcp`; `selftest()`.
- `server.py`: `serverInfo.version` = `VERSION` (iba vacío).
- `dashboard.py` / `dashboard.html`: acción `test` y botón «Probar la URL» (es/en).
- Docs (página «Acceso remoto por URL»), changelog, CLAUDE.md. `VERSION` v0.03.4.1; Tauri/Cargo `0.3.4-1`.

**Verificado**: `pytest -q tests` (nuevo `tests/test_v03401.py`: POST sin sesión, barra final, 405, reglas del token, `selftest` contra servers falsos), `scripts/smoke_mcp.py`, cliente MCP del SDK por HTTP contra el server real. **No probado**: el túnel real de Cloudflare ni el conector de Claude en la nube.

## 2026-11-23 — v0.03.4.2: túneles con URL fija (Tailscale Funnel, ngrok) y vistas en pestañas

**Por qué**: con el túnel rápido de Cloudflare la URL cambia en cada arranque y Claude en la nube no se conectaba (otras IAs sí; la causa no está confirmada). El usuario pidió una alternativa integrada que no rote la URL. Además, Perfil, Conectar agente, Conexiones, Conocimiento y Ajustes tenían bloques largos y mucho scroll.

**Túnel a elección** (`brain_mcp/remote.py`, `brain_mcp/services.py`, `dashboard.py`):
- `mode` acepta `tailscale` (Tailscale Funnel, URL fija `https://<compu>.<tailnet>.ts.net`, recomendado) y `ngrok` (dominio fijo de la cuenta), además de `quick` y `named`. Nuevos ajustes `ngrok_token` (por env `NGROK_AUTHTOKEN`, nunca en argv; `public()` solo dice `has_ngrok_token`) y `ngrok_domain`.
- `tunnel_command`, `url_in`, `tunnel_url` por modo; `tool_path`/`missing_code`; `tailscale_path`/`tailscale_url` (`tailscale status --json`, cache 60 s); `ngrok_path`; `is_fatal`/`FATAL`.
- brain no instala Tailscale ni ngrok: los detecta. Tailscale es una app del sistema con login; ngrok no publica checksums (misma regla que cloudflared: sin checksum no se instala).
- `Tunnel`: `action_url` (Tailscale pide activar Funnel con un link y espera; no hay URL hasta entonces y el watchdog no lo reabre) y `fatal` (error que reintentar no arregla: el watchdog no reabre; Reintentar/`start()` lo limpia). `info()` los expone. Etiqueta del servicio: «Túnel».
- `dashboard._remote_start` valida la herramienta del modo elegido; cambiar ajustes del túnel con el acceso prendido lo reabre o, si había fallado, lo vuelve a prender; el error de la tarjeta usa `fatal` si está.

**Tarjeta de acceso remoto** (`dashboard.html`): dos columnas (estado/URL/seguridad · servicio del túnel). Cuatro opciones con su etiqueta (URL fija o no), «en uso», pasos de cada servicio, si está instalado (ruta), links de descarga, campos de ngrok y de Cloudflare con nombre, «Activar Funnel» cuando Tailscale lo pide, aviso del error fatal y botón Reintentar. Textos es/en.

**Vistas en pestañas** (`dashboard.html`): componente genérico `.tabs[data-panes]` + `.pane`, `showPane()`, última pestaña en `brain-pane-<vista>`, `go("vista/pestaña")`. Perfil (Sobre vos · Tu memoria · Importar memoria; «Lo que brain sabe de vos» pasó a su propia tarjeta), Conectar agente (Apps y agentes · Por URL (nube) · Configuración manual · Mis conexiones), Conexiones (Tus conexiones · Agregar conexión con Composio al lado), Conocimiento (Buscar · Fuentes guardadas con «Guardar una URL») y Ajustes (General · Chat y modelos · Datos y backup · Familia WorkStudio · Apariencia). Contadores en las pestañas. El engranaje con actualización pendiente y los avisos de actualización abren Ajustes → General. `apps/desktop/src-tauri/src/lib.rs`: los ítems Notifications y Updates de la bandeja abren antes la pestaña General.

**Otros**: `chat.APP_GUIDE` (es/en) con las pestañas y los servicios del túnel; README (tabla de servicios), SECURITY.md (credenciales de túneles por env, Tailscale/ngrok no se bajan, versión), docs (página Acceso remoto, privacidad, seguridad), landing y política de privacidad (ya no dicen solo Cloudflare), changelog. `VERSION` v0.03.4.2; Tauri/Cargo `0.3.4-2`.

**Verificado**: `pytest -q tests` (nuevo `tests/test_v03402.py`: ajustes de ngrok, comandos sin secretos en argv, parseo de URLs, espera de Funnel, error fatal sin reintentos, proceso real con un `tailscale` falso, error `no_tailscale`), `scripts/check_site.py`, capturas de cada vista y pestaña con Playwright (1440 px y 390 px, sin errores de consola ni scroll horizontal). **No probado**: Tailscale y ngrok reales, el conector de Claude por esas URLs, y la app de escritorio compilada (el cambio en `lib.rs` es solo el texto JS de dos ítems; compila en el CI).

## 2026-11-23 — v0.03.4.3: el grafo y el Panel no quedan en blanco por una nota

**Por qué**: después de v0.03.4.2 el usuario veía el Grafo en blanco y el Panel sin contenido ni estadísticas. `stats.vault_stats()` usa `graph.build_graph()`, así que un error en el grafo vaciaba las dos vistas, y el dashboard se tragaba el error (los `catch` de `loadStats` y de `graph.html` no mostraban nada). Causa encontrada y reproducida: un link `[[…]]`, `[…](….md)`, una mención entre backticks o un `related` con un tramo de más de 255 bytes hace que `Path.is_dir()` levante `OSError: [Errno 36] File name too long` en Python 3.12, y `build_graph` se cae entero. No se pudo confirmar contra el vault real del usuario (el conector no estaba disponible), pero es un fallo real y queda cubierto junto con otras notas raras.

**Cambios**:
- `brain_mcp/graph.py`: `_is_dir()` que nunca levanta; lectura de cada nota con `f.is_file()` (una carpeta `x.md` no es nota) y en su propio try (no UTF-8 → `errors="replace"`, frontmatter que no es un dict → `{}`); `_note_node()` y `_note_links()` separados y protegidos por nota: lo que falla se saltea y se devuelve en `skipped` (`[{path, error}]`) y en el log `brain.graph`; `_as_list` acepta escalares e ignora `null`; `url` solo si es texto.
- `brain_mcp/stats.py`: `skipped` (cantidad) en `/api/stats`.
- `brain_mcp/graph.html`: aviso `#gmsg` (error de `/api/graph`, librerías que no cargaron, notas salteadas), es/en.
- `brain_mcp/dashboard.html`: si `/api/stats` falla, el Panel muestra el error; si hubo notas salteadas, una línea debajo de los KPIs. es/en.
- `brain_mcp/vendor/`: d3 7.9.0, marked 12.0.2 y DOMPurify 3.5.0 (de npm, verificados con `dist.integrity`, con sus licencias y un README). `dashboard.py` los sirve en `/vendor/<archivo>` (`VENDOR`, lista blanca). `graph.html` y `chat.html` ya no cargan nada de jsdelivr: sin internet o con el CDN caído el grafo quedaba en blanco.
- CLAUDE.md, changelog, SECURITY.md (versión). `VERSION` v0.03.4.3; Tauri/Cargo `0.3.4-3`.

**Verificado**: `pytest -q tests` (156; nuevo `tests/test_v03403.py`, que falla con el `graph.py` anterior: 6 de 7), prueba en el navegador con una nota con un wikilink de 300 caracteres (el grafo se dibuja, con d3 local) y sin errores de consola.

## 2026-12-07 — v0.03.5: llama.cpp en el chat, hardening del dashboard, CI de seguridad y tags automáticos

**Por qué**: el usuario pidió que las apps de la familia WorkStudio estén bien conectadas entre sí (como Google Workspace), que se use la skill de hardening SOC 2 / ISO 27001 en cada app, subir versión con changelog/README/SECURITY y un workflow que haga el tag solo. WorkStudio ya suma la app «llama.cpp» (`llama-server` en 127.0.0.1:9931) y OpenBlocks ya usa sus modelos; brain no.

**llama.cpp** (`brain_mcp/llamacpp.py` nuevo, `llm_providers.py`, `chat.py`, `chat.html`, `dashboard.py`, `dashboard.html`, `family.py`, `brain_mcp/assets/family/llamacpp.svg` copiado de WorkStudio):
- Proveedor `llamacpp:<modelo>` por la API OpenAI-compatible (streaming + tools), con búsqueda automática en :9931 y :8080, URL local opcional y clave opcional (600, nunca se devuelve). Contexto desde `/props`.
- Ajustes → Chat y modelos → tarjeta llama.cpp; Ajustes → Familia WorkStudio → tarjeta llama.cpp con «Abrir» (su interfaz web; arranca `llama-server` en 127.0.0.1:9931 si no corre).
- Textos de error de LM Studio que faltaban en el chat (`lmstudio_off/_down/_no_pull`).

**Hardening** (revisión con la skill hardening-webapps-soc2-iso27001, modo C acotado; ningún hallazgo crítico ni alto en el código):
- `dashboard.py`: headers de seguridad en todas las respuestas (`SECURITY_HEADERS`: nosniff, XFO SAMEORIGIN, no-referrer, CORP same-origin, Permissions-Policy, CSP `frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'`) y `Server: brain` sin versión de Python. [SOC 2 CC6.6 · ISO A.8.26 · OWASP A02]
- `uv.lock`: `filelock` 4.2.5 → 4.3.3 y `lxml-html-clean` 0.4.5 → 0.4.7 (avisos de `pip-audit`). `chromadb` 1.5.9 tiene avisos sin versión arreglada: riesgo aceptado y documentado (Chroma solo en 127.0.0.1, sin `trust_remote_code` ni RBAC). [CC7.1 · A.8.8 · A03]
- `.github/workflows/security.yml` (pip-audit + gitleaks con checksum verificado; semanal y en cada cambio) y `.github/dependabot.yml` (uv, github-actions, cargo). [CC7.1, CC8.1 · A.8.8, A.8.25]
- SECURITY.md: alcance de llama.cpp y de los headers, sección «How brain is built and released» (CI, SLA de parcheo, tags, riesgo aceptado de Chroma, pendientes: acciones sin fijar por SHA y app sin firmar). README y docs (Privacidad y seguridad) igual.
- Pendiente (no verificable o fuera del código): branch protection con revisión obligatoria en `main`, fijar las acciones por SHA, firmar la app de escritorio, CSP con `script-src` (requiere sacar los scripts inline).

**Tag automático** (`.github/workflows/auto-tag.yml`): al terminar el CI de un push a main en verde, si `VERSION` no tiene tag crea tag anotado + release (`--generate-notes`) y lanza `release.yml` con `gh workflow run` (un release creado con `GITHUB_TOKEN` no dispara otros workflows). Idempotente; también a mano (`workflow_dispatch`).

Docs (Familia WorkStudio: fila y sección de llama.cpp; Privacidad y seguridad), changelog, README, CLAUDE.md, `chat.APP_GUIDE` (es/en). `VERSION` v0.03.5; Tauri/Cargo `0.3.5`.

**Verificado**: `pytest -q tests` (nuevo `tests/test_v035.py`: validación de URL y clave, búsqueda automática, modelos y contexto, streaming con clave contra un llama-server falso, API del dashboard y headers), `scripts/check_site.py`, `pip-audit` sin avisos fuera de los de chromadb. **No probado**: la app llama.cpp real de WorkStudio ni un `llama-server` real; `security.yml` y `auto-tag.yml` corren recién en GitHub (gitleaks no se pudo correr en el sandbox).

## 2026-12-07 — v0.03.5: arreglo de security.yml

`.github/workflows/security.yml`: el job de gitleaks bajaba el archivo como `gl.tgz` y `sha256sum -c` buscaba el nombre original; ahora se baja con su nombre. Sin cambios en la app.

## 2026-12-07 — Dependencias de Rust de la app (reemplaza el PR #32 de Dependabot)

`apps/desktop/src-tauri/Cargo.toml` y `Cargo.lock`: el grupo `rust` de Dependabot (tauri 2.12.5, tauri-build 2.7.6, tauri-plugin-notification 2.8.1, opener 2.7.3, single-instance 2.5.5, signal-hook 0.4.6 y ureq 3.5.2). ureq 3 cambió la API y el PR no compilaba: `src/backend.rs` pasa a `Agent::config_builder()` (`timeout_global`), `.header()`, `.send()` y `body_mut().read_json()`. Se apaga el proxy del entorno (`proxy(None)`): ureq 3 lee `HTTP(S)_PROXY` por defecto y podría mandar los pedidos a `127.0.0.1` por un proxy. Sin cambios de versión. **Verificado**: `cargo clippy --all-targets -D warnings` en Linux; macOS y Windows los compila el CI.

## 2026-12-21 — v0.03.5.1: una sola URL de Tailscale para la familia y recomendación de WorkStudio

**Por qué**: el usuario vio que las URLs de Tailscale de Spaces (`:10000`) y WorkStudio (`:8443`) daban «not found» en las IAs de la nube, mientras la de brain (443, sin puerto) andaba. Pidió que todas publiquen sin puerto, que si una app quiere la URL que tiene otra se dé de baja la otra (o se conecte por WorkStudio), y que brain y Spaces recomienden conectar por WorkStudio cuando está instalado.

**Cómo** (`brain_mcp/remote.py`, `brain_mcp/services.py`, `dashboard.py`, `brain_mcp/dashboard.html`, `brain_mcp/family.py`; el mismo código en Spaces 0.1.1 y WorkStudio 0.1.12):
- Marca compartida `~/.workstudio-family/funnel.json` (`{"owner", "at"}` en ms). La app que toma la URL la escribe (`remote.write_claim`); el watchdog de cada app (`RemoteWatchdog._tick`) la mira y, si otra la tomó después que ella (`remote.displaced_by`), apaga su acceso por URL (`enabled=False`, para túnel, server y KeepAwake) y la tarjeta lo dice (`displaced_by`). Apagar el acceso a mano borra la marca si era de brain (`release_claim`).
- Quién tiene el 443: `tailscale serve status --json` (`remote._serve_status`, `funnel_holder`), por el puerto al que apunta el proxy (8770 brain, 8771–8801 WorkStudio, 47991 Spaces, 47890 OpenBlocks) o el dueño de la marca, o `other`. `_remote_start(takeover)` nunca toma la URL de otra app sin `takeover` (devuelve `funnel_taken` con la app); con `takeover` escribe la marca y espera hasta 20 s a que la otra la suelte (`funnel_kept` si es una versión vieja que no la conoce). El watchdog tampoco reabre el túnel si el 443 lo tiene otra app (`mark_taken`).
- La tarjeta: cartel «Recomendado: conectá con AI WorkStudio» con «Abrir WorkStudio» (`family.workstudio_installed()`, `/api/family/open`), aviso de URL tomada con «Usar en brain (dar de baja la de X)» / «Seguir con WorkStudio», y aviso de que otra app la tomó. Textos es/en.

**Verificado**: `uv run pytest -q tests` (nuevo `tests/test_v0351.py`; el conftest aísla la marca y `_serve_status`). A mano con un `tailscale` falso: brain con WorkStudio en el 443 muestra el aviso, «Usar en brain» toma la URL cuando la otra la suelta, y una marca más nueva de WorkStudio apaga el acceso de brain con el aviso. No se probó con Tailscale real.

`VERSION` v0.03.5.1; Tauri/Cargo `0.3.5-1`; changelog del sitio.

## 2026-12-21 — test inestable de llama.cpp en macOS

`tests/test_v035.py::test_stream_chat_with_key` fallaba en el CI de macOS con «Connection reset by peer»: el llama-server falso contestaba 401 a un POST sin leer el cuerpo, y macOS cierra ese socket con RST. Ahora `FakeLlama.do_POST` lee el cuerpo antes de chequear la clave y el 401 lleva `Content-Length`. Solo cambia el test; la app no.

## 2026-12-23 — Retoque de diseño (rama `redesign-test`, sin publicar)

**Por qué**: el usuario pidió emparejar lo que se fue agregando a lo largo de las versiones, sin cambiar el diseño (le gusta como está). Es parte del rediseño de la familia WorkStudio: brain sigue monocromo. Se prueba en `redesign-test`; `main` y `VERSION` no se tocan hasta que lo apruebe.

- **`brain_mcp/dashboard.html`**: radios, controles segmentados, etiquetas, contadores y bloques de código con los mismos tokens (`--radius-s`, `--radius`, `--add`, `--code-*`, `--ease`); todas las tarjetas con encabezado; estilos sueltos pasados a clases (`.form-hint.lead`, `.actions`, `.pr-h`). En «Últimos cambios» la operación ya no pisa la ruta. En celular el menú y las pestañas son tiras que se deslizan (`#nav-items`, `intoStrip`) y los controles táctiles miden 40 px. Movimiento reducido. **Bug**: `api()` tomaba el `error` de `/api/remote` (la última falla del túnel, con `ok: true`) como un pedido fallido y la tarjeta «Por URL» quedaba vacía justo cuando había un error; ahora lo muestra. El botón Copiar no tapa el texto.
- **`brain_mcp/graph.html`**: rojo de error con token (`--bad`, antes no contrastaba en oscuro), títulos y rutas en Courier, filtros como botones (teclado y `aria-pressed`) y en una tira en celular, `fit()` mide la barra para no tapar nodos.
- **`brain_mcp/chat.html`, `brain_mcp/ui.js`**: gris de texto igual al del dashboard, verde y rojo que contrastan en oscuro, atajos de teclado ocultos en celular.
- **`apps/desktop/ui/style.css`**: pantallas de arranque y error con los colores y letras del dashboard.
- **`brain_mcp/assets/family/*.svg`**: logos nuevos de Lumina, OpenBlocks, OpenCue y WorkStudio (aprobados por el usuario).
- **`docs/index.html`**: sin desborde horizontal entre 760 y 920 px (el menú se esconde antes), los tres pasos arrancan alineados, la columna de sellos del catálogo tiene ancho fijo, la ventana de muestra suma «Conexiones» y sus líneas no cruzan los nombres.
- **`DESIGN.md`**: sección «Superficie de trabajo» y se saca la regla que dejaba al dashboard afuera del sistema.

**Verificado**: `pytest -q tests`, `scripts/check_site.py` y Chromium en 390, 768 y 1440 px, claro y oscuro, con estados simulados (conexiones, túnel, Fact check, actualización). **No probado**: un celular real ni la app de escritorio en macOS y Windows.

## 2026-12-23 — v0.03.6: el retoque aprobado, «Abrir en OpenBlocks» y la URL MCP

**Por qué**: el usuario aprobó el retoque de `redesign-test` y pidió, antes de publicarlo: emparejar el ancho de Ajustes → Familia, sumar «Abrir en OpenBlocks» funcionando en las dos apps y revisar las funciones de la URL MCP.

- **Ajustes → Familia** (`dashboard.html`): usa el mismo ancho que las otras pestañas (tenía un tope propio de 1000 px).
- **Abrir en OpenBlocks** (`family.py`, `dashboard.py` `POST /api/openblocks/open`, `dashboard.html`, `chat.APP_GUIDE`): ítem del sidebar debajo de «Abrir en Obsidian», ocultable. Contrato acordado con el repo de OpenBlocks (0.2.0). Avisa si falta la app, el comando o si la versión es vieja. `openblocks_search` no busca en el vault de brain cuando quedó como último abierto.
- **URL MCP** (`dashboard.py`, `remote.py`): al cambiar de servicio con el acceso prendido no se miraba si otra app tenía la URL de Tailscale ni se escribía la marca, así que otra app no podía desplazar a brain; ahora pasa por `_remote_start()` y al dejar Tailscale devuelve la marca. `app_of_port` conoce a Lumina (47790).
- La landing de brain no tenía «hecho por», así que ahí no hubo nada que sacar.
- `VERSION` v0.03.6; Tauri/Cargo `0.3.6`; changelog, docs, README, CLAUDE.md. Tests nuevos: `tests/test_v036.py`.

**Verificado**: `pytest -q tests`, `scripts/smoke_mcp.py` (stdio y `--http` con el token), `scripts/check_site.py` y Chromium. **No probado**: un túnel real ni OpenBlocks 0.2.0 instalada en macOS o Windows.

### orjson fuera del camino hacia Chroma (v0.03.6)

**Por qué**: `pip-audit` marca cuatro fallas de `orjson` (PYSEC-2026-4403/4404/4405/4406), sin versión corregida (3.13.0 también está afectada). Lo trae `chromadb`, y su cliente HTTP lo usaba para mandar y leer todo, incluido el texto de páginas web. El usuario dejó el criterio de seguridad a cargo del agente.

- **`brain_mcp/chroma_store.py`**: los tres módulos del cliente de chromadb que lo importan reciben el `json` de Python con los mismos nombres. El server (`chroma run`) es un binario en Rust y no usa orjson.
- **La alerta sigue abierta a propósito**: el paquete queda instalado porque chromadb lo pide, y no se sumó a `IGNORE`, así que `pip-audit` queda en rojo. Cuando haya versión corregida: `uv lock --upgrade-package orjson` y sacar el bloque.
- **`tests/test_v036_json.py`**: mismo JSON que orjson; guardar, buscar, leer, borrar e historial del chat contra un Chroma real con orjson prohibido; y un aviso si una versión nueva de chromadb lo importa en otro módulo del cliente.
