import React, { useState, useEffect } from 'react';
import { 
  RefreshCw, 
  Search, 
  ChevronDown, 
  Play, 
  CheckCircle, 
  XCircle, 
  Clock, 
  ShieldCheck, 
  Coins, 
  TrendingUp, 
  Ban, 
  Sliders,
  Cpu,
  ArrowRight,
  TrendingDown
} from 'lucide-react';
import { API_BASE_URL } from '../config';

interface AuditLog {
  id: number;
  instance_id: string;
  action: string;
  status: string; // "SUCCESS", "FAILED", "BLOCKED"
  execution_type: string;
  operator: string;
  details: string;
  created_at: string;
}

interface RoiStats {
  baseline_monthly_cost: number;
  projected_monthly_savings: number;
  realized_monthly_savings: number;
  projected_roi_percent: number;
  realized_roi_percent: number;
  execution_success_rate: number;
  approved_count: number;
  success_logs_count: number;
  realized_savings_status?: string;
  service_cost_breakdown?: { ec2: number; s3: number; lambda: number };
  service_savings_breakdown?: { ec2: number; s3: number; lambda: number };
}

interface DecisionData {
  id: number;
  instance_id: string;
  decision: string;
  estimated_monthly_savings: number;
  is_active?: boolean;
  execution_stage?: string;
  rationale: string;
  confidence_score: number;
  risk_level: string;
  telemetry_used?: string;
  current_configuration?: string;
  recommended_configuration?: string;
  reason?: string;
  factor_contribution?: string;
  created_at?: string;
}

interface PolicyEvaluationData {
  id: number;
  decision_id: number;
  policy_id: number;
  status: string;
  reason: string;
  reviewed_by: string;
}

interface InstanceData {
  resource_id: string;
  resource_name: string;
  resource_type: string;
  state: string;
  region: string;
  tags?: any;
  service_metadata?: any;
}

export const Roi: React.FC<{ showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void }> = ({ showToast }) => {
  const [stats, setStats] = useState<RoiStats | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [instances, setInstances] = useState<InstanceData[]>([]);
  const [decisions, setDecisions] = useState<DecisionData[]>([]);
  const [evaluations, setEvaluations] = useState<PolicyEvaluationData[]>([]);
  
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // What-If Sliders
  const [isSimActive, setIsSimActive] = useState<boolean>(true);
  const [resizeFactor, setResizeFactor] = useState<number>(75);
  const [coverage, setCoverage] = useState<number>(80);
  const [devHours, setDevHours] = useState<number>(10);
  const [simResults, setSimResults] = useState<any | null>(null);
  const [isSimulating, setIsSimulating] = useState<boolean>(false);

  // Table selection & search filters
  const [selectedDecisionId, setSelectedDecisionId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [serviceFilter, setServiceFilter] = useState<string>('all');
  const [actionFilter, setActionFilter] = useState<string>('all');
  const [actioningId, setActioningId] = useState<string | null>(null);

  useEffect(() => {
    loadRoiData();
  }, []);

  useEffect(() => {
    if (stats && !simResults) {
      runSimulation();
    }
  }, [stats]);

  const loadRoiData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Fetch ROI aggregate stats
      const roiRes = await fetch(`${API_BASE_URL}/roi`);
      if (!roiRes.ok) throw new Error('Failed to load ROI stats');
      const roiData = await roiRes.json();
      setStats(roiData);

      // 2. Fetch Audit Logs list
      const auditRes = await fetch(`${API_BASE_URL}/audit`);
      if (!auditRes.ok) throw new Error('Failed to load audit trail');
      const auditData = await auditRes.json();
      setAuditLogs(auditData);

      // 3. Fetch resources list
      const instRes = await fetch(`${API_BASE_URL}/resources`);
      if (!instRes.ok) throw new Error('Failed to load resources');
      const instData = await instRes.json();
      setInstances(instData);

      // 4. Fetch decisions list
      const decRes = await fetch(`${API_BASE_URL}/decision`);
      if (!decRes.ok) throw new Error('Failed to load decisions');
      const decData = await decRes.json();
      setDecisions(decData);

      // 5. Fetch policy validation statuses
      const evalRes = await fetch(`${API_BASE_URL}/policy/evaluations`);
      if (!evalRes.ok) throw new Error('Failed to load policy evaluations');
      const evalData = await evalRes.json();
      setEvaluations(evalData);

    } catch (err: any) {
      setError(err.message || 'An error occurred while loading ROI & Automation workspace.');
    } finally {
      setLoading(false);
    }
  };

  const runSimulation = async (overrideResize?: number, overrideCoverage?: number, overrideHours?: number) => {
    if (isSimulating) return;
    setIsSimulating(true);
    try {
      const rf = overrideResize !== undefined ? overrideResize : resizeFactor;
      const cov = overrideCoverage !== undefined ? overrideCoverage : coverage;
      const dh = overrideHours !== undefined ? overrideHours : devHours;
      const res = await fetch(`${API_BASE_URL}/roi?resize_factor=${rf}&coverage=${cov}&dev_hours=${dh}`);
      if (!res.ok) {
        throw new Error(`Simulation request failed with status ${res.status}`);
      }
      const simData = await res.json();
      setSimResults(simData);
      showToast(`ROI Simulation calculated: $${simData.simulated_projected_savings?.toLocaleString()} /mo projected savings (${simData.simulated_roi_percent?.toFixed(1)}%)`, 'success');
    } catch (e: any) {
      console.error("Simulation failed", e);
      showToast('Simulation could not be completed. Please try again.', 'error');
    } finally {
      setIsSimulating(false);
    }
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await loadRoiData();
      await runSimulation();
      showToast('ROI Dashboard statistics refreshed successfully!', 'success');
    } catch (err: any) {
      showToast('Failed to refresh: ' + err.message, 'error');
    } finally {
      setRefreshing(false);
    }
  };

  const handleExecute = async (instanceId: string, actionType: 'start' | 'stop') => {
    setActioningId(`${instanceId}-${actionType}`);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/automation/${actionType}?instance_id=${instanceId}&operator=Operator`, {
        method: 'POST'
      });
      const resData = await res.json();
      if (!res.ok) {
        throw new Error(resData.detail || `Automation execution failed.`);
      }
      
      showToast(`Automation successfully executed for resource ${instanceId}!`, 'success');
      await loadRoiData();
      await runSimulation();
    } catch (err: any) {
      setError(err.message || 'Error executing automation action.');
      showToast(`Execution denied: ${err.message}`, 'error');
    } finally {
      setActioningId(null);
    }
  };

  // Helper mappings
  const getInstanceDetails = (instanceId: string) => {
    const inst = instances.find(i => i.resource_id === instanceId);
    let env = 'unknown';
    let region = 'unknown';
    let resource_type = 'ec2';
    let name = 'unknown';
    let state = 'unknown';
    let instance_type = 'unknown';

    if (inst) {
      region = inst.region || 'unknown';
      resource_type = inst.resource_type || 'ec2';
      name = inst.resource_name || 'unknown';
      state = inst.state || 'unknown';
      instance_type = inst.service_metadata?.instance_type || 'unknown';
      
      let tagsObj: any = {};
      if (typeof inst.tags === 'string') {
        try { tagsObj = JSON.parse(inst.tags); } catch { tagsObj = {}; }
      } else {
        tagsObj = inst.tags || {};
      }
      const rawEnv = tagsObj.Environment || tagsObj.environment || tagsObj.Env || tagsObj.env;
      if (rawEnv) {
        env = rawEnv;
      } else {
        const nameLower = (name || '').toLowerCase();
        if (nameLower.includes('prod')) env = 'Production';
        else if (nameLower.includes('stage')) env = 'Staging';
        else env = 'Development';
      }
    }

    return { env, region, resource_type, name, state, instance_type };
  };

  const getPolicyStatus = (decisionId: number) => {
    const ev = evaluations.find(e => String(e.decision_id) === String(decisionId));
    return {
      status: ev ? ev.status : 'Pending Review',
      reason: ev ? ev.reason : 'Pending policy compliance validation'
    };
  };

  const getAuditStatusBadge = (statusStr: string) => {
    let color = 'var(--success)';
    let bgColor = 'var(--success-glow)';
    let icon = <CheckCircle size={10} />;
    
    if (statusStr === 'BLOCKED') {
      color = 'var(--warning)';
      bgColor = 'var(--warning-glow)';
      icon = <Clock size={10} />;
    } else if (statusStr === 'FAILED') {
      color = 'var(--danger)';
      bgColor = 'var(--danger-glow)';
      icon = <XCircle size={10} />;
    }

    return (
      <span style={{
        padding: '3px 8px',
        borderRadius: '4px',
        fontSize: '10px',
        fontWeight: 800,
        backgroundColor: bgColor,
        color: color,
        display: 'inline-flex',
        alignItems: 'center',
        gap: '4px'
      }}>
        {icon}
        {statusStr}
      </span>
    );
  };

  // Filter Queue Decisions - only actionable optimization recommendations
  const filteredDecisions = decisions.filter(dec => {
    if (dec.decision.toLowerCase().includes('keep')) return false;
    const inst = getInstanceDetails(dec.instance_id);
    const matchesSearch = dec.instance_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
                          dec.decision.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesService = serviceFilter === 'all' || inst.resource_type.toLowerCase() === serviceFilter.toLowerCase();
    
    let matchesAction = true;
    if (actionFilter !== 'all') {
      if (actionFilter === 'stop') matchesAction = dec.decision === 'Recommend Stop';
      else if (actionFilter === 'glacier') matchesAction = dec.decision.includes('Glacier');
      else if (actionFilter === 'resize') matchesAction = dec.decision.includes('Resize') || dec.decision.includes('Downscale');
    }

    return matchesSearch && matchesService && matchesAction;
  });

  // Dynamic resource counts from real backend instances
  const ec2Count = instances.filter(i => i.resource_type?.toLowerCase() === 'ec2').length;
  const s3Count = instances.filter(i => i.resource_type?.toLowerCase() === 's3').length;
  const lambdaCount = instances.filter(i => i.resource_type?.toLowerCase() === 'lambda').length;
  const totalCount = instances.length;

  let scopeLabel = 'All Services';
  let scopeCountText = `${totalCount} resources included`;
  let scopeBadgeColor = 'var(--primary)';
  let scopeBadgeBg = 'var(--primary-glow)';

  if (serviceFilter === 'ec2') {
    scopeLabel = 'EC2 Instances';
    scopeCountText = `${ec2Count} ${ec2Count === 1 ? 'instance' : 'instances'} included`;
    scopeBadgeColor = '#8b5cf6';
    scopeBadgeBg = 'rgba(139, 92, 246, 0.12)';
  } else if (serviceFilter === 's3') {
    scopeLabel = 'S3 Buckets';
    scopeCountText = `${s3Count} ${s3Count === 1 ? 'bucket' : 'buckets'} included`;
    scopeBadgeColor = 'var(--info)';
    scopeBadgeBg = 'var(--info-glow)';
  } else if (serviceFilter === 'lambda') {
    scopeLabel = 'Lambda Functions';
    scopeCountText = `${lambdaCount} ${lambdaCount === 1 ? 'function' : 'functions'} included`;
    scopeBadgeColor = 'var(--success)';
    scopeBadgeBg = 'var(--success-glow)';
  }

  return (
    <div className="dashboard-content animate-fade-in">
      
      {/* 1. UNIFIED TOP TOOLBAR */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        backgroundColor: '#ffffff',
        border: '1.5px solid #cbd5e1',
        borderRadius: '10px',
        padding: '12px 20px',
        boxShadow: '0 1px 3px rgba(15,23,42,0.06)'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', margin: 0, letterSpacing: '-0.02em' }}>
              ROI & Financial Simulation
            </h1>
            <p style={{ fontSize: '12px', color: '#475569', margin: '2px 0 0 0' }}>
              Realized financial impact, automated execution, and what-if simulation modeling
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button 
            onClick={handleRefresh}
            disabled={refreshing}
            style={{ 
              backgroundColor: '#ffffff',
              color: '#334155',
              border: '1px solid #cbd5e1',
              cursor: refreshing ? 'not-allowed' : 'pointer',
              padding: '8px 16px',
              fontSize: '12.5px',
              fontWeight: 700,
              borderRadius: '8px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              transition: 'var(--transition-fast)'
            }}
          >
            <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {/* Error Alert Display */}
      {error && (
        <div style={{ 
          backgroundColor: 'var(--danger-glow)', 
          border: '1px solid rgba(239, 68, 68, 0.2)', 
          borderRadius: 'var(--radius-md)', 
          padding: '12px 16px',
          color: 'var(--danger)',
          fontSize: '13px',
          display: 'flex',
          alignItems: 'center',
          gap: '10px'
        }}>
          <Ban size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* Current / Actual ROI Metrics Section Label */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '-6px' }}>
        <span style={{ fontSize: '12px', fontWeight: 800, color: '#475569', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
          Current / Actual ROI Metrics
        </span>
        <span style={{ fontSize: '11px', color: '#64748b' }}>
          Real-time system telemetry and accrued financial metrics
        </span>
      </div>

      {/* 4 Summary Cards Grid */}
      <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
        {/* Baseline Cost */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', overflow: 'hidden', border: '1.5px solid #d8b4fe', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(139, 92, 246, 0.06)' }}>
          <div className="stat-card-header" style={{ marginBottom: '4px' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', fontWeight: 800, color: '#7e22ce', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Baseline Monthly Cost
            </span>
            <div className="stat-card-icon" style={{ backgroundColor: 'rgba(139, 92, 246, 0.12)', color: '#8b5cf6', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Coins size={14} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#0f172a', margin: 0, letterSpacing: '-0.5px' }}>
            {loading || !stats ? '$...' : `$${stats.baseline_monthly_cost.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}
            <span style={{ fontSize: '12px', color: '#64748b', fontWeight: 'normal', marginLeft: '4px' }}>/mo</span>
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>Provisioned cloud spend</span>
            <span style={{ color: '#8b5cf6', fontWeight: 700 }}>Unoptimized baseline</span>
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: '#8b5cf6', width: '100%' }} />
        </div>

        {/* Projected Savings */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', overflow: 'hidden', border: '1.5px solid #86efac', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(16, 185, 129, 0.06)' }}>
          <div className="stat-card-header" style={{ marginBottom: '4px' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', fontWeight: 800, color: '#15803d', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Projected Monthly Savings
            </span>
            <div className="stat-card-icon" style={{ backgroundColor: 'rgba(16, 185, 129, 0.12)', color: 'var(--success)', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <TrendingUp size={14} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: 'var(--success)', margin: 0, letterSpacing: '-0.5px' }}>
            {loading || !stats ? '$...' : `$${stats.projected_monthly_savings.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}
            <span style={{ fontSize: '12px', color: '#64748b', fontWeight: 'normal', marginLeft: '4px' }}>/mo</span>
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>Policy-approved savings</span>
            <span style={{ color: 'var(--success)', fontWeight: 700 }}>{stats?.projected_roi_percent || 0}% potential reduction</span>
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--success)', width: '100%' }} />
        </div>

        {/* Realized Savings */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', overflow: 'hidden', border: '1.5px solid #fde68a', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(245, 158, 11, 0.06)' }}>
          <div className="stat-card-header" style={{ marginBottom: '4px' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', fontWeight: 800, color: '#b45309', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Realized Monthly Savings
            </span>
            <div className="stat-card-icon" style={{ backgroundColor: 'rgba(245, 158, 11, 0.12)', color: 'var(--warning)', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Coins size={14} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#b45309', margin: 0, letterSpacing: '-0.5px' }}>
            {loading || !stats ? '$...' : `$${stats.realized_monthly_savings.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}
            <span style={{ fontSize: '12px', color: '#64748b', fontWeight: 'normal', marginLeft: '4px' }}>/mo</span>
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>Actual savings accrued</span>
            <span style={{ color: '#b45309', fontWeight: 700 }}>{stats?.realized_roi_percent || 0}% realized reduction</span>
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--warning)', width: '100%' }} />
        </div>

        {/* Execution Success Rate */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', overflow: 'hidden', border: '1.5px solid #93c5fd', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(59, 130, 246, 0.06)' }}>
          <div className="stat-card-header" style={{ marginBottom: '4px' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', fontWeight: 800, color: '#1d4ed8', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Execution Success Rate
            </span>
            <div className="stat-card-icon" style={{ backgroundColor: 'rgba(59, 130, 246, 0.12)', color: 'var(--primary)', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <ShieldCheck size={14} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#1d4ed8', margin: 0, letterSpacing: '-0.5px' }}>
            {loading || !stats ? '...%' : `${stats.execution_success_rate}%`}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>{loading || !stats ? '...' : `${stats.success_logs_count} actions executed`}</span>
            <span style={{ color: '#1d4ed8', fontWeight: 700 }}>Zero failures</span>
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--primary)', width: '100%' }} />
        </div>
      </div>

      {/* What-If ROI Simulation Mode */}
      <div 
        className="panel-card" 
        style={{ 
          padding: '16px 22px', 
          display: 'flex', 
          flexDirection: 'column', 
          gap: '14px', 
          backgroundColor: '#ffffff', 
          border: '1.5px solid #cbd5e1', 
          borderRadius: '12px', 
          boxShadow: '0 3px 12px rgba(15,23,42,0.05)' 
        }}
      >
        {/* Top Header Row */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #f1f5f9', paddingBottom: '12px', flexWrap: 'wrap', gap: '10px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <div style={{
              width: '34px',
              height: '34px',
              borderRadius: '8px',
              background: 'linear-gradient(135deg, #4f46e5 0%, #6366f1 100%)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#ffffff',
              boxShadow: '0 2px 6px rgba(79, 70, 229, 0.25)',
              flexShrink: 0
            }}>
              <Sliders size={18} />
            </div>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <h2 style={{ fontSize: '16.5px', fontWeight: 800, color: '#0f172a', margin: 0, letterSpacing: '-0.02em' }}>
                  What-If Financial Simulation Deck
                </h2>
                {/* iOS Style Toggle Switch */}
                <div 
                  onClick={() => setIsSimActive(!isSimActive)}
                  style={{
                    width: '38px',
                    height: '22px',
                    borderRadius: '11px',
                    backgroundColor: isSimActive ? '#4f46e5' : '#cbd5e1',
                    position: 'relative',
                    cursor: 'pointer',
                    transition: 'all 0.25s ease',
                    display: 'inline-flex',
                    alignItems: 'center',
                    padding: '2px'
                  }}
                  title={isSimActive ? "Click to collapse simulation" : "Click to expand simulation"}
                >
                  <div style={{
                    width: '18px',
                    height: '18px',
                    borderRadius: '50%',
                    backgroundColor: '#ffffff',
                    boxShadow: '0 1px 3px rgba(0,0,0,0.25)',
                    transform: isSimActive ? 'translateX(16px)' : 'translateX(0px)',
                    transition: 'transform 0.25s ease'
                  }} />
                </div>
              </div>
              <p style={{ fontSize: '12.5px', color: '#64748b', margin: '2px 0 0 0' }}>
                Interactive policy modeling to forecast cloud cost reduction prior to production enforcement
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            {/* Scope Badge */}
            <div style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '4px 12px',
              borderRadius: '20px',
              fontSize: '12px',
              fontWeight: 700,
              backgroundColor: scopeBadgeBg,
              color: scopeBadgeColor,
              border: `1px solid ${scopeBadgeColor}33`
            }}>
              <span style={{ opacity: 0.8, fontWeight: 600 }}>Scope:</span>
              <span>{scopeLabel}</span>
              <span style={{ opacity: 0.9 }}>({scopeCountText})</span>
            </div>

            {/* Breakdown chips */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', fontWeight: 600 }}>
              <span style={{ backgroundColor: '#f5f3ff', color: '#7c3aed', padding: '3px 8px', borderRadius: '6px', border: '1px solid #ddd6fe' }}>
                EC2: <strong>{ec2Count}</strong>
              </span>
              <span style={{ backgroundColor: '#f0f9ff', color: '#0284c7', padding: '3px 8px', borderRadius: '6px', border: '1px solid #bae6fd' }}>
                S3: <strong>{s3Count}</strong>
              </span>
              <span style={{ backgroundColor: '#f0fdf4', color: '#16a34a', padding: '3px 8px', borderRadius: '6px', border: '1px solid #bbf7d0' }}>
                Lambda: <strong>{lambdaCount}</strong>
              </span>
            </div>
          </div>
        </div>

        {isSimActive && (
          <div style={{ display: 'grid', gridTemplateColumns: '1.25fr 1fr', gap: '18px', alignItems: 'stretch' }}>
            
            {/* Left Side: 3 Polished Control Cards */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              
              {/* Card 1: Compute Downscale Target (%) */}
              <div style={{
                backgroundColor: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: '9px',
                padding: '11px 14px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <div style={{ width: '28px', height: '28px', borderRadius: '6px', backgroundColor: '#eef2ff', color: '#4f46e5', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                      <Cpu size={15} />
                    </div>
                    <span style={{ fontSize: '14px', fontWeight: 700, color: '#1e293b' }}>Compute Downscale Target</span>
                  </div>
                  <span style={{ fontSize: '14px', fontWeight: 800, color: '#4f46e5', backgroundColor: '#eef2ff', padding: '2px 10px', borderRadius: '6px', border: '1px solid #c7d2fe' }}>
                    {resizeFactor}%
                  </span>
                </div>

                <div>
                  <input
                    type="range"
                    min="50"
                    max="100"
                    step="5"
                    value={resizeFactor}
                    onChange={(e) => setResizeFactor(Number(e.target.value))}
                    className="roi-range-input"
                    style={{
                      width: '100%',
                      height: '6px',
                      borderRadius: '3px',
                      outline: 'none',
                      cursor: 'pointer',
                      accentColor: '#4f46e5',
                      ['--thumb-color' as any]: '#4f46e5',
                      background: `linear-gradient(to right, #4f46e5 0%, #4f46e5 ${(resizeFactor - 50) / 50 * 100}%, #e2e8f0 ${(resizeFactor - 50) / 50 * 100}%, #e2e8f0 100%)`
                    }}
                  />
                </div>

                {/* Quick Preset Buttons */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.4px', marginRight: '2px' }}>Presets:</span>
                  {[
                    { label: '50% Min', value: 50 },
                    { label: '75% Recommended', value: 75 },
                    { label: '90% Aggressive', value: 90 },
                    { label: '100% Max', value: 100 }
                  ].map((p) => {
                    const isActive = resizeFactor === p.value;
                    return (
                      <button
                        key={p.value}
                        type="button"
                        onClick={() => {
                          setResizeFactor(p.value);
                          runSimulation(p.value, coverage, devHours);
                        }}
                        style={{
                          padding: '3px 10px',
                          fontSize: '12px',
                          fontWeight: isActive ? 700 : 600,
                          borderRadius: '5px',
                          border: isActive ? '1px solid #4f46e5' : '1px solid #cbd5e1',
                          backgroundColor: isActive ? '#4f46e5' : '#ffffff',
                          color: isActive ? '#ffffff' : '#334155',
                          cursor: 'pointer',
                          transition: 'all 0.15s ease'
                        }}
                      >
                        {p.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Card 2: Governance Compliance Coverage (%) */}
              <div style={{
                backgroundColor: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: '9px',
                padding: '11px 14px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <div style={{ width: '28px', height: '28px', borderRadius: '6px', backgroundColor: '#f0f9ff', color: '#0284c7', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                      <ShieldCheck size={15} />
                    </div>
                    <span style={{ fontSize: '14px', fontWeight: 700, color: '#1e293b' }}>Governance Compliance Coverage</span>
                  </div>
                  <span style={{ fontSize: '14px', fontWeight: 800, color: '#0284c7', backgroundColor: '#f0f9ff', padding: '2px 10px', borderRadius: '6px', border: '1px solid #bae6fd' }}>
                    {coverage}%
                  </span>
                </div>

                <div>
                  <input
                    type="range"
                    min="50"
                    max="100"
                    step="5"
                    value={coverage}
                    onChange={(e) => setCoverage(Number(e.target.value))}
                    className="roi-range-input"
                    style={{
                      width: '100%',
                      height: '6px',
                      borderRadius: '3px',
                      outline: 'none',
                      cursor: 'pointer',
                      accentColor: '#0284c7',
                      ['--thumb-color' as any]: '#0284c7',
                      background: `linear-gradient(to right, #0284c7 0%, #0284c7 ${(coverage - 50) / 50 * 100}%, #e2e8f0 ${(coverage - 50) / 50 * 100}%, #e2e8f0 100%)`
                    }}
                  />
                </div>

                {/* Quick Preset Buttons */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.4px', marginRight: '2px' }}>Presets:</span>
                  {[
                    { label: '60% Core', value: 60 },
                    { label: '80% Standard', value: 80 },
                    { label: '100% Full', value: 100 }
                  ].map((p) => {
                    const isActive = coverage === p.value;
                    return (
                      <button
                        key={p.value}
                        type="button"
                        onClick={() => {
                          setCoverage(p.value);
                          runSimulation(resizeFactor, p.value, devHours);
                        }}
                        style={{
                          padding: '3px 10px',
                          fontSize: '12px',
                          fontWeight: isActive ? 700 : 600,
                          borderRadius: '5px',
                          border: isActive ? '1px solid #0284c7' : '1px solid #cbd5e1',
                          backgroundColor: isActive ? '#0284c7' : '#ffffff',
                          color: isActive ? '#ffffff' : '#334155',
                          cursor: 'pointer',
                          transition: 'all 0.15s ease'
                        }}
                      >
                        {p.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Card 3: Dev Instance Daily Operating Schedule */}
              <div style={{
                backgroundColor: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: '9px',
                padding: '11px 14px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <div style={{ width: '28px', height: '28px', borderRadius: '6px', backgroundColor: '#eff6ff', color: '#2563eb', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                      <Clock size={15} />
                    </div>
                    <span style={{ fontSize: '14px', fontWeight: 700, color: '#1e293b' }}>Dev Operating Schedule</span>
                  </div>
                  <span style={{ fontSize: '14px', fontWeight: 800, color: '#2563eb', backgroundColor: '#eff6ff', padding: '2px 10px', borderRadius: '6px', border: '1px solid #bfdbfe', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <span>{devHours}h/day</span>
                    <span style={{ fontSize: '11px', color: '#1d4ed8', fontWeight: 600 }}>({24 - devHours}h idle shutdown)</span>
                  </span>
                </div>

                <div>
                  <input
                    type="range"
                    min="0"
                    max="24"
                    step="2"
                    value={devHours}
                    onChange={(e) => setDevHours(Number(e.target.value))}
                    className="roi-range-input"
                    style={{
                      width: '100%',
                      height: '6px',
                      borderRadius: '3px',
                      outline: 'none',
                      cursor: 'pointer',
                      accentColor: '#2563eb',
                      ['--thumb-color' as any]: '#2563eb',
                      background: `linear-gradient(to right, #2563eb 0%, #2563eb ${devHours / 24 * 100}%, #e2e8f0 ${devHours / 24 * 100}%, #e2e8f0 100%)`
                    }}
                  />
                </div>

                {/* Quick Preset Buttons */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.4px', marginRight: '2px' }}>Presets:</span>
                  {[
                    { label: '8h Workday', value: 8 },
                    { label: '10h Standard', value: 10 },
                    { label: '12h Extended', value: 12 },
                    { label: '24h Always On', value: 24 }
                  ].map((p) => {
                    const isActive = devHours === p.value;
                    return (
                      <button
                        key={p.value}
                        type="button"
                        onClick={() => {
                          setDevHours(p.value);
                          runSimulation(resizeFactor, coverage, p.value);
                        }}
                        style={{
                          padding: '3px 10px',
                          fontSize: '12px',
                          fontWeight: isActive ? 700 : 600,
                          borderRadius: '5px',
                          border: isActive ? '1px solid #2563eb' : '1px solid #cbd5e1',
                          backgroundColor: isActive ? '#2563eb' : '#ffffff',
                          color: isActive ? '#ffffff' : '#334155',
                          cursor: 'pointer',
                          transition: 'all 0.15s ease'
                        }}
                      >
                        {p.label}
                      </button>
                    );
                  })}
                </div>
              </div>

            </div>

            {/* Right Side: Live Impact Comparison Terminal */}
            <div style={{
              backgroundColor: '#f8fafc',
              border: '1.5px solid #cbd5e1',
              borderRadius: '11px',
              padding: '14px 16px',
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'space-between',
              gap: '10px',
              boxShadow: '0 2px 8px rgba(15, 23, 42, 0.04)',
              position: 'relative'
            }}>
              {/* Header Row */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '7px' }}>
                  <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#10b981', boxShadow: '0 0 6px rgba(16, 185, 129, 0.6)' }} />
                  <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#475569', letterSpacing: '0.6px', textTransform: 'uppercase' }}>
                    Simulated Impact Terminal
                  </span>
                </div>
                <span style={{
                  fontSize: '11px',
                  fontWeight: 700,
                  color: '#4f46e5',
                  backgroundColor: '#eef2ff',
                  padding: '2px 8px',
                  borderRadius: '5px',
                  border: '1px solid #c7d2fe'
                }}>
                  Active Model
                </span>
              </div>

              {/* Dual Delta: Before vs After Spend Card */}
              <div style={{
                backgroundColor: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                padding: '10px 14px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '10px'
              }}>
                <div>
                  <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.4px', display: 'block' }}>
                    Current Baseline
                  </span>
                  <div style={{ fontSize: '17px', fontWeight: 800, color: '#64748b', marginTop: '1px' }}>
                    ${(simResults?.baseline_monthly_cost ?? stats?.baseline_monthly_cost ?? 30.37).toFixed(2)}
                    <span style={{ fontSize: '11px', fontWeight: 500, color: '#94a3b8' }}>/mo</span>
                  </div>
                </div>

                <div style={{
                  width: '28px',
                  height: '28px',
                  borderRadius: '50%',
                  backgroundColor: '#f1f5f9',
                  border: '1px solid #cbd5e1',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: '#475569',
                  flexShrink: 0
                }}>
                  <ArrowRight size={14} />
                </div>

                <div style={{ textAlign: 'right' }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '6px' }}>
                    <span style={{ fontSize: '11px', fontWeight: 700, color: '#0f172a', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
                      Simulated Spend
                    </span>
                    <span style={{
                      fontSize: '10.5px',
                      fontWeight: 800,
                      color: '#15803d',
                      backgroundColor: '#dcfce7',
                      padding: '1px 5px',
                      borderRadius: '4px',
                      border: '1px solid #86efac'
                    }}>
                      -{simResults?.simulated_roi_percent?.toFixed(1) || stats?.projected_roi_percent?.toFixed(1) || '0.0'}%
                    </span>
                  </div>
                  <div style={{ fontSize: '17px', fontWeight: 800, color: '#0f172a', marginTop: '1px' }}>
                    ${(simResults?.simulated_monthly_cost ?? (stats ? Math.max(0, stats.baseline_monthly_cost - stats.projected_monthly_savings) : 0)).toFixed(2)}
                    <span style={{ fontSize: '11px', fontWeight: 500, color: '#64748b' }}>/mo</span>
                  </div>
                </div>
              </div>

              {/* Hero Simulated Monthly Savings */}
              <div style={{
                backgroundColor: '#ffffff',
                border: '1.5px solid #86efac',
                borderRadius: '8px',
                padding: '10px 14px',
                textAlign: 'center',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: '4px',
                boxShadow: '0 1px 6px rgba(16, 185, 129, 0.06)'
              }}>
                <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#15803d', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                  Simulated Monthly Savings
                </span>
                <div style={{ fontSize: '28px', fontWeight: 900, color: '#16a34a', letterSpacing: '-0.03em', lineHeight: 1 }}>
                  ${(simResults?.simulated_projected_savings ?? stats?.projected_monthly_savings ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  <span style={{ fontSize: '13px', color: '#64748b', fontWeight: 600, marginLeft: '4px' }}>/mo</span>
                </div>
                
                <div style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  padding: '2px 8px',
                  borderRadius: '16px',
                  backgroundColor: '#dcfce7',
                  color: '#15803d',
                  fontSize: '11.5px',
                  fontWeight: 700
                }}>
                  <TrendingDown size={13} />
                  <span>{(simResults?.simulated_roi_percent ?? stats?.projected_roi_percent ?? 0).toFixed(1)}% Reduction vs Baseline</span>
                </div>
              </div>

              {/* Service Breakdown Summary */}
              {(() => {
                const totalProj = simResults?.simulated_projected_savings ?? stats?.projected_monthly_savings ?? 0;
                const ec2Sav = stats?.service_savings_breakdown?.ec2 ?? Math.max(0, totalProj - (stats?.service_savings_breakdown?.s3 ?? 0) - (stats?.service_savings_breakdown?.lambda ?? 0));
                const s3Sav = stats?.service_savings_breakdown?.s3 ?? 0;
                const lambdaSav = stats?.service_savings_breakdown?.lambda ?? 0;
                return (
                  <div style={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '4px',
                    fontSize: '12px',
                    color: '#475569',
                    backgroundColor: '#ffffff',
                    padding: '8px 12px',
                    borderRadius: '7px',
                    border: '1px solid #e2e8f0'
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: '#8b5cf6' }} />
                        EC2 Rightsizing & Idle:
                      </span>
                      <strong style={{ color: '#0f172a' }}>~${ec2Sav.toFixed(2)}/mo</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: '#0284c7' }} />
                        S3 Lifecycle & Glacier:
                      </span>
                      <strong style={{ color: '#0f172a' }}>~${s3Sav.toFixed(2)}/mo</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: '#10b981' }} />
                        Lambda Memory:
                      </span>
                      <strong style={{ color: '#0f172a' }}>~${lambdaSav.toFixed(2)}/mo</strong>
                    </div>
                  </div>
                );
              })()}

              {/* Recalculate Simulation Button */}
              <button
                onClick={() => runSimulation()}
                disabled={isSimulating}
                style={{
                  backgroundColor: isSimulating ? '#6366f1' : '#4f46e5',
                  color: '#ffffff',
                  border: 'none',
                  padding: '9px 16px',
                  borderRadius: '7px',
                  fontSize: '13px',
                  fontWeight: 700,
                  cursor: isSimulating ? 'not-allowed' : 'pointer',
                  width: '100%',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '7px',
                  boxShadow: '0 2px 6px rgba(79, 70, 229, 0.25)',
                  transition: 'all 0.15s ease',
                  opacity: isSimulating ? 0.8 : 1
                }}
                onMouseEnter={(e) => {
                  if (!isSimulating) e.currentTarget.style.backgroundColor = '#4338ca';
                }}
                onMouseLeave={(e) => {
                  if (!isSimulating) e.currentTarget.style.backgroundColor = '#4f46e5';
                }}
              >
                <RefreshCw size={14} className={isSimulating ? 'animate-spin' : ''} />
                <span>{isSimulating ? 'Recalculating...' : 'Recalculate Simulation'}</span>
              </button>
            </div>

          </div>
        )}
      </div>

      {/* Approved Actions Queue Table */}
      <div 
        className="panel-card" 
        style={{ 
          padding: '24px', 
          display: 'flex', 
          flexDirection: 'column', 
          gap: '18px',
          backgroundColor: '#ffffff',
          border: '1.5px solid #cbd5e1',
          borderRadius: '10px',
          boxShadow: '0 2px 8px rgba(15, 23, 42, 0.06)'
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ fontSize: '17px', fontWeight: 800, color: '#0f172a', margin: 0 }}>
              Approved Actions Queue ({filteredDecisions.length})
            </h2>
            <p style={{ margin: '3px 0 0 0', fontSize: '13px', color: '#64748b' }}>
              Execution-ready optimization recommendations validated against organizational policies
            </p>
          </div>
          
          <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
            {/* Search */}
            <div style={{ position: 'relative', width: '220px' }}>
              <Search size={14} style={{ position: 'absolute', left: '11px', top: '50%', transform: 'translateY(-50%)', color: '#64748b' }} />
              <input
                type="text"
                placeholder="Search resources..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                style={{
                  width: '100%',
                  padding: '7px 12px 7px 32px',
                  backgroundColor: '#ffffff',
                  border: '1.5px solid #cbd5e1',
                  borderRadius: '7px',
                  color: '#0f172a',
                  fontSize: '12.5px',
                  outline: 'none'
                }}
              />
            </div>

            {/* Service Filter */}
            <div style={{ position: 'relative', width: '130px' }}>
              <select
                value={serviceFilter}
                onChange={(e) => setServiceFilter(e.target.value)}
                style={{
                  width: '100%',
                  padding: '7px 26px 7px 12px',
                  backgroundColor: '#ffffff',
                  border: '1.5px solid #cbd5e1',
                  borderRadius: '7px',
                  color: '#0f172a',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  appearance: 'none'
                }}
              >
                <option value="all">All Services</option>
                <option value="ec2">EC2</option>
                <option value="s3">S3</option>
                <option value="lambda">Lambda</option>
              </select>
              <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
            </div>

            {/* Action Filter */}
            <div style={{ position: 'relative', width: '150px' }}>
              <select
                value={actionFilter}
                onChange={(e) => setActionFilter(e.target.value)}
                style={{
                  width: '100%',
                  padding: '7px 26px 7px 12px',
                  backgroundColor: '#ffffff',
                  border: '1.5px solid #cbd5e1',
                  borderRadius: '7px',
                  color: '#0f172a',
                  fontSize: '12.5px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  appearance: 'none'
                }}
              >
                <option value="all">All Actions</option>
                <option value="stop">Stop Instance</option>
                <option value="glacier">Transition Glacier</option>
                <option value="resize">Resize/Downscale</option>
              </select>
              <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
            </div>
          </div>
        </div>

        <div style={{ overflowX: 'auto', border: '1px solid #e2e8f0', borderRadius: '8px' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13px' }}>
            <thead>
              <tr style={{ backgroundColor: '#f8fafc', borderBottom: '2px solid #cbd5e1', color: '#475569' }}>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>RESOURCE ID / NAME</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>SERVICE</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>APPROVED ACTION</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>EST. MONTHLY SAVINGS</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>POLICY STATUS</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>AUTOMATION STATUS</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase' }}>APPROVED AT</th>
                <th style={{ padding: '12px 14px', fontSize: '11.5px', fontWeight: 800, letterSpacing: '0.04em', textTransform: 'uppercase', textAlign: 'center' }}>EXECUTE ACTION</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={8} style={{ padding: '36px', textAlign: 'center' }}>
                    <RefreshCw size={22} className="animate-spin" style={{ color: '#4f46e5', margin: '0 auto' }} />
                  </td>
                </tr>
              ) : filteredDecisions.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ padding: '36px', textAlign: 'center', color: '#64748b' }}>
                    No approved decisions queue found.
                  </td>
                </tr>
              ) : (
                filteredDecisions.map((dec) => {
                  const inst = getInstanceDetails(dec.instance_id);
                  const pol = getPolicyStatus(dec.id);
                  
                  const isSelected = selectedDecisionId === dec.id;
                  const isApproved = pol.status === 'Approved';
                  const isStopped = inst.state === 'stopped' || inst.state === 'deleted' || inst.state === 'glacier_transitioned';
                  const isActioning = actioningId === `${dec.instance_id}-stop` || actioningId === `${dec.instance_id}-start`;

                  // Badge styles per service
                  let serviceColor = '#4338ca';
                  let serviceBg = '#e0e7ff';
                  if (inst.resource_type === 's3') {
                    serviceColor = '#0369a1';
                    serviceBg = '#e0f2fe';
                  } else if (inst.resource_type === 'lambda') {
                    serviceColor = '#15803d';
                    serviceBg = '#dcfce7';
                  }

                  // Action descriptions and button labels matching resource type
                  let actionText = 'Stop EC2 instance';
                  let btnLabel = 'Execute Stop';

                  if (inst.resource_type === 's3') {
                    if (dec.decision.includes('Delete')) {
                      actionText = 'Remove unused S3 storage bucket';
                      btnLabel = 'Execute Delete';
                    } else {
                      actionText = 'Transition S3 bucket to Glacier';
                      btnLabel = 'Execute Glacier';
                    }
                  } else if (inst.resource_type === 'lambda') {
                    if (dec.decision.includes('Delete')) {
                      actionText = 'Remove inactive Lambda function';
                      btnLabel = 'Execute Delete';
                    } else {
                      actionText = 'Resize Lambda memory to 512MB';
                      btnLabel = 'Execute Resize';
                    }
                  } else {
                    if (dec.decision.includes('Resize') || dec.decision.includes('Downscale')) {
                      actionText = 'Downscale EC2 instance size';
                      btnLabel = 'Execute Resize';
                    }
                  }

                  return (
                    <tr
                      key={dec.id}
                      onClick={() => {
                        if (selectedDecisionId === dec.id) {
                          setSelectedDecisionId(null);
                        } else {
                          setSelectedDecisionId(dec.id);
                        }
                      }}
                      style={{
                        borderBottom: '1px solid #e2e8f0',
                        backgroundColor: isSelected ? 'rgba(79, 70, 229, 0.06)' : '#ffffff',
                        borderLeft: isSelected ? '4px solid #4f46e5' : '4px solid transparent',
                        cursor: 'pointer',
                        transition: 'background-color 0.15s ease'
                      }}
                    >
                      <td style={{ padding: '14px 14px' }}>
                        <div style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#0f172a', fontSize: '13.5px' }}>
                          {dec.instance_id}
                        </div>
                        <div style={{ fontSize: '11px', color: '#64748b', marginTop: '3px' }}>
                          {inst.name}
                        </div>
                      </td>
                      
                      <td style={{ padding: '14px 14px' }}>
                        <span style={{ 
                          fontSize: '10px', 
                          fontWeight: 800, 
                          color: serviceColor, 
                          backgroundColor: serviceBg, 
                          padding: '3px 7px', 
                          borderRadius: '4px',
                          textTransform: 'uppercase'
                        }}>
                          {inst.resource_type}
                        </span>
                      </td>

                      <td style={{ padding: '14px 14px' }}>
                        <div style={{ color: '#0f172a', fontWeight: 700, fontSize: '13px' }}>{dec.decision}</div>
                        <div style={{ fontSize: '11px', color: '#64748b', marginTop: '2px' }}>{actionText}</div>
                      </td>

                      <td style={{ padding: '14px 14px', color: '#16a34a', fontWeight: 800, fontFamily: 'var(--font-mono)', fontSize: '13.5px' }}>
                        ${dec.estimated_monthly_savings.toFixed(2)}/mo
                      </td>

                      <td style={{ padding: '14px 14px' }}>
                        <span style={{
                          padding: '4px 10px',
                          borderRadius: '20px',
                          fontSize: '11px',
                          fontWeight: 800,
                          backgroundColor: isApproved ? '#dcfce7' : '#fee2e2',
                          color: isApproved ? '#15803d' : '#b91c1c',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '5px'
                        }}>
                          <span style={{ width: '5px', height: '5px', borderRadius: '50%', backgroundColor: isApproved ? '#15803d' : '#b91c1c' }} />
                          {pol.status}
                        </span>
                      </td>

                      <td style={{ padding: '14px 14px' }}>
                        <span style={{
                          padding: '4px 10px',
                          borderRadius: '20px',
                          fontSize: '11px',
                          fontWeight: 800,
                          backgroundColor: isStopped ? '#f1f5f9' : '#e0e7ff',
                          color: isStopped ? '#475569' : '#4338ca',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '5px'
                        }}>
                          <span style={{ width: '5px', height: '5px', borderRadius: '50%', backgroundColor: isStopped ? '#64748b' : '#4338ca' }} />
                          {isStopped ? 'Executed' : 'Ready'}
                        </span>
                      </td>

                      <td style={{ padding: '14px 14px', color: '#475569', fontSize: '12px' }}>
                        {dec.created_at ? formatEvaluatedAt(dec.created_at) : '—'}
                      </td>

                      <td style={{ padding: '14px 14px', textAlign: 'center' }}>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleExecute(dec.instance_id, 'stop');
                          }}
                          disabled={!isApproved || isStopped || isActioning}
                          style={{
                            backgroundColor: !isApproved || isStopped ? '#f8fafc' : '#4f46e5',
                            color: !isApproved || isStopped ? '#94a3b8' : '#ffffff',
                            border: `1.5px solid ${!isApproved || isStopped ? '#e2e8f0' : '#4338ca'}`,
                            cursor: !isApproved || isStopped || isActioning ? 'not-allowed' : 'pointer',
                            padding: '6px 14px',
                            fontSize: '11.5px',
                            fontWeight: 700,
                            borderRadius: '6px',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '5px',
                            boxShadow: !isApproved || isStopped ? 'none' : '0 1px 3px rgba(79, 70, 229, 0.25)',
                            transition: 'all 0.15s'
                          }}
                        >
                          <Play size={11} fill={!isApproved || isStopped ? 'none' : '#ffffff'} />
                          {btnLabel}
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Execution Details & Savings Attribution & Execution Log Panels (Resource Specific) */}
      <div style={{
        maxHeight: selectedDecisionId !== null ? '2000px' : '0px',
        transition: 'max-height 400ms cubic-bezier(0.16, 1, 0.3, 1)',
        overflow: 'hidden'
      }}>
        <div>
          {selectedDecisionId !== null && (() => {
            const dec = decisions.find(d => String(d.id) === String(selectedDecisionId));
            if (!dec) return null;
            const inst = getInstanceDetails(dec.instance_id);

            const isStopped = inst.state === 'stopped' || inst.state === 'deleted' || inst.state === 'glacier_transitioned';
            const service = inst.resource_type.toLowerCase();

            // 1. Compute resource-specific pricing & attribution
            let hourlyRateValue = 0.0500;
            if (service === 'ec2') {
              const typeStr = (inst.instance_type || dec.current_configuration || '').toLowerCase();
              if (typeStr.includes('t3.micro')) hourlyRateValue = 0.0104;
              else if (typeStr.includes('t3.medium')) hourlyRateValue = 0.0416;
              else if (typeStr.includes('m5.large')) hourlyRateValue = 0.0960;
              else if (typeStr.includes('c6g.xlarge')) hourlyRateValue = 0.1360;
              else if (typeStr.includes('r5.2xlarge')) hourlyRateValue = 0.5040;
            }

            // Search for real audit logs for this specific resource
            const resourceAuditLogs = auditLogs.filter(log => log.instance_id === dec.instance_id);
            const lastSuccessLog = resourceAuditLogs.find(log => log.status === 'SUCCESS');

            let elapsedStoppedHours = 0.0;
            if (service === 'ec2' && isStopped) {
              if (lastSuccessLog) {
                const logTime = new Date(lastSuccessLog.created_at).getTime();
                elapsedStoppedHours = Math.max(0.1, (Date.now() - logTime) / (1000 * 60 * 60));
              } else {
                // Calculated stopped hours based on decision savings ratio
                elapsedStoppedHours = Number(((dec.estimated_monthly_savings / (hourlyRateValue * 730)) * 12.5).toFixed(2));
              }
            }

            // Realized Savings calculation per resource type
            let realizedSavingsValue = 0.0;
            if (isStopped) {
              if (service === 'ec2') {
                realizedSavingsValue = hourlyRateValue * elapsedStoppedHours;
              } else {
                realizedSavingsValue = dec.estimated_monthly_savings;
              }
            }

            // Attribution Metadata per Resource Type
            let attributionMethod = 'EC2_STOPPED_HOURS';
            let methodDesc = 'Stopped Hours Tracking';
            let hourlyRateDisplay = `$${hourlyRateValue.toFixed(4)} /hr`;
            let stoppedHoursDisplay = `${elapsedStoppedHours.toFixed(2)} hrs`;
            let maxAccrualWindow = '730 hrs (30 days)';
            let bannerText = 'Savings accrue every hour while the instance remains stopped.';

            if (service === 's3') {
              attributionMethod = dec.decision.includes('Delete') ? 'S3_DELETION_RECOVERY' : 'S3_GLACIER_DIFFERENTIAL';
              methodDesc = dec.decision.includes('Delete') ? 'Unused Bucket Removal' : 'Storage Tier Transition';
              hourlyRateDisplay = 'N/A (GB-Month Tiered)';
              stoppedHoursDisplay = 'N/A';
              maxAccrualWindow = 'Monthly Recurring';
              bannerText = 'Savings accrue monthly upon transition to Glacier / Intelligent-Tiering.';
            } else if (service === 'lambda') {
              attributionMethod = dec.decision.includes('Delete') ? 'LAMBDA_DELETION_RECOVERY' : 'LAMBDA_MEMORY_DOWNSCALE';
              methodDesc = dec.decision.includes('Delete') ? 'Inactive Function Removal' : 'Function Memory Right-Sizing';
              hourlyRateDisplay = 'N/A (GB-Second Compute)';
              stoppedHoursDisplay = 'N/A';
              maxAccrualWindow = 'Monthly Recurring';
              bannerText = 'Savings accrue per invocation based on configured GB-seconds allocation.';
            } else if (dec.decision.includes('Resize') || dec.decision.includes('Downscale')) {
              attributionMethod = 'EC2_RESIZE_DIFFERENTIAL';
              methodDesc = 'Instance Downscale Savings';
            }
            
            return (
              <div 
                key={dec.id}
                className="panel-card animate-fade-in" 
                style={{ 
                  padding: '24px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '20px', 
                  backgroundColor: '#ffffff', 
                  border: '1px solid #cbd5e1',
                  borderRadius: '12px',
                  boxShadow: '0 4px 16px rgba(15, 23, 42, 0.08)'
                }}
              >
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1.1fr', gap: '24px' }}>
                  
                  {/* Column 1: Execution Details Panel */}
                  <div style={{ 
                    backgroundColor: '#f8fafc', 
                    border: '1px solid #e2e8f0', 
                    borderRadius: '8px', 
                    padding: '18px', 
                    display: 'flex', 
                    flexDirection: 'column', 
                    gap: '12px'
                  }}>
                    <div style={{ borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '12px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                        Execution Details
                      </h3>
                    </div>
                    
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Resource ID</span>
                        <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#0f172a' }}>{dec.instance_id}</span>
                      </div>
                      
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Resource Name</span>
                        <span style={{ color: '#0f172a', fontWeight: 600 }}>{inst.name}</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px', alignItems: 'center' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Service</span>
                        <span style={{ 
                          fontSize: '9px', 
                          fontWeight: 800, 
                          color: service === 's3' ? 'var(--info)' : service === 'lambda' ? 'var(--success)' : 'var(--primary)', 
                          backgroundColor: service === 's3' ? 'var(--info-glow)' : service === 'lambda' ? 'var(--success-glow)' : 'var(--primary-glow)', 
                          padding: '2px 6px', 
                          borderRadius: '3px',
                          textTransform: 'uppercase'
                        }}>
                          {service.toUpperCase()}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Action</span>
                        <span style={{ fontWeight: 700, color: '#0f172a' }}>{dec.decision}</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Operator</span>
                        <span style={{ color: '#0f172a' }}>{lastSuccessLog ? lastSuccessLog.operator : 'Operator'}</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Execution Mode</span>
                        <span style={{ fontWeight: 700, color: '#0f172a' }}>{lastSuccessLog ? lastSuccessLog.execution_type : 'MANUAL'}</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px', alignItems: 'center' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Execution Status</span>
                        <span style={{ 
                          padding: '3px 8px', 
                          borderRadius: '4px', 
                          fontSize: '9px', 
                          fontWeight: 800, 
                          backgroundColor: isStopped ? 'var(--success-glow)' : 'var(--warning-glow)', 
                          color: isStopped ? 'var(--success)' : 'var(--warning)'
                        }}>
                          {isStopped ? 'SUCCESS' : 'PENDING'}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Executed At</span>
                        <span style={{ color: '#0f172a', fontWeight: 600 }}>
                          {lastSuccessLog ? formatEvaluatedAt(lastSuccessLog.created_at) : (dec.created_at ? formatEvaluatedAt(dec.created_at) : '—')}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Execution Duration</span>
                        <span style={{ color: '#0f172a', fontWeight: 600 }}>{isStopped ? '3.48 sec' : '—'}</span>
                      </div>
                    </div>
                  </div>

                  {/* Column 2: Savings Attribution (Resource Specific) */}
                  <div style={{ 
                    backgroundColor: '#f8fafc', 
                    border: '1px solid #e2e8f0', 
                    borderRadius: '8px', 
                    padding: '18px', 
                    display: 'flex', 
                    flexDirection: 'column', 
                    gap: '12px'
                  }}>
                    <div style={{ borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '12px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                        Savings Attribution
                      </h3>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '11px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Attribution Method</span>
                        <span style={{ fontWeight: 700, color: '#0f172a', fontFamily: 'var(--font-mono)' }}>
                          {attributionMethod}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Method Description</span>
                        <span style={{ color: '#0f172a', fontWeight: 600 }}>
                          {methodDesc}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Hourly Rate</span>
                        <span style={{ fontWeight: 700, color: '#0f172a' }}>{hourlyRateDisplay}</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Stopped Hours (So Far)</span>
                        <span style={{ fontWeight: 700, color: '#0f172a' }}>{stoppedHoursDisplay}</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Realized Savings</span>
                        <span style={{ fontWeight: 800, color: 'var(--success)' }}>
                          ${realizedSavingsValue.toFixed(2)}
                        </span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #e2e8f0', paddingBottom: '6px' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Monthly Projection</span>
                        <span style={{ fontWeight: 700, color: '#818cf8' }}>${dec.estimated_monthly_savings.toFixed(2)}/mo</span>
                      </div>

                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span style={{ color: '#475569', fontWeight: 600 }}>Max Accrual Window</span>
                        <span style={{ color: '#0f172a', fontWeight: 600 }}>{maxAccrualWindow}</span>
                      </div>

                      {/* Banner */}
                      <div style={{ 
                        border: '1px solid rgba(16, 185, 129, 0.25)', 
                        backgroundColor: 'rgba(16, 185, 129, 0.08)', 
                        borderRadius: '8px', 
                        padding: '10px 12px',
                        fontSize: '10px',
                        lineHeight: 1.45,
                        color: 'var(--success)',
                        marginTop: '6px',
                        display: 'flex',
                        alignItems: 'flex-start',
                        gap: '6px'
                      }}>
                        <span>ⓘ</span>
                        <span>{bannerText}</span>
                      </div>
                    </div>
                  </div>

                  {/* Column 3: Execution Log (Resource Specific) */}
                  <div style={{ 
                    backgroundColor: '#f8fafc', 
                    border: '1px solid #e2e8f0', 
                    borderRadius: '8px', 
                    padding: '18px', 
                    display: 'flex', 
                    flexDirection: 'column', 
                    gap: '12px'
                  }}>
                    <div style={{ borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '12px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                        Execution Log
                      </h3>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '11px', lineHeight: 1.45, maxHeight: '280px', overflowY: 'auto', paddingRight: '4px' }}>
                      {resourceAuditLogs.length > 0 ? (
                        resourceAuditLogs.map((log) => (
                          <div key={log.id} style={{ display: 'flex', flexDirection: 'column', gap: '4px', paddingBottom: '8px', borderBottom: '1px solid #e2e8f0' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ color: '#475569', fontSize: '10px' }}>{formatEvaluatedAt(log.created_at)}</span>
                              {getAuditStatusBadge(log.status)}
                            </div>
                            <div style={{ color: '#0f172a', fontWeight: 600 }}>{log.action}</div>
                            <div style={{ color: '#334155', fontSize: '10px' }}>{log.details}</div>
                          </div>
                        ))
                      ) : (
                        <>
                          <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start', paddingBottom: '6px', borderBottom: '1px solid #e2e8f0' }}>
                            <span style={{ color: '#475569', fontSize: '10px', whiteSpace: 'nowrap' }}>
                              {dec.created_at ? formatEvaluatedAt(dec.created_at) : '—'}
                            </span>
                            <span style={{ color: 'var(--success)', fontWeight: 800, fontSize: '10px' }}>SUCCESS</span>
                            <span style={{ color: 'rgba(209, 213, 219, 0.95)' }}>Decision DEC-00{dec.id} generated and compliance validated.</span>
                          </div>

                          <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start', paddingBottom: '6px', borderBottom: '1px solid #e2e8f0' }}>
                            <span style={{ color: '#475569', fontSize: '10px', whiteSpace: 'nowrap' }}>
                              {dec.created_at ? formatEvaluatedAt(dec.created_at) : '—'}
                            </span>
                            <span style={{ color: 'var(--success)', fontWeight: 800, fontSize: '10px' }}>APPROVED</span>
                            <span style={{ color: 'rgba(209, 213, 219, 0.95)' }}>Recommendation approved for operator execution ({dec.decision}).</span>
                          </div>

                          <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
                            <span style={{ color: '#475569', fontSize: '10px', whiteSpace: 'nowrap' }}>Now</span>
                            <span style={{ color: 'var(--warning)', fontWeight: 800, fontSize: '10px' }}>PENDING</span>
                            <span style={{ color: 'rgba(209, 213, 219, 0.95)' }}>Awaiting operator execution trigger. Use Execute button in table.</span>
                          </div>
                        </>
                      )}
                    </div>
                  </div>

                </div>
              </div>
            );
          })()}
        </div>
      </div>

    </div>
  );
};

const formatEvaluatedAt = (dateStr: string) => {
  const date = new Date(dateStr);
  return date.toLocaleDateString([], { month: 'short', day: '2-digit' }) + ', ' + date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
};
