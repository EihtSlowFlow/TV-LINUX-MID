# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 2B — Incremento 1: Enfoque sin reinicio + Standby/Wake HDMI` |
| **Rama** | `main` |
| **Último commit** | `c972122 — feat: implement frontend PWA MVP and fix backend mount routing for API` (cambios de este incremento sin commitear en el working tree) |
| **Fecha de cierre** | `2026-12-06 19:55` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` |
| **Avance estimado** | `100 %` (Incremento 1 completado; pendiente Incremento 2 touchpad/teclado y Fase 3 deploy) |

**Resumen (2–4 líneas):** El usuario realizó la prueba real de extremo a extremo sobre una notebook **Kubuntu** nueva desde su celular en la misma Wi-Fi: todos los botones del MVP funcionaron correctamente (nota: usar `http://` explícito en el celular para evitar que Chrome envíe `https://`). A partir de ese feedback real se implementó el **Incremento 1** sin dependencias nuevas: detección/enfoque de plataforma ya abierta (`pgrep -f` + `xdotool`/`kdotool` best-effort, `active_app_id` compartido y botón de reinicio `?force=true`) y modo reversible **Reposo TV / Despertar** (`POST /api/system/standby` y `POST /api/system/wake` con `kscreen-doctor` en KDE Wayland y `xset` en X11) para mantener el servidor accesible con la notebook cerrada.

---

## 2. Alcance y Criterios de Aceptación

Referencia: feedback verificado de prueba real en Kubuntu + aprobación explícita del usuario para avanzar de forma incremental.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Prueba manual real del MVP en notebook Kubuntu + celular por Wi-Fi | ✅ | Confirmado por el usuario: todos los botones (`apps`, `media`, `volume`, `power`) funcionaron correctamente en `http://<ip>:8000` |
| CA-2 | Retocar la plataforma ya abierta no mata ni recarga el navegador si el perfil sigue vivo (`pgrep -f`); intenta traer la ventana al frente y permite reinicio explícito (`?force=true`) | ✅ | `backend/app/services/linux_ctrl.py`, `backend/app/routers/apps.py`, `test_apps.py` (`launched` / `focused` / `already_running`) |
| CA-3 | `GET /api/apps` comparte `active_app_id` (limpiándolo si Chrome se cerró manualmente) y `screen_asleep` entre clientes/recargas | ✅ | `AppsListResponse`, `test_list_apps_tracks_and_clears_active_app_id` |
| CA-4 | Modo `Reposo TV` / `Despertar` (`POST /api/system/standby`, `POST /api/system/wake`) apaga/enciende la salida de video manteniendo FastAPI online en Wayland (`kscreen-doctor`) y X11 (`xset`), y despierta best-effort al abrir una app | ✅ | `backend/app/routers/system.py`, `test_system.py`, `test_launching_app_while_screen_asleep_wakes_display` |
| CA-5 | UI actualizada con badge `Activa`, botón hermano de reinicio (sin `<button>` anidados) y botones `Reposo TV` / `Despertar` encima de `Suspender` / `Apagar` (con modal intacto) | ✅ | `frontend/src/components/{AppGrid,PowerBar}.jsx`, `frontend/src/App.jsx`, `npm run build` (`650ms`) |
| CA-6 | Documentación del contrato API actualizada y `pytest` en verde | ✅ | `.docs/architecture.md`; `backend/.venv/bin/pytest -q` → `82 passed, 1 warning in 0.56s` |

**Fuera de alcance / siguiente incremento:**
- **Incremento 2:** Touchpad táctil, teclado remoto y teclas rápidas (`Enter`, `Esc`, flechas, `F`, `Tab`, etc.) vía WebSocket `/ws/touchpad` (`xdotool` en X11 / `ydotool` en Wayland) para navegar plataformas y saltar anuncios.
- **Incremento 3 (Fase 3):** `deploy/tv-remote.service`, `deploy/install.sh` y guía de `logind.conf` (tapa cerrada), auto-login sin contraseña y Wake-on-LAN.

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Backend Schemas` | `backend/app/schemas.py` | Modificado | `AppsListResponse` añade `active_app_id` y `screen_asleep`; `LaunchAppResponse.status` acepta `launched \| focused \| already_running` |
| `Linux Control` | `backend/app/services/linux_ctrl.py` | Modificado | Estado en memoria con `threading.Lock`, `reset_runtime_state()`, `detect_session_type()`, `get_profile_pids()` (`pgrep -f`), `get_active_app_id()`, `focus_platform()` (`kdotool`/`xdotool` best-effort sin reintentos si falta binario), `activate_platform()`, `set_display_power()`, `standby_display()` y `wake_display()` |
| `Backend Router` | `backend/app/routers/apps.py` | Modificado | `GET /api/apps` devuelve `active_app_id` y `screen_asleep`; `POST /api/apps/{app_id}?force=false` delega en `activate_platform()` |
| `Backend Router` | `backend/app/routers/system.py` | Modificado | Nuevos endpoints `POST /api/system/standby` y `POST /api/system/wake` |
| `Frontend API` | `frontend/src/api/client.js` | Modificado | `fetchApps()` devuelve `{ apps, activeAppId, screenAsleep }`, `launchApp(id, { force })` añade `?force=true`, y agrega `standbyDisplay()` y `wakeDisplay()` |
| `Frontend UI` | `frontend/src/components/AppGrid.jsx` | Modificado | Muestra etiqueta `Activa` y botón hermano `RotateCw` (`Reiniciar <app>`) en la tarjeta activa sin anidar `<button>` |
| `Frontend UI` | `frontend/src/components/PowerBar.jsx` | Modificado | Sección `Pantalla y energía` con `Reposo TV` y `Despertar` (`min-h-16`, reversibles) encima de `Suspender` y `Apagar` (`min-h-12`, protegidos con modal de confirmación) |
| `Frontend UI` | `frontend/src/App.jsx` | Modificado | Sincroniza `activeAppId`/`screenAsleep` al iniciar y al volver a primer plano (`visibilitychange`), muestra toasts diferenciados (`Enfocando`, `ya está abierta`, `Reiniciando`, `Abriendo`) y subtítulo `Pantalla en reposo` |
| `Test` | `backend/tests/conftest.py` | Modificado | Fixture `autouse` `reset_linux_ctrl_state()` para aislar estado en memoria entre tests |
| `Test` | `backend/tests/test_apps.py` | Modificado | +7 tests: enfoque X11 sin reiniciar, `already_running` en Wayland sin `kdotool`, `?force=true`, relanzamiento si cerró manualmente, limpieza de `active_app_id`, despertar desde standby y limpieza si falla `Popen` |
| `Test` | `backend/tests/test_system.py` | Modificado | +6 tests: `GET` `405` en `standby`/`wake`, flujo Wayland (`kscreen-doctor`), flujo X11 (`xset` + `s reset`) tolerando `playerctl` ausente, binario faltante sin filtrar nombre y sesión sin entorno gráfico |
| `Test` | `backend/tests/test_linux_ctrl.py` | Modificado | +3 tests: `detect_session_type()`, filtrado de PID propio/basura en `get_profile_pids()` y corte temprano de `kdotool` ausente con fallback XWayland |
| `Docs` | `.docs/architecture.md` | Modificado | Tabla de contrato API actualizada con `active_app_id`, `screen_asleep`, `?force=true`, `standby` y `wake` |

**Cambios en el contrato API:**
- `GET /api/apps` ahora incluye `"active_app_id": "<id>" | null` y `"screen_asleep": bool` (compatible hacia atrás).
- `POST /api/apps/{app_id}` acepta `?force=true` (default `false`) y devuelve `status: "launched" | "focused" | "already_running"`.
- Nuevos endpoints `POST`-only: `POST /api/system/standby` y `POST /api/system/wake`.

**Cambios en dependencias del sistema / paquetes:** Ninguna dependencia Python/npm agregada. Herramientas del SO usadas según entorno: `pgrep` (`procps`), `kscreen-doctor` (KDE Wayland) o `xset` (X11), y opcionales `xdotool` (X11/XWayland) / `kdotool` (KDE Wayland) para enfoque de ventana.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Estado `status: "launched" \| "focused" \| "already_running"` en `LaunchAppResponse` | Devolver siempre `"focused"` aunque no hubiera herramienta de foco | Transparencia real en Wayland sin `kdotool` o X11 sin `xdotool`: evita mentir en el toast mientras igual evita matar la app |
| Mantener `GET /api/health` exactamente como `{"status": "ok"}` y exponer estado en `GET /api/apps` | Agregar campos a `/api/health` o crear un endpoint extra de polling | Mantiene intacto el contrato de liveness y sincroniza varios celulares sin sumar requests |
| Botones `Reposo TV` y `Despertar` directos (sin modal) | Proteger `Reposo TV` con modal igual que `Apagar` | Es 100% reversible en un toque porque FastAPI sigue encendido; `Suspender` y `Apagar` conservan modal obligatorio |
| `standby` usa `playerctl pause` (no `play-pause`) en modo best-effort | Usar `play-pause` o fallar si `playerctl` no está | Evita reanudar un video pausado y garantiza apagar la pantalla aunque no haya reproducción |
| Limpiar `_active_app_id = None` antes de llamar a `open_platform` | Actualizar solo al terminar | Si `pkill` mató la app anterior y `Popen` falla, no queda una app muerta marcada como activa |

**Seguridad aplicada:** Mismas garantías (`shell=False` explícito, timeouts de `5s`, `pgrep`/`pkill` únicamente sobre `profile_dir` absoluto validado, `POST`-only en `/api/system/{standby,wake,suspend,poweroff}`, PIDs/window IDs filtrados con `.isdigit()`, sin filtrar nombres de binarios ni `stderr` al cliente).

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Prueba real MVP en Kubuntu + celular (LAN) | Notebook Kubuntu con `uvicorn --host 0.0.0.0 --port 8000` + navegador móvil en `http://<ip>:8000` | ✅ Todos los botones funcionaron (`apps`, `media`, `volume`, `power`) |
| Build frontend PWA (Incremento 1) | `cd frontend && npm run build` | ✅ `650ms` (`9` entradas precacheadas, `283.87 KiB`) |
| Tests backend (`pytest`, Incremento 1) | `cd backend && .venv/bin/pytest -q` (con `subprocess` bloqueado/mockeado) | ✅ `82 passed, 1 warning in 0.56s` |
| Prueba real en Kubuntu de Incremento 1 | `standby`/`wake` (`kscreen-doctor --dpms`), enfoque sin reinicio y botón `Reiniciar` | ⏳ Pendiente de probar tras `git pull && npm run build` en la notebook |

**Hallazgos verificados durante la prueba real en Kubuntu:**
- En Kubuntu reciente `sudo-rs` ignora `-E` (usar `sudo bash -` sin `-E` en `install.sh` si alguna vez se usa pipe) y `apt` ya incluye `nodejs` compatible con Vite 8.
- Si el celular intenta entrar con `https://` automático, `uvicorn` registra `Invalid HTTP request received`; hay que documentar usar `http://` explícito en la LAN.

**Sin verificar:**
- Ejecución real de `kscreen-doctor --dpms off/on` en Kubuntu Wayland y `xset dpms force off/on` en Linux Mint X11 (incluyendo si el Smart TV por HDMI recupera señal y audio al volver de DPMS off).
- Enfoque de ventana real con `xdotool` (X11/XWayland) y captura visual en navegador de los nuevos botones de `AppGrid` y `PowerBar`.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Riesgo | Algunos Smart TV o drivers HDMI tardan unos segundos o cambian el sink de audio por defecto tras `DPMS off` → `on` | Media | Validar en la notebook conectada por HDMI con `Reposo TV` → `Despertar` → volumen |
| R-2 | Riesgo | En KDE Wayland puro (si Chrome corre nativo en Wayland sin `kdotool`), retocar la app activa evitará reiniciarla (`already_running`), pero no podrá robar foco si otra ventana quedó arriba | Baja | En Linux Mint XFCE (X11) `xdotool` sí eleva la ventana; en Kubuntu opcional instalar `kdotool` |
| R-3 | UX | Navegar contenido / saltar anuncios de YouTube requiere cursor + teclado desde el celular | Alta (resuelto en Incremento 2) | Implementar `/ws/touchpad` + teclado + teclas rápidas en el próximo incremento |
| R-4 | Deuda | `StarletteDeprecationWarning` en `pytest` (`httpx` vs `httpx2`) y `4 moderate` transitivos en `npm install` | Baja | Revisar al congelar versiones en Fase 3 |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | **Probar Incremento 1 en la notebook Kubuntu** (después de commitear/pushear): `git pull`, `cd frontend && npm run build`, reiniciar `uvicorn` y probar retocar app activa, botón `Reiniciar`, `Reposo TV` y `Despertar` | — | `qa-regression` |
| 2 | **Incremento 2 — Touchpad, teclado y teclas rápidas:** WebSocket `/ws/touchpad` (`uvicorn[standard]` o `websockets`), endpoints/mensajes de movimiento relativo, click izq/der, scroll, texto y allowlist de teclas (`Return`, `Escape`, `Up/Down/Left/Right`, `Tab`, `space`, `f`, `BackSpace`, `Alt+Left`), backend `xdotool` (X11) + `ydotool` (Wayland), y pestaña/panel táctil en `frontend/` | `backend/requirements.txt`, `backend/app/routers/input.py` (o `touchpad.py`), `backend/app/services/linux_ctrl.py`, `frontend/src/components/TouchpadPanel.jsx`, `frontend/src/App.jsx` | `fastapi-backend`, `linux-system-control`, `lan-security`, `react-vite-pwa`, `tailwind-mobile-ui` |
| 3 | **Incremento 3 (Fase 3) — Despliegue:** `deploy/tv-remote.service` (`systemd --user`), `deploy/install.sh` y guía de tapa cerrada (`logind.conf`), auto-login sin contraseña, UFW LAN y `http://` explícito | `deploy/tv-remote.service`, `deploy/install.sh`, `README.md` | `systemd-deployment`, `linux-system-control`, `lan-security` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fase 1: estructura base, Backend MVP FastAPI y suite `pytest` mockeada (66/66 OK) | `2bcc53e` |
| `2026-12-06` | `Antigravity` | Fase 2: Frontend PWA mobile-first y fix `_FrontendMount` para `405` en `/api/*` | `c972122` |
| `2026-12-06` | `Antigravity` | Prueba real MVP en Kubuntu (OK) + Incremento 1: enfoque sin reinicio, `active_app_id`, `?force=true` y `Reposo TV`/`Despertar` DPMS (82/82 OK) | Sin commit (`HEAD: c972122`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

