import React from 'react';
import { 
  Server, 
  Database, 
  TrendingUp, 
  DollarSign, 
  CheckCircle2, 
  Activity, 
  AlertTriangle,
  Info
} from 'lucide-react';

export const Dashboard: React.FC = () => {
  const stats = [
    { title: 'EC2 Instances Monitored', value: '12', trend: '+2 this week', isUp: true, icon: Server, color: 'var(--primary)' },
    { title: 'Telemetry Metrics', value: '142,850', trend: '150/sec ingestion', isUp: true, icon: Database, color: 'var(--info)' },
    { title: 'Optimization Checks', value: '18 Rules', trend: 'All policy validated', isUp: true, icon: CheckCircle2, color: 'var(--success)' },
    { title: 'Monthly Projected Savings', value: '$1,842.50', trend: '18.4% reduction target', isUp: true, icon: DollarSign, color: 'var(--warning)' },
  ];

  const events = [
    { type: 'success', message: 'FastAPI Backend Connection Verified (Health: OK)', time: '22:28:15', icon: CheckCircle2 },
    { type: 'info', message: 'PostgreSQL database session pool allocated successfully', time: '22:28:02', icon: Info },
    { type: 'warning', message: 'AWS local credentials configured using environment template', time: '22:27:44', icon: AlertTriangle },
    { type: 'info', message: 'Real-time telemetry monitoring service started in background', time: '22:25:10', icon: Activity },
    { type: 'success', message: 'Phase 1 development server initialized', time: '22:24:00', icon: CheckCircle2 },
  ];

  return (
    <div className="dashboard-content animate-fade-in">
      <div className="stats-grid">
        {stats.map((stat, idx) => {
          const Icon = stat.icon;
          return (
            <div key={idx} className="stat-card">
              <div className="stat-card-header">
                <span className="stat-card-title">{stat.title}</span>
                <div className="stat-card-icon" style={{ color: stat.color }}>
                  <Icon size={20} />
                </div>
              </div>
              <div className="stat-card-value">{stat.value}</div>
              <div className={`stat-card-trend ${stat.isUp ? 'up' : 'down'}`}>
                <TrendingUp size={12} />
                <span>{stat.trend}</span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="dashboard-sections">
        {/* Analytics Telemetry Chart Block */}
        <div className="panel-card">
          <div className="panel-header">
            <h2 className="panel-title">
              <Activity size={18} />
              <span>Aggregate CPU Telemetry Trend</span>
            </h2>
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Real-time 1m aggregation</span>
          </div>

          <div className="chart-placeholder">
            <div className="chart-bars">
              <div className="chart-bar" style={{ height: '70px' }} data-val="35%"></div>
              <div className="chart-bar" style={{ height: '96px' }} data-val="48%"></div>
              <div className="chart-bar" style={{ height: '110px' }} data-val="55%"></div>
              <div className="chart-bar" style={{ height: '80px' }} data-val="40%"></div>
              <div className="chart-bar" style={{ height: '56px' }} data-val="28%"></div>
              <div className="chart-bar" style={{ height: '40px' }} data-val="20%"></div>
              <div className="chart-bar" style={{ height: '64px' }} data-val="32%"></div>
              <div className="chart-bar" style={{ height: '90px' }} data-val="45%"></div>
            </div>
            <span>System Telemetry Chart Ingested via CloudWatch (Mock Output)</span>
          </div>
        </div>

        {/* System Event Logs Block */}
        <div className="panel-card">
          <div className="panel-header">
            <h2 className="panel-title">
              <Info size={18} />
              <span>Engine Event Log</span>
            </h2>
          </div>

          <div className="event-feed">
            {events.map((evt, idx) => (
              <div key={idx} className="event-item">
                <div className={`event-type-icon ${evt.type}`}>
                  <evt.icon size={14} />
                </div>
                <div className="event-details">
                  <span className="event-message">{evt.message}</span>
                  <span className="event-time">{evt.time}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
