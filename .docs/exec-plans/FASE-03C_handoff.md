# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 3C — Fix de autoarranque en Linux Mint XFCE (LightDM/X11) y diagnóstico --check` |
| **Rama** | `main` |
| **Último commit** | `574b1a6 — fix: resolve linux mint xfce autostart issues and add diagnostic check command` (endurecimiento adicional de detección de `DISPLAY=` en `tv-remote.env` sin commitear) |
| **Fecha de cierre** | `2026-12-07 19:29` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟡 Pendiente de verificación en notebook Linux Mint XFCE` |
| **Avance estimado** | `100 %` implementado y validado localmente; pendiente prueba de reinicio en Mint XFCE |

**Resumen (2–4 líneas):** El usuario reportó problemas con el inicio automático al encender la notebook en **Linux Mint XFCE**. Se corrigieron los fallos de `systemd --user` en `deploy/tv-remote.service` (se eliminó `Wants=graphical-session.target network-online.target`, se agregó `XAUTHORITY` y `StartLimitIntervalSec=0`), se añadió el helper `deploy/start-session.sh` disparado por un hook XDG en `~/.config/autostart/tv-remote.desktop`, y se incorporó `./deploy/install.sh --check` (diagnóstico de solo lectura) junto con guía específica para Mint XFCE en `README.md`.

---

## 2. Alcance y Criterios de Aceptación

Referencia: reporte de autoarranque en Linux Mint XFCE + skill `systemd-deployment`.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Eliminar `Wants=graphical-session.target` y `Wants=network-online.target` de `deploy/tv-remote.service`, ordenar audio (`pipewire-pulse`/`pulseaudio`), agregar `XAUTHORITY` y `StartLimitIntervalSec=0` | ✅ | `deploy/tv-remote.service`; `systemd-analyze --user verify` → `rc: 0` |
| CA-2 | Script `deploy/start-session.sh` + instalación automática de `~/.config/autostart/tv-remote.desktop` que importa variables gráficas reales (`DISPLAY`, `XAUTHORITY`, `WAYLAND_DISPLAY`, `XDG_SESSION_TYPE`, audio) y reinicia `tv-remote.service` solo si está detenido o con entorno faltante/desactualizado | ✅ | `deploy/start-session.sh`, `deploy/install.sh`; `bash -n` OK, `desktop-file-validate` → `rc: 0` |
| CA-3 | Modo diagnóstico de solo lectura `./deploy/install.sh --check` (sin exponer el valor de `TV_REMOTE_PIN`) y verificación de estado tras `restart` en `install.sh` | ✅ | `./deploy/install.sh --check` ejecutado correctamente |
| CA-4 | Documentar en `README.md` auto-login, Wi-Fi para todos los usuarios, `xfce4-power-manager` al cerrar la tapa, depósito de claves Chrome y desinstalación de `tv-remote.desktop` | ✅ | `README.md` |
| CA-5 | Verificación de reinicio en frío en la notebook real con Linux Mint XFCE | ⏳ | Pendiente tras `git push` y `./deploy/install.sh --skip-apt --skip-build` en la notebook |

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Deploy` | `deploy/tv-remote.service` | Modificado | Quita `Wants=graphical-session.target network-online.target`, añade `pipewire-pulse.service pulseaudio.service` en `After=`, `StartLimitIntervalSec=0`, y agrega `XAUTHORITY` y `XDG_CURRENT_DESKTOP` a `PassEnvironment=` |
| `Deploy` | `deploy/start-session.sh` | Nuevo | Helper ejecutable (`chmod +x`) llamado desde XDG autostart: fallback `XAUTHORITY=~/.Xauthority`, espera hasta `5 s` al socket de `systemd --user`, ejecuta `import-environment` + `dbus-update-activation-environment --systemd`, inspecciona `/proc/<MainPID>/environ` y reinicia `tv-remote.service` solo si está caído o sin el display/xauth actual |
| `Deploy` | `deploy/install.sh` | Modificado | Instala `~/.config/autostart/tv-remote.desktop` (atómico, con escape de rutas con espacios y `TryExec`), entrecomilla `ExecStart` si la ruta del repo tiene espacios, importa `XAUTHORITY`/`XDG_CURRENT_DESKTOP`/`DBUS_SESSION_BUS_ADDRESS`, verifica que el servicio quede `active` tras reiniciar (o imprime logs) y añade `--check` (diagnóstico de solo lectura) |
| `Docs` | `README.md` | Modificado | Documenta `--check`, `start-session.sh`, `xfce4-power-manager` en Mint XFCE, Wi-Fi "Todos los usuarios pueden conectarse", GNOME Keyring en Chrome tras auto-login y borrado de `~/.config/autostart/tv-remote.desktop` |
| `Docs` | `.docs/architecture.md` | Modificado | Actualiza descripción de `deploy/` |

**Cambios en el contrato API:** Ninguno.  
**Cambios en dependencias:** Ninguno.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Combinar `systemd --user` (`WantedBy=default.target`, sin `Wants=graphical-session.target`) + hook XDG `~/.config/autostart/tv-remote.desktop` | Solo `WantedBy=graphical-session.target` o solo autostart sin `systemd` | LightDM/XFCE no activa siempre `graphical-session.target`; el patrón híbrido conserva supervisión/reinicio/`journalctl` de `systemd --user` y garantiza `DISPLAY`/`XAUTHORITY` reales una vez cargado `xfce4-session` (también compatible con KDE Plasma/Cinnamon/MATE/LXQt) |
| Comparar `/proc/<MainPID>/environ` antes de reiniciar en `start-session.sh` | Reiniciar `tv-remote.service` incondicionalmente | Evita reinicios innecesarios en entornos donde `systemd --user` ya heredó el display correcto |
| No imprimir el valor de `TV_REMOTE_PIN` en `--check` (`<set>` / `<unset>`) | Volcar `env` completo | Permite que el usuario comparta la salida de `--check` sin filtrar su PIN |

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Sintaxis Bash | `bash -n deploy/install.sh && bash -n deploy/start-session.sh` | ✅ OK |
| Sin usuario hardcodeado | `! grep -rn "ramiro" deploy/` | ✅ OK |
| CLI `--help` y `--check` | `./deploy/install.sh --help` y `./deploy/install.sh --check` | ✅ OK (solo lectura; en PC principal el servicio no está instalado) |
| Unidad `systemd --user` | `systemd-analyze --user verify <tmp>/tv-remote.service` | ✅ `rc: 0`, 0 warnings propios |
| Entrada XDG `.desktop` | `desktop-file-validate <tmp>/tv-remote.desktop` | ✅ `rc: 0`, 0 warnings |
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `136 passed, 1 warning in 1.59s` |
| Reinicio real en Linux Mint XFCE | `reboot` + `./deploy/install.sh --check` + prueba desde celular | ⏳ Pendiente en la notebook real |

**Causa raíz adicional detectada en vivo en Linux Mint XFCE (2026-12-07 20:36):**
- En la notebook (`Shell env`: `DISPLAY=:0.0`, `xdotool getmouselocation` OK), `tv-remote.service` mostraba `proc DISPLAY: 1.0` (`Failed creating new xdo instance` en `xdotool` y Chrome fallando en silencio), porque `EnvironmentFile=-%h/.config/tv-remote.env` sobrescribe las variables importadas por `start-session.sh` si contiene un `DISPLAY=` hardcodeado/malformado.
- Se endurecieron `deploy/install.sh` (`sanitize_stale_display_overrides()` comenta automáticamente líneas `DISPLAY=`/`WAYLAND_DISPLAY=`/`XAUTHORITY=` malformadas o distintas a la sesión activa en `~/.config/tv-remote.env`, conservando `TV_REMOTE_PIN` y permisos `0600`, y `--check` advierte al instante), `deploy/start-session.sh` (advierte tras `restart` si `DISPLAY`/`WAYLAND_DISPLAY` sigue sin coincidir), `deploy/tv-remote.service` y `README.md`.

**Sin verificar:**
- Confirmación del usuario tras quitar `DISPLAY=` de `~/.config/tv-remote.env` y reiniciar la notebook Linux Mint XFCE.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Entorno Mint XFCE | Si la red Wi-Fi no está marcada como *"Todos los usuarios pueden conectarse"*, NetworkManager puede no reconectar tras auto-login | Media | Verificar ajuste en NetworkManager (documentado en `README.md`) |
| R-2 | Entorno Mint XFCE | Si el usuario aún no activó auto-login en LightDM, `systemd --user` y XDG autostart no arrancan hasta iniciar sesión | Media | Validar `LightDM login:` en `./deploy/install.sh --check` |
| R-3 | Entorno Mint XFCE | `xfce4-power-manager` inhibe `logind` al cerrar la tapa | Media | Configurar acción de tapa cerrada en *Administrador de energía de XFCE* |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Commitear y pushear (incluye `d1b725e` local + Fase 3C) desde la PC | Working tree | — |
| 2 | En la notebook Linux Mint XFCE: `git pull`, `./deploy/install.sh --skip-apt --skip-build`, reiniciar y validar con `./deploy/install.sh --check` + celular | — | `systemd-deployment`, `qa-regression` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fases 1, 2, 2B, 2C, 3 y 3B completadas y probadas en Kubuntu Wayland | `ef46054` / `d1b725e` |
| `2026-12-07` | `Antigravity` | Fase 3C: fix de autoarranque para Linux Mint XFCE (`tv-remote.service`, `start-session.sh`, hook XDG autostart y `--check`) | Sin commit (`HEAD: d1b725e`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

