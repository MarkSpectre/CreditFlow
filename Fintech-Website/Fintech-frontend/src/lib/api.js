import axios from 'axios';

// Single shared Axios instance used by the whole app.
// Base URL comes from VITE_API_BASE_URL, falling back to the local backend.
const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// The access token is kept in memory only (never in localStorage).
let accessToken = null;
let onAuthFailure = null;

export const setAccessToken = (token) => {
  accessToken = token || null;
};

export const getAccessToken = () => accessToken;

// AuthContext registers a handler that clears state and redirects to the
// correct login page when the session can no longer be refreshed.
export const setAuthFailureHandler = (handler) => {
  onAuthFailure = handler;
};

const api = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  headers: { 'X-Requested-With': 'XMLHttpRequest' },
});

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

// Single in-flight refresh shared by all concurrent 401s.
let refreshPromise = null;

export const refreshSession = () => {
  if (!refreshPromise) {
    refreshPromise = api
      .post('/api/auth/refresh/')
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
};

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const config = error.config;
    const status = error.response?.status;

    if (
      !config ||
      status !== 401 ||
      config._retry ||
      // Login/signup 401s are credential errors, not expired sessions.
      // Refreshing here would fire onAuthFailure and bounce the user to
      // the business-owner login page instead of showing the real error.
      (config.url || '').startsWith('/api/auth/')
    ) {
      return Promise.reject(error);
    }

    config._retry = true;
    try {
      const { data } = await refreshSession();
      setAccessToken(data.access);
      config.headers = { ...(config.headers || {}), Authorization: `Bearer ${data.access}` };
      return api(config);
    } catch (refreshError) {
      setAccessToken(null);
      if (onAuthFailure) onAuthFailure();
      return Promise.reject(refreshError);
    }
  }
);

export default api;
