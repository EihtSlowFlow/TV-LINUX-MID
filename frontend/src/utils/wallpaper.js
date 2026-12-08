const WALLPAPER_STORAGE_KEY = 'tv_remote_wallpaper';
const ALLOWED_DATA_URL_RE = /^data:image\/(?:jpeg|webp|png);base64,[A-Za-z0-9+/=]+$/;
const MAX_STORED_DATA_URL_CHARS = 900_000;

export const MIN_DIM_PERCENT = 35;
export const MAX_DIM_PERCENT = 88;
export const DEFAULT_DIM_PERCENT = 62;
export const MAX_BLUR_PX = 12;

export const WALLPAPER_PRESETS = [
  {
    id: 'default',
    label: 'Negro',
    background: '#020617',
    swatch: 'linear-gradient(135deg, #020617 0%, #0f172a 100%)',
  },
  {
    id: 'midnight',
    label: 'Noche',
    background:
      'radial-gradient(circle at 20% 12%, rgba(56, 189, 248, 0.22), transparent 48%), radial-gradient(circle at 82% 86%, rgba(99, 102, 241, 0.24), transparent 52%), #020617',
    swatch: 'linear-gradient(135deg, #0c4a6e 0%, #1e1b4b 60%, #020617 100%)',
  },
  {
    id: 'crimson',
    label: 'Cine',
    background:
      'radial-gradient(circle at 18% 15%, rgba(225, 29, 72, 0.24), transparent 48%), radial-gradient(circle at 85% 85%, rgba(124, 45, 18, 0.22), transparent 52%), #020617',
    swatch: 'linear-gradient(135deg, #881337 0%, #450a0a 60%, #020617 100%)',
  },
  {
    id: 'emerald',
    label: 'Bosque',
    background:
      'radial-gradient(circle at 22% 14%, rgba(16, 185, 129, 0.2), transparent 48%), radial-gradient(circle at 80% 84%, rgba(15, 118, 110, 0.22), transparent 52%), #020617',
    swatch: 'linear-gradient(135deg, #065f46 0%, #042f2e 60%, #020617 100%)',
  },
];

const VALID_PRESET_IDS = new Set(WALLPAPER_PRESETS.map((item) => item.id));

export const DEFAULT_WALLPAPER = {
  presetId: 'default',
  dataUrl: null,
  dim: DEFAULT_DIM_PERCENT,
  blur: 0,
};

function clampInt(value, min, max, fallback) {
  const num = Number(value);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

export function normalizeWallpaper(raw) {
  if (!raw || typeof raw !== 'object') return { ...DEFAULT_WALLPAPER };
  const presetId = VALID_PRESET_IDS.has(raw.presetId) ? raw.presetId : 'default';
  const dataUrl =
    typeof raw.dataUrl === 'string' &&
    raw.dataUrl.length <= MAX_STORED_DATA_URL_CHARS * 2 &&
    ALLOWED_DATA_URL_RE.test(raw.dataUrl)
      ? raw.dataUrl
      : null;

  return {
    presetId,
    dataUrl,
    dim: clampInt(raw.dim, MIN_DIM_PERCENT, MAX_DIM_PERCENT, DEFAULT_DIM_PERCENT),
    blur: clampInt(raw.blur, 0, MAX_BLUR_PX, 0),
  };
}

export function loadWallpaper() {
  try {
    const raw = window.localStorage.getItem(WALLPAPER_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_WALLPAPER };
    return normalizeWallpaper(JSON.parse(raw));
  } catch {
    return { ...DEFAULT_WALLPAPER };
  }
}

export function saveWallpaper(config) {
  const normalized = normalizeWallpaper(config);
  try {
    if (normalized.presetId === 'default' && !normalized.dataUrl) {
      window.localStorage.removeItem(WALLPAPER_STORAGE_KEY);
      return true;
    }
    window.localStorage.setItem(WALLPAPER_STORAGE_KEY, JSON.stringify(normalized));
    return true;
  } catch {
    return false;
  }
}

export function getPresetBackground(presetId) {
  const matched = WALLPAPER_PRESETS.find((item) => item.id === presetId);
  return matched ? matched.background : WALLPAPER_PRESETS[0].background;
}

function loadImageElement(objectUrl) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('Invalid image file'));
    img.src = objectUrl;
  });
}

function renderToJpegDataUrl(image, maxSide, quality) {
  const srcWidth = image.naturalWidth || image.width;
  const srcHeight = image.naturalHeight || image.height;
  if (!srcWidth || !srcHeight) {
    throw new Error('Empty image dimensions');
  }

  const longest = Math.max(srcWidth, srcHeight);
  const scale = longest > maxSide ? maxSide / longest : 1;
  const targetWidth = Math.max(1, Math.round(srcWidth * scale));
  const targetHeight = Math.max(1, Math.round(srcHeight * scale));

  const canvas = document.createElement('canvas');
  canvas.width = targetWidth;
  canvas.height = targetHeight;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    throw new Error('Canvas unavailable');
  }

  // Dark backdrop ensures transparent PNGs blend cleanly into JPEG
  ctx.fillStyle = '#020617';
  ctx.fillRect(0, 0, targetWidth, targetHeight);
  ctx.drawImage(image, 0, 0, targetWidth, targetHeight);
  return canvas.toDataURL('image/jpeg', quality);
}

export async function compressWallpaperFile(file) {
  if (!file) throw new Error('No file selected');
  if (file.type && !file.type.startsWith('image/')) {
    throw new Error('Unsupported file type');
  }

  const objectUrl = URL.createObjectURL(file);
  try {
    const image = await loadImageElement(objectUrl);
    const attempts = [
      { maxSide: 1280, quality: 0.82 },
      { maxSide: 900, quality: 0.72 },
      { maxSide: 720, quality: 0.62 },
    ];

    let dataUrl = '';
    for (const attempt of attempts) {
      dataUrl = renderToJpegDataUrl(image, attempt.maxSide, attempt.quality);
      if (dataUrl.length <= MAX_STORED_DATA_URL_CHARS) {
        return dataUrl;
      }
    }
    return dataUrl;
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

