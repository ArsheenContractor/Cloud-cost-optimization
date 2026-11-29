import React, { useState, useEffect } from 'react';
import { useAuth } from './contexts/AuthContext';
import App from './App';
import { LoginPage } from './components/LoginPage';
import { LoadingScreen } from './components/LoadingScreen';
import { OnboardingFlow } from './components/OnboardingFlow';
import { AlertTriangle, RefreshCw } from 'lucide-react';

const AppWrapper: React.FC = () => {
  const { user, profile, loading, isAuthorized, isFirebaseConfigured } = useAuth();
  const [, setForceUpdate] = useState<number>(0);

  // Clear any legacy dev_bypass flag on mount to ensure real authentication flow runs
  useEffect(() => {
    localStorage.removeItem('dev_bypass');
  }, []);

  // 1. Loading state while session is being verified/fetched
  if (loading) {
    return <LoadingScreen />;
  }

  // 2. Help developer configure the local workspace environment if variables are missing
  if (!isFirebaseConfigured) {
    return (
      <div style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: 'var(--bg-app)',
        color: 'var(--text-main)',
        fontFamily: 'var(--font-sans)',
        padding: '24px',
        textAlign: 'center'
      }}>
        <div style={{
          width: '100%',
          maxWidth: '500px',
          backgroundColor: 'var(--bg-glass)',
          border: '1px dashed var(--warning)',
          borderRadius: 'var(--radius-lg)',
          padding: '40px',
          boxShadow: 'var(--shadow-premium)',
          backdropFilter: 'blur(16px)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: '20px'
        }}>
          <div style={{
            width: '56px',
            height: '56px',
            borderRadius: '50%',
            backgroundColor: 'var(--warning-glow)',
            color: 'var(--warning)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center'
          }}>
            <AlertTriangle size={28} />
          </div>
          <div>
            <h2 style={{ fontSize: '20px', fontWeight: 700, marginBottom: '8px', color: 'var(--text-main)' }}>
              Firebase Configuration Missing
            </h2>
            <p style={{ fontSize: '14px', color: 'var(--text-muted)', lineHeight: 1.5 }}>
              The client-side Firebase credentials have not been configured in the local workspace environment.
            </p>
          </div>
          
          <button 
            onClick={() => window.location.reload()}
            style={{
              width: '100%',
              padding: '10px 16px',
              backgroundColor: 'rgba(255,255,255,0.05)',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-md)',
              color: 'var(--text-main)',
              fontWeight: 600,
              fontSize: '13px',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px'
            }}
          >
            <RefreshCw size={14} />
            <span>Reload App</span>
          </button>
        </div>
      </div>
    );
  }

  // 3. User is not authenticated: redirect to LoginPage
  if (!user) {
    return <LoginPage />;
  }

  // Per-user onboarding & primary administrator identification
  const userEmail = user.email || '';
  const isPrimaryUser = userEmail.toLowerCase() === 'arsheencontractor26@gmail.com' || isAuthorized;
  const isUserOnboarded = userEmail 
    ? (localStorage.getItem(`finops_onboarded_${userEmail}`) === 'true' || Boolean(profile?.active_workspace_id))
    : (localStorage.getItem('finops_onboarded') === 'true');

  // 4. Primary administrator (arsheencontractor26@gmail.com) with completed setup enters the full Dashboard
  if (isPrimaryUser && isUserOnboarded) {
    return <App />;
  }

  // 5. For other Gmail accounts (and first-time setup), show normally the Workspace & AWS details flow
  return (
    <OnboardingFlow 
      onComplete={() => setForceUpdate((prev) => prev + 1)} 
    />
  );
};

export default AppWrapper;

