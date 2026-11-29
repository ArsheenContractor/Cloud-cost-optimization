import React, { useState, useEffect, useCallback } from 'react';
import { Database, Cloud, Bell, Clock, Activity } from 'lucide-react';
import { API_BASE_URL } from '../config';
import { AutomationHistoryDrawer, type AuditItem } from './AutomationHistoryDrawer';

interface HeaderProps {
  activeTab: string;
}

interface HealthState {
  loading: boolean;
  error: boolean;
  offline: boolean;
  status: string;
  database: string;
  aws: string;
  awsError?: string;
  dbError?: string;
}

export const Header: React.FC<HeaderProps> = ({ activeTab }) => {
  const [time, setTime] = useState<string>('');
  const [health, setHealth] = useState<HealthState>({
    loading: true,
    error: false,
    offline: false,
    status: 'connecting',
    database: 'connecting',
    aws: 'connecting',
  });
  const [auditLogs, setAuditLogs] = useState<AuditItem[]>([]);
  const [logsLoading, setLogsLoading] = useState<boolean>(false);
  const [isHistoryOpen, setIsHistoryOpen] = useState<boolean>(false);

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTime(now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }));
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  const fetchHealth = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/health`);
      if (!res.ok) {
        throw new Error('API degraded');
      }
      const data = await res.json();
      setHealth({
        loading: false,
        error: false,
        offline: false,
        status: data.status,
        database: data.database.status,
        aws: data.aws.status,
        awsError: data.aws.error,
        dbError: data.database.error,
      });
    } catch (err) {
      setHealth({
        loading: false,
        error: true,
        offline: true,
        status: 'offline',
        database: 'offline',
        aws: 'offline',
      });
    }
  };

  const fetchAuditLogs = useCallback(async () => {
    setLogsLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/audit`);
      if (res.ok) {
        const data = await res.json();
        setAuditLogs(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.error('Failed to fetch automation audit logs for header bell', err);
    } finally {
      setLogsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
    fetchAuditLogs();
    const interval = setInterval(() => {
      fetchHealth();
      fetchAuditLogs();
    }, 15000);
    return () => clearInterval(interval);
  }, [fetchAuditLogs]);

  const formatTitle = (tab: string) => {
    switch (tab) {
      case 'dashboard': return 'Executive Dashboard';
      case 'resources': return 'AWS Cloud Resources';
      case 'metrics': return 'Data Preprocessing Telemetry';
      case 'rules': return 'Rule Engine Candidates';
      case 'ai': return 'AI Analytics & Forecasts';
      case 'decision': return 'Decision Engine';
      case 'policy': return 'Policy Engine Compliance';
      case 'roi': return 'ROI & What-If Simulation';
      case 'explainability': return 'Explainability & Model Auditing';
      case 'pipeline': return 'System Pipeline';
      case 'governance': return 'Governance (Rules & Policy)';
      default: return tab.charAt(0).toUpperCase() + tab.slice(1).replace('-', ' ');
    }
  };

  // Badge Styling Resolvers with modern light theme
  const getApiBadgeStyle = () => {
    if (health.loading) return { backgroundColor: '#f1f5f9', color: '#64748b', borderColor: '#e2e8f0' };
    if (health.offline) return { backgroundColor: '#fee2e2', color: '#dc2626', borderColor: '#fca5a5' };
    if (health.status === 'healthy') return { backgroundColor: '#dcfce7', color: '#15803d', borderColor: '#86efac' };
    return { backgroundColor: '#fef3c7', color: '#b45309', borderColor: '#fcd34d' };
  };

  const getDbBadgeStyle = () => {
    if (health.loading) return { backgroundColor: '#f1f5f9', color: '#64748b', borderColor: '#e2e8f0' };
    if (health.database === 'connected') return { backgroundColor: '#dcfce7', color: '#15803d', borderColor: '#86efac' };
    return { backgroundColor: '#fee2e2', color: '#dc2626', borderColor: '#fca5a5' };
  };

  const getAwsBadgeStyle = () => {
    if (health.loading) return { backgroundColor: '#f1f5f9', color: '#64748b', borderColor: '#e2e8f0' };
    if (health.aws === 'connected') return { backgroundColor: '#dcfce7', color: '#15803d', borderColor: '#86efac' };
    if (health.aws === 'mock_mode') return { backgroundColor: '#e0f2fe', color: '#0369a1', borderColor: '#7dd3fc' };
    return { backgroundColor: '#fee2e2', color: '#dc2626', borderColor: '#fca5a5' };
  };

  const automatedCount = auditLogs.filter(
    (log) => log.execution_type === 'AUTOMATED' || log.action.toUpperCase().includes('STOP') || log.status === 'SUCCESS'
  ).length;

  return (
    <header className="header">
      <div className="header-title-section">
        <h1 className="header-title">{formatTitle(activeTab)}</h1>
        <span className="header-subtitle">Intelligent Cloud Cost Optimization & Governance</span>
      </div>

      <div className="header-actions">
        <div className="status-badge-container">
          {/* 1. API Status Badge */}
          <div 
            className="status-badge" 
            style={getApiBadgeStyle()} 
            title={`Backend API Status: ${health.status.toUpperCase()}`}
          >
            <Activity size={13} />
            <span>API: {health.loading ? 'loading' : health.status}</span>
            <span className="dot"></span>
          </div>

          {/* 2. DB Status Badge */}
          <div 
            className="status-badge" 
            style={getDbBadgeStyle()} 
            title={health.dbError ? `PostgreSQL Connection Error: ${health.dbError}` : `DB Status: ${health.database.toUpperCase()}`}
          >
            <Database size={13} />
            <span>DB: {health.loading ? 'loading' : health.database}</span>
            <span className="dot"></span>
          </div>

          {/* 3. AWS Status Badge */}
          <div 
            className="status-badge" 
            style={getAwsBadgeStyle()} 
            title={health.awsError ? `AWS Connection Error: ${health.awsError}` : `AWS Integration: ${health.aws.toUpperCase()}`}
          >
            <Cloud size={13} />
            <span>AWS: {health.loading ? 'loading' : health.aws === 'mock_mode' ? 'Mock Mode' : health.aws}</span>
            <span className="dot"></span>
          </div>
        </div>

        {/* Real-time Clock */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--text-muted)', fontSize: '13px', fontFamily: 'var(--font-mono)', fontWeight: 500 }}>
          <Clock size={14} />
          <span>{time}</span>
        </div>

        {/* Action History Bell */}
        <div style={{ position: 'relative' }}>
          <button 
            onClick={() => setIsHistoryOpen((prev) => !prev)}
            style={{ 
              position: 'relative',
              background: isHistoryOpen ? 'var(--bg-active)' : 'transparent', 
              border: isHistoryOpen ? '1px solid rgba(99, 102, 241, 0.3)' : '1px solid var(--border-subtle)', 
              color: isHistoryOpen ? 'var(--primary)' : 'var(--text-muted)', 
              cursor: 'pointer',
              padding: '7px',
              borderRadius: '8px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transition: 'all 0.2s'
            }}
            title="View Automated Action & Remediation History"
            onMouseEnter={(e) => {
              if (!isHistoryOpen) e.currentTarget.style.color = 'var(--text-main)';
            }}
            onMouseLeave={(e) => {
              if (!isHistoryOpen) e.currentTarget.style.color = 'var(--text-muted)';
            }}
          >
            <Bell size={17} />
            {automatedCount > 0 && (
              <span 
                style={{ 
                  position: 'absolute', 
                  top: '-4px', 
                  right: '-4px', 
                  backgroundColor: '#ef4444', 
                  color: '#ffffff', 
                  fontSize: '10px', 
                  fontWeight: 800, 
                  minWidth: '16px', 
                  height: '16px', 
                  borderRadius: '9999px', 
                  display: 'flex', 
                  alignItems: 'center', 
                  justifyContent: 'center', 
                  padding: '0 4px', 
                  border: '2px solid #ffffff',
                  boxShadow: '0 1px 4px rgba(239, 68, 68, 0.4)'
                }}
              >
                {automatedCount > 9 ? '9+' : automatedCount}
              </span>
            )}
          </button>

          <AutomationHistoryDrawer
            isOpen={isHistoryOpen}
            onClose={() => setIsHistoryOpen(false)}
            logs={auditLogs}
            loading={logsLoading}
            onRefresh={fetchAuditLogs}
          />
        </div>
      </div>
    </header>
  );
};
