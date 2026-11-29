import React, { useState, useEffect } from 'react';
import { PlayCircle, CheckCircle2, Loader2, Calendar, AlertTriangle, XCircle } from 'lucide-react';
import { API_BASE_URL } from '../config';

interface PipelineProps {
  showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void;
}

export const Pipeline: React.FC<PipelineProps> = ({ showToast }) => {
  const [orchestrating, setOrchestrating] = useState<boolean>(false);
  const [currentStepKey, setCurrentStepKey] = useState<string>('');
  const [executionTimes, setExecutionTimes] = useState<Record<string, number>>({});
  const [progressPercent, setProgressPercent] = useState<number>(0);

  // Last run metadata
  const [lastRunTimestamp, setLastRunTimestamp] = useState<string | null>(null);
  const [lastRunStatus, setLastRunStatus] = useState<string | null>(null);
  const [lastRunDurationMs, setLastRunDurationMs] = useState<number | null>(null);

  // Diagnostics and warnings states
  const [warnings, setWarnings] = useState<any[]>([]);
  const [failedStage, setFailedStage] = useState<string | null>(null);
  const [completedStages, setCompletedStages] = useState<string[]>([]);
  const [skippedStages, setSkippedStages] = useState<string[]>([]);
  const [percentageAtFailure, setPercentageAtFailure] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [stageStatuses, setStageStatuses] = useState<Record<string, string>>({});

  const steps = [
    { 
      label: 'Collect AWS Resources', 
      key: 'collect_resources',
      desc: 'Pull raw cloud resource configuration & inventory across EC2, S3, and Lambda'
    },
    { 
      label: 'Data Preprocessing', 
      key: 'preprocessing',
      desc: 'Clean, normalize, and process CloudWatch telemetry logs & CPU/Memory time-series'
    },
    { 
      label: 'Rule Engine', 
      key: 'rule_engine',
      desc: 'Deterministic heuristics evaluating idle, rightsizing, and lifecycle triggers'
    },
    { 
      label: 'AI Analytics', 
      key: 'ai_analytics',
      desc: 'Train predictive models and forecast utilization with anomaly detection'
    },
    { 
      label: 'Decision Engine', 
      key: 'decision_engine',
      desc: 'Multi-factor recommendation synthesis, alternative scenarios, and risk scoring'
    },
    { 
      label: 'Policy Engine', 
      key: 'policy_engine',
      desc: 'Enforce organizational guardrails, governance boundaries, and compliance constraints'
    },
    { 
      label: 'ROI Refresh', 
      key: 'roi_refresh',
      desc: 'Recalculate financial savings, update baseline spend, and sync dashboard metrics'
    }
  ];

  const stageToKeyMap: Record<string, string> = {
    "Collect Resources (EC2)": "collect_resources",
    "Collect Resources (S3)": "collect_resources",
    "Collect Resources (Lambda)": "collect_resources",
    "Collect Resources": "collect_resources",
    "Preprocessing": "preprocessing",
    "Data Preprocessing": "preprocessing",
    "Rule Engine": "rule_engine",
    "AI Analytics": "ai_analytics",
    "Decision Engine": "decision_engine",
    "Policy Engine": "policy_engine",
    "ROI Refresh": "roi_refresh",
    "Completed": "completed"
  };

  const updateProgressState = (data: any) => {
    const status = data.status;
    const stageName = data.current_stage;
    const percent = data.percentage || 0;
    const timings = data.timings || {};

    setProgressPercent(percent);
    setLastRunTimestamp(data.last_run_timestamp);
    setLastRunStatus(data.last_run_status);
    setLastRunDurationMs(data.last_run_duration_ms);
    
    // Set warning/error diagnostics
    setWarnings(data.warnings || []);
    setFailedStage(data.failed_stage || null);
    setCompletedStages(data.completed_stages || []);
    setSkippedStages(data.skipped_stages || []);
    setPercentageAtFailure(data.percentage_at_failure || null);
    setErrorMessage(data.error_message || null);
    setStageStatuses(data.stage_statuses || {});

    if (status === 'running') {
      setOrchestrating(true);
      const activeKey = stageToKeyMap[stageName] || '';
      setCurrentStepKey(activeKey);
    } else {
      setOrchestrating(false);
      setCurrentStepKey('');
      if (status === 'completed' || status === 'completed_with_warnings' || data.last_run_status === 'completed' || data.last_run_status === 'completed_with_warnings') {
        setProgressPercent(100);
      }
    }

    // Map timing durations (in ms) to step keys
    const mappedTimes: Record<string, number> = {};
    steps.forEach(s => {
      if (s.key === 'collect_resources') {
        mappedTimes[s.key] = timings['collect_resources'] || timings['Collect Resources'] || 0;
      } else {
        const val = timings[s.key] !== undefined 
          ? timings[s.key] 
          : (timings[s.label] !== undefined ? timings[s.label] : (timings['preprocessing'] || 0));
        mappedTimes[s.key] = val;
      }
    });
    setExecutionTimes(mappedTimes);
  };

  const pollProgress = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/system/progress`);
      if (!res.ok) throw new Error("Failed to fetch progress status");
      const data = await res.json();
      updateProgressState(data);
    } catch (err: any) {
      console.error("Progress poll error:", err);
    }
  };

  useEffect(() => {
    const fetchInitialData = async () => {
      try {
        const progRes = await fetch(`${API_BASE_URL}/system/progress`);
        if (progRes.ok) {
          const progData = await progRes.json();
          updateProgressState(progData);
        }
      } catch (err) {
        console.error("Failed to load initial page details:", err);
      }
    };

    fetchInitialData();

    // Continuous pulse polling: 1s when active execution is running, 5s idle pulse to detect background scheduler runs
    const intervalMs = orchestrating ? 1000 : 5000;
    const intervalId = setInterval(pollProgress, intervalMs);

    return () => clearInterval(intervalId);
  }, [orchestrating]);

  const handleRunCompleteAnalysis = async () => {
    setOrchestrating(true);
    setCurrentStepKey(steps[0].key);
    setProgressPercent(0);
    setExecutionTimes({});
    setWarnings([]);
    setErrorMessage(null);
    setFailedStage(null);

    showToast("Starting complete system analysis pipeline...", "warning");

    try {
      const res = await fetch(`${API_BASE_URL}/system/orchestrate`, {
        method: 'POST'
      });
      if (res.status === 409) {
        showToast("Pipeline is already running in the background.", "warning");
        return;
      }
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || `Server responded with status ${res.status}`);
      }
    } catch (err: any) {
      showToast("Failed to start analysis: " + err.message, "error");
      setOrchestrating(false);
      setCurrentStepKey('');
    }
  };

  const getStepStatus = (stepKey: string) => {
    if (orchestrating) {
      if (stepKey === currentStepKey) return "running";
      const stepIdx = steps.findIndex(s => s.key === stepKey);
      const currentIdx = steps.findIndex(s => s.key === currentStepKey);
      if (stepIdx < currentIdx) return "completed";
      return "pending";
    }

    if (stepKey === "collect_resources") {
      const ec2 = stageStatuses["Collect Resources (EC2)"];
      const s3 = stageStatuses["Collect Resources (S3)"];
      const lambda = stageStatuses["Collect Resources (Lambda)"];
      if (ec2 === "failed" || s3 === "failed" || lambda === "failed") return "failed";
      if (ec2 === "completed" && s3 === "completed" && lambda === "completed") return "completed";
      if (ec2 === "skipped" || s3 === "skipped" || lambda === "skipped") return "skipped";
      if (completedStages.includes("Collect Resources (EC2)") || (lastRunStatus === 'completed' && !failedStage)) return "completed";
      return "ready";
    }

    const backendKeyMap: Record<string, string[]> = {
      "preprocessing": ["Preprocessing", "Data Preprocessing"],
      "rule_engine": ["Rule Engine"],
      "ai_analytics": ["AI Analytics"],
      "decision_engine": ["Decision Engine"],
      "policy_engine": ["Policy Engine"],
      "roi_refresh": ["ROI Refresh"]
    };

    const aliases = backendKeyMap[stepKey] || [];
    for (const a of aliases) {
      if (stageStatuses[a]) return stageStatuses[a];
      if (completedStages.includes(a)) return "completed";
    }

    if (lastRunStatus === 'completed' && !failedStage) return "completed";
    return "ready";
  };

  const getStatusColor = (status: string | null) => {
    if (status === 'completed') return 'var(--success)';
    if (status === 'completed_with_warnings') return 'var(--warning)';
    if (status === 'failed') return 'var(--danger)';
    return 'var(--text-muted)';
  };

  return (
    <div className="dashboard-content animate-fade-in" style={{ maxWidth: '840px', margin: '0 auto', padding: '16px 24px' }}>

      {/* Orchestrator Banner */}
      <div className="panel-card" style={{
        background: 'linear-gradient(135deg, rgba(59, 130, 246, 0.08) 0%, rgba(6, 182, 212, 0.04) 100%)',
        border: '1px solid var(--border-glow)',
        padding: '30px',
        textAlign: 'center',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: '20px',
        borderRadius: 'var(--radius-lg)'
      }}>
        <div style={{
          width: '64px',
          height: '64px',
          borderRadius: '50%',
          backgroundColor: 'var(--primary-glow)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: 'var(--primary)'
        }}>
          <PlayCircle size={32} className={orchestrating ? "animate-spin" : ""} />
        </div>
        <div>
          <h2 style={{ fontSize: '18px', fontWeight: 800, color: 'var(--text-main)', marginBottom: '8px' }}>
            System Orchestration Engine
          </h2>
          <p style={{ fontSize: '13px', color: 'var(--text-muted)', maxWidth: '550px', lineHeight: '1.6' }}>
            Execute the complete integration pipeline sequentially. The engine pulls raw telemetry, preprocesses logs, flags optimization heuristics, runs AI prediction analytics, generates decisions, validates policies, and compiles ROI.
          </p>
        </div>
        <button
          onClick={handleRunCompleteAnalysis}
          disabled={orchestrating}
          className="btn-primary"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            padding: '12px 28px',
            fontSize: '13px',
            fontWeight: 700,
            textTransform: 'uppercase',
            letterSpacing: '0.5px'
          }}
        >
          {orchestrating ? (
            <>
              <Loader2 size={16} className="animate-spin" />
              <span>Analyzing Pipeline...</span>
            </>
          ) : (
            <>
              <PlayCircle size={16} />
              <span>Run Complete Analysis</span>
            </>
          )}
        </button>
      </div>

      {/* Progress Bar & Last Run Summary */}
      {(orchestrating || progressPercent > 0) && (
        <div className="panel-card" style={{ marginTop: '24px', padding: '24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
            <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-main)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Overall Progress
            </span>
            <span style={{ fontSize: '14px', fontWeight: 800, color: 'var(--primary)' }}>
              {progressPercent}%
            </span>
          </div>
          <div style={{ width: '100%', height: '8px', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '4px', overflow: 'hidden' }}>
            <div style={{
              width: `${progressPercent}%`,
              height: '100%',
              background: 'linear-gradient(90deg, var(--primary) 0%, #06b6d4 100%)',
              transition: 'width 0.4s ease-out',
              boxShadow: '0 0 10px rgba(59, 130, 246, 0.5)'
            }} />
          </div>
        </div>
      )}

      {/* Last Run Statistics */}
      {lastRunTimestamp && (
        <div className="panel-card" style={{ marginTop: '24px', padding: '16px 24px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '12px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Calendar size={14} style={{ color: 'var(--text-muted)' }} />
            <span style={{ color: 'var(--text-muted)' }}>Last run:</span>
            <span style={{ fontWeight: 600, color: 'var(--text-main)' }}>
              {new Date(lastRunTimestamp).toLocaleString()}
            </span>
          </div>
          <div style={{ display: 'flex', gap: '16px' }}>
            <div>
              <span style={{ color: 'var(--text-muted)' }}>Status: </span>
              <span style={{
                fontWeight: 700,
                color: getStatusColor(lastRunStatus),
                textTransform: 'uppercase'
              }}>
                {lastRunStatus?.replace(/_/g, ' ')}
              </span>
            </div>
            <div>
              <span style={{ color: 'var(--text-muted)' }}>Duration: </span>
              <span style={{ fontWeight: 600, color: 'var(--text-main)', fontFamily: 'var(--font-mono)' }}>
                {lastRunDurationMs ? `${(lastRunDurationMs / 1000).toFixed(2)}s` : '0s'}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Diagnostics / Error Panel */}
      {lastRunStatus === 'failed' && errorMessage && (
        <div className="panel-card" style={{
          marginTop: '24px',
          padding: '20px',
          border: '1px solid var(--danger)',
          backgroundColor: 'rgba(239, 68, 68, 0.05)',
          borderRadius: 'var(--radius-md)'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--danger)', fontWeight: 700, fontSize: '13px', marginBottom: '8px' }}>
            <XCircle size={16} />
            <span>Orchestration Pipeline Failed at stage '{failedStage}'</span>
          </div>
          <p style={{ fontSize: '12px', color: 'var(--text-main)', margin: 0, lineHeight: 1.5 }}>
            {errorMessage}
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '16px', fontSize: '11px', color: 'var(--text-muted)', marginTop: '12px', borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: '10px' }}>
            <span><strong>Completed Stages:</strong> {completedStages.length > 0 ? completedStages.join(', ') : 'None'}</span>
            <span><strong>Skipped Stages:</strong> {skippedStages.length > 0 ? skippedStages.join(', ') : 'None'}</span>
            {percentageAtFailure !== null && (
              <span><strong>Progress at Failure:</strong> {percentageAtFailure}%</span>
            )}
          </div>
        </div>
      )}

      {/* Recoverable Warnings Panel */}
      {warnings.length > 0 && (
        <div className="panel-card" style={{
          marginTop: '24px',
          padding: '20px',
          border: '1px solid var(--warning)',
          backgroundColor: 'rgba(245, 158, 11, 0.05)',
          borderRadius: 'var(--radius-md)'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--warning)', fontWeight: 700, fontSize: '13px', marginBottom: '8px' }}>
            <AlertTriangle size={16} />
            <span>Degraded Pipeline Execution (Recoverable Warnings)</span>
          </div>
          <ul style={{ margin: 0, paddingLeft: '20px', fontSize: '12px', color: 'var(--text-main)', display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {warnings.map((w, idx) => (
              <li key={idx}>
                <span style={{ color: 'var(--warning)', fontWeight: 'bold' }}>[{w.stage}]</span> {w.warning}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Pipeline Execution Flow: Always Visible */}
      <div className="panel-card" style={{ marginTop: '24px', padding: '24px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
          <div>
            <h3 style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-main)', margin: 0, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              System Pipeline Execution Flow
            </h3>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '4px 0 0 0' }}>
              Sequential multi-stage architecture connecting cloud telemetry ingestion, rule heuristics, AI forecasting, and policy enforcement.
            </p>
          </div>
          {lastRunStatus && (
            <span style={{
              fontSize: '11px',
              fontWeight: 700,
              textTransform: 'uppercase',
              letterSpacing: '0.4px',
              padding: '3px 10px',
              borderRadius: '6px',
              backgroundColor: lastRunStatus === 'completed' ? 'rgba(34, 197, 94, 0.1)' : 'rgba(239, 68, 68, 0.1)',
              color: lastRunStatus === 'completed' ? 'var(--success)' : 'var(--danger)',
              border: `1px solid ${lastRunStatus === 'completed' ? 'var(--success)' : 'var(--danger)'}`
            }}>
              {lastRunStatus.replace(/_/g, ' ')}
            </span>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {steps.map((step, idx) => {
            const statusState = getStepStatus(step.key);
            const timeSpent = executionTimes[step.key];
            
            let icon: any = idx + 1;
            let iconColor = 'var(--text-muted)';
            let iconBg = 'rgba(255,255,255,0.04)';
            let textColor = 'var(--text-main)';
            let borderCol = 'var(--border-subtle)';

            if (statusState === 'running') {
              icon = <Loader2 size={13} className="animate-spin" />;
              iconColor = 'var(--primary)';
              iconBg = 'var(--primary-glow)';
              textColor = 'var(--text-main)';
              borderCol = 'var(--primary)';
            } else if (statusState === 'completed') {
              icon = <CheckCircle2 size={15} style={{ color: 'var(--success)' }} />;
              iconColor = 'var(--success)';
              iconBg = 'rgba(34, 197, 94, 0.1)';
              textColor = 'var(--text-main)';
              borderCol = 'rgba(34, 197, 94, 0.3)';
            } else if (statusState === 'completed_with_warnings') {
              icon = <AlertTriangle size={15} style={{ color: 'var(--warning)' }} />;
              iconColor = 'var(--warning)';
              iconBg = 'var(--warning-glow)';
              textColor = 'var(--text-main)';
              borderCol = 'var(--warning)';
            } else if (statusState === 'failed') {
              icon = <XCircle size={15} style={{ color: 'var(--danger)' }} />;
              iconColor = 'var(--danger)';
              iconBg = 'rgba(239, 68, 68, 0.15)';
              textColor = 'var(--text-main)';
              borderCol = 'var(--danger)';
            } else if (statusState === 'skipped') {
              icon = "-";
              textColor = 'var(--text-muted)';
            }

            return (
              <div key={idx} style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '12px 16px',
                borderRadius: 'var(--radius-md)',
                backgroundColor: statusState === 'running' ? 'rgba(59, 130, 246, 0.05)' : (statusState === 'completed' ? 'rgba(34, 197, 94, 0.02)' : 'rgba(255, 255, 255, 0.01)'),
                border: '1px solid',
                borderColor: borderCol,
                transition: 'all 0.25s ease'
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
                  <div style={{
                    width: '28px',
                    height: '28px',
                    borderRadius: '50%',
                    backgroundColor: iconBg,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: iconColor,
                    fontSize: '12px',
                    fontWeight: 700,
                    flexShrink: 0
                  }}>
                    {icon}
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <span style={{
                        fontSize: '14px',
                        fontWeight: 700,
                        color: textColor
                      }}>
                        {step.label}
                      </span>
                      {statusState === 'completed_with_warnings' && (
                        <span style={{ fontSize: '11px', color: 'var(--warning)', fontWeight: 600 }}>
                          (degraded)
                        </span>
                      )}
                      {statusState === 'skipped' && (
                        <span style={{ fontSize: '11px', color: 'var(--text-dark)', fontWeight: 600 }}>
                          (skipped)
                        </span>
                      )}
                    </div>
                    <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                      {step.desc}
                    </span>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexShrink: 0, marginLeft: '16px' }}>
                  {statusState === 'running' && (
                    <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--primary)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                      Processing...
                    </span>
                  )}
                  {(statusState === 'completed' || statusState === 'completed_with_warnings') && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', color: 'var(--success)' }}>
                      <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 700 }}>
                        {timeSpent !== undefined && timeSpent > 0 ? `${timeSpent.toFixed(1)}ms` : 'Ready'}
                      </span>
                    </div>
                  )}
                  {statusState === 'ready' && (
                    <span style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.4px', backgroundColor: 'rgba(255,255,255,0.04)', padding: '2px 8px', borderRadius: '4px' }}>
                      Ready
                    </span>
                  )}
                  {statusState === 'pending' && (
                    <span style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
                      Queued
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

    </div>
  );
};
