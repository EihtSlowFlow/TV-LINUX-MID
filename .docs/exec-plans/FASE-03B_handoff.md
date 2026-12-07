# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 3B — PIN opcional de LAN (TV_REMOTE_PIN) y guía de desinstalación` |
| **Rama** | `main` |
| **Último commit** | `ef46054 — feat: add optional LAN PIN authentication with rate limiting and secure frontend unlocking modal` |
| **Fecha de cierre** | `2026-12-06 20:56` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` |
| **Avance estimado** | `100 %` |

**Resumen (2–4 líneas):** Se implementó autenticación opcional por **PIN en LAN** leída exclusivamente desde la variable de entorno `TV_REMOTE_PIN` (desactivada por defecto si no está definida, sin hardcodear secretos ni tocar `apps.json`). Protege todos los endpoints HTTP (`/api/{apps,media,system,input}/*`) vía header `X-TV-Pin` y `WS /ws/touchpad` vía frame inicial `{"type": "auth", "pin": "..."}` (sin exponer el PIN en URLs ni logs), con comparación en tiempo constante, rate limit por IP (`5` fallos / `60 s` → `429`), pantalla de desbloqueo oscura en frontend y guía de desinstalación completa en `README.md`.

---

## 2. Alcance y Criterios de Aceptación

Referencia: solicitud del usuario + skill `lan-security`.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | PIN leído exclusivamente de `TV_REMOTE_PIN`; desactivado por defecto (0 impacto si está vacío/ausente) | ✅ | `backend/app/auth.py`; `test_pin_disabled_by_default_and_for_whitespace` |
| CA-2 | Comparación en tiempo constante (`secrets.compare_digest`) + rate limiting por IP (`5` intentos fallidos cada `60 s` → `429`) sin penalizar requests sin header | ✅ | `backend/app/auth.py`; `test_pin_rate_limit_blocks_after_max_failures_and_recovers`, `test_protected_routes_require_pin_without_burning_rate_limit` |
| CA-3 | Todos los endpoints `/api/{apps,media,system,input}/*` protegidos con `Depends(require_pin)` y `GET /api/health`, `GET /api/auth/status`, `POST /api/auth/verify` públicos | ✅ | `backend/app/routers/*.py`, `backend/app/main.py`, `test_auth.py` |
| CA-4 | `WS /ws/touchpad` exige frame inicial `{"type": "auth", "pin": "..."}` (timeout `5 s`, cierres `4401`/`4429`) cuando el PIN está activo | ✅ | `backend/app/routers/input.py`, `test_ws_touchpad_requires_auth_frame_when_pin_enabled`, `test_ws_touchpad_rate_limit_and_timeout` |
| CA-5 | UI oscura `PinModal.jsx` (guardar en `localStorage`, mostrar/ocultar, teclado `123/ABC`, candado de bloqueo en header solo si `pin_required === true`, manejo `401`/`429` en HTTP y WS) | ✅ | `frontend/src/components/PinModal.jsx`, `client.js`, `TouchpadPanel.jsx`, `App.jsx`, `npm run build` (`440ms`) |
| CA-6 | Documentación de PIN opcional y desinstalación limpia en `README.md` y `.docs/architecture.md` | ✅ | `README.md`, `.docs/architecture.md`, `deploy/tv-remote.service` |

**Fuera de alcance:**
- Lectura de volumen en vivo (`pactl get-sink-volume`) — opcional futura.

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Backend Auth` | `backend/app/auth.py` | Nuevo | Lectura dinámica de `TV_REMOTE_PIN`, `secrets.compare_digest`, límite deslizante por IP (`5` fallos / `60 s`), `reset_auth_state()` y dependencia `require_pin` (`APIKeyHeader("X-TV-Pin")`) |
| `Backend Schemas` | `backend/app/schemas.py` | Modificado | Agrega `AuthStatusResponse`, `PinVerifyRequest`, `WsAuthMessage` (integrado en `TouchpadMessage`) |
| `Backend Router` | `backend/app/routers/{apps,media,system}.py` | Modificado | Protegidos a nivel de router con `dependencies=[Depends(require_pin)]` |
| `Backend Router` | `backend/app/routers/input.py` | Modificado | Rutas HTTP protegidas con `Depends(require_pin)`; `_authenticate_ws()` en `/ws/touchpad` (`timeout=5s`, códigos `4401` y `4429`) |
| `Backend` | `backend/app/main.py` | Modificado | Agrega `GET /api/auth/status` y `POST /api/auth/verify` |
| `Frontend API` | `frontend/src/api/client.js` | Modificado | Persistencia segura en `localStorage` (`tv_remote_pin`), header automático `X-TV-Pin`, `fetchAuthStatus()`, `verifyPin()`, constantes `WS_CLOSE_UNAUTHORIZED`/`WS_CLOSE_RATE_LIMITED` |
| `Frontend UI` | `frontend/src/components/PinModal.jsx` | Nuevo | Modal oscuro de desbloqueo con toggle mostrar/ocultar PIN y selector de teclado `123 / ABC` |
| `Frontend UI` | `frontend/src/components/TouchpadPanel.jsx` | Modificado | Handshake `{"type": "auth", "pin": "..."}` antes de enviar `move`/`scroll`, manejo de `4401`/`4429` sin loops de reconexión y manejo de `401` en fallback HTTP |
| `Frontend UI` | `frontend/src/App.jsx` | Modificado | Chequea `/api/auth/status`, limpia PIN obsoleto si se desactivó en el servidor, muestra botón candado para bloquear cuando `pinRequired === true`, evita limpiar errores durante polling periódico |
| `Test` | `backend/tests/conftest.py` | Modificado | Limpia `TV_REMOTE_PIN` y `auth.reset_auth_state()` en cada test |
| `Test` | `backend/tests/test_auth.py` | Nuevo | +19 tests: desactivado por defecto, 13 rutas protegidas, válido/inválido, rate limit `429` y recuperación por ventana, aislamiento por IP, reset tras éxito, WS `auth`/`4401`/`4429`/timeout |
| `Deploy / Docs` | `deploy/tv-remote.service`, `.docs/architecture.md`, `README.md` | Modificado | Documentación de `TV_REMOTE_PIN` (`chmod 600 ~/.config/tv-remote.env`) y sección completa de desinstalación |

**Cambios en el contrato API:**
- Nuevos endpoints públicos: `GET /api/auth/status` (`{"status": "ok", "pin_required": bool}`) y `POST /api/auth/verify` (`{"pin": "..."}`).
- Cuando `TV_REMOTE_PIN` está definido: `/api/{apps,media,system,input}/*` exigen header `X-TV-Pin` (`401`/`429`) y `WS /ws/touchpad` exige frame inicial `{"type": "auth", "pin": "..."}` (`4401`/`4429`). Cuando no está definido, el contrato anterior se mantiene intacto.

**Cambios en dependencias:** Ninguno (usa `secrets` de la biblioteca estándar de Python y `localStorage` nativo).

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Frame inicial `{"type": "auth", "pin": "..."}` en `WS /ws/touchpad` | Query param `?pin=1234` o cookie de sesión | Los navegadores no permiten headers custom en `new WebSocket()`; `?pin=` filtraría el PIN en logs de acceso de `uvicorn` |
| No contar requests sin header `X-TV-Pin` como fallo de rate limit | Contar cada `401` | Abrir la app por primera vez desde un celular nuevo no debe consumir intentos ni disparar `429` |
| Toggle `123 / ABC` en `PinModal.jsx` | Solo `inputMode="numeric"` | Permite teclado numérico grande por defecto (`2580`) sin impedir PINs alfanuméricos (`casa2026`) en Android |

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Build frontend PWA | `cd frontend && npm run build` | ✅ `440ms` (`9` entradas precacheadas, `316.78 KiB`) |
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `136 passed, 1 warning in 1.54s` (+19 tests) |
| Prueba real en Kubuntu con `TV_REMOTE_PIN` y `tv-remote.service` | Celular en LAN + `PinModal` + `WS /ws/touchpad` + `systemd --user` | ✅ Confirmado por el usuario (funcionó todo; nota: verificar que la clave sea `TV_REMOTE_PIN` sin typos en `~/.config/tv-remote.env`) |

**Sin verificar:**
- Instalación y ejecución en la notebook definitiva con **Linux Mint XFCE (X11)** (`xdotool`, `xset dpms` y auto-arranque tras reinicio + tapa cerrada).
- Desinstalación en la notebook de pruebas Kubuntu (comandos documentados en `README.md`).

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Seguridad LAN | En HTTP plano (`http://<ip>:8000`), el PIN viaja sin cifrado TLS dentro de la Wi-Fi local | Baja (LAN doméstica) | Adecuado para evitar toques accidentales o invitados en red privada; no exponer el puerto `8000` a internet |
| R-2 | Permisos | `~/.config/tv-remote.env` debe tener `chmod 600` si contiene `TV_REMOTE_PIN` | Baja | Documentado explícitamente en `README.md` |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Commitear/pushear Fase 3B y probar `TV_REMOTE_PIN` + `tv-remote.service` en la notebook Kubuntu | — | `qa-regression` |
| 2 | Desinstalar el servicio temporal de la notebook Kubuntu cuando terminen las pruebas e instalar con `./deploy/install.sh` en la notebook definitiva con Linux Mint XFCE | — | `systemd-deployment` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fase 1: Backend MVP FastAPI (66/66) | `2bcc53e` |
| `2026-12-06` | `Antigravity` | Fase 2: Frontend PWA mobile-first + fix `_FrontendMount` `405` | `c972122` |
| `2026-12-06` | `Antigravity` | Incremento 1: enfoque sin reinicio, `active_app_id` y `Reposo TV`/`Despertar` DPMS (82/82) | `1a58dd7` |
| `2026-12-06` | `Antigravity` | Incremento 2: touchpad/teclado/D-pad `WS /ws/touchpad` (117/117) | `84487c9` |
| `2026-12-06` | `Antigravity` | Fase 3: `tv-remote.service`, `install.sh` y `README.md` | `9676e43` |
| `2026-12-06` | `Antigravity` | Fase 3B: PIN opcional `TV_REMOTE_PIN` (HTTP + WS + rate limit + `PinModal`) y guía de desinstalación (136/136 + probado en Kubuntu) | `ef46054` |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

