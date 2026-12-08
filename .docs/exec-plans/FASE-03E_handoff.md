# Informe de Avance y Traspaso (Handoff)

> **Propósito:** Documento de trazabilidad del avance de una fase/issue y traspaso de contexto entre agentes y sesiones.
> **Uso:** Copiar como `.docs/exec-plans/FASE-XX_handoff.md` (o `current_state.md`) al cerrar cada sesión. Mantener solo hechos verificados; no completar con suposiciones.

---

## 1. Resumen Ejecutivo

| Campo | Valor |
|---|---|
| **Proyecto** | `linux-tv-remote` |
| **Fase / Issue** | `Fase 3E — Búsqueda rápida multiplataforma con selector (POST /api/apps/{app_id}/search)` |
| **Rama** | `main` |
| **Último commit** | `e35f44d — feat: add wide viewport layout with simultaneous control and touchpad columns for tablets` (compactación de layout + `Pantalla` movida a `☰` sin commitear) |
| **Fecha de cierre** | `2026-12-07 22:02` |
| **Autor / Agente** | `Antigravity` |
| **Estado global** | `🟢 Completada (validación local en verde; pendiente prueba en vivo en televisor)` |
| **Avance estimado** | `100 %` |

**Resumen (2–4 líneas):** En la notebook `televisor` (Linux Mint XFCE) también se configuraron por SSH los tiempos de inactividad en `0` manteniendo DPMS activo (`xfce4-power-manager` / `xfce4-screensaver` / `xset`) y se corrigió el typo `autologin-user=primo` → `primof` en `/etc/lightdm/lightdm.conf`. En código se implementó la **búsqueda directa multiplataforma**: campo opcional `search_url` en `backend/config/apps.json`, `POST /api/apps/{app_id}/search` con allowlist estricta y percent-encoding `urllib.parse.quote(..., safe="")`, y barra `[ Buscar… | Plataforma ▾ | 🔍 ]` (`SearchBar.jsx`) en la pestaña **Control**.

---

## 2. Alcance y Criterios de Aceptación

Referencia: solicitud del usuario (`Motor Psico [Spotify]`) + skill `lan-security`.

| # | Criterio de aceptación | Estado | Evidencia |
|---|---|---|---|
| CA-1 | Plantilla opcional `search_url` en `backend/config/apps.json` (YouTube, Spotify, Crunchyroll, Netflix), retrocompatible si una app la omite | ✅ | `backend/config/apps.json`, `test_search_app_without_template_returns_400` |
| CA-2 | Validación estricta de `search_url` (`http(s)`, sin espacios/control, exactamente un `{query}` fuera del hostname) y `query` (`1..200`, sin control, no vacía tras `strip`) | ✅ | `schemas.py`, `test_load_apps_config_rejects_invalid_search_url`, `test_search_app_rejects_invalid_queries` |
| CA-3 | `POST /api/apps/{app_id}/search` protegido por `TV_REMOTE_PIN`, usa `quote(query, safe="")` (`%20` compatible con path de Spotify y query strings), despierta pantalla si estaba en reposo y actualiza `active_app_id` | ✅ | `linux_ctrl.py`, `routers/apps.py`, `test_apps.py`, `test_auth.py` |
| CA-4 | Barra compacta `[ Buscar en … | Plataforma ▾ | 🔍 ]` (`SearchBar.jsx`) dinámica desde `apps.json`, con punto de color, `enterKeyHint="search"` y cierre de teclado móvil al buscar | ✅ | `frontend/src/components/SearchBar.jsx`, `App.jsx`, `npm run build` (`471ms`) |
| CA-5 | Suite backend en verde sin regresiones | ✅ | `backend/.venv/bin/pytest -q` → `168 passed, 1 warning in 1.97s` (+20 tests) |

---

## 3. Cambios Realizados

| Capa | Archivo | Tipo | Descripción |
|---|---|---|---|
| `Config` | `backend/config/apps.json` | Modificado | Agrega `search_url` para `netflix`, `youtube`, `crunchyroll` y `spotify` |
| `Backend Schemas` | `backend/app/schemas.py` | Modificado | `validate_search_url_template()`, campo opcional `AppEntry.search_url`, `AppSearchRequest` (`extra="forbid"`) y `SearchAppResponse` |
| `Linux Control` | `backend/app/services/linux_ctrl.py` | Modificado | `build_search_url()` (`urllib.parse.quote(cleaned, safe="")`) y `search_platform()` (despierta DPMS best-effort si estaba en reposo, lanza `--app=<url> --start-fullscreen`, actualiza `_active_app_id`) |
| `Backend Router` | `backend/app/routers/apps.py` | Modificado | Agrega `POST /api/apps/{app_id}/search` (`404` si no existe, `400` si no tiene `search_url`, hereda `Depends(require_pin)`) |
| `Frontend API` | `frontend/src/api/client.js` | Modificado | Agrega `searchApp(appId, query)` |
| `Frontend UI` | `frontend/src/components/SearchBar.jsx` | Nuevo | Barra compacta de búsqueda con dropdown oscuro *in situ* (`role="listbox"` / `role="option"`, reemplaza `<select>` nativo móvil), indicador de color, `Check`, spinner `Loader2`, limpieza y `blur()` al buscar |
| `Frontend UI` | `frontend/src/App.jsx` | Modificado | Integra `<SearchBar />` arriba de `<AppGrid />` en la pestaña **Control** con estado `isSearchingApp` |
| `Frontend UI` | `frontend/src/utils/wallpaper.js`, `MenuDrawer.jsx`, `App.jsx` | Nuevo / Modificado | Fondo personalizado 100 % cliente (`localStorage`): 4 presets oscuros (`Negro`, `Noche`, `Cine`, `Bosque`), selector de foto comprimida en `<canvas>` (`JPEG` ≤ `1280 px`), renderizado seguro con `<img>` (sin CSS `url(...)`), vista previa y sliders de oscuridad (`35–88 %`) y desenfoque (`0–12 px`) |
| `Frontend UI` | `frontend/src/App.jsx`, `MenuDrawer.jsx`, `vite.config.js` | Modificado | Layout adaptable para tablet/desktop (`≥ 768 px`) con `useIsWideViewport()` (`matchMedia`, 1 solo WebSocket): 2 columnas simultáneas (*Control* + *Mouse y teclado*), cajón `md:max-w-[380px]` y `orientation: 'any'` en manifiesto PWA; celular (`< 768 px`) intacto |
| `Test` | `backend/tests/{test_apps,test_linux_ctrl,test_auth}.py` | Modificado | +20 tests: encoding Spotify/YouTube/Crunchyroll/Netflix (`%20`, UTF-8 tildes/`ñ`, `/`, `&`, `#`), `404`, `400` sin `search_url`, `422` queries inválidas, wake desde standby, validación de plantillas `search_url` y protección `TV_REMOTE_PIN` |
| `Docs` | `.docs/architecture.md`, `README.md` | Modificado | Documenta `POST /api/apps/{app_id}/search`, `SearchBar.jsx` y `search_url` |

**Cambios de configuración aplicados en vivo en `primof@televisor` (por SSH, fuera de Git):**
- `xfce4-power-manager` (`dpms-enabled=true`, timers AC/batería e `inactivity-on-ac=0`), `xfce4-screensaver` (`/saver/enabled=false`, `/lock/enabled=false`), `xset s off` + `xset dpms 0 0 0` (verificado con `xset q`).
- `/etc/lightdm/lightdm.conf`: corregido `autologin-user=primo` → `autologin-user=primof` (verificado con `lightdm --show-config`).

**Cambios en dependencias:** Ninguno.

---

## 4. Decisiones Técnicas

| Decisión | Alternativas consideradas | Justificación |
|---|---|---|
| `urllib.parse.quote(cleaned, safe="")` en vez de `quote_plus` | `quote_plus` (espacios como `+`) | En Spotify (`https://open.spotify.com/search/{query}`), `{query}` va en el **path**; `+` se mostraría literal en Spotify, mientras `%20` funciona en path y en query strings (`youtube`, `netflix`, `crunchyroll`) y bloquea inyección de `/`, `&`, `#`, `?` |
| `search_url` opcional en `apps.json` (`str \| None = None`) | Campo obligatorio o URLs hardcodeadas en React | Mantiene allowlist estricta en backend, permite personalizar plataformas y no rompe `apps.json` previos sin `search_url` |

---

## 5. Verificación y Calidad

| Verificación | Comando / Método | Resultado |
|---|---|---|
| Build frontend PWA | `cd frontend && npm run build` | ✅ `371ms` (`9` entradas precacheadas, `349.54 KiB`, `"orientation":"any"`) |
| Tests backend (`pytest`) | `cd backend && .venv/bin/pytest -q` | ✅ `168 passed, 1 warning in 1.97s` (+20 tests) |
| Prueba real en `televisor` (Linux Mint XFCE) | Búsqueda con tildes/espacios en Spotify/YouTube/Crunchyroll/Netflix + notificación de inicio + auto-login tras `reboot` | ⏳ Pendiente de prueba del usuario |

**Sin verificar:**
- Respuesta real de las 4 URLs de búsqueda en Chrome `--app` (especialmente Spotify `/search/Motor%20Psico` y Netflix `/search?q=...` con sesión iniciada).
- Verificación visual en pantalla del celular con `SearchBar` + `AppGrid` + `MediaControls` + `PowerBar`.

---

## 6. Riesgos, Bloqueos y Deuda Técnica

| ID | Tipo | Descripción | Severidad | Acción sugerida |
|---|---|---|---|---|
| R-1 | Entrega cliente | `openssh-server` sigue instalado temporalmente en `televisor` | Media | Desinstalar (`sudo systemctl disable --now ssh && sudo apt remove --purge -y openssh-server && sudo apt autoremove -y`) antes de entregar al cliente |
| R-2 | Red cliente | Recordar configurar el Wi-Fi del cliente como *"Todos los usuarios pueden conectarse"* al instalar en su casa | Baja | Incluido en checklist de `README.md` |

---

## 7. Próximos Pasos

| Prioridad | Tarea | Archivos previstos | Skills a cargar |
|---|---|---|---|
| 1 | Subir Fase 3E (`git add -A && git commit && git push`) y desplegar por SSH en `televisor` (`git pull && DISPLAY=:0.0 ./deploy/install.sh --skip-apt`) | — | — |
| 2 | Probar búsqueda (`Motor Psico [Spotify]`, YouTube, Crunchyroll, Netflix), selector HDMI, navegador completo, notificación de arranque y `sudo reboot` | — | `qa-regression` |
| 3 | Desinstalar `openssh-server` en `televisor` antes de entregar al cliente | — | `lan-security` |

---

## 8. Historial de Sesiones

| Fecha | Autor | Resumen | Commit |
|---|---|---|---|
| `2026-12-07` | `Antigravity` | Fase 3D: menú `☰`, selector audio HDMI, navegador completo, *long-press* volumen (148/148) | `e1079eb` |
| `2026-12-07` | `Antigravity` | Limpieza de `test_media.py` + notificación nativa de inicio `notify-send` en `start-session.sh` | `b55460b` |
| `2026-12-07` | `Antigravity` | Fase 3E: búsqueda rápida multiplataforma con combo (`POST /api/apps/{app_id}/search`, `SearchBar.jsx`, 168/168) | `4bc7a9e` |
| `2026-12-07` | `Antigravity` | Reemplazo de `<select>` nativo por dropdown oscuro *in situ* en `SearchBar.jsx` | `654c9c8` |
| `2026-12-07` | `Antigravity` | Fondo personalizado por celular (`wallpaper.js` + `☰ → Fondo del control` con presets, foto comprimida, oscuridad y desenfoque) | `3e4bb73` |
| `2026-12-07` | `Antigravity` | Fix estiramiento de wallpaper al scrollear en móvil (`h-lvh` fijo + `overscroll-behavior: none` en `html`/`body`) — confirmado en vivo por el usuario | `46836f8` |
| `2026-12-07` | `Antigravity` | Layout adaptable 2 columnas para tablet (`≥ 768 px`, `useIsWideViewport`) y `orientation: 'any'` en PWA | `e35f44d` |
| `2026-12-07` | `Antigravity` | `Pantalla` (`Reposo TV`/`Despertar`) movida dentro de `☰` debajo de `Navegador TV` y espaciado compacto sin `justify-between` | Sin commit (`HEAD: e35f44d`) |

---

## 9. Protocolo de Inicio para el Nuevo Agente

1. Leer `AGENTS.md` en la raíz y cargar solo los skills indicados en la sección 7.
2. Leer este handoff y `.docs/architecture.md`.
3. Verificar con `git status` y `git log -n 5` que el estado coincide con lo documentado.
4. No releer código ajeno al alcance salvo necesidad demostrada.
5. Al terminar, actualizar este documento (secciones 1, 2, 3, 5, 6, 7 y 8).

