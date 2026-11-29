import React, { useState, useEffect } from 'react';
import { 
  Clock, 
  Server, 
  Database, 
  Zap, 
  X, 
  Check,
  RefreshCw,
  ShieldAlert,
  ChevronUp,
  ChevronDown,
  Info
} from 'lucide-react';
import { API_BASE_URL } from '../config';

interface ScheduledItem {
  decision_id: number;
  instance_id: string;
  resource_name: string;
  resource_type: string;
  decision: string;
  estimated_monthly_savings: number;
  execution_due_at: string;
  execution_stage: string;
  risk_level: string;
  confidence_score: number;
}

interface ActivityAlert {
  decision_id: number;
  instance_id: string;
  resource_name: string;
  resource_type: string;
  decision: string;
  reason: string;
  cooldown_until: string | null;
}

interface ScheduledExecutionBannerProps {
  onCancelled?: () => void;
  showToast?: (message: string, type?: 'success' | 'error' | 'warning') => void;
}

const formatCountdown = (remainingSec: number): string => {
  if (remainingSec <= 0) return '00:00';
  const hours = Math.floor(remainingSec / 3600);
  const mins = Math.floor((remainingSec % 3600) / 60);
  const secs = remainingSec % 60;
  if (hours > 0) {
    return `${hours.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  }
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
};

export const ScheduledExecutionBanner: React.FC<ScheduledExecutionBannerProps> = ({ 
  onCancelled,
  showToast 
}) => {
  const [scheduledItems, setScheduledItems] = useState<ScheduledItem[]>([]);
  const [activityAlerts, setActivityAlerts] = useState<ActivityAlert[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [approvingId, setApprovingId] = useState<number | null>(null);
  const [dismissedAlerts, setDismissedAlerts] = useState<number[]>([]);
  const [nowTime, setNowTime] = useState<number>(Date.now());
  const [isCollapsed, setIsCollapsed] = useState<boolean>(false);
  const [isBackendOffline, setIsBackendOffline] = useState<boolean>(false);

  const fetchScheduled = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/automation/scheduled`);
      if (res.ok) {
        const data = await res.json();
        setScheduledItems(data.scheduled_items || []);
        setActivityAlerts(data.activity_alerts || []);
        setIsBackendOffline(false);
      } else {
        // Backend returned error: clear items so stale countdown does not display
        setScheduledItems([]);
        setActivityAlerts([]);
        setIsBackendOffline(true);
      }
    } catch (err) {
      // Backend is stopped / unreachable: immediately clear countdowns so no timer runs when backend is dead
      setScheduledItems([]);
      setActivityAlerts([]);
      setIsBackendOffline(true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchScheduled();
    const interval = setInterval(() => {
      fetchScheduled();
    }, 10000); // Poll every 10s

    // Continuous Countdown on Tab Switch (WhatsApp, minimizing, returning to tab):
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        // When user switches back to this tab, immediately sync exact wall-clock time and live backend state
        setNowTime(Date.now());
        fetchScheduled();
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, []);

  // 1-second ticker for smooth countdown only when backend is online and items exist
  useEffect(() => {
    if (isBackendOffline || scheduledItems.length === 0) return;

    const timer = setInterval(() => {
      setNowTime(Date.now());
    }, 1000);
    return () => clearInterval(timer);
  }, [isBackendOffline, scheduledItems.length]);

  const handleCancel = async (decisionId: number, instanceId: string) => {
    setCancellingId(decisionId);
    try {
      const res = await fetch(`${API_BASE_URL}/automation/schedule/${decisionId}/cancel?operator=Administrator`, {
        method: 'POST'
      });
      if (res.ok) {
        if (showToast) {
          showToast(`Scheduled action for ${instanceId} cancelled.`, 'warning');
        }
        setScheduledItems(prev => prev.filter(item => item.decision_id !== decisionId));
        if (onCancelled) onCancelled();
      } else {
        const err = await res.json();
        if (showToast) showToast(err.detail || 'Failed to cancel scheduled action.', 'error');
      }
    } catch (err) {
      if (showToast) showToast('Network error while cancelling action.', 'error');
    } finally {
      setCancellingId(null);
    }
  };

  const handleApprove = async (decisionId: number, instanceId: string) => {
    setApprovingId(decisionId);
    try {
      const res = await fetch(`${API_BASE_URL}/automation/schedule/${decisionId}/approve?operator=Administrator`, {
        method: 'POST'
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.status === 'success') {
        if (showToast) {
          showToast(`Action approved & executed immediately for ${instanceId}!`, 'success');
        }
        setScheduledItems(prev => prev.filter(item => item.decision_id !== decisionId));
        if (onCancelled) onCancelled();
      } else if (data.status === 'aborted') {
        if (showToast) showToast(data.message || 'Execution aborted: Workload activity spike detected.', 'warning');
        fetchScheduled();
        if (onCancelled) onCancelled();
      } else {
        if (showToast) showToast(data.message || data.detail || 'Failed to approve action.', 'error');
      }
    } catch (err) {
      if (showToast) showToast('Network error while approving action.', 'error');
    } finally {
      setApprovingId(null);
    }
  };

  const getServiceIcon = (type: string) => {
    const t = (type || '').toLowerCase();
    if (t === 's3') return <Database size={14} color="#059669" />;
    if (t === 'lambda') return <Zap size={14} color="#7c3aed" />;
    return <Server size={14} color="#2563eb" />;
  };

  const getServiceBadge = (type: string) => {
    const t = (type || '').toLowerCase();
    const color = t === 's3' ? '#059669' : t === 'lambda' ? '#7c3aed' : '#2563eb';
    const bg = t === 's3' ? '#ecfdf5' : t === 'lambda' ? '#f5f3ff' : '#eff6ff';
    const border = t === 's3' ? '#a7f3d0' : t === 'lambda' ? '#ddd6fe' : '#bfdbfe';
    return (
      <span style={{
        padding: '3px 8px',
        borderRadius: 5,
        fontSize: 11,
        fontWeight: 800,
        background: bg,
        color: color,
        textTransform: 'uppercase',
        letterSpacing: '0.5px',
        border: `1px solid ${border}`,
        display: 'inline-flex',
        alignItems: 'center',
        gap: 4
      }}>
        {getServiceIcon(type)}
        {type}
      </span>
    );
  };

  const visibleAlerts = activityAlerts.filter(a => !dismissedAlerts.includes(a.decision_id));

  if (loading && scheduledItems.length === 0 && visibleAlerts.length === 0) {
    return null;
  }

  if (scheduledItems.length === 0 && visibleAlerts.length === 0) {
    return null;
  }

  // Calculate earliest countdown for collapsed summary
  const earliestItem = scheduledItems.length > 0 ? scheduledItems.reduce((prev, curr) => {
    const prevMs = prev.execution_due_at ? new Date(prev.execution_due_at).getTime() : Infinity;
    const currMs = curr.execution_due_at ? new Date(curr.execution_due_at).getTime() : Infinity;
    return currMs < prevMs ? curr : prev;
  }, scheduledItems[0]) : null;

  const earliestRemainingSec = earliestItem && earliestItem.execution_due_at
    ? Math.max(0, Math.floor((new Date(earliestItem.execution_due_at).getTime() - nowTime) / 1000))
    : 0;
  const earliestTimeStr = formatCountdown(earliestRemainingSec);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 4 }}>
      
      {/* ━━━ COLLAPSED MINI-BAR VIEW (When user clicks '^') ━━━ */}
      {isCollapsed && scheduledItems.length > 0 && (
        <div
          style={{
            backgroundColor: '#ffffff',
            border: '1px solid #fde68a',
            borderRadius: 12,
            padding: '10px 18px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            boxShadow: '0 2px 10px rgba(245, 158, 11, 0.08)'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{
              width: 28,
              height: 28,
              borderRadius: 8,
              backgroundColor: '#fef3c7',
              color: '#d97706',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0
            }}>
              <Clock size={15} className="animate-pulse" />
            </div>

            <span style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
              Scheduled Optimization: <strong style={{ color: '#d97706' }}>{scheduledItems.length} Workload{scheduledItems.length > 1 ? 's' : ''}</strong> pending execution in <span style={{ fontFamily: 'var(--font-mono, monospace)', color: '#d97706', fontWeight: 800 }}>{earliestTimeStr}</span>
            </span>
          </div>

          <button
            onClick={() => setIsCollapsed(false)}
            style={{
              backgroundColor: '#f8fafc',
              border: '1px solid #e2e8f0',
              color: '#334155',
              borderRadius: 6,
              padding: '5px 12px',
              fontSize: 12,
              fontWeight: 700,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 4,
              transition: 'all 0.15s ease'
            }}
            title="Expand scheduled actions drawer"
          >
            <span>Show Details</span>
            <ChevronDown size={14} />
          </button>
        </div>
      )}

      {/* ━━━ EXPANDED FULL VIEW (Default or when user clicks 'v') ━━━ */}
      {!isCollapsed && scheduledItems.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {/* Header Bar with Collapse '^' Button */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '2px 4px'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span style={{
                fontSize: 12,
                fontWeight: 800,
                color: '#b45309',
                textTransform: 'uppercase',
                letterSpacing: '0.6px',
                display: 'flex',
                alignItems: 'center',
                gap: 6
              }}>
                <Clock size={14} />
                Automated Optimization Queue ({scheduledItems.length})
              </span>
            </div>

            {/* Collapse Button with '^' Arrow */}
            <button
              onClick={() => setIsCollapsed(true)}
              style={{
                backgroundColor: '#ffffff',
                border: '1px solid #e2e8f0',
                color: '#64748b',
                borderRadius: 6,
                padding: '3px 10px',
                fontSize: 11,
                fontWeight: 700,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: 4,
                transition: 'all 0.15s ease'
              }}
              onMouseEnter={e => {
                (e.currentTarget as HTMLButtonElement).style.color = '#0f172a';
                (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#f8fafc';
              }}
              onMouseLeave={e => {
                (e.currentTarget as HTMLButtonElement).style.color = '#64748b';
                (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#ffffff';
              }}
              title="Hide details and minimize alert"
            >
              <span>Minimize</span>
              <ChevronUp size={13} />
            </button>
          </div>

          {/* Cards List */}
          {scheduledItems.map(item => {
            const dueMs = item.execution_due_at ? new Date(item.execution_due_at).getTime() : 0;
            const remainingSec = Math.max(0, Math.floor((dueMs - nowTime) / 1000));
            const timeStr = formatCountdown(remainingSec);
            const isUrgent = remainingSec < 120;

            return (
              <div
                key={item.decision_id}
                style={{
                  background: isUrgent 
                    ? 'linear-gradient(135deg, #fff5f5 0%, #ffffff 100%)' 
                    : 'linear-gradient(135deg, #fffbeb 0%, #ffffff 100%)',
                  border: isUrgent ? '1.5px solid #fca5a5' : '1.5px solid #fde68a',
                  borderLeft: isUrgent ? '5px solid #ef4444' : '5px solid #f59e0b',
                  borderRadius: 12,
                  padding: '16px 20px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 16,
                  boxShadow: isUrgent ? '0 4px 20px -2px rgba(239, 68, 68, 0.15)' : '0 4px 20px -2px rgba(245, 158, 11, 0.12)',
                  position: 'relative',
                  overflow: 'hidden'
                }}
              >
                {/* Left Column */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 14, minWidth: 0 }}>
                  <div style={{
                    width: 44,
                    height: 44,
                    borderRadius: 10,
                    backgroundColor: isUrgent ? '#fee2e2' : '#fef3c7',
                    color: isUrgent ? '#dc2626' : '#d97706',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0
                  }}>
                    <Clock size={22} className={remainingSec > 0 ? "animate-pulse" : ""} />
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      {getServiceBadge(item.resource_type)}
                      <span style={{ fontSize: 14, fontWeight: 700, color: '#0f172a' }}>
                        {item.instance_id}
                      </span>
                      <span style={{ color: '#cbd5e1' }}>·</span>
                      <span style={{ fontSize: 13, fontWeight: 700, color: isUrgent ? '#b91c1c' : '#b45309' }}>
                        {item.decision}
                      </span>
                      <span style={{ fontSize: 12, fontWeight: 800, color: '#059669', backgroundColor: '#ecfdf5', border: '1px solid #a7f3d0', padding: '2px 8px', borderRadius: 6 }}>
                        +${item.estimated_monthly_savings.toFixed(2)}/mo
                      </span>
                    </div>

                    {/* Reassurance Message & Action Hint */}
                    <div style={{ fontSize: 12, color: '#64748b', display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                      <span style={{ color: '#2563eb', display: 'flex', alignItems: 'center', gap: 4, fontWeight: 600 }}>
                        <Info size={13} />
                        Auto-executes at 00:00 after JIT workload check.
                      </span>
                      <span style={{ color: '#cbd5e1' }}>•</span>
                      <span>Click <strong>Approve Action</strong> to apply now, or <strong>Cancel Action</strong> to stop.</span>
                    </div>
                  </div>
                </div>

                {/* Right Column: Countdown + Approve + Cancel Buttons */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexShrink: 0 }}>
                  <div style={{ 
                    textAlign: 'center',
                    backgroundColor: isUrgent ? '#fee2e2' : '#fef3c7',
                    border: isUrgent ? '1px solid #fca5a5' : '1px solid #fde68a',
                    padding: '5px 12px',
                    borderRadius: 8
                  }}>
                    <div style={{ 
                      fontSize: 19, 
                      fontWeight: 800, 
                      fontFamily: 'var(--font-mono, monospace)', 
                      color: isUrgent ? '#dc2626' : '#b45309',
                      letterSpacing: '0.5px',
                      lineHeight: 1.1
                    }}>
                      {timeStr}
                    </div>
                    <div style={{ fontSize: 9, color: isUrgent ? '#991b1b' : '#92400e', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 700, marginTop: 2 }}>
                      Auto-Action
                    </div>
                  </div>

                  {/* Immediate Approve Button */}
                  <button
                    onClick={() => handleApprove(item.decision_id, item.instance_id)}
                    disabled={approvingId === item.decision_id || cancellingId === item.decision_id}
                    style={{
                      backgroundColor: '#16a34a',
                      border: '1px solid #15803d',
                      color: '#ffffff',
                      borderRadius: 8,
                      padding: '8px 15px',
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: (approvingId === item.decision_id || cancellingId === item.decision_id) ? 'not-allowed' : 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      boxShadow: '0 1px 3px rgba(22, 163, 74, 0.3)',
                      transition: 'all 0.15s ease'
                    }}
                    onMouseEnter={e => {
                      if (!approvingId && !cancellingId) (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#15803d';
                    }}
                    onMouseLeave={e => {
                      if (!approvingId && !cancellingId) (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#16a34a';
                    }}
                    title="Approve and execute immediately without waiting for the countdown timer"
                  >
                    {approvingId === item.decision_id ? (
                      <>
                        <RefreshCw size={13} className="animate-spin" />
                        <span>Approving...</span>
                      </>
                    ) : (
                      <>
                        <Check size={14} strokeWidth={3} />
                        <span>Approve Action</span>
                      </>
                    )}
                  </button>

                  {/* Cancel Button */}
                  <button
                    onClick={() => handleCancel(item.decision_id, item.instance_id)}
                    disabled={cancellingId === item.decision_id || approvingId === item.decision_id}
                    style={{
                      backgroundColor: '#ffffff',
                      border: '1px solid #fca5a5',
                      color: '#dc2626',
                      borderRadius: 8,
                      padding: '8px 14px',
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: (cancellingId === item.decision_id || approvingId === item.decision_id) ? 'not-allowed' : 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      transition: 'all 0.15s ease'
                    }}
                    onMouseEnter={e => {
                      if (!cancellingId && !approvingId) (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#fee2e2';
                    }}
                    onMouseLeave={e => {
                      if (!cancellingId && !approvingId) (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#ffffff';
                    }}
                    title="Cancel this action and keep resource unchanged"
                  >
                    <X size={13} />
                    <span>{cancellingId === item.decision_id ? 'Cancelling...' : 'Cancel Action'}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* ━━━ ACTIVITY DELTA / ABORTED SPIKE ALERTS ━━━ */}
      {visibleAlerts.map(alert => (
        <div
          key={alert.decision_id}
          style={{
            backgroundColor: '#ffffff',
            border: '1px solid #bfdbfe',
            borderRadius: 12,
            padding: '12px 18px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 14,
            boxShadow: '0 4px 12px rgba(37, 99, 235, 0.05)'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
            <div style={{
              width: 36,
              height: 36,
              borderRadius: 8,
              backgroundColor: '#eff6ff',
              color: '#2563eb',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0
            }}>
              <ShieldAlert size={18} />
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span style={{ fontSize: 12, fontWeight: 800, color: '#1d4ed8', textTransform: 'uppercase' }}>
                  Execution Prevented (Activity Change Detected)
                </span>
                <span style={{ fontSize: 12, color: '#64748b' }}>
                  Resource: <strong style={{ color: '#0f172a' }}>{alert.instance_id}</strong>
                </span>
              </div>
              <div style={{ fontSize: 12, color: '#334155', lineHeight: 1.4 }}>
                {alert.reason}
              </div>
            </div>
          </div>

          <button
            onClick={() => setDismissedAlerts(prev => [...prev, alert.decision_id])}
            style={{
              background: 'none',
              border: 'none',
              color: '#94a3b8',
              cursor: 'pointer',
              padding: 6,
              borderRadius: 6,
              display: 'flex',
              alignItems: 'center',
              transition: 'all 0.15s ease'
            }}
            onMouseEnter={e => {
              (e.currentTarget as HTMLButtonElement).style.color = '#0f172a';
              (e.currentTarget as HTMLButtonElement).style.backgroundColor = '#f1f5f9';
            }}
            onMouseLeave={e => {
              (e.currentTarget as HTMLButtonElement).style.color = '#94a3b8';
              (e.currentTarget as HTMLButtonElement).style.backgroundColor = 'transparent';
            }}
            title="Dismiss notification"
          >
            <X size={15} />
          </button>
        </div>
      ))}

    </div>
  );
};
