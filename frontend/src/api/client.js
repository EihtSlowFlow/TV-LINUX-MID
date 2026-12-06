const DEFAULT_TIMEOUT_MS = 5000;
const HEALTH_TIMEOUT_MS = 3000;
const UNREACHABLE_STATUSES = new Set([502, 503, 504]);

export class ApiError extends Error {
  constructor(message, { status = null, detail = null, isNetworkError = false } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.isNetworkError = isNetworkError;
  }
}

async function request(endpoint, { method = 'GET', body = null, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const controller = new AbortController();
  const timerId = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`/api${endpoint}`, {
      method,
      headers: body !== null ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== null ? JSON.stringify(body) : undefined,
      cache: 'no-store',
      signal: controller.signal,
    });

    const contentType = response.headers.get('content-type') || '';
    const isJson = contentType.includes('application/json');
    let payload = null;

    if (isJson) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    }

    if (!response.ok) {
      const detail = typeof payload?.detail === 'string' ? payload.detail : null;
      // Treat proxy gateway errors or non-JSON 500s as unreachable backend (e.g. FastAPI down behind Vite proxy)
      const isProxyOffline =
        UNREACHABLE_STATUSES.has(response.status) ||
        (response.status === 500 && detail === null);

      throw new ApiError(detail || `Request failed (${response.status})`, {
        status: response.status,
        detail,
        isNetworkError: isProxyOffline,
      });
    }

    if (payload === null) {
      throw new ApiError('Unexpected non-JSON API response', {
        status: response.status,
        isNetworkError: true,
      });
    }

    return payload;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const message = error?.name === 'AbortError' ? 'Request timed out' : 'Host unreachable';
    throw new ApiError(message, { isNetworkError: true });
  } finally {
    window.clearTimeout(timerId);
  }
}

export function postAction(endpoint, body = null) {
  return request(endpoint, { method: 'POST', body });
}

export function checkHealth() {
  return request('/health', { timeoutMs: HEALTH_TIMEOUT_MS });
}

export async function fetchApps() {
  const data = await request('/apps');
  return {
    apps: Array.isArray(data.apps) ? data.apps : [],
    activeAppId: typeof data.active_app_id === 'string' ? data.active_app_id : null,
    screenAsleep: Boolean(data.screen_asleep),
  };
}

export function launchApp(appId, { force = false } = {}) {
  const query = force ? '?force=true' : '';
  return postAction(`/apps/${encodeURIComponent(appId)}${query}`);
}

export function mediaPlayPause() {
  return postAction('/media/play-pause');
}

export function mediaNext() {
  return postAction('/media/next');
}

export function mediaPrev() {
  return postAction('/media/prev');
}

export function adjustVolume(delta) {
  return postAction('/media/volume', { delta });
}

export function toggleMute() {
  return postAction('/media/mute');
}

export function standbyDisplay() {
  return postAction('/system/standby');
}

export function wakeDisplay() {
  return postAction('/system/wake');
}

export function suspendSystem() {
  return postAction('/system/suspend');
}

export function poweroffSystem() {
  return postAction('/system/poweroff');
}

export function fetchInputStatus() {
  return request('/input/status', { timeoutMs: HEALTH_TIMEOUT_MS });
}

export function sendMouseClick(button = 'left') {
  return postAction('/input/click', { button });
}

export function sendMouseScroll(dy) {
  return postAction('/input/scroll', { dy });
}

export function sendInputKey(key) {
  return postAction('/input/key', { key });
}

export function sendInputText(text, { submit = false } = {}) {
  return postAction('/input/type', { text, submit });
}

export function getTouchpadWsUrl() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/ws/touchpad`;
}

