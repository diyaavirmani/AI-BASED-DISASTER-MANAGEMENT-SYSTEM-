import { useState, useEffect } from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';
import { fetchDisasterSummary } from '../services/api';
import { DAMAGE_COLORS, REFRESH_MS } from '../config';
import { parseApiTime } from '../utils/time';

// Disaster type icons
const DISASTER_ICONS = {
  earthquake: '🌍',
  flood: '🌊',
  fire: '🔥',
  wildfire: '🔥',
  cyclone: '🌀',
  hurricane: '🌀',
  tornado: '🌪️',
  tsunami: '🌊',
  volcano: '🌋',
  landslide: '🏔️'
};

// Format large numbers
const formatNumber = (num) => {
  if (num >= 1000000) {
    return (num / 1000000).toFixed(1) + 'M';
  }
  if (num >= 1000) {
    return (num / 1000).toFixed(1) + 'K';
  }
  return num.toLocaleString();
};

// Calculate time since disaster
const getTimeSinceDisaster = (startTime) => {
  if (!startTime) {
    return 'Start time unknown';
  }
  const diffMs = new Date() - parseApiTime(startTime);
  const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
  const diffDays = Math.floor(diffHours / 24);

  if (diffDays > 0) {
    return `${diffDays} day${diffDays > 1 ? 's' : ''} ago`;
  } else if (diffHours > 0) {
    return `${diffHours} hour${diffHours > 1 ? 's' : ''} ago`;
  }
  const diffMinutes = Math.max(0, Math.floor(diffMs / (1000 * 60)));
  return `${diffMinutes} minute${diffMinutes === 1 ? '' : 's'} ago`;
};

const Metric = ({ label, value }) => (
  <div>
    <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-text-secondary)' }}>
      {label}
    </div>
    <div style={{ fontSize: 'var(--font-size-lg)', fontWeight: 'bold' }}>
      {value}
    </div>
  </div>
);

const MetricsPanel = ({ selectedEvent }) => {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [timeSince, setTimeSince] = useState('');

  // Update time since disaster every minute
  useEffect(() => {
    if (!selectedEvent) return undefined;

    const updateTime = () => {
      setTimeSince(getTimeSinceDisaster(selectedEvent.start_time));
    };

    updateTime();
    const interval = setInterval(updateTime, 60000);

    return () => clearInterval(interval);
  }, [selectedEvent]);

  // Fetch the summary, then refresh it every REFRESH_MS
  useEffect(() => {
    setSummary(null);
    if (!selectedEvent) {
      return undefined;
    }

    let cancelled = false;
    const load = async (showSpinner) => {
      try {
        if (showSpinner) setLoading(true);
        const data = await fetchDisasterSummary(selectedEvent.id);
        if (!cancelled) setSummary(data);
      } catch (err) {
        console.error('Failed to fetch disaster summary:', err);
        if (!cancelled) setSummary(null);
      } finally {
        if (!cancelled && showSpinner) setLoading(false);
      }
    };

    load(true);
    const timer = setInterval(() => load(false), REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [selectedEvent]);

  if (!selectedEvent) {
    return (
      <div className="card">
        <h4>Damage Metrics</h4>
        <div style={{
          color: 'var(--color-text-secondary)',
          textAlign: 'center',
          padding: 'var(--spacing-xl)'
        }}>
          Select a disaster event to view metrics
        </div>
      </div>
    );
  }

  // Share of building pixels in each class, from the latest assessment
  const shares = summary?.building_damage_pct;
  const chartData = shares
    ? Object.entries(DAMAGE_COLORS)
        .map(([label, color]) => ({
          name: label.charAt(0).toUpperCase() + label.slice(1),
          value: Math.round((shares[label] || 0) * 10) / 10,
          color
        }))
        .filter(item => item.value > 0)
    : [];

  return (
    <div className="card">
      <h4>Damage Metrics</h4>

      {loading ? (
        <div style={{ textAlign: 'center', padding: 'var(--spacing-xl)' }}>
          Loading metrics...
        </div>
      ) : summary ? (
        <div>
          {/* Event header */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: 'var(--spacing-md)',
            marginBottom: 'var(--spacing-lg)',
            paddingBottom: 'var(--spacing-md)',
            borderBottom: '1px solid var(--color-border)'
          }}>
            <span style={{ fontSize: '2rem' }}>
              {DISASTER_ICONS[selectedEvent.event_type?.toLowerCase()] || '⚠️'}
            </span>
            <div>
              <h3 style={{ margin: 0, fontSize: 'var(--font-size-lg)' }}>
                {selectedEvent.name}
              </h3>
              <p style={{
                margin: 0,
                color: 'var(--color-text-secondary)',
                fontSize: 'var(--font-size-sm)'
              }}>
                {timeSince}
              </p>
            </div>
          </div>

          {/* Key metrics */}
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
            gap: 'var(--spacing-md)',
            marginBottom: 'var(--spacing-lg)'
          }}>
            <Metric label="Assessments" value={summary.assessments} />
            <Metric
              label="Overall damage"
              value={summary.overall_damage_level || 'Not assessed'}
            />
            <Metric
              label="Model confidence"
              value={summary.model_confidence != null
                ? `${Math.round(summary.model_confidence * 100)}%`
                : 'n/a'}
            />
            <Metric
              label="Population affected"
              value={summary.affected_population != null
                ? formatNumber(summary.affected_population)
                : 'Not available'}
            />
            <Metric
              label="Affected area"
              value={summary.affected_area_km2 != null
                ? `${formatNumber(summary.affected_area_km2)} km²`
                : 'Not available'}
            />
            {selectedEvent.magnitude != null && (
              <Metric label="Magnitude" value={selectedEvent.magnitude} />
            )}
          </div>

          {/* Building damage chart */}
          {chartData.length > 0 ? (
            <div>
              <h5 style={{ marginBottom: 'var(--spacing-md)' }}>Buildings by damage class (latest assessment)</h5>
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie
                    data={chartData}
                    cx="50%"
                    cy="50%"
                    outerRadius={60}
                    dataKey="value"
                    isAnimationActive={false}
                    label={({ name, value }) => `${name} ${value}%`}
                  >
                    {chartData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => [`${value}%`, 'of buildings']} />
                </PieChart>
              </ResponsiveContainer>
              <p style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-text-secondary)' }}>
                Model confidence is the average top-class probability; it is not calibrated.
              </p>
            </div>
          ) : (
            <p style={{ color: 'var(--color-text-secondary)' }}>
              No damage assessment for this event yet.
            </p>
          )}
        </div>
      ) : (
        <div style={{
          color: 'var(--color-text-secondary)',
          textAlign: 'center',
          padding: 'var(--spacing-xl)'
        }}>
          Unable to load metrics
        </div>
      )}
    </div>
  );
};

export default MetricsPanel;
