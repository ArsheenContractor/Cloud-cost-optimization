import React from 'react';
import { ShieldAlert, LogOut, CheckCircle2 } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

interface AccessDeniedPageProps {
  title?: string;
  message?: string;
}

export const AccessDeniedPage: React.FC<AccessDeniedPageProps> = ({ title, message }) => {
  const { logout, user, error } = useAuth();

  const userEmail = user?.email || '';
  const configuredWorkspace = localStorage.getItem(`finops_workspace_name_${userEmail}`) || 
    localStorage.getItem('finops_workspace_name') || null;
  const configuredAwsAccount = localStorage.getItem(`finops_aws_account_id_${userEmail}`) || 
    localStorage.getItem('finops_aws_account_id') || null;

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      backgroundColor: 'var(--bg-app)',
      backgroundImage: 'radial-gradient(circle at 50% 50%, rgba(239, 68, 68, 0.05) 0%, transparent 50%)',
      fontFamily: 'var(--font-sans)',
      padding: '24px',
      position: 'relative',
      overflow: 'hidden'
    }}>
      <style>{`
        .denied-card {
          width: 100%;
          max-width: 480px;
          background-color: var(--bg-glass);
          backdrop-filter: blur(var(--blur-glass));
          -webkit-backdrop-filter: blur(var(--blur-glass));
          border: 1px solid rgba(239, 68, 68, 0.15);
          border-radius: var(--radius-lg);
          padding: 44px 36px;
          box-shadow: 0 12px 40px rgba(0, 0, 0, 0.5);
          display: flex;
          flex-direction: column;
          align-items: center;
          text-align: center;
        }
        .icon-container {
          width: 64px;
          height: 64px;
          border-radius: 50%;
          background: rgba(239, 68, 68, 0.08);
          border: 1px solid rgba(239, 68, 68, 0.2);
          display: flex;
          align-items: center;
          justify-content: center;
          color: #ef4444;
          margin-bottom: 20px;
          box-shadow: 0 0 16px rgba(239, 68, 68, 0.1);
        }
        .denied-title {
          font-size: 20px;
          font-weight: 800;
          letter-spacing: -0.02em;
          margin-bottom: 10px;
          color: var(--text-main);
        }
        .denied-message {
          color: var(--text-muted);
          font-size: 13px;
          line-height: 1.6;
          margin-bottom: 20px;
        }
        .user-badge {
          background-color: rgba(255, 255, 255, 0.03);
          border: 1px solid var(--border-subtle);
          border-radius: var(--radius-sm);
          padding: 8px 12px;
          font-family: var(--font-mono);
          font-size: 12px;
          color: var(--text-muted);
          margin-bottom: 20px;
          max-width: 100%;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .summary-box {
          width: 100%;
          background-color: rgba(255, 255, 255, 0.02);
          border: 1px solid var(--border-subtle);
          border-radius: var(--radius-sm);
          padding: 12px 16px;
          margin-bottom: 24px;
          text-align: left;
          font-size: 12px;
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .logout-btn {
          width: 100%;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 10px;
          background-color: rgba(239, 68, 68, 0.1);
          color: #ef4444;
          border: 1px solid rgba(239, 68, 68, 0.25);
          border-radius: var(--radius-md);
          padding: 12px 20px;
          font-size: 14px;
          font-weight: 600;
          cursor: pointer;
          transition: var(--transition-fast);
        }
        .logout-btn:hover {
          background-color: rgba(239, 68, 68, 0.2);
          transform: translateY(-1px);
        }
        .logout-btn:active {
          transform: translateY(0px);
        }
      `}</style>

      <div className="denied-card">
        <div className="icon-container">
          <ShieldAlert size={32} />
        </div>
        
        <h1 className="denied-title">
          {title || (error ? 'Authentication Error' : 'Access Restricted')}
        </h1>
        <p className="denied-message">
          {message || error || 'Your account is not authorized to access this platform. Dashboard access is reserved for designated administrators.'}
        </p>

        {user && user.email && (
          <div className="user-badge" title={user.email}>
            Signed in as: {user.email}
          </div>
        )}

        {configuredWorkspace && (
          <div className="summary-box">
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--success)', fontWeight: 600 }}>
              <CheckCircle2 size={14} />
              <span>Workspace & AWS Details Submitted</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)', marginTop: '4px' }}>
              <span>Workspace:</span>
              <span style={{ color: 'var(--text-main)', fontWeight: 500 }}>{configuredWorkspace}</span>
            </div>
            {configuredAwsAccount && (
              <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)' }}>
                <span>AWS Account ID:</span>
                <span style={{ color: 'var(--text-main)', fontFamily: 'var(--font-mono)' }}>{configuredAwsAccount}</span>
              </div>
            )}
          </div>
        )}

        <button className="logout-btn" onClick={logout}>
          <LogOut size={16} />
          <span>Sign Out / Switch Account</span>
        </button>
      </div>
    </div>
  );
};
