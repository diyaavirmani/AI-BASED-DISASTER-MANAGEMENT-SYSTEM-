import { useState, useEffect } from 'react';
import { fetchAlerts } from '../services/api';
import { REFRESH_MS } from '../config';
import { parseApiTime } from '../utils/time';

// Alert types sent by GET /api/disasters/{id}/alerts
const ALERT_TYPES = {
  crowdsource: { icon: '👥', color: 'var(--color-warning)', label: 'Crowdsource' },
  official: { icon: '⚠️', color: 'var(--color-error)', label: 'Official' }
};

// Filter buttons and the alert type each one shows
const FILTERS = { ALL: null, CROWDSOURCE: 'crowdsource', OFFICIAL: 'official' };

// Format relative time
const getRelativeTime = (timestamp) => {
  if (!timestamp) {
    return 'Unknown time';
  }
  const diffMs = new Date() - parseApiTime(timestamp);
  const diffMinutes = Math.floor(diffMs / (1000 * 60));
  const diffHours = Math.floor(diffMinutes / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffDays > 0) {
    return `${diffDays}d ago`;
  } else if (diffHours > 0) {
    return `${diffHours}h ago`;
  } else if (diffMinutes > 0) {
    return `${diffMinutes}m ago`;
  }
  return 'Just now';
};

// Get severity color
const getSeverityColor = (severity) => {
  switch (severity) {
    case 'critical': return 'var(--color-error)';
    case 'severe': return 'var(--color-major)';
    case 'moderate': return 'var(--color-minor)';
    default: return 'var(--color-text-secondary)';
  }
};

const AlertFeed = ({ selectedEvent }) => {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [activeFilter, setActiveFilter] = useState('ALL');

  // Fetch alerts, then refresh every REFRESH_MS (the API has no push channel)
  useEffect(() => {
    setAlerts([]);
    setError(null);
    setLastUpdated(null);
    if (!selectedEvent) {
      return undefined;
    }

    let cancelled = false;
    const load = async (showSpinner) => {
      try {
        if (showSpinner) setLoading(true);
        const data = await fetchAlerts(selectedEvent.id);
        if (!cancelled) {
          setAlerts(data.slice(0, 100));
          setError(null);
          setLastUpdated(new Date());
        }
      } catch (err) {
        console.error('Failed to fetch alerts:', err);
        if (!cancelled) setError(err.message);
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

  const wantedType = FILTERS[activeFilter];
  const filteredAlerts = wantedType ? alerts.filter(alert => alert.type === wantedType) : alerts;

  if (!selectedEvent) {
    return (
      <div className="card">
        <h4>Alert Feed</h4>
        <div style={{
          color: 'var(--color-text-secondary)',
          textAlign: 'center',
          padding: 'var(--spacing-xl)'
        }}>
          Select a disaster event to view alerts
        </div>
      </div>
    );
  }

  return (
    <div className="card">
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 'var(--spacing-md)'
      }}>
        <h4 style={{ margin: 0 }}>Alert Feed</h4>
        <div style={{
          fontSize: 'var(--font-size-xs)',
          color: error ? 'var(--color-error)' : 'var(--color-text-secondary)'
        }}>
          {error
            ? 'Could not refresh'
            : lastUpdated
              ? `Updated ${lastUpdated.toLocaleTimeString()} · refreshes every ${REFRESH_MS / 1000}s`
              : ''}
        </div>
      </div>

      {/* Filter buttons */}
      <div style={{
        display: 'flex',
        gap: 'var(--spacing-xs)',
        marginBottom: 'var(--spacing-md)',
        flexWrap: 'wrap'
      }}>
        {Object.keys(FILTERS).map(filter => (
          <button
            key={filter}
            className={`btn ${activeFilter === filter ? 'btn-primary' : 'btn-secondary'}`}
            style={{
              fontSize: 'var(--font-size-xs)',
              padding: 'var(--spacing-xs) var(--spacing-sm)',
              minWidth: 'auto'
            }}
            onClick={() => setActiveFilter(filter)}
          >
            {filter}
          </button>
        ))}
      </div>

      {/* Alert feed */}
      <div
        style={{
          maxHeight: '400px',
          overflowY: 'auto',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-md)',
          padding: 'var(--spacing-sm)'
        }}
      >
        {loading ? (
          <div style={{
            textAlign: 'center',
            padding: 'var(--spacing-xl)',
            color: 'var(--color-text-secondary)'
          }}>
            Loading alerts...
          </div>
        ) : filteredAlerts.length === 0 ? (
          <div style={{
            textAlign: 'center',
            padding: 'var(--spacing-xl)',
            color: 'var(--color-text-secondary)'
          }}>
            No reports stored for this event yet. The social-media layer is not
            connected (roadmap phase 3).
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--spacing-sm)' }}>
            {filteredAlerts.map(alert => (
              <div
                key={alert.id}
                style={{
                  padding: 'var(--spacing-sm)',
                  border: '1px solid var(--color-border)',
                  borderRadius: 'var(--radius-sm)',
                  backgroundColor: 'var(--color-surface-hover)',
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: 'var(--spacing-sm)'
                }}
              >
                {/* Alert type icon */}
                <span style={{ fontSize: 'var(--font-size-lg)' }}>
                  {ALERT_TYPES[alert.type]?.icon || '📢'}
                </span>

                <div style={{ flex: 1 }}>
                  {/* Header with timestamp and source */}
                  <div style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    marginBottom: 'var(--spacing-xs)'
                  }}>
                    <span style={{
                      fontSize: 'var(--font-size-xs)',
                      color: 'var(--color-text-secondary)'
                    }}>
                      {getRelativeTime(alert.timestamp)}
                    </span>
                    <span style={{
                      fontSize: 'var(--font-size-xs)',
                      backgroundColor: ALERT_TYPES[alert.type]?.color || 'var(--color-surface)',
                      color: 'white',
                      padding: '2px 6px',
                      borderRadius: 'var(--radius-sm)'
                    }}>
                      {alert.source || ALERT_TYPES[alert.type]?.label || alert.type}
                    </span>
                  </div>

                  {/* Alert message */}
                  <div style={{
                    fontSize: 'var(--font-size-sm)',
                    marginBottom: 'var(--spacing-xs)'
                  }}>
                    {alert.message}
                  </div>

                  {/* Location and severity */}
                  <div style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    fontSize: 'var(--font-size-xs)'
                  }}>
                    {alert.location && (
                      <span style={{ color: 'var(--color-text-secondary)' }}>
                        📍 {alert.location}
                      </span>
                    )}
                    {alert.severity && (
                      <span style={{
                        color: getSeverityColor(alert.severity),
                        fontWeight: 'bold'
                      }}>
                        {alert.severity.toUpperCase()}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default AlertFeed;
