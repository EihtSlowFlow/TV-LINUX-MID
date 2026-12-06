# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 3 — Integración y Despliegue (systemd --user, install.sh y README)` |
| **Rama** | `main` |
| **Último commit** | `84487c9 — feat: implement touchpad websocket and xdotool/ydotool input control suite` (cambios de Fase 3 sin commitear en el working tree) |
| **Fecha de cierre** | `2026-12-06 20:38` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` |
| **Avance estimado** | `100 %` (Fases 1, 2, Incremento 1, Incremento 2 y Fase 3 completadas) |

**Resumen (2–4 líneas):** El usuario confirmó que el **Incremento 2** (touchpad táctil WebSocket, teclado remoto, D-pad y `ydotool 1.0.4` + `ydotoold`) funcionó por completo en su notebook Kubuntu Wayland real desde el celular. Se completó la **Fase 3**: plantilla `deploy/tv-remote.service` (`systemd --user`, nunca `root`), instalador idempotente `deploy/install.sh` (compatible con X11/Linux Mint y Wayland/Kubuntu, preserva `apps.json`) y `README.md` operativo con guía de notebook cerrada 24/7, auto-login, Wayland/`ydotoold`, UFW y troubleshooting.

---

## 2. Alcance y Criterios de Aceptación

Referencia: `.context/initial-requirements.md`, `.docs/architecture.md` y skill `systemd-deployment`.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Prueba real del Incremento 2 en notebook Kubuntu Wayland + celular confirmada | ✅ | Reportado por el usuario (`84487c9` con `ydotoold --socket-path=/tmp/.ydotool_socket` y `YDOTOOL_SOCKET`) |
| CA-2 | Servicio de usuario `deploy/tv-remote.service` bajo `~/.config/systemd/user/` (nunca `root`), ordenado tras `graphical-session.target` y `network-online.target`, usando `%h` sin usuario hardcodeado y con `Restart=on-failure` | ✅ | `deploy/tv-remote.service`; `systemd-analyze --user verify` → exit code `0` (sin warnings propios) |
| CA-3 | Script `deploy/install.sh` ejecutable e idempotente que rechaza `root`, preserva `backend/config/apps.json`, soporta `--skip-apt`, `--skip-build` y `--configure-ufw`, detecta X11 vs Wayland e instala/reinicia `tv-remote.service` | ✅ | `deploy/install.sh` (`chmod +x`), `bash -n` OK, `--help` OK, sin usuario hardcodeado |
| CA-4 | Documentación completa en `README.md` (instalación, `http://` explícito, `apps.json`, tapa cerrada `logind.conf`, auto-login, Wayland `ydotoold`, UFW LAN, Wake-on-LAN, dev/tests y troubleshooting) | ✅ | `README.md` |
| CA-5 | Separación estricta de capas (`deploy/` solo servicio e instalador; `deploy/.gitkeep` eliminado) y suite backend en verde | ✅ | `backend/.venv/bin/pytest -q` → `117 passed, 1 warning in 0.80s` |

**Fuera de alcance / diferido (opcional futuro):**
- Lectura de volumen en vivo (`pactl get-sink-volume`) y PIN opcional de autenticación LAN (`~/.config/tv-remote.env` ya quedó preparado con `EnvironmentFile=-%h/.config/tv-remote.env`).
- Certificado HTTPS local (ej. `mkcert`) si alguna vez se requiere instalación WebAPK `standalone` estricta en Android Chrome.

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Deploy` | `deploy/.gitkeep` | Eliminado | Reemplazado por `tv-remote.service` e `install.sh` |
| `Deploy` | `deploy/tv-remote.service` | Nuevo | Unidad `systemd --user` con `%h`, `After=graphical-session.target network-online.target`, `EnvironmentFile=-%h/.config/tv-remote.env`, `PassEnvironment`, `Restart=on-failure` (`3s`) y `WantedBy=default.target` |
| `Deploy` | `deploy/install.sh` | Nuevo | Instalador idempotente (`chmod +x`): bloquea ejecución como `root`, instala deps `apt` según X11 (`xdotool`, `x11-xserver-utils`) o Wayland (`ydotool`), habilita `avahi-daemon`, detecta Node `>= 20.19` en `apt`, reutiliza `backend/.venv`, compila `frontend/dist/`, renderiza ruta con `%h` vía Python `str.replace` (sin errores con `&`/`\`), importa env gráfico y habilita/reinicia `tv-remote.service` |
| `Docs` | `README.md` | Modificado | Guía operativa y de desarrollo completa en español |

**Cambios en el contrato API:** Ninguno.  
**Cambios en dependencias del sistema / paquetes:** Ninguno modificado en esta PC de escritorio (`install.sh` no se ejecutó en vivo sobre la PC principal para no instalar el servicio de TV allí).

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| `WantedBy=default.target` + `Wants=`/`After=graphical-session.target network-online.target` | `WantedBy=graphical-session.target` estricto | En Linux Mint XFCE / LightDM `graphical-session.target` a veces no se activa solo; `default.target` garantiza auto-arranque en XFCE, Lubuntu y Kubuntu manteniendo el orden correcto |
| `EnvironmentFile=-%h/.config/tv-remote.env` (opcional por el prefijo `-`) | Hardcodear `YDOTOOL_SOCKET` o `DISPLAY` dentro de la unidad | Permite overrides por equipo (`YDOTOOL_SOCKET` en Wayland, `DISPLAY=:0` en XFCE/LightDM, futuro PIN v2) sin editar ni pisar la unidad en actualizaciones |
| Renderizado de `%h/linux-tv-remote` en `install.sh` con Python `str.replace` | `sed` o `${var//pat/rep}` de Bash | Evita fallos con `/`, `\` o `&` (`patsub_replacement` en Bash 5.2+) y funciona aunque el usuario clone en otra carpeta (p. ej. `~/NoSeMeOcurri-NombreA-n-007`) |
| Flag explícito `--configure-ufw` en lugar de modificar el firewall automáticamente | Abrir el puerto `8000` siempre sin preguntar | Evita mutar reglas de red inesperadamente; solo aplica si el usuario lo pide y `ufw` está activo |
| Drop-in `/etc/systemd/logind.conf.d/tv-remote-lid.conf` documentado en `README.md` | Editar `/etc/systemd/logind.conf` directo o desde `install.sh` | No altera archivos del paquete `systemd` ni reinicia la sesión gráfica del usuario durante `install.sh` |

**Seguridad aplicada:** Bloqueo explícito de ejecución como `root` (`EUID == 0`), `sudo` restringido a `apt-get`/`avahi-daemon`/`ufw` (opcional), regla UFW acotada a `192.168.0.0/16`, escritura atómica de la unidad (`mktemp` + `chmod 0644` + `mv -f`) y preservación estricta de `backend/config/apps.json`.

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Prueba real Incremento 2 en Kubuntu Wayland + celular | Notebook Kubuntu con `ydotoold` + `uvicorn` + navegador móvil | ✅ Touchpad, clicks, scroll, teclado y D-pad confirmados por el usuario |
| Sintaxis Bash de `install.sh` | `bash -n deploy/install.sh` | ✅ OK (`shellcheck` no instalado en este host) |
| Ayuda CLI de `install.sh` | `./deploy/install.sh --help` | ✅ OK |
| Ausencia de usuario hardcodeado | `! grep -rn "ramiro" deploy/` | ✅ OK |
| Validación de unidad `systemd --user` | `systemd-analyze --user verify <tmp>/tv-remote.service` (renderizada con `%h/...`) | ✅ Exit code `0`, 0 warnings propios (1 warning ajeno del sistema en `/usr/lib/systemd/user/spice-vdagent.service`) |
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `117 passed, 1 warning in 0.80s` |
| Ejecución real de `./deploy/install.sh` + reinicio completo | En notebook destino (Kubuntu y Linux Mint XFCE) | ⏳ Pendiente en la notebook real |

**Sin verificar:**
- Ejecución completa de `./deploy/install.sh` y auto-arranque tras reinicio (`reboot` + auto-login) en la notebook Kubuntu y en la notebook definitiva con **Linux Mint XFCE (X11)**.
- En Linux Mint XFCE (X11): `xset dpms force off/on` + `xdotool` (touchpad/teclado/enfoque).
- En la notebook con tapa cerrada: recuperación de señal HDMI y sink de audio tras `Reposo TV` → `Despertar`.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Riesgo | En Linux Mint XFCE / LightDM, `systemd --user` puede arrancar antes de importar `DISPLAY` | Baja | Si falla abrir Chrome/DPMS tras reiniciar, agregar `DISPLAY=:0` en `~/.config/tv-remote.env` (documentado en `README.md`) |
| R-2 | Riesgo | En Kubuntu Wayland, `ydotoold` necesita seguir activo tras reiniciar para que funcione `Mouse y teclado` | Media | Configurar regla `udev` de `/dev/uinput` + servicio de `ydotoold` y `YDOTOOL_SOCKET` en `~/.config/tv-remote.env` (en Linux Mint X11 no aplica) |
| R-3 | Riesgo | Si la ruta del repo clonado contuviera espacios, `ExecStart=` sin comillas en systemd podría fallar | Baja | Clonar en ruta estándar sin espacios (`~/linux-tv-remote`) |
| R-4 | Deuda | `StarletteDeprecationWarning` en `pytest` (`httpx` vs `httpx2`) y `4 moderate` transitivos de build en `npm install` | Baja | Revisar al actualizar dependencias en una futura iteración |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Commitear y pushear la Fase 3 desde la PC (`deploy/`, `README.md`, `FASE-03_handoff.md`) | Working tree | — |
| 2 | Probar `./deploy/install.sh` en la notebook Kubuntu (y luego en la definitiva con **Linux Mint XFCE**), verificar `systemctl --user status tv-remote.service` y probar reinicio + auto-login + tapa cerrada | — | `qa-regression`, `systemd-deployment` |
| 3 | *(Opcional v2+)* Lectura de volumen en vivo (`pactl get-sink-volume`) y/o PIN opcional en LAN vía `~/.config/tv-remote.env` | `backend/app/services/linux_ctrl.py`, `backend/app/routers/media.py`, `frontend/` | `fastapi-backend`, `lan-security`, `react-vite-pwa` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fase 1: Backend MVP FastAPI + `pytest` mockeado (66/66) | `2bcc53e` |
| `2026-12-06` | `Antigravity` | Fase 2: Frontend PWA mobile-first + fix `_FrontendMount` `405` | `c972122` |
| `2026-12-06` | `Antigravity` | Incremento 1: enfoque sin reinicio, `active_app_id`, `?force=true` y `Reposo TV`/`Despertar` DPMS (82/82) | `1a58dd7` |
| `2026-12-06` | `Antigravity` | Incremento 2: touchpad/teclado/D-pad (`WS /ws/touchpad` + `/api/input/*`, `xdotool` + `ydotool 1.0.4`, 117/117) | `84487c9` |
| `2026-12-06` | `Antigravity` | Fase 3: `deploy/tv-remote.service`, `deploy/install.sh` idempotente y `README.md` operativo (117/117 + `systemd-analyze` OK) | Sin commit (`HEAD: 84487c9`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

