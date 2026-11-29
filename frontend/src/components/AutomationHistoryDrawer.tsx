import React, { useEffect, useRef } from 'react';
import { PowerOff, ShieldAlert, CheckCircle2, Clock, X, Zap, ArrowDownCircle, RefreshCw, Cpu } from 'lucide-react';

export interface AuditItem {
  id: number;
  instance_id: string;
  action: string;
  status: string;
  execution_type: string;
  operator: string;
  details: string;
  created_at: string;
}

interface AutomationHistoryDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  logs: AuditItem[];
  loading: boolean;
  onRefresh: () => void;
}

export const AutomationHistoryDrawer: React.FC<AutomationHistoryDrawerProps> = ({
  isOpen,
  onClose,
  logs,
  loading,
  onRefresh,
}) => {
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        onClose();
      }
    };

    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const formatTimestamp = (isoString: string) => {
    try {
      const date = new Date(isoString);
      return date.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: true,
      });
    } catch {
      return isoString;
    }
  };

  const getActionBadge = (action: string, status: string, instanceId?: string, details?: string) => {
    const actUpper = action.toUpperCase();
    const stUpper = status.toUpperCase();
    const instLower = (instanceId || '').toLowerCase();
    const detLower = (details || '').toLowerCase();

    if (stUpper === 'BLOCKED') {
      return {
        label: 'PROTECTED / ABORTED',
        icon: <ShieldAlert size={12} />,
        bg: 'rgba(239, 68, 68, 0.15)',
        color: '#f87171',
        border: 'rgba(239, 68, 68, 0.3)',
      };
    }

    // S3 Storage Actions
    if (instLower.includes('s3') || actUpper.includes('S3') || detLower.includes('bucket') || actUpper.includes('GLACIER') || actUpper.includes('TIER')) {
      return {
        label: 'S3 TIER TRANSITION',
        icon: <ArrowDownCircle size={12} />,
        bg: 'rgba(6, 182, 212, 0.15)',
        color: '#22d3ee',
        border: 'rgba(6, 182, 212, 0.3)',
      };
    }

    // Lambda Serverless Actions
    if (instLower.includes('lambda') || actUpper.includes('LAMBDA') || detLower.includes('invocation')) {
      return {
        label: 'LAMBDA MEMORY OPTIMIZED',
        icon: <Cpu size={12} />,
        bg: 'rgba(16, 185, 129, 0.15)',
        color: '#34d399',
        border: 'rgba(16, 185, 129, 0.3)',
      };
    }

    // EC2 Actions
    if (actUpper.includes('STOP')) {
      return {
        label: 'EC2 AUTO-STOP',
        icon: <PowerOff size={12} />,
        bg: 'rgba(239, 68, 68, 0.15)',
        color: '#f87171',
        border: 'rgba(239, 68, 68, 0.3)',
      };
    }

    if (actUpper.includes('START')) {
      return {
        label: 'EC2 SCHEDULED START',
        icon: <Zap size={12} />,
        bg: 'rgba(16, 185, 129, 0.15)',
        color: '#34d399',
        border: 'rgba(16, 185, 129, 0.3)',
      };
    }

    if (actUpper.includes('RESIZE') || actUpper.includes('RIGHTSIZE')) {
      return {
        label: 'EC2 RIGHTSIZED',
        icon: <Cpu size={12} />,
        bg: 'rgba(59, 130, 246, 0.15)',
        color: '#60a5fa',
        border: 'rgba(59, 130, 246, 0.3)',
      };
    }

    return {
      label: actUpper,
      icon: <CheckCircle2 size={12} />,
      bg: 'rgba(16, 185, 129, 0.15)',
      color: '#34d399',
      border: 'rgba(16, 185, 129, 0.3)',
    };
  };

  const formatLogDetails = (item: AuditItem) => {
    const isS3 = item.instance_id?.toLowerCase().includes('s3') || item.action.toUpperCase().includes('S3');
    if (isS3) {
      if (item.details?.toLowerCase().includes('stopped') || item.details?.toLowerCase().includes('idle') || item.action.toUpperCase().includes('STOP')) {
        return 'Storage class transitioned to Infrequent Access / Glacier to reduce idle storage cost.';
      }
    }
    return item.details;
  };

  return (
    <div
      ref={dropdownRef}
      style={{
        position: 'absolute',
        top: 'calc(100% + 14px)',
        right: '0',
        width: '460px',
        maxHeight: '560px',
        backgroundColor: 'rgba(10, 14, 23, 0.97)',
        backdropFilter: 'blur(20px)',
        border: '1px solid rgba(59, 130, 246, 0.3)',
        borderRadius: '14px',
        boxShadow: '0 20px 50px rgba(0, 0, 0, 0.7), 0 0 30px rgba(59, 130, 246, 0.15)',
        display: 'flex',
        flexDirection: 'column',
        zIndex: 1000,
        overflow: 'hidden',
        animation: 'fadeIn 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
      }}
    >
      {/* Drawer Header */}
      <div
        style={{
          padding: '16px 20px',
          borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          backgroundColor: 'rgba(17, 24, 39, 0.75)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <div
            style={{
              width: '28px',
              height: '28px',
              borderRadius: '8px',
              backgroundColor: 'rgba(59, 130, 246, 0.15)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#60a5fa',
            }}
          >
            <Zap size={16} />
          </div>
          <div>
            <div style={{ fontSize: '14px', fontWeight: 800, color: '#f8fafc', letterSpacing: '-0.01em' }}>
              Automated Action & Stop History
            </div>
            <div style={{ fontSize: '11px', color: '#94a3b8' }}>
              Real-time audit log of automated and scheduled actions
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <button
            onClick={onRefresh}
            disabled={loading}
            title="Refresh history"
            style={{
              background: 'none',
              border: 'none',
              color: '#94a3b8',
              cursor: loading ? 'not-allowed' : 'pointer',
              padding: '6px',
              borderRadius: '6px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transition: 'all 0.15s ease',
            }}
            onMouseEnter={(e) => (e.currentTarget.style.color = '#f8fafc')}
            onMouseLeave={(e) => (e.currentTarget.style.color = '#94a3b8')}
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>

          <button
            onClick={onClose}
            title="Close"
            style={{
              background: 'none',
              border: 'none',
              color: '#94a3b8',
              cursor: 'pointer',
              padding: '6px',
              borderRadius: '6px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transition: 'all 0.15s ease',
            }}
            onMouseEnter={(e) => (e.currentTarget.style.color = '#f8fafc')}
            onMouseLeave={(e) => (e.currentTarget.style.color = '#94a3b8')}
          >
            <X size={16} />
          </button>
        </div>
      </div>

      {/* Drawer Content */}
      <div
        style={{
          padding: '16px',
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
          maxHeight: '460px',
        }}
      >
        {loading && logs.length === 0 ? (
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '40px 20px',
              gap: '12px',
              color: '#94a3b8',
              fontSize: '13px',
            }}
          >
            <RefreshCw size={24} className="animate-spin" style={{ color: '#60a5fa' }} />
            <span>Fetching action audit trail...</span>
          </div>
        ) : logs.length === 0 ? (
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '40px 20px',
              gap: '10px',
              color: '#94a3b8',
              textAlign: 'center',
            }}
          >
            <CheckCircle2 size={32} style={{ color: '#34d399', opacity: 0.8 }} />
            <div style={{ fontSize: '13px', fontWeight: 700, color: '#f1f5f9' }}>
              No automated stops or actions recorded yet
            </div>
            <div style={{ fontSize: '11px', color: '#64748b', maxWidth: '300px', lineHeight: 1.4 }}>
              When idle instances or resources are automatically stopped, tiered, or resized by policy, exact timestamps and telemetry reasons will appear here.
            </div>
          </div>
        ) : (
          logs.map((item) => {
            const badge = getActionBadge(item.action, item.status, item.instance_id, item.details);
            const resolvedDetails = formatLogDetails(item);
            return (
              <div
                key={item.id}
                style={{
                  backgroundColor: 'rgba(255, 255, 255, 0.03)',
                  border: '1px solid rgba(255, 255, 255, 0.06)',
                  borderRadius: '10px',
                  padding: '14px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '8px',
                  transition: 'border-color 0.15s ease',
                }}
                onMouseEnter={(e) => (e.currentTarget.style.borderColor = 'rgba(59, 130, 246, 0.35)')}
                onMouseLeave={(e) => (e.currentTarget.style.borderColor = 'rgba(255, 255, 255, 0.06)')}
              >
                {/* Item Top: Badge, Resource ID & Time */}
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '5px',
                        padding: '3px 8px',
                        borderRadius: '6px',
                        fontSize: '10px',
                        fontWeight: 800,
                        backgroundColor: badge.bg,
                        color: badge.color,
                        border: `1px solid ${badge.border}`,
                        letterSpacing: '0.04em',
                      }}
                    >
                      {badge.icon}
                      {badge.label}
                    </span>

                    <span
                      style={{
                        fontFamily: 'var(--font-mono, monospace)',
                        fontSize: '12px',
                        fontWeight: 700,
                        color: '#f8fafc',
                      }}
                    >
                      {item.instance_id}
                    </span>
                  </div>

                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '4px',
                      fontSize: '11px',
                      color: '#94a3b8',
                      fontFamily: 'var(--font-mono, monospace)',
                    }}
                  >
                    <Clock size={11} />
                    <span>{formatTimestamp(item.created_at)}</span>
                  </div>
                </div>

                {/* Item Details: Why it was stopped / telemetry issue */}
                <div
                  style={{
                    fontSize: '12px',
                    color: '#cbd5e1',
                    lineHeight: '1.5',
                    backgroundColor: 'rgba(0, 0, 0, 0.3)',
                    padding: '8px 10px',
                    borderRadius: '6px',
                    borderLeft: `3px solid ${badge.color}`,
                  }}
                >
                  {resolvedDetails}
                </div>

                {/* Item Footer: Execution Type & Operator */}
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    fontSize: '10px',
                    color: '#64748b',
                    fontWeight: 600,
                    paddingTop: '2px',
                  }}
                >
                  <span>
                    Operator: <strong style={{ color: '#94a3b8' }}>{item.operator}</strong>
                  </span>
                  <span>
                    Execution:{' '}
                    <strong
                      style={{
                        color: item.execution_type === 'AUTOMATED' ? '#60a5fa' : '#a78bfa',
                      }}
                    >
                      {item.execution_type}
                    </strong>
                  </span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
