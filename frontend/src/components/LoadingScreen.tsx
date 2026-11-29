import React from 'react';
import { Flame } from 'lucide-react';

export const LoadingScreen: React.FC = () => {
  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      minHeight: '100vh',
      backgroundColor: 'var(--bg-app)',
      color: 'var(--text-main)',
      fontFamily: 'var(--font-sans)',
      gap: '24px',
      padding: '24px',
      textAlign: 'center'
    }}>
      <style>{`
        @keyframes pulse-glow {
          0%, 100% { 
            transform: scale(1); 
            filter: drop-shadow(0 0 2px rgba(59, 130, 246, 0.2)); 
          }
          50% { 
            transform: scale(1.08); 
            filter: drop-shadow(0 0 20px rgba(59, 130, 246, 0.6)); 
          }
        }
        @keyframes spin-slow {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
        .loading-logo {
          animation: pulse-glow 2.5s infinite ease-in-out;
          color: var(--primary);
        }
        .loading-spinner {
          width: 32px;
          height: 32px;
          border: 3px solid rgba(255, 255, 255, 0.04);
          border-top: 3px solid var(--primary);
          border-radius: 50%;
          animation: spin-slow 1s infinite linear;
        }
      `}</style>
      
      <div className="loading-logo">
        <Flame size={56} />
      </div>
      
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
        <h2 style={{ 
          fontSize: '18px', 
          fontWeight: 700, 
          letterSpacing: '-0.02em',
          color: 'var(--text-main)' 
        }}>
          Initializing CloudOptimizer
        </h2>
        <p style={{ 
          color: 'var(--text-muted)', 
          fontSize: '14px',
          maxWidth: '320px'
        }}>
          Verifying security certificates and establishing access permissions...
        </p>
      </div>
      
      <div className="loading-spinner"></div>
    </div>
  );
};
