import React, { useState, useEffect } from 'react';
import { Sidebar } from './components/Sidebar';
import { Header } from './components/Header';
import { CommandPalette } from './components/CommandPalette';
import { Dashboard } from './pages/Dashboard';
import { Resources } from './pages/Resources';
import { Metrics } from './pages/Metrics';
import { Rules } from './pages/Rules';
import { Analytics } from './pages/Analytics';
import { Decision } from './pages/Decision';
import { Policies } from './pages/Policies';
import { Roi } from './pages/Roi';
import { Explainability } from './pages/Explainability';
import { Pipeline } from './pages/Pipeline';
import { Governance } from './pages/Governance';
import { CheckCircle, XCircle, AlertTriangle, X } from 'lucide-react';

interface ToastMessage {
  id: number;
  message: string;
  type: 'success' | 'error' | 'warning';
}

const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<string>('dashboard');
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState<boolean>(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  // Global Ctrl+K / Cmd+K keyboard shortcut
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsCommandPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleGlobalKeyDown);
    return () => window.removeEventListener('keydown', handleGlobalKeyDown);
  }, []);

  const showToast = (message: string, type: 'success' | 'error' | 'warning' = 'success') => {
    const id = Date.now();
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  };

  const renderContent = () => {
    switch (activeTab) {
      case 'dashboard':
        return <Dashboard setActiveTab={setActiveTab} showToast={showToast} />;
      case 'resources':
        return <Resources showToast={showToast} setActiveTab={setActiveTab} />;
      case 'metrics':
        return <Metrics showToast={showToast} />;
      case 'rules':
        return <Rules showToast={showToast} />;
      case 'ai':
        return <Analytics showToast={showToast} />;
      case 'decision':
        return <Decision showToast={showToast} setActiveTab={setActiveTab} />;
      case 'policy':
        return <Policies showToast={showToast} />;
      case 'roi':
        return <Roi showToast={showToast} />;
      case 'explainability':
        return <Explainability showToast={showToast} />;
      case 'pipeline':
        return <Pipeline showToast={showToast} />;
      case 'governance':
        return <Governance showToast={showToast} />;
      default:
        return <Dashboard setActiveTab={setActiveTab} showToast={showToast} />;
    }
  };

  return (
    <div className="app-container">
      {/* Collapsible Modern Sidebar */}
      <Sidebar 
        activeTab={activeTab} 
        setActiveTab={setActiveTab} 
        collapsed={sidebarCollapsed}
        setCollapsed={setSidebarCollapsed}
        onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
      />

      <div className="main-wrapper">
        <Header activeTab={activeTab} />
        {renderContent()}
      </div>

      {/* Global Command Palette (Ctrl+K) */}
      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        setActiveTab={setActiveTab}
      />

      {/* Toast Notifications */}
      <div className="toast-container">
        {toasts.map((toast) => (
          <div key={toast.id} className={`toast toast-${toast.type}`}>
            <div className="toast-icon-box">
              {toast.type === 'success' && <CheckCircle size={16} />}
              {toast.type === 'error' && <XCircle size={16} />}
              {toast.type === 'warning' && <AlertTriangle size={16} />}
            </div>
            <span className="toast-message">{toast.message}</span>
            <button
              className="toast-dismiss-btn"
              onClick={() => setToasts((prev) => prev.filter((t) => t.id !== toast.id))}
              title="Dismiss notification"
            >
              <X size={14} />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
};

export default App;
