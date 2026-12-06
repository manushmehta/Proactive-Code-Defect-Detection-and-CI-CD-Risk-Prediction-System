// import axios from 'axios';

// // In dev: Vite proxy forwards /api/* → http://localhost:8000/api/*
// // In prod: requests go to same origin (backend serves frontend)
// const apiClient = axios.create({
//   baseURL: '/',
//   headers: {
//     'Content-Type': 'application/json',
//   },
//   withCredentials: true,
// });

// // Request interceptor: attach JWT token if present
// apiClient.interceptors.request.use(
//   (config) => {
//     const token = localStorage.getItem('token');
//     if (token) {
//       config.headers.Authorization = `Bearer ${token}`;
//     }
//     return config;
//   },
//   (error) => Promise.reject(error)
// );

// // Response interceptor: handle 401 unauthorized
// apiClient.interceptors.response.use(
//   (response) => response,
//   (error) => {
//     if (error.response && error.response.status === 401) {
//       localStorage.removeItem('token');
//       localStorage.removeItem('user');
//       // If not already on login or landing page, redirect
//       if (
//         window.location.pathname !== '/login' &&
//         window.location.pathname !== '/signup' &&
//         window.location.pathname !== '/'
//       ) {
//         window.location.href = '/login';
//       }
//     }
//     return Promise.reject(error);
//   }
// );

// // ─── Auth API ──────────────────────────────────────────────────────────────────
// export const signup = async (userData) => {
//   const response = await apiClient.post('/api/auth/signup', userData);
//   return response.data;
// };

// export const login = async (credentials) => {
//   const response = await apiClient.post('/api/auth/login', credentials);
//   return response.data;
// };

// export const logout = async () => {
//   try {
//     await apiClient.post('/api/auth/logout');
//   } finally {
//     localStorage.removeItem('token');
//     localStorage.removeItem('user');
//   }
// };

// export const getMe = async () => {
//   const response = await apiClient.get('/api/auth/me');
//   return response.data;
// };

// export const verifyToken = async () => {
//   const response = await apiClient.get('/api/auth/verify');
//   return response.data;
// };

// // ─── Projects API ──────────────────────────────────────────────────────────────
// export const createProject = async (projectData) => {
//   const response = await apiClient.post('/api/projects/', projectData);
//   return response.data;
// };

// export const getProjects = async () => {
//   const response = await apiClient.get('/api/projects/');
//   return response.data;
// };

// export const getProject = async (projectId) => {
//   const response = await apiClient.get(`/api/projects/${projectId}`);
//   return response.data;
// };

// export const uploadZipProject = async (projectName, file) => {
//   const formData = new FormData();
//   formData.append('file', file);

//   const response = await apiClient.post('/api/projects/upload-zip', formData, {
//     params: { project_name: projectName },
//     headers: {
//       'Content-Type': 'multipart/form-data',
//     },
//   });
//   return response.data;
// };

// // ─── Analysis API ──────────────────────────────────────────────────────────────
// export const startAnalysis = async (data) => {
//   const response = await apiClient.post('/api/analysis/start', data);
//   return response.data;
// };

// export const getAnalysisStatus = async (runId) => {
//   const response = await apiClient.get(`/api/analysis/status/${runId}`);
//   return response.data;
// };

// export const getAnalysisReport = async (runId) => {
//   const response = await apiClient.get(`/api/analysis/report/${runId}`);
//   return response.data;
// };

// export const getAnalysisHistory = async (params = {}) => {
//   const response = await apiClient.get('/api/analysis/history', { params });
//   return response.data;
// };

// export const getLLMStatus = async () => {
//   const response = await apiClient.get('/api/analysis/llm-status');
//   return response.data;
// };

// /**
//  * Generate a SHAP-informed LLM auto-fix suggestion.
//  * Novel contribution: embeds SHAP feature attributions into the LLM prompt
//  * for risk-aware, prioritized code fix generation.
//  */
// export const generateAutoFix = async (payload) => {
//   const response = await apiClient.post('/api/analysis/autofix', payload);
//   return response.data;
// };

// export default apiClient;

// // Request interceptor: attach JWT token if present
// apiClient.interceptors.request.use(
//   (config) => {
//     const token = localStorage.getItem('token');
//     if (token) {
//       config.headers.Authorization = `Bearer ${token}`;
//     }
//     return config;
//   },
//   (error) => Promise.reject(error)
// );

// // Response interceptor: handle 401 unauthorized
// apiClient.interceptors.response.use(
//   (response) => response,
//   (error) => {
//     if (error.response && error.response.status === 401) {
//       localStorage.removeItem('token');
//       localStorage.removeItem('user');
//       // If not already on login or landing page, redirect
//       if (
//         window.location.pathname !== '/login' &&
//         window.location.pathname !== '/signup' &&
//         window.location.pathname !== '/'
//       ) {
//         window.location.href = '/login';
//       }
//     }
//     return Promise.reject(error);
//   }
// );

// // ─── Auth API ──────────────────────────────────────────────────────────────────
// export const signup = async (userData) => {
//   const response = await apiClient.post('/api/auth/signup', userData);
//   return response.data;
// };

// export const login = async (credentials) => {
//   const response = await apiClient.post('/api/auth/login', credentials);
//   return response.data;
// };

// export const logout = async () => {
//   try {
//     await apiClient.post('/api/auth/logout');
//   } finally {
//     localStorage.removeItem('token');
//     localStorage.removeItem('user');
//   }
// };

// export const getMe = async () => {
//   const response = await apiClient.get('/api/auth/me');
//   return response.data;
// };

// export const verifyToken = async () => {
//   const response = await apiClient.get('/api/auth/verify');
//   return response.data;
// };

// // ─── Projects API ──────────────────────────────────────────────────────────────
// export const createProject = async (projectData) => {
//   const response = await apiClient.post('/api/projects/', projectData);
//   return response.data;
// };

// export const getProjects = async () => {
//   const response = await apiClient.get('/api/projects/');
//   return response.data;
// };

// export const getProject = async (projectId) => {
//   const response = await apiClient.get(`/api/projects/${projectId}`);
//   return response.data;
// };

// export const uploadZipProject = async (projectName, file) => {
//   const formData = new FormData();
//   formData.append('file', file);

//   const response = await apiClient.post('/api/projects/upload-zip', formData, {
//     params: { project_name: projectName },
//     headers: {
//       'Content-Type': 'multipart/form-data',
//     },
//   });
//   return response.data;
// };

// // ─── Analysis API ──────────────────────────────────────────────────────────────
// export const startAnalysis = async (data) => {
//   const response = await apiClient.post('/api/analysis/start', data);
//   return response.data;
// };

// export const getAnalysisStatus = async (runId) => {
//   const response = await apiClient.get(`/api/analysis/status/${runId}`);
//   return response.data;
// };

// export const getAnalysisReport = async (runId) => {
//   const response = await apiClient.get(`/api/analysis/report/${runId}`);
//   return response.data;
// };

// export const getAnalysisHistory = async (params = {}) => {
//   const response = await apiClient.get('/api/analysis/history', { params });
//   return response.data;
// };

// export const getLLMStatus = async () => {
//   const response = await apiClient.get('/api/analysis/llm-status');
//   return response.data;
// };

// /**
//  * Generate a SHAP-informed LLM auto-fix suggestion.
//  * Novel contribution: embeds SHAP feature attributions into the LLM prompt
//  * for risk-aware, prioritized code fix generation.
//  */
// export const generateAutoFix = async (payload) => {
//   const response = await apiClient.post('/api/analysis/autofix', payload);
//   return response.data;
// };

// export default apiClient;
import axios from 'axios';

// In development, Vite proxies /api/* to the backend (or uses VITE_API_URL).
// In split production (Vercel + Render), VITE_API_URL points to the Render backend URL.
// In same-origin production, it falls back to '/'.
const rawApiUrl = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '').replace(/\/api$/, '');
const baseURL = rawApiUrl || '/';

const apiClient = axios.create({
  baseURL,
  withCredentials: true,
});

// ─── Request Interceptor: Attach JWT Token ────────────────────────────────────
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    // Ensure FormData is never overridden by a JSON Content-Type header
    if (config.data instanceof FormData) {
      if (typeof config.headers.setContentType === 'function') {
        config.headers.setContentType(undefined);
      } else if (typeof config.headers.delete === 'function') {
        config.headers.delete('Content-Type');
      } else {
        delete config.headers['Content-Type'];
      }
    }

    return config;
  },
  (error) => Promise.reject(error)
);

/**
 * Safely extract a displayable string from an Axios / FastAPI error response.
 * Prevents React "Objects are not valid as a React child" crashes on 422 arrays.
 */
export const extractApiError = (err, fallback = 'An unexpected error occurred.') => {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d) => (typeof d === 'string' ? d : d?.msg || JSON.stringify(d)))
      .join('; ');
  }
  if (detail && typeof detail === 'object') {
    return detail.msg || detail.message || JSON.stringify(detail);
  }
  const errField = err?.response?.data?.error;
  if (typeof errField === 'string' && errField.trim()) return errField;
  if (typeof err?.response?.data === 'string' && err.response.data.trim()) {
    return err.response.data;
  }
  if (typeof err?.message === 'string' && err.message.trim()) return err.message;
  return fallback;
};

/**
 * Format an ISO timestamp (treating timezone-naive strings as UTC) in India Standard Time (IST).
 */
export const formatISTDate = (value, dateOnly = false) => {
  if (!value) return '—';
  let str = String(value).trim();
  if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(str) && !/[Z+\-]\d{2}:?\d{2}$|Z$/i.test(str)) {
    str = `${str}Z`;
  }
  const date = new Date(str);
  if (Number.isNaN(date.getTime())) return String(value);

  const options = dateOnly
    ? { timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short', year: 'numeric' }
    : {
        timeZone: 'Asia/Kolkata',
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: true,
      };
  return `${date.toLocaleString('en-IN', options)}${dateOnly ? '' : ' IST'}`;
};

// ─── Response Interceptor: Handle Unauthorized Requests ───────────────────────
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');

      const publicPaths = ['/', '/login', '/signup'];

      if (!publicPaths.includes(window.location.pathname)) {
        window.location.href = '/login';
      }
    }

    return Promise.reject(error);
  }
);

// ─── Auth API ─────────────────────────────────────────────────────────────────

export const signup = async (userData) => {
  const response = await apiClient.post('/api/auth/signup', userData);
  return response.data;
};

export const login = async (credentials) => {
  const response = await apiClient.post('/api/auth/login', credentials);
  return response.data;
};

export const logout = async () => {
  try {
    await apiClient.post('/api/auth/logout');
  } finally {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
  }
};

export const getMe = async () => {
  const response = await apiClient.get('/api/auth/me');
  return response.data;
};

export const verifyToken = async () => {
  const response = await apiClient.get('/api/auth/verify');
  return response.data;
};

// ─── Projects API ─────────────────────────────────────────────────────────────

export const createProject = async (projectData) => {
  const response = await apiClient.post('/api/projects/', projectData);
  return response.data;
};

export const getProjects = async () => {
  const response = await apiClient.get('/api/projects/');
  return response.data;
};

export const getProject = async (projectId) => {
  const response = await apiClient.get(`/api/projects/${projectId}`);
  return response.data;
};

export const uploadZipProject = async (projectName, file) => {
  const formData = new FormData();
  formData.append('file', file);

  const response = await apiClient.post(
    '/api/projects/upload-zip',
    formData,
    {
      params: {
        project_name: projectName,
      },
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  );

  return response.data;
};

// ─── Analysis API ─────────────────────────────────────────────────────────────

export const startAnalysis = async (data) => {
  const response = await apiClient.post('/api/analysis/start', data);
  return response.data;
};

export const getAnalysisStatus = async (runId) => {
  const response = await apiClient.get(
    `/api/analysis/status/${runId}`,
    { timeout: 30000 }
  );
  return response.data;
};

export const getAnalysisReport = async (runId) => {
  const response = await apiClient.get(
    `/api/analysis/report/${runId}`,
    { timeout: 90000 }
  );
  return response.data;
};

export const getAnalysisHistory = async (params = {}) => {
  const response = await apiClient.get('/api/analysis/history', {
    params,
  });
  return response.data;
};

export const getLLMStatus = async () => {
  const response = await apiClient.get('/api/analysis/llm-status');
  return response.data;
};

/**
 * Generate a SHAP-informed LLM auto-fix suggestion.
 * Sends the payload to the backend, which handles the SHAP-informed
 * risk analysis and LLM suggestion generation.
 */
export const generateAutoFix = async (payload) => {
  const response = await apiClient.post(
    '/api/analysis/autofix',
    payload
  );
  return response.data;
};

/**
 * One-Click Patch Committer:
 * Push an AI-generated fix directly to GitHub, creating a branch,
 * committing the change, and opening a Pull Request.
 */
export const pushFixToGitHub = async (payload) => {
  const response = await apiClient.post(
    '/api/analysis/github-push',
    payload
  );
  return response.data;
};

/**
 * Batch One-Click Patch Committer:
 * Push multiple AI-generated fixes onto one branch and open a single Pull Request.
 */
export const pushBatchFixesToGitHub = async (payload) => {
  const response = await apiClient.post(
    '/api/analysis/github-push-batch',
    payload
  );
  return response.data;
};

// ─── Default Export ───────────────────────────────────────────────────────────

export default apiClient;
