// Configuration constants (Vite bakes VITE_* values in at build time)
export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Free vector map style from OpenFreeMap: no account or API key needed
export const MAP_STYLE_URL =
  import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/liberty';

// How often panels re-fetch data, in milliseconds (the API has no push channel)
export const REFRESH_MS = 30000;

// Colours per damage class (src/core/damage.py), shared by the map and panels
export const DAMAGE_COLORS = {
  intact: '#22c55e',
  damaged: '#f97316',
  destroyed: '#ef4444',
};
