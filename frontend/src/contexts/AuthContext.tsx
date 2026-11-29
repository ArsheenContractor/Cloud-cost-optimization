import React, { createContext, useContext, useState, useEffect } from 'react';
import { initializeApp, getApp, getApps } from 'firebase/app';
import { 
  getAuth, 
  signInWithPopup, 
  signOut, 
  GoogleAuthProvider, 
  onAuthStateChanged
} from 'firebase/auth';
import type { User as FirebaseUser } from 'firebase/auth';
import { API_BASE_URL } from '../config';

// Global variable to share the active token synchronously with the fetch interceptor
let globalAuthToken: string | null = null;

export const getActiveAuthToken = (): string | null => {
  return globalAuthToken;
};

export const clearActiveAuthToken = () => {
  globalAuthToken = null;
};

export interface UserProfile {
  email: string;
  role: string;
  status: string;
  uid?: string;
  is_aws_authorized?: boolean;
  active_workspace_id?: string;
}

interface AuthContextType {
  user: FirebaseUser | null;
  profile: UserProfile | null;
  loading: boolean;
  error: string | null;
  isAuthorized: boolean;
  loginWithGoogle: () => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  isFirebaseConfigured: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

// Firebase configuration using Vite environment variables
const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID
};

// Check if Firebase configuration has been customized by the user
const checkIsFirebaseConfigured = (): boolean => {
  return !!(
    firebaseConfig.apiKey && 
    firebaseConfig.apiKey !== 'put-firebase-api-key-here' &&
    firebaseConfig.authDomain &&
    firebaseConfig.authDomain !== 'put-firebase-auth-domain-here'
  );
};

const isFirebaseConfigured = checkIsFirebaseConfigured();

// Initialize Firebase App conditionally
let app;
let auth: any = null;

if (isFirebaseConfigured) {
  try {
    app = getApps().length === 0 ? initializeApp(firebaseConfig) : getApp();
    auth = getAuth(app);
  } catch (err) {
    console.error('Firebase initialization error:', err);
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<FirebaseUser | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [isAuthorized, setIsAuthorized] = useState<boolean>(false);

  // Synchronize profile and credentials with backend
  const syncUserWithBackend = async (token: string) => {
    try {
      const response = await fetch(`${API_BASE_URL}/auth/me`, {
        headers: {
          'Authorization': `Bearer ${token}`
        }
      });

      if (response.ok) {
        const profileData: UserProfile = await response.json();
        setProfile(profileData);
        setIsAuthorized(true);
        setError(null);
      } else if (response.status === 403) {
        // Authenticated but not present/active in authorized_users table
        setProfile(null);
        setIsAuthorized(false);
      } else if (response.status === 401) {
        // Invalid or expired token
        setProfile(null);
        setIsAuthorized(false);
        setError('Session expired. Please log in again.');
      } else {
        // Other API errors (e.g. backend down)
        setProfile(null);
        setIsAuthorized(false);
        setError(`Backend authorization server error (${response.status})`);
      }
    } catch (err: any) {
      console.error('Failed to sync authentication with backend:', err);
      setProfile(null);
      setIsAuthorized(false);
      setError('Connection to authorization server failed. Is the backend running?');
    }
  };

  useEffect(() => {
    if (!isFirebaseConfigured || !auth) {
      setLoading(false);
      return;
    }

    const unsubscribe = onAuthStateChanged(auth, async (firebaseUser) => {
      setLoading(true);
      if (firebaseUser) {
        setUser(firebaseUser);
        try {
          // Retrieve ID token (force refresh if needed, but Firebase handles caching)
          const token = await firebaseUser.getIdToken();
          globalAuthToken = token;
          await syncUserWithBackend(token);
        } catch (err: any) {
          console.error('Failed to retrieve Firebase ID token:', err);
          setError('Failed to secure session credentials.');
          setUser(null);
          setProfile(null);
          setIsAuthorized(false);
          globalAuthToken = null;
        }
      } else {
        setUser(null);
        setProfile(null);
        setIsAuthorized(false);
        globalAuthToken = null;
        setError(null);
      }
      setLoading(false);
    });

    return () => unsubscribe();
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => {
      logout();
    };
    window.addEventListener('auth-unauthorized', handleUnauthorized);
    return () => window.removeEventListener('auth-unauthorized', handleUnauthorized);
  }, []);


  const loginWithGoogle = async () => {
    if (!isFirebaseConfigured || !auth) {
      setError('Firebase credentials are not configured. Please fill out frontend/.env and restart.');
      return;
    }
    setError(null);
    const provider = new GoogleAuthProvider();
    provider.setCustomParameters({ prompt: 'select_account' });
    try {
      const result = await signInWithPopup(auth, provider);
      const token = await result.user.getIdToken();
      globalAuthToken = token;
      setUser(result.user);
      setLoading(true);
      await syncUserWithBackend(token);
      setLoading(false);
    } catch (err: any) {
      console.error('Login error:', err);
      // Suppress standard popup closed errors, otherwise set error message
      if (err.code !== 'auth/popup-closed-by-user') {
        setError(err.message || 'Failed to authenticate via Google.');
      }
      throw err;
    }
  };

  const logout = async () => {
    if (!isFirebaseConfigured || !auth) {
      setUser(null);
      setProfile(null);
      setIsAuthorized(false);
      globalAuthToken = null;
      return;
    }
    try {
      await signOut(auth);
      setUser(null);
      setProfile(null);
      setIsAuthorized(false);
      globalAuthToken = null;
      setError(null);
    } catch (err: any) {
      console.error('Sign-out error:', err);
      setError('Failed to safely sign out from session.');
    }
  };

  const refreshProfile = async () => {
    if (globalAuthToken) {
      await syncUserWithBackend(globalAuthToken);
    } else if (user) {
      try {
        const token = await user.getIdToken();
        globalAuthToken = token;
        await syncUserWithBackend(token);
      } catch (e) {
        console.error('Failed to get token for profile refresh:', e);
      }
    }
  };

  return (
    <AuthContext.Provider value={{
      user,
      profile,
      loading,
      error,
      isAuthorized,
      loginWithGoogle,
      logout,
      refreshProfile,
      isFirebaseConfigured
    }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
