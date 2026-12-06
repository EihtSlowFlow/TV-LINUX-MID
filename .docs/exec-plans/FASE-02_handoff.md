# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 2 — Frontend MVP` |
| **Rama** | `main` |
| **Último commit** | `2bcc53e — feat: initialize project structure with agent definitions and initial documentation` (cambios de Fase 2 sin commitear en el working tree) |
| **Fecha de cierre** | `2026-12-06 11:20` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada` |
| **Avance estimado** | `100 %` (Fase 2 — Frontend MVP) |

**Resumen (2–4 líneas):** Se implementó el frontend PWA mobile-first en `frontend/` con React 19, Vite 8, Tailwind CSS v4, `lucide-react` y `vite-plugin-pwa`, proxy de desarrollo `/api` → `http://localhost:8000`, íconos PNG reales (`192×192`, `512×512`, `180×180`), cliente `fetch` centralizado y UI oscura de una mano (`AppGrid`, `MediaControls`, `PowerBar` con modal de confirmación). Durante la verificación integrada con `frontend/dist/` montado se detectó y corrigió una regresión de Starlette en `backend/app/main.py` donde `Mount("/")` devolvía `404` en vez de `405` para `GET /api/system/*`.

---

## 2. Alcance y Criterios de Aceptación

Referencia: `.context/initial-requirements.md`, `.docs/architecture.md`, `react-vite-pwa` y `tailwind-mobile-ui`.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Setup `React + Vite + Tailwind CSS + lucide-react + vite-plugin-pwa` (sin Redux/Zustand/router) y proxy dev `/api` → `http://localhost:8000` | ✅ | `frontend/package.json`, `frontend/vite.config.js` |
| CA-2 | Manifiesto PWA `standalone` / `portrait`, `lang: "es"`, íconos `192×192` y `512×512` (`any` + `maskable`) y exclusión `/^\/api\//` en Workbox | ✅ | `frontend/dist/manifest.webmanifest`, `frontend/dist/sw.js` (`9` entradas precacheadas, `277.56 KiB`) |
| CA-3 | Cliente HTTP centralizado en `frontend/src/api/client.js` con rutas relativas `/api/*`, timeouts y manejo de host offline vs error de comando | ✅ | `frontend/src/api/client.js` |
| CA-4 | Grilla de plataformas dinámica desde `GET /api/apps` (sin URLs hardcodeadas) con colores de acento de `apps.json` | ✅ | `frontend/src/components/AppGrid.jsx`; verificado visualmente en `390×844` |
| CA-5 | Controles multimedia y volumen (`-5%`, `Mute`, `+5%`, `-10%`, `+10%`), botones grandes (`min-h-16`), `aria-label`, feedback háptico y tema oscuro `bg-slate-950` | ✅ | `frontend/src/components/MediaControls.jsx`, `frontend/src/App.jsx` |
| CA-6 | Barra de energía (`Suspender`, `Apagar`) protegida por modal de confirmación accesible con foco inicial en `Cancelar` | ✅ | `frontend/src/components/PowerBar.jsx`; verificado en navegador (`Cancelar` enfocado, cierre sin request `poweroff`) |
| CA-7 | Build de producción limpio y compatibilidad single-origin con FastAPI sin sombrear `/api/*` (`405` y JSON `404`) | ✅ | `npm run build` (`318ms`) + `pytest` (`66 passed`) + `TestClient` + verificación visual en `127.0.0.1:8765` |

**Fuera de alcance / diferido:**
- Servicio de usuario `deploy/tv-remote.service` y script `deploy/install.sh` (Fase 3).
- Prueba real en notebook Linux (`google-chrome`, `playerctl`, `pactl`, `systemctl`) e instalación de PWA desde un celular físico en Wi-Fi LAN (Fase 3).
- Touchpad/teclado vía WebSocket (`/ws/touchpad`), lectura de volumen en vivo y PIN opcional (Fase 4 / v2).

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Frontend Config` | `frontend/.gitkeep` | Eliminado | Reemplazado por la app real en `frontend/` |
| `Frontend Config` | `frontend/package.json` | Nuevo | Dependencias `react`, `react-dom`, `lucide-react` y devDependencies `vite`, `@vitejs/plugin-react`, `tailwindcss`, `@tailwindcss/vite`, `vite-plugin-pwa` |
| `Frontend Config` | `frontend/package-lock.json` | Nuevo | Lockfile generado por `npm install` (`node v22.22.1`, `npm 9.2.0`) |
| `Frontend Config` | `frontend/vite.config.js` | Nuevo | Plugins React, Tailwind v4, `VitePWA` (`standalone`, `portrait`, `lang: "es"`, `includeManifestIcons: false`, `navigateFallbackDenylist: [/^\/api\//]`) y proxy `/api` → `http://localhost:8000` |
| `Frontend` | `frontend/index.html` | Nuevo | Documento `lang="es"` tema oscuro (`#020617`), `viewport-fit=cover` y metadatos PWA/Apple |
| `Frontend` | `frontend/src/index.css` | Nuevo | `@import "tailwindcss"` + `color-scheme: dark`, `overscroll-behavior-y: contain` y `safe-area-inset-*` |
| `Frontend` | `frontend/src/main.jsx` | Nuevo | Punto de entrada React (`StrictMode`) |
| `Frontend Assets` | `frontend/public/favicon.svg` | Nuevo | Ícono vectorial TV + play en tema oscuro |
| `Frontend Assets` | `frontend/public/pwa-192x192.png` | Nuevo | Ícono PNG `192×192` antialiased con margen de zona segura |
| `Frontend Assets` | `frontend/public/pwa-512x512.png` | Nuevo | Ícono PNG `512×512` antialiased (`any` y `maskable`) |
| `Frontend Assets` | `frontend/public/apple-touch-icon.png` | Nuevo | Ícono PNG `180×180` para iOS |
| `Frontend API` | `frontend/src/api/client.js` | Nuevo | Cliente `fetch` relativo (`/api/*`), clase `ApiError`, timeouts con `AbortController` (`3s` health / `5s` acciones) y detección de proxy caído (`502/503/504` o `500` no-JSON) |
| `Frontend UI` | `frontend/src/components/AppGrid.jsx` | Nuevo | Grilla 2×2 dinámica desde `/api/apps`, skeleton de carga, fallback offline con `Reintentar`, validación regex de color hex, spinner y `aria-pressed` |
| `Frontend UI` | `frontend/src/components/MediaControls.jsx` | Nuevo | Controles de reproducción (`Anterior`, `Play/Pausa` central ancho, `Siguiente`) y volumen (`-5%`, `Mute`, `+5%` + pasos rápidos `-10%`/`+10%`) |
| `Frontend UI` | `frontend/src/components/PowerBar.jsx` | Nuevo | Botones `Suspender` y `Apagar` con modal bottom-sheet accesible (`role="dialog"`, `aria-modal`, `Escape`, backdrop, foco inicial en `Cancelar`) |
| `Frontend UI` | `frontend/src/App.jsx` | Nuevo | Layout mobile-first `360px–430px`, barra superior con pill de estado siempre visible, slot fijo de toast (`aria-live="polite"`), polling conservador cada `30s` solo con pestaña visible y vibración háptica (`25ms`) |
| `Backend` | `backend/app/main.py` | Modificado | Subclase `_FrontendMount(Mount)` que devuelve `Match.NONE` para `/api` y `/api/*` al montar `frontend/dist/`, preservando `405 Method Not Allowed` y `404` JSON |
| `Test` | `backend/tests/test_main.py` | Modificado | Regresión verificando `404` JSON en `/api/unknown` y `405` en `GET /api/system/{suspend,poweroff}` con `frontend/dist/` montado |

**Cambios en el contrato API:** Ninguno. Se corrigió el comportamiento HTTP al montar `frontend/dist/` para que `/api/*` siga devolviendo `405` y `404` JSON igual que sin build compilado.

**Cambios en dependencias del sistema / paquetes:**
- Runtime (`frontend/package.json`): `react ^19.3.1`, `react-dom ^19.3.1`, `lucide-react ^1.88.0`.
- Build/dev (`frontend/package.json`): `vite ^8.4.1`, `@vitejs/plugin-react ^6.3.1`, `tailwindcss ^4.3.5`, `@tailwindcss/vite ^4.3.5`, `vite-plugin-pwa ^2.0.0`.
- `npm install` instaló `357` paquetes (en `frontend/node_modules/`, ignorado por Git) y reportó `4 moderate severity vulnerabilities` y `npm WARN deprecated glob@11.1.0` en dependencias transitivas de desarrollo.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| Tailwind CSS v4 con `@tailwindcss/vite` | Tailwind v3 con PostCSS + `tailwind.config.js` | Menos archivos de configuración y build muy rápido (`318ms`) |
| `_FrontendMount(Mount)` en `backend/app/main.py` excluyendo `/api/*` | Middleware custom o cambiar `test_system.py` | En Starlette, `Mount("/")` tiene `Match.FULL` y eclipsa `Match.PARTIAL` (`405`) de rutas `POST`-only; excluir `/api/*` en `matches()` lo resuelve en 6 líneas |
| Diferenciar `isNetworkError` (`502/503/504`, `500` sin `detail` JSON, `AbortError`, `TypeError`) de `500` JSON de FastAPI | Marcar la notebook offline ante cualquier error HTTP | Si `playerctl` devuelve `500` porque no hay video reproduciéndose, el remoto muestra `"Sin reproducción activa"` sin indicar erróneamente que la notebook está apagada |
| Polling de `/api/health` cada `30s` pausado cuando `document.visibilityState === 'hidden'` + rechequeo al volver o tocar el pill | Polling agresivo cada `2–5s` | Ahorra batería del celular y permite recargar `apps.json` al instante tocando el indicador superior |
| `includeManifestIcons: false` en `VitePWA` (confiando en `workbox.globPatterns`) | Usar `includeAssets` + `includeManifestIcons: true` + `globPatterns` con `png,svg` | Eliminó 4 entradas duplicadas en `dist/sw.js` (pasó de 13 a 9 entradas exactas) |
| Slot fijo `min-h-8` para el toast de estado | Toast que empuja el layout o aparece sobre los botones | Evita saltos verticales (`layout shift`) debajo del pulgar al presionar rápido volumen |

**Seguridad aplicada:** Validación regex `/^#[0-9A-Fa-f]{6}$/` en los colores de `apps.json` antes de aplicarlos en estilos inline, `encodeURIComponent(appId)` en el cliente HTTP, rutas relativas `/api/*` sin CORS abierto, confirmación obligatoria con foco inicial en `Cancelar` para `suspend`/`poweroff`, y `navigateFallbackDenylist: [/^\/api\//]` en el Service Worker.

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Build frontend PWA | `cd frontend && npm run build` | ✅ `318ms` (`dist/manifest.webmanifest`, `dist/sw.js`, `9` entradas precacheadas, `277.56 KiB`) |
| Tests backend (`pytest`) con `frontend/dist/` montado | `cd backend && .venv/bin/pytest -q` | ✅ `66 passed, 1 warning in 0.33s` |
| Smoke check single-origin (`TestClient`) | `GET /`, `GET /api/health`, `GET /manifest.webmanifest`, `GET /api/system/suspend` | ✅ `200`, `200 {"status": "ok"}`, `200 (lang: es)`, `405` |
| Verificación visual e interactiva móvil (`390×844`) | Navegador Chrome DevTools contra Uvicorn local (`127.0.0.1:8765`, `subprocess` mockeado, luego detenido) | ✅ 6/6 checks OK: 0 overflow (`390×844` exacto sin scroll), 4 apps dinámicas, toast `Abriendo Netflix` + `aria-pressed="true"`, toast `Volumen +5%`, modal `¿Apagar la notebook?` con foco en `Cancelar` y cierre sin llamar a `poweroff`, 0 errores de consola, `24/24` HTTP `200` |
| Estado de Git | `git status -uall --short` | ✅ `frontend/node_modules/` y `frontend/dist/` ignorados correctamente |
| Prueba manual en Linux real | Navegador, `playerctl`, `pactl`, `systemctl` sin mock | ⏳ No ejecutado (Fase 3) |
| Prueba desde celular físico (LAN) | Instalación PWA y control por Wi-Fi (`http://<hostname>.local:8000`) | ⏳ No ejecutado (Fase 3) |

**Sin verificar:**
- Comportamiento en vivo del proxy de desarrollo `npm run dev` (`:5173` → `:8000`) — se verificó el flujo de producción single-origin (`:8765`), mientras que la regla `server.proxy['/api']` quedó configurada en `vite.config.js`.
- Instalación real de la PWA y vibración háptica (`navigator.vibrate`) en un smartphone Android/iOS sobre la LAN.
- Comandos reales del SO (`google-chrome`, `playerctl`, `pactl`, `systemctl`).

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Prerrequisito | `playerctl` sigue sin estar instalado en este host (verificado en Fase 1) | Media | Instalar en Fase 3 (`sudo apt install playerctl`, incluir en `deploy/install.sh`) |
| R-2 | Riesgo | Posible `SingletonLock` de Chrome/Chromium al ejecutar `pkill -f` seguido inmediatamente de `Popen` | Media | Validar en prueba manual de Fase 3 |
| R-3 | Deuda | `npm install` reportó `4 moderate severity vulnerabilities` y `glob@11.1.0` deprecado en dependencias transitivas de build/Workbox | Baja | Revisar con `npm audit` antes de congelar release; no afecta runtime del navegador |
| R-4 | Deuda | `StarletteDeprecationWarning` en `pytest` por `httpx` vs `httpx2` en `starlette 1.10.0` | Baja | Revisar al fijar versiones para despliegue |
| R-5 | UX menor | Si se agregan más de 6–8 plataformas en `apps.json`, la pantalla móvil requerirá scroll vertical (comportamiento esperado con `min-h-dvh`) | Baja | Mantener 4–6 plataformas o aceptar scroll natural |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | **Fase 3 — Integración y Despliegue:** Crear servicio `systemd --user` (`tv-remote.service`, nunca `root`) e instalador idempotente `install.sh` (venv, `npm run build`, dependencias del sistema, `avahi-daemon`, guía UFW LAN) | `deploy/tv-remote.service`, `deploy/install.sh` (eliminar `deploy/.gitkeep`), `README.md` | `systemd-deployment`, `linux-system-control`, `lan-security` |
| 2 | **Smoke test real en Linux y LAN:** Instalar `playerctl`, levantar `tv-remote.service`, probar `POST /api/apps/*`, multimedia, volumen y la PWA desde un celular en `http://<hostname>.local:8000` | — | `qa-regression` |
| 3 | Commitear los cambios de la Fase 2 | `frontend/`, `backend/app/main.py`, `backend/tests/test_main.py`, `.docs/exec-plans/FASE-02_handoff.md` | — |

**Prerrequisitos del entorno:**
- Node `v22.22.1`, npm `9.2.0`, Python `3.14.4` (verificados).
- Falta instalar `playerctl` (`sudo apt install playerctl`) para pruebas multimedia reales.

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-06` | `Antigravity` | Fase 1: estructura base del monorepo, Backend MVP FastAPI y suite `pytest` mockeada (66/66 OK) | `2bcc53e` |
| `2026-12-06` | `Antigravity` | Fase 2: Frontend PWA mobile-first (`React 19 + Vite 8 + Tailwind v4 + Lucide + vite-plugin-pwa`), fix de `_FrontendMount` para `405` en `/api/*` y verificación visual móvil (`390×844`) | Sin commit (`HEAD: 2bcc53e`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

