import { useCallback, useEffect, useState } from 'react';
import { deployResource, fetchAllocationRecommendations, fetchResources } from '../services/api';
import { DAMAGE_COLORS } from '../config';

const formatPercent = (value) => `${Math.round((value || 0) * 100)}%`;

const describeResource = (r) => {
  let text = `${r.quantity} × ${r.type.replace(/_/g, ' ')}`;
  if (r.distance_km != null) {
    text += ` (${r.distance_km} km, about ${r.eta_minutes} min)`;
  }
  return text;
};

// Total available units per resource type
const totalsByType = (resources) => resources.reduce((totals, r) => {
  totals[r.resource_type] = (totals[r.resource_type] || 0) + r.quantity;
  return totals;
}, {});

const ResourcePanel = ({ selectedEvent }) => {
  const [recommendations, setRecommendations] = useState([]);
  const [warning, setWarning] = useState(null);
  const [available, setAvailable] = useState({});
  const [deploying, setDeploying] = useState(false);
  const [confirmModal, setConfirmModal] = useState(null);
  const [toast, setToast] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    if (!selectedEvent) {
      setRecommendations([]);
      setWarning(null);
      return;
    }
    try {
      setLoading(true);
      const [allocation, resources] = await Promise.all([
        fetchAllocationRecommendations(selectedEvent.id),
        fetchResources({ status: 'available', limit: 100 })
      ]);
      const sorted = [...(allocation.recommendations || [])]
        .sort((a, b) => b.priority_score - a.priority_score);
      setRecommendations(sorted.map((item, index) => ({ ...item, rank: index + 1 })));
      setWarning(allocation.warning || null);
      setAvailable(totalsByType(resources.resources || []));
    } catch (err) {
      console.error('Failed to load resource recommendations:', err);
      setRecommendations([]);
      setWarning(`Could not load recommendations: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [selectedEvent]);

  useEffect(() => {
    load();
  }, [load]);

  const showToast = (message) => {
    setToast(message);
    window.setTimeout(() => setToast(null), 4000);
  };

  // One deployment per recommended resource
  const handleConfirmDeployment = async () => {
    const recommendation = confirmModal;
    setConfirmModal(null);
    if (!recommendation) {
      return;
    }

    setDeploying(true);
    let sent = 0;
    try {
      for (const r of recommendation.recommended_resources) {
        await deployResource({
          resource_id: r.resource_id,
          zone_id: recommendation.zone_id,
          quantity_deployed: r.quantity,
          estimated_arrival_minutes: r.eta_minutes ?? undefined
        });
        sent += 1;
      }
      showToast(`Deployment to zone ${recommendation.zone_id} recorded.`);
    } catch (err) {
      console.error('Deployment failed:', err);
      showToast(`Deployment stopped after ${sent} of ${recommendation.recommended_resources.length}: ${err.message}`);
    } finally {
      setDeploying(false);
      load();
    }
  };

  if (!selectedEvent) {
    return (
      <div className="card">
        <h4>Resource Allocation</h4>
        <div style={{ color: 'var(--color-text-secondary)', padding: 'var(--spacing-xl)', textAlign: 'center' }}>
          Select a disaster event to view resource recommendations.
        </div>
      </div>
    );
  }

  const availableTypes = Object.entries(available);

  return (
    <div className="card" style={{ position: 'relative' }}>
      <h4>Resource Allocation</h4>

      <div style={{ marginBottom: 'var(--spacing-lg)', padding: 'var(--spacing-sm) 0' }}>
        <div style={{ color: 'var(--color-text-secondary)', marginBottom: '0.25rem' }}>Available now</div>
        {availableTypes.length === 0 ? (
          <div>No resources recorded. Add them with POST /api/resources.</div>
        ) : (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--spacing-sm)' }}>
            {availableTypes.map(([type, quantity]) => (
              <span key={type} style={{
                border: '1px solid var(--color-border)', borderRadius: '999px', padding: '2px 10px'
              }}>
                {quantity} {type.replace(/_/g, ' ')}
              </span>
            ))}
          </div>
        )}
      </div>

      {loading ? (
        <div style={{ color: 'var(--color-text-secondary)', textAlign: 'center', padding: 'var(--spacing-xl)' }}>
          Loading deployment recommendations...
        </div>
      ) : recommendations.length === 0 ? (
        <div style={{ color: 'var(--color-text-secondary)', textAlign: 'center', padding: 'var(--spacing-xl)' }}>
          {warning || 'No allocation recommendations for this event.'}
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--spacing-md)' }}>
          {recommendations.map((recommendation) => {
            const badgeColor = DAMAGE_COLORS[recommendation.zone_damage_level] || 'var(--color-text-secondary)';

            return (
              <div
                key={recommendation.zone_id}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr auto',
                  gap: 'var(--spacing-md)',
                  padding: 'var(--spacing-md)',
                  borderRadius: 'var(--radius-md)',
                  backgroundColor: 'var(--color-surface-hover)',
                  border: '1px solid var(--color-border)'
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--spacing-sm)', marginBottom: '0.5rem', flexWrap: 'wrap' }}>
                    <span style={{ fontWeight: '700' }}>#{recommendation.rank}</span>
                    <span style={{ color: badgeColor, fontWeight: '700' }}>
                      Zone {recommendation.zone_id} ({recommendation.zone_damage_level})
                    </span>
                    <span style={{
                      backgroundColor: badgeColor,
                      color: 'white',
                      padding: '2px 8px',
                      borderRadius: '999px',
                      fontSize: '0.75rem'
                    }}>
                      {formatPercent(recommendation.priority_score)} priority
                    </span>
                  </div>

                  <div style={{ color: 'var(--color-text-secondary)', marginBottom: '0.5rem' }}>
                    Recommended resources:
                  </div>
                  <ul style={{ margin: 0, paddingLeft: '1.25rem', color: 'var(--color-text)', fontSize: '0.95rem' }}>
                    {recommendation.recommended_resources.map((resource) => (
                      <li key={resource.resource_id}>{describeResource(resource)}</li>
                    ))}
                  </ul>

                  <div style={{ marginTop: '0.75rem', color: 'var(--color-text-secondary)', fontSize: '0.85rem' }}>
                    <div>
                      ETA: {recommendation.estimated_arrival_minutes != null
                        ? `about ${recommendation.estimated_arrival_minutes} min (straight line, not road route)`
                        : 'unknown (locations missing)'}
                    </div>
                    {recommendation.rationale && <div>{recommendation.rationale}</div>}
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                  <button
                    className="btn"
                    style={{ minWidth: '120px', backgroundColor: 'var(--color-info)', color: 'white' }}
                    disabled={deploying}
                    onClick={() => setConfirmModal(recommendation)}
                  >
                    Deploy
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {confirmModal && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          width: '100vw',
          height: '100vh',
          backgroundColor: 'rgba(15, 23, 42, 0.85)',
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          zIndex: 50,
          padding: 'var(--spacing-lg)'
        }}>
          <div style={{
            width: '100%',
            maxWidth: '520px',
            backgroundColor: 'var(--color-background)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-xl)',
            padding: 'var(--spacing-xl)',
            boxShadow: '0 16px 40px rgba(0, 0, 0, 0.35)'
          }}>
            <h4 style={{ marginTop: 0 }}>Confirm Deployment</h4>
            <p style={{ color: 'var(--color-text-secondary)' }}>
              Send <strong>{confirmModal.recommended_resources.map(describeResource).join(', ')}</strong> to
              zone <strong>{confirmModal.zone_id}</strong>?
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 'var(--spacing-sm)', marginTop: 'var(--spacing-lg)' }}>
              <button className="btn btn-secondary" onClick={() => setConfirmModal(null)}>
                Cancel
              </button>
              <button
                className="btn btn-primary"
                onClick={handleConfirmDeployment}
                disabled={deploying}
              >
                {deploying ? 'Deploying...' : 'Confirm'}
              </button>
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div style={{
          position: 'absolute',
          top: 'var(--spacing-sm)',
          right: 'var(--spacing-sm)',
          backgroundColor: 'var(--color-surface)',
          color: 'var(--color-text)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-md)',
          padding: 'var(--spacing-sm) var(--spacing-md)',
          boxShadow: '0 8px 20px rgba(0,0,0,0.2)'
        }}>
          {toast}
        </div>
      )}
    </div>
  );
};

export default ResourcePanel;
