import React from 'react';
import { 
  LayoutDashboard, 
  Server, 
  BarChart3, 
  Sliders, 
  GitBranch, 
  ShieldAlert, 
  Play, 
  Settings,
  Flame
} from 'lucide-react';

interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ activeTab, setActiveTab }) => {
  const menuItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'resources', label: 'AWS Resources', icon: Server },
    { id: 'metrics', label: 'Data Preprocessing', icon: BarChart3 },
    { id: 'rules', label: 'Rule Engine', icon: Sliders },
    { id: 'ai', label: 'AI Analytics', icon: ShieldAlert },
    { id: 'decision', label: 'Decision Engine', icon: GitBranch },
    { id: 'policy', label: 'Policy Engine', icon: Settings },
    { id: 'roi', label: 'ROI & Simulation', icon: Play },
  ];

  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <Flame size={24} />
        <span>CloudOptimizer</span>
      </div>
      
      <ul className="sidebar-menu">
        {menuItems.map((item) => {
          const Icon = item.icon;
          return (
            <li key={item.id}>
              <a 
                className={`sidebar-item ${activeTab === item.id ? 'active' : ''}`}
                onClick={() => setActiveTab(item.id)}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </a>
            </li>
          );
        })}
      </ul>

      <div className="sidebar-footer">
        <div className="user-avatar">AD</div>
        <div className="user-info">
          <span className="user-name">Admin User</span>
          <span className="user-role">Cloud Engineer</span>
        </div>
      </div>
    </aside>
  );
};
