import React, { useState } from 'react';
import { CloudCog, ShieldCheck, ArrowRight, AlertCircle } from 'lucide-react';

import { useAuth } from '../contexts/AuthContext';

export const LoginPage: React.FC<{ onBypassDev?: () => void }> = ({ onBypassDev }) => {
  const { loginWithGoogle, error: authError } = useAuth();
  const [signingIn, setSigningIn] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSignIn = async () => {
    setSigningIn(true);
    setLocalError(null);
    try {
      await loginWithGoogle();
    } catch (err: any) {
      console.error(err);
      setLocalError(err.message || 'Google Sign-In was cancelled or failed.');
    } finally {
      setSigningIn(false);
    }
  };

  const displayError = localError || authError;

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      backgroundColor: 'var(--bg-app)',
      backgroundImage: 'radial-gradient(circle at 10% 20%, rgba(59, 130, 246, 0.08) 0%, transparent 40%), radial-gradient(circle at 90% 80%, rgba(6, 182, 212, 0.08) 0%, transparent 40%)',
      fontFamily: 'var(--font-sans)',
      padding: '24px',
      position: 'relative',
      overflow: 'hidden'
    }}>
      <style>{`
        @keyframes float-slow {
          0%, 100% { transform: translateY(0px) scale(1); }
          50% { transform: translateY(-10px) scale(1.05); }
        }
        @keyframes pulse-slow {
          0%, 100% { opacity: 0.5; }
          50% { opacity: 0.8; }
        }
        .bg-glow-1 {
          position: absolute;
          width: 400px;
          height: 400px;
          border-radius: 50%;
          background: radial-gradient(circle, rgba(59, 130, 246, 0.12) 0%, transparent 70%);
          top: -100px;
          left: -100px;
          animation: float-slow 8s infinite ease-in-out;
          pointer-events: none;
        }
        .bg-glow-2 {
          position: absolute;
          width: 500px;
          height: 500px;
          border-radius: 50%;
          background: radial-gradient(circle, rgba(6, 182, 212, 0.1) 0%, transparent 70%);
          bottom: -150px;
          right: -100px;
          animation: float-slow 10s infinite ease-in-out reverse;
          pointer-events: none;
        }
        .glass-card {
          width: 100%;
          max-width: 460px;
          background-color: #ffffff;
          border: 1.5px solid #cbd5e1;
          border-radius: var(--radius-lg);
          padding: 48px 40px;
          box-shadow: 0 20px 45px -12px rgba(15, 23, 42, 0.08), 0 4px 12px rgba(15, 23, 42, 0.04);
          display: flex;
          flex-direction: column;
          align-items: center;
          position: relative;
          z-index: 10;
        }
        .brand-logo-container {
          width: 64px;
          height: 64px;
          border-radius: 16px;
          background: linear-gradient(135deg, #6366f1, #8b5cf6);
          display: flex;
          align-items: center;
          justify-content: center;
          color: #ffffff;
          margin-bottom: 22px;
          box-shadow: 0 6px 20px rgba(99, 102, 241, 0.35);
        }
        .brand-title {
          font-size: 26px;
          font-weight: 800;
          letter-spacing: -0.03em;
          margin-bottom: 12px;
          color: #0f172a;
          text-align: center;
        }
        .brand-subtitle {
          color: #475569;
          font-size: 14px;
          line-height: 1.55;
          text-align: center;
          margin-bottom: 36px;
          max-width: 340px;
        }
        .google-btn {
          width: 100%;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 12px;
          background-color: #0f172a;
          color: #ffffff;
          border: 1.5px solid #0f172a;
          border-radius: var(--radius-md);
          padding: 14px 20px;
          font-size: 15px;
          font-weight: 700;
          cursor: pointer;
          transition: var(--transition-fast);
          box-shadow: 0 4px 14px rgba(15, 23, 42, 0.15);
        }
        .google-btn:hover:not(:disabled) {
          transform: translateY(-2px);
          box-shadow: 0 6px 20px rgba(15, 23, 42, 0.25);
          background-color: #1e293b;
          border-color: #1e293b;
        }
        .google-btn:active:not(:disabled) {
          transform: translateY(0px);
        }
        .google-btn:disabled {
          opacity: 0.5;
          cursor: not-allowed;
        }
        .security-banner {
          margin-top: 32px;
          padding-top: 24px;
          border-top: 1px solid #e2e8f0;
          width: 100%;
          display: flex;
          align-items: flex-start;
          gap: 10px;
          color: #64748b;
          text-align: left;
        }
        .security-text {
          font-size: 11.5px;
          line-height: 1.45;
          color: #64748b;
        }
        .security-text strong {
          color: #0f172a;
        }
        .error-alert {
          width: 100%;
          background-color: rgba(239, 68, 68, 0.08);
          border: 1px solid rgba(239, 68, 68, 0.2);
          border-radius: var(--radius-sm);
          padding: 12px 16px;
          margin-bottom: 24px;
          display: flex;
          align-items: center;
          gap: 10px;
          color: #ef4444;
          font-size: 13px;
        }
      `}</style>

      {/* Decorative Blur Backdrops */}
      <div className="bg-glow-1"></div>
      <div className="bg-glow-2"></div>

      {/* Core Card */}
      <div className="glass-card">
        <div className="brand-logo-container">
          <CloudCog size={36} />
        </div>
        
        <h1 className="brand-title">
          Cloud<span style={{ color: '#4f46e5' }}>Optimizer</span>
        </h1>
        <p className="brand-subtitle">
          AI-Driven Cloud Cost Intelligence & Autonomous ROI Optimization Platform
        </p>

        {displayError && (
          <div className="error-alert">
            <AlertCircle size={16} style={{ flexShrink: 0 }} />
            <span>{displayError}</span>
          </div>
        )}

        <button 
          className="google-btn" 
          onClick={handleSignIn}
          disabled={signingIn}
        >
          <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" style={{ flexShrink: 0 }}>
            <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
            <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
            <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" fill="#FBBC05"/>
            <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
          </svg>
          <span>{signingIn ? 'Connecting...' : 'Continue with Google'}</span>
          <ArrowRight size={16} style={{ marginLeft: 'auto' }} />
        </button>

        {onBypassDev && (
          <button
            onClick={onBypassDev}
            style={{
              width: '100%',
              marginTop: '12px',
              backgroundColor: '#f8fafc',
              border: '1.5px solid #cbd5e1',
              color: '#475569',
              borderRadius: 'var(--radius-md)',
              padding: '11px 16px',
              fontSize: '13px',
              fontWeight: 700,
              cursor: 'pointer',
              transition: 'var(--transition-fast)'
            }}
            className="btn-dev-preview"
          >
            Preview Platform (Local Dev Mode)
          </button>
        )}

        <div className="security-banner">
          <ShieldCheck size={16} style={{ color: 'var(--success)', flexShrink: 0, marginTop: '2px' }} />
          <div className="security-text">
            <strong>Enterprise Access Control</strong><br />
            Sign-in is protected by industry-grade OAuth 2.0. Access is restricted to pre-registered cloud operators and engineers.
          </div>
        </div>
      </div>
    </div>
  );
};
