import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Map, { Layer, NavigationControl, Popup, Source } from 'react-map-gl/maplibre';
import 'maplibre-gl/dist/maplibre-gl.css';

import { fetchDamageMap } from '../services/api';
import { DAMAGE_COLORS, MAP_STYLE_URL, REFRESH_MS } from '../config';
import { formatApiTime } from '../utils/time';

// damage_level values follow src/core/damage.py: 1 intact, 2 damaged, 3 destroyed
const DAMAGE_FILL = {
  id: 'damage-fill',
  type: 'fill',
  paint: {
    'fill-color': [
      'match',
      ['get', 'damage_level'],
      1, DAMAGE_COLORS.intact,
      2, DAMAGE_COLORS.damaged,
      3, DAMAGE_COLORS.destroyed,
      '#94a3b8'
    ],
    'fill-opacity': 0.6
  }
};

const DAMAGE_OUTLINE = {
  id: 'damage-outline',
  type: 'line',
  paint: { 'line-color': '#0f172a', 'line-width': 1 }
};

// [[west, south], [east, north]] around every polygon, or null
const featureBounds = (geojson) => {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  for (const feature of geojson?.features || []) {
    for (const ring of feature.geometry?.coordinates || []) {
      for (const [lon, lat] of ring) {
        west = Math.min(west, lon);
        east = Math.max(east, lon);
        south = Math.min(south, lat);
        north = Math.max(north, lat);
      }
    }
  }
  return Number.isFinite(west) ? [[west, south], [east, north]] : null;
};

const Legend = () => (
  <div style={{
    position: 'absolute', bottom: 24, left: 12, zIndex: 1,
    background: 'rgba(15, 23, 42, 0.85)', padding: '6px 10px',
    borderRadius: 6, fontSize: '0.8rem', display: 'flex', gap: 12
  }}>
    {Object.entries(DAMAGE_COLORS).map(([label, color]) => (
      <span key={label} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
        <span style={{ width: 10, height: 10, background: color, display: 'inline-block', borderRadius: 2 }} />
        {label}
      </span>
    ))}
  </div>
);

const DisasterMap = ({ activeEventId }) => {
  const mapRef = useRef(null);
  const fittedEventRef = useRef(null);
  const [geoData, setGeoData] = useState(null);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);

  // Load the damage map, then refresh it every REFRESH_MS
  useEffect(() => {
    setGeoData(null);
    setSelected(null);
    setError(null);
    if (!activeEventId) {
      return undefined;
    }

    let cancelled = false;
    const load = async () => {
      try {
        const data = await fetchDamageMap(activeEventId);
        if (!cancelled) {
          setGeoData(data);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message);
        }
      }
    };

    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeEventId]);

  const bounds = useMemo(() => featureBounds(geoData), [geoData]);

  // Zoom to the damage once per event, not on every refresh
  const fitToDamage = useCallback(() => {
    const map = mapRef.current;
    if (!map || !bounds || fittedEventRef.current === activeEventId) {
      return;
    }
    map.fitBounds(bounds, { padding: 40, maxZoom: 17, duration: 0 });
    fittedEventRef.current = activeEventId;
  }, [bounds, activeEventId]);

  useEffect(() => {
    fitToDamage();
  }, [fitToDamage]);

  const onMapClick = useCallback((event) => {
    const feature = event.features?.[0];
    setSelected(feature ? { properties: feature.properties, lngLat: event.lngLat } : null);
  }, []);

  if (!activeEventId) {
    return (
      <div className="card" style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ color: 'var(--color-text-secondary)', textAlign: 'center' }}>
          Select a disaster event to load the damage map.
        </div>
      </div>
    );
  }

  const noDamage = geoData && geoData.features.length === 0;

  return (
    <div style={{ width: '100%', height: '100%', position: 'relative' }}>
      {(error || noDamage) && (
        <div style={{
          position: 'absolute', top: 12, left: 12, right: 12, zIndex: 1,
          background: 'rgba(15, 23, 42, 0.85)', padding: '8px 12px', borderRadius: 6
        }}>
          {error
            ? `Could not load the damage map: ${error}`
            : 'No damage map for this event yet. Run an assessment with POST /api/predict.'}
        </div>
      )}

      <Map
        ref={mapRef}
        initialViewState={{ longitude: 0, latitude: 20, zoom: 1.5 }}
        mapStyle={MAP_STYLE_URL}
        style={{ width: '100%', height: '100%' }}
        interactiveLayerIds={['damage-fill']}
        onClick={onMapClick}
        onLoad={fitToDamage}
      >
        <NavigationControl position="top-right" />

        {geoData && (
          <Source id="damage-source" type="geojson" data={geoData}>
            <Layer {...DAMAGE_FILL} />
            <Layer {...DAMAGE_OUTLINE} />
          </Source>
        )}

        {selected && (
          <Popup
            longitude={selected.lngLat.lng}
            latitude={selected.lngLat.lat}
            anchor="bottom"
            onClose={() => setSelected(null)}
          >
            <div style={{ minWidth: '160px', color: '#0f172a' }}>
              <p style={{ margin: '0 0 0.5rem 0' }}><strong>Buildings:</strong> {selected.properties.damage_label ?? 'unknown'}</p>
              <p style={{ margin: '0 0 0.5rem 0' }}>
                <strong>Model confidence:</strong>{' '}
                {selected.properties.confidence_score != null
                  ? `${Math.round(selected.properties.confidence_score * 100)}% (not calibrated)`
                  : 'n/a'}
              </p>
              <p style={{ margin: 0 }}><strong>Assessed:</strong> {formatApiTime(selected.properties.assessed_at)}</p>
            </div>
          </Popup>
        )}
      </Map>

      <Legend />
    </div>
  );
};

export default DisasterMap;
