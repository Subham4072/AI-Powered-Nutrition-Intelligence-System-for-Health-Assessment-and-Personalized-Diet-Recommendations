/**
 * Vitanex AI - Centralized Authenticated Backend API Client Service
 *
 * All database and authentication operations communicate exclusively with FastAPI.
 * Uses HttpOnly cookie credentials (`credentials: 'include'`) paired with automatic
 * token refresh on 401 responses.
 */

// In Vite dev mode, relative paths route through Vite's `/api` proxy to FastAPI
// so SameSite=Lax HttpOnly cookies work seamlessly across localhost:5173 and 127.0.0.1:5173.
const API_BASE_URL = import.meta.env.DEV
  ? ''
  : (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000');

export class ApiError extends Error {
  constructor(message, status = 500, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

let refreshPromise = null;

async function attemptSessionRefresh() {
  if (!refreshPromise) {
    refreshPromise = fetch(`${API_BASE_URL}/api/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
    })
      .then((res) => {
        if (res.ok) return 'ok';
        if (res.status === 401 || res.status === 403) return 'unauthenticated';
        return 'error';
      })
      .catch(() => 'error')
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

/**
 * Core HTTP Request Wrapper with HttpOnly cookie credentials & 401 refresh handling
 */
async function request(endpoint, options = {}, retryOn401 = true) {
  const url = `${API_BASE_URL}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;

  const headers = {
    ...options.headers,
  };

  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const config = {
    ...options,
    headers,
    credentials: 'include',
  };

  try {
    const response = await fetch(url, config);

    // Attempt transparent session refresh on expired access token (excluding auth endpoints)
    const isAuthRoute =
      endpoint.startsWith('/api/auth/login') ||
      endpoint.startsWith('/api/auth/signup') ||
      endpoint.startsWith('/api/auth/refresh');

    if (response.status === 401 && retryOn401 && !isAuthRoute) {
      const refreshStatus = await attemptSessionRefresh();
      if (refreshStatus === 'ok') {
        return request(endpoint, options, false);
      }
      if (refreshStatus === 'unauthenticated') {
        window.dispatchEvent(new CustomEvent('vitanex:unauthorized'));
      }
    }

    let data = null;
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      data = await response.json();
    } else {
      const text = await response.text();
      data = text ? { raw: text } : null;
    }

    if (!response.ok) {
      let errorMessage = `HTTP ${response.status}: Request failed`;
      if (Array.isArray(data?.detail) && data.detail.length > 0) {
        errorMessage = data.detail
          .map((item) => {
            const raw = item?.msg || 'Invalid input';
            return raw.replace(/^Value error,\s*/i, '');
          })
          .join('; ');
      } else if (typeof data?.detail === 'string' && data.detail.trim()) {
        errorMessage = data.detail;
      } else if (typeof data?.detail?.message === 'string' && data.detail.message.trim()) {
        errorMessage = data.detail.message;
      } else if (typeof data?.message === 'string' && data.message.trim()) {
        errorMessage = data.message;
      }
      throw new ApiError(errorMessage, response.status, data);
    }

    return data;
  } catch (error) {
    if (error?.name === 'AbortError' || error instanceof ApiError) {
      throw error;
    }

    console.error(`[API Client Network Error] Request to ${url} failed:`, error);
    throw new ApiError(
      'Cannot connect to Vitanex AI Backend. Please verify the FastAPI server is running.',
      0,
      { originalError: error.message }
    );
  }
}

export const api = {
  get: (endpoint, params = null, fetchOptions = {}) => {
    let url = endpoint;
    if (params) {
      const searchParams = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null) searchParams.append(k, v);
      });
      const queryString = searchParams.toString();
      if (queryString) url += `?${queryString}`;
    }
    return request(url, { method: 'GET', ...fetchOptions });
  },

  post: (endpoint, data = null) => {
    return request(endpoint, {
      method: 'POST',
      body: data !== null ? JSON.stringify(data) : undefined,
    });
  },

  put: (endpoint, data) => {
    return request(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  patch: (endpoint, data) => {
    return request(endpoint, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  },

  delete: (endpoint) => {
    return request(endpoint, { method: 'DELETE' });
  },

  upload: (endpoint, formData, { signal, onProgress } = {}) => {
    if (!onProgress) {
      return request(endpoint, {
        method: 'POST',
        body: formData,
        ...(signal ? { signal } : {}),
      });
    }

    const url = `${API_BASE_URL}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;
    const sendXhr = (allowRetry) =>
      new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open('POST', url, true);
        xhr.withCredentials = true;

        const onAbortSignal = () => xhr.abort();
        if (signal) {
          if (signal.aborted) {
            const abortErr = new DOMException('Upload cancelled', 'AbortError');
            reject(abortErr);
            return;
          }
          signal.addEventListener('abort', onAbortSignal, { once: true });
        }

        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable && ev.total > 0) {
            onProgress(Math.round((ev.loaded / ev.total) * 100));
          }
        };

        xhr.onabort = () => {
          if (signal) signal.removeEventListener('abort', onAbortSignal);
          reject(new DOMException('Upload cancelled', 'AbortError'));
        };

        xhr.onerror = () => {
          if (signal) signal.removeEventListener('abort', onAbortSignal);
          reject(
            new ApiError(
              'Cannot connect to Vitanex AI Backend. Please verify the FastAPI server is running.',
              0
            )
          );
        };

        xhr.onload = async () => {
          if (signal) signal.removeEventListener('abort', onAbortSignal);

          if (xhr.status === 401 && allowRetry) {
            const refreshStatus = await attemptSessionRefresh();
            if (refreshStatus === 'ok') {
              sendXhr(false).then(resolve, reject);
              return;
            }
            if (refreshStatus === 'unauthenticated') {
              window.dispatchEvent(new CustomEvent('vitanex:unauthorized'));
            }
          }

          let parsed = null;
          try {
            parsed = xhr.responseText ? JSON.parse(xhr.responseText) : null;
          } catch {
            parsed = xhr.responseText ? { raw: xhr.responseText } : null;
          }

          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(parsed);
            return;
          }

          let msg = `HTTP ${xhr.status}: Upload failed`;
          if (Array.isArray(parsed?.detail) && parsed.detail.length > 0) {
            msg = parsed.detail
              .map((i) => (i?.msg || 'Invalid input').replace(/^Value error,\s*/i, ''))
              .join('; ');
          } else if (typeof parsed?.detail === 'string' && parsed.detail.trim()) {
            msg = parsed.detail;
          } else if (typeof parsed?.message === 'string' && parsed.message.trim()) {
            msg = parsed.message;
          }
          reject(new ApiError(msg, xhr.status, parsed));
        };

        xhr.send(formData);
      });

    return sendXhr(true);
  },
};

/* ========================================================================== */
/*                         FEATURE-SPECIFIC API CLIENTS                       */
/* ========================================================================== */

export const healthAPI = {
  check: () => api.get('/api/health'),
};

export const authAPI = {
  signup: (payload) => api.post('/api/auth/signup', payload),
  login: (payload) => api.post('/api/auth/login', payload),
  logout: () => api.post('/api/auth/logout'),
  me: () => api.get('/api/auth/me'),
  refresh: () => api.post('/api/auth/refresh'),
  forgotPassword: (email) => api.post('/api/auth/forgot-password', { email }),
};

export const profileAPI = {
  getMe: () => api.get('/api/profile/me'),
  getStatus: () => api.get('/api/profile/status'),
  create: (profileData) => api.post('/api/profile', profileData),
  setup: (profileData) => api.post('/api/profile/setup', profileData),
  updateMe: (profileData) => api.put('/api/profile/me', profileData),
};

export const healthProfileAPI = {
  get: () => api.get('/api/health-profile'),
  create: (profileData) => api.post('/api/health-profile', profileData),
  update: (profileId, profileData) => api.put(`/api/health-profile/${profileId}`, profileData),
};

export const dashboardAPI = {
  getSummary: (dateStr) => api.get('/api/dashboard/summary', dateStr ? { date: dateStr } : null),
  getOverview: (dateStr, days = 7, timezone = undefined) =>
    api.get('/api/dashboard/overview', {
      ...(dateStr ? { date: dateStr } : {}),
      days,
      ...(timezone ? { timezone } : {}),
    }),
  getNutritionComparison: (dateStr, timezone = undefined) =>
    api.get('/api/dashboard/nutrition-comparison', {
      ...(dateStr ? { date: dateStr } : {}),
      ...(timezone ? { timezone } : {}),
    }),
};

export const symptomAssessmentAPI = {
  submit: (assessmentData) => api.post('/api/symptom-assessments', assessmentData),
  list: () => api.get('/api/symptom-assessments'),
  getById: (id) => api.get(`/api/symptom-assessments/${id}`),
  delete: (id) => api.delete(`/api/symptom-assessments/${id}`),
};

export const foodsAPI = {
  search: (q, source = 'all', limit = 10, signalOrOptions = undefined) => {
    const opts =
      signalOrOptions && typeof AbortSignal !== 'undefined' && signalOrOptions instanceof AbortSignal
        ? { signal: signalOrOptions }
        : signalOrOptions || {};
    const params = { q, source, limit };
    if (opts.respectProfile) {
      params.respect_profile = true;
    }
    return api.get('/api/foods/search', params, opts.signal ? { signal: opts.signal } : {});
  },
  getDetails: (foodId) => api.get(`/api/foods/${encodeURIComponent(foodId)}`),
};

export const foodDiaryAPI = {
  getDaily: (dateStr) => api.get('/api/food-diary', dateStr ? { date: dateStr } : null),
  getSummary: (dateStr) => api.get('/api/food-diary/summary', dateStr ? { date: dateStr } : null),
  addEntry: (entryData) => api.post('/api/food-diary', entryData),
  updateEntry: (id, entryData) => api.put(`/api/food-diary/${id}`, entryData),
  deleteEntry: (id) => api.delete(`/api/food-diary/${id}`),
  getPlannedMeals: (dateStr, timezone = undefined) =>
    api.get('/api/food-diary/planned-meals', {
      ...(dateStr ? { date: dateStr } : {}),
      ...(timezone ? { timezone } : {}),
    }),
  consumePlannedMeal: (occurrenceId, payload = {}) =>
    api.post(
      `/api/food-diary/planned-meals/${encodeURIComponent(occurrenceId)}/consume`,
      payload
    ),
  skipPlannedMeal: (occurrenceId) =>
    api.post(`/api/food-diary/planned-meals/${encodeURIComponent(occurrenceId)}/skip`),
  getPlannedMealAlternatives: (occurrenceId) =>
    api.get(
      `/api/food-diary/planned-meals/${encodeURIComponent(occurrenceId)}/alternatives`
    ),
  modifyPlannedMeal: (occurrenceId, payload) =>
    api.patch(
      `/api/food-diary/planned-meals/${encodeURIComponent(occurrenceId)}`,
      payload
    ),
};

export const bloodReportsAPI = {
  list: () => api.get('/api/blood-reports'),
  uploadFile: (file, options = {}) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.upload('/api/blood-reports/upload', formData, options);
  },
  create: (reportData) => api.post('/api/blood-reports', reportData),
  update: (id, reportData) => api.put(`/api/blood-reports/${id}`, reportData),
  getById: (id) => api.get(`/api/blood-reports/${id}`),
  delete: (id) => api.delete(`/api/blood-reports/${id}`),
  getFileUrl: (path) => api.get('/api/blood-reports/file-url', { path }),
};

export const recommendationsAPI = {
  get: () => api.get('/api/recommendations'),
  generate: (payload = {}) => api.post('/api/recommendations/generate', payload),
  getLatest: () => api.get('/api/recommendations/latest'),
  getHistory: () => api.get('/api/recommendations/history'),
  getFoods: (params = {}) => api.get('/api/recommendations/foods', params),
};

export const mealPlansAPI = {
  generate: (payload = {}) => api.post('/api/meal-plans/generate', payload),
  getLatest: () => api.get('/api/meal-plans/latest'),
  getActive: (dateStr = undefined, timezone = undefined) =>
    api.get('/api/meal-plans/active', {
      ...(dateStr ? { date: dateStr } : {}),
      ...(timezone ? { timezone } : {}),
    }),
  activate: (planId, payload = {}) =>
    api.post(`/api/meal-plans/${encodeURIComponent(planId)}/activate`, payload),
  deactivate: (planId) =>
    api.post(`/api/meal-plans/${encodeURIComponent(planId)}/deactivate`),
  listHistory: () => api.get('/api/meal-plans/history'),
  getById: (planId) => api.get(`/api/meal-plans/${encodeURIComponent(planId)}`),
  getAlternatives: (planId, mealItemId) =>
    api.get(
      `/api/meal-plans/${encodeURIComponent(planId)}/meals/${encodeURIComponent(mealItemId)}/alternatives`
    ),
  replaceMeal: (planId, payload) =>
    api.post(`/api/meal-plans/${encodeURIComponent(planId)}/replace-meal`, payload),
  updateMealIngredients: (planId, mealItemId, payload) =>
    api.patch(
      `/api/meal-plans/${encodeURIComponent(planId)}/meals/${encodeURIComponent(mealItemId)}`,
      payload
    ),
  regenerateDay: (planId, dayNumber) =>
    api.post(`/api/meal-plans/${encodeURIComponent(planId)}/regenerate-day`, {
      day_number: dayNumber,
    }),
  completeMeal: (planId, payload) =>
    api.post(`/api/meal-plans/${encodeURIComponent(planId)}/complete-meal`, payload),
};

export const recipesAPI = {
  search: (query = '', includeExternal = true) =>
    api.get('/api/recipes/search', { query, include_external: includeExternal }),
  getDetails: (dishName, preferExternal = false) =>
    api.get('/api/recipes/details', { dish_name: dishName, prefer_external: preferExternal }),
};

export const progressAPI = {
  createBaseline: (payload = {}) => api.post('/api/progress/baseline', payload),
  recordSnapshot: (payload = {}) => api.post('/api/progress/snapshot', payload),
  getSummary: () => api.get('/api/progress/summary'),
  getTimeline: () => api.get('/api/progress/timeline'),
  getMilestones: () => api.get('/api/progress/milestones'),
};

export const deficiencyAPI = {
  getReadiness: (dateStr, lookbackDays = 1) =>
    api.get('/api/deficiency/readiness', {
      ...(dateStr ? { diary_date: dateStr } : {}),
      lookback_days: lookbackDays,
    }),
  predict: (payload = {}) => api.post('/api/deficiency/predict', payload),
  listResults: () => api.get('/api/deficiency/results'),
  getResult: (resultId) => api.get(`/api/deficiency/results/${encodeURIComponent(resultId)}`),
  getExplanations: (resultId) =>
    api.get(`/api/deficiency/explanations/${encodeURIComponent(resultId)}`),
  updateBloodEvidence: (payload) => api.post('/api/deficiency/update-blood-evidence', payload),
};

export default api;
