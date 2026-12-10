# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 3F — Calibración modular por RAM y ventanas persistentes LRU en X11` |
| **Rama** | `main` |
| **Último commit** | `829c3a3 — feat: implement dynamic RAM profiling and LRU multi-window X11 app persistence` *(etiqueta de sensibilidad en `TouchpadPanel.jsx` y `--tv-mode` / `--restore-tv-mode` en `deploy/install.sh` pendientes de commit)* |
| **Fecha de cierre** | `2026-12-09 21:38` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` *(implementación y verificación local; pendiente prueba en vivo en notebook X11)* |
| **Avance estimado** | `100 %` |

**Resumen (2–4 líneas):** Se incorporó calibración in situ de RAM mediante un módulo aislado (`backend/app/services/memory_profile.py`) junto con caché de múltiples ventanas Chrome `--app` y desalojo LRU sobre X11 (`xdotool`) para agilizar el cambio entre plataformas sin reiniciar el perfil dedicado `~/.tv-profile`. También se expusieron `GET/POST /api/system/performance` (con guardado atómico en `apps.json` y desalojo inmediato al bajar el límite), `open_app_ids` en `GET /api/apps`, un selector compacto de 4 modos (`Auto` / `Eco` / `Medio` / `Rápido`) en `MenuDrawer.jsx`, la etiqueta `Lista` en tarjetas precargadas de `AppGrid.jsx` y la línea `Performance:` en `./deploy/install.sh --check`.

---

## 2. Alcance y Criterios de Aceptación

Referencia: Solicitud incremental del usuario sobre optimización del cambio de pestaña/plataforma mediante calibración por RAM in situ y `.context/initial-requirements.md`.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Módulo dedicado para leer `MemTotal` de `/proc/meminfo` y resolver presets (`eco`: 1, `balanced`: 2, `performance`: 4) con soporte de override opcional | ✅ | `backend/app/services/memory_profile.py`, `backend/tests/test_memory_profile.py` |
| CA-2 | En X11 con `xdotool` y `max_open_apps > 1`, reutilizar ventanas `--app` abiertas verificando `WM_CLASS` y PID perteneciente a `~/.tv-profile`, pausar con `playerctl pause` y cerrar la menos reciente (LRU) con `xdotool windowclose` | ✅ | `backend/app/services/linux_ctrl.py`, `backend/tests/test_apps.py` (mockeado) |
| CA-3 | `?force=true` y `POST /api/apps/{app_id}/search` en modo persistente cierran solo las ventanas de la plataforma objetivo; arranque frío, `eco`, Wayland o retorno desde `POST /api/system/browser` mantienen cierre limpio vía `pkill -f` | ✅ | `backend/app/services/linux_ctrl.py`, `backend/tests/test_apps.py` |
| CA-4 | `GET /api/apps` devuelve `open_app_ids`; `GET/POST /api/system/performance` heredan `Depends(require_pin)`, validan con Pydantic (`extra="forbid"`), escriben `apps.json` atómicamente y desalojan excedentes | ✅ | `backend/app/routers/apps.py`, `backend/app/routers/system.py`, `backend/tests/test_system.py`, `backend/tests/test_auth.py` |
| CA-5 | Selector `Rendimiento` en `MenuDrawer.jsx` (con RAM detectada y nota honesta cuando no aplica persistencia X11) y micro-etiqueta `Lista` en `AppGrid.jsx` | ✅ | `frontend/src/api/client.js`, `frontend/src/components/MenuDrawer.jsx`, `frontend/src/components/AppGrid.jsx`, `frontend/src/App.jsx`, `npm run build` |
| CA-6 | Diagnóstico `--check` en `deploy/install.sh` muestra RAM y preset calibrado; documentación actualizada | ✅ | `deploy/install.sh`, `.docs/architecture.md`, `README.md`, `bash -n deploy/install.sh` |
| CA-7 | Validación manual en vivo sobre Linux Mint XFCE (`primof@televisor`) | 🟡 | Desplegado en `primof@televisor`: `RAM=3837 MiB mode=auto preset=balanced max_open_apps=2`, `active (MainPID=2016)`, `proc DISPLAY: :0.0`, `GET /api/system/performance` protegido (`PIN required`) y 2 ventanas activas reales (`www.youtube.com` y `open.spotify.com__search_Gota%20de%20miel`). Falta confirmar pausa de audio, consumo bajo video 1080p y la nueva etiqueta táctil. |

**Fuera de alcance / diferido:** Persistencia multi-ventana nativa en Wayland (se mantiene `pkill -f` porque `xdotool search --classname` / `windowactivate` no aplica de forma general a clientes Wayland nativos). Sin nuevas dependencias ni bases de datos.

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| Backend Service | `backend/app/services/memory_profile.py` | Nuevo | Lectura segura de `MemTotal` desde `/proc/meminfo`, umbrales (`3072` y `6144` MiB) y resolución de `PerformanceProfile`. |
| Backend Service | `backend/app/services/linux_ctrl.py` | Modificado | Estado en memoria `_open_app_order` y `_full_browser_open` (limpiados en `reset_runtime_state()` y `standby_display()`), `get_browser_app_state()`, búsqueda X11 por `--classname ^<host>(_\|$)` filtrada por PIDs de `~/.tv-profile`, `_evict_excess_apps()`, reutilización de `focus_platform()` en app única activa, y `get_performance_status()` / `update_performance_preset()` con escritura atómica (`NamedTemporaryFile` + `fsync` + `chmod` + `os.replace`). |
| Backend Schema | `backend/app/schemas.py` | Modificado | Tipos `PerformancePreset` y `PerformanceMode` ubicados antes de los modelos (compatibilidad Python 3.12), campos opcionales `performance_preset` y `max_open_apps` (`1..8`) en `AppsConfig`, `open_app_ids` en `AppsListResponse`, `PerformanceStatusResponse` y `PerformanceUpdateRequest`. |
| Backend Router | `backend/app/routers/apps.py` | Modificado | `GET /api/apps` incluye `open_app_ids` usando una sola consulta `pgrep -f`. |
| Backend Router | `backend/app/routers/system.py` | Modificado | Nuevos endpoints `GET /api/system/performance` y `POST /api/system/performance` protegidos por `require_pin`. |
| Config | `backend/config/apps.json` | Modificado | Agregado `"performance_preset": "auto"`. |
| Frontend API | `frontend/src/api/client.js` | Modificado | `fetchApps()` expone `openAppIds`; se añaden `fetchPerformanceStatus()` y `updatePerformancePreset(mode)`. |
| Frontend UI | `frontend/src/components/AppGrid.jsx` | Modificado | Muestra micro-etiqueta `Lista` en plataformas abiertas en segundo plano (`openAppIds`) que no están activas ni lanzándose. |
| Frontend UI | `frontend/src/components/MenuDrawer.jsx` | Modificado | Nueva sección `Rendimiento` (`Auto` / `Eco` / `Medio` / `Rápido`) con resumen de RAM/límite, manejo de `401`, aviso contextual de X11 y guarda `wasOpenRef` para evitar recargas repetidas mientras el panel permanece abierto. |
| Frontend UI | `frontend/src/App.jsx` | Modificado | Estado `openAppIds`, sincronización no bloqueante tras abrir/buscar app, limpieza en `standby`/`suspend`/`poweroff`/navegador completo/bloqueo y `handleCloseMenu` memoizado. |
| Frontend UI | `frontend/src/components/TouchpadPanel.jsx` | Modificado | Etiqueta visible `Sensibilidad del táctil` sobre el selector `1× / 1.6× / 2.6×` (enlazada con `aria-labelledby` y `aria-pressed`). |
| Deploy | `deploy/install.sh` | Modificado | `run_diagnostics()` (`--check`) imprime `Performance:` (RAM/preset vía `memory_profile.py`) y advierte si detecta `light-locker` o `xfce4-screensaver` activo. Nuevos flags opt-in `--tv-mode` (desactiva apagado automático XFCE y bloqueo `light-locker`/`xfce4-screensaver` a nivel usuario guardando respaldo `0600` en `~/.config/tv-remote-power-backup.json` y manteniendo DPMS activo) y `--restore-tv-mode` (revierte el respaldo o defaults de XFCE y elimina solo overrides autostart marcados). |
| Tests | `backend/tests/test_memory_profile.py` | Nuevo | Cobertura unitaria de `/proc/meminfo`, archivos faltantes/malformados, umbrales y overrides. |
| Tests | `backend/tests/test_apps.py` | Modificado | Cobertura mockeada de enfoque X11 por PID/hostname (ignorando PIDs ajenos), desalojo LRU, `?force=true` y búsqueda por ventana individual, reinicio limpio tras navegador completo y fallback `pkill -f` en `eco`/Wayland. |
| Tests | `backend/tests/test_system.py` | Modificado | Cobertura de `GET/POST /api/system/performance`, guardado atómico sin `.tmp` residuales, validación `422` y desalojo al bajar de `performance` a `eco`. |
| Tests | `backend/tests/test_auth.py` | Modificado | Verificación de `require_pin` en `GET /api/system/performance` y `POST /api/system/performance`. |
| Docs | `.docs/architecture.md`, `README.md` | Modificado | Documentación de `memory_profile.py`, contrato de rendimiento y comportamiento multi-ventana en X11. |

**Cambios en el contrato API:**
- `GET /api/apps`: añade campo compatible hacia atrás `open_app_ids: list[str]`.
- `GET /api/system/performance`: nuevo endpoint protegido por PIN opcional.
- `POST /api/system/performance`: nuevo endpoint protegido por PIN opcional (`{"mode": "auto" | "eco" | "balanced" | "performance"}`).

**Cambios en dependencias del sistema / paquetes:** Ninguno.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Separar la detección de RAM en `memory_profile.py` usando `/proc/meminfo` (stdlib) | Agregar `psutil` o leer RAM dentro de `linux_ctrl.py` | Cero dependencias nuevas, fácil de testear con archivos temporales y reutilizable desde `deploy/install.sh --check`. |
| Umbrales conservadores (`< 3072` → `eco`/1, `3072–6143` → `balanced`/2, `≥ 6144` → `performance`/4) | Cortes exactos en `4096` / `8192` MiB | La memoria reservada por firmware/iGPU hace que notebooks de 4 GiB reporten ~3700–3900 MiB reales. |
| Filtrar `xdotool search --onlyvisible --classname ^<host>(_\|$)` contra `xdotool getwindowpid` ∈ `pgrep -f <profile_dir>` | Activar cualquier ventana coincidente por título o clase | Impide enfocar o cerrar ventanas del Chrome personal del usuario. |
| Al elegir un preset en `POST /api/system/performance`, eliminar un `max_open_apps` manual previo y escribir vía archivo temporal + `os.replace` | Dejar `max_open_apps` intacto o sobreescribir `apps.json` directo | Evita que el selector de la UI parezca ignorado por un override viejo y previene corrupción ante cortes de energía. |
| Mantener atajo `focus_platform()` cuando solo hay 1 app activa en caché | Consultar siempre `--classname` + `getwindowpid` | Ahorra llamadas a `xdotool`, funciona aunque la ventana única navegue a otro dominio (ej. login) y preserva compatibilidad con el contrato existente. |

**Seguridad aplicada:** Todas las llamadas a `subprocess.run`/`Popen` mantienen `shell=False` y timeout de `5 s`; expresiones `WM_CLASS` escapan el hostname derivado de URLs allowlisted de `apps.json` con `re.escape` y verifican pertenencia de PID; `PerformanceUpdateRequest` usa `extra="forbid"`; los errores de I/O o validación en `apps.json` se registran solo en servidor y devuelven respuestas genéricas.

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `189 passed, 1 warning in 2.40s` *(warning conocido de deprecación `httpx` en Starlette 1.10.0)* |
| Build frontend | `cd frontend && npm run build` | ✅ Compilado en `367ms` (`9` entries, `353.20 KiB` precache PWA) |
| Sintaxis y check deploy | `bash -n deploy/install.sh`, `--help`, exclusión mutua `--tv-mode`/`--restore-tv-mode`, `ast.parse` de bloques Python embebidos y `--check` | ✅ Exit `0` (desktop `15910 MiB` → `performance`/4, `Screen locker: none locking (OK)`; notebook `primof@televisor` `3837 MiB` → `balanced`/2 en `829c3a3`) |
| Prueba manual en Linux | Notebook destino `primof@televisor` (Linux Mint XFCE X11) | 🟡 Desplegado y verificado `WM_CLASS` real de 2 ventanas (`www.youtube.com` + `open.spotify.com__search_Gota%20de%20miel`) y bloqueo `401` sin PIN en `/api/system/performance` |
| Prueba desde celular (LAN) | Cambio real entre plataformas Chrome `--app`, badge `Lista` y selector `Rendimiento` | ⏳ No ejecutada desde esta sesión |

**Sin verificar:**
- Que `google-chrome --app=...` en **Linux Mint XFCE / Xfwm4** cambie correctamente el foco fullscreen con `xdotool search --onlyvisible --classname ^<host>(_|$)` + `windowactivate` (y si algún dominio redirige su host inicial antes de registrar `WM_CLASS`, p. ej. login).
- Consumo real de RAM de la notebook cliente (`primof@televisor`) con 2+ plataformas abiertas en simultáneo.
- Render visual interactivo del selector **Rendimiento** y badge `Lista` en celular/tablet real.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Riesgo | En Xfwm4, `xdotool windowactivate` entre ventanas Chrome en modo fullscreen podría ocasionalmente dejar la barra del panel visible o no coincidir si Chrome cambia `WM_CLASS` tras una redirección | Media | Probar cambio YouTube ↔ Spotify en `primof@televisor`; si Xfwm4 ignora `windowactivate`, inspeccionar `xprop WM_CLASS` de la ventana `--app`. |
| R-2 | Riesgo | Si el usuario cierra manualmente una sola ventana Chrome con teclado/mouse en la notebook, `open_app_ids` seguirá mostrándola como `Lista` mientras siga viva otra ventana del perfil TV (al tocarla se relanza limpiamente igual) | Baja | Aceptable para evitar ejecutar `xdotool` en cada `GET /api/apps`. |
| R-3 | Operación | `openssh-server` sigue instalado temporalmente en `primof@televisor` para mantenimiento | Baja | Desinstalarlo antes de entregar la notebook al cliente (`sudo apt remove --purge -y openssh-server`). |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Commitear y pushear cambios desde la PC principal, actualizar `primof@televisor` por SSH y ejecutar `./deploy/install.sh --check` | Ninguno | `systemd-deployment` (solo si aparece ajuste) |
| 2 | Probar en la TV el cambio instantáneo entre plataformas, `?force=true`, búsqueda rápida, bajada de preset a `Eco` y `Reposo TV` | `backend/app/services/linux_ctrl.py` (solo si Xfwm4/`WM_CLASS` requiere ajuste) | `linux-system-control` |
| 3 | Antes de entregar al cliente, remover `openssh-server` y validar auto-login + arranque tras reinicio + `Reposo TV` tras `--tv-mode` | Ninguno | `lan-security` |
| 4 | *(Opcional, en rama dedicada `feat/power-saving-toggle`)* Evaluar toggle de ahorro de energía/bloqueo XFCE desde `MenuDrawer.jsx` con modal de confirmación para notebooks de uso mixto (TV + portátil) | `backend/app/services/linux_ctrl.py`, `backend/app/routers/system.py`, `frontend/src/components/MenuDrawer.jsx` | `linux-system-control`, `lan-security`, `tailwind-mobile-ui` |

**Prerrequisitos del entorno:** En `primof@televisor`, `xdotool` y `playerctl` ya están instalados bajo sesión X11 (`DISPLAY=:0.0`).

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| 2026-12-09 | Antigravity | Implementada Fase 3F: calibración modular por RAM (`memory_profile.py`), ventanas persistentes LRU en X11, endpoints `/api/system/performance`, UI en `MenuDrawer`/`AppGrid`, `--check` y 21 tests nuevos (`189 passed`). | `829c3a3` |
| 2026-12-09 | Antigravity | Agregada etiqueta `Sensibilidad del táctil` sobre `1× / 1.6× / 2.6×` en `TouchpadPanel.jsx` (`npm run build` en `367ms`) y registrados datos verificados del despliegue en `primof@televisor`. | `pendiente` |
| 2026-12-09 | Antigravity | Implementada Opción A en `deploy/install.sh` (`--tv-mode`, `--restore-tv-mode` con respaldo `0600` y `[WARN]` de bloqueador en `--check`) y documentada en `README.md`; Opción B diferida a rama futura `feat/power-saving-toggle`. | `pendiente` |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

