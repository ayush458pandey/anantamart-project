import axios from 'axios';
import { getAccessToken, setAccessToken, clearAccessToken } from '../context/tokenStorage';

// ---------------------------------------------------------------------------
// API Base URL — Single source of truth
// Uses VITE_API_URL env var with production fallback
// ---------------------------------------------------------------------------
const DEFAULT_API_BASE_URL = 'https://api.ananta-mart.in/api';

// The Cloudflare Worker proxy (anantamart-hybrid.*.workers.dev) intermittently
// closes connections mid-request, which surfaced as "Connection Error" and as
// half-loaded catalogues. It is a pure pass-through, so talk to the API
// directly and ignore any VITE_API_URL that still points at the worker.
const isWorkerProxy = (url) => /\.workers\.dev(\/|$)/i.test(url || '');

const configuredApiBaseUrl = import.meta.env.VITE_API_URL;

const API_BASE_URL =
  configuredApiBaseUrl && !isWorkerProxy(configuredApiBaseUrl)
    ? configuredApiBaseUrl
    : DEFAULT_API_BASE_URL;

const axiosInstance = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
  withCredentials: true,
});

// Flag to prevent multiple simultaneous refresh attempts
let isRefreshing = false;
let failedQueue = [];

// A session can only exist if the user signed in during this tab (access token
// in memory) or a previous visit left the cached user behind. The refresh token
// itself is an HttpOnly cookie we cannot read, so this is a hint, not proof —
// but when it is false there is nothing to refresh and the request can fail
// quietly instead of firing a guaranteed-401 round trip.
const hasSessionHint = () => Boolean(getAccessToken() || localStorage.getItem('user'));

const processQueue = (error, token = null) => {
  failedQueue.forEach(prom => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token);
    }
  });
  failedQueue = [];
};

// Request interceptor — attach the in-memory access token
axiosInstance.interceptors.request.use(
  (config) => {
    const token = getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    
    // Prevent browser/proxy caching for GET requests
    // NOTE: Only use a query param (does NOT trigger CORS preflight).
    // Do NOT add custom headers like Cache-Control/Pragma here — they
    // trigger a preflight OPTIONS request that the backend CORS config
    // does not allow, causing "Network Error".
    if (config.method === 'get') {
      config.params = {
        ...config.params,
        _t: Date.now(),
      };
    }
    
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor — auto-refresh token on 401
axiosInstance.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;

    // Only attempt refresh for 401 errors on non-auth endpoints
    if (
      error.response?.status === 401 &&
      !originalRequest._retry &&
      !originalRequest.url?.includes('/login') &&
      !originalRequest.url?.includes('/register') &&
      !originalRequest.url?.includes('/token/refresh')
    ) {
      // Anonymous visitors have no session to restore. Without this check every
      // cold page load fires /user/me/ -> 401 -> /token/refresh/ -> 401, which
      // fills the console with two failed requests for no reason.
      if (!hasSessionHint()) {
        return Promise.reject(error);
      }

      if (isRefreshing) {
        // Queue requests while refreshing
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then(token => {
          originalRequest.headers.Authorization = `Bearer ${token}`;
          return axiosInstance(originalRequest);
        }).catch(err => Promise.reject(err));
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        // No body: the refresh token is an HttpOnly cookie the browser sends
        // automatically. Nothing here is readable by page scripts.
        const { data } = await axios.post(
          `${API_BASE_URL}/user/token/refresh/`,
          {},
          { withCredentials: true }
        );

        const newAccessToken = data.access;
        setAccessToken(newAccessToken);

        // Update default header
        axiosInstance.defaults.headers.common['Authorization'] = `Bearer ${newAccessToken}`;

        // Process queued requests
        processQueue(null, newAccessToken);

        // Retry original request
        originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
        return axiosInstance(originalRequest);
      } catch (refreshError) {
        processQueue(refreshError, null);

        // Refresh failed — the cookie is gone or was rejected. Drop the session.
        clearAccessToken();
        localStorage.removeItem('user');
        // A session probe (see AuthContext) must be allowed to fail quietly:
        // redirecting here would bounce every anonymous visitor to /login.
        if (!originalRequest.skipAuthRedirect) {
          window.location.href = '/login';
        }
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);

export default axiosInstance;