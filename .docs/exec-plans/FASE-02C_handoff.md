# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 2C — Incremento 2: Touchpad táctil, teclado remoto y D-pad (/ws/touchpad)` |
| **Rama** | `main` |
| **Último commit** | `1a58dd7 — feat: implement focus without restart, screen standby/wake controls, and active app tracking` (cambios de este incremento sin commitear en el working tree) |
| **Fecha de cierre** | `2026-12-06 20:15` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` |
| **Avance estimado** | `100 %` (Incremento 2 completado; resta Fase 3 de despliegue) |

**Resumen (2–4 líneas):** El usuario confirmó que el **Incremento 1** (`Reposo TV`/`Despertar`, enfoque sin reinicio y `Reiniciar`) funcionó a la perfección en la notebook Kubuntu real. Se implementó el **Incremento 2**: control remoto completo de cursor, scroll, clicks, teclado y D-pad / teclas rápidas vía WebSocket (`/ws/touchpad`) y endpoints HTTP `/api/input/*`, con autodetección **X11 (`xdotool`)** y **Wayland (`ydotool 1.0.4`)**, validación de `Origin`, y UI de 2 pestañas (`Control` | `Mouse y teclado`) en `frontend/`.

---

## 2. Alcance y Criterios de Aceptación

Referencia: `.context/initial-requirements.md` (v2 adelantada) + feedback real en Kubuntu (saltar anuncios, elegir videos y buscar desde el celular).

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Prueba real del Incremento 1 en notebook Kubuntu confirmada | ✅ | Reportado por el usuario (`1a58dd7`: todos los botones funcionaron) |
| CA-2 | Wrappers seguros de puntero, click, scroll, teclas (allowlist estricta) y texto para **X11 (`xdotool`)** y **Wayland (`ydotool 1.0.4`)** | ✅ | `backend/app/services/linux_ctrl.py`; keycodes verificados en `/usr/include/linux/input-event-codes.h`; `test_input.py` |
| CA-3 | WebSocket `/ws/touchpad` con unión discriminada Pydantic, límite `1024 B`, `asyncio.to_thread` y guarda de `Origin` (anti-CSWSH), más `/api/input/{status,click,scroll,key,type}` | ✅ | `backend/app/routers/input.py`, `backend/app/main.py` (`_FrontendMount` excluye `/ws/*`), `test_input.py` |
| CA-4 | Pestaña `Mouse y teclado` (`TouchpadPanel.jsx`) con 1 dedo mover/tap, 2 dedos scroll/click derecho, barra lateral de scroll, sensibilidad (`1×/1.6×/2.6×`), teclado (enviar simple / `+ Enter`), accesos rápidos (`Atrás/Esc/Tab/Full`) y D-pad 3×3 (`⌫`, `Espacio`, `±10s`, flechas, `OK`) | ✅ | `frontend/src/components/TouchpadPanel.jsx`, `frontend/src/App.jsx`, `npm run build` (`644ms`) |
| CA-5 | Proxy `/ws` en Vite y denylist `/^\/ws\//` en Workbox | ✅ | `frontend/vite.config.js` |
| CA-6 | Suite `pytest` completa con `subprocess` mockeado en verde | ✅ | `backend/.venv/bin/pytest -q` → `117 passed, 1 warning in 0.81s` (+35 tests) |

**Fuera de alcance / siguiente incremento:**
- **Fase 3 — Integración y Despliegue:** `deploy/tv-remote.service` (`systemd --user`), `deploy/install.sh` y guía de tapa cerrada (`logind.conf`), auto-login sin contraseña, UFW LAN, `ydotoold` (Wayland) / `xdotool` (X11) y `http://` explícito.

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Backend Config` | `backend/requirements.txt` | Modificado | Agrega `websockets>=14.0` (instalado `17.4` en `backend/.venv`) |
| `Backend Schemas` | `backend/app/schemas.py` | Modificado | `MouseButton`, `InputKey` (13 teclas seguras), `validate_input_text`, `InputStatusResponse`, requests HTTP y unión discriminada `TouchpadMessage` |
| `Linux Control` | `backend/app/services/linux_ctrl.py` | Modificado | `get_input_status`, `move_pointer`, `click_mouse`, `scroll_mouse`, `press_key`, `type_text` para `xdotool` (X11) y `ydotool 1.0+` (Wayland, bitmasks `0xC0`–`0xC2`, `--wheel`, keycodes `evdev`) |
| `Backend Router` | `backend/app/routers/input.py` | Nuevo | `GET /api/input/status`, `POST /api/input/{click,scroll,key,type}` y `WS /ws/touchpad` con guarda `Origin`, límite `1024 B` y `asyncio.to_thread` |
| `Backend` | `backend/app/main.py` | Modificado | Registra `input.router` y actualiza `_FrontendMount` para omitir scopes no-HTTP y `/ws` / `/ws/*` |
| `Frontend Config` | `frontend/vite.config.js` | Modificado | Agrega `/^\/ws\//` a `navigateFallbackDenylist` y proxy `'/ws'` (`ws: true`) |
| `Frontend API` | `frontend/src/api/client.js` | Modificado | Agrega `fetchInputStatus`, `sendMouseClick`, `sendMouseScroll`, `sendInputKey`, `sendInputText` y `getTouchpadWsUrl` |
| `Frontend UI` | `frontend/src/components/TouchpadPanel.jsx` | Nuevo | Panel táctil WebSocket (con reconexión backoff, pausa en background, coalescing `35ms` con resto fraccional, fallback HTTP para botones y aviso si falta `xdotool`/`ydotool`), teclado y D-pad 3×3 |
| `Frontend UI` | `frontend/src/App.jsx` | Modificado | Selector segmentado de 2 pestañas (`Control` \| `Mouse y teclado`) |
| `Test` | `backend/tests/test_input.py` | Nuevo | 35 tests mockeados (X11, Wayland, WebSocket, `Origin`, payloads inválidos, errores sin fugas, montaje estático y guardas de servicio) |
| `Docs` | `.docs/architecture.md` | Modificado | Actualiza estructura monorepo, proxy `/ws/*` y tabla del contrato API |

**Cambios en el contrato API:**
- `GET /api/input/status` → `{"status": "ok", "session": "wayland"|"x11"|"unknown", "backend": "ydotool"|"xdotool"|null, "available": bool}`
- `POST /api/input/click` (`{"button": "left"|"right"|"middle"|"double"}`)
- `POST /api/input/scroll` (`{"dy": -10..10}`, `dy > 0` baja)
- `POST /api/input/key` (`{"key": "up"|"down"|"left"|"right"|"enter"|"escape"|"backspace"|"tab"|"space"|"fullscreen"|"back"|"seek_back"|"seek_forward"}`)
- `POST /api/input/type` (`{"text": "<1..200 chars sin control>", "submit": bool}`)
- `WS /ws/touchpad`: mensajes JSON con `type: "move"|"click"|"scroll"|"key"|"type"` (sin ACK en `move`/`scroll` para baja latencia; ACK `{"status": "ok", "type": ...}` en `click`/`key`/`type`; `{"status": "error", "detail": ...}` ante fallo).

**Cambios en dependencias del sistema / paquetes:**
- Python: `websockets>=14.0` en `backend/requirements.txt` (**recordar correr `.venv/bin/pip install -r requirements.txt` en la notebook**).
- Frontend: ninguna dependencia nueva.
- Sistema Linux en la notebook: `xdotool` (X11 / Linux Mint) o `ydotool` + daemon `ydotoold` (Wayland / Kubuntu 26.04, candidato `1.0.4-3`).

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Apuntar la sintaxis Wayland a **`ydotool 1.0+`** (bitmasks `0xC0`–`0xC2`, `--wheel`, keycodes `evdev`) | Soportar `ydotool 0.1.8` legacy | `apt-cache policy ydotool` en Ubuntu 26.04 (`resolute`) confirmó `1.0.4-3`; la notebook destino definitiva (Linux Mint XFCE) usa X11 (`xdotool`) |
| Agregar `websockets>=14.0` en lugar de `uvicorn[standard]` | Instalar `uvicorn[standard]` (trae `watchfiles`, `uvloop`, `python-dotenv`, `httptools`) | Dependencia mínima necesaria (YAGNI) sin compilaciones C innecesarias |
| Guarda `Origin` en `WS /ws/touchpad` (exact `netloc` en LAN, cross-port solo en `localhost`/`127.0.0.1`) | Aceptar cualquier `Origin` | Evita *Cross-Site WebSocket Hijacking* desde páginas web abiertas en el celular sin romper el proxy Vite `:5173 → :8000` |
| Cerrar el WebSocket al cambiar a la pestaña `Control` o pasar a segundo plano | Mantener WS abierto permanentemente | Ahorra batería en el celular; reconecta en ~10 ms sobre LAN y los botones tienen fallback HTTP |
| Coalescing de `pointermove` cada `35ms` conservando resto fraccional | Enviar cada evento `pointermove` (120+ Hz) | Evita saturar la notebook spawneando cientos de `xdotool`/`ydotool` por segundo y mantiene precisión fina para tocar *"Saltar anuncio"* |

**Seguridad aplicada:** `shell=False`, allowlist cerrada de 13 teclas (sin `Alt+F4`, `Super`, `Ctrl+Alt+Del` ni `Ctrl+C`), deltas `dx`/`dy` acotados a `[-300, 300]`, scroll `[-10, 10]`, texto `1..200` chars sin caracteres de control (`<32` ni `127`), separador `--` antes de deltas negativos y texto libre, límite de frame WS de `1024 B`, `extra="forbid"`, validación `Origin` (`1008`) y respuestas de error genéricas sin filtrar binarios ni `stderr`.

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Instalación Python | `cd backend && .venv/bin/pip install -r requirements.txt` | ✅ `websockets-17.4` instalado |
| Build frontend PWA | `cd frontend && npm run build` | ✅ `644ms` (`9` entradas precacheadas, `307.88 KiB`) |
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` (con `subprocess` mockeado) | ✅ `117 passed, 1 warning in 0.81s` |
| Prueba real `xdotool` / `ydotool` + `WS /ws/touchpad` | En notebook Kubuntu (Wayland) / Linux Mint (X11) desde celular | ⏳ Pendiente de prueba manual |

**Sin verificar:**
- Movimiento táctil, scroll 2 dedos, dirección del scroll (`--wheel -- 0 -dy`) y escritura (`ydotool type`) en Kubuntu Wayland real con `ydotool` + `ydotoold`.
- Comportamiento de `xdotool` en Linux Mint XFCE (X11).
- Nota conocida de `ydotool 1.0.4 type`: envía keycodes crudos con mapa US, por lo que letras con tilde/`ñ` pueden no mapearse igual que en X11 (`xdotool`).
- Captura visual móvil de las 2 pestañas tras agregar la barra segmentada.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Prerrequisito Wayland | En Kubuntu Wayland, `ydotool 1.0.4` requiere el daemon `ydotoold` activo y permisos sobre `/dev/uinput` | Media | Pasar comandos exactos de setup al usuario y documentarlo en Fase 3; en Linux Mint X11 `xdotool` no requiere daemon |
| R-2 | Compatibilidad | En Ubuntu 22.04/24.04 Wayland `apt` trae `ydotool 0.1.8` (sintaxis incompatible con `1.0.4`) | Baja | No afecta a Kubuntu 26.04 (`1.0.4-3`) ni a Linux Mint X11 (`xdotool`) |
| R-3 | UX teclado Wayland | `ydotool type` asume layout US para acentos/`ñ`/símbolos | Baja | Usar texto ASCII para búsquedas en Kubuntu Wayland; en Linux Mint X11 `xdotool` respeta el layout X11 |
| R-4 | UX scroll | Verificar en vivo si la dirección del scroll (`-dy` en `ydotool --wheel`) coincide con "natural scroll" en KDE | Baja | Invertir signo solo si se observa al revés en la prueba real |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | **Probar Incremento 2 en Kubuntu:** commitear/pushear, en la notebook correr `git pull`, `pip install -r requirements.txt`, `npm run build`, instalar `ydotool` + iniciar `ydotoold` y probar touchpad, clicks, scroll, teclado y D-pad | — | `qa-regression` |
| 2 | **Fase 3 — Integración y Despliegue:** `deploy/tv-remote.service` (`systemd --user`), `deploy/install.sh` (idempotente, nunca `root`) y `README.md` con guía de tapa cerrada (`logind.conf`), auto-login sin contraseña, UFW LAN y `http://` explícito | `deploy/tv-remote.service`, `deploy/install.sh`, `README.md` | `systemd-deployment`, `linux-system-control`, `lan-security` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fase 1: Backend MVP FastAPI + `pytest` mockeado (66/66) | `2bcc53e` |
| `2026-12-06` | `Antigravity` | Fase 2: Frontend PWA mobile-first + fix `_FrontendMount` `405` | `c972122` |
| `2026-12-06` | `Antigravity` | Incremento 1: enfoque sin reinicio, `active_app_id`, `?force=true` y `Reposo TV`/`Despertar` DPMS (82/82) | `1a58dd7` |
| `2026-12-06` | `Antigravity` | Incremento 2: touchpad/teclado/D-pad (`WS /ws/touchpad` + `/api/input/*`, `xdotool` + `ydotool 1.0.4`, 117/117) | Sin commit (`HEAD: 1a58dd7`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

