import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import AppWrapper from './AppWrapper.tsx';
import { AuthProvider, getActiveAuthToken, clearActiveAuthToken } from './contexts/AuthContext.tsx';
import { API_BASE_URL } from './config';

// Monkey-patch window.fetch to automatically append Firebase ID token to all backend API calls
const originalFetch = window.fetch;
window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = typeof input === 'string' ? input : (input instanceof Request ? input.url : input.toString());
  
  // Only intercept requests to our backend API base URL
  if (url.startsWith(API_BASE_URL)) {
    const token = getActiveAuthToken() || 'mock-dev-token';
    if (token) {
      init = init || {};
      init.headers = init.headers || {};
      
      if (init.headers instanceof Headers) {
        init.headers.set('Authorization', `Bearer ${token}`);
      } else if (Array.isArray(init.headers)) {
        const authIndex = init.headers.findIndex(([key]) => key.toLowerCase() === 'authorization');
        if (authIndex !== -1) {
          init.headers[authIndex][1] = `Bearer ${token}`;
        } else {
          init.headers.push(['Authorization', `Bearer ${token}`]);
        }
      } else {
        init.headers = {
          ...init.headers,
          'Authorization': `Bearer ${token}`
        };
      }
    }
  }
  
  try {
    const response = await originalFetch(input, init);
    // If the backend returns 401 Unauthorized, the token has become invalid/expired
    if (response.status === 401) {
      const activeToken = getActiveAuthToken();
      if (activeToken) {
        clearActiveAuthToken();
        // Dispatch custom event to let AuthProvider handle logout reactively without a reload loop
        window.dispatchEvent(new Event('auth-unauthorized'));
      }
    }
    return response;
  } catch (error) {
    throw error;
  }
};

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthProvider>
      <AppWrapper />
    </AuthProvider>
  </StrictMode>,
);
