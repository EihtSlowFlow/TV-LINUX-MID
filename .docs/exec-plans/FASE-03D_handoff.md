# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 3D — Menú ☰, selector de audio HDMI, navegador completo y long-press de volumen` |
| **Rama** | `main` |
| **Último commit** | `e1079eb — feat: add menu drawer, audio output switcher, full browser launcher, and volume long-press` (limpieza de `test_media.py` y notificación nativa de inicio `notify-send` en `start-session.sh` sin commitear) |
| **Fecha de cierre** | `2026-12-07 21:08` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada (validación local en verde; pendiente prueba en vivo en Mint XFCE)` |
| **Avance estimado** | `100 %` |

**Resumen (2–4 líneas):** El usuario confirmó que el fix de autoarranque en **Linux Mint XFCE** (`e89985a`, limpieza automática de `DISPLAY=1.0` + `start-session.sh`) dejó el servicio reinstalado y funcionando. A partir de sus pruebas reales para preparar la entrega al cliente, se implementó el menú discreto **`☰`** (`MenuDrawer.jsx`) con **selector de salida de audio** (HDMI/parlantes/Bluetooth vía `LC_ALL=C pactl`, soportando sinks y perfiles de tarjeta + `move-sink-input`), botón **`Abrir navegador completo`** (`POST /api/system/browser` para login/adblock en `~/.tv-profile` sin terminal), **`Suspender` / `Apagar`** (con modal intacto) y **`Bloquear control`** (si hay PIN), además de **mantener presionado (*long-press*)** en los botones de volumen (`±5%`, `±10%`).

---

## 2. Alcance y Criterios de Aceptación

Referencia: solicitud directa del usuario tras pruebas reales en Linux Mint XFCE.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Reinstalación y funcionamiento en Linux Mint XFCE (`e89985a`) confirmados | ✅ | Reportado por el usuario (`Reinstalado y funcionando`) |
| CA-2 | Menú de 3 barras (`☰`) en la esquina superior izquierda agrupando controles secundarios (`Salida de audio`, `Abrir navegador completo`, `Bloquear PIN` condicional, `Suspender` y `Apagar` con modal) | ✅ | `frontend/src/components/MenuDrawer.jsx`, `PowerBar.jsx`, `App.jsx` |
| CA-3 | Selector de audio (`GET /api/media/audio-outputs`, `POST /api/media/audio-output`) con `LC_ALL=C pactl`, allowlist estricta en vivo (`404` si no existe), soporte para sinks y perfiles inactivos HDMI/analógicos y `move-sink-input` | ✅ | `backend/app/services/linux_ctrl.py`, `backend/app/routers/media.py`, `test_media.py`, lectura real solo lectura sobre `pactl 17.0` en español |
| CA-4 | Botón discreto `Abrir navegador completo` (`POST /api/system/browser`) abriendo `~/.tv-profile` en ventana normal (`--no-first-run --no-default-browser-check --start-maximized`) sin terminal | ✅ | `open_browser_full()` en `linux_ctrl.py`, `system.py`, `test_system.py` |
| CA-5 | *Long-press* en `-5%`, `+5%`, `-10%`, `+10%` (`380ms` inicial, repetición cada `150ms`, sin doble disparo ni menú contextual en Android, accesible por teclado) | ✅ | `frontend/src/components/MediaControls.jsx` |
| CA-6 | Los 3 endpoints nuevos protegidos por `TV_REMOTE_PIN`, build PWA y `pytest` en verde | ✅ | `test_auth.py`; `npm run build` (`407ms`); `pytest` → `148 passed, 1 warning in 2.01s` |

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Backend Schemas` | `backend/app/schemas.py` | Modificado | Agrega `AudioOutputKind`, `AudioOutput`, `AudioOutputsResponse`, `AudioOutputRequest` (`extra="forbid"`) y `AudioOutputSelectResponse` |
| `Linux Control` | `backend/app/services/linux_ctrl.py` | Modificado | `AudioOutputNotFoundError`, `_c_locale_env()`, `_run_command(..., env=...)`, `list_audio_outputs()` (`LC_ALL=C pactl` sinks + perfiles disponibles HDMI/analógicos deduplicados, oculta `auto_null`), `select_audio_output()` (allowlist en vivo + `move-sink-input`) y `open_browser_full()` |
| `Backend Router` | `backend/app/routers/media.py` | Modificado | Agrega `GET /api/media/audio-outputs` y `POST /api/media/audio-output` (`404` si no está en la allowlist en vivo) |
| `Backend Router` | `backend/app/routers/system.py` | Modificado | Agrega `POST /api/system/browser` (`POST`-only) |
| `Frontend API` | `frontend/src/api/client.js` | Modificado | Agrega `fetchAudioOutputs()`, `selectAudioOutput(id)` y `openFullBrowser()` |
| `Frontend UI` | `frontend/src/components/MediaControls.jsx` | Modificado | *Long-press* basado en Pointer Events (`setPointerCapture`, `touch-none`, `onContextMenu` bloqueado, `onClick` solo teclado, `380ms` / `150ms`) y pista `Mantené para repetir` |
| `Frontend UI` | `frontend/src/components/PowerBar.jsx` | Modificado | Exporta `PowerConfirmModal` reutilizable; la vista principal muestra solo `Pantalla` (`Reposo TV` / `Despertar`) |
| `Frontend UI` | `frontend/src/components/MenuDrawer.jsx` | Nuevo | Cajón lateral accesible (`role="dialog"`, `aria-modal`, `Escape`, backdrop) con selector de audio en vivo (recarga tras cambiar perfil), botón `Abrir navegador completo`, `Bloquear control` (solo si `pinRequired`) y `Suspender` / `Apagar` |
| `Frontend UI` | `frontend/src/App.jsx` | Modificado | Botón `☰` (`Menu`) en esquina superior izquierda; mueve `Lock`, `Suspender` y `Apagar` al cajón manteniendo `PowerConfirmModal` |
| `Deploy` | `deploy/start-session.sh`, `deploy/install.sh` | Modificado | Notificación nativa no bloqueante (`notify-send`, `10 s` OK con URLs `.local` e IP LAN, `12 s` advertencia si `DISPLAY` no coincide, `15 s` error crítico si `/api/health` no responde tras `10 s`, flag `--no-notify`, fallback D-Bus para SSH) y `libnotify-bin` en `install.sh` |
| `Test` | `backend/tests/{test_media,test_system,test_auth}.py` | Modificado | +12 tests (y deduplicación posterior de `test_media.py` a 318 líneas / 12 funciones): doble tarjeta, tarjeta única Intel HDA con perfil HDMI inactivo, cambio de sink + `move-sink-input`, cambio de perfil + nuevo sink, rechazo `404`/`422`, falta `pactl`, `POST /api/system/browser` (`GET 405`, binario ausente) y cobertura `TV_REMOTE_PIN` |
| `Docs` | `.docs/architecture.md`, `README.md` | Modificado | Documenta endpoints nuevos, menú `☰`, selector HDMI, *long-press* y flujo sin terminal para adblock/login |

**Cambios en el contrato API:**
- `GET /api/media/audio-outputs` → `{"status": "ok", "outputs": [{"id", "label", "kind", "active"}]}` (protegido por `X-TV-Pin` si `TV_REMOTE_PIN` está activo).
- `POST /api/media/audio-output` (`{"id": "sink:... | profile:card::profile"}`) → `{"status": "ok", "action": "audio-output", "id", "label"}` (`404` si no existe en vivo).
- `POST /api/system/browser` → `{"status": "ok", "action": "browser"}` (`POST`-only, protegido por `X-TV-Pin`).

**Cambios en dependencias:** Ninguno.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Parsear texto plano de `pactl` con `LC_ALL=C` + decodificación UTF-8 | `pactl --format=json` o texto localizado | Se verificó en vivo un bug de `libpulse 17.0` donde `pactl --format=json` con locale español emite `Invalid non-ASCII character` y devuelve `description: "(null)"`; además `LC_ALL=C` funciona también en `pactl 15.x` (PulseAudio) y evita roturas por idioma |
| Incluir perfiles inactivos `hdmi` / `analog` (`available != no`) además de `list sinks` | Listar solo `pactl list short sinks` | En notebooks Intel HDA de una sola tarjeta (común en Linux Mint XFCE), el sink HDMI no existe hasta ejecutar `pactl set-card-profile` |
| Mover `Suspender` y `Apagar` (y el candado PIN) dentro de `☰`, dejando `Reposo TV`/`Despertar` en la pantalla principal | Mantener todo en la vista principal | Evita toques accidentales de apagado en la notebook oculta del cliente y deja el control principal limpio y cómodo en pantallas `360px` |
| No modificar la lista de flags de `open_platform` (`--app --start-fullscreen`) | Agregar flags extra no pedidos en `open_platform` | Mantiene el alcance acotado a lo solicitado sin alterar el contrato probado de lanzamiento de apps |

**Seguridad aplicada:** `shell=False`, allowlist estricta en vivo en `select_audio_output()` (nunca se pasa un string arbitrario del cliente a `pactl`), `sink-inputs` filtrados por `.isdigit()`, los 3 endpoints nuevos heredan `Depends(require_pin)`, `POST`-only en `/api/system/browser`, `extra="forbid"` en `AudioOutputRequest`, sin filtrar nombres de binarios ni `stderr`.

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Build frontend PWA | `cd frontend && npm run build` | ✅ `407ms` (`9` entradas precacheadas, `329.53 KiB`) |
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `148 passed, 1 warning in 2.01s` (+12 tests) |
| Lectura real `list_audio_outputs()` (solo lectura) | `backend/.venv/bin/python -c "... linux_ctrl.list_audio_outputs()"` sobre PipeWire/`pactl 17.0` en español | ✅ 2 salidas limpias (`hdmi` primero, `speaker` activo, UTF-8 correcto, sin `(null)` ni surround duplicado) |
| Prueba en vivo en Linux Mint XFCE + celular | Cambio HDMI ↔ parlantes con video sonando, `Abrir navegador completo` (adblock/login), *long-press* volumen, menú `☰` y `sudo reboot` | ⏳ Pendiente en la notebook del cliente |

**Sin verificar:**
- Cambio real de perfil Intel HDA (`pactl set-card-profile`) en la notebook Linux Mint XFCE conectada al TV por HDMI.
- Ergonomía real del cajón `☰` y *long-press* táctil desde el navegador del celular.
- Reinicio en frío (`sudo reboot`) tras `e89985a` en la notebook Linux Mint XFCE.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Riesgo | En algunas tarjetas PulseAudio/PipeWire, tras `pactl set-card-profile` el nuevo sink HDMI puede tardar ~100–300 ms en aparecer en `pactl list short sinks` | Baja | Si en la notebook Mint el audio cambia de perfil pero no mueve el stream al instante, añadir un reintento breve de detección del nuevo sink |
| R-2 | Entrega cliente | `openssh-server` se instaló temporalmente en la notebook del cliente para mantenimiento | Media | Recordar desinstalarlo (`sudo systemctl disable --now ssh && sudo apt remove --purge -y openssh-server && sudo apt autoremove -y`) antes de entregar la notebook |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Subir Fase 3D (`git add -A && git commit && git push`) y actualizar por SSH en Mint (`git pull && DISPLAY=:0.0 ./deploy/install.sh --skip-apt`) | — | — |
| 2 | Probar desde el celular: menú `☰`, cambio de audio **HDMI ↔ Parlantes** con YouTube sonando, **`Abrir navegador completo`** (instalar *uBlock Origin Lite* / sesiones), *long-press* en volumen y `sudo reboot` | — | `qa-regression` |
| 3 | Checklist de entrega al cliente: desinstalar `openssh-server`, verificar auto-login + Wi-Fi para todos los usuarios + tapa cerrada + PIN acordado | — | `systemd-deployment`, `lan-security` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fases 1, 2, 2B, 2C, 3 y 3B (probado en Kubuntu Wayland) | `ef46054` / `d1b725e` |
| `2026-12-07` | `Antigravity` | Fase 3C: fix autoarranque Mint XFCE + auto-limpieza `DISPLAY=` en `tv-remote.env` (verificado en Mint XFCE) | `574b1a6` / `e89985a` |
| `2026-12-07` | `Antigravity` | Fase 3D: menú `☰`, selector audio HDMI (`LC_ALL=C pactl`), botón navegador completo y *long-press* volumen (148/148; desplegado en `televisor`) | `e1079eb` |
| `2026-12-07` | `Antigravity` | Limpieza de duplicados en `test_media.py` (318 líneas, 148/148) + notificación nativa de inicio (`notify-send`) en `start-session.sh` | Sin commit (`HEAD: e1079eb`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

