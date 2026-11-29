import React, { useState, useEffect, useMemo, useRef } from 'react';
import { 
  RefreshCw, 
  ShieldAlert, 
  ShieldCheck, 
  XCircle, 
  Clock, 
  Play, 
  Search, 
  ChevronDown, 
  Ban, 
  CheckCircle,
  Eye,
  X,
  Layers
} from 'lucide-react';

import { API_BASE_URL } from '../config';

interface PolicyData {
  id: number;
  name: string;
  description: string;
  is_enabled: boolean;
}

interface PolicyEvaluationData {
  id: number;
  decision_id: number;
  policy_id: number | null;
  status: string; // "Approved", "Blocked", "Pending Approval", "Rejected"
  reason: string;
  reviewed_by: string; // "System", "Operator"
  updated_at: string;
  created_at: string;
  decision_details?: DecisionData;
  operator_status?: string;
  compliance_status?: string;
}

interface DecisionData {
  id: number;
  instance_id: string;
  decision: string;
  estimated_monthly_savings: number;
  confidence_score?: number;
  risk_level?: string;
  telemetry_used?: string;
  current_configuration?: string;
  recommended_configuration?: string;
  reason?: string;
  factor_contribution?: string;
  rationale?: string;
}

interface InstanceData {
  resource_id: string;
  resource_name: string;
  resource_type: string;
  state: string;
  region: string;
  tags: any;
}

const formatRelativeTime = (timestamp?: string | number | null): string => {
  if (!timestamp) return 'Not Available';

  let date: Date;
  if (typeof timestamp === 'number') {
    date = new Date(timestamp > 1e11 ? timestamp : timestamp * 1000);
  } else if (typeof timestamp === 'string') {
    const num = Number(timestamp);
    if (!isNaN(num) && timestamp.trim() !== '') {
      date = new Date(num > 1e11 ? num : num * 1000);
    } else {
      date = new Date(timestamp);
    }
  } else {
    return 'Not Available';
  }

  if (isNaN(date.getTime())) return 'Not Available';

  const now = new Date();
  const diffInSeconds = Math.floor((now.getTime() - date.getTime()) / 1000);

  if (diffInSeconds < 0) return 'Just now';
  if (diffInSeconds < 60) return 'Just now';
  const diffInMinutes = Math.floor(diffInSeconds / 60);
  if (diffInMinutes < 60) {
    return `${diffInMinutes} ${diffInMinutes === 1 ? 'min' : 'mins'} ago`;
  }
  const diffInHours = Math.floor(diffInMinutes / 60);
  if (diffInHours < 24) {
    return `${diffInHours} ${diffInHours === 1 ? 'hour' : 'hours'} ago`;
  }
  const diffInDays = Math.floor(diffInHours / 24);
  if (diffInDays < 30) {
    return `${diffInDays} ${diffInDays === 1 ? 'day' : 'days'} ago`;
  }
  const diffInMonths = Math.floor(diffInDays / 30);
  return `${diffInMonths} ${diffInMonths === 1 ? 'month' : 'months'} ago`;
};

export const Policies: React.FC<{ 
  showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void;
  setActiveTab?: (tab: string) => void;
}> = ({ showToast }) => {

  const [policies, setPolicies] = useState<PolicyData[]>([]);
  const [evaluations, setEvaluations] = useState<PolicyEvaluationData[]>([]);
  const [decisions, setDecisions] = useState<DecisionData[]>([]);
  const [instances, setInstances] = useState<InstanceData[]>([]);
  
  const [loading, setLoading] = useState<boolean>(false);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [actioningId, setActioningId] = useState<number | null>(null);
  
  // Selected inspection workspace state (Default clean: NO evaluation inspected)
  const [selectedEvalId, setSelectedEvalId] = useState<number | null>(null);
  const [isWorkspaceOpen, setIsWorkspaceOpen] = useState<boolean>(false);
  const [isWorkspaceLoading, setIsWorkspaceLoading] = useState<boolean>(false);
  const [showPolicyDefsModal, setShowPolicyDefsModal] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Search & Filter state
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [serviceFilter, setServiceFilter] = useState<string>('all');
  const [envFilter, setEnvFilter] = useState<string>('all');
  const [policyFilter, setPolicyFilter] = useState<string>('all');
  const [reviewerFilter, setReviewerFilter] = useState<string>('all');

  const workspaceRef = useRef<HTMLDivElement>(null);

  const handleCloseWorkspace = () => {
    setIsWorkspaceOpen(false);
    setTimeout(() => {
      setSelectedEvalId(null);
    }, 320);
  };

  useEffect(() => {
    loadPoliciesData();
    return () => {
      // Auto-close inspected workspace when navigating away from Policy Engine
      setIsWorkspaceOpen(false);
      setSelectedEvalId(null);
    };
  }, []);

  const loadPoliciesData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Fetch active policies
      const polRes = await fetch(`${API_BASE_URL}/policy`);
      if (polRes.ok) {
        const polData = await polRes.json();
        setPolicies(polData);
      }

      // 2. Fetch resources metadata
      const instRes = await fetch(`${API_BASE_URL}/resources`);
      if (instRes.ok) {
        const instData = await instRes.json();
        setInstances(instData);
      }

      // 3. Fetch decisions
      const decRes = await fetch(`${API_BASE_URL}/decision`);
      if (decRes.ok) {
        const decData = await decRes.json();
        setDecisions(decData);
      }

      // 4. Fetch policy compliance evaluations
      const evalRes = await fetch(`${API_BASE_URL}/policy/evaluations`);
      if (!evalRes.ok) throw new Error('Failed to load policy evaluations');
      const evalData: PolicyEvaluationData[] = await evalRes.json();
      setEvaluations(evalData);

    } catch (err: any) {
      setError(err.message || 'An error occurred while loading Policy Engine data.');
      showToast('Error loading policy engine data', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleValidate = async () => {
    setRefreshing(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/policy/validate`, {
        method: 'POST'
      });
      if (!res.ok) throw new Error('Failed to execute policy validation check');
      
      await loadPoliciesData();
      showToast('Governance compliance validation completed!', 'success');
    } catch (err: any) {
      setError(err.message || 'Error validating policies.');
      showToast('Validation failed: ' + err.message, 'error');
    } finally {
      setRefreshing(false);
    }
  };

  const handleAction = async (evalId: number, type: 'approve' | 'reject') => {
    setActioningId(evalId);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/policy/evaluations/${evalId}/${type}`, {
        method: 'POST'
      });
      if (!res.ok) throw new Error(`Failed to override evaluation to ${type}`);
      
      await loadPoliciesData();
      showToast(`Recommendation evaluation ${type === 'approve' ? 'Approved' : 'Rejected'} successfully!`, 'success');
    } catch (err: any) {
      setError(err.message || 'Error overriding approval.');
      showToast('Override failed: ' + err.message, 'error');
    } finally {
      setActioningId(null);
    }
  };

  // Helper getters
  const getDecisionForEval = (decId: number, ev?: PolicyEvaluationData): DecisionData | null => {
    if (ev && ev.decision_details) {
      return ev.decision_details;
    }
    return decisions.find(d => d.id === decId) || null;
  };

  const getResourceName = (instId: string) => {
    return instances.find(i => i.resource_id === instId)?.resource_name || instId;
  };

  const getResourceType = (instId: string) => {
    return instances.find(i => i.resource_id === instId)?.resource_type || (instId.startsWith('i-') ? 'ec2' : instId.includes('s3') ? 's3' : 'lambda');
  };

  const getResourceEnv = (instId: string): string => {
    const res = instances.find(i => i.resource_id === instId);
    let tagsObj: any = {};
    if (res && res.tags) {
      if (typeof res.tags === 'string') {
        try {
          tagsObj = JSON.parse(res.tags);
        } catch {
          tagsObj = {};
        }
      } else {
        tagsObj = res.tags || {};
      }
    }
    const env = tagsObj.Environment || tagsObj.environment || tagsObj.Env || tagsObj.env;
    if (env) return env;
    const name = (res?.resource_name || instId).toLowerCase();
    if (name.includes('prod')) return 'Production';
    if (name.includes('stage')) return 'Staging';
    return 'Development';
  };

  const getPolicyName = (polId: number | null): string => {
    if (!polId) return 'Organization Safety Policy';
    const pol = policies.find(p => p.id === polId);
    return pol ? pol.name : 'Organization Compliance Policy';
  };

  // DEDUPLICATION RESOLUTION (Requirement 10):
  // Filter out historical duplicates representing the same resource/decision. Keep only the latest active evaluation.
  const uniqueEvaluations = useMemo(() => {
    const map = new Map<string, PolicyEvaluationData>();
    
    // Sort evaluations by ID ascending so newer evaluations overwrite older ones
    const sorted = [...evaluations].sort((a, b) => a.id - b.id);
    
    sorted.forEach(ev => {
      const dec = getDecisionForEval(ev.decision_id, ev);
      const resourceKey = dec ? dec.instance_id : `decision-${ev.decision_id}`;
      map.set(resourceKey, ev);
    });
    
    return Array.from(map.values()).sort((a, b) => b.id - a.id);
  }, [evaluations, decisions]);

  // Aggregate Stats (Computed from deduplicated unique evaluations)
  const stats = useMemo(() => {
    let approved = 0;
    let blocked = 0;
    let pending = 0;
    let rejected = 0;

    uniqueEvaluations.forEach(ev => {
      const opStatus = (ev.operator_status || 'Pending').toLowerCase();
      const compStatus = (ev.compliance_status || ev.status || 'Approved').toLowerCase();

      if (opStatus === 'approved') approved++;
      else if (opStatus === 'rejected') rejected++;
      
      if (compStatus === 'blocked') blocked++;
      
      if (opStatus === 'pending') pending++;
    });

    return {
      total: uniqueEvaluations.length,
      approved,
      blocked,
      pending,
      rejected
    };
  }, [uniqueEvaluations]);

  // Filtered Queue - strictly show ONLY resources with policy violations or requiring governance action
  const filteredEvaluations = useMemo(() => {
    return uniqueEvaluations.filter(ev => {
      const dec = getDecisionForEval(ev.decision_id, ev);
      const instId = dec ? dec.instance_id : '';
      const rName = getResourceName(instId);
      const actionName = dec ? dec.decision : '';

      // Policy Violation Filter: ONLY resources that violated policy (Blocked, Pending Approval, Rejected) are shown.
      // Resources that are Approved/compliant are excluded so only violations are listed.
      const statusLower = (ev.status || '').toLowerCase();
      const compStatusLower = (ev.compliance_status || '').toLowerCase();
      const opStatusLower = (ev.operator_status || '').toLowerCase();

      const isViolated = statusLower === 'blocked' || 
                         statusLower === 'pending approval' || 
                         statusLower === 'pending' || 
                         statusLower === 'rejected' ||
                         compStatusLower === 'blocked' ||
                         compStatusLower === 'pending approval' ||
                         opStatusLower === 'rejected';

      if (!isViolated) {
        return false;
      }

      const matchesSearch = instId.toLowerCase().includes(searchQuery.toLowerCase()) || 
                            rName.toLowerCase().includes(searchQuery.toLowerCase()) ||
                            actionName.toLowerCase().includes(searchQuery.toLowerCase()) ||
                            ev.reason.toLowerCase().includes(searchQuery.toLowerCase());

      const statusMap: Record<string, string> = {
        blocked: 'blocked',
        pending: 'pending approval',
        rejected: 'rejected'
      };

      const matchesStatus = statusFilter === 'all' || ev.status.toLowerCase() === (statusMap[statusFilter] || statusFilter);

      const type = getResourceType(instId).toLowerCase();
      const matchesService = serviceFilter === 'all' || type === serviceFilter.toLowerCase();

      const env = getResourceEnv(instId).toLowerCase();
      const matchesEnv = envFilter === 'all' || env === envFilter.toLowerCase();

      const polName = getPolicyName(ev.policy_id).toLowerCase();
      const matchesPolicy = policyFilter === 'all' || polName.includes(policyFilter.toLowerCase());

      const reviewer = (ev.reviewed_by || 'System').toLowerCase();
      const matchesReviewer = reviewerFilter === 'all' || reviewer === reviewerFilter.toLowerCase();

      return matchesSearch && matchesStatus && matchesService && matchesEnv && matchesPolicy && matchesReviewer;
    });
  }, [uniqueEvaluations, searchQuery, statusFilter, serviceFilter, envFilter, policyFilter, reviewerFilter, policies]);

  const handleInspectClick = (evalId: number) => {
    if (selectedEvalId === evalId && isWorkspaceOpen) {
      handleCloseWorkspace();
    } else if (isWorkspaceOpen && selectedEvalId !== evalId) {
      // Switching between Resource A and Resource B smoothly
      setIsWorkspaceLoading(true);
      setSelectedEvalId(evalId);
      setTimeout(() => {
        setIsWorkspaceLoading(false);
        if (workspaceRef.current) {
          workspaceRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      }, 160);
    } else {
      // Opening workspace smoothly
      setSelectedEvalId(evalId);
      setIsWorkspaceOpen(true);
      setTimeout(() => {
        if (workspaceRef.current) {
          workspaceRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      }, 100);
    }
  };

  const selectedEvaluation = evaluations.find(e => e.id === selectedEvalId);
  const selectedDecision = selectedEvaluation ? getDecisionForEval(selectedEvaluation.decision_id, selectedEvaluation) : null;

  const renderPolicyWorkspace = () => {
    if (!selectedEvaluation || !isWorkspaceOpen) return null;
    return (
      <div 
        style={{ 
          display: 'grid',
          gridTemplateRows: isWorkspaceOpen && selectedEvaluation ? '1fr' : '0fr',
          opacity: isWorkspaceOpen && selectedEvaluation ? 1 : 0,
          transform: isWorkspaceOpen && selectedEvaluation ? 'translateY(0)' : 'translateY(-12px)',
          transition: 'grid-template-rows 300ms cubic-bezier(0.16, 1, 0.3, 1), opacity 280ms ease-out, transform 280ms ease-out',
          pointerEvents: isWorkspaceOpen && selectedEvaluation ? 'auto' : 'none'
        }}
      >
        <div style={{ overflow: 'hidden' }}>
          {selectedEvaluation && (
            <div 
              ref={workspaceRef}
              className="details-panel-container"
              style={{ 
                backgroundColor: '#ffffff', 
                border: '1.5px solid #818cf8', 
                borderRadius: '14px', 
                boxShadow: '0 8px 30px rgba(99, 102, 241, 0.12)',
                padding: '24px',
                display: 'flex',
                flexDirection: 'column',
                gap: '20px'
              }}
            >
              {/* WORKSPACE HEADER */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '18px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                  <div style={{
                    width: '44px',
                    height: '44px',
                    borderRadius: '12px',
                    backgroundColor: 'rgba(99, 102, 241, 0.12)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#4f46e5',
                    border: '1.5px solid rgba(99, 102, 241, 0.3)'
                  }}>
                    <Eye size={22} />
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    <div style={{ fontSize: '16px', color: '#0f172a', fontWeight: 800, letterSpacing: '-0.01em', margin: 0 }}>
                      POLICY EVALUATION WORKSPACE
                    </div>
                    <div style={{ fontSize: '12.5px', color: '#475569', display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
                      <span><span style={{ color: '#64748b', fontWeight: 600 }}>Evaluation ID:</span> <span style={{ fontFamily: 'var(--font-mono)', color: '#4f46e5', fontWeight: 800 }}>PE-00{selectedEvaluation.id}</span></span>
                      <span style={{ color: '#cbd5e1' }}>|</span>
                      <span><span style={{ color: '#64748b', fontWeight: 600 }}>Resource ID:</span> <span style={{ fontFamily: 'var(--font-mono)', color: '#0f172a', fontWeight: 800 }}>{selectedDecision ? selectedDecision.instance_id : 'Not Available'}</span></span>
                      <span style={{ color: '#cbd5e1' }}>|</span>
                      <span><span style={{ color: '#64748b', fontWeight: 600 }}>Resource Name:</span> <span style={{ color: '#1e293b', fontWeight: 700 }}>{getResourceName(selectedDecision ? selectedDecision.instance_id : '')}</span></span>
                      <span style={{ color: '#cbd5e1' }}>|</span>
                      <span>
                        <span style={{ color: '#64748b', fontWeight: 600 }}>Service:</span>{' '}
                        <span style={{ 
                          fontSize: '11px', 
                          fontWeight: 800, 
                          textTransform: 'uppercase', 
                          color: '#4f46e5', 
                          backgroundColor: '#e0e7ff', 
                          padding: '3px 8px', 
                          borderRadius: '4px',
                          border: '1px solid #c7d2fe'
                        }}>
                          {getResourceType(selectedDecision ? selectedDecision.instance_id : '')}
                        </span>
                      </span>
                    </div>
                  </div>
                </div>

                <button
                  onClick={handleCloseWorkspace}
                  style={{
                    backgroundColor: '#fef2f2',
                    border: '1px solid #fecaca',
                    borderRadius: '8px',
                    color: '#dc2626',
                    fontSize: '12px',
                    fontWeight: 700,
                    padding: '8px 18px',
                    cursor: 'pointer',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '6px',
                    transition: 'all 0.15s ease'
                  }}
                >
                  <X size={14} />
                  <span>Close Workspace</span>
                </button>
              </div>

              {/* THREE PROFESSIONAL BENTO COLUMNS GRID */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.05fr 1fr', gap: '20px', alignItems: 'stretch' }}>
                
                {/* LEFT COLUMN: POLICY EVALUATION SUMMARY (PURPLE BENTO) */}
                <div style={{ 
                  backgroundColor: '#faf5ff', 
                  border: '1.5px solid #d8b4fe', 
                  borderRadius: '12px', 
                  padding: '20px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '14px',
                  boxShadow: '0 1px 4px rgba(168, 85, 247, 0.06)'
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e9d5ff', paddingBottom: '12px' }}>
                    <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#6b21a8', margin: 0, textTransform: 'uppercase', letterSpacing: '0.6px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <ShieldCheck size={16} style={{ color: '#9333ea' }} />
                      Evaluation Summary
                    </h3>
                    <span style={{ fontSize: '11px', color: '#7e22ce', fontWeight: 800, fontFamily: 'var(--font-mono)', backgroundColor: '#f3e8ff', padding: '2px 8px', borderRadius: '4px', border: '1px solid #e9d5ff' }}>
                      PE-00{selectedEvaluation.id}
                    </span>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '12px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Policy Status:</span>
                      <span style={{ 
                        fontSize: '11px', 
                        fontWeight: 800, 
                        color: selectedEvaluation.status === 'Approved' ? '#15803d' : selectedEvaluation.status === 'Blocked' ? '#dc2626' : selectedEvaluation.status === 'Rejected' ? '#64748b' : '#b45309', 
                        backgroundColor: selectedEvaluation.status === 'Approved' ? '#dcfce7' : selectedEvaluation.status === 'Blocked' ? '#fee2e2' : selectedEvaluation.status === 'Rejected' ? '#f1f5f9' : '#fef3c7', 
                        padding: '3px 10px', 
                        borderRadius: '12px',
                        border: '1px solid ' + (selectedEvaluation.status === 'Approved' ? '#86efac' : selectedEvaluation.status === 'Blocked' ? '#fca5a5' : selectedEvaluation.status === 'Rejected' ? '#cbd5e1' : '#fde68a')
                      }}>
                        {selectedEvaluation.status || 'Not Available'}
                      </span>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Applied Policy:</span>
                      <span style={{ color: '#0f172a', fontWeight: 700, textAlign: 'right' }}>
                        {getPolicyName(selectedEvaluation.policy_id)}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Evaluation Reason:</span>
                      <div style={{ backgroundColor: '#ffffff', border: '1px solid #e9d5ff', borderRadius: '8px', padding: '10px 12px', color: '#1e293b', lineHeight: 1.45, fontSize: '12px' }}>
                        {selectedEvaluation.reason || 'Not Available'}
                      </div>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Associated Decision:</span>
                      <span style={{ color: '#4f46e5', fontFamily: 'var(--font-mono)', fontWeight: 800 }}>DEC-00{selectedEvaluation.decision_id}</span>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Environment:</span>
                      <span style={{ color: '#0f172a', fontWeight: 700 }}>{getResourceEnv(selectedDecision ? selectedDecision.instance_id : '')}</span>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Reviewed By:</span>
                      <span style={{ color: selectedEvaluation.reviewed_by === 'Operator' ? '#7e22ce' : '#0284c7', fontWeight: 800 }}>
                        {selectedEvaluation.reviewed_by || 'System'}
                      </span>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid #f3e8ff' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Evaluated At:</span>
                      <span style={{ color: '#475569', fontWeight: 600 }}>{formatRelativeTime(selectedEvaluation.created_at)}</span>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0' }}>
                      <span style={{ color: '#475569', fontWeight: 600 }}>Last Updated:</span>
                      <span style={{ color: '#475569', fontWeight: 600 }}>{formatRelativeTime(selectedEvaluation.updated_at || selectedEvaluation.created_at)}</span>
                    </div>
                  </div>
                </div>

                {/* CENTER COLUMN: APPLIED ORGANIZATION POLICIES (BLUE BENTO) */}
                <div style={{ 
                  backgroundColor: '#eff6ff', 
                  border: '1.5px solid #93c5fd', 
                  borderRadius: '12px', 
                  padding: '20px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '14px',
                  justifyContent: 'space-between',
                  boxShadow: '0 1px 4px rgba(59, 130, 246, 0.06)'
                }}>

                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #bfdbfe', paddingBottom: '12px', marginBottom: '14px' }}>
                      <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#1e40af', margin: 0, textTransform: 'uppercase', letterSpacing: '0.6px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <ShieldAlert size={16} style={{ color: '#2563eb' }} />
                        Applied Organization Policy
                      </h3>
                      <span style={{ fontSize: '11px', color: '#1d4ed8', fontWeight: 700, backgroundColor: '#dbeafe', padding: '2px 8px', borderRadius: '4px', border: '1px solid #bfdbfe' }}>
                        Resource Specific
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', maxHeight: '320px', overflowY: 'auto', paddingRight: '4px' }}>
                      {isWorkspaceLoading ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', padding: '12px' }}>
                          <div style={{ height: '14px', width: '60%', backgroundColor: '#dbeafe', borderRadius: '4px' }} className="animate-pulse" />
                          <div style={{ height: '10px', width: '85%', backgroundColor: '#e2e8f0', borderRadius: '4px' }} className="animate-pulse" />
                          <div style={{ height: '10px', width: '40%', backgroundColor: '#e2e8f0', borderRadius: '4px' }} className="animate-pulse" />
                        </div>
                      ) : (() => {
                        const matchedPol = selectedEvaluation.policy_id 
                          ? policies.find(p => p.id === selectedEvaluation.policy_id) 
                          : null;

                        const status = selectedEvaluation.status;
                        let badgeBg = '#dcfce7';
                        let badgeColor = '#15803d';
                        let badgeBorder = '#86efac';
                        let Icon = ShieldCheck;

                        if (status === 'Blocked') {
                          badgeBg = '#fee2e2';
                          badgeColor = '#dc2626';
                          badgeBorder = '#fca5a5';
                          Icon = ShieldAlert;
                        } else if (status === 'Pending Approval' || status === 'Pending') {
                          badgeBg = '#fef3c7';
                          badgeColor = '#b45309';
                          badgeBorder = '#fde68a';
                          Icon = Clock;
                        } else if (status === 'Rejected') {
                          badgeBg = '#f1f5f9';
                          badgeColor = '#64748b';
                          badgeBorder = '#cbd5e1';
                          Icon = XCircle;
                        }

                        // Case: policy_id = null (Standard Compliance Check)
                        if (!matchedPol) {
                          return (
                            <div 
                              style={{
                                padding: '16px',
                                backgroundColor: '#ffffff',
                                border: '1.5px solid #bfdbfe',
                                borderRadius: '10px',
                                display: 'flex',
                                flexDirection: 'column',
                                gap: '12px'
                              }}
                            >
                              <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '10px' }}>
                                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px' }}>
                                  <div style={{ marginTop: '2px', color: '#2563eb' }}>
                                    <ShieldCheck size={20} />
                                  </div>
                                  <div>
                                    <strong style={{ fontSize: '14px', color: '#0f172a', display: 'block', fontWeight: 800 }}>
                                      Standard Compliance Check
                                    </strong>
                                    <span style={{ fontSize: '11px', color: '#64748b', fontFamily: 'var(--font-mono)' }}>
                                      Policy: Standard Governance
                                    </span>
                                  </div>
                                </div>
                                <span style={{ fontSize: '11px', fontWeight: 800, padding: '3px 8px', borderRadius: '4px', backgroundColor: '#dbeafe', color: '#1d4ed8', whiteSpace: 'nowrap', border: '1px solid #bfdbfe' }}>
                                  Standard Check
                                </span>
                              </div>

                              <div style={{ fontSize: '12px', lineHeight: 1.5, backgroundColor: '#f8fafc', padding: '10px 12px', borderRadius: '6px', border: '1px solid #e2e8f0', color: '#334155' }}>
                                No specific organizational policy was violated for this evaluation. Standard baseline compliance evaluation completed.
                              </div>

                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '11px', color: '#64748b', borderTop: '1px solid #e2e8f0', paddingTop: '10px' }}>
                                <span>Policy Status: <strong style={{ color: '#0f172a' }}>Baseline Compliant</strong></span>
                                <span>Scope: <span style={{ color: '#0f172a', fontWeight: 600 }}>General Governance</span></span>
                              </div>
                            </div>
                          );
                        }

                        // Matched Organization Policy
                        return (
                          <div 
                            key={matchedPol.id}
                            style={{
                              padding: '16px',
                              backgroundColor: '#ffffff',
                              border: '1.5px solid #bfdbfe',
                              borderRadius: '10px',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '12px'
                            }}
                          >
                            <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '10px' }}>
                              <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px' }}>
                                <div style={{ marginTop: '2px', color: badgeColor }}>
                                  <Icon size={20} />
                                </div>
                                <div>
                                  <strong style={{ fontSize: '14px', color: '#0f172a', display: 'block', fontWeight: 800 }}>
                                    {matchedPol.name}
                                  </strong>
                                  <span style={{ fontSize: '11px', color: '#2563eb', fontFamily: 'var(--font-mono)', fontWeight: 800 }}>
                                    POL-00{matchedPol.id}
                                  </span>
                                </div>
                              </div>
                              <span style={{ fontSize: '11px', fontWeight: 800, padding: '3px 8px', borderRadius: '4px', backgroundColor: badgeBg, color: badgeColor, border: `1px solid ${badgeBorder}`, whiteSpace: 'nowrap' }}>
                                {status || 'Not Available'}
                              </span>
                            </div>

                            <div style={{ fontSize: '12px', color: '#334155', lineHeight: 1.45 }}>
                              {matchedPol.description}
                            </div>

                            <div style={{ fontSize: '12px', lineHeight: 1.45, backgroundColor: '#f8fafc', padding: '10px 12px', borderRadius: '6px', border: '1px solid #e2e8f0', color: '#334155' }}>
                              <strong style={{ color: '#475569', display: 'block', marginBottom: '3px' }}>Reason:</strong>
                              {selectedEvaluation.reason || 'Not Available'}
                            </div>
                          </div>
                        );
                      })()}
                    </div>
                  </div>

                  <button
                    onClick={() => setShowPolicyDefsModal(true)}
                    style={{
                      width: '100%',
                      padding: '10px 14px',
                      backgroundColor: '#ffffff',
                      border: '1.5px solid #93c5fd',
                      borderRadius: '8px',
                      color: '#1d4ed8',
                      fontSize: '12px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '6px',
                      marginTop: '10px',
                      boxShadow: '0 1px 2px rgba(37,99,235,0.06)',
                      transition: 'all 0.15s ease'
                    }}
                  >
                    <Layers size={14} />
                    <span>View Policy Definitions</span>
                  </button>
                </div>

                {/* RIGHT COLUMN: OPERATOR DECISION & CONTROLS (GREEN BENTO) */}
                <div style={{ 
                  backgroundColor: '#f0fdf4', 
                  border: '1.5px solid #86efac', 
                  borderRadius: '12px', 
                  padding: '20px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '14px',
                  justifyContent: 'space-between',
                  boxShadow: '0 1px 4px rgba(34, 197, 94, 0.06)'
                }}>

                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #bbf7d0', paddingBottom: '12px', marginBottom: '14px' }}>
                      <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#166534', margin: 0, textTransform: 'uppercase', letterSpacing: '0.6px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <CheckCircle size={16} style={{ color: '#16a34a' }} />
                        Operator Decision & Controls
                      </h3>
                      <span style={{ fontSize: '11px', color: selectedEvaluation.reviewed_by === 'Operator' ? '#7e22ce' : '#0284c7', fontWeight: 700 }}>
                        Reviewer: {selectedEvaluation.reviewed_by || 'System'}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '12px' }}>
                      <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px' }}>
                        <span style={{ fontSize: '10px', color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Compliance Status</span>
                        <div style={{ fontSize: '16px', fontWeight: 800, color: (selectedEvaluation.compliance_status || selectedEvaluation.status) === 'Approved' ? '#15803d' : (selectedEvaluation.compliance_status || selectedEvaluation.status) === 'Blocked' ? '#dc2626' : '#b45309', marginTop: '4px' }}>
                          {(selectedEvaluation.compliance_status || selectedEvaluation.status) || 'Not Available'}
                        </div>
                      </div>

                      <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px' }}>
                        <span style={{ fontSize: '10px', color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Operator Approval Status</span>
                        <div style={{ fontSize: '16px', fontWeight: 800, color: selectedEvaluation.operator_status === 'Approved' ? '#15803d' : selectedEvaluation.operator_status === 'Rejected' ? '#dc2626' : '#b45309', marginTop: '4px' }}>
                          {selectedEvaluation.operator_status || 'Pending'}
                        </div>
                      </div>

                      <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px' }}>
                        <span style={{ fontSize: '10px', color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Decision Rationale & Notes</span>
                        <div style={{ fontSize: '12px', color: '#334155', marginTop: '4px', lineHeight: 1.45 }}>
                          {selectedDecision ? selectedDecision.rationale || selectedDecision.reason || selectedEvaluation.reason || 'Standard policy evaluation completed.' : selectedEvaluation.reason || 'Standard policy evaluation completed.'}
                        </div>
                      </div>

                      <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #bbf7d0', borderRadius: '8px', padding: '12px' }}>
                        <span style={{ fontSize: '10px', color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Decision Timestamp</span>
                        <div style={{ fontSize: '12px', color: '#334155', marginTop: '4px', fontWeight: 600 }}>
                          {formatRelativeTime(selectedEvaluation.updated_at || selectedEvaluation.created_at)}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* INFORMATIONAL DECISION STATUS DISPLAY */}
                  <div style={{ marginTop: '12px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    {(selectedEvaluation.compliance_status || selectedEvaluation.status) === 'Blocked' && (
                      <div style={{ 
                        backgroundColor: '#fef2f2',
                        border: '1.5px solid #fca5a5',
                        borderRadius: '10px',
                        padding: '14px',
                        fontSize: '12px',
                        color: '#dc2626'
                      }}>
                        <div style={{ fontWeight: 800, display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', fontSize: '13px' }}>
                          <ShieldAlert size={16} />
                          <span>Blocked by Governance Policy</span>
                        </div>
                        <div style={{ fontSize: '12px', color: '#991b1b', lineHeight: 1.45 }}>
                          This recommendation triggers a governance policy block violation.
                        </div>
                      </div>
                    )}
                    {selectedEvaluation.operator_status === 'Pending' ? (
                      <div style={{ 
                        backgroundColor: '#fffbeb',
                        border: '1.5px solid #fde68a',
                        borderRadius: '10px',
                        padding: '14px',
                        fontSize: '12px',
                        color: '#b45309'
                      }}>
                        <div style={{ fontWeight: 800, display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', fontSize: '13px' }}>
                          <Clock size={16} />
                          <span>Pending Operator Review</span>
                        </div>
                        <div style={{ fontSize: '12px', color: '#92400e', lineHeight: 1.45 }}>
                          This evaluation is awaiting operator review. Use the Operator Actions column in the main queue table to Approve or Reject.
                        </div>
                      </div>
                    ) : selectedEvaluation.operator_status === 'Approved' ? (
                      <div style={{ 
                        backgroundColor: '#f0fdf4',
                        border: '1.5px solid #86efac',
                        borderRadius: '10px',
                        padding: '14px',
                        fontSize: '12px',
                        color: '#15803d'
                      }}>
                        <div style={{ fontWeight: 800, display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', fontSize: '13px' }}>
                          <CheckCircle size={16} />
                          <span>Operator Approved</span>
                        </div>
                        <div style={{ fontSize: '12px', color: '#166534', lineHeight: 1.45 }}>
                          This evaluation was approved by the operator.
                        </div>
                      </div>
                    ) : selectedEvaluation.operator_status === 'Rejected' ? (
                      <div style={{ 
                        backgroundColor: '#f8fafc',
                        border: '1.5px solid #cbd5e1',
                        borderRadius: '10px',
                        padding: '14px',
                        fontSize: '12px',
                        color: '#475569'
                      }}>
                        <div style={{ fontWeight: 800, display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', color: '#0f172a', fontSize: '13px' }}>
                          <XCircle size={16} />
                          <span>Operator Rejected</span>
                        </div>
                        <div style={{ fontSize: '12px', color: '#475569', lineHeight: 1.45 }}>
                          This evaluation was rejected by the operator.
                        </div>
                      </div>
                    ) : null}
                  </div>

                </div>

              </div>

            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="dashboard-content animate-fade-in">
      
      {/* 1. UNIFIED TOP TOOLBAR */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        backgroundColor: '#ffffff',
        border: '1px solid #cbd5e1',
        borderRadius: '12px',
        padding: '12px 20px',
        boxShadow: '0 1px 3px rgba(15,23,42,0.06)'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
          <div>
            <h1 style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', margin: 0, letterSpacing: '-0.02em' }}>
              Policy & Governance Engine
            </h1>
            <p style={{ fontSize: '12px', color: '#475569', margin: '2px 0 0 0' }}>
              Automated compliance validation and human-in-the-loop review
            </p>
          </div>
          <span style={{ 
            fontSize: '11px', 
            fontWeight: 800, 
            color: '#15803d', 
            backgroundColor: '#dcfce7', 
            padding: '4px 10px', 
            borderRadius: '20px',
            border: '1px solid #bbf7d0',
            display: 'inline-flex',
            alignItems: 'center',
            gap: '4px'
          }}>
            <ShieldCheck size={13} />
            Enforcement Active
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button 
            onClick={handleValidate}
            disabled={refreshing || loading}
            style={{ 
              backgroundColor: '#4f46e5',
              color: '#ffffff',
              border: 'none',
              cursor: refreshing || loading ? 'not-allowed' : 'pointer',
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
            {refreshing ? <RefreshCw size={13} className="animate-spin" /> : <Play size={13} fill="#ffffff" />}
            {refreshing ? 'Evaluating Compliance...' : 'Run Policy Validation'}
          </button>
          <button 
            onClick={loadPoliciesData}
            disabled={loading}
            style={{ 
              backgroundColor: '#ffffff',
              color: '#334155',
              border: '1px solid #cbd5e1',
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

      {error && (
        <div style={{ 
          backgroundColor: 'var(--danger-glow)', 
          border: '1px solid rgba(239, 68, 68, 0.2)', 
          borderRadius: 'var(--radius-md)', 
          padding: '14px 18px',
          color: 'var(--danger)',
          fontSize: '13px',
          display: 'flex',
          alignItems: 'center',
          gap: '10px'
        }}>
          <ShieldAlert size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* 2. SUMMARY CARDS */}
      <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
        {/* Approved Card */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #86efac', borderRadius: '12px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(16, 185, 129, 0.06)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#15803d', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Approved
            </span>
            <div style={{ backgroundColor: 'rgba(16, 185, 129, 0.12)', color: 'var(--success)', width: '30px', height: '30px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <ShieldCheck size={16} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: 'var(--success)' }}>
            {loading ? '...' : stats.approved}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b' }}>
            Compliant & verified actions
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--success)' }} />
        </div>

        {/* Blocked Card */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #fca5a5', borderRadius: '12px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(239, 68, 68, 0.06)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#dc2626', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Blocked
            </span>
            <div style={{ backgroundColor: 'rgba(239, 68, 68, 0.12)', color: 'var(--danger)', width: '30px', height: '30px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Ban size={16} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: 'var(--danger)' }}>
            {loading ? '...' : stats.blocked}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b' }}>
            Safety policy violations
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--danger)' }} />
        </div>

        {/* Pending Approval Card */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #fde68a', borderRadius: '12px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(245, 158, 11, 0.06)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#b45309', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Pending Approval
            </span>
            <div style={{ backgroundColor: 'rgba(245, 158, 11, 0.12)', color: 'var(--warning)', width: '30px', height: '30px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Clock size={16} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: 'var(--warning)' }}>
            {loading ? '...' : stats.pending}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b' }}>
            Awaiting operator review
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--warning)' }} />
        </div>

        {/* Rejected Card */}
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #cbd5e1', borderRadius: '12px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(100, 116, 139, 0.06)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Rejected
            </span>
            <div style={{ backgroundColor: 'rgba(148, 163, 184, 0.12)', color: 'var(--text-muted)', width: '30px', height: '30px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <XCircle size={16} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: 'var(--text-muted)' }}>
            {loading ? '...' : stats.rejected}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '12px', color: '#64748b' }}>
            Overridden by operator
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: 'var(--text-dark)' }} />
        </div>
      </div>

      {/* 3. FILTER BAR */}
      <div className="panel-card" style={{ padding: '16px 20px', display: 'grid', gridTemplateColumns: '1.4fr repeat(5, 1fr) auto', gap: '12px', alignItems: 'center', backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px' }}>
        {/* Search */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Search</label>
          <div style={{ position: 'relative', width: '100%' }}>
            <Search size={15} style={{ position: 'absolute', left: '12px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
            <input
              type="text"
              placeholder="Search resource ID or reason..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px 8px 34px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                color: '#0f172a',
                fontSize: '12.5px',
                outline: 'none'
              }}
            />
          </div>
        </div>

        {/* Status */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Status</label>
          <div style={{ position: 'relative' }}>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                color: '#0f172a',
                fontSize: '12.5px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Violations</option>
              <option value="blocked">Blocked</option>
              <option value="pending">Pending Approval</option>
              <option value="rejected">Rejected</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        {/* Service */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Service</label>
          <div style={{ position: 'relative' }}>
            <select
              value={serviceFilter}
              onChange={(e) => setServiceFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                color: '#0f172a',
                fontSize: '12.5px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Services</option>
              <option value="ec2">EC2 Instances</option>
              <option value="s3">S3 Buckets</option>
              <option value="lambda">Lambda Functions</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        {/* Environment */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Environment</label>
          <div style={{ position: 'relative' }}>
            <select
              value={envFilter}
              onChange={(e) => setEnvFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                color: '#0f172a',
                fontSize: '12.5px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Environments</option>
              <option value="production">Production</option>
              <option value="staging">Staging</option>
              <option value="development">Development</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        {/* Applied Policy */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Applied Policy</label>
          <div style={{ position: 'relative' }}>
            <select
              value={policyFilter}
              onChange={(e) => setPolicyFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                color: '#0f172a',
                fontSize: '12.5px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Policies</option>
              {policies.map(p => (
                <option key={p.id} value={p.name}>{p.name}</option>
              ))}
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        {/* Reviewer */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Reviewer</label>
          <div style={{ position: 'relative' }}>
            <select
              value={reviewerFilter}
              onChange={(e) => setReviewerFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: '6px',
                color: '#0f172a',
                fontSize: '12.5px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Reviewers</option>
              <option value="system">System (Automated)</option>
              <option value="operator">Operator</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        {/* Reset Filters */}
        <div style={{ display: 'flex', alignItems: 'flex-end', height: '100%' }}>
          <button
            onClick={() => {
              setSearchQuery('');
              setStatusFilter('all');
              setServiceFilter('all');
              setEnvFilter('all');
              setPolicyFilter('all');
              setReviewerFilter('all');
            }}
            style={{
              padding: '8px 14px',
              backgroundColor: '#f8fafc',
              border: '1px solid #cbd5e1',
              borderRadius: '6px',
              color: '#475569',
              fontSize: '12px',
              fontWeight: 700,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
              transition: 'all 0.15s ease'
            }}
          >
            Clear Filters
          </button>
        </div>
      </div>

      {/* 4. POLICY EVALUATION QUEUE TABLE */}
      <div className="panel-card" style={{ padding: '24px', border: '1.5px solid #cbd5e1', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(15,23,42,0.06)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ fontSize: '17px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <ShieldAlert size={20} style={{ color: '#dc2626' }} />
              Policy Violations Queue ({filteredEvaluations.length})
            </h2>
            <span style={{ fontSize: '12.5px', color: '#64748b', marginTop: '3px', display: 'inline-block' }}>
              Only showing resources with active policy violations or pending review
            </span>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13.5px' }}>
            <thead>
              <tr style={{ borderBottom: '2px solid #cbd5e1', color: '#475569', backgroundColor: '#f8fafc' }}>
                <th style={{ padding: '12px 14px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px', width: '100px' }}>Violation</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Resource ID</th>
                <th style={{ padding: '12px 14px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Service</th>
                <th style={{ padding: '12px 14px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Environment</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Action (Decision)</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Applied Policy</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Policy Status</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px', textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && evaluations.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ padding: '40px', textAlign: 'center' }}>
                    <RefreshCw size={24} className="animate-spin" style={{ color: 'var(--primary)' }} />
                  </td>
                </tr>
              ) : filteredEvaluations.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ padding: '40px', textAlign: 'center', color: '#64748b', fontSize: '13.5px' }}>
                    No active policy violations detected. All monitored resources are currently policy compliant.
                  </td>
                </tr>
              ) : (
                filteredEvaluations.map((ev, index) => {
                  const dec = getDecisionForEval(ev.decision_id, ev);
                  const instId = dec ? dec.instance_id : `DEC-00${ev.decision_id}`;
                  const rName = getResourceName(instId);
                  const type = getResourceType(instId);
                  const env = getResourceEnv(instId);
                  const polName = getPolicyName(ev.policy_id);
                  const isSelected = selectedEvalId === ev.id;
                  const isPending = ev.operator_status === 'Pending';
                  const isActioning = actioningId === ev.id;

                  let serviceColor = '#4f46e5';
                  let serviceBadgeBg = '#e0e7ff';
                  if (type === 's3') {
                    serviceColor = '#0284c7';
                    serviceBadgeBg = '#e0f2fe';
                  } else if (type === 'lambda') {
                    serviceColor = '#16a34a';
                    serviceBadgeBg = '#dcfce7';
                  }

                  // Unified Policy Status styling
                  let compColor = '#64748b';
                  let compBg = '#f1f5f9';
                  let compBorder = '#cbd5e1';
                  let compLabel = ev.compliance_status || ev.status;

                  if (ev.operator_status === 'Approved' || compLabel === 'Approved') {
                    compColor = '#15803d';
                    compBg = '#dcfce7';
                    compBorder = '#86efac';
                    compLabel = 'Approved';
                  } else if (ev.operator_status === 'Rejected') {
                    compColor = '#dc2626';
                    compBg = '#fee2e2';
                    compBorder = '#fca5a5';
                    compLabel = 'Rejected';
                  } else if (compLabel === 'Blocked') {
                    compColor = '#dc2626';
                    compBg = '#fee2e2';
                    compBorder = '#fca5a5';
                    compLabel = 'Blocked';
                  } else if (compLabel === 'Pending Approval' || compLabel === 'Pending' || ev.operator_status === 'Pending') {
                    compColor = '#b45309';
                    compBg = '#fef3c7';
                    compBorder = '#fde68a';
                    compLabel = 'Pending Review';
                  }

                  return (
                    <React.Fragment key={ev.id}>
                      <tr 
                      key={ev.id}
                      onClick={() => handleInspectClick(ev.id)}
                      style={{ 
                        borderBottom: '1px solid #f1f5f9',
                        cursor: 'pointer',
                        backgroundColor: isSelected ? 'rgba(99, 102, 241, 0.08)' : 'transparent',
                        borderLeft: isSelected ? '4px solid #6366f1' : '4px solid transparent',
                        transition: 'all 0.15s ease'
                      }}
                      onMouseEnter={(e) => !isSelected && (e.currentTarget.style.backgroundColor = '#f8fafc')}
                      onMouseLeave={(e) => !isSelected && (e.currentTarget.style.backgroundColor = 'transparent')}
                    >
                      <td style={{ padding: '14px 14px', color: '#475569', fontWeight: 800, fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
                        {index + 1 < 10 ? `0${index + 1}` : index + 1}
                      </td>
                      <td style={{ padding: '14px 16px' }}>
                        <div style={{ fontFamily: 'var(--font-mono)', fontWeight: 800, color: '#0f172a', fontSize: '14px' }}>
                          {instId}
                        </div>
                        <div style={{ fontSize: '12px', color: '#64748b', marginTop: '2px', fontWeight: 600 }}>
                          {rName}
                        </div>
                      </td>
                      <td style={{ padding: '14px 14px' }}>
                        <span style={{ 
                          fontSize: '11px', 
                          fontWeight: 800, 
                          color: serviceColor, 
                          backgroundColor: serviceBadgeBg, 
                          padding: '3px 8px', 
                          borderRadius: '4px',
                          textTransform: 'uppercase'
                        }}>
                          {type}
                        </span>
                      </td>
                      <td style={{ padding: '14px 14px' }}>
                        <span style={{ 
                          fontSize: '12px', 
                          color: '#334155', 
                          fontWeight: 700, 
                          backgroundColor: '#f1f5f9', 
                          padding: '3px 8px', 
                          borderRadius: '4px',
                          border: '1px solid #e2e8f0'
                        }}>
                          {env}
                        </span>
                      </td>
                      <td style={{ padding: '14px 16px', fontWeight: 800, color: '#0f172a', fontSize: '13.5px' }}>
                        {dec ? dec.decision : 'Not Available'}
                      </td>
                      <td style={{ padding: '14px 16px', color: '#1e293b', fontWeight: 600, fontSize: '13px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <ShieldAlert size={14} style={{ color: compColor, flexShrink: 0 }} />
                          <span>{polName}</span>
                        </div>
                      </td>
                      <td style={{ padding: '14px 16px' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          <span style={{ 
                            fontSize: '12px', 
                            fontWeight: 700, 
                            color: compColor, 
                            backgroundColor: compBg, 
                            border: `1px solid ${compBorder}`,
                            padding: '4px 12px', 
                            borderRadius: '20px',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            width: 'fit-content'
                          }}>
                            <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: compColor }} />
                            {compLabel}
                          </span>
                          <span style={{ fontSize: '11px', color: '#64748b' }}>
                            {formatRelativeTime(ev.updated_at || ev.created_at)}
                          </span>
                        </div>
                      </td>
                      <td style={{ padding: '14px 16px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                        <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end', alignItems: 'center' }}>
                          {isPending && (
                            <>
                              <button
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleAction(ev.id, 'approve');
                                }}
                                disabled={isActioning}
                                style={{
                                  backgroundColor: '#dcfce7',
                                  color: '#15803d',
                                  border: '1px solid #86efac',
                                  borderRadius: '6px',
                                  padding: '6px 12px',
                                  fontSize: '11.5px',
                                  fontWeight: 700,
                                  cursor: isActioning ? 'not-allowed' : 'pointer'
                                }}
                              >
                                Approve
                              </button>
                              <button
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleAction(ev.id, 'reject');
                                }}
                                disabled={isActioning}
                                style={{
                                  backgroundColor: '#fee2e2',
                                  color: '#dc2626',
                                  border: '1px solid #fca5a5',
                                  borderRadius: '6px',
                                  padding: '6px 12px',
                                  fontSize: '11.5px',
                                  fontWeight: 700,
                                  cursor: isActioning ? 'not-allowed' : 'pointer'
                                }}
                              >
                                Reject
                              </button>
                            </>
                          )}
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleInspectClick(ev.id);
                            }}
                            style={{
                              backgroundColor: isSelected ? 'rgba(99, 102, 241, 0.25)' : 'rgba(99, 102, 241, 0.1)',
                              color: '#4f46e5',
                              border: '1.5px solid rgba(99, 102, 241, 0.35)',
                              borderRadius: '6px',
                              padding: '7px 16px',
                              fontSize: '12.5px',
                              fontWeight: 700,
                              cursor: 'pointer',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '5px',
                              transition: 'all 0.15s ease'
                            }}
                          >
                            <Eye size={14} />
                            {isSelected ? 'Inspecting' : 'Inspect'}
                          </button>
                        </div>
                      </td>
                    </tr>
                      {isSelected && isWorkspaceOpen && (
                        <tr>
                          <td colSpan={8} style={{ padding: '16px 20px', backgroundColor: 'rgba(99, 102, 241, 0.02)', borderBottom: '1px solid rgba(99, 102, 241, 0.2)' }}>
                            {renderPolicyWorkspace()}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
      {/* 6. POLICY DEFINITIONS MODAL */}
      {showPolicyDefsModal && (
        <div className="modal-backdrop" onClick={() => setShowPolicyDefsModal(false)}>
          <div className="modal-content-card" onClick={e => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid rgba(255,255,255,0.08)', paddingBottom: '14px', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <ShieldCheck size={18} style={{ color: 'var(--success)' }} />
                <h3 style={{ fontSize: '15px', fontWeight: 800, color: 'var(--text-main)', margin: 0 }}>
                  Active Governance Policy Definitions ({policies.length})
                </h3>
              </div>
              <button onClick={() => setShowPolicyDefsModal(false)} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
                <X size={18} />
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', maxHeight: '420px', overflowY: 'auto' }}>
              {policies.map(p => (
                <div key={p.id} style={{ backgroundColor: 'rgba(255,255,255,0.01)', border: '1px solid #cbd5e1', borderRadius: 'var(--radius-sm)', padding: '14px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '13px', fontWeight: 800, color: 'var(--text-main)' }}>{p.name}</span>
                    <span style={{ fontSize: '9px', fontWeight: 800, color: 'var(--success)', backgroundColor: 'var(--success-glow)', padding: '2px 6px', borderRadius: '3px' }}>Active Rule</span>
                  </div>
                  <p style={{ fontSize: '11px', color: 'var(--text-muted)', margin: 0, lineHeight: 1.4 }}>{p.description}</p>
                </div>
              ))}
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '20px' }}>
              <button onClick={() => setShowPolicyDefsModal(false)} style={{ padding: '8px 16px', backgroundColor: 'rgba(255,255,255,0.04)', border: '1px solid #cbd5e1', borderRadius: 'var(--radius-sm)', color: 'var(--text-main)', fontSize: '12px', cursor: 'pointer' }}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
};
