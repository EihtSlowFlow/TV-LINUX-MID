# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `feat/power-saving-toggle — Control de ahorro de energía XFCE (Opción B)` |
| **Rama** | `feat/power-saving-toggle` *(creada desde `main` @ `2c4a2c9`)* |
| **Último commit** | `2c4a2c9 — feat: add touchpad sensitivity label and tv-mode power management flags in install script` *(cambios de la rama pendientes de commit)* |
| **Fecha de cierre** | `2026-12-09 21:44` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` *(implementación y tests mockeados OK; pendiente prueba visual/en vivo en XFCE X11)* |
| **Avance estimado** | `100 %` |

**Resumen (2–4 líneas):** En la rama dedicada `feat/power-saving-toggle` (manteniendo `main` desacoplada con la Opción A en `install.sh`) se añadió el control remoto de ahorro de energía y bloqueo automático para notebooks de uso mixto con **XFCE (X11)**. Incluye el módulo aislado `backend/app/services/power_profile.py` (compatible con el mismo respaldo `0600` y marcador de `deploy/install.sh --tv-mode`), los endpoints `GET`/`POST /api/system/power-saving`, los botones **Activar ahorro** / **Desactivar ahorro** en `MenuDrawer.jsx` y el diálogo de confirmación a pantalla completa `PowerSavingModal.jsx`.

---

## 2. Alcance y Criterios de Aceptación

Referencia: Solicitud del usuario para ofrecer en una rama separada la **Opción B** (toggle de ahorro de energía en `☰ → Opciones` con diálogo explicativo a pantalla completa).

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Módulo aislado `power_profile.py` para consultar, desactivar (modo TV con backup `0600`) y restaurar preferencias XFCE / `light-locker` con allowlist estricta y `shell=False` | ✅ | `backend/app/services/power_profile.py`, `backend/tests/test_power_profile.py` |
| CA-2 | Endpoints `GET /api/system/power-saving` y `POST /api/system/power-saving` protegidos por `require_pin`, con `extra="forbid"` y HTTP `501` fuera de XFCE X11 | ✅ | `backend/app/schemas.py`, `backend/app/routers/system.py`, `backend/tests/test_power_profile.py`, `backend/tests/test_auth.py` |
| CA-3 | Si el respaldo no existe o fue tomado con todos los tiempos en `0` y bloqueo en `false`, `Activar ahorro` aplica defaults útiles de XFCE (`10/15 min` AC, `5/10 min` batería, bloqueo activo) | ✅ | `backend/app/services/power_profile.py`, `test_power_saving_restore_uses_defaults_when_backup_is_all_disabled` |
| CA-4 | Sección **Ahorro de energía** en `MenuDrawer.jsx` (`Activar ahorro` / `Desactivar ahorro` o aviso `Disponible solo en Linux con XFCE (X11)`) + modal a pantalla completa `PowerSavingModal.jsx` | ✅ | `frontend/src/components/MenuDrawer.jsx`, `frontend/src/components/PowerSavingModal.jsx`, `frontend/src/api/client.js`, `npm run build` |
| CA-5 | Documentación actualizada en la rama (`.docs/architecture.md` y `README.md`) | ✅ | `.docs/architecture.md`, `README.md` |
| CA-6 | Prueba manual y visual en vivo sobre notebook Linux Mint XFCE (`primof@televisor`) | ⏳ | Pendiente de commit/push y `git checkout feat/power-saving-toggle` en destino (solo si se despliega esta variante) |

**Fuera de alcance / diferido:** Soporte para KDE Plasma / GNOME / Wayland (reportan `supported: false` / HTTP `501`). Nunca intenta desbloquear una sesión que ya está bloqueada.

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| Backend Service | `backend/app/services/power_profile.py` | Nuevo | Detección de capacidades XFCE/`light-locker` en X11, snapshot atómico `0600` (`~/.config/tv-remote-power-backup.json`), validación estricta de allowlist al restaurar, fallback a defaults XFCE si el backup está vacío/todo desactivado, overrides autostart marcados con `# Managed by Linux TV Remote (--tv-mode)`, `pkill -x` y ajuste inmediato con `xset`. |
| Backend Schema | `backend/app/schemas.py` | Modificado | Añadidos `PowerSavingStatusResponse` y `PowerSavingUpdateRequest` (`extra="forbid"`). |
| Backend Router | `backend/app/routers/system.py` | Modificado | Añadidos `GET /api/system/power-saving` y `POST /api/system/power-saving` (mapea `PowerSavingUnsupportedError` a `501`). |
| Frontend API | `frontend/src/api/client.js` | Modificado | Añadidas `fetchPowerSavingStatus()` y `updatePowerSaving(enabled)`. |
| Frontend UI | `frontend/src/components/PowerSavingModal.jsx` | Nuevo | Diálogo a pantalla completa en móvil (centrado en desktop/tablet) con lista de efectos, advertencia contextual (bloqueo tras `Reposo TV` al activar; falta de bloqueo/PIN al desactivar), instrucciones de reversión y foco inicial seguro en `Cancelar`. |
| Frontend UI | `frontend/src/components/MenuDrawer.jsx` | Modificado | Nueva sección **Ahorro de energía** bajo **Rendimiento** con consulta al abrir el drawer, botones `Activar ahorro` / `Desactivar ahorro`, manejo de `401`/`501` y bloqueo de cierre por `Escape`/backdrop mientras el modal está abierto. |
| Tests | `backend/tests/test_power_profile.py` | Nuevo | 9 pruebas mockeadas cubriendo Wayland/`501`, X11 sin XFCE, ciclo completo desactivar→backup `0600`→restaurar exacto (preservando `.desktop` del usuario), backup todo desactivado, filtrado de entradas manipuladas en backup, error `500` genérico reteniendo backup y validación `422`. |
| Tests | `backend/tests/test_auth.py` | Modificado | Verificación de `require_pin` en `GET` y `POST /api/system/power-saving`. |
| Docs | `.docs/architecture.md`, `README.md` | Modificado | Documentación de `power_profile.py`, `PowerSavingModal.jsx` y endpoints `/api/system/power-saving`. |

**Cambios en el contrato API:**
- `GET /api/system/power-saving`: protegido por PIN opcional. Devuelve `{status, supported, enabled, has_backup, active_lockers}`.
- `POST /api/system/power-saving`: protegido por PIN opcional. Recibe `{"enabled": true | false}`; devuelve el mismo estado o `501` fuera de XFCE X11.

**Cambios en dependencias del sistema / paquetes:** Ninguno.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Aislar la lógica XFCE en `power_profile.py` dentro de la rama `feat/power-saving-toggle` | Integrarla en `linux_ctrl.py` sobre `main` | Mantiene `main` enfocada en notebooks dedicadas (`--tv-mode` en `install.sh`) y reduce riesgo de conflictos al sincronizar esta rama. |
| Compartir `~/.config/tv-remote-power-backup.json` y el marcador de autostart con `deploy/install.sh` | Usar un archivo separado para la UI | Permite alternar sin inconsistencias entre CLI (`--tv-mode`/`--restore-tv-mode`) y celular. |
| No relanzar `light-locker` automáticamente al tocar `Activar ahorro` | Ejecutar `Popen(["light-locker"])` directo | Aplica de inmediato los timers X11 (`xset`) y la configuración persistente evitando bloqueos inesperados en pantalla; el modal aclara que el daemon termina de reactivarse al cerrar sesión o reiniciar. |
| Validar contra allowlists cerradas todo valor leído del JSON de respaldo | Reenviar pares canal/propiedad arbitrarios a `xfconf-query` | Evita inyección de flags o escritura fuera de las preferencias de energía/bloqueo si alguien altera el archivo. |

**Seguridad aplicada:** `shell=False` y timeout de `5 s` en todos los subprocesos, respaldo con permisos `0600` y escritura atómica (`mkstemp` + `fsync` + `os.replace`), validación Pydantic `extra="forbid"`, herencia de `Depends(require_pin)`, allowlist de canales/propiedades/rangos al restaurar, errores `500` sin filtrar `stderr`, y foco por defecto en `Cancelar` en `PowerSavingModal.jsx`.

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `200 passed, 1 warning in 2.52s` *(warning conocido de deprecación `httpx` en Starlette 1.10.0)* |
| Build frontend | `cd frontend && npm run build` | ✅ Compilado en `805ms` (`9` entries, `365.97 KiB` precache PWA) |
| Prueba manual en Linux | Notebook Linux Mint XFCE X11 | ⏳ No ejecutada (esta PC corre KDE Wayland) |
| Prueba desde celular (LAN) | Modal a pantalla completa y transición `Activar`/`Desactivar` | ⏳ No ejecutada |

**Sin verificar:** Ejecución real de `GET`/`POST /api/system/power-saving` sobre Linux Mint XFCE (`xfconf-query`, `gsettings`, `xset`) y revisión visual interactiva de `PowerSavingModal.jsx` en un celular real.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | UX | Si un cliente activa el ahorro de energía mientras la notebook está cerrada atrás del TV, tras `Reposo TV` (o el próximo reinicio) volverá a pedir contraseña sin poder desbloquearla desde el celular | Media | Mitigado con advertencia destacada y foco en `Cancelar` dentro de `PowerSavingModal.jsx`. |
| R-2 | Mantenimiento | Rama de variante larga respecto a `main` | Baja | Hacer `git rebase main` o `git merge main` cuando se sumen mejoras generales a `main`. |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Commitear y pushear `feat/power-saving-toggle` si se desea conservar en `origin` (`git push -u origin feat/power-saving-toggle`) | Ninguno | Ninguno |
| 2 | Probar en una notebook Linux Mint XFCE de uso mixto el flujo desactivar → `Reposo TV` → `Despertar` → activar | `backend/app/services/power_profile.py` (solo si aparece ajuste de entorno) | `linux-system-control` |
| 3 | Volver a `main` (`git checkout main`) cuando quieras seguir trabajando en la versión dedicada al TV | Ninguno | Ninguno |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| 2026-12-09 | Antigravity | Implementada Opción B en `feat/power-saving-toggle`: `power_profile.py`, endpoints `/api/system/power-saving`, `PowerSavingModal.jsx`, sección en `MenuDrawer.jsx`, docs y 11 tests nuevos (`200 passed`). | `pendiente` (base `2c4a2c9`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Confirmar con `git branch --show-current` si se está trabajando en `main` (versión dedicada con `--tv-mode`) o en `feat/power-saving-toggle` (variante con toggle remoto).
3. Verificar con `git status` y `git log -n 5` el estado real del repositorio.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento con solo hechos verificados.

