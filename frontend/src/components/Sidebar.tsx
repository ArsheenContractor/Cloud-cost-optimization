import React from 'react';
import { 
  LayoutDashboard, 
  Server, 
  Sliders, 
  GitBranch, 
  ShieldAlert, 
  Settings,
  Coins,
  PlayCircle,
  CloudCog,
  ChevronLeft,
  ChevronRight,
  Command,
  LogOut
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  collapsed: boolean;
  setCollapsed: (collapsed: boolean | ((prev: boolean) => boolean)) => void;
  onOpenCommandPalette?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ 
  activeTab, 
  setActiveTab, 
  collapsed, 
  setCollapsed,
  onOpenCommandPalette
}) => {
  const { profile, logout } = useAuth();

  const menuItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'resources', label: 'AWS Resources', icon: Server },
    { id: 'rules', label: 'Rule Engine', icon: Sliders },
    { id: 'ai', label: 'AI Analytics', icon: ShieldAlert },
    { id: 'decision', label: 'Decision Engine', icon: GitBranch },
    { id: 'policy', label: 'Policy Engine', icon: Settings },
    { id: 'roi', label: 'ROI & Simulation', icon: Coins },
    { id: 'pipeline', label: 'System Pipeline', icon: PlayCircle },
  ];

  return (
    <aside className={`sidebar ${collapsed ? 'collapsed' : ''}`}>
      {/* Brand & Collapse Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '20px' }}>
        <div 
          className="sidebar-logo" 
          onClick={() => setActiveTab('dashboard')}
          title="CloudOptimizer"
          style={{ marginBottom: 0, padding: 0 }}
        >
          <div className="sidebar-logo-icon">
            <CloudCog size={22} />
          </div>
          {!collapsed && (
            <div style={{ display: 'flex', flexDirection: 'column' }}>
              <span style={{ fontSize: '17px', fontWeight: 800, letterSpacing: '-0.02em', color: 'var(--text-main)' }}>
                Cloud<span style={{ color: 'var(--primary)' }}>Optimizer</span>
              </span>
              <span style={{ fontSize: '10px', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                FinOps Intelligence
              </span>
            </div>
          )}
        </div>

        <button
          onClick={() => setCollapsed(prev => !prev)}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          style={{
            background: 'none',
            border: 'none',
            color: 'var(--text-muted)',
            cursor: 'pointer',
            padding: '6px',
            borderRadius: '6px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transition: 'background-color 0.2s',
          }}
          onMouseEnter={(e) => e.currentTarget.style.backgroundColor = 'var(--bg-hover)'}
          onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
        >
          {collapsed ? <ChevronRight size={18} /> : <ChevronLeft size={18} />}
        </button>
      </div>

      {/* Command Palette Trigger */}
      {onOpenCommandPalette && (
        <button
          onClick={onOpenCommandPalette}
          title="Search or Jump to page (Ctrl + K)"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: collapsed ? 'center' : 'space-between',
            gap: '8px',
            width: '100%',
            padding: collapsed ? '10px 0' : '9px 12px',
            marginBottom: '14px',
            backgroundColor: 'var(--bg-hover)',
            border: '1px solid var(--border-subtle)',
            borderRadius: 'var(--radius-sm)',
            color: 'var(--text-muted)',
            fontSize: '13px',
            fontWeight: 600,
            cursor: 'pointer',
            transition: 'all 0.2s'
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.borderColor = 'var(--primary)';
            e.currentTarget.style.color = 'var(--text-main)';
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.borderColor = 'var(--border-subtle)';
            e.currentTarget.style.color = 'var(--text-muted)';
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Command size={15} />
            {!collapsed && <span>Quick Search</span>}
          </div>
          {!collapsed && (
            <kbd style={{
              backgroundColor: '#ffffff',
              border: '1px solid var(--border-subtle)',
              borderRadius: '4px',
              padding: '2px 6px',
              fontSize: '11px',
              fontWeight: 700,
              color: 'var(--text-dark)',
              fontFamily: 'var(--font-mono)'
            }}>
              Ctrl K
            </kbd>
          )}
        </button>
      )}

      {/* Nav Menu */}
      <ul className="sidebar-menu" style={{ gap: '4px' }}>
        {menuItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <li key={item.id}>
              <a 
                className={`sidebar-item ${isActive ? 'active' : ''}`}
                onClick={() => setActiveTab(item.id)}
                title={collapsed ? item.label : undefined}
                style={{ padding: '9px 12px' }}
              >
                <Icon size={19} style={{ color: isActive ? 'var(--primary)' : 'inherit', flexShrink: 0 }} />
                <span>{item.label}</span>
              </a>
            </li>
          );
        })}
      </ul>

      {/* User Footer */}
      <div className="sidebar-footer">
        <div style={{ 
          display: 'flex', 
          alignItems: 'center', 
          justifyContent: collapsed ? 'center' : 'space-between',
          gap: '10px',
          padding: '6px 4px'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', overflow: 'hidden' }}>
            <div className="user-avatar">
              {profile?.email?.substring(0, 2).toUpperCase() || 'US'}
            </div>
            {!collapsed && (
              <div className="user-info">
                <span className="user-name" title={profile?.email || 'User'}>
                  {profile?.email?.split('@')[0] || 'User'}
                </span>
                <span className="user-role">{profile?.role || 'Cloud Admin'}</span>
              </div>
            )}
          </div>

          {!collapsed && (
            <button
              onClick={logout}
              title="Sign Out"
              style={{
                background: 'none',
                border: 'none',
                color: 'var(--text-muted)',
                cursor: 'pointer',
                padding: '6px',
                borderRadius: '6px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                transition: 'color 0.2s'
              }}
              onMouseEnter={(e) => e.currentTarget.style.color = 'var(--danger)'}
              onMouseLeave={(e) => e.currentTarget.style.color = 'var(--text-muted)'}
            >
              <LogOut size={16} />
            </button>
          )}
        </div>
      </div>
    </aside>
  );
};
