import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  ChevronDown,
  ChevronUp,
  CornerDownLeft,
  Delete,
  Maximize2,
  MousePointerClick,
  RotateCcw,
  RotateCw,
  Send,
  Space,
  Undo2,
} from 'lucide-react';
import {
  WS_CLOSE_RATE_LIMITED,
  WS_CLOSE_UNAUTHORIZED,
  clearStoredPin,
  fetchInputStatus,
  getStoredPin,
  getTouchpadWsUrl,
  sendInputKey,
  sendInputText,
  sendMouseClick,
  sendMouseScroll,
} from '../api/client.js';

const MOVE_FLUSH_INTERVAL_MS = 35;
const MAX_POINTER_DELTA = 300;
const TAP_MAX_DISTANCE_PX = 9;
const TAP_MAX_DURATION_MS = 260;
const SCROLL_STEP_PX = 28;
const WS_ERROR_THROTTLE_MS = 3000;
const WS_RECONNECT_BASE_MS = 1500;
const WS_RECONNECT_MAX_MS = 6000;
const HAPTIC_TAP_MS = 18;

const SENSITIVITY_OPTIONS = [
  { id: 'slow', label: '1×', factor: 1.0 },
  { id: 'normal', label: '1.6×', factor: 1.6 },
  { id: 'fast', label: '2.6×', factor: 2.6 },
];

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function vibrateLight() {
  if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
    navigator.vibrate(HAPTIC_TAP_MS);
  }
}

export function TouchpadPanel({
  isOffline,
  pinRequired = false,
  isLocked = false,
  authRevision = 0,
  onAuthRequired,
  onNotify,
}) {
  const [wsStatus, setWsStatus] = useState('connecting');
  const [inputStatus, setInputStatus] = useState(null);
  const [sensitivityId, setSensitivityId] = useState('normal');
  const [textDraft, setTextDraft] = useState('');
  const [isSendingText, setIsSendingText] = useState(false);

  const wsRef = useRef(null);
  const wsAuthedRef = useRef(false);
  const reconnectTimerRef = useRef(null);
  const reconnectDelayRef = useRef(WS_RECONNECT_BASE_MS);
  const lastErrorToastRef = useRef(0);
  const flushTimerRef = useRef(null);
  const pendingDxRef = useRef(0);
  const pendingDyRef = useRef(0);
  const pendingScrollPxRef = useRef(0);
  const sessionRef = useRef('unknown');
  const sensitivityRef = useRef(1.6);

  // Active pointer map for 1-finger move/tap and 2-finger scroll/right-click
  const pointersRef = useRef(new Map());
  const gestureRef = useRef({
    startTime: 0,
    maxPointers: 0,
    moved: false,
    startX: 0,
    startY: 0,
    lastMidY: 0,
  });

  useEffect(() => {
    const matched = SENSITIVITY_OPTIONS.find((item) => item.id === sensitivityId);
    sensitivityRef.current = matched ? matched.factor : 1.6;
  }, [sensitivityId]);

  const notifyErrorThrottled = useCallback(
    (detail) => {
      const now = Date.now();
      if (now - lastErrorToastRef.current < WS_ERROR_THROTTLE_MS) return;
      lastErrorToastRef.current = now;

      if (detail === 'Too many PIN attempts') {
        onNotify('Demasiados intentos de PIN. Esperá un minuto.', 'error');
        return;
      }
      if (detail === 'System command unavailable') {
        const tool = sessionRef.current === 'wayland' ? 'ydotool' : 'xdotool';
        onNotify(`Falta instalar ${tool} en la notebook`, 'error');
        return;
      }
      if (detail === 'System command failed' && sessionRef.current === 'wayland') {
        onNotify('Falló ydotool (verificá que ydotoold esté activo)', 'error');
        return;
      }
      onNotify('No se pudo enviar la entrada a la notebook', 'error');
    },
    [onNotify],
  );

  const handleHttpError = useCallback(
    (error) => {
      if (error?.status === 401) {
        if (error.detail === 'Invalid PIN') {
          clearStoredPin();
        }
        onAuthRequired?.(error.detail === 'Invalid PIN' ? 'PIN incorrecto.' : null);
        return;
      }
      if (error?.status === 429) {
        notifyErrorThrottled('Too many PIN attempts');
        return;
      }
      notifyErrorThrottled(error?.detail);
    },
    [notifyErrorThrottled, onAuthRequired],
  );

  useEffect(() => {
    if (isOffline || isLocked) return undefined;
    let cancelled = false;

    fetchInputStatus()
      .then((status) => {
        if (cancelled) return;
        setInputStatus(status);
        sessionRef.current = status.session || 'unknown';
      })
      .catch((error) => {
        if (!cancelled && error?.status === 401) {
          if (error.detail === 'Invalid PIN') clearStoredPin();
          onAuthRequired?.(error.detail === 'Invalid PIN' ? 'PIN incorrecto.' : null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [authRevision, isLocked, isOffline, onAuthRequired]);

  useEffect(() => {
    if (isOffline || isLocked) {
      setWsStatus(isOffline ? 'offline' : 'connecting');
      wsAuthedRef.current = false;
      wsRef.current?.close();
      wsRef.current = null;
      return undefined;
    }

    let disposed = false;

    function clearReconnect() {
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
    }

    function connect() {
      if (disposed || document.visibilityState === 'hidden') return;
      clearReconnect();
      wsAuthedRef.current = false;
      setWsStatus('connecting');

      const socket = new WebSocket(getTouchpadWsUrl());
      wsRef.current = socket;

      socket.addEventListener('open', () => {
        if (disposed) {
          socket.close();
          return;
        }
        const storedPin = getStoredPin();
        if (pinRequired && !storedPin) {
          socket.close();
          onAuthRequired?.(null);
          return;
        }
        if (storedPin) {
          socket.send(JSON.stringify({ type: 'auth', pin: storedPin }));
        }
        if (!pinRequired) {
          wsAuthedRef.current = true;
          reconnectDelayRef.current = WS_RECONNECT_BASE_MS;
          setWsStatus('open');
        }
      });

      socket.addEventListener('message', (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload?.status === 'ok' && payload?.type === 'auth') {
            wsAuthedRef.current = true;
            reconnectDelayRef.current = WS_RECONNECT_BASE_MS;
            setWsStatus('open');
            return;
          }
          if (payload?.status === 'error') {
            if (payload.detail === 'Invalid PIN' || payload.detail === 'PIN required') {
              return;
            }
            notifyErrorThrottled(payload.detail);
          }
        } catch {
          // Ignore malformed server message
        }
      });

      socket.addEventListener('close', (event) => {
        if (wsRef.current === socket) {
          wsRef.current = null;
        }
        wsAuthedRef.current = false;
        if (disposed) return;

        if (event.code === WS_CLOSE_UNAUTHORIZED) {
          const hadPin = Boolean(getStoredPin());
          if (hadPin) clearStoredPin();
          setWsStatus('connecting');
          onAuthRequired?.(hadPin ? 'PIN incorrecto.' : null);
          return;
        }
        if (event.code === WS_CLOSE_RATE_LIMITED) {
          setWsStatus('connecting');
          notifyErrorThrottled('Too many PIN attempts');
          return;
        }

        setWsStatus('reconnecting');
        if (document.visibilityState === 'visible') {
          const delay = reconnectDelayRef.current;
          reconnectDelayRef.current = Math.min(delay * 2, WS_RECONNECT_MAX_MS);
          reconnectTimerRef.current = window.setTimeout(connect, delay);
        }
      });

      socket.addEventListener('error', () => {
        socket.close();
      });
    }

    function handleVisibility() {
      if (document.visibilityState === 'visible') {
        if (!wsRef.current || wsRef.current.readyState === WebSocket.CLOSED) {
          reconnectDelayRef.current = WS_RECONNECT_BASE_MS;
          connect();
        }
      } else {
        clearReconnect();
        wsAuthedRef.current = false;
        wsRef.current?.close();
        wsRef.current = null;
      }
    }

    connect();
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      disposed = true;
      clearReconnect();
      if (flushTimerRef.current !== null) {
        window.clearTimeout(flushTimerRef.current);
        flushTimerRef.current = null;
      }
      document.removeEventListener('visibilitychange', handleVisibility);
      wsAuthedRef.current = false;
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [authRevision, isLocked, isOffline, notifyErrorThrottled, onAuthRequired, pinRequired]);

  const sendWsPayload = useCallback((payload) => {
    const socket = wsRef.current;
    if (socket && socket.readyState === WebSocket.OPEN && wsAuthedRef.current) {
      socket.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }, []);

  const flushPendingMoves = useCallback(() => {
    flushTimerRef.current = null;
    const dx = Math.trunc(pendingDxRef.current);
    const dy = Math.trunc(pendingDyRef.current);
    if (dx === 0 && dy === 0) return;

    // Keep fractional remainder so slow precision movement feels smooth
    pendingDxRef.current -= dx;
    pendingDyRef.current -= dy;

    sendWsPayload({
      type: 'move',
      dx: clamp(dx, -MAX_POINTER_DELTA, MAX_POINTER_DELTA),
      dy: clamp(dy, -MAX_POINTER_DELTA, MAX_POINTER_DELTA),
    });
  }, [sendWsPayload]);

  const queuePointerMove = useCallback(
    (rawDx, rawDy) => {
      pendingDxRef.current += rawDx * sensitivityRef.current;
      pendingDyRef.current += rawDy * sensitivityRef.current;
      if (flushTimerRef.current === null) {
        flushTimerRef.current = window.setTimeout(flushPendingMoves, MOVE_FLUSH_INTERVAL_MS);
      }
    },
    [flushPendingMoves],
  );

  const triggerClick = useCallback(
    async (button) => {
      if (isOffline) return;
      vibrateLight();
      if (sendWsPayload({ type: 'click', button })) return;
      try {
        await sendMouseClick(button);
      } catch (error) {
        handleHttpError(error);
      }
    },
    [handleHttpError, isOffline, sendWsPayload],
  );

  const triggerScroll = useCallback(
    async (dy) => {
      if (isOffline || dy === 0) return;
      if (sendWsPayload({ type: 'scroll', dy })) return;
      try {
        await sendMouseScroll(dy);
      } catch (error) {
        handleHttpError(error);
      }
    },
    [handleHttpError, isOffline, sendWsPayload],
  );

  const triggerKey = useCallback(
    async (key, feedbackLabel = null) => {
      if (isOffline) return;
      vibrateLight();
      if (sendWsPayload({ type: 'key', key })) {
        if (feedbackLabel) onNotify(feedbackLabel, 'success');
        return;
      }
      try {
        await sendInputKey(key);
        if (feedbackLabel) onNotify(feedbackLabel, 'success');
      } catch (error) {
        handleHttpError(error);
      }
    },
    [handleHttpError, isOffline, onNotify, sendWsPayload],
  );

  const handleSendText = useCallback(
    async (submit) => {
      const text = textDraft.replace(/[\r\n]+/g, ' ');
      if (!text || isOffline || isSendingText) return;
      setIsSendingText(true);
      try {
        await sendInputText(text, { submit });
        vibrateLight();
        setTextDraft('');
        onNotify(submit ? 'Texto enviado + Enter' : 'Texto enviado', 'success');
      } catch (error) {
        handleHttpError(error);
      } finally {
        setIsSendingText(false);
      }
    },
    [handleHttpError, isOffline, isSendingText, onNotify, textDraft],
  );

  function getTwoFingerMidY(map) {
    const values = Array.from(map.values());
    return (values[0].y + values[1].y) / 2;
  }

  function handlePointerDown(event) {
    if (isOffline) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);

    const pointers = pointersRef.current;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });

    const gesture = gestureRef.current;
    if (pointers.size === 1) {
      gesture.startTime = performance.now();
      gesture.maxPointers = 1;
      gesture.moved = false;
      gesture.startX = event.clientX;
      gesture.startY = event.clientY;
      pendingScrollPxRef.current = 0;
    } else if (pointers.size === 2) {
      gesture.maxPointers = 2;
      gesture.lastMidY = getTwoFingerMidY(pointers);
      pendingScrollPxRef.current = 0;
    } else {
      gesture.maxPointers = Math.max(gesture.maxPointers, pointers.size);
    }
  }

  function handlePointerMove(event) {
    const pointers = pointersRef.current;
    const prev = pointers.get(event.pointerId);
    if (!prev) return;

    const dx = event.clientX - prev.x;
    const dy = event.clientY - prev.y;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });

    const gesture = gestureRef.current;
    if (pointers.size === 1 && gesture.maxPointers === 1) {
      const totalDist = Math.hypot(
        event.clientX - gesture.startX,
        event.clientY - gesture.startY,
      );
      if (totalDist >= TAP_MAX_DISTANCE_PX) {
        gesture.moved = true;
      }
      if (gesture.moved) {
        queuePointerMove(dx, dy);
      }
      return;
    }

    if (pointers.size === 2) {
      const midY = getTwoFingerMidY(pointers);
      const deltaMidY = midY - gesture.lastMidY;
      gesture.lastMidY = midY;
      if (Math.abs(deltaMidY) >= 2) {
        gesture.moved = true;
      }
      // Natural mobile scrolling: swiping fingers up scrolls the TV page down (+dy)
      pendingScrollPxRef.current -= deltaMidY;
      const ticks = Math.trunc(pendingScrollPxRef.current / SCROLL_STEP_PX);
      if (ticks !== 0) {
        pendingScrollPxRef.current -= ticks * SCROLL_STEP_PX;
        triggerScroll(clamp(ticks, -5, 5));
      }
    }
  }

  function handlePointerEnd(event) {
    const pointers = pointersRef.current;
    if (!pointers.has(event.pointerId)) return;
    pointers.delete(event.pointerId);

    if (pointers.size === 0) {
      if (flushTimerRef.current !== null) {
        window.clearTimeout(flushTimerRef.current);
        flushPendingMoves();
      }
      pendingDxRef.current = 0;
      pendingDyRef.current = 0;

      const gesture = gestureRef.current;
      const elapsed = performance.now() - gesture.startTime;
      if (!gesture.moved && elapsed <= TAP_MAX_DURATION_MS) {
        if (gesture.maxPointers === 1) {
          triggerClick('left');
        } else if (gesture.maxPointers === 2) {
          triggerClick('right');
        }
      }
    }
  }

  const wsBadge =
    wsStatus === 'open'
      ? { dot: 'bg-emerald-400', label: 'Táctil activo' }
      : wsStatus === 'offline'
        ? { dot: 'bg-rose-400', label: 'Sin conexión' }
        : { dot: 'bg-amber-400 animate-pulse', label: 'Conectando…' };

  const disabled = isOffline;

  return (
    <div className="flex flex-1 flex-col gap-3">
      {inputStatus && !inputStatus.available && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-2xl border border-amber-500/35 bg-amber-950/35 px-3.5 py-2.5 text-xs text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <p className="leading-snug">
            {inputStatus.backend === 'ydotool'
              ? 'Instalá ydotool (y ejecutá ydotoold) en la notebook para controlar mouse y teclado en Wayland.'
              : inputStatus.backend === 'xdotool'
                ? 'Instalá xdotool en la notebook para controlar mouse y teclado en X11.'
                : 'No se detectó sesión gráfica (DISPLAY / WAYLAND_DISPLAY) en el servidor.'}
          </p>
        </div>
      )}

      <section aria-label="Panel táctil" className="flex flex-1 flex-col gap-2">
        <div className="flex items-end justify-between px-1">
          <div className="flex items-center gap-2 pb-1 text-xs text-slate-400">
            <span className={`h-2 w-2 rounded-full ${wsBadge.dot}`} aria-hidden="true" />
            <span>{wsBadge.label}</span>
            {inputStatus?.session && inputStatus.session !== 'unknown' && (
              <span className="rounded bg-slate-900 px-1.5 py-0.5 text-[10px] font-medium text-slate-400 uppercase">
                {inputStatus.session}
              </span>
            )}
          </div>

          <div className="flex flex-col items-end gap-0.5">
            <span
              id="touchpad-sensitivity-label"
              className="px-0.5 text-[10px] font-medium text-slate-400"
            >
              Sensibilidad del táctil
            </span>
            <div
              role="group"
              aria-labelledby="touchpad-sensitivity-label"
              className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5"
            >
              {SENSITIVITY_OPTIONS.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  aria-pressed={sensitivityId === option.id}
                  onClick={() => setSensitivityId(option.id)}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-semibold transition ${
                    sensitivityId === option.id
                      ? 'bg-slate-700 text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="flex min-h-44 flex-1 gap-2">
          <div
            role="application"
            aria-label="Superficie táctil para mover el cursor y tocar para hacer click"
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerEnd}
            onPointerCancel={handlePointerEnd}
            onContextMenu={(event) => event.preventDefault()}
            className={`relative flex flex-1 touch-none flex-col items-center justify-center rounded-3xl border border-slate-700/80 bg-slate-900/90 shadow-inner select-none ${
              disabled ? 'opacity-45' : 'active:border-sky-500/50'
            }`}
          >
            <MousePointerClick className="h-7 w-7 text-slate-700" aria-hidden="true" />
            <p className="mt-2 px-4 text-center text-xs text-slate-500">
              Deslizá para mover · Tocá para click
            </p>
            <p className="mt-0.5 text-[11px] text-slate-600">2 dedos: scroll o click derecho</p>
          </div>

          <div className="flex w-11 flex-col gap-2">
            <button
              type="button"
              disabled={disabled}
              aria-label="Desplazar hacia arriba"
              onClick={() => {
                vibrateLight();
                triggerScroll(-3);
              }}
              className="flex flex-1 touch-manipulation items-center justify-center rounded-2xl border border-slate-800 bg-slate-900 text-slate-300 transition select-none active:scale-95 active:bg-slate-800 disabled:opacity-40"
            >
              <ChevronUp className="h-5 w-5" aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Desplazar hacia abajo"
              onClick={() => {
                vibrateLight();
                triggerScroll(3);
              }}
              className="flex flex-1 touch-manipulation items-center justify-center rounded-2xl border border-slate-800 bg-slate-900 text-slate-300 transition select-none active:scale-95 active:bg-slate-800 disabled:opacity-40"
            >
              <ChevronDown className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <button
            type="button"
            disabled={disabled}
            aria-label="Click izquierdo"
            onClick={() => triggerClick('left')}
            className="flex min-h-12 touch-manipulation items-center justify-center rounded-2xl border border-slate-700/70 bg-slate-800/90 text-xs font-semibold text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
          >
            Click
          </button>
          <button
            type="button"
            disabled={disabled}
            aria-label="Doble click"
            onClick={() => triggerClick('double')}
            className="flex min-h-12 touch-manipulation items-center justify-center rounded-2xl border border-slate-700/70 bg-slate-800/90 text-xs font-semibold text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
          >
            Doble
          </button>
          <button
            type="button"
            disabled={disabled}
            aria-label="Click derecho"
            onClick={() => triggerClick('right')}
            className="flex min-h-12 touch-manipulation items-center justify-center rounded-2xl border border-slate-700/70 bg-slate-800/90 text-xs font-semibold text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
          >
            Der.
          </button>
        </div>
      </section>

      <section aria-label="Teclado remoto">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            handleSendText(true);
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={textDraft}
            maxLength={200}
            disabled={disabled || isSendingText}
            onChange={(event) => setTextDraft(event.target.value)}
            placeholder="Escribir o buscar en la TV…"
            aria-label="Texto para escribir en la TV"
            className="min-h-12 min-w-0 flex-1 rounded-2xl border border-slate-700/80 bg-slate-900 px-3.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-sky-400/70 focus:outline-none disabled:opacity-40"
          />
          <button
            type="button"
            disabled={disabled || isSendingText || textDraft.length === 0}
            aria-label="Enviar texto sin presionar Enter"
            title="Escribir texto"
            onClick={() => handleSendText(false)}
            className="flex min-h-12 w-12 shrink-0 touch-manipulation items-center justify-center rounded-2xl border border-slate-700/80 bg-slate-800 text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="submit"
            disabled={disabled || isSendingText || textDraft.length === 0}
            aria-label="Enviar texto y presionar Enter"
            title="Escribir y buscar"
            className="flex min-h-12 w-12 shrink-0 touch-manipulation items-center justify-center rounded-2xl border border-sky-400/40 bg-sky-500/20 text-sky-200 transition select-none active:scale-95 disabled:opacity-40"
          >
            <CornerDownLeft className="h-4 w-4" aria-hidden="true" />
          </button>
        </form>
      </section>

      <section aria-label="Teclas rápidas y navegación" className="space-y-2">
        <div className="grid grid-cols-4 gap-2">
          <button
            type="button"
            disabled={disabled}
            aria-label="Atrás en el navegador"
            onClick={() => triggerKey('back')}
            className="flex min-h-11 touch-manipulation items-center justify-center gap-1 rounded-xl border border-slate-800 bg-slate-900 text-xs font-medium text-slate-200 transition select-none active:scale-95 disabled:opacity-40"
          >
            <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
            Atrás
          </button>
          <button
            type="button"
            disabled={disabled}
            aria-label="Tecla Escape"
            onClick={() => triggerKey('escape')}
            className="flex min-h-11 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-xs font-medium text-slate-200 transition select-none active:scale-95 disabled:opacity-40"
          >
            Esc
          </button>
          <button
            type="button"
            disabled={disabled}
            aria-label="Tecla Tabulador"
            onClick={() => triggerKey('tab')}
            className="flex min-h-11 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-xs font-medium text-slate-200 transition select-none active:scale-95 disabled:opacity-40"
          >
            Tab
          </button>
          <button
            type="button"
            disabled={disabled}
            aria-label="Alternar pantalla completa del video"
            onClick={() => triggerKey('fullscreen')}
            className="flex min-h-11 touch-manipulation items-center justify-center gap-1 rounded-xl border border-slate-800 bg-slate-900 text-xs font-medium text-slate-200 transition select-none active:scale-95 disabled:opacity-40"
          >
            <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
            Full
          </button>
        </div>

        <div className="rounded-3xl border border-slate-800/80 bg-slate-900/75 p-2.5">
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              disabled={disabled}
              aria-label="Borrar carácter"
              onClick={() => triggerKey('backspace')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-950/60 text-slate-300 transition select-none active:scale-95 disabled:opacity-40"
            >
              <Delete className="h-5 w-5" aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Flecha arriba"
              onClick={() => triggerKey('up')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
            >
              <ArrowUp className="h-5 w-5" aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Espacio"
              onClick={() => triggerKey('space')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-950/60 text-slate-300 transition select-none active:scale-95 disabled:opacity-40"
            >
              <Space className="h-5 w-5" aria-hidden="true" />
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Flecha izquierda"
              onClick={() => triggerKey('left')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
            >
              <ArrowLeft className="h-5 w-5" aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Confirmar o Enter"
              onClick={() => triggerKey('enter')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-sky-400/35 bg-slate-700/90 text-sm font-bold text-white transition select-none active:scale-95 disabled:opacity-40"
            >
              OK
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Flecha derecha"
              onClick={() => triggerKey('right')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
            >
              <ArrowRight className="h-5 w-5" aria-hidden="true" />
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Retroceder 10 segundos en YouTube"
              onClick={() => triggerKey('seek_back')}
              className="flex min-h-12 touch-manipulation items-center justify-center gap-1 rounded-xl border border-slate-800 bg-slate-950/60 text-xs font-semibold text-slate-300 transition select-none active:scale-95 disabled:opacity-40"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              10s
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Flecha abajo"
              onClick={() => triggerKey('down')}
              className="flex min-h-12 touch-manipulation items-center justify-center rounded-xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
            >
              <ArrowDown className="h-5 w-5" aria-hidden="true" />
            </button>
            <button
              type="button"
              disabled={disabled}
              aria-label="Adelantar 10 segundos en YouTube"
              onClick={() => triggerKey('seek_forward')}
              className="flex min-h-12 touch-manipulation items-center justify-center gap-1 rounded-xl border border-slate-800 bg-slate-950/60 text-xs font-semibold text-slate-300 transition select-none active:scale-95 disabled:opacity-40"
            >
              10s
              <RotateCw className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}

