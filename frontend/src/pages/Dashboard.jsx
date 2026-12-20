import { useCallback, useEffect, useState } from 'react';
import { useDisasterStore } from '../store/useDisasterStore';
import { fetchDisasters } from '../services/api';
import DisasterMap from '../components/DisasterMap';
import MetricsPanel from '../components/MetricsPanel';
import AlertFeed from '../components/AlertFeed';
import ResourcePanel from '../components/ResourcePanel';

const Dashboard = () => {
  const [disasters, setDisasters] = useState([]);
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const { setActiveEvent } = useDisasterStore();

  const handleEventSelect = useCallback((event) => {
    setSelectedEvent(event);
    setActiveEvent(event.id, event);
  }, [setActiveEvent]);

  const loadDisasters = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);

      const data = await fetchDisasters();
      const events = data.events || [];
      setDisasters(events);

      // Auto-select the newest event
      if (events.length > 0) {
        handleEventSelect(events[0]);
      }
    } catch (err) {
      setError(err.message);
      console.error('Failed to fetch disasters:', err);
    } finally {
      setLoading(false);
    }
  }, [handleEventSelect]);

  useEffect(() => {
    loadDisasters();
  }, [loadDisasters]);

  if (loading) {
    return (
      <div style={{
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        height: '100%',
        flexDirection: 'column',
        gap: 'var(--spacing-md)'
      }}>
        <div style={{
          width: '40px',
          height: '40px',
          border: '4px solid var(--color-surface)',
          borderTop: '4px solid var(--color-info)',
          borderRadius: '50%',
          animation: 'spin 1s linear infinite'
        }}></div>
        <p>Loading disaster data...</p>
        <style>{`
          @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
          }
        `}</style>
      </div>
    );
  }

  if (error) {
    return (
      <div style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100%',
        padding: 'var(--spacing-xl)',
        textAlign: 'center'
      }}>
        <div style={{
          backgroundColor: 'var(--color-error)',
          color: 'white',
          padding: 'var(--spacing-lg)',
          borderRadius: 'var(--radius-lg)',
          marginBottom: 'var(--spacing-lg)',
          maxWidth: '500px'
        }}>
          <h3 style={{ marginBottom: 'var(--spacing-md)' }}>Failed to Load Data</h3>
          <p>{error}</p>
          <p style={{ marginTop: 'var(--spacing-sm)' }}>Is the API running? Start it with <code>make run</code>.</p>
        </div>
        <button className="btn btn-primary" onClick={loadDisasters}>
          Try Again
        </button>
      </div>
    );
  }

  return (
    <div style={{
      padding: 'var(--spacing-lg)',
      height: '100%',
      display: 'grid',
      gridTemplateColumns: 'minmax(0, 7fr) minmax(320px, 3fr)',
      gridTemplateRows: 'auto minmax(0, 1fr)',
      gridTemplateAreas: '"header header" "map panels"',
      gap: 'var(--spacing-lg)',
      overflow: 'hidden'
    }}>
      {/* Header with disaster selector */}
      <div style={{
        gridArea: 'header',
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--spacing-md)',
        flexWrap: 'wrap'
      }}>
        <h1 style={{ margin: 0 }}>Disaster Management Dashboard</h1>
        {disasters.length === 0 ? (
          <span style={{ color: 'var(--color-text-secondary)' }}>
            No disaster events yet. Create one with POST /api/disasters (see the README).
          </span>
        ) : (
          <select
            value={selectedEvent?.id || ''}
            onChange={(e) => {
              const event = disasters.find(d => d.id === parseInt(e.target.value, 10));
              if (event) handleEventSelect(event);
            }}
            style={{
              padding: 'var(--spacing-sm) var(--spacing-md)',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--color-border)',
              backgroundColor: 'var(--color-surface)',
              color: 'var(--color-text)',
              minWidth: '200px'
            }}
          >
            {disasters.map(disaster => (
              <option key={disaster.id} value={disaster.id}>
                {disaster.name} ({disaster.event_type}, {disaster.status})
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Main map area */}
      <div style={{ gridArea: 'map', overflow: 'hidden', minHeight: 0 }}>
        <DisasterMap activeEventId={selectedEvent?.id} />
      </div>

      {/* Right panel with metrics, alerts, and resources */}
      <div style={{
        gridArea: 'panels',
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--spacing-md)',
        overflow: 'auto',
        minHeight: 0
      }}>
        <MetricsPanel selectedEvent={selectedEvent} />
        <AlertFeed selectedEvent={selectedEvent} />
        <ResourcePanel selectedEvent={selectedEvent} />
      </div>
    </div>
  );
};

export default Dashboard;
