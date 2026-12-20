import axios from 'axios';
import { API_BASE_URL } from '../config';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.response.use(
  (response) => response.data,
  (error) => {
    if (error.response) {
      const detail = error.response.data?.detail;
      const message = typeof detail === 'string' ? detail : error.message;
      return Promise.reject(new Error(message));
    }

    if (error.request) {
      return Promise.reject(new Error('Network error: no response from the API'));
    }

    return Promise.reject(error);
  }
);

// { total, page, limit, events: [...] }
export const fetchDisasters = async () => apiClient.get('/api/disasters', { params: { limit: 100 } });

// GeoJSON FeatureCollection of damage polygons
export const fetchDamageMap = async (eventId) => apiClient.get(`/api/disasters/${eventId}/damage-map`);

export const fetchDisasterSummary = async (eventId) => apiClient.get(`/api/disasters/${eventId}/summary`);

// [ { id, type, source, message, timestamp, severity, location } ]
export const fetchAlerts = async (eventId) => apiClient.get(`/api/disasters/${eventId}/alerts`);

// { total, page, limit, resources: [...] }
export const fetchResources = async (params = {}) => apiClient.get('/api/resources', { params });

// { event_id, recommendations: [...], warning? }
export const fetchAllocationRecommendations = async (eventId) =>
  apiClient.get(`/api/resources/allocate/${eventId}`);

// { resource_id, zone_id, quantity_deployed, estimated_arrival_minutes? }
export const deployResource = async (deployment) => apiClient.post('/api/resources/deploy', deployment);
