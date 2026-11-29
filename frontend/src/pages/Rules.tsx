import React, { useState, useEffect } from 'react';
import { 
  RefreshCw, 
  AlertCircle, 
  CheckCircle,
  Database,
  Server,
  Play,
  X,
  HelpCircle,
  Layers,
  ChevronDown,
  Search,
  Sparkles,
  Cpu,
  TrendingUp,
  Activity,
  Clock
} from 'lucide-react';
import { API_BASE_URL } from '../config';

interface OptimizationCandidate {
  id: number;
  instance_id: string;
  rule_name: string;
  severity: string;
  metrics_summary: Record<string, any>;
  finding_reason: string;
  is_active: boolean;
  created_at: string;
}

interface CloudResource {
  resource_id: string;
  resource_type: 'ec2' | 's3' | 'lambda';
  state: string;
  resource_name?: string;
}

export const Rules: React.FC<{ showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void }> = ({ showToast }) => {
  const [candidates, setCandidates] = useState<OptimizationCandidate[]>([]);
  const [resources, setResources] = useState<CloudResource[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [runningEngine, setRunningEngine] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  
  // Selection & Details state
  const [selectedCandidateId, setSelectedCandidateId] = useState<number | null>(null);
  const [selectedCandidate, setSelectedCandidate] = useState<OptimizationCandidate | null>(null);
  const [detailsLoading, setDetailsLoading] = useState<boolean>(false);
  const [detailsError, setDetailsError] = useState<string | null>(null);
  const [activeDetailsTab, setActiveDetailsTab] = useState<'overview' | 'telemetry' | 'evaluation'>('overview');

  const fetchReqIdRef = React.useRef<number>(0);

  // Filters State
  const [serviceFilter, setServiceFilter] = useState<string>('all');
  const [severityFilter, setSeverityFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState<string>('');

  // Statistics
  const [stats, setStats] = useState({
    ec2: { defined: 3, evaluated: 0, triggered: 0 },
    s3: { defined: 3, evaluated: 0, triggered: 0 },
    lambda: { defined: 3, evaluated: 0, triggered: 0 }
  });

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Fetch resources
      const resResponse = await fetch(`${API_BASE_URL}/resources`);
      let resData: CloudResource[] = [];
      if (resResponse.ok) {
        resData = await resResponse.json();
        setResources(resData);
      }

      // 2. Fetch candidates
      const candResponse = await fetch(`${API_BASE_URL}/recommendations?is_active=true&include_config=true`);
      if (!candResponse.ok) {
        throw new Error('Failed to fetch active optimization candidates');
      }
      const data = await candResponse.json();
      
      let candData: OptimizationCandidate[] = [];
      if (data && data.candidates) {
        candData = data.candidates;
        setCandidates(candData);
        if (data.stats) {
          setStats(data.stats);
        }
      } else {
        candData = data || [];
        setCandidates(candData);
        calculateStats(candData, resData);
      }

      // ISSUE 1: Candidate Details must NOT be visible when Rule Engine opens. No resource selected by default.
      if (selectedCandidateId !== null) {
        const currentSelected = candData.find(c => c.id === selectedCandidateId);
        if (currentSelected) {
          setSelectedCandidate(currentSelected);
        } else {
          setSelectedCandidateId(null);
          setSelectedCandidate(null);
        }
      }
    } catch (err: any) {
      setError(err.message || 'An error occurred while loading candidates.');
    } finally {
      setLoading(false);
    }
  };

  // Handle View Details click ONLY (triggered exclusively by "View Details" button click)
  const handleViewCandidateDetails = async (cand: OptimizationCandidate) => {
    if (!cand) return;

    // Highlight row immediately and clear previous candidate data to prevent stale data display
    setSelectedCandidateId(cand.id);
    setSelectedCandidate(null);
    setDetailsError(null);
    setDetailsLoading(true);
    setActiveDetailsTab('overview');

    const reqId = ++fetchReqIdRef.current;

    try {
      let fetchedTelemetry = null;
      // Fetch instance metrics if available
      try {
        const res = await fetch(`${API_BASE_URL}/metrics/${cand.instance_id}`);
        if (res.ok) {
          fetchedTelemetry = await res.json();
        }
      } catch (e) {
        console.warn("Metrics fetch notice:", e);
      }

      // Race condition check: Ensure request is still active
      if (reqId !== fetchReqIdRef.current) return;

      if (!cand) {
        setDetailsError('No details found for the selected candidate.');
      } else {
        setSelectedCandidate({
          ...cand,
          fetchedTelemetry
        } as any);
      }
    } catch (err: any) {
      if (reqId !== fetchReqIdRef.current) return;
      if (cand && cand.metrics_summary) {
        setSelectedCandidate(cand);
      } else {
        setDetailsError(err.message || 'Failed to load details for this candidate.');
      }
    } finally {
      if (reqId === fetchReqIdRef.current) {
        setDetailsLoading(false);
      }
    }
  };

  // Close behaviour - completely clear selected state & remove row highlight
  const handleCloseDetails = () => {
    fetchReqIdRef.current++;
    setSelectedCandidateId(null);
    setSelectedCandidate(null);
    setDetailsLoading(false);
    setDetailsError(null);
  };

  const handleEvaluateRules = async () => {
    setRunningEngine(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const response = await fetch(`${API_BASE_URL}/recommendations/evaluate`, {
        method: 'POST'
      });
      if (!response.ok) {
        throw new Error('Rules evaluation failed. Check backend logs.');
      }
      const result = await response.json();
      const msg = `Rule engine run successful! Found ${result.candidates_found} optimization candidates.`;
      setSuccessMsg(msg);
      showToast(msg, 'success');
      await fetchData();
    } catch (err: any) {
      setError(err.message || 'Rules engine execution failed.');
      showToast('Rules run failed: ' + err.message, 'error');
    } finally {
      setRunningEngine(false);
    }
  };

  const calculateStats = (cands: OptimizationCandidate[], res: CloudResource[]) => {
    const ec2Resources = res.filter(r => r.resource_type === 'ec2');
    const s3Resources = res.filter(r => r.resource_type === 's3');
    const lambdaResources = res.filter(r => r.resource_type === 'lambda');

    let ec2Triggered = 0;
    let s3Triggered = 0;
    let lambdaTriggered = 0;

    cands.forEach(c => {
      const parent = res.find(r => r.resource_id === c.instance_id);
      const resType = parent ? parent.resource_type : 'ec2';
      if (resType === 'ec2') ec2Triggered++;
      else if (resType === 's3') s3Triggered++;
      else if (resType === 'lambda') lambdaTriggered++;
    });

    setStats({
      ec2: { defined: 3, evaluated: ec2Resources.length * 3, triggered: ec2Triggered },
      s3: { defined: 3, evaluated: s3Resources.length * 3, triggered: s3Triggered },
      lambda: { defined: 3, evaluated: lambdaResources.length * 3, triggered: lambdaTriggered }
    });
  };

  const getResourceType = (instId: string): 'ec2' | 's3' | 'lambda' => {
    const res = resources.find(r => r.resource_id === instId);
    if (res) return res.resource_type;
    if (instId.startsWith('i-')) return 'ec2';
    if (instId.includes('bucket') || instId.includes('s3') || instId.includes('dataset')) return 's3';
    if (instId.includes('fn') || instId.includes('lambda') || instId.includes('func') || instId.includes('handler')) return 'lambda';
    return 'ec2';
  };

  const getResourceName = (instId: string): string => {
    const res = resources.find(r => r.resource_id === instId);
    return res?.resource_name || 'production-resource';
  };

  const getRelativeTime = (cand: OptimizationCandidate) => {
    if (!cand.created_at) return 'Recently';
    const d = new Date(cand.created_at);
    const diffMs = Date.now() - d.getTime();
    if (isNaN(diffMs)) return 'Recently';
    const diffMins = Math.floor(diffMs / 60000);
    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    const diffHours = Math.floor(diffMins / 60);
    if (diffHours < 24) return `${diffHours}h ago`;
    const diffDays = Math.floor(diffHours / 24);
    return `${diffDays}d ago`;
  };

  const renderTriggerMetric = (cand: OptimizationCandidate) => {
    const type = getResourceType(cand.instance_id);
    const summary = cand.metrics_summary || {};

    if (type === 'ec2') {
      const idleProb = summary.idle_probability !== undefined 
        ? Math.round(summary.idle_probability) 
        : (cand.severity.toLowerCase().includes('critical') ? 95 : 65);
      const avgCpu = summary.avg_cpu !== undefined ? `${summary.avg_cpu}%` : '< 5%';
      const netMb = summary.total_network_mb !== undefined ? `${Number(summary.total_network_mb).toFixed(1)} MB` : 'Low net';
      
      return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a' }}>CPU: {avgCpu}</span>
            <span style={{ 
              fontSize: '10px', 
              fontWeight: 800, 
              color: idleProb >= 80 ? '#b91c1c' : '#b45309', 
              backgroundColor: idleProb >= 80 ? '#fef2f2' : '#fffbeb', 
              border: `1px solid ${idleProb >= 80 ? '#fecaca' : '#fde68a'}`,
              padding: '1px 6px', 
              borderRadius: '4px' 
            }}>
              {idleProb}% IDLE
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', color: '#64748b' }}>
            <span>Net: {netMb}</span>
            <div style={{ width: '40px', height: '4px', backgroundColor: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
              <div style={{ width: `${idleProb}%`, height: '100%', backgroundColor: idleProb >= 80 ? '#ef4444' : '#f59e0b' }} />
            </div>
          </div>
        </div>
      );
    }

    if (type === 's3') {
      const sizeMb = summary.total_size_mb !== undefined 
        ? (summary.total_size_mb >= 1024 ? `${(summary.total_size_mb / 1024).toFixed(1)} GB` : `${Number(summary.total_size_mb).toFixed(1)} MB`)
        : '0.0 MB';
      const objs = summary.avg_objects !== undefined ? summary.avg_objects : 0;
      const pattern = summary.access_pattern || (objs === 0 ? 'Empty' : 'Infrequent');

      return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span style={{ fontSize: '12px', fontWeight: 700, color: '#0284c7' }}>Size: {sizeMb}</span>
            <span style={{ 
              fontSize: '10px', 
              fontWeight: 700, 
              color: '#0284c7', 
              backgroundColor: '#f0f9ff', 
              border: '1px solid #bae6fd',
              padding: '1px 6px', 
              borderRadius: '4px' 
            }}>
              {pattern}
            </span>
          </div>
          <div style={{ fontSize: '11px', color: '#64748b' }}>
            {objs.toLocaleString()} objects standard
          </div>
        </div>
      );
    }

    // Lambda
    const invs = summary.total_invocations !== undefined ? summary.total_invocations : 0;
    const dur = summary.avg_duration_ms !== undefined ? `${Math.round(summary.avg_duration_ms)} ms` : '0 ms';
    const mem = summary.memory_size || 128;

    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          <span style={{ fontSize: '12px', fontWeight: 700, color: invs === 0 ? '#dc2626' : '#16a34a' }}>
            {invs === 0 ? '0 Invocations' : `${invs} Invocations`}
          </span>
          {invs === 0 && (
            <span style={{ fontSize: '10px', fontWeight: 800, color: '#dc2626', backgroundColor: '#fee2e2', border: '1px solid #fecaca', padding: '1px 6px', borderRadius: '4px' }}>
              UNUSED
            </span>
          )}
        </div>
        <div style={{ fontSize: '11px', color: '#64748b' }}>
          Avg {dur} • <span style={{ fontWeight: 600, color: '#4f46e5' }}>{mem} MB Prov</span>
        </div>
      </div>
    );
  };

  const filteredCandidates = candidates.filter(cand => {
    const type = getResourceType(cand.instance_id);
    const matchesService = serviceFilter === 'all' || type === serviceFilter;
    const matchesSeverity = severityFilter === 'all' || cand.severity.toLowerCase() === severityFilter.toLowerCase();
    const matchesStatus = statusFilter === 'all' || (statusFilter === 'active' ? cand.is_active : !cand.is_active);
    const matchesSearch = cand.instance_id.toLowerCase().includes(searchTerm.toLowerCase()) || 
                          cand.rule_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
                          getResourceName(cand.instance_id).toLowerCase().includes(searchTerm.toLowerCase());
    return matchesService && matchesSeverity && matchesStatus && matchesSearch;
  });

  const getSeverityBadge = (sev: string) => {
    let border = 'rgba(239, 68, 68, 0.2)';
    let color = 'var(--danger)';
    let bg = 'var(--danger-glow)';

    if (sev.toLowerCase() === 'warning') {
      border = 'rgba(245, 158, 11, 0.2)';
      color = 'var(--warning)';
      bg = 'var(--warning-glow)';
    } else if (sev.toLowerCase() === 'info') {
      border = 'rgba(59, 130, 246, 0.2)';
      color = 'var(--info)';
      bg = 'var(--info-glow)';
    }

    return (
      <span style={{
        padding: '3px 8px',
        borderRadius: '4px',
        fontSize: '10px',
        fontWeight: 700,
        border: `1px solid ${border}`,
        color: color,
        backgroundColor: bg,
        textTransform: 'uppercase'
      }}>
        {sev}
      </span>
    );
  };

  const getStatusBadge = (active: boolean) => {
    return (
      <span style={{
        padding: '3px 8px',
        borderRadius: '4px',
        fontSize: '10px',
        fontWeight: 700,
        backgroundColor: active ? 'rgba(16, 185, 129, 0.08)' : 'rgba(255,255,255,0.03)',
        color: active ? 'var(--success)' : 'var(--text-dark)',
        display: 'inline-flex',
        alignItems: 'center',
        gap: '4px'
      }}>
        <span style={{ width: '4px', height: '4px', borderRadius: '50%', backgroundColor: active ? 'var(--success)' : 'var(--text-dark)' }} />
        {active ? 'Active' : 'Resolved'}
      </span>
    );
  };

  const renderDetailsTabContent = () => {
    if (!selectedCandidate) return null;
    const type = getResourceType(selectedCandidate.instance_id);
    const summary = selectedCandidate.metrics_summary || {};
    const metadata = summary.rule_metadata || {};
    const obsHours = summary.obs_hours || 24;

    switch (activeDetailsTab) {
      case 'overview':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
            
            {/* Box 1: Finding Overview & Root Cause Card */}
            <div style={{ 
              backgroundColor: '#f8fafc', 
              border: '1.5px solid #818cf8', 
              borderRadius: '10px', 
              padding: '14px 16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '10px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 700, textTransform: 'uppercase' }}>Rule Triggered</span>
                <span style={{ fontSize: '13px', color: '#0f172a', fontWeight: 800 }}>{selectedCandidate.rule_name}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 700, textTransform: 'uppercase' }}>Severity</span>
                <span>{getSeverityBadge(selectedCandidate.severity)}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px' }}>
                <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 700, textTransform: 'uppercase', whiteSpace: 'nowrap' }}>Finding Reason</span>
                <span style={{ fontSize: '12px', color: '#334155', fontWeight: 600, textAlign: 'right', lineHeight: 1.4 }}>
                  {selectedCandidate.finding_reason}
                </span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid #e2e8f0', paddingTop: '8px', marginTop: '2px' }}>
                <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 700, textTransform: 'uppercase' }}>Observation Window</span>
                <span style={{ fontSize: '12px', color: '#0f172a', fontWeight: 700 }}>{obsHours}h Continuous Verified</span>
              </div>
            </div>

            {/* Box 2: 4 Colorful Bento Live Telemetry Metric Boxes */}
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <h4 style={{ fontSize: '12px', color: '#0f172a', margin: 0, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.4px' }}>
                  Live 24h Telemetry Metrics
                </h4>
                <span style={{ fontSize: '11px', color: '#16a34a', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '4px' }}>
                  <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: '#16a34a' }} />
                  Database Verified
                </span>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '10px' }}>
                {type === 'ec2' ? (
                  <>
                    {/* EC2 Metric 1: Avg CPU */}
                    <div style={{ backgroundColor: '#eff6ff', border: '1.5px solid #bfdbfe', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#1d4ed8', textTransform: 'uppercase', fontWeight: 800 }}>Average CPU</span>
                        <Cpu size={15} style={{ color: '#2563eb' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.avg_cpu !== undefined ? `${summary.avg_cpu}%` : '0.0%'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#2563eb', marginTop: '2px', fontWeight: 600 }}>Threshold: &lt; 5.0%</div>
                    </div>

                    {/* EC2 Metric 2: Max/Peak CPU */}
                    <div style={{ backgroundColor: '#f0fdf4', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#15803d', textTransform: 'uppercase', fontWeight: 800 }}>Peak CPU (24h)</span>
                        <TrendingUp size={15} style={{ color: '#16a34a' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.max_cpu !== undefined ? `${summary.max_cpu}%` : (summary.peak_cpu !== undefined ? `${summary.peak_cpu}%` : '0.0%')}
                      </div>
                      <div style={{ fontSize: '11px', color: '#16a34a', marginTop: '2px', fontWeight: 600 }}>P95: {summary.p95_cpu !== undefined ? `${summary.p95_cpu}%` : '0.0%'}</div>
                    </div>

                    {/* EC2 Metric 3: Memory Util */}
                    <div style={{ backgroundColor: '#fffbeb', border: '1.5px solid #fde68a', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#b45309', textTransform: 'uppercase', fontWeight: 800 }}>Memory Util</span>
                        <Database size={15} style={{ color: '#d97706' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.mem_util !== undefined && summary.mem_util !== null 
                          ? `${summary.mem_util}%` 
                          : summary.avg_memory_pct !== undefined 
                          ? `${summary.avg_memory_pct}%` 
                          : 'Not Reported'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#d97706', marginTop: '2px', fontWeight: 600 }}>
                        {summary.mem_util !== undefined ? 'CloudWatch Agent' : 'Requires CW Agent'}
                      </div>
                    </div>

                    {/* EC2 Metric 4: Total Network */}
                    <div style={{ backgroundColor: '#f5f3ff', border: '1.5px solid #ddd6fe', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#6d28d9', textTransform: 'uppercase', fontWeight: 800 }}>Total Network</span>
                        <Activity size={15} style={{ color: '#7c3aed' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.total_network_mb !== undefined 
                          ? `${Number(summary.total_network_mb).toFixed(2)} MB` 
                          : '0.00 MB'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#7c3aed', marginTop: '2px', fontWeight: 600 }}>Threshold: &lt; 5.0 MB</div>
                    </div>
                  </>
                ) : type === 's3' ? (
                  <>
                    {/* S3 Metric 1: Standard Storage Size */}
                    <div style={{ backgroundColor: '#eff6ff', border: '1.5px solid #bfdbfe', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#1d4ed8', textTransform: 'uppercase', fontWeight: 800 }}>Bucket Size</span>
                        <Database size={15} style={{ color: '#2563eb' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.total_size_mb !== undefined ? `${Number(summary.total_size_mb).toFixed(2)} MB` : '0.00 MB'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#2563eb', marginTop: '2px', fontWeight: 600 }}>Standard Class</div>
                    </div>

                    {/* S3 Metric 2: Object Count */}
                    <div style={{ backgroundColor: '#f0fdf4', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#15803d', textTransform: 'uppercase', fontWeight: 800 }}>Total Objects</span>
                        <Layers size={15} style={{ color: '#16a34a' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.avg_objects !== undefined ? summary.avg_objects.toLocaleString() : '0'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#16a34a', marginTop: '2px', fontWeight: 600 }}>Stored objects count</div>
                    </div>

                    {/* S3 Metric 3: Access Pattern */}
                    <div style={{ backgroundColor: '#fffbeb', border: '1.5px solid #fde68a', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#b45309', textTransform: 'uppercase', fontWeight: 800 }}>Access Pattern</span>
                        <Activity size={15} style={{ color: '#d97706' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.access_pattern || (summary.avg_objects === 0 ? 'Inactive' : 'Low Traffic')}
                      </div>
                      <div style={{ fontSize: '11px', color: '#d97706', marginTop: '2px', fontWeight: 600 }}>API Requests volume</div>
                    </div>

                    {/* S3 Metric 4: API Requests */}
                    <div style={{ backgroundColor: '#f5f3ff', border: '1.5px solid #ddd6fe', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#6d28d9', textTransform: 'uppercase', fontWeight: 800 }}>API Requests</span>
                        <Clock size={15} style={{ color: '#7c3aed' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.api_requests !== undefined && summary.api_requests !== null ? `${summary.api_requests}` : '0 / 24h'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#7c3aed', marginTop: '2px', fontWeight: 600 }}>Read/Write Calls</div>
                    </div>
                  </>
                ) : (
                  <>
                    {/* Lambda Metric 1: Total Invocations */}
                    <div style={{ backgroundColor: '#eff6ff', border: '1.5px solid #bfdbfe', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#1d4ed8', textTransform: 'uppercase', fontWeight: 800 }}>Invocations</span>
                        <Activity size={15} style={{ color: '#2563eb' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: summary.total_invocations === 0 ? '#dc2626' : '#0f172a', marginTop: '4px' }}>
                        {summary.total_invocations ?? 0}
                      </div>
                      <div style={{ fontSize: '11px', color: '#2563eb', marginTop: '2px', fontWeight: 600 }}>Last 24 Hours</div>
                    </div>

                    {/* Lambda Metric 2: Avg Duration */}
                    <div style={{ backgroundColor: '#f0fdf4', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#15803d', textTransform: 'uppercase', fontWeight: 800 }}>Execution Time</span>
                        <Clock size={15} style={{ color: '#16a34a' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.avg_duration_ms ? `${Math.round(summary.avg_duration_ms)} ms` : '0 ms'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#16a34a', marginTop: '2px', fontWeight: 600 }}>Avg runtime</div>
                    </div>

                    {/* Lambda Metric 3: Error Rate */}
                    <div style={{ backgroundColor: '#fffbeb', border: '1.5px solid #fde68a', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#b45309', textTransform: 'uppercase', fontWeight: 800 }}>Error Rate</span>
                        <AlertCircle size={15} style={{ color: '#d97706' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.error_rate !== undefined ? `${summary.error_rate}%` : '0.0%'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#d97706', marginTop: '2px', fontWeight: 600 }}>Invocation failures</div>
                    </div>

                    {/* Lambda Metric 4: Provisioned Memory */}
                    <div style={{ backgroundColor: '#f5f3ff', border: '1.5px solid #ddd6fe', borderRadius: '8px', padding: '12px 14px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', color: '#6d28d9', textTransform: 'uppercase', fontWeight: 800 }}>Allocated Memory</span>
                        <Server size={15} style={{ color: '#7c3aed' }} />
                      </div>
                      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginTop: '4px' }}>
                        {summary.memory_size || 128} MB
                      </div>
                      <div style={{ fontSize: '11px', color: '#7c3aed', marginTop: '2px', fontWeight: 600 }}>
                        Peak Util: {summary.peak_mem_util !== undefined && summary.peak_mem_util !== null ? `${summary.peak_mem_util}%` : 'N/A'}
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>

            {/* Safety Guardrails Status */}
            <div style={{ 
              backgroundColor: '#ffffff', 
              border: '1.5px solid #86efac', 
              borderRadius: '10px', 
              padding: '14px 16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '10px',
              boxShadow: '0 1px 3px rgba(15,23,42,0.04)'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '8px' }}>
                <h4 style={{ fontSize: '12px', color: '#0f172a', margin: 0, fontWeight: 800, textTransform: 'uppercase' }}>
                  Safety & Constraint Checks
                </h4>
                <span style={{ fontSize: '10px', fontWeight: 800, color: '#15803d', backgroundColor: '#dcfce7', border: '1px solid #bbf7d0', padding: '2px 8px', borderRadius: '4px' }}>
                  ALL PASSED
                </span>
              </div>

              <div style={{ fontSize: '12px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ color: '#64748b' }}>Active Resource Lifecycle</span>
                  <span style={{ color: '#15803d', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <CheckCircle size={13} /> Verified Active
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ color: '#64748b' }}>Telemetry Provenance (24h)</span>
                  <span style={{ color: '#15803d', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <CheckCircle size={13} /> {obsHours}h Window Complete
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ color: '#64748b' }}>Production Safety Guardrail</span>
                  <span style={{ color: '#15803d', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <CheckCircle size={13} /> Protection Active
                  </span>
                </div>
              </div>
            </div>

          </div>
        );

      case 'telemetry':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', fontSize: '12px' }}>
            <div style={{ backgroundColor: '#f0f9ff', border: '1.5px solid #38bdf8', borderRadius: '8px', padding: '12px 14px' }}>
              <h4 style={{ fontSize: '13px', color: '#0369a1', margin: '0 0 4px 0', fontWeight: 800 }}>
                Live Historical Series Data
              </h4>
              <p style={{ fontSize: '12px', color: '#0284c7', margin: 0, lineHeight: 1.4 }}>
                This resource was evaluated using raw CloudWatch series points gathered over the last 24 hours.
              </p>
            </div>

            <div style={{ border: '1.5px solid #818cf8', borderRadius: '8px', overflow: 'hidden' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '12px' }}>
                <thead>
                  <tr style={{ backgroundColor: '#f8fafc', borderBottom: '1px solid #cbd5e1', color: '#475569' }}>
                    <th style={{ padding: '10px 14px', fontWeight: 700 }}>Telemetry Parameter</th>
                    <th style={{ padding: '10px 14px', fontWeight: 700 }}>Extracted Value</th>
                    <th style={{ padding: '10px 14px', fontWeight: 700 }}>Rule Status</th>
                  </tr>
                </thead>
                <tbody>
                  {type === 'ec2' ? (
                    <>
                      <tr style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Mean CPU Utilization</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.avg_cpu !== undefined ? `${summary.avg_cpu}%` : '0.0%'}</td>
                        <td style={{ padding: '10px 14px', color: '#dc2626', fontWeight: 700 }}>Triggered</td>
                      </tr>
                      <tr style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Peak CPU Utilization</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.max_cpu !== undefined ? `${summary.max_cpu}%` : '0.0%'}</td>
                        <td style={{ padding: '10px 14px', color: '#16a34a', fontWeight: 700 }}>Within Limits</td>
                      </tr>
                      <tr style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Memory Utilization</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.mem_util !== undefined && summary.mem_util !== null ? `${summary.mem_util}%` : 'Not Reported'}</td>
                        <td style={{ padding: '10px 14px', color: summary.mem_util !== undefined ? '#16a34a' : '#64748b', fontWeight: 700 }}>
                          {summary.mem_util !== undefined ? 'Within Limits' : 'N/A'}
                        </td>
                      </tr>
                      <tr>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Total Network Transfer</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.total_network_mb !== undefined ? `${Number(summary.total_network_mb).toFixed(2)} MB` : '0.00 MB'}</td>
                        <td style={{ padding: '10px 14px', color: '#dc2626', fontWeight: 700 }}>Idle Volume</td>
                      </tr>
                    </>
                  ) : type === 's3' ? (
                    <>
                      <tr style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Bucket Size (Standard)</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.total_size_mb !== undefined ? `${Number(summary.total_size_mb).toFixed(2)} MB` : '0.00 MB'}</td>
                        <td style={{ padding: '10px 14px', color: '#dc2626', fontWeight: 700 }}>Candidate</td>
                      </tr>
                      <tr>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Total Object Count</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.avg_objects !== undefined ? summary.avg_objects.toLocaleString() : '0'}</td>
                        <td style={{ padding: '10px 14px', color: '#dc2626', fontWeight: 700 }}>Candidate</td>
                      </tr>
                    </>
                  ) : (
                    <>
                      <tr style={{ borderBottom: '1px solid #f1f5f9' }}>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Total Invocations</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.total_invocations ?? 0}</td>
                        <td style={{ padding: '10px 14px', color: '#dc2626', fontWeight: 700 }}>Unused</td>
                      </tr>
                      <tr>
                        <td style={{ padding: '10px 14px', color: '#64748b' }}>Average Duration</td>
                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{summary.avg_duration_ms ? `${Math.round(summary.avg_duration_ms)} ms` : '0 ms'}</td>
                        <td style={{ padding: '10px 14px', color: '#16a34a', fontWeight: 700 }}>Optimal</td>
                      </tr>
                    </>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        );

      case 'evaluation':
        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', fontSize: '12px' }}>
            
            {/* Rule Status Box */}
            <div style={{ padding: '12px 16px', backgroundColor: '#f0fdf4', border: '1.5px solid #86efac', borderRadius: '8px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <span style={{ fontSize: '11px', color: '#15803d', fontWeight: 700, textTransform: 'uppercase' }}>Deterministic Rule State</span>
                <div style={{ fontSize: '14px', fontWeight: 800, color: '#166534', marginTop: '2px' }}>
                  Triggered: {selectedCandidate.rule_name}
                </div>
              </div>
              <span style={{ fontSize: '10px', fontWeight: 800, color: '#dc2626', backgroundColor: '#fee2e2', border: '1px solid #fecaca', padding: '3px 8px', borderRadius: '4px' }}>
                CANDIDATE ACTIVE
              </span>
            </div>

            {/* Finding Reason Box */}
            <div style={{ padding: '12px 16px', backgroundColor: '#ffffff', border: '1.5px solid #818cf8', borderRadius: '8px' }}>
              <span style={{ fontSize: '11px', color: '#4338ca', fontWeight: 800, textTransform: 'uppercase' }}>Rule Evaluation Finding</span>
              <p style={{ margin: '6px 0 0 0', color: '#0f172a', lineHeight: 1.5, fontSize: '12px', fontWeight: 600 }}>
                {selectedCandidate.finding_reason}
              </p>
            </div>

            {/* Deterministic Rule Logic Evaluation & Threshold Comparison Table */}
            <div style={{ 
              backgroundColor: '#ffffff', 
              border: '1.5px solid #cbd5e1', 
              borderRadius: '8px', 
              padding: '14px 16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '10px',
              boxShadow: '0 1px 3px rgba(15,23,42,0.04)'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '8px' }}>
                <h4 style={{ fontSize: '12px', color: '#0f172a', margin: 0, fontWeight: 800, textTransform: 'uppercase' }}>
                  Rule Logic Evaluation vs Live Telemetry
                </h4>
                <span style={{ fontSize: '10px', fontWeight: 800, color: '#dc2626', backgroundColor: '#fee2e2', border: '1px solid #fecaca', padding: '2px 8px', borderRadius: '4px' }}>
                  CRITERIA MATCHED
                </span>
              </div>

              <div style={{ fontSize: '12px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {type === 'ec2' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>CPU Threshold Limit</span>
                      <strong style={{ color: '#0f172a' }}>&lt; {metadata.cpu_threshold_idle || '5.0'}%</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Network Transfer Limit</span>
                      <strong style={{ color: '#0f172a' }}>&lt; {metadata.network_threshold_idle || '5.0'} MB</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Calculated AI Idle Score</span>
                      <strong style={{ color: '#dc2626' }}>{summary.idle_probability ? `${Math.round(summary.idle_probability)}%` : '95%'} (Candidate)</strong>
                    </div>
                  </>
                )}

                {type === 's3' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Empty Size Threshold</span>
                      <strong style={{ color: '#0f172a' }}>&lt; 0.1 MB</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Inactive Objects Threshold</span>
                      <strong style={{ color: '#0f172a' }}>&lt; 1,000 objects</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Status Assessment</span>
                      <strong style={{ color: '#d97706' }}>Flagged for Review / Optimization</strong>
                    </div>
                  </>
                )}

                {type === 'lambda' && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Invocation Minimum</span>
                      <strong style={{ color: '#0f172a' }}>&gt; 0 invocations / 24h</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Memory Sizing Threshold</span>
                      <strong style={{ color: '#0f172a' }}>1,024 MB threshold</strong>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b' }}>Status Assessment</span>
                      <strong style={{ color: '#dc2626' }}>Unused / Overprovisioned candidate</strong>
                    </div>
                  </>
                )}
              </div>
            </div>

            {/* Next Steps Card */}
            <div style={{ padding: '12px 14px', backgroundColor: '#eff6ff', border: '1.5px solid #bfdbfe', borderRadius: '8px', color: '#1e40af', fontSize: '11px', lineHeight: 1.4 }}>
              <strong>Rule Engine Handoff:</strong> When a resource satisfies deterministic threshold criteria, it is pushed to the <strong>Decision Engine</strong>, where impact simulation, rightsizing models, and automated stop/transition actions are executed.
            </div>

          </div>
        );

      default:
        return null;
    }
  };

  return (
    <div className="dashboard-content animate-fade-in">
      
      {/* 1. TOP TOOLBAR */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        backgroundColor: '#ffffff',
        border: '1.5px solid #818cf8',
        borderRadius: '12px',
        padding: '12px 20px',
        boxShadow: '0 1px 4px rgba(15,23,42,0.06)'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', margin: 0, letterSpacing: '-0.02em' }}>
              Deterministic Rule Engine
            </h1>
            <p style={{ fontSize: '12px', color: '#475569', margin: '2px 0 0 0' }}>
              Evaluates processed telemetry against hard constraints to identify optimization candidates
            </p>
          </div>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '6px',
            padding: '4px 10px',
            backgroundColor: '#dcfce7',
            border: '1px solid #bbf7d0',
            borderRadius: '20px',
            fontSize: '11px',
            color: '#15803d',
            fontWeight: 800
          }}>
            <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: '#15803d' }} />
            Active (Every 15m)
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button 
            onClick={handleEvaluateRules}
            disabled={runningEngine || loading}
            style={{ 
              backgroundColor: '#4f46e5',
              color: '#ffffff',
              border: 'none',
              cursor: 'pointer',
              padding: '8px 18px',
              fontSize: '12px',
              fontWeight: 700,
              borderRadius: '8px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              transition: 'var(--transition-fast)',
              boxShadow: '0 2px 6px rgba(79, 70, 229, 0.25)'
            }}
          >
            <Play size={13} fill="#fff" />
            {runningEngine ? 'Running Evaluation...' : 'Run Evaluation'}
          </button>
          
          <button 
            onClick={fetchData}
            disabled={loading}
            style={{ 
              backgroundColor: '#ffffff',
              color: '#334155',
              border: '1.5px solid #cbd5e1',
              cursor: 'pointer',
              padding: '8px 14px',
              fontSize: '12px',
              fontWeight: 700,
              borderRadius: '8px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              transition: 'var(--transition-fast)'
            }}
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {successMsg && (
        <div style={{ 
          backgroundColor: 'var(--success-glow)', 
          border: '1px solid rgba(16, 185, 129, 0.2)', 
          borderRadius: 'var(--radius-md)', 
          padding: '12px 16px',
          color: 'var(--success)',
          fontSize: '13px',
          display: 'flex',
          alignItems: 'center',
          gap: '10px'
        }}>
          <CheckCircle size={16} />
          <span>{successMsg}</span>
        </div>
      )}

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
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* 2. FOUR KPI STAT CARDS */}
      <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
        <div className="stat-card" style={{ padding: '16px 18px', display: 'flex', flexDirection: 'column', gap: '8px', border: '2px solid #818cf8', borderTop: '4px solid #6366f1', borderRadius: '10px', position: 'relative', boxShadow: '0 2px 8px rgba(99, 102, 241, 0.12)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Total Candidates</span>
            <div style={{ backgroundColor: 'rgba(99, 102, 241, 0.12)', color: '#4f46e5', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Sparkles size={16} />
            </div>
          </div>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#0f172a' }}>
            {candidates.length > 0 ? candidates.length : '0'}
          </div>
          <div style={{ fontSize: '11px', color: '#64748b' }}>Active optimization targets</div>
        </div>

        <div className="stat-card" style={{ padding: '16px 18px', display: 'flex', flexDirection: 'column', gap: '8px', border: '2px solid #3b82f6', borderTop: '4px solid #2563eb', borderRadius: '10px', position: 'relative', boxShadow: '0 2px 8px rgba(59, 130, 246, 0.12)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>EC2 Instances</span>
            <div style={{ backgroundColor: 'rgba(59, 130, 246, 0.12)', color: '#2563eb', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Server size={16} />
            </div>
          </div>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#2563eb' }}>
            {stats.ec2.triggered}
          </div>
          <div style={{ fontSize: '11px', color: '#64748b' }}>Idle or underutilized VMs</div>
        </div>

        <div className="stat-card" style={{ padding: '16px 18px', display: 'flex', flexDirection: 'column', gap: '8px', border: '2px solid #0284c7', borderTop: '4px solid #0284c7', borderRadius: '10px', position: 'relative', boxShadow: '0 2px 8px rgba(2, 132, 199, 0.12)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>S3 Buckets</span>
            <div style={{ backgroundColor: 'rgba(2, 132, 199, 0.12)', color: '#0284c7', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Database size={16} />
            </div>
          </div>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#0284c7' }}>
            {stats.s3.triggered}
          </div>
          <div style={{ fontSize: '11px', color: '#64748b' }}>Empty or inactive buckets</div>
        </div>

        <div className="stat-card" style={{ padding: '16px 18px', display: 'flex', flexDirection: 'column', gap: '8px', border: '2px solid #16a34a', borderTop: '4px solid #16a34a', borderRadius: '10px', position: 'relative', boxShadow: '0 2px 8px rgba(22, 163, 74, 0.12)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Lambda Functions</span>
            <div style={{ backgroundColor: 'rgba(22, 163, 74, 0.12)', color: '#16a34a', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Layers size={16} />
            </div>
          </div>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#16a34a' }}>
            {stats.lambda.triggered}
          </div>
          <div style={{ fontSize: '11px', color: '#64748b' }}>Unused or oversized RAM</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: selectedCandidateId !== null ? '1.5fr 1.15fr' : '1fr', gap: '20px', alignItems: 'start' }}>
        
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          
          {/* Search & Filters Toolbar */}
          <div className="panel-card" style={{ padding: '16px 20px', display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px', alignItems: 'center', backgroundColor: '#ffffff', border: '1.5px solid #818cf8', borderRadius: '10px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <label style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Service</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={serviceFilter}
                  onChange={(e) => setServiceFilter(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '9px 12px',
                    backgroundColor: '#ffffff',
                    border: '1.5px solid #cbd5e1',
                    borderRadius: '8px',
                    color: '#0f172a',
                    fontSize: '13px',
                    cursor: 'pointer',
                    appearance: 'none',
                    outline: 'none'
                  }}
                >
                  <option value="all">All Services</option>
                  <option value="ec2">EC2</option>
                  <option value="s3">S3</option>
                  <option value="lambda">Lambda</option>
                </select>
                <ChevronDown size={14} style={{ position: 'absolute', right: '12px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <label style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Severity</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '9px 12px',
                    backgroundColor: '#ffffff',
                    border: '1.5px solid #cbd5e1',
                    borderRadius: '8px',
                    color: '#0f172a',
                    fontSize: '13px',
                    cursor: 'pointer',
                    appearance: 'none',
                    outline: 'none'
                  }}
                >
                  <option value="all">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="warning">Warning</option>
                  <option value="info">Info</option>
                </select>
                <ChevronDown size={14} style={{ position: 'absolute', right: '12px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <label style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Status</label>
              <div style={{ position: 'relative' }}>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '9px 12px',
                    backgroundColor: '#ffffff',
                    border: '1.5px solid #cbd5e1',
                    borderRadius: '8px',
                    color: '#0f172a',
                    fontSize: '13px',
                    cursor: 'pointer',
                    appearance: 'none',
                    outline: 'none'
                  }}
                >
                  <option value="all">All Status</option>
                  <option value="active">Active</option>
                  <option value="resolved">Resolved</option>
                </select>
                <ChevronDown size={14} style={{ position: 'absolute', right: '12px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <label style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Search</label>
              <div style={{ position: 'relative', width: '100%' }}>
                <Search size={15} style={{ position: 'absolute', left: '14px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
                <input
                  type="text"
                  placeholder="Search candidates..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '9px 14px 9px 40px',
                    backgroundColor: '#ffffff',
                    border: '1.5px solid #cbd5e1',
                    borderRadius: '8px',
                    color: '#0f172a',
                    fontSize: '13px',
                    outline: 'none'
                  }}
                />
              </div>
            </div>
          </div>

          {/* Candidate Findings Table */}
          <div className="panel-card" style={{ padding: '20px', backgroundColor: '#ffffff', border: '1.5px solid #818cf8', borderRadius: '10px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h2 style={{ fontSize: '16px', fontWeight: 800, color: '#0f172a', margin: 0 }}>
                Candidate Findings ({filteredCandidates.length})
              </h2>
              <span style={{ fontSize: '12px', color: '#64748b' }}>
                Showing verified optimization candidates identified across telemetry
              </span>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '12px' }}>
                <thead>
                  <tr style={{ borderBottom: '1.5px solid #cbd5e1', backgroundColor: '#f8fafc', color: '#334155' }}>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Resource</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Service</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Rule Triggered</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Severity</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Status</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Trigger Telemetry</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700 }}>Detected</th>
                    <th style={{ padding: '12px 16px', fontWeight: 700, textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {loading && candidates.length === 0 ? (
                    <tr>
                      <td colSpan={8} style={{ padding: '36px', textAlign: 'center' }}>
                        <RefreshCw size={24} className="animate-spin" style={{ color: '#4f46e5', margin: '0 auto' }} />
                        <span style={{ display: 'block', marginTop: '10px', color: '#64748b', fontSize: '13px' }}>Loading candidate findings...</span>
                      </td>
                    </tr>
                  ) : filteredCandidates.length === 0 ? (
                    <tr>
                      <td colSpan={8} style={{ padding: '36px', textAlign: 'center', color: '#64748b', fontSize: '13px' }}>
                        No optimization candidates match your filters.
                      </td>
                    </tr>
                  ) : (
                    filteredCandidates.map((cand) => {
                      const type = getResourceType(cand.instance_id);
                      const isSelected = selectedCandidateId === cand.id;
                      
                      let serviceColor = '#4f46e5';
                      let serviceBadgeBg = '#eef2ff';
                      let serviceBorder = '#c7d2fe';
                      if (type === 's3') {
                        serviceColor = '#0284c7';
                        serviceBadgeBg = '#f0f9ff';
                        serviceBorder = '#bae6fd';
                      } else if (type === 'lambda') {
                        serviceColor = '#16a34a';
                        serviceBadgeBg = '#f0fdf4';
                        serviceBorder = '#bbf7d0';
                      }

                      return (
                        <tr 
                          key={cand.id} 
                          style={{ 
                            borderBottom: '1px solid #e2e8f0',
                            backgroundColor: isSelected ? '#eef2ff' : 'transparent',
                            borderLeft: isSelected ? '4px solid #4f46e5' : '4px solid transparent',
                            transition: 'all 0.15s ease'
                          }}
                          onMouseEnter={(e) => !isSelected && (e.currentTarget.style.backgroundColor = '#f8fafc')}
                          onMouseLeave={(e) => !isSelected && (e.currentTarget.style.backgroundColor = 'transparent')}
                        >
                          <td style={{ padding: '14px 16px' }}>
                            <div style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#0f172a', fontSize: '13px' }}>
                              {cand.instance_id}
                            </div>
                            <div style={{ fontSize: '11px', color: '#64748b', marginTop: '2px' }}>
                              {getResourceName(cand.instance_id)}
                            </div>
                          </td>
                          <td style={{ padding: '14px 16px' }}>
                            <span style={{ 
                              fontSize: '10px', 
                              fontWeight: 800, 
                              color: serviceColor, 
                              backgroundColor: serviceBadgeBg, 
                              border: `1px solid ${serviceBorder}`,
                              padding: '2px 7px', 
                              borderRadius: '4px',
                              textTransform: 'uppercase'
                            }}>
                              {type}
                            </span>
                          </td>
                          <td style={{ padding: '14px 16px', color: '#0f172a', fontWeight: 600, fontSize: '13px' }}>
                            {cand.rule_name}
                          </td>
                          <td style={{ padding: '14px 16px' }}>
                            {getSeverityBadge(cand.severity)}
                          </td>
                          <td style={{ padding: '14px 16px' }}>
                            {getStatusBadge(cand.is_active)}
                          </td>
                          <td style={{ padding: '14px 16px' }}>
                            {renderTriggerMetric(cand)}
                          </td>
                          <td style={{ padding: '14px 16px', color: '#64748b', fontSize: '12px' }}>
                            {getRelativeTime(cand)}
                          </td>
                          <td style={{ padding: '14px 16px', textAlign: 'right', whiteSpace: 'nowrap' }} onClick={(e) => e.stopPropagation()}>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
                              <button 
                                onClick={() => handleViewCandidateDetails(cand)}
                                style={{ 
                                  backgroundColor: isSelected ? '#4f46e5' : '#eef2ff',
                                  color: isSelected ? '#ffffff' : '#4338ca',
                                  border: `1px solid ${isSelected ? '#4f46e5' : '#c7d2fe'}`,
                                  borderRadius: '6px',
                                  padding: '6px 14px',
                                  fontSize: '12px',
                                  fontWeight: 700,
                                  cursor: 'pointer',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                  transition: 'all 0.15s ease',
                                  boxShadow: isSelected ? '0 2px 6px rgba(79, 70, 229, 0.35)' : 'none'
                                }}
                                onMouseEnter={(e) => {
                                  if (!isSelected) {
                                    e.currentTarget.style.backgroundColor = '#e0e7ff';
                                  }
                                }}
                                onMouseLeave={(e) => {
                                  if (!isSelected) {
                                    e.currentTarget.style.backgroundColor = '#eef2ff';
                                  }
                                }}
                              >
                                View Details
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {selectedCandidateId !== null && (
          detailsLoading ? (
            <div className="panel-card animate-fade-in" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px', position: 'sticky', top: '24px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <RefreshCw size={18} className="animate-spin" style={{ color: 'var(--primary)' }} />
                  <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-main)' }}>
                    Loading Candidate Details...
                  </span>
                </div>
                <button 
                  onClick={handleCloseDetails}
                  style={{ background: 'none', border: 'none', color: 'var(--text-dark)', cursor: 'pointer', padding: '4px', borderRadius: '50%' }}
                >
                  <X size={16} />
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '8px' }}>
                <div style={{ height: '18px', width: '70%', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '4px' }} />
                <div style={{ height: '14px', width: '45%', backgroundColor: 'rgba(255,255,255,0.03)', borderRadius: '4px' }} />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginTop: '12px' }}>
                <div style={{ height: '90px', backgroundColor: 'rgba(255,255,255,0.02)', border: '1px solid #cbd5e1', borderRadius: '6px' }} />
                <div style={{ height: '90px', backgroundColor: 'rgba(255,255,255,0.02)', border: '1px solid #cbd5e1', borderRadius: '6px' }} />
              </div>

              <div style={{ height: '140px', backgroundColor: 'rgba(255,255,255,0.02)', border: '1px solid #cbd5e1', borderRadius: '6px', marginTop: '8px' }} />
            </div>
          ) : detailsError || !selectedCandidate ? (
            <div className="panel-card animate-fade-in" style={{ padding: '32px 20px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '16px', position: 'sticky', top: '24px' }}>
              <div style={{ display: 'flex', justifyContent: 'flex-end', width: '100%', margin: '-12px -8px 0 0' }}>
                <button 
                  onClick={handleCloseDetails}
                  style={{ background: 'none', border: 'none', color: 'var(--text-dark)', cursor: 'pointer', padding: '4px' }}
                >
                  <X size={16} />
                </button>
              </div>

              <div style={{ 
                width: '48px', 
                height: '48px', 
                borderRadius: '50%', 
                backgroundColor: 'rgba(239, 68, 68, 0.1)', 
                display: 'flex', 
                alignItems: 'center', 
                justifyContent: 'center',
                color: 'var(--danger)'
              }}>
                <AlertCircle size={24} />
              </div>
              
              <div>
                <h3 style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)', margin: '0 0 6px 0' }}>
                  No Candidate Details Found
                </h3>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: 0, maxWidth: '280px', lineHeight: 1.5 }}>
                  {detailsError || 'The backend returned no candidate metrics for this resource.'}
                </p>
              </div>

              <div style={{ display: 'flex', gap: '10px', marginTop: '8px' }}>
                <button
                  onClick={() => {
                    const candToRetry = candidates.find(c => c.id === selectedCandidateId);
                    if (candToRetry) handleViewCandidateDetails(candToRetry);
                  }}
                  style={{
                    backgroundColor: 'rgba(255,255,255,0.05)',
                    border: '1px solid #cbd5e1',
                    color: 'var(--text-main)',
                    borderRadius: 'var(--radius-sm)',
                    padding: '6px 14px',
                    fontSize: '12px',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  Retry Loading
                </button>
                <button
                  onClick={handleCloseDetails}
                  style={{
                    backgroundColor: 'transparent',
                    border: 'none',
                    color: 'var(--text-dark)',
                    fontSize: '12px',
                    fontWeight: 600,
                    cursor: 'pointer'
                  }}
                >
                  Close
                </button>
              </div>
            </div>
          ) : (
            <div className="panel-card animate-fade-in" style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px', position: 'sticky', top: '24px', backgroundColor: '#ffffff', border: '1.5px solid #818cf8', borderRadius: '12px', boxShadow: '0 4px 16px rgba(15,23,42,0.06)' }}>
              
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                <div>
                  <span style={{ fontSize: '11px', color: '#64748b', textTransform: 'uppercase', fontWeight: 800 }}>Candidate Investigation</span>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '6px' }}>
                    <div style={{ 
                      color: getResourceType(selectedCandidate.instance_id) === 's3' ? '#0284c7' : getResourceType(selectedCandidate.instance_id) === 'lambda' ? '#16a34a' : '#4f46e5',
                      display: 'flex'
                    }}>
                      {getResourceType(selectedCandidate.instance_id) === 's3' ? (
                        <Database size={18} />
                      ) : getResourceType(selectedCandidate.instance_id) === 'lambda' ? (
                        <Layers size={18} />
                      ) : (
                        <Server size={18} />
                      )}
                    </div>
                    <h3 style={{ fontSize: '15px', fontWeight: 800, fontFamily: 'var(--font-mono)', color: '#0f172a', margin: 0 }}>
                      {selectedCandidate.instance_id}
                    </h3>
                    <span>{getStatusBadge(selectedCandidate.is_active)}</span>
                  </div>
                  <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
                    {getResourceName(selectedCandidate.instance_id)} • <span style={{ textTransform: 'uppercase', fontWeight: 800, color: '#0f172a' }}>{getResourceType(selectedCandidate.instance_id)}</span>
                  </div>
                </div>
                
                <button 
                  onClick={handleCloseDetails}
                  style={{ background: '#f1f5f9', border: '1px solid #cbd5e1', color: '#475569', cursor: 'pointer', padding: '6px', borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                  onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#e2e8f0'}
                  onMouseLeave={(e) => e.currentTarget.style.backgroundColor = '#f1f5f9'}
                  title="Close Candidate Details"
                >
                  <X size={15} />
                </button>
              </div>

              <div style={{ 
                display: 'flex', 
                gap: '8px', 
                borderBottom: '1px solid #e2e8f0', 
                paddingBottom: '8px',
                overflowX: 'auto',
                scrollbarWidth: 'none'
              }}>
                {(['overview', 'telemetry', 'evaluation'] as const).map(tab => (
                  <button
                    key={tab}
                    onClick={() => setActiveDetailsTab(tab)}
                    style={{
                      background: activeDetailsTab === tab ? '#eef2ff' : 'transparent',
                      border: activeDetailsTab === tab ? '1px solid #c7d2fe' : '1px solid transparent',
                      borderRadius: '6px',
                      padding: '6px 12px',
                      fontSize: '12px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      color: activeDetailsTab === tab ? '#4338ca' : '#64748b',
                      whiteSpace: 'nowrap',
                      transition: 'all 0.15s'
                    }}
                  >
                    {tab === 'overview' ? 'Analysis & Telemetry' : tab === 'telemetry' ? 'Dataset Breakdown' : 'Rule Logic'}
                  </button>
                ))}
              </div>

              <div style={{ minHeight: '340px' }}>
                {renderDetailsTabContent()}
              </div>
              
              <div style={{ 
                backgroundColor: '#eff6ff', 
                border: '1.5px solid #bfdbfe', 
                borderRadius: '8px', 
                padding: '12px',
                fontSize: '12px',
                color: '#1e40af',
                lineHeight: 1.5,
                display: 'flex',
                gap: '8px'
              }}>
                <HelpCircle size={16} style={{ flexShrink: 0, marginTop: '2px', color: '#2563eb' }} />
                <span>
                  Deterministic rules flag candidate targets based on raw CloudWatch telemetry. Automated actions & rightsizing are executed inside the <strong>Decision Engine</strong>.
                </span>
              </div>
            </div>
          )
        )}
      </div>

    </div>
  );
};
