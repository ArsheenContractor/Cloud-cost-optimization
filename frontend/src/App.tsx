import React, { useState } from 'react';
import { Sidebar } from './components/Sidebar';
import { Header } from './components/Header';
import { Dashboard } from './pages/Dashboard';
import { Hammer } from 'lucide-react';

const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<string>('dashboard');

  const renderContent = () => {
    switch (activeTab) {
      case 'dashboard':
        return <Dashboard />;
      default:
        return (
          <div 
            style={{ 
              display: 'flex', 
              flexDirection: 'column', 
              alignItems: 'center', 
              justifyContent: 'center', 
              flexGrow: 1, 
              color: 'var(--text-muted)',
              gap: '16px',
              padding: '40px',
              textAlign: 'center'
            }}
          >
            <div 
              style={{
                width: '64px',
                height: '64px',
                borderRadius: '50%',
                backgroundColor: 'rgba(255, 255, 255, 0.02)',
                border: '1px dashed rgba(255, 255, 255, 0.1)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--primary)'
              }}
            >
              <Hammer size={28} className="animate-pulse" />
            </div>
            <div>
              <h2 style={{ color: 'var(--text-main)', fontSize: '18px', fontWeight: 700, marginBottom: '8px' }}>
                {activeTab.charAt(0).toUpperCase() + activeTab.slice(1).replace('-', ' ')} Module
              </h2>
              <p style={{ maxWidth: '400px', fontSize: '14px' }}>
                This section is scheduled for development in a subsequent phase. Core project foundations and UI layouts are active.
              </p>
            </div>
          </div>
        );
    }
  };

  return (
    <div className="app-container">
      <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} />
      <div className="main-wrapper">
        <Header activeTab={activeTab} />
        {renderContent()}
      </div>
    </div>
  );
};

export default App;
