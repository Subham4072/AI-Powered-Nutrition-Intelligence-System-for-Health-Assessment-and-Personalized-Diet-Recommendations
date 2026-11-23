/**
 * Vitanex AI - Centralized Backend API Client Service
 *
 * Provides a robust, reusable communication layer between the React frontend
 * and the FastAPI backend.
 *
 * Features:
 * - Configurable base URL via VITE_API_BASE_URL
 * - Unified error handling (Network errors, HTTP errors, JSON parsing)
 * - Automatic Content-Type headers for JSON and multipart/form-data
 * - Modular API methods for Health Profile, Symptoms, Food Diary, Reports, and Recommendations
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export class ApiError extends Error {
  constructor(message, status = 500, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Core HTTP Request Wrapper
 */
async function request(endpoint, options = {}) {
  const url = `${API_BASE_URL}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;

  const headers = {
    ...options.headers,
  };

  // Only set application/json if body is NOT FormData
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const config = {
    ...options,
    headers,
  };

  try {
    const response = await fetch(url, config);

    // Handle non-JSON or empty responses gracefully
    let data = null;
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      data = await response.json();
    } else {
      const text = await response.text();
      data = text ? { raw: text } : null;
    }

    if (!response.ok) {
      const errorMessage =
        data?.detail || data?.message || `HTTP ${response.status}: Request failed`;
      throw new ApiError(errorMessage, response.status, data);
    }

    return data;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }

    // Network failures (backend offline, CORS failure, DNS error)
    console.error(`[API Client Network Error] Request to ${url} failed:`, error);
    throw new ApiError(
      `Cannot connect to Vitanex AI Backend (${API_BASE_URL}). Please verify FastAPI server is running.`,
      0,
      { originalError: error.message }
    );
  }
}

/**
 * Standard HTTP Methods
 */
export const api = {
  get: (endpoint, params = null) => {
    let url = endpoint;
    if (params) {
      const searchParams = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null) searchParams.append(k, v);
      });
      const queryString = searchParams.toString();
      if (queryString) url += `?${queryString}`;
    }
    return request(url, { method: 'GET' });
  },

  post: (endpoint, data) => {
    return request(endpoint, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  put: (endpoint, data) => {
    return request(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  delete: (endpoint) => {
    return request(endpoint, { method: 'DELETE' });
  },

  upload: (endpoint, formData) => {
    return request(endpoint, {
      method: 'POST',
      body: formData,
    });
  },
};

/* ========================================================================== */
/*                         FEATURE-SPECIFIC API CLIENTS                       */
/* ========================================================================== */

/**
 * Backend Connectivity & Health Check
 */
export const healthAPI = {
  check: () => api.get('/api/health'),
};

/**
 * Health Profile API
 */
export const healthProfileAPI = {
  get: () => api.get('/api/health-profile'),
  create: (profileData) => api.post('/api/health-profile', profileData),
  update: (profileId, profileData) => api.put(`/api/health-profile/${profileId}`, profileData),
};

/**
 * Symptom Assessment API
 */
export const symptomAssessmentAPI = {
  submit: (assessmentData) => api.post('/api/symptom-assessment', assessmentData),
  list: () => api.get('/api/symptom-assessment'),
  getById: (id) => api.get(`/api/symptom-assessment/${id}`),
  delete: (id) => api.delete(`/api/symptom-assessment/${id}`),
};

/**
 * Food Diary API
 */
export const foodDiaryAPI = {
  getDaily: (dateStr) => api.get('/api/food-diary', dateStr ? { date: dateStr } : null),
  addEntry: (entryData) => api.post('/api/food-diary', entryData),
  updateEntry: (id, entryData) => api.put(`/api/food-diary/${id}`, entryData),
  deleteEntry: (id) => api.delete(`/api/food-diary/${id}`),
};

/**
 * Blood Reports API
 */
export const bloodReportsAPI = {
  list: () => api.get('/api/blood-reports'),
  uploadFile: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.upload('/api/blood-reports/upload', formData);
  },
  create: (reportData) => api.post('/api/blood-reports', reportData),
  getById: (id) => api.get(`/api/blood-reports/${id}`),
  delete: (id) => api.delete(`/api/blood-reports/${id}`),
  getFileUrl: (path) => api.get('/api/blood-reports/file-url', { path }),
};

/**
 * Recommendations API
 */
export const recommendationsAPI = {
  get: () => api.get('/api/recommendations'),
};

export default api;

