# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `[Fase X / #N° issue — Título]` |
| **Rama** | `[main / feature/...]` |
| **Último commit** | `[hash corto — mensaje]` |
| **Fecha de cierre** | `[YYYY-MM-DD HH:MM]` |
| **Autor / Agente** | `[nombre]` |
| **Estado global** | `[🟢 Completada · 🟡 En curso · 🔴 Bloqueada]` |
| **Avance estimado** | `[0–100 %]` |

**Resumen (2–4 líneas):** `[Qué se logró en esta sesión y cuál es el estado resultante.]`

---

## 2. Alcance y Criterios de Aceptación

Referencia: `[.context/initial-requirements.md o issue]`

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | `[Criterio]` | `[✅ / 🟡 / ❌ / ⏳]` | `[Test, endpoint o captura]` |
| CA-2 | `[Criterio]` | `[✅ / 🟡 / ❌ / ⏳]` | `[Test, endpoint o captura]` |

**Fuera de alcance / diferido:** `[Qué se decidió no hacer y por qué (ej. touchpad WebSocket para v2).]`

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `[Backend Router]` | `backend/app/routers/...` | `[Nuevo / Modificado / Eliminado]` | `[Cambio concreto]` |
| `[Linux Control]` | `backend/app/services/linux_ctrl.py` | `[...]` | `[...]` |
| `[Config]` | `backend/config/apps.json` | `[...]` | `[...]` |
| `[Frontend]` | `frontend/src/...` | `[...]` | `[...]` |
| `[Deploy]` | `deploy/...` | `[...]` | `[...]` |
| `[Test]` | `backend/tests/...` | `[...]` | `[...]` |

**Cambios en el contrato API:** `[Endpoints nuevos/modificados, o "Ninguno"]`
**Cambios en dependencias del sistema / paquetes:** `[apt, pip o npm, o "Ninguno"]`

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| `[ej: pkill -f sobre perfil ~/.tv-profile]` | `[ej: cerrar todo chrome]` | `[No interferir con otras sesiones del usuario]` |

**Seguridad aplicada:** `[shell=False, allowlist de apps.json, validación Pydantic, confirmación de apagado, etc.]`

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Tests backend (`pytest`) | `pytest` (con `subprocess` mockeado) | `[✅ N pasan · ❌ N fallan · ⏳ No ejecutado]` |
| Build frontend | `npm run build` | `[✅ / ❌ / ⏳ No ejecutado]` |
| Prueba manual en Linux | `[Endpoints probados en /docs o curl]` | `[Resultado]` |
| Prueba desde celular (LAN) | `[PWA instalada, botones, volumen, offline]` | `[Resultado]` |

**Sin verificar:** `[Lo que NO se pudo probar y por qué.]`

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | `[Riesgo / Bloqueo / Deuda]` | `[Descripción]` | `[Alta / Media / Baja]` | `[Qué hacer y cuándo]` |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | `[Tarea inmediata]` | `[Rutas]` | `[ej: fastapi-backend, linux-system-control]` |
| 2 | `[Tarea siguiente]` | `[Rutas]` | `[ej: react-vite-pwa, tailwind-mobile-ui]` |

**Prerrequisitos del entorno:** `[ej: sudo apt install playerctl pulseaudio-utils avahi-daemon]`

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `[YYYY-MM-DD]` | `[nombre]` | `[Una línea]` | `[hash]` |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).
