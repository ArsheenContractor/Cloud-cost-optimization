import React, { useState, useEffect } from 'react';
import { Database, Cloud, Bell, Clock } from 'lucide-react';

interface HeaderProps {
  activeTab: string;
}

export const Header: React.FC<HeaderProps> = ({ activeTab }) => {
  const [time, setTime] = useState<string>('');

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTime(now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }));
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  const formatTitle = (tab: string) => {
    if (tab === 'roi') return 'Simulation & ROI Engine';
    return tab.charAt(0).toUpperCase() + tab.slice(1).replace('-', ' ');
  };

  return (
    <header className="header">
      <div className="header-title-section">
        <h1 className="header-title">{formatTitle(activeTab)}</h1>
        <span className="header-subtitle">Phase 1 Cloud Intelligence Dashboard</span>
      </div>

      <div className="header-actions">
        <div className="status-badge-container">
          <div className="status-badge aws" title="AWS Status: Inactive (Phase 1 Mock Mode)">
            <Cloud size={14} />
            <span>AWS Local</span>
            <span className="dot"></span>
          </div>
          
          <div className="status-badge db" title="DB Status: Configured">
            <Database size={14} />
            <span>PostgreSQL</span>
            <span className="dot"></span>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--text-muted)', fontSize: '13px', fontFamily: 'var(--font-mono)' }}>
          <Clock size={14} />
          <span>{time}</span>
        </div>

        <button 
          style={{ 
            background: 'none', 
            border: 'none', 
            color: 'var(--text-muted)', 
            cursor: 'pointer',
            padding: '4px',
            borderRadius: '50%',
            transition: 'var(--transition-fast)'
          }}
          onMouseEnter={(e) => e.currentTarget.style.color = 'var(--text-main)'}
          onMouseLeave={(e) => e.currentTarget.style.color = 'var(--text-muted)'}
        >
          <Bell size={18} />
        </button>
      </div>
    </header>
  );
};
