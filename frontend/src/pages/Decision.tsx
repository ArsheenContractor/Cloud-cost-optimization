import React, { useState, useEffect, useRef } from 'react';
import { 
  RefreshCw, 
  Search, 
  ChevronDown, 
  Coins, 
  AlertTriangle, 
  Send, 
  MoreVertical, 
  Trophy, 
  Award, 
  CheckCircle,
  Eye,
  ShieldAlert,
  Layers,
  HelpCircle,
  BarChart3,
  X,
  Star,
  History,
  Edit3,
  Download
} from 'lucide-react';
import { API_BASE_URL } from '../config';

interface DecisionData {
  id: number;
  instance_id: string;
  candidate_id: number | null;
  decision: string;
  rank_priority: number;
  rank_order: number;
  is_primary: boolean;
  is_policy_compliant: boolean;
  decision_score: number | null;
  estimated_monthly_savings: number;
  rationale: string;
  confidence_score: number;
  risk_level: string;
  is_active: boolean;
  execution_stage?: string;
  created_at: string;
  scoring_details?: any;
}

interface InstanceData {
  resource_id: string;
  resource_name: string;
  resource_type: string;
  state: string;
  region?: string;
  tags?: any;
  service_metadata?: any;
}

interface AlternativeRecommendation {
  decision: string;
  rank_order: number;
  decision_score: number | null;
  is_primary: boolean;
  is_policy_compliant: boolean;
  estimated_monthly_savings: number;
  risk_level: string;
  rationale: string;
  stacked_factor_scores?: any;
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

export const Decision: React.FC<{ 
  showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void;
  setActiveTab?: (tab: string) => void;
}> = ({ showToast, setActiveTab }) => {

  const [decisions, setDecisions] = useState<DecisionData[]>([]);
  const [instances, setInstances] = useState<InstanceData[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [validating, setValidating] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Search & Filter state
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [serviceFilter, setServiceFilter] = useState<string>('all');
  const [priorityFilter, setPriorityFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [envFilter, setEnvFilter] = useState<string>('all');
  const [sortBy, setSortBy] = useState<string>('rank');

  // Selected decision & inspector workspace state (Default clean state: NO resource inspected)
  const [selectedDecisionId, setSelectedDecisionId] = useState<number | null>(null);
  const [workspaceExpanded, setWorkspaceExpanded] = useState<boolean>(false);
  
  // Right Panel active tab state ('breakdown' | 'alternatives' | 'why_won' | 'audit')
  const [activeRightTab, setActiveRightTab] = useState<'breakdown' | 'alternatives' | 'why_won' | 'audit'>('breakdown');

  const [alternatives, setAlternatives] = useState<AlternativeRecommendation[]>([]);
  const [loadingAlternatives, setLoadingAlternatives] = useState<boolean>(false);
  const [explainabilityData, setExplainabilityData] = useState<any>(null);

  // Enterprise Dropdown & Modal Management state
  const [showMoreActionsMenu, setShowMoreActionsMenu] = useState<boolean>(false);
  const [activeModal, setActiveModal] = useState<'compare' | 'notes' | null>(null);
  const [starredDecisions, setStarredDecisions] = useState<number[]>([]);
  const [operatorNotes, setOperatorNotes] = useState<Record<number, string>>({});
  const [noteInput, setNoteInput] = useState<string>('');

  const workspaceRef = useRef<HTMLDivElement>(null);
  const moreActionsRef = useRef<HTMLDivElement>(null);

  // System stats aggregates
  const [systemStats, setSystemStats] = useState({
    totalActions: 0,
    pendingReview: 0,
    potentialSavings: 0,
    manualReview: 0
  });

  const handleCloseWorkspace = () => {
    setWorkspaceExpanded(false);
    setSelectedDecisionId(null);
    setActiveRightTab('breakdown');
    setAlternatives([]);
    setExplainabilityData(null);
  };

  useEffect(() => {
    loadDecisionsData();
    return () => {
      // Auto-close inspect state when user leaves Decision Engine page
      handleCloseWorkspace();
    };
  }, []);

  // Close dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (moreActionsRef.current && !moreActionsRef.current.contains(event.target as Node)) {
        setShowMoreActionsMenu(false);
      }
    };
    if (showMoreActionsMenu) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [showMoreActionsMenu]);

  // Keyboard escape listener to close menu or active modal
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setShowMoreActionsMenu(false);
        setActiveModal(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const loadDecisionsData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Fetch resources/instances details
      const instRes = await fetch(`${API_BASE_URL}/resources`);
      let instData: InstanceData[] = [];
      if (instRes.ok) {
        instData = await instRes.json();
        setInstances(instData);
      }

      // 2. Fetch active decisions
      const decRes = await fetch(`${API_BASE_URL}/decision?include_summary=true`);
      if (!decRes.ok) throw new Error('Failed to load optimization decisions');
      const data = await decRes.json();
      
      let decData: DecisionData[] = [];
      if (data && data.decisions) {
        decData = data.decisions;
      } else {
        decData = data || [];
      }
      
      setDecisions(decData);

      // Compute statistics from backend response (aligned with Dashboard)
      const pendingRevCount = decData.filter(d => ((d as any).operator_status?.toLowerCase() === 'pending' || !d.is_policy_compliant) && !d.decision.includes('Keep')).length;
      const totalSavings = decData.reduce((sum, d) => sum + (d.estimated_monthly_savings || 0), 0);

      setSystemStats({
        totalActions: decData.length,
        pendingReview: pendingRevCount,
        potentialSavings: totalSavings,
        manualReview: pendingRevCount
      });

    } catch (err: any) {
      setError(err.message || 'An error occurred while loading decisions.');
      showToast('Error loading decision engine data', 'error');
    } finally {
      setLoading(false);
    }
  };

  // Load alternatives & explainability data when selected decision changes
  useEffect(() => {
    if (selectedDecisionId) {
      fetchDecisionDetails(selectedDecisionId);
    } else {
      setAlternatives([]);
      setExplainabilityData(null);
    }
  }, [selectedDecisionId]);

  const fetchDecisionDetails = async (decisionId: number) => {
    setLoadingAlternatives(true);
    try {
      // 1. Fetch alternatives
      const altRes = await fetch(`${API_BASE_URL}/explainability/recommendations/${decisionId}/alternatives`);
      if (altRes.ok) {
        const altData = await altRes.json();
        if (altData && altData.alternative_rankings) {
          setAlternatives(altData.alternative_rankings);
        } else {
          setAlternatives([]);
        }
      } else {
        const currentDec = decisions.find(d => d.id === decisionId);
        if (currentDec) {
          setAlternatives([
            {
              decision: currentDec.decision,
              rank_order: currentDec.rank_order,
              decision_score: currentDec.decision_score,
              is_primary: true,
              is_policy_compliant: currentDec.is_policy_compliant,
              estimated_monthly_savings: currentDec.estimated_monthly_savings,
              risk_level: currentDec.risk_level,
              rationale: currentDec.rationale
            }
          ]);
        }
      }

      // 2. Fetch unified explainability details if available
      const expRes = await fetch(`${API_BASE_URL}/explainability/recommendations/${decisionId}`);
      if (expRes.ok) {
        const expData = await expRes.json();
        setExplainabilityData(expData);
      } else {
        setExplainabilityData(null);
      }
    } catch (e) {
      console.error("Failed to load decision inspection details", e);
    } finally {
      setLoadingAlternatives(false);
    }
  };

  const handleInspectClick = (decId: number) => {
    setSelectedDecisionId(decId);
    setWorkspaceExpanded(true);
    
    // Scroll workspace into view smoothly
    setTimeout(() => {
      if (workspaceRef.current) {
        workspaceRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    }, 100);
  };

  const handleSendToPolicyEngine = async () => {
    setValidating(true);
    try {
      const res = await fetch(`${API_BASE_URL}/policy/validate`, {
        method: 'POST'
      });
      if (!res.ok) throw new Error('Failed to validate active recommendations against policy rules');
      
      showToast('Decision recommendations sent to Policy Engine!', 'success');
      
      if (setActiveTab) {
        setActiveTab('policy');
      }
    } catch (err: any) {
      showToast('Failed to validate policies: ' + err.message, 'error');
    } finally {
      setValidating(false);
    }
  };

  const toggleStarDecision = (decId: number) => {
    setStarredDecisions(prev => {
      const isStarred = prev.includes(decId);
      if (isStarred) {
        showToast(`Removed importance star from DEC-00${decId}`, 'warning');
        return prev.filter(id => id !== decId);
      } else {
        showToast(`Marked DEC-00${decId} as important!`, 'success');
        return [...prev, decId];
      }
    });
    setShowMoreActionsMenu(false);
  };

  const handleExportDecisionReport = (dec: DecisionData) => {
    const reportPayload = {
      evaluation_id: `DEC-00${dec.id}`,
      resource_id: dec.instance_id,
      resource_name: getResourceName(dec.instance_id),
      service_type: getResourceType(dec.instance_id),
      recommendation: dec.decision,
      estimated_monthly_savings: dec.estimated_monthly_savings,
      decision_score: dec.decision_score,
      priority_rank: dec.rank_order,
      priority_level: dec.rank_priority === 1 ? 'High' : dec.rank_priority === 2 ? 'Medium' : 'Low',
      status: dec.decision.includes('Keep') ? 'Optimal / Compliant' : (dec.is_policy_compliant ? 'Ready for Policy' : 'Pending Review'),
      environment: getResourceEnv(dec.instance_id),
      generated_timestamp: dec.created_at,
      ai_rationale: dec.rationale,
      operator_notes: operatorNotes[dec.id] || null,
      evaluated_alternatives_count: alternatives.length
    };

    const jsonStr = JSON.stringify(reportPayload, null, 2);
    const blob = new Blob([jsonStr], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `DEC-00${dec.id}_Decision_Report.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    showToast(`Exported report for DEC-00${dec.id}`, 'success');
    setShowMoreActionsMenu(false);
  };

  // Helper getters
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

  // Filter & Search logic
  const filteredDecisions = decisions.filter(dec => {
    // Hide already executed decisions
    if (dec.execution_stage === 'EXECUTED') return false;

    const matchesSearch = dec.instance_id.toLowerCase().includes(searchQuery.toLowerCase()) || 
                          getResourceName(dec.instance_id).toLowerCase().includes(searchQuery.toLowerCase()) ||
                          dec.decision.toLowerCase().includes(searchQuery.toLowerCase());

    const type = getResourceType(dec.instance_id);
    const matchesService = serviceFilter === 'all' || type.toLowerCase() === serviceFilter.toLowerCase();

    const priority = dec.rank_priority === 1 ? 'high' : dec.rank_priority === 2 ? 'medium' : 'low';
    const matchesPriority = priorityFilter === 'all' || priority === priorityFilter.toLowerCase();

    const isKeep = dec.decision.includes('Keep');
    const isReady = isKeep || (dec.is_policy_compliant && (dec.confidence_score === undefined || dec.confidence_score >= 0.8));
    const status = isKeep ? 'optimal' : (isReady ? 'ready' : 'pending');
    const matchesStatus = statusFilter === 'all' || status === statusFilter.toLowerCase();

    const env = getResourceEnv(dec.instance_id).toLowerCase();
    const matchesEnv = envFilter === 'all' || env === envFilter.toLowerCase();

    return matchesSearch && matchesService && matchesPriority && matchesStatus && matchesEnv;
  }).sort((a, b) => {
    if (sortBy === 'savings') {
      return b.estimated_monthly_savings - a.estimated_monthly_savings;
    } else if (sortBy === 'score') {
      return (b.decision_score || 0) - (a.decision_score || 0);
    }
    return a.rank_order - b.rank_order;
  });

  const selectedDecision = decisions.find(d => d.id === selectedDecisionId);

  // Extract score breakdown factors from selectedDecision or explainabilityData
  const getScoringFactors = () => {
    if (!selectedDecision) return null;
    
    let rawScoring = selectedDecision.scoring_details;
    if (typeof rawScoring === 'string') {
      try {
        rawScoring = JSON.parse(rawScoring);
      } catch {
        rawScoring = null;
      }
    }
    
    if (rawScoring && rawScoring.factors) {
      const f = rawScoring.factors;
      const w = rawScoring.weights || {};
      
      const costSavingsScore = f.cost_savings !== undefined ? f.cost_savings : null;
      const perfSafetyScore = f.performance_safety !== undefined ? f.performance_safety : null;
      const feasibilityScore = f.operational_feasibility !== undefined ? f.operational_feasibility : null;
      const confScore = f.decision_confidence !== undefined ? f.decision_confidence : f.confidence_factor !== undefined ? f.confidence_factor : null;

      const wCost = w.cost_savings !== undefined ? w.cost_savings : 0.40;
      const wPerf = w.performance_safety !== undefined ? w.performance_safety : 0.30;
      const wFeas = w.operational_feasibility !== undefined ? w.operational_feasibility : 0.20;
      const wConf = w.decision_confidence !== undefined ? w.decision_confidence : 0.10;

      return {
        costSavings: { score: costSavingsScore, weight: wCost, contrib: costSavingsScore !== null ? costSavingsScore * wCost : null },
        perfSafety: { score: perfSafetyScore, weight: wPerf, contrib: perfSafetyScore !== null ? perfSafetyScore * wPerf : null },
        feasibility: { score: feasibilityScore, weight: wFeas, contrib: feasibilityScore !== null ? feasibilityScore * wFeas : null },
        confidence: { score: confScore, weight: wConf, contrib: confScore !== null ? confScore * wConf : null }
      };
    }

    if (explainabilityData && explainabilityData.explanation && explainabilityData.explanation.decision_score_breakdown) {
      const b = explainabilityData.explanation.decision_score_breakdown;
      if (b.factors) {
        const f = b.factors;
        const w = b.weights || {};
        return {
          costSavings: { score: f.cost_savings ?? null, weight: w.cost_savings ?? 0.4, contrib: f.cost_savings !== undefined ? f.cost_savings * (w.cost_savings ?? 0.4) : null },
          perfSafety: { score: f.performance_safety ?? null, weight: w.performance_safety ?? 0.3, contrib: f.performance_safety !== undefined ? f.performance_safety * (w.performance_safety ?? 0.3) : null },
          feasibility: { score: f.operational_feasibility ?? null, weight: w.operational_feasibility ?? 0.2, contrib: f.operational_feasibility !== undefined ? f.operational_feasibility * (w.operational_feasibility ?? 0.2) : null },
          confidence: { score: f.decision_confidence ?? f.confidence_factor ?? null, weight: w.decision_confidence ?? 0.1, contrib: f.decision_confidence !== undefined ? f.decision_confidence * (w.decision_confidence ?? 0.1) : null }
        };
      }
    }

    return {
      costSavings: { score: selectedDecision.estimated_monthly_savings > 0 ? 1.0 : 0.0, weight: 0.40, contrib: selectedDecision.estimated_monthly_savings > 0 ? 0.40 : 0.0 },
      perfSafety: { score: selectedDecision.risk_level?.toLowerCase() === 'low' ? 1.0 : selectedDecision.risk_level?.toLowerCase() === 'medium' ? 0.6 : 0.2, weight: 0.30, contrib: selectedDecision.risk_level?.toLowerCase() === 'low' ? 0.30 : 0.18 },
      feasibility: { score: selectedDecision.is_policy_compliant ? 1.0 : 0.4, weight: 0.20, contrib: selectedDecision.is_policy_compliant ? 0.20 : 0.08 },
      confidence: { score: selectedDecision.confidence_score ?? null, weight: 0.10, contrib: selectedDecision.confidence_score ? selectedDecision.confidence_score * 0.10 : null }
    };
  };

  const renderDecisionWorkspace = () => {
    if (!selectedDecision || !workspaceExpanded) return null;
    return (
      <div 
          ref={workspaceRef}
          style={{ 
            backgroundColor: '#ffffff', 
            border: '1.5px solid #818cf8', 
            borderRadius: '12px', 
            boxShadow: '0 4px 20px rgba(99, 102, 241, 0.12)',
            padding: '24px',
            display: 'flex',
            flexDirection: 'column',
            gap: '20px'
          }}
        >
          {/* Workspace Control Header */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1.5px solid #e2e8f0', paddingBottom: '16px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <div style={{
                width: '38px',
                height: '38px',
                borderRadius: '10px',
                backgroundColor: '#eef2ff',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#4f46e5',
                border: '1.5px solid #c7d2fe'
              }}>
                <Eye size={20} />
              </div>
              <div>
                <div style={{ fontSize: '11px', color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                  Decision Inspection Workspace
                </div>
                <div style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', display: 'flex', alignItems: 'center', gap: '8px', marginTop: '2px' }}>
                  <span style={{ fontFamily: 'var(--font-mono)', color: '#4f46e5' }}>DEC-00{selectedDecision.id}</span>
                  <span style={{ fontSize: '13px', color: '#64748b', fontWeight: 600 }}>({selectedDecision.instance_id} • {getResourceName(selectedDecision.instance_id)})</span>
                  {starredDecisions.includes(selectedDecision.id) && (
                    <span style={{ fontSize: '11px', color: '#b45309', backgroundColor: '#fef3c7', padding: '2px 8px', borderRadius: '12px', border: '1px solid #fde68a', display: 'inline-flex', alignItems: 'center', gap: '4px', fontWeight: 700 }}>
                      <Star size={11} fill="#f59e0b" /> Important
                    </span>
                  )}
                </div>
              </div>
            </div>

            <button
              onClick={handleCloseWorkspace}
              style={{
                backgroundColor: '#fef2f2',
                border: '1.5px solid #fecaca',
                borderRadius: '8px',
                color: '#dc2626',
                fontSize: '12px',
                fontWeight: 700,
                padding: '6px 14px',
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                transition: 'all 0.15s ease'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#fee2e2'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = '#fef2f2'}
            >
              <X size={14} />
              <span>Close</span>
            </button>
          </div>

          {/* TWO-COLUMN WORKSPACE GRID */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.35fr', gap: '20px', alignItems: 'start' }}>
            
            {/* LEFT COLUMN: DECISION SUMMARY */}
            <div style={{ 
              backgroundColor: '#ffffff', 
              border: '1.5px solid #c7d2fe', 
              borderRadius: '10px', 
              padding: '20px', 
              display: 'flex', 
              flexDirection: 'column', 
              gap: '16px',
              boxShadow: '0 2px 8px rgba(0,0,0,0.03)'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1.5px solid #e2e8f0', paddingBottom: '12px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <div style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#4f46e5' }} />
                  <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                    Primary Decision Summary
                  </h3>
                </div>
                <span style={{ fontSize: '12px', color: '#4f46e5', fontFamily: 'var(--font-mono)', fontWeight: 800 }}>
                  DEC-00{selectedDecision.id}
                </span>
              </div>

              {/* Main Action Banner */}
              <div style={{ backgroundColor: '#eff6ff', border: '1.5px solid #93c5fd', borderRadius: '8px', padding: '14px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <div style={{ width: '32px', height: '32px', borderRadius: '8px', backgroundColor: '#dcfce7', color: '#16a34a', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <CheckCircle size={18} />
                  </div>
                  <div>
                    <div style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>Recommended Action</div>
                    <div style={{ fontSize: '16px', fontWeight: 800, color: '#0f172a', marginTop: '2px' }}>
                      {selectedDecision.decision}
                    </div>
                  </div>
                </div>
                <span style={{ fontSize: '11px', fontWeight: 800, color: '#4f46e5', backgroundColor: '#ffffff', padding: '4px 10px', borderRadius: '20px', border: '1px solid #c7d2fe' }}>
                  Rank #{selectedDecision.rank_order} (P{selectedDecision.rank_priority})
                </span>
              </div>

              {/* Key Values Grid */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div style={{ backgroundColor: '#eef2ff', border: '1px solid #c7d2fe', borderRadius: '8px', padding: '12px 14px' }}>
                  <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Decision Score</span>
                  <div style={{ fontSize: '16px', fontWeight: 800, color: '#4f46e5', fontFamily: 'var(--font-mono)', marginTop: '2px' }}>
                    {selectedDecision.decision_score !== null && selectedDecision.decision_score !== undefined ? selectedDecision.decision_score.toFixed(3) : 'Not Available'}
                  </div>
                </div>

                <div style={{ backgroundColor: '#f0fdf4', border: '1px solid #86efac', borderRadius: '8px', padding: '12px 14px' }}>
                  <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Est. Monthly Savings</span>
                  <div style={{ fontSize: '16px', fontWeight: 800, color: '#16a34a', fontFamily: 'var(--font-mono)', marginTop: '2px' }}>
                    ${selectedDecision.estimated_monthly_savings.toFixed(2)}/mo
                  </div>
                </div>

                <div style={{ backgroundColor: selectedDecision.decision.includes('Keep') ? '#f0fdf4' : (selectedDecision.is_policy_compliant ? '#f0fdf4' : '#fffbeb'), border: selectedDecision.decision.includes('Keep') ? '1px solid #86efac' : (selectedDecision.is_policy_compliant ? '1px solid #bbf7d0' : '1px solid #fde68a'), borderRadius: '8px', padding: '12px 14px' }}>
                  <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Decision Status</span>
                  <div style={{ fontSize: '13px', fontWeight: 800, color: selectedDecision.decision.includes('Keep') ? '#15803d' : (selectedDecision.is_policy_compliant ? '#16a34a' : '#d97706'), marginTop: '2px' }}>
                    {selectedDecision.decision.includes('Keep') ? 'Optimal / Compliant' : (selectedDecision.is_policy_compliant ? 'Ready for Policy' : 'Pending Review')}
                  </div>
                </div>

                <div style={{ backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '8px', padding: '12px 14px' }}>
                  <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Environment</span>
                  <div style={{ fontSize: '13px', fontWeight: 700, color: '#0f172a', marginTop: '2px' }}>
                    {getResourceEnv(selectedDecision.instance_id)}
                  </div>
                </div>

                <div style={{ backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '8px', padding: '12px 14px' }}>
                  <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Decision Type</span>
                  <div style={{ fontSize: '13px', fontWeight: 700, color: '#0f172a', marginTop: '2px' }}>
                    {selectedDecision.is_primary ? 'Primary Recommendation' : 'Secondary'}
                  </div>
                </div>

                <div style={{ backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '8px', padding: '12px 14px' }}>
                  <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Generated Time</span>
                  <div style={{ fontSize: '12px', fontWeight: 600, color: '#64748b', marginTop: '2px' }}>
                    {formatRelativeTime(selectedDecision.created_at)}
                  </div>
                </div>
              </div>

              {/* Rationale Statement */}
              <div style={{ backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '8px', padding: '14px' }}>
                <div style={{ fontWeight: 800, color: '#0f172a', fontSize: '11px', textTransform: 'uppercase', marginBottom: '6px' }}>
                  AI Recommendation Rationale
                </div>
                <p style={{ color: '#334155', fontSize: '13px', lineHeight: 1.6, margin: 0 }}>
                  {selectedDecision.rationale || 'The evaluation strategy identified this resource as candidate for optimization based on telemetry records matching low usage thresholds.'}
                </p>
              </div>

              {/* Local Operator Notes Display */}
              {operatorNotes[selectedDecision.id] && (
                <div style={{ backgroundColor: '#faf5ff', border: '1px solid #d8b4fe', borderRadius: '8px', padding: '14px' }}>
                  <div style={{ fontWeight: 800, color: '#6d28d9', fontSize: '11px', textTransform: 'uppercase', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <Edit3 size={13} />
                    Operator Note (Local Session)
                  </div>
                  <p style={{ color: '#1e1b4b', fontSize: '12px', lineHeight: 1.5, margin: 0, fontStyle: 'italic' }}>
                    "{operatorNotes[selectedDecision.id]}"
                  </p>
                </div>
              )}

              {/* Telemetry Window Note */}
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', color: '#475569', borderTop: '1px solid #e2e8f0', paddingTop: '10px' }}>
                <span>Telemetry Window: 24h Baseline</span>
                <span style={{ color: selectedDecision.is_policy_compliant ? '#16a34a' : '#d97706', fontWeight: 700 }}>
                  {selectedDecision.is_policy_compliant ? '✓ Policy Compliant' : '⚠ Policy Review Required'}
                </span>
              </div>
            </div>

            {/* RIGHT COLUMN: DYNAMIC CONTENT PANEL */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              
              {/* Tabs Bar on Right Panel (No SHAP) */}
              <div style={{ display: 'flex', gap: '8px', borderBottom: '1.5px solid #e2e8f0', paddingBottom: '12px', overflowX: 'auto' }}>
                {(['breakdown', 'alternatives', 'why_won', 'audit'] as const).map(tabKey => {
                  const isActive = activeRightTab === tabKey;
                  let tabLabel = 'Score Breakdown';
                  let TabIcon = BarChart3;

                  if (tabKey === 'audit') {
                    tabLabel = 'Audit & Governance';
                    TabIcon = History;
                  } else if (tabKey === 'alternatives') {
                    tabLabel = 'Alternatives';
                    TabIcon = Layers;
                  } else if (tabKey === 'why_won') {
                    tabLabel = 'Why Won';
                    TabIcon = HelpCircle;
                  }

                  return (
                    <button
                      key={tabKey}
                      onClick={() => setActiveRightTab(tabKey)}
                      style={{
                        backgroundColor: isActive ? '#4f46e5' : '#ffffff',
                        color: isActive ? '#ffffff' : '#334155',
                        border: isActive ? '1.5px solid #4f46e5' : '1.5px solid #cbd5e1',
                        borderRadius: '8px',
                        padding: '8px 16px',
                        fontSize: '12px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        transition: 'all 0.15s ease',
                        boxShadow: isActive ? '0 2px 6px rgba(79, 70, 229, 0.25)' : 'none'
                      }}
                    >
                      <TabIcon size={14} style={{ color: isActive ? '#ffffff' : '#64748b' }} />
                      {tabLabel}
                    </button>
                  );
                })}
              </div>

              {/* DYNAMIC RIGHT PANEL BODY */}
              <div key={activeRightTab} className="right-panel-animate">
                
                {/* TAB 1: SCORE BREAKDOWN */}
                {activeRightTab === 'breakdown' && (
                  <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px', padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px', boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                        Weighted Factor Score Breakdown
                      </h3>
                      <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 600 }}>Multi-Factor Strategy</span>
                    </div>

                    {scoringFactors ? (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                          <div style={{ backgroundColor: '#faf5ff', border: '1px solid #d8b4fe', borderRadius: '8px', padding: '14px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a' }}>Cost Savings</span>
                              <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 6px', borderRadius: '4px', backgroundColor: '#f3e8ff', color: '#7e22ce' }}>
                                Weight: {((scoringFactors.costSavings.weight || 0.4) * 100).toFixed(0)}%
                              </span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginTop: '2px' }}>
                              <span style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a' }}>
                                {scoringFactors.costSavings.score !== null ? scoringFactors.costSavings.score.toFixed(2) : 'Not Available'}
                              </span>
                              <span style={{ fontSize: '11px', color: '#64748b' }}>
                                Contrib: {scoringFactors.costSavings.contrib !== null ? scoringFactors.costSavings.contrib.toFixed(3) : 'Not Available'}
                              </span>
                            </div>
                            <div style={{ width: '100%', height: '6px', backgroundColor: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                              <div style={{ width: scoringFactors.costSavings.score !== null ? `${Math.min(100, scoringFactors.costSavings.score * 100)}%` : '0%', height: '100%', backgroundColor: '#8b5cf6' }} />
                            </div>
                          </div>

                          <div style={{ backgroundColor: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: '8px', padding: '14px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a' }}>Performance Safety</span>
                              <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 6px', borderRadius: '4px', backgroundColor: '#e0f2fe', color: '#0369a1' }}>
                                Weight: {((scoringFactors.perfSafety.weight || 0.3) * 100).toFixed(0)}%
                              </span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginTop: '2px' }}>
                              <span style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a' }}>
                                {scoringFactors.perfSafety.score !== null ? scoringFactors.perfSafety.score.toFixed(2) : 'Not Available'}
                              </span>
                              <span style={{ fontSize: '11px', color: '#64748b' }}>
                                Contrib: {scoringFactors.perfSafety.contrib !== null ? scoringFactors.perfSafety.contrib.toFixed(3) : 'Not Available'}
                              </span>
                            </div>
                            <div style={{ width: '100%', height: '6px', backgroundColor: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                              <div style={{ width: scoringFactors.perfSafety.score !== null ? `${Math.min(100, scoringFactors.perfSafety.score * 100)}%` : '0%', height: '100%', backgroundColor: '#0284c7' }} />
                            </div>
                          </div>

                          <div style={{ backgroundColor: '#fffbeb', border: '1px solid #fde68a', borderRadius: '8px', padding: '14px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a' }}>Feasibility</span>
                              <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 6px', borderRadius: '4px', backgroundColor: '#fef3c7', color: '#b45309' }}>
                                Weight: {((scoringFactors.feasibility.weight || 0.2) * 100).toFixed(0)}%
                              </span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginTop: '2px' }}>
                              <span style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a' }}>
                                {scoringFactors.feasibility.score !== null ? scoringFactors.feasibility.score.toFixed(2) : 'Not Available'}
                              </span>
                              <span style={{ fontSize: '11px', color: '#64748b' }}>
                                Contrib: {scoringFactors.feasibility.contrib !== null ? scoringFactors.feasibility.contrib.toFixed(3) : 'Not Available'}
                              </span>
                            </div>
                            <div style={{ width: '100%', height: '6px', backgroundColor: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                              <div style={{ width: scoringFactors.feasibility.score !== null ? `${Math.min(100, scoringFactors.feasibility.score * 100)}%` : '0%', height: '100%', backgroundColor: '#f59e0b' }} />
                            </div>
                          </div>

                          <div style={{ backgroundColor: '#f0fdfa', border: '1px solid #99f6e4', borderRadius: '8px', padding: '14px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a' }}>Confidence</span>
                              <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 6px', borderRadius: '4px', backgroundColor: '#ccfbf1', color: '#0f766e' }}>
                                Weight: {((scoringFactors.confidence.weight || 0.1) * 100).toFixed(0)}%
                              </span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginTop: '2px' }}>
                              <span style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a' }}>
                                {scoringFactors.confidence.score !== null ? scoringFactors.confidence.score.toFixed(2) : 'Not Available'}
                              </span>
                              <span style={{ fontSize: '11px', color: '#64748b' }}>
                                Contrib: {scoringFactors.confidence.contrib !== null ? scoringFactors.confidence.contrib.toFixed(3) : 'Not Available'}
                              </span>
                            </div>
                            <div style={{ width: '100%', height: '6px', backgroundColor: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                              <div style={{ width: scoringFactors.confidence.score !== null ? `${Math.min(100, scoringFactors.confidence.score * 100)}%` : '0%', height: '100%', backgroundColor: '#0ea5e9' }} />
                            </div>
                          </div>
                        </div>

                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', backgroundColor: '#eff6ff', border: '1.5px solid #93c5fd', borderRadius: '8px', padding: '12px 16px' }}>
                          <span style={{ color: '#0f172a', fontWeight: 700, fontSize: '12px' }}>Final Composite Decision Score:</span>
                          <span style={{ color: '#4f46e5', fontFamily: 'var(--font-mono)', fontWeight: 800, fontSize: '16px' }}>
                            {selectedDecision.decision_score !== null && selectedDecision.decision_score !== undefined ? selectedDecision.decision_score.toFixed(3) : 'Not Available'}
                          </span>
                        </div>
                      </div>
                    ) : (
                      <div style={{ color: '#64748b', fontSize: '12px' }}>
                        Factor breakdown not available for this decision.
                      </div>
                    )}
                  </div>
                )}

                {/* TAB 2: ALTERNATIVE RECOMMENDATIONS */}
                {activeRightTab === 'alternatives' && (
                  <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px', padding: '20px', display: 'flex', flexDirection: 'column', gap: '14px', boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                        Alternative Recommendations Evaluated ({alternatives.length})
                      </h3>
                      <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 600 }}>Resource: {selectedDecision.instance_id}</span>
                    </div>

                    {loadingAlternatives ? (
                      <div style={{ color: '#64748b', fontSize: '12px', padding: '12px' }}>Loading alternative recommendations...</div>
                    ) : alternatives.length === 0 ? (
                      <div style={{ color: '#64748b', fontSize: '12px', padding: '12px' }}>No alternative recommendations found for this resource.</div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', maxHeight: '360px', overflowY: 'auto', paddingRight: '4px' }}>
                        {alternatives.map((alt, idx) => {
                          const isPrimary = alt.is_primary;
                          const isCompliant = alt.is_policy_compliant;

                          let statusBadge = (
                            <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 8px', borderRadius: '4px', backgroundColor: '#f1f5f9', color: '#64748b' }}>
                              Excluded
                            </span>
                          );
                          if (isPrimary) {
                            statusBadge = (
                              <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 8px', borderRadius: '4px', backgroundColor: '#eef2ff', color: '#4f46e5', border: '1px solid #c7d2fe' }}>
                                ★ Selected Primary
                              </span>
                            );
                          } else if (isCompliant) {
                            statusBadge = (
                              <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 8px', borderRadius: '4px', backgroundColor: '#dcfce7', color: '#15803d', border: '1px solid #86efac' }}>
                                Policy Eligible
                              </span>
                            );
                          }

                          return (
                            <div 
                              key={idx}
                              style={{
                                padding: '12px 14px',
                                backgroundColor: isPrimary ? '#eff6ff' : '#f8fafc',
                                border: isPrimary ? '1.5px solid #818cf8' : '1px solid #cbd5e1',
                                borderRadius: '8px',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'space-between',
                                gap: '12px'
                              }}
                            >
                              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                <span style={{ width: '24px', height: '24px', borderRadius: '50%', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '11px', fontWeight: 800, color: '#334155' }}>
                                  #{alt.rank_order || idx + 1}
                                </span>
                                <div>
                                  <strong style={{ fontSize: '13px', color: '#0f172a', display: 'block' }}>{alt.decision}</strong>
                                  <span style={{ fontSize: '11px', color: '#475569' }}>{alt.rationale || 'Candidate recommendation pathway evaluated.'}</span>
                                </div>
                              </div>

                              <div style={{ textAlign: 'right', display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '4px' }}>
                                {statusBadge}
                                <div style={{ fontSize: '12px', fontWeight: 700, color: alt.estimated_monthly_savings > 0 ? '#16a34a' : '#64748b', fontFamily: 'var(--font-mono)' }}>
                                  ${alt.estimated_monthly_savings > 0 ? alt.estimated_monthly_savings.toFixed(2) : '0.00'}/mo
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {/* TAB 3: WHY THIS DECISION WON */}
                {activeRightTab === 'why_won' && (
                  <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px', padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px', boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                        Why This Decision Won
                      </h3>
                      <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 600 }}>Winning Strategy Analysis</span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                      <div style={{ backgroundColor: '#eff6ff', border: '1.5px solid #93c5fd', borderRadius: '8px', padding: '14px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <div style={{ fontSize: '11px', fontWeight: 800, color: '#4f46e5', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Trophy size={14} style={{ color: '#f59e0b' }} />
                          Why Action Ranked #1
                        </div>
                        <p style={{ fontSize: '13px', color: '#334155', lineHeight: 1.6, margin: 0 }}>
                          Action <strong style={{ color: '#0f172a' }}>"{selectedDecision.decision}"</strong> achieved the highest composite decision score ({selectedDecision.decision_score !== null && selectedDecision.decision_score !== undefined ? selectedDecision.decision_score.toFixed(3) : 'Not Available'}) by satisfying all performance safety thresholds while maximizing potential monthly savings (${selectedDecision.estimated_monthly_savings.toFixed(2)}/mo).
                        </p>
                      </div>

                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                        <div style={{ backgroundColor: '#f0fdf4', border: '1px solid #86efac', borderRadius: '8px', padding: '12px' }}>
                          <div style={{ fontSize: '11px', fontWeight: 800, color: '#15803d', textTransform: 'uppercase', marginBottom: '4px' }}>Cost Benefit Explanation</div>
                          <div style={{ fontSize: '12px', color: '#166534' }}>
                            Delivers <strong style={{ color: '#15803d' }}>${selectedDecision.estimated_monthly_savings.toFixed(2)}/mo</strong> in recurring cost reduction based on resource telemetry.
                          </div>
                        </div>

                        <div style={{ backgroundColor: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: '8px', padding: '12px' }}>
                          <div style={{ fontSize: '11px', fontWeight: 800, color: '#0369a1', textTransform: 'uppercase', marginBottom: '4px' }}>Risk & Safety Explanation</div>
                          <div style={{ fontSize: '12px', color: '#0c4a6e' }}>
                            Risk level is <strong style={{ color: selectedDecision.risk_level?.toLowerCase() === 'low' ? '#16a34a' : '#d97706' }}>{selectedDecision.risk_level || 'Low'}</strong>. Performance safety factor scored {scoringFactors?.perfSafety?.score !== null ? scoringFactors?.perfSafety?.score.toFixed(2) : 'Not Available'}.
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 4: AUDIT & GOVERNANCE POLICY SNAPSHOT */}
                {activeRightTab === 'audit' && (
                  <div style={{ backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px', padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px', boxShadow: '0 2px 8px rgba(0,0,0,0.03)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                      <h3 style={{ fontSize: '13px', fontWeight: 800, color: '#0f172a', margin: 0, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                        Audit Trail & Governance Verification
                      </h3>
                      <span style={{ fontSize: '11px', color: '#16a34a', fontWeight: 700 }}>Immutable Log</span>
                    </div>

                    {/* 4 Audit Snapshot Cards */}
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                      <div style={{ backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '8px', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <div style={{ fontWeight: 800, color: '#4f46e5', fontSize: '11px', textTransform: 'uppercase' }}>1. Resource Snapshot</div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Resource ID:</span>
                          <span style={{ color: '#0f172a', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>{selectedDecision.instance_id}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Service Type:</span>
                          <span style={{ color: '#0f172a', fontWeight: 700, textTransform: 'uppercase' }}>{getResourceType(selectedDecision.instance_id)}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Environment:</span>
                          <span style={{ color: '#0f172a', fontWeight: 600 }}>{getResourceEnv(selectedDecision.instance_id)}</span>
                        </div>
                      </div>

                      <div style={{ backgroundColor: '#f0fdf4', border: '1px solid #86efac', borderRadius: '8px', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <div style={{ fontWeight: 800, color: '#10b981', fontSize: '11px', textTransform: 'uppercase' }}>2. Decision Snapshot</div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Action:</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>{selectedDecision.decision}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Priority Rank:</span>
                          <span style={{ color: '#4f46e5', fontWeight: 700 }}>#{selectedDecision.rank_order} (P{selectedDecision.rank_priority})</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Est. Savings:</span>
                          <span style={{ color: '#16a34a', fontWeight: 800 }}>${selectedDecision.estimated_monthly_savings.toFixed(2)}/mo</span>
                        </div>
                      </div>

                      <div style={{ backgroundColor: '#faf5ff', border: '1px solid #d8b4fe', borderRadius: '8px', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <div style={{ fontWeight: 800, color: '#7c3aed', fontSize: '11px', textTransform: 'uppercase' }}>3. Engine Metadata</div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Engine:</span>
                          <span style={{ color: '#0f172a', fontWeight: 600 }}>DecisionEngine v1.0.0</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Evaluation Mode:</span>
                          <span style={{ color: '#0f172a', fontWeight: 600 }}>Autonomous Advisory</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Confidence:</span>
                          <span style={{ color: '#16a34a', fontWeight: 700 }}>{(selectedDecision.confidence_score * 100).toFixed(0)}%</span>
                        </div>
                      </div>

                      <div style={{ backgroundColor: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: '8px', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <div style={{ fontWeight: 800, color: '#0284c7', fontSize: '11px', textTransform: 'uppercase' }}>4. Telemetry Baseline</div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Observation:</span>
                          <span style={{ color: '#0f172a', fontWeight: 600 }}>24 Hours Baseline</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Audit Record:</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontSize: '11px' }}>DEC-00{selectedDecision.id}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px' }}>
                          <span style={{ color: '#475569' }}>Compliance:</span>
                          <span style={{ color: selectedDecision.is_policy_compliant ? '#16a34a' : '#d97706', fontWeight: 700 }}>
                            {selectedDecision.is_policy_compliant ? 'Asserted Valid' : 'Review Required'}
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Policy Evaluation Checks Section */}
                    <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '12px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <div style={{ fontSize: '11px', fontWeight: 800, color: '#475569', textTransform: 'uppercase' }}>
                        Policy Compliance Status
                      </div>
                      <div style={{
                        padding: '12px 16px',
                        borderRadius: '8px',
                        backgroundColor: selectedDecision.is_policy_compliant ? '#f0fdf4' : '#fffbeb',
                        border: selectedDecision.is_policy_compliant ? '1.5px solid #86efac' : '1.5px solid #fde68a',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between'
                      }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                          <CheckCircle size={18} style={{ color: selectedDecision.is_policy_compliant ? '#16a34a' : '#d97706' }} />
                          <div>
                            <div style={{ fontSize: '13px', fontWeight: 800, color: selectedDecision.is_policy_compliant ? '#14532d' : '#78350f' }}>
                              {selectedDecision.is_policy_compliant ? 'Eligible for Automated / Guided Execution' : 'Requires Operator Policy Approval'}
                            </div>
                            <div style={{ fontSize: '12px', color: selectedDecision.is_policy_compliant ? '#166534' : '#92400e', marginTop: '2px' }}>
                              {selectedDecision.is_policy_compliant ? 'All organizational governance guardrails passed successfully.' : 'Pending confirmation against environment safety rules.'}
                            </div>
                          </div>
                        </div>
                        <span style={{
                          padding: '4px 10px',
                          borderRadius: '6px',
                          fontSize: '11px',
                          fontWeight: 800,
                          backgroundColor: selectedDecision.is_policy_compliant ? '#dcfce7' : '#fef3c7',
                          color: selectedDecision.is_policy_compliant ? '#15803d' : '#b45309',
                          border: selectedDecision.is_policy_compliant ? '1px solid #86efac' : '1px solid #fcd34d'
                        }}>
                          {selectedDecision.is_policy_compliant ? '✓ APPROVED' : '⚠ PENDING'}
                        </span>
                      </div>
                    </div>
                  </div>
                )}

              </div>

            </div>

          </div>

          {/* ACTION BUTTONS FOOTER WITH MORE ACTIONS MENU */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1.5px solid #e2e8f0', paddingTop: '16px', marginTop: '8px' }}>
            <button
              onClick={handleSendToPolicyEngine}
              disabled={validating}
              style={{
                padding: '10px 22px',
                backgroundColor: validating ? '#cbd5e1' : '#4f46e5',
                color: '#ffffff',
                border: 'none',
                borderRadius: '8px',
                fontWeight: 700,
                fontSize: '13px',
                cursor: validating ? 'not-allowed' : 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                transition: 'all 0.15s ease',
                boxShadow: '0 3px 8px rgba(79, 70, 229, 0.25)'
              }}
            >
              {validating ? <RefreshCw size={14} className="animate-spin" /> : <Send size={13} />}
              <span>{validating ? 'Validating Policies...' : 'Send to Policy Engine'}</span>
            </button>

            <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
              {/* MORE ACTIONS DROPDOWN */}
              <div style={{ position: 'relative' }} ref={moreActionsRef}>
                <button
                  onClick={() => setShowMoreActionsMenu(prev => !prev)}
                  style={{
                    padding: '10px 16px',
                    backgroundColor: showMoreActionsMenu ? '#eef2ff' : '#ffffff',
                    border: '1.5px solid #cbd5e1',
                    borderRadius: '8px',
                    color: '#0f172a',
                    fontSize: '12px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px',
                    transition: 'all 0.15s ease'
                  }}
                >
                  <MoreVertical size={14} />
                  <span>More Actions</span>
                  <ChevronDown size={12} style={{ transform: showMoreActionsMenu ? 'rotate(180deg)' : 'rotate(0deg)', transition: 'transform 0.15s ease' }} />
                </button>

                {showMoreActionsMenu && (
                  <div style={{
                    position: 'absolute',
                    right: 0,
                    bottom: '125%',
                    backgroundColor: '#ffffff',
                    border: '1.5px solid #cbd5e1',
                    borderRadius: '8px',
                    boxShadow: '0 10px 25px rgba(0, 0, 0, 0.12)',
                    padding: '8px 0',
                    zIndex: 100,
                    minWidth: '220px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '2px'
                  }} className="animate-fade-in">
                    
                    <div style={{ padding: '4px 12px', fontSize: '10px', fontWeight: 800, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                      Decision Actions
                    </div>

                    <button
                      onClick={() => {
                        setActiveModal('compare');
                        setShowMoreActionsMenu(false);
                      }}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        padding: '8px 14px',
                        background: 'none',
                        border: 'none',
                        color: '#0f172a',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px'
                      }}
                      onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f1f5f9'}
                      onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
                    >
                      <BarChart3 size={14} style={{ color: '#4f46e5' }} />
                      <span>Compare Alternatives</span>
                    </button>

                    <button
                      onClick={() => {
                        loadDecisionsData();
                        setShowMoreActionsMenu(false);
                      }}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        padding: '8px 14px',
                        background: 'none',
                        border: 'none',
                        color: '#0f172a',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px'
                      }}
                      onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f1f5f9'}
                      onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
                    >
                      <RefreshCw size={14} style={{ color: '#0284c7' }} />
                      <span>Re-evaluate Decision</span>
                    </button>

                    <div style={{ height: '1px', backgroundColor: '#e2e8f0', margin: '4px 0' }} />

                    <div style={{ padding: '4px 12px', fontSize: '10px', fontWeight: 800, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                      Export & Notes
                    </div>

                    <button
                      onClick={() => handleExportDecisionReport(selectedDecision)}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        padding: '8px 14px',
                        background: 'none',
                        border: 'none',
                        color: '#0f172a',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px'
                      }}
                      onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f1f5f9'}
                      onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
                    >
                      <Download size={14} style={{ color: '#16a34a' }} />
                      <span>Export Decision Report</span>
                    </button>

                    <button
                      onClick={() => {
                        setNoteInput(operatorNotes[selectedDecision.id] || '');
                        setActiveModal('notes');
                        setShowMoreActionsMenu(false);
                      }}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        padding: '8px 14px',
                        background: 'none',
                        border: 'none',
                        color: '#0f172a',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px'
                      }}
                      onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f1f5f9'}
                      onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
                    >
                      <Edit3 size={14} style={{ color: '#9333ea' }} />
                      <span>{operatorNotes[selectedDecision.id] ? 'Edit Operator Note' : 'Add Operator Notes'}</span>
                    </button>

                    <button
                      onClick={() => toggleStarDecision(selectedDecision.id)}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        padding: '8px 14px',
                        background: 'none',
                        border: 'none',
                        color: '#0f172a',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px'
                      }}
                      onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f1f5f9'}
                      onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
                    >
                      <Star size={14} fill={starredDecisions.includes(selectedDecision.id) ? "#f59e0b" : "none"} style={{ color: '#f59e0b' }} />
                      <span>{starredDecisions.includes(selectedDecision.id) ? 'Unmark Important' : 'Mark as Important'}</span>
                    </button>

                  </div>
                )}
              </div>
            </div>
          </div>

        </div>
    );
  };

  const scoringFactors = getScoringFactors();

  return (
    <div className="dashboard-content animate-fade-in">
      
      {/* Action Modals */}
      {activeModal === 'compare' && selectedDecision && (
        <div className="modal-backdrop" onClick={() => setActiveModal(null)}>
          <div className="modal-content-card" onClick={e => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1.5px solid #e2e8f0', paddingBottom: '14px', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <BarChart3 size={18} style={{ color: '#4f46e5' }} />
                <h3 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', margin: 0 }}>
                  Compare Recommendations — DEC-00{selectedDecision.id}
                </h3>
              </div>
              <button onClick={() => setActiveModal(null)} style={{ background: 'none', border: 'none', color: '#64748b', cursor: 'pointer' }}>
                <X size={18} />
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <p style={{ fontSize: '12px', color: '#475569', margin: 0 }}>
                Comparison between the primary winning recommendation and candidate alternative pathways evaluated for resource <strong style={{ color: '#0f172a', fontFamily: 'var(--font-mono)' }}>{selectedDecision.instance_id}</strong>.
              </p>

              <div style={{ overflowX: 'auto', marginTop: '8px' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px', textAlign: 'left' }}>
                  <thead>
                    <tr style={{ borderBottom: '2px solid #cbd5e1', color: '#475569', backgroundColor: '#f8fafc' }}>
                      <th style={{ padding: '8px 10px' }}>Rank</th>
                      <th style={{ padding: '8px 12px' }}>Action Name</th>
                      <th style={{ padding: '8px 12px' }}>Score</th>
                      <th style={{ padding: '8px 12px' }}>Est. Savings</th>
                      <th style={{ padding: '8px 10px' }}>Policy Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alternatives.map((alt, idx) => (
                      <tr key={idx} style={{ borderBottom: '1px solid #e2e8f0', backgroundColor: alt.is_primary ? '#eef2ff' : '#ffffff' }}>
                        <td style={{ padding: '8px 10px', fontWeight: 800, color: '#0f172a' }}>#{alt.rank_order || idx + 1}</td>
                        <td style={{ padding: '8px 12px', color: '#0f172a', fontWeight: 700 }}>
                          {alt.decision} {alt.is_primary && <span style={{ fontSize: '10px', color: '#4f46e5', backgroundColor: '#e0e7ff', padding: '1px 6px', borderRadius: '4px', marginLeft: '6px', fontWeight: 700 }}>Primary</span>}
                        </td>
                        <td style={{ padding: '8px 12px', fontFamily: 'var(--font-mono)', color: '#4f46e5', fontWeight: 700 }}>
                          {alt.decision_score !== null && alt.decision_score !== undefined ? alt.decision_score.toFixed(3) : 'Not Available'}
                        </td>
                        <td style={{ padding: '8px 12px', fontWeight: 700, color: alt.estimated_monthly_savings > 0 ? '#16a34a' : '#64748b' }}>
                          ${alt.estimated_monthly_savings > 0 ? alt.estimated_monthly_savings.toFixed(2) : '0.00'}/mo
                        </td>
                        <td style={{ padding: '8px 10px' }}>
                          <span style={{ fontSize: '10px', color: alt.is_policy_compliant ? '#16a34a' : '#d97706', fontWeight: 700, backgroundColor: alt.is_policy_compliant ? '#dcfce7' : '#fef3c7', padding: '2px 8px', borderRadius: '12px' }}>
                            {alt.is_policy_compliant ? 'Eligible' : 'Excluded'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '20px' }}>
              <button onClick={() => setActiveModal(null)} style={{ padding: '8px 16px', backgroundColor: '#f1f5f9', border: '1px solid #cbd5e1', borderRadius: '6px', color: '#334155', fontSize: '12px', fontWeight: 700, cursor: 'pointer' }}>
                Close Comparison
              </button>
            </div>
          </div>
        </div>
      )}

      {error && (
        <div style={{ 
          backgroundColor: '#fef2f2', 
          border: '1.5px solid #fecaca', 
          borderRadius: '8px', 
          padding: '12px 16px',
          color: '#b91c1c',
          fontSize: '13px',
          display: 'flex',
          alignItems: 'center',
          gap: '10px'
        }}>
          <AlertTriangle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* 2. SUMMARY CARDS */}
      <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #818cf8', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(99, 102, 241, 0.08)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Optimization Decisions
            </span>
            <div style={{ backgroundColor: 'rgba(139, 92, 246, 0.12)', color: '#8b5cf6', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Layers size={17} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#0f172a' }}>
            {loading ? '...' : systemStats.totalActions}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '11.5px', color: '#64748b' }}>
            Total evaluated decisions
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: '#8b5cf6' }} />
        </div>

        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #f59e0b', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(245, 158, 11, 0.08)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Pending Review
            </span>
            <div style={{ backgroundColor: 'rgba(245, 158, 11, 0.12)', color: '#d97706', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <AlertTriangle size={17} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#d97706' }}>
            {loading ? '...' : systemStats.pendingReview}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '11.5px', color: '#64748b' }}>
            Awaiting operator review
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: '#f59e0b' }} />
        </div>

        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #10b981', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(16, 185, 129, 0.08)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Potential Savings
            </span>
            <div style={{ backgroundColor: 'rgba(16, 185, 129, 0.12)', color: '#16a34a', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Coins size={17} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#16a34a' }}>
            {loading ? '...' : `$${systemStats.potentialSavings.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}/mo`}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '11.5px', color: '#64748b' }}>
            Total monthly potential
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: '#10b981' }} />
        </div>

        <div className="stat-card" style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: '10px', position: 'relative', overflow: 'hidden', border: '1.5px solid #ef4444', borderRadius: '10px', backgroundColor: '#ffffff', boxShadow: '0 2px 8px rgba(239, 68, 68, 0.08)' }}>
          <div className="stat-card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="stat-card-title" style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
              Manual Review
            </span>
            <div style={{ backgroundColor: 'rgba(239, 68, 68, 0.12)', color: '#dc2626', width: '32px', height: '32px', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <ShieldAlert size={17} />
            </div>
          </div>
          <div className="stat-card-value" style={{ fontSize: '26px', fontWeight: 800, color: '#dc2626' }}>
            {loading ? '...' : systemStats.manualReview}
          </div>
          <div className="stat-card-trend" style={{ fontSize: '11.5px', color: '#64748b' }}>
            Awaiting manual operator action
          </div>
          <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: '3px', backgroundColor: '#ef4444' }} />
        </div>
      </div>

      {/* 3. FILTER BAR */}
      <div className="panel-card" style={{ padding: '16px 20px', display: 'grid', gridTemplateColumns: '1.4fr repeat(5, 1fr)', gap: '12px', alignItems: 'center', backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Search</label>
          <div style={{ position: 'relative', width: '100%' }}>
            <Search size={15} style={{ position: 'absolute', left: '12px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
            <input
              type="text"
              placeholder="Search resource ID or action..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                width: '100%',
                padding: '9px 12px 9px 36px',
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

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Service</label>
          <div style={{ position: 'relative' }}>
            <select
              value={serviceFilter}
              onChange={(e) => setServiceFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '9px 12px',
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
            <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Priority</label>
          <div style={{ position: 'relative' }}>
            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '9px 12px',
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
              <option value="all">All Priority</option>
              <option value="high">High (Priority 1)</option>
              <option value="medium">Medium (Priority 2)</option>
              <option value="low">Low (Priority 3)</option>
            </select>
            <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Status</label>
          <div style={{ position: 'relative' }}>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '9px 12px',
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
              <option value="all">All Statuses</option>
              <option value="ready">Ready for Policy</option>
              <option value="optimal">Optimal / Compliant</option>
              <option value="pending">Pending Review</option>
            </select>
            <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Environment</label>
          <div style={{ position: 'relative' }}>
            <select
              value={envFilter}
              onChange={(e) => setEnvFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '9px 12px',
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
            <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Sort By</label>
          <div style={{ position: 'relative' }}>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              style={{
                width: '100%',
                padding: '9px 12px',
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
              <option value="rank">Rank / Priority</option>
              <option value="savings">Monthly Savings</option>
              <option value="score">Decision Score</option>
            </select>
            <ChevronDown size={12} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>
      </div>

      {/* 4. OPTIMIZATION DECISION QUEUE TABLE */}
      <div className="panel-card" style={{ padding: '24px', backgroundColor: '#ffffff', border: '1.5px solid #cbd5e1', borderRadius: '10px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h2 style={{ fontSize: '17px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Layers size={20} style={{ color: '#4f46e5' }} />
              Optimization Decision Queue ({filteredDecisions.length})
            </h2>
            <span style={{ fontSize: '12.5px', color: '#64748b', marginTop: '3px', display: 'inline-block' }}>
              Live evaluated candidate actions sorted by priority score
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span style={{ 
              fontSize: '11.5px', 
              fontWeight: 800, 
              color: '#b45309', 
              backgroundColor: '#fef3c7', 
              padding: '5px 12px', 
              borderRadius: '20px',
              border: '1px solid #fde68a',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px'
            }}>
              <span style={{ width: '7px', height: '7px', borderRadius: '50%', backgroundColor: '#f59e0b' }} />
              Advisory Mode
            </span>
            <button 
              onClick={loadDecisionsData}
              disabled={loading}
              style={{ 
                backgroundColor: '#4f46e5',
                color: '#ffffff',
                border: 'none',
                cursor: loading ? 'not-allowed' : 'pointer',
                padding: '8px 18px',
                fontSize: '12.5px',
                fontWeight: 700,
                borderRadius: '8px',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                transition: 'var(--transition-fast)',
                boxShadow: '0 2px 6px rgba(79, 70, 229, 0.25)'
              }}
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              {loading ? 'Refreshing...' : 'Refresh Decisions'}
            </button>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13.5px' }}>
            <thead>
              <tr style={{ borderBottom: '2px solid #cbd5e1', color: '#475569', backgroundColor: '#f8fafc' }}>
                <th style={{ padding: '12px 14px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Rank</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Resource ID</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Service</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Recommended Action</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Priority</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Est. Monthly Savings</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Decision Score</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Status</th>
                <th style={{ padding: '12px 16px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Evaluated At</th>
                <th style={{ padding: '12px 14px', fontWeight: 800, fontSize: '12.5px', textTransform: 'uppercase', letterSpacing: '0.4px', textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && decisions.length === 0 ? (
                <tr>
                  <td colSpan={10} style={{ padding: '40px', textAlign: 'center' }}>
                    <RefreshCw size={24} className="animate-spin" style={{ color: 'var(--primary)' }} />
                  </td>
                </tr>
              ) : filteredDecisions.length === 0 ? (
                <tr>
                  <td colSpan={10} style={{ padding: '40px', textAlign: 'center', color: '#64748b', fontSize: '13.5px' }}>
                    No optimization decisions match your selected filter criteria.
                  </td>
                </tr>
              ) : (
                filteredDecisions.map((dec, index) => {
                  const type = getResourceType(dec.instance_id);
                  const isSelected = selectedDecisionId === dec.id;
                  const isStarred = starredDecisions.includes(dec.id);
                  const hasNote = Boolean(operatorNotes[dec.id]);
                  const rank = index + 1;

                  let serviceColor = '#4f46e5';
                  let serviceBadgeBg = '#eef2ff';
                  if (type === 's3') {
                    serviceColor = '#0284c7';
                    serviceBadgeBg = '#e0f2fe';
                  } else if (type === 'lambda') {
                    serviceColor = '#16a34a';
                    serviceBadgeBg = '#dcfce7';
                  }

                  const isKeep = dec.decision.includes('Keep');
                  const isReady = isKeep || (dec.is_policy_compliant && ((dec as any).operator_status?.toLowerCase() !== 'pending'));
                  const statusLabel = isKeep ? 'Optimal / Compliant' : (isReady ? 'Ready for Policy' : 'Pending Review');
                  const statusBg = isKeep ? '#f0fdf4' : (isReady ? '#dcfce7' : '#fef3c7');
                  const statusColor = isKeep ? '#15803d' : (isReady ? '#15803d' : '#b45309');

                  const priorityLabel = dec.rank_priority === 1 ? 'High' : dec.rank_priority === 2 ? 'Medium' : 'Low';
                  const priorityColor = dec.rank_priority === 1 ? '#dc2626' : dec.rank_priority === 2 ? '#d97706' : '#64748b';
                  const priorityBg = dec.rank_priority === 1 ? '#fee2e2' : dec.rank_priority === 2 ? '#fef3c7' : '#f1f5f9';

                  let rankRender = <span style={{ fontSize: '13.5px', fontWeight: 800 }}>#{rank}</span>;
                  if (rank === 1) {
                    rankRender = (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', color: '#f59e0b', fontWeight: 800, fontSize: '14px' }}>
                        <Trophy size={15} fill="#f59e0b" />
                        <span>#1</span>
                      </div>
                    );
                  } else if (rank === 2) {
                    rankRender = (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', color: '#64748b', fontWeight: 800, fontSize: '14px' }}>
                        <Award size={15} fill="#94a3b8" />
                        <span>#2</span>
                      </div>
                    );
                  } else if (rank === 3) {
                    rankRender = (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', color: '#b45309', fontWeight: 800, fontSize: '14px' }}>
                        <Award size={15} fill="#b45309" />
                        <span>#3</span>
                      </div>
                    );
                  }

                  return (
                    <React.Fragment key={dec.id}>
                      <tr 
                      key={dec.id}
                      onClick={() => handleInspectClick(dec.id)}
                      style={{ 
                        borderBottom: '1px solid #e2e8f0',
                        cursor: 'pointer',
                        backgroundColor: isSelected ? '#eef2ff' : isStarred ? '#fffbeb' : '#ffffff',
                        borderLeft: isSelected ? '4px solid #4f46e5' : isStarred ? '4px solid #f59e0b' : '4px solid transparent',
                        transition: 'all 0.15s ease'
                      }}
                      onMouseEnter={(e) => !isSelected && (e.currentTarget.style.backgroundColor = '#f8fafc')}
                      onMouseLeave={(e) => !isSelected && (e.currentTarget.style.backgroundColor = isStarred ? '#fffbeb' : '#ffffff')}
                    >
                      <td style={{ padding: '14px 14px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          {isStarred && <Star size={14} fill="#f59e0b" color="#f59e0b" />}
                          {rankRender}
                        </div>
                      </td>
                      <td style={{ padding: '14px 16px' }}>
                        <div style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#0f172a', fontSize: '14px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                          {dec.instance_id}
                          {hasNote && (
                            <span style={{ fontSize: '10.5px', fontWeight: 700, color: '#7c3aed', backgroundColor: '#f3e8ff', padding: '1px 6px', borderRadius: '4px' }}>
                              Note
                            </span>
                          )}
                        </div>
                        <div style={{ fontSize: '12px', color: '#64748b', marginTop: '2px' }}>
                          {getResourceName(dec.instance_id)}
                        </div>
                      </td>
                      <td style={{ padding: '14px 16px' }}>
                        <span style={{ 
                          fontSize: '11.5px', 
                          fontWeight: 800, 
                          color: serviceColor, 
                          backgroundColor: serviceBadgeBg, 
                          padding: '4px 10px', 
                          borderRadius: '4px',
                          textTransform: 'uppercase'
                        }}>
                          {type}
                        </span>
                      </td>
                      <td style={{ padding: '14px 16px', color: '#0f172a', fontWeight: 700, fontSize: '13.5px' }}>
                        {dec.decision}
                      </td>
                      <td style={{ padding: '14px 16px' }}>
                        <span style={{ 
                          fontSize: '12px', 
                          fontWeight: 800, 
                          color: priorityColor, 
                          backgroundColor: priorityBg, 
                          padding: '4px 10px', 
                          borderRadius: '4px',
                          textTransform: 'uppercase'
                        }}>
                          {priorityLabel}
                        </span>
                      </td>
                      <td style={{ padding: '14px 16px', fontWeight: 800, fontSize: '14px', color: dec.estimated_monthly_savings > 0 ? '#16a34a' : '#64748b' }}>
                        {dec.estimated_monthly_savings > 0 ? `$${dec.estimated_monthly_savings.toFixed(2)}/mo` : '$0.00'}
                      </td>
                      <td style={{ padding: '14px 16px', fontFamily: 'var(--font-mono)', fontWeight: 800, fontSize: '14px', color: '#4f46e5' }}>
                        {dec.decision_score !== null && dec.decision_score !== undefined ? dec.decision_score.toFixed(3) : 'Not Available'}
                      </td>
                      <td style={{ padding: '14px 16px' }}>
                        <span style={{ 
                          fontSize: '12px', 
                          fontWeight: 700, 
                          color: statusColor, 
                          backgroundColor: statusBg, 
                          padding: '4px 12px', 
                          borderRadius: '20px',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '6px'
                        }}>
                          <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: statusColor }} />
                          {statusLabel}
                        </span>
                      </td>
                      <td style={{ padding: '14px 16px', color: '#64748b', whiteSpace: 'nowrap', fontSize: '12.5px' }}>
                        {formatRelativeTime(dec.created_at)}
                      </td>
                      <td style={{ padding: '14px 14px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleInspectClick(dec.id);
                          }}
                          style={{
                            backgroundColor: isSelected ? '#4f46e5' : '#f1f5f9',
                            color: isSelected ? '#ffffff' : '#4f46e5',
                            border: '1.5px solid #cbd5e1',
                            borderRadius: '6px',
                            padding: '7px 16px',
                            fontSize: '12.5px',
                            fontWeight: 700,
                            cursor: 'pointer',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            transition: 'all 0.15s ease',
                            boxShadow: isSelected ? '0 2px 4px rgba(79, 70, 229, 0.2)' : 'none'
                          }}
                        >
                          <Eye size={14} />
                          {isSelected && workspaceExpanded ? 'Inspecting' : 'Inspect'}
                        </button>
                      </td>
                    </tr>
                      {isSelected && workspaceExpanded && (
                        <tr>
                          <td colSpan={10} style={{ padding: '20px', backgroundColor: '#f8fafc', borderBottom: '2px solid #6366f1' }}>
                            {renderDecisionWorkspace()}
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

      {/* 3. OPERATOR NOTES MODAL */}
      {activeModal === 'notes' && selectedDecision && (
        <div className="modal-backdrop" onClick={() => setActiveModal(null)}>
          <div className="modal-content-card" onClick={e => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '14px', marginBottom: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <Edit3 size={18} style={{ color: '#7c3aed' }} />
                <h3 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', margin: 0 }}>
                  Operator Notes — DEC-00{selectedDecision.id}
                </h3>
              </div>
              <button onClick={() => setActiveModal(null)} style={{ background: 'none', border: 'none', color: '#64748b', cursor: 'pointer' }}>
                <X size={18} />
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ fontSize: '11px', color: '#b45309', backgroundColor: '#fef3c7', padding: '8px 12px', borderRadius: '6px', border: '1px solid #fde68a', fontWeight: 600 }}>
                Note: Saved in local browser session state. Backend note persistence unavailable.
              </div>

              <textarea
                rows={4}
                placeholder="Enter operator notes, rationale comments, or review instructions..."
                value={noteInput}
                onChange={e => setNoteInput(e.target.value)}
                style={{
                  width: '100%',
                  backgroundColor: '#ffffff',
                  border: '1px solid #cbd5e1',
                  borderRadius: '6px',
                  color: '#0f172a',
                  fontSize: '13px',
                  padding: '10px 12px',
                  outline: 'none',
                  resize: 'vertical',
                  boxSizing: 'border-box'
                }}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
              <button onClick={() => setActiveModal(null)} style={{ padding: '8px 14px', backgroundColor: 'transparent', border: 'none', color: '#64748b', fontSize: '12px', fontWeight: 600, cursor: 'pointer' }}>
                Cancel
              </button>
              <button 
                onClick={() => {
                  setOperatorNotes(prev => ({ ...prev, [selectedDecision.id]: noteInput }));
                  showToast('Operator note saved for current session!', 'success');
                  setActiveModal(null);
                }} 
                style={{ padding: '8px 16px', backgroundColor: '#4f46e5', border: 'none', borderRadius: '6px', color: '#ffffff', fontSize: '12px', fontWeight: 700, cursor: 'pointer', boxShadow: '0 2px 4px rgba(79, 70, 229, 0.2)' }}
              >
                Save Note (Local Session)
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
};
