# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 1 — Backend MVP` |
| **Rama** | `main` |
| **Último commit** | `c4108a0 — Initial commit` (cambios de Fase 1 sin commitear en el working tree) |
| **Fecha de cierre** | `2026-12-06 11:05` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` |
| **Avance estimado** | `100 %` (Fase 1 — Backend MVP) |

**Resumen (2–4 líneas):** Se inicializó la estructura base del monorepo (`.gitignore`, `backend/`, `frontend/`, `deploy/`) y se implementó el MVP completo del backend FastAPI con configuración plana en `backend/config/apps.json`, esquemas Pydantic, wrappers seguros del sistema en `backend/app/services/linux_ctrl.py`, routers (`/api/apps`, `/api/media`, `/api/system`), `GET /api/health` y montaje condicional de `frontend/dist/`. La suite `pytest` con bloqueo y mock estricto de `subprocess` pasó con 66/66 pruebas.

---

## 2. Alcance y Criterios de Aceptación

Referencia: `.context/initial-requirements.md` y `.docs/architecture.md` (Fase 1 — Backend MVP).

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Estructura base del monorepo (`backend/`, `frontend/`, `deploy/`) y `.gitignore` excluyendo `.venv/`, `node_modules/` y `frontend/dist/` | ✅ | Archivos creados y `.venv/`/`__pycache__`/`.pytest_cache` ignorados por `git status` |
| CA-2 | `backend/config/apps.json` con `browser_bin`, `profile_dir` (`~/.tv-profile`) y plataformas Netflix, YouTube, Crunchyroll y Spotify | ✅ | `backend/config/apps.json`; `test_load_default_apps_config` y `test_list_apps_returns_configured_platforms` |
| CA-3 | Wrappers seguros en `backend/app/services/linux_ctrl.py` (`open_platform`, `playerctl`, `pactl`, `systemctl`) siempre con `shell=False` y `Popen` no bloqueante | ✅ | `backend/app/services/linux_ctrl.py`; `tests/test_linux_ctrl.py` |
| CA-4 | Routers `apps.py`, `media.py`, `system.py` y `main.py` con `GET /api/health` y montaje condicional de `frontend/dist/` sin sombrear `/api/*` | ✅ | 10 rutas verificadas en `app.openapi()["paths"]`; `tests/test_main.py`, `test_apps.py`, `test_media.py`, `test_system.py` |
| CA-5 | Suite `pytest` con `TestClient` y `subprocess.run`/`subprocess.Popen` mockeados (sin ejecutar comandos reales) | ✅ | `backend/.venv/bin/pytest -v` -> `66 passed, 1 warning in 0.46s` |

**Fuera de alcance / diferido:**
- Interfaz React/Vite/Tailwind/PWA en `frontend/` (Fase 2).
- Servicio `deploy/tv-remote.service`, `deploy/install.sh` y prueba LAN en vivo desde celular (Fase 3).
- Touchpad/teclado por WebSocket (`/ws/touchpad`), lectura de volumen en vivo y PIN opcional (Fase 4 / v2).

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Repo` | `.gitignore` | Nuevo | Excluye `.venv/`, `__pycache__/`, `.pytest_cache/`, `node_modules/`, `frontend/dist/`, `.env` y temporales |
| `Frontend` | `frontend/.gitkeep` | Nuevo | Marcador de directorio base para Fase 2 |
| `Deploy` | `deploy/.gitkeep` | Nuevo | Marcador de directorio base para Fase 3 |
| `Backend Config` | `backend/requirements.txt` | Nuevo | Dependencias de runtime: `fastapi>=0.115.0`, `uvicorn>=0.32.0`, `pydantic>=2.10.0` |
| `Backend Config` | `backend/requirements-dev.txt` | Nuevo | Dependencias de test: `-r requirements.txt`, `pytest>=8.3.0`, `httpx>=0.27.0` |
| `Backend Config` | `backend/pytest.ini` | Nuevo | Configura `pythonpath = .` y `testpaths = tests` |
| `Config` | `backend/config/apps.json` | Nuevo | Configuración de `google-chrome`, `~/.tv-profile` y plataformas `netflix`, `youtube`, `crunchyroll`, `spotify` |
| `Backend` | `backend/app/__init__.py` | Nuevo | Inicializador de paquete |
| `Backend Schemas` | `backend/app/schemas.py` | Nuevo | Modelos Pydantic (`AppEntry`, `AppsConfig`, `VolumeRequest`, respuestas HTTP) y validadores de URL y binario |
| `Linux Control` | `backend/app/services/__init__.py` | Nuevo | Inicializador de paquete |
| `Linux Control` | `backend/app/services/linux_ctrl.py` | Nuevo | Carga validada de `apps.json`, guarda de `profile_dir`, `open_platform` (`pkill -f` + `Popen` desacoplado) y wrappers de `playerctl`, `pactl` y `systemctl` |
| `Backend Router` | `backend/app/routers/__init__.py` | Nuevo | Inicializador de paquete |
| `Backend Router` | `backend/app/routers/apps.py` | Nuevo | `GET /api/apps` y `POST /api/apps/{app_id}` con allowlist contra `apps.json` |
| `Backend Router` | `backend/app/routers/media.py` | Nuevo | `POST /api/media/{play-pause,next,prev,volume,mute}` |
| `Backend Router` | `backend/app/routers/system.py` | Nuevo | `POST /api/system/{suspend,poweroff}` (solo `POST`) |
| `Backend` | `backend/app/main.py` | Nuevo | Factory `create_app()`, handlers genéricos de errores (`500`), `GET /api/health`, registro de routers y montaje condicional de `frontend/dist/` |
| `Test` | `backend/tests/conftest.py` | Nuevo | Fixture `autouse` que bloquea cualquier invocación real a `subprocess.run`/`subprocess.Popen` y fixture `client` (`TestClient`) |
| `Test` | `backend/tests/test_main.py` | Nuevo | Pruebas de `/api/health` y montaje condicional de `frontend/dist/` sin sombrear `/api/*` |
| `Test` | `backend/tests/test_apps.py` | Nuevo | Pruebas de listado, lanzamiento (`pkill` + `Popen`), allowlist, inyección en `app_id`, URL arbitraria ignorada y errores `500` genéricos |
| `Test` | `backend/tests/test_media.py` | Nuevo | Pruebas de `playerctl`, `pactl`, deltas válidos/inválidos (`422`), binario faltante, exit code no cero sin filtrar `stderr` y timeout |
| `Test` | `backend/tests/test_system.py` | Nuevo | Pruebas de `suspend`/`poweroff`, rechazo de `GET` (`405`) y manejo seguro de errores |
| `Test` | `backend/tests/test_linux_ctrl.py` | Nuevo | Pruebas unitarias de `load_apps_config`, `resolve_profile_dir`, `get_app_by_id`, orden `pkill -> Popen` y validaciones defensivas |

**Cambios en el contrato API:** Implementación inicial de los 10 endpoints definidos en `.docs/architecture.md`:
- `GET /api/health` -> `{"status": "ok"}`
- `GET /api/apps` -> `{"status": "ok", "apps": [{"id", "name", "url", "color"}, ...]}` (no expone `browser_bin` ni `profile_dir`)
- `POST /api/apps/{app_id}` -> `{"status": "launched", "app_id": "<id>"}` (`404` si no está en allowlist)
- `POST /api/media/play-pause` -> `{"status": "ok", "action": "play-pause"}`
- `POST /api/media/next` -> `{"status": "ok", "action": "next"}`
- `POST /api/media/prev` -> `{"status": "ok", "action": "prev"}`
- `POST /api/media/volume` (`{"delta": "+5%" | "-5%" | "+10%" | "-10%"}`) -> `{"status": "ok", "action": "volume", "delta": "<delta>"}`
- `POST /api/media/mute` -> `{"status": "ok", "action": "mute"}`
- `POST /api/system/suspend` -> `{"status": "ok", "action": "suspend"}`
- `POST /api/system/poweroff` -> `{"status": "ok", "action": "poweroff"}`

**Cambios en dependencias del sistema / paquetes:** Ningún paquete del sistema modificado. En `backend/.venv` (Python `3.14.4`, ignorado por Git) se instalaron: `fastapi 0.165.2`, `uvicorn 0.55.0`, `pydantic 2.14.4`, `starlette 1.10.0`, `pytest 9.2.0`, `httpx 0.29.0`.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| `pkill -f` sobre `~/.tv-profile` expandido con `os.path.expanduser()` + guarda contra `/`, `~`, `/home`, `/tmp` y rutas relativas | Cerrar todos los procesos de Chrome (`pkill chrome`) o usar `pkill -f` sin validar la ruta | Evita cerrar sesiones personales del usuario y protege contra configuraciones accidentales de `profile_dir` que matarían toda la sesión |
| Lectura dinámica de `backend/config/apps.json` por solicitud | Cachear la configuración al arrancar | Permite editar `apps.json` sin reiniciar el servicio y simplifica los tests con rutas temporales |
| `VolumeDelta = Literal["+5%", "-5%", "+10%", "-10%"]` con `extra="forbid"` y validación repetida en `linux_ctrl.adjust_volume` | Aceptar regex libre o enteros sin acotar | Aplica allowlist estricta alineada con `lan-security` y defensa en profundidad en la capa de servicio |
| Factory `create_app(frontend_dist_dir=None)` en `backend/app/main.py` | Montar `StaticFiles` solo con constante global al importar | Permite probar ambos modos (con y sin `frontend/dist/`) en `pytest` de forma aislada y determinista |
| Sin `CORSMiddleware` permisivo | Agregar `allow_origins=["*"]` | En producción FastAPI sirve API y frontend en un solo origen (`:8000`) y en desarrollo Vite proxifica `/api/*`; evitar `*` reduce riesgo en LAN |
| Separar `requirements.txt` (runtime con `uvicorn` sin `[standard]`) y `requirements-dev.txt` (`pytest`, `httpx`) | Un solo `requirements.txt` con dependencias de test y WebSockets | Mantiene mínima la instalación en la notebook destino (YAGNI; WebSockets recién en v2) |

**Seguridad aplicada:** `shell=False` explícito en todas las llamadas a `subprocess.run`/`subprocess.Popen`, timeout de `5s` en `subprocess.run`, allowlist estricta contra `apps.json` (se ignora cualquier URL en el body), validación `http://`/`https://` en URLs, validación de `browser_bin` (sin espacios ni `-` inicial), guarda de `profile_dir` antes de `pkill -f`, `POST`-only en `/api/system/*`, `extra="forbid"` en `VolumeRequest` y respuestas `500` genéricas sin filtrar `stderr`, rutas ni binarios (los detalles quedan solo en logs del servidor).

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -v` (con `subprocess` bloqueado/mockeado) | ✅ `66 passed, 1 warning in 0.46s` |
| Inspección de rutas OpenAPI | `backend/.venv/bin/python -c "... app.openapi()['paths'].keys()"` | ✅ 10/10 rutas MVP registradas |
| Build frontend | `npm run build` | ⏳ No ejecutado (Fase 2 pendiente) |
| Prueba manual en Linux | Ejecución real de `uvicorn`, navegador, `playerctl`, `pactl`, `systemctl` | ⏳ No ejecutado (difiere a prueba manual / Fase 3) |
| Prueba desde celular (LAN) | PWA instalada, botones, volumen, offline | ⏳ No ejecutado (Fase 3 pendiente) |

**Nota sobre el warning de `pytest`:** `StarletteDeprecationWarning: Using 'httpx' with 'starlette.testclient' is deprecated; install 'httpx2' instead.` emitido por `starlette 1.10.0` (instalado con `fastapi 0.165.2`).

**Sin verificar:**
- Ejecución real de `google-chrome --user-data-dir=~/.tv-profile --app=... --start-fullscreen` y cierre vía `pkill -f` en sesión gráfica real.
- Comandos reales de `playerctl` (binario no instalado en este host), `pactl` y `systemctl`.
- Tráfico HTTP real desde un celular en la misma Wi-Fi (`http://<hostname>.local:8000`).

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Prerrequisito | `playerctl` no está instalado en este equipo (`command -v playerctl` sin resultado) | Media | Instalar con `sudo apt install playerctl` antes de la prueba manual en Linux |
| R-2 | Riesgo | Al cambiar de plataforma, `pkill -f` envía `SIGTERM` y `Popen` lanza de inmediato; Chrome/Chromium podría encontrar `SingletonLock` activo si tarda en cerrar | Media | Validar en prueba manual (Fase 3); si ocurre, añadir espera breve/acotada solo cuando `pkill` devuelva `0` |
| R-3 | Riesgo | En versiones antiguas de PulseAudio (`<14`), `pactl set-sink-volume @DEFAULT_SINK@ -5%` podía interpretar `-5%` como opción | Baja | Verificar en la notebook destino durante la prueba manual de Fase 3 |
| R-4 | Deuda | `StarletteDeprecationWarning` en `starlette 1.10.0` por usar `httpx` en `TestClient` en lugar de `httpx2` | Baja | Revisar al fijar versiones para despliegue sin perder compatibilidad con Python 3.11+ |
| R-5 | Riesgo | `pkill -f` interpreta `resolved_profile` como regex (`.` coincide con cualquier carácter) | Baja | Mantener un nombre de perfil único (`~/.tv-profile`); evaluar `re.escape` si el usuario usa rutas con metacaracteres |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | **Fase 2 — Frontend MVP:** Inicializar Vite + React + Tailwind CSS + `lucide-react` + `vite-plugin-pwa`, proxy `/api` a `:8000`, cliente `fetch` centralizado y UI oscura mobile-first con modal de confirmación para energía | `frontend/package.json`, `frontend/vite.config.js`, `frontend/src/api/client.js`, `frontend/src/components/{AppGrid,MediaControls,PowerBar}.jsx` | `react-vite-pwa`, `tailwind-mobile-ui` |
| 2 | **Fase 3 — Integración y Despliegue:** Compilar `frontend/dist/`, crear servicio `systemd --user` e instalador, y ejecutar prueba manual en Linux/LAN | `deploy/tv-remote.service`, `deploy/install.sh` | `systemd-deployment`, `linux-system-control`, `lan-security`, `qa-regression` |
| 3 | Confirmar o commitear los cambios iniciales del repositorio (`.agents/`, `.context/`, `.docs/`, `AGENTS.md` y Fase 1) | Working tree completo | — |

**Prerrequisitos del entorno (verificados en este host con `command -v`):**
- Instalados: `google-chrome` (`/usr/bin/google-chrome`), `pactl` (`/usr/bin/pactl`), `pkill` (`/usr/bin/pkill`), `systemctl` (`/usr/bin/systemctl`), `avahi-daemon` (`/usr/sbin/avahi-daemon`), `python3` (`3.14.4`).
- Faltantes: `playerctl` (`sudo apt install playerctl`), `chromium`, `brave-browser` (opcionales si se usa `google-chrome`).

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Inicialización de estructura monorepo, implementación completa de Fase 1 (Backend MVP) y suite `pytest` mockeada (66/66 OK) | Sin commit (`HEAD: c4108a0`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

