# Linux TV Remote

> *Un Smart TV tiene 1 GB de espacio de almacenamiento total.*

Aplicación cliente-servidor en red local (**LAN**) para convertir una notebook con Linux conectada por HDMI a un Smart TV en un centro multimedia controlado desde cualquier celular en el mismo Wi-Fi.

Probada en escritorio Linux real (**Kubuntu Wayland**) y pensada para distribuciones livianas (**Linux Mint XFCE**, **Lubuntu**, **Kubuntu**).

---

## Funcionalidades

- **Acceso directo a plataformas** (`Netflix`, `YouTube`, `Crunchyroll`, `Spotify`, editable en `backend/config/apps.json`): abre la web en modo `--app --start-fullscreen` usando un perfil dedicado (`~/.tv-profile`) para conservar sesiones iniciadas y soporte **Widevine DRM** sin tocar tu navegador personal.
- **Búsqueda rápida multiplataforma:** barra `[ Buscar… | Plataforma ▾ | 🔍 ]` en la pantalla principal (compatible con tildes, `ñ` y dictado por voz del celular) que abre directamente los resultados en **YouTube, Spotify, Crunchyroll o Netflix** según `search_url` en `apps.json`.
- **Sin reinicios accidentales y cambio rápido calibrado por RAM:** en **X11 con `xdotool`**, calibra automáticamente cuántas ventanas `--app` mantener abiertas en `~/.tv-profile` leyendo `/proc/meminfo` (**Eco** `< 3 GiB` → `1`, **Medio** `3–6 GiB` → `2`, **Rápido** `≥ 6 GiB` → `4`), pausa la reproducción (`playerctl pause`), cambia al instante trayendo la ventana al frente (verificando su PID para no tocar otro Chrome), marca las plataformas en caché como **`Lista`** y cierra la más antigua (LRU) al superar el límite. En Wayland, en modo **Eco** o tras abrir el navegador completo vuelve al cierre clásico (`pkill -f`). Incluye botón **Reiniciar** (`?force=true`) en la app activa.
- **Control multimedia y audio:** `Play/Pausa`, `Anterior`, `Siguiente` (`playerctl` / MPRIS) y volumen (`-5%`, `+5%`, `-10%`, `+10%` con **mantener presionado** para repetir rápido, y `Mute` vía `pactl` / PipeWire / PulseAudio).
- **Menú `☰` de opciones secundarias:** mantiene la pantalla principal compacta (sin scroll) y agrupa **selector de salida de audio** (HDMI / Parlantes / Bluetooth, soporta sinks y perfiles de tarjeta y mueve el audio activo al instante), **Abrir navegador completo** (para iniciar sesión o instalar adblock en `~/.tv-profile` sin usar terminal), **Pantalla** (`Reposo TV` / `Despertar`), **Rendimiento** (`Auto / Eco / Medio / Rápido`, mostrando la RAM detectada), **Ahorro de energía** *(rama `feat/power-saving-toggle`, solo XFCE X11: botones `Activar ahorro` / `Desactivar ahorro` con diálogo de confirmación a pantalla completa y respaldo en `~/.config/tv-remote-power-backup.json`)*, **Fondo del control** (presets oscuros o foto propia de la galería guardada solo en el celular, con ajuste de oscuridad y desenfoque), **Bloquear PIN** (si está activo) y **`Suspender` / `Apagar`** (con modal de confirmación obligatorio).
- **Modo `Reposo TV` / `Despertar` (para notebook cerrada 24/7):** pausa la reproducción, cierra el perfil TV y apaga solo la salida de video HDMI (`xset dpms` en X11 / `kscreen-doctor --dpms` en KDE Wayland) **manteniendo FastAPI encendido** para despertar al instante desde el celular.
- **Pestaña `Mouse y teclado` (`/ws/touchpad`):** panel táctil en vivo (1 dedo mover/tap, 2 dedos scroll/click derecho, barra lateral de scroll, sensibilidad `1× / 1.6× / 2.6×`), teclado remoto (texto simple o `+ Enter`), accesos rápidos (`Atrás`, `Esc`, `Tab`, `Full`) y D-pad 3×3 (`⌫`, flechas, `OK`, `Espacio`, `±10s`).
- **PWA adaptable mobile-first tema oscuro (`bg-slate-950`):** en celular muestra 2 pestañas pensadas para una mano; en **tablet / desktop (`≥ 768 px`)** se expande automáticamente a **2 columnas simultáneas** (*Control* + *Mouse y teclado*). Servida junto con `/api/*` y `/ws/*` desde un único origen en el puerto `8000` (sin bases de datos ni Redux).

---

## Arquitectura

```text
backend/                 # Python 3.11+ / FastAPI / Uvicorn / Pydantic / websockets
  app/main.py            # Entrypoint, /api/health, montaje condicional de frontend/dist/
  app/routers/           # apps.py, media.py, system.py, input.py (/api/* y /ws/touchpad)
  app/services/          # linux_ctrl.py (wrappers subprocess), memory_profile.py (RAM) y power_profile.py (ahorro XFCE)
  config/apps.json       # Allowlist editable de plataformas y navegador
  tests/                 # Suite pytest con subprocess bloqueado/mockeado
frontend/                # React + Vite + Tailwind CSS + lucide-react + vite-plugin-pwa
deploy/                  # tv-remote.service (systemd --user), start-session.sh e install.sh
```

---

## Requisitos del sistema

- **OS:** Linux de escritorio (**Linux Mint XFCE**, **Lubuntu**, **Kubuntu**).
- **Python:** `3.11+` (`python3-venv`, `python3-pip`).
- **Node.js:** `20.19+` o `22+ LTS` *(solo para compilar `frontend/dist/`; también podés copiar un `dist/` precompilado y usar `--skip-build`)*.
- **Paquetes del sistema:** `playerctl`, `pulseaudio-utils`, `avahi-daemon`, `procps`, y:
  - **En X11 (Linux Mint / Lubuntu):** `xdotool` y `x11-xserver-utils` (`xset`).
  - **En Wayland (Kubuntu 26.04+):** `ydotool` (`1.0.4+` con daemon `ydotoold`) y `kscreen-doctor` (incluido en KDE Plasma).
- **Navegador (Widevine DRM):** se recomienda el `.deb` oficial de **Google Chrome** (evitar snaps que restringen `~/.tv-profile` o no incluyen Widevine).

---

## Instalación rápida (Linux Mint / Kubuntu)

### 1. Instalar Google Chrome (recomendado para Netflix, Crunchyroll y Spotify)
```bash
cd /tmp
curl -fLO https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo apt install -y ./google-chrome-stable_current_amd64.deb
rm -f google-chrome-stable_current_amd64.deb
```

### 2. Clonar y ejecutar el instalador (sin `sudo`)
> **Importante:** ejecutá `install.sh` con tu **usuario normal de escritorio**, nunca con `sudo` ni como `root`. El script pedirá `sudo` solo para `apt` y `avahi-daemon`, e instalará el servicio bajo `systemd --user` para heredar pantalla y audio.

```bash
cd ~
git clone https://github.com/EihtSlowFlow/NoSeMeOcurri-NombreA-n-007.git linux-tv-remote
cd ~/linux-tv-remote
./deploy/install.sh
```

Si en Ubuntu/Linux Mint `apt` trae un Node.js menor a `20.19`, instalá Node 22 antes (sin `-E` para compatibilidad con `sudo-rs`):
```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash -
sudo apt-get install -y nodejs
```

**Opciones de `./deploy/install.sh`:**
- `--skip-apt`: omite `apt-get` y `avahi-daemon` (útil para actualizaciones rápidas).
- `--skip-build`: omite `npm ci && npm run build` (útil si copiaste `frontend/dist/` desde otra PC).
- `--configure-ufw`: si `ufw` está activo, habilita TCP `8000` **solo** para `192.168.0.0/16`.
- `--tv-mode`: *(opt-in, solo para notebooks dedicadas al TV con XFCE)* desactiva el apagado automático por inactividad (manteniendo DPMS activo para `Reposo TV`), deshabilita `light-locker` / `xfce4-screensaver` a nivel usuario (sin `sudo`) y guarda respaldo previo en `~/.config/tv-remote-power-backup.json`.
- `--restore-tv-mode`: revierte los ajustes de energía/bloqueo guardados por `--tv-mode` (o aplica valores estándar de XFCE si no existe respaldo) y sale.
- `--check`: ejecuta un diagnóstico de solo lectura (servicio, `DISPLAY`/`XAUTHORITY` reales del proceso, autostart, calibración RAM, bloqueador de pantalla activo, binarios, red y `/api/health`).

El script es **idempotente**: volver a correrlo **no pisa** `backend/config/apps.json`. Además instala un hook XDG en `~/.config/autostart/tv-remote.desktop` (`deploy/start-session.sh`) para sincronizar `DISPLAY`, `WAYLAND_DISPLAY`, `XAUTHORITY` y audio al entrar al escritorio (clave en **Linux Mint XFCE / LightDM**) y mostrar una notificación nativa temporal (`notify-send`, no bloqueante) confirmando que el servidor inició junto con las URLs (`http://<host>.local:8000` e IP LAN). Podés pasar `--no-notify` si ejecutás `start-session.sh` sin notificación.

### 3. Actualizar más adelante
```bash
cd ~/linux-tv-remote
git pull origin main
./deploy/install.sh --skip-apt
```

---

## Uso desde el celular

Conectá el celular al **mismo Wi-Fi** y abrí (escribiendo **`http://` explícito, sin la `s`**):

- `http://<hostname>.local:8000` *(resuelto por `avahi-daemon` / mDNS)*
- o `http://<ip-de-la-notebook>:8000` *(verificá con `hostname -I` si tu celular no resuelve `.local`)*

> **Nota sobre `http://` en red local:** algunos navegadores móviles intentan forzar `https://` automáticamente (en logs de `uvicorn` aparece `Invalid HTTP request received`). Escribí `http://` explícitamente o desactivá *"Usar siempre conexiones seguras"* para la IP local. Por la política de contextos seguros de Android Chrome, sobre `http://` el menú *Agregar a la pantalla principal* crea un acceso directo web; el control funciona completo igual.

---

## Personalizar plataformas (`backend/config/apps.json`)

Editá `backend/config/apps.json` (se lee en cada solicitud, **no hace falta reiniciar** el servicio; en el celular tocá el indicador `En línea` para recargar):

```json
{
  "browser_bin": "google-chrome",
  "profile_dir": "~/.tv-profile",
  "performance_preset": "auto",
  "apps": [
    { "id": "netflix", "name": "Netflix", "url": "https://www.netflix.com", "color": "#E50914" },
    { "id": "youtube", "name": "YouTube", "url": "https://www.youtube.com", "color": "#FF0000" },
    { "id": "crunchyroll", "name": "Crunchyroll", "url": "https://www.crunchyroll.com", "color": "#F47521" },
    { "id": "spotify", "name": "Spotify", "url": "https://open.spotify.com", "color": "#1DB954" }
  ]
}
```

- Solo se permiten URLs `http://` o `https://`, colores hex `#RRGGBB` y plantillas `search_url` opcionales con exactamente un `{query}` fuera del hostname (si una app omite `search_url`, simplemente no aparece en el selector de búsqueda).
- `browser_bin` puede cambiarse a `brave-browser` o `chromium` si usás otro navegador.
- `performance_preset` acepta `"auto"` (predeterminado), `"eco"` (`1`), `"balanced"` (`2`) o `"performance"` (`4`) y también puede cambiarse desde **`☰ → Rendimiento`**. Opcionalmente podés fijar `"max_open_apps"` (`1`–`8`) en `apps.json` (elegir un preset desde la UI reemplaza ese override manual).
- Como `~/.tv-profile` es un perfil real de Chrome, podés abrir **`☰ → Abrir navegador completo`** desde el celular para iniciar sesión o instalar un bloqueador de anuncios (p. ej. *uBlock Origin Lite* en modo Óptimo/Completo) sin usar la terminal; todo queda persistido. *(Al volver a tocar Netflix/YouTube regresa a pantalla completa sin barras).*

---

## Dejar la notebook cerrada 24/7 atrás del TV

Si la notebook está dedicada al televisor y guardada:

### 1. Evitar que suspenda al cerrar la tapa
Creá un drop-in limpio en `/etc/systemd/logind.conf.d/tv-remote-lid.conf`:
```bash
sudo mkdir -p /etc/systemd/logind.conf.d
sudo tee /etc/systemd/logind.conf.d/tv-remote-lid.conf >/dev/null <<'EOF'
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
EOF
sudo systemctl restart systemd-logind
```
*(Advertencia: reiniciar `systemd-logind` puede cerrar la sesión gráfica actual; guardá tu trabajo o reiniciá la notebook).*

> **Extra obligatorio en Linux Mint XFCE:** `xfce4-power-manager` suele interceptar el cierre de tapa antes que `logind`. Abrí **Menú → Administrador de energía → General → Al cerrar la tapa del portátil (enchufado)** y elegí **Apagar pantalla** o **No hacer nada**.

### 2. Auto-login, Wi-Fi automático y sin bloqueo de pantalla
Al ser un equipo exclusivo de living, activar el inicio de sesión automático permite que ante un reinicio o corte de luz vuelva directo al escritorio y `tv-remote.service` arranque solo:
- **Linux Mint XFCE:** *Menú → Ventana de inicio de sesión → Usuarios → Inicio de sesión automático*, y ejecutá `./deploy/install.sh --skip-apt --skip-build --tv-mode` para desactivar los timers de apagado y el bloqueo de pantalla (`light-locker` / `xfce4-screensaver`) que de otro modo pediría contraseña segundos después de usar `Reposo TV` *(reversible con `--restore-tv-mode`)*. Verificá también en *Sesión e inicio → Autoarranque de aplicaciones* que **Linux TV Remote Session Sync** esté tildado.
- **Wi-Fi automático tras auto-login (importante):** en *Conexiones de red* (icono de Wi-Fi) → editá tu red → pestaña **General** → activá **"Todos los usuarios pueden conectarse a esta red"**. Si no, NetworkManager espera que desbloquees el depósito de claves y no se conecta al reiniciar.
- **Si Chrome pide contraseña del depósito de claves tras auto-login (XFCE):** abrí *Contraseñas y claves* (`seahorse`) → clic derecho en *Inicio de sesión* → *Cambiar contraseña* y dejala vacía *(solo recomendable en una notebook dedicada exclusivamente al TV)*.
- **Kubuntu (KDE Plasma):** *Preferencias del Sistema → Pantalla de inicio de sesión (SDDM) → Comportamiento → Iniciar sesión automáticamente*, y desactivar bloqueo en *Bloqueo de pantalla*.

### 3. Día a día: usar `Reposo TV` / `Despertar`
En vez de `Suspender` o `Apagar` cada noche, usá **`Reposo TV`** (apaga el HDMI y cierra Chrome dejando la notebook en bajo consumo y el servidor **online**) y **`Despertar`** (o tocá cualquier plataforma) para encender al instante.

### 4. *(Opcional)* Wake-on-LAN si la suspendés o apagás
Cuando el equipo está suspendido o apagado, FastAPI no corre y la web no puede despertarlo. Si conectás la notebook por **cable Ethernet**:
1. Activá **Wake-on-LAN** en BIOS/UEFI.
2. Habilitalo en la interfaz (ej. `sudo ethtool -s <interfaz> wol g`).
3. Despertala con cualquier app de Wake-on-LAN en el celular (enviando el *magic packet* a su MAC).

---

## Notas para Wayland (Kubuntu)

En **Linux Mint XFCE (X11)**, `xdotool` funciona directo sin ningún daemon extra.  
En **Kubuntu (Wayland)**, `ydotool 1.0+` requiere el daemon **`ydotoold`** activo y acceso al socket:

- **Prueba rápida:**
  ```bash
  sudo ydotoold --socket-path=/tmp/.ydotool_socket --socket-own="$(id -u):$(id -g)"
  ```
- **Para que el servicio `tv-remote.service` encuentre el socket:** creá `~/.config/tv-remote.env` (cargado automáticamente por la unidad):
  ```bash
  echo 'YDOTOOL_SOCKET=/tmp/.ydotool_socket' > ~/.config/tv-remote.env
  systemctl --user restart tv-remote.service
  ```
- **Permiso permanente sin `sudo` para `ydotoold` (opcional):** regla `udev` dando acceso al grupo `input` sobre `/dev/uinput` (`KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"`), agregar tu usuario al grupo `input` y reloguear.
- **Teclado en Wayland:** `ydotool type` inyecta keycodes crudos con layout US (para búsquedas en Wayland conviene escribir sin tildes ni `ñ`; en X11 `xdotool` respeta tu teclado).

---

## Seguridad en red local (LAN)

- **Seguridad en red local (LAN):**
  - **PIN opcional (`TV_REMOTE_PIN`):** nunca se guarda en el código ni en `apps.json`. Si no se define, la app no pide PIN.
    ```bash
    # Activar con systemd --user (permisos 600 para que solo tu usuario pueda leerlo)
    printf 'TV_REMOTE_PIN=2580\n' >> ~/.config/tv-remote.env
    chmod 600 ~/.config/tv-remote.env
    systemctl --user restart tv-remote.service
    ```
    *(Al abrir desde el celular aparecerá la pantalla de PIN —soporta teclado numérico `123` o alfanumérico `ABC`—, se guarda en el navegador y aparece un ícono de candado arriba para bloquear cuando quieras. Para desactivarlo, borrá la línea `TV_REMOTE_PIN=...` de `~/.config/tv-remote.env` y reiniciá el servicio).*
    - En ejecución manual: `TV_REMOTE_PIN=2580 .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000`.
    - Comparación en tiempo constante (`secrets.compare_digest`), bloqueo temporal tras `5` intentos fallidos cada `60 s` por IP (`429`) y handshake `{"type": "auth", "pin": "..."}` en `WS /ws/touchpad` (el PIN nunca viaja en la URL ni queda en logs).
  - Usar únicamente en redes Wi-Fi privadas de confianza. Si `ufw` está activo:
    ```bash
    sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp
    ```
  - Todas las llamadas al SO usan `subprocess.run`/`Popen` con **`shell=False`** explícito y timeouts de `5 s`.
  - Validación Pydantic estricta (`extra="forbid"`), allowlists cerradas para `apps.json`, deltas de volumen (`±5%`, `±10%`) y teclas de navegación.
  - `WS /ws/touchpad` valida el header `Origin` (cierra con `1008` ante orígenes externos) y limita frames a `1024 B`.
  - El servicio corre **siempre sin privilegios `root`** (`systemd --user`) y no expone `stderr` ni rutas internas al cliente.

---

## Desarrollo local y tests

- **Backend (puerto `8000`):**
  ```bash
  cd backend
  python3 -m venv .venv
  .venv/bin/pip install -r requirements-dev.txt
  .venv/bin/uvicorn app.main:app --reload --port 8000
  ```
- **Frontend en desarrollo (puerto `5173`, proxifica `/api` y `/ws` a `:8000`):**
  ```bash
  cd frontend
  npm ci
  npm run dev
  ```
- **Tests automatizados (`subprocess` bloqueado y mockeado):**
  ```bash
  cd backend
  .venv/bin/pytest -v
  ```

---

## Comandos útiles y troubleshooting

```bash
# Diagnóstico rápido completo (solo lectura, ideal tras reiniciar)
./deploy/install.sh --check

# Estado y reinicio del servicio de usuario
systemctl --user status tv-remote.service
systemctl --user restart tv-remote.service

# Re-sincronizar variables de pantalla/audio manualmente desde el escritorio
./deploy/start-session.sh

# Logs en vivo
journalctl --user -u tv-remote.service -f
```

- **Fallan botones al reiniciar en Linux Mint XFCE (`Failed creating new xdo instance`, `DISPLAY` o `XAUTHORITY` incorrectos):** volvé a correr `./deploy/install.sh --skip-apt --skip-build` para instalar `~/.config/autostart/tv-remote.desktop` y verificá con `./deploy/install.sh --check` que `proc DISPLAY` coincida con `Shell env` (ej. `:0.0`). **Evitá escribir `DISPLAY=` a mano en `~/.config/tv-remote.env`**, porque `EnvironmentFile=` sobrescribe el valor dinámico que importa `start-session.sh` (si lo habías puesto, quitá esa línea con `sed -i '/^DISPLAY=/d' ~/.config/tv-remote.env && ./deploy/start-session.sh`).
- **`Invalid HTTP request received` en logs:** el celular abrió `https://` en vez de `http://`.
- **La página vieja sigue cargando tras actualizar:** recargá dos veces en el celular para que el Service Worker (`autoUpdate`) active el nuevo bundle.
- **No aparece `playerctl` o no responde Play/Pausa:** verificá que esté instalado (`sudo apt install -y playerctl`) y que haya un video/audio reproduciéndose.

---

## Desinstalar / quitar el servicio

Si solo usaste una notebook para pruebas y querés quitar **Linux TV Remote** limpiamente:

```bash
# 1. Detener y deshabilitar el servicio de usuario y el hook de autoarranque
systemctl --user disable --now tv-remote.service
rm -f ~/.config/systemd/user/tv-remote.service ~/.config/autostart/tv-remote.desktop
systemctl --user daemon-reload
systemctl --user reset-failed 2>/dev/null || true

# 2. (Opcional) Borrar variables de entorno locales y perfil dedicado de Chrome
rm -f ~/.config/tv-remote.env
rm -rf ~/.tv-profile

# 3. (Opcional) Borrar el repositorio clonado (incluye backend/.venv y node_modules)
rm -rf ~/linux-tv-remote
```

Si además configuraste alguno de estos extras en esa notebook:
- **Regla de firewall UFW:** `sudo ufw delete allow from 192.168.0.0/16 to any port 8000 proto tcp`
- **Drop-in de tapa cerrada:** `sudo rm -f /etc/systemd/logind.conf.d/tv-remote-lid.conf` (y reiniciar el equipo).
- **Paquetes de prueba (opcional):** `sudo apt remove --purge -y playerctl ydotool xdotool && sudo apt autoremove -y` *(dejá `avahi-daemon` y `pulseaudio-utils`, ya que los usa el sistema de escritorio)*.

---

## Licencia

Ver [LICENSE](LICENSE).
