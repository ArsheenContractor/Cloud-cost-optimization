import React, { useState, useEffect } from 'react';
import { 
  Search,
  RefreshCw, 
  FileText, 
  Coins, 
  ShieldCheck, 
  Box, 
  HelpCircle,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  TrendingUp,
  Activity,
  Layers,
  Database
} from 'lucide-react';
import { API_BASE_URL } from '../config';


interface DecisionListItem {
  id: number;
  instance_id: string;
  decision: string;
  estimated_monthly_savings: number;
  is_active: boolean;
  risk_level: string;
}

export const Explainability: React.FC<{ showToast: (message: string, type?: 'success' | 'error' | 'warning') => void }> = ({ showToast }) => {
  const [decisions, setDecisions] = useState<DecisionListItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [selectedResourceFilter, setSelectedResourceFilter] = useState<string>('all');
  
  const [loadingList, setLoadingList] = useState(false);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Detail endpoint states
  const [summary, setSummary] = useState<any>(null);
  const [explanation, setExplanation] = useState<any>(null);
  const [shap, setShap] = useState<any>(null);
  const [alternatives, setAlternatives] = useState<any>(null);
  const [audit, setAudit] = useState<any>(null);

  useEffect(() => {
    loadDecisions();
  }, []);

  useEffect(() => {
    if (selectedId !== null) {
      loadDetails(selectedId);
    }
  }, [selectedId]);

  const loadDecisions = async () => {
    setLoadingList(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/decision?include_alternatives=false`);
      if (!res.ok) throw new Error('Failed to fetch decisions list');
      const data = await res.json();
      setDecisions(data);
      if (data.length > 0 && selectedId === null) {
        setSelectedId(data[0].id);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load recommendations.');
      showToast('Error loading recommendations list', 'error');
    } finally {
      setLoadingList(false);
    }
  };

  const loadDetails = async (id: number) => {
    setLoadingDetails(true);
    try {
      const response = await fetch(`${API_BASE_URL}/explainability/recommendations/${id}`);
      if (!response.ok) {
        throw new Error('Failed to load complete explanation snapshot details.');
      }
      const data = await response.json();
      setSummary(data.summary);
      setExplanation(data.explanation);
      setShap(data.shap);
      setAlternatives(data.alternatives);
      setAudit(data.audit);
    } catch (err: any) {
      showToast(err.message || 'Error loading details', 'error');
    } finally {
      setLoadingDetails(false);
    }
  };

  const uniqueResources = Array.from(new Set(decisions.map(d => d.instance_id)));

  // Calculate gauge score percentage (normalize 0.0 - 1.0 or 0 - 100)
  const getMatrixScoreNumber = () => {
    if (!explanation || explanation.decision_score === null) return null;
    const raw = explanation.decision_score;
    return raw <= 1.0 ? +(raw * 100).toFixed(1) : +raw.toFixed(1);
  };

  const matrixScore = getMatrixScoreNumber();

  return (
    <div className="dashboard-content animate-fade-in">
      
      {/* Top Header Title & Search/Filter Controls */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center' }}>
          <button 
            onClick={() => selectedId && loadDetails(selectedId)} 
            disabled={loadingList || loadingDetails}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              padding: '8px 16px',
              backgroundColor: 'transparent',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-sm)',
              color: 'var(--text-main)',
              cursor: 'pointer',
              fontSize: '12px',
              fontWeight: 800,
              transition: 'var(--transition-fast)'
            }}
            className="btn-refresh"
          >
            <RefreshCw size={12} className={loadingList || loadingDetails ? 'animate-spin' : ''} />
            <span>Refresh Data</span>
          </button>
        </div>

        {/* Filter Bar: Recommendation Search & Resource Selector Dropdown */}
        <div style={{ 
          backgroundColor: 'var(--bg-card)', 
          borderRadius: 'var(--radius-lg)', 
          border: '1px solid var(--border-subtle)',
          padding: '16px 20px',
          display: 'flex',
          gap: '20px',
          alignItems: 'center'
        }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flexGrow: 1 }}>
            <label style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              RECOMMENDATION
            </label>
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <Search size={16} style={{ position: 'absolute', left: '12px', color: 'var(--text-muted)' }} />
              <input
                type="text"
                placeholder="REC-12345"
                value={searchTerm}
                onChange={(e) => {
                  setSearchTerm(e.target.value);
                  const filtered = decisions.filter(d => 
                    `REC-${d.id}`.toLowerCase().includes(e.target.value.toLowerCase()) ||
                    d.instance_id.toLowerCase().includes(e.target.value.toLowerCase()) ||
                    d.decision.toLowerCase().includes(e.target.value.toLowerCase())
                  );
                  if (filtered.length > 0) setSelectedId(filtered[0].id);
                }}
                style={{
                  width: '100%',
                  backgroundColor: 'rgba(0,0,0,0.2)',
                  border: '1px solid var(--border-subtle)',
                  borderRadius: 'var(--radius-sm)',
                  padding: '8px 12px 8px 36px',
                  color: 'var(--text-main)',
                  fontSize: '13px',
                  outline: 'none'
                }}
              />
            </div>
          </div>

          <span style={{ color: 'var(--text-dark)', fontSize: '13px', marginTop: '16px' }}>or</span>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flexGrow: 1 }}>
            <label style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              RESOURCE
            </label>
            <select
              value={selectedResourceFilter}
              onChange={(e) => {
                setSelectedResourceFilter(e.target.value);
                if (e.target.value !== 'all') {
                  const found = decisions.find(d => d.instance_id === e.target.value);
                  if (found) setSelectedId(found.id);
                }
              }}
              style={{
                width: '100%',
                backgroundColor: 'rgba(0,0,0,0.2)',
                border: '1px solid var(--border-subtle)',
                borderRadius: 'var(--radius-sm)',
                padding: '8px 12px',
                color: 'var(--text-main)',
                fontSize: '13px',
                outline: 'none',
                cursor: 'pointer'
              }}
            >
              <option value="all">All Resources</option>
              {uniqueResources.map(resId => (
                <option key={resId} value={resId}>{resId}</option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {error && (
        <div style={{ padding: '16px', backgroundColor: 'var(--danger-glow)', border: '1px solid rgba(239, 68, 68, 0.2)', borderRadius: 'var(--radius-md)', color: 'var(--danger)', display: 'flex', alignItems: 'center', gap: '12px' }}>
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      {loadingDetails ? (
        <div style={{ backgroundColor: 'var(--bg-card)', borderRadius: 'var(--radius-lg)', border: '1px solid var(--border-subtle)', padding: '100px', textAlign: 'center', color: 'var(--text-muted)' }}>
          <RefreshCw size={36} className="animate-spin" style={{ margin: '0 auto 16px auto', color: 'var(--primary)' }} />
          <h3 style={{ color: 'var(--text-main)', fontSize: '16px', fontWeight: 700, marginBottom: '8px' }}>Retrieving Explanation Snapshot</h3>
          <p style={{ fontSize: '13px' }}>Loading factor contributions, SHAP values, alternative rankings, policy checks, and audit snapshot...</p>
        </div>
      ) : !summary || !explanation || !shap || !alternatives || !audit ? (
        <div style={{ backgroundColor: 'var(--bg-card)', borderRadius: 'var(--radius-lg)', border: '1px solid var(--border-subtle)', padding: '80px', textAlign: 'center', color: 'var(--text-muted)' }}>
          <HelpCircle size={40} style={{ margin: '0 auto 16px auto', color: 'var(--text-dark)' }} />
          <h3 style={{ color: 'var(--text-main)', fontSize: '16px', fontWeight: 700, marginBottom: '8px' }}>Select a Recommendation</h3>
          <p style={{ fontSize: '13px' }}>Use the search box or resource selector above to inspect recommendation explainability.</p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          
          {/* Section 1: Selected Resource Summary Cards (4 Cards Grid) */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
            
            {/* Card 1: Resource */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', gap: '14px', alignItems: 'center' }}>
              <div style={{ width: '36px', height: '36px', borderRadius: '8px', backgroundColor: 'rgba(168, 85, 247, 0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#a855f7', flexShrink: 0 }}>
                <FileText size={18} />
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                <span style={{ fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Resource</span>
                <h4 style={{ fontSize: '15px', fontWeight: 800, color: '#f8fafc', margin: 0, fontFamily: 'var(--font-mono)' }}>{summary.resource_id}</h4>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginTop: '2px' }}>
                  <span style={{ padding: '1px 5px', borderRadius: '4px', backgroundColor: 'rgba(59, 130, 246, 0.12)', color: 'var(--primary)', fontSize: '9px', fontWeight: 800 }}>
                    {summary.resource_type?.toLowerCase() === 's3' ? 'S3 Bucket' : (summary.resource_type?.toLowerCase() === 'lambda' ? 'Lambda Function' : 'EC2 Instance')}
                  </span>
                  <span style={{ fontSize: '10px', color: 'var(--text-dark)' }}>
                    • {audit.resource?.state || 'Running'}
                  </span>
                </div>
              </div>
            </div>

            {/* Card 2: Expected Savings */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', gap: '14px', alignItems: 'center' }}>
              <div style={{ width: '36px', height: '36px', borderRadius: '8px', backgroundColor: 'rgba(16, 185, 129, 0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--success)', flexShrink: 0 }}>
                <Coins size={18} />
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                <span style={{ fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Expected Savings</span>
                <h4 style={{ fontSize: '18px', fontWeight: 800, color: 'var(--success)', margin: 0 }}>${summary.expected_savings.toFixed(2)} <span style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-muted)' }}>/mo</span></h4>
                <span style={{ fontSize: '10px', color: 'var(--text-dark)' }}>Estimated monthly savings</span>
              </div>
            </div>

            {/* Card 3: Decision Confidence */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', gap: '14px', alignItems: 'center' }}>
              <div style={{ width: '36px', height: '36px', borderRadius: '8px', backgroundColor: 'rgba(139, 92, 246, 0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#8b5cf6', flexShrink: 0 }}>
                <ShieldCheck size={18} />
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                <span style={{ fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Decision Confidence</span>
                <h4 style={{ fontSize: '18px', fontWeight: 800, color: '#8b5cf6', margin: 0 }}>{(summary.decision_confidence * 100).toFixed(0)}%</h4>
                <span style={{ fontSize: '10px', color: 'var(--text-dark)' }}>
                  {summary.decision_confidence >= 0.8 ? 'High model confidence' : 'Standard confidence'}
                </span>
              </div>
            </div>

            {/* Card 4: Model & Strategy Version */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', gap: '14px', alignItems: 'center' }}>
              <div style={{ width: '36px', height: '36px', borderRadius: '8px', backgroundColor: 'rgba(59, 130, 246, 0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--primary)', flexShrink: 0 }}>
                <Box size={18} />
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                <span style={{ fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Model & Strategy Version</span>
                <h4 style={{ fontSize: '13px', fontWeight: 800, color: '#f8fafc', margin: 0, fontFamily: 'var(--font-mono)' }}>
                  {summary.model_version ? (summary.model_version.charAt(0).toUpperCase() + summary.model_version.slice(1)) : 'Not Available'} / {summary.decision_strategy_version || 'v1.0.0'}
                </h4>
                <span style={{ fontSize: '10px', color: 'var(--text-dark)' }}>Model / Strategy version</span>
              </div>
            </div>

          </div>          {/* Section 2: Middle Split - Decision Score Matrix & ML Feature Attribution (SHAP) */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '16px' }}>
            
            {/* Card 1: Decision Score Matrix (Heuristic Weights) */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <h3 style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '6px', margin: 0 }}>
                  <span>Decision Score Matrix</span>
                  <span style={{ fontSize: '11px', fontWeight: 400, color: 'var(--text-muted)' }}>(Heuristic Weights)</span>
                  <HelpCircle size={13} style={{ color: 'var(--text-muted)' }} />
                </h3>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '130px 1fr', gap: '20px', alignItems: 'center' }}>
                {/* Circular Score Gauge */}
                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', position: 'relative' }}>
                  <svg width="110" height="110" viewBox="0 0 120 120">
                    <circle cx="60" cy="60" r="50" fill="none" stroke="rgba(255,255,255,0.05)" strokeWidth="10" />
                    <circle 
                      cx="60" 
                      cy="60" 
                      r="50" 
                      fill="none" 
                      stroke="var(--success)" 
                      strokeWidth="10" 
                      strokeDasharray="314" 
                      strokeDashoffset={matrixScore === null ? 314 : 314 - (314 * (matrixScore / 100))}
                      strokeLinecap="round"
                      transform="rotate(-90 60 60)"
                    />
                  </svg>
                  <div style={{ position: 'absolute', textAlign: 'center' }}>
                    <div style={{ fontSize: '22px', fontWeight: 900, color: '#f8fafc', fontFamily: 'var(--font-mono)' }}>
                      {matrixScore === null ? 'N/A' : matrixScore}
                    </div>
                    {matrixScore !== null && <div style={{ fontSize: '9px', color: 'var(--text-muted)' }}>/100</div>}
                  </div>
                  <span style={{ fontSize: '10px', color: 'var(--text-muted)', marginTop: '6px', fontWeight: 700 }}>Final Decision Score</span>
                </div>

                {/* Heuristic Factors Breakdown Table */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  <div style={{ display: 'grid', gridTemplateColumns: '2.2fr 1fr 1fr 1.2fr', fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                    <span>Factor</span>
                    <span>Weight</span>
                    <span>Raw Score</span>
                    <span style={{ textAlign: 'right' }}>Contribution</span>
                  </div>

                  {explanation.decision_score_breakdown && explanation.decision_score_breakdown.factors && Object.keys(explanation.decision_score_breakdown.factors).length > 0 ? (
                    Object.keys(explanation.decision_score_breakdown.factors).map((key) => {
                      const val = explanation.decision_score_breakdown.factors[key];
                      const weight = explanation.decision_score_breakdown.weights[key] || 0.25;
                      const contribution = (val * weight).toFixed(2);
                      const label = key.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
                      return (
                        <div key={key} style={{ display: 'grid', gridTemplateColumns: '2.2fr 1fr 1fr 1.2fr', fontSize: '11px', alignItems: 'center' }}>
                          <span style={{ color: 'var(--text-main)', fontWeight: 600 }}>{label}</span>
                          <span style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>{(weight * 100).toFixed(0)}%</span>
                          <span style={{ color: 'var(--text-main)', fontFamily: 'var(--font-mono)' }}>{val.toFixed(2)}</span>
                          <span style={{ color: 'var(--success)', fontWeight: 700, textAlign: 'right', fontFamily: 'var(--font-mono)' }}>+{contribution}</span>
                        </div>
                      );
                    })
                  ) : (
                    <div style={{ padding: '12px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '11px' }}>
                      No heuristic factors breakdown available.
                    </div>
                  )}
                </div>
              </div>

              <div style={{ backgroundColor: 'rgba(0,0,0,0.2)', borderRadius: 'var(--radius-sm)', padding: '8px 12px', fontSize: '11px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px', border: '1px solid var(--border-subtle)' }}>
                <HelpCircle size={13} style={{ color: 'var(--primary)', flexShrink: 0 }} />
                <span>Higher score indicates stronger recommendation.</span>
              </div>
            </div>

            {/* Card 2: ML Feature Attribution (SHAP Waterfall) */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h3 style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '6px', margin: 0 }}>
                  <span>ML Feature Attribution (SHAP)</span>
                  <HelpCircle size={13} style={{ color: 'var(--text-muted)' }} />
                </h3>
                <div style={{ display: 'flex', gap: '10px', fontSize: '10px' }}>
                  <span style={{ color: 'var(--success)', fontWeight: 600 }}>● Positive impact (increases score)</span>
                  <span style={{ color: 'var(--danger)', fontWeight: 600 }}>● Negative impact (decreases score)</span>
                </div>
              </div>

              <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                Base value (expected model output): <strong style={{ color: 'var(--text-main)' }}>{shap.shap_summary?.base_value !== undefined && shap.shap_summary?.base_value !== null ? shap.shap_summary.base_value : 'N/A'}</strong>
              </div>

              {/* SHAP Attribution Waterfall Table */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr 1fr 1fr', fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                  <span>Feature</span>
                  <span>Feature Value</span>
                  <span>SHAP Contribution</span>
                  <span></span>
                </div>

                {shap.shap_summary && shap.shap_summary.contributions && shap.shap_summary.contributions.length > 0 ? (
                  shap.shap_summary.contributions.map((item: any, idx: number) => {
                    const isPositive = item.shap_contribution > 0;
                    const color = isPositive ? 'var(--success)' : 'var(--danger)';
                    const absVal = Math.abs(item.shap_contribution);
                    const widthPct = Math.min(100, (absVal / 0.5) * 100);

                    return (
                      <div key={idx} style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr 1fr 1fr', fontSize: '11px', alignItems: 'center' }}>
                        <span style={{ color: 'var(--text-main)', fontFamily: 'var(--font-mono)', fontSize: '10px' }}>{item.feature_name}</span>
                        <span style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>{item.actual_value}</span>
                        <span style={{ color: color, fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                          {isPositive ? '+' : ''}{item.shap_contribution.toFixed(2)}
                        </span>
                        <div style={{ display: 'flex', alignItems: 'center', height: '6px', backgroundColor: 'rgba(255,255,255,0.03)', borderRadius: '3px', overflow: 'hidden' }}>
                          <div style={{ width: `${widthPct}%`, height: '100%', backgroundColor: color, borderRadius: '3px' }} />
                        </div>
                      </div>
                    );
                  })
                ) : (
                  <div style={{ padding: '12px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '11px' }}>
                    No SHAP feature attribution details available.
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '9px', color: 'var(--text-dark)', borderTop: '1px solid var(--border-subtle)', paddingTop: '6px' }}>
                <span>-0.5</span>
                <span>0</span>
                <span>+0.5</span>
                <span style={{ fontWeight: 700 }}>Contribution to model output</span>
              </div>
            </div>

          </div>

          {/* Section 3: Alternative Decision Comparison Panel */}
          <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '6px', margin: 0 }}>
                <span>Alternative Decision Comparison</span>
                <HelpCircle size={13} style={{ color: 'var(--text-muted)' }} />
              </h3>
              {(() => {
                const w = explanation?.decision_score_breakdown?.weights || {};
                const costW = w.cost_savings !== undefined ? (w.cost_savings * 100).toFixed(0) : '35';
                const perfW = w.performance_safety !== undefined ? (w.performance_safety * 100).toFixed(0) : '35';
                const feasW = w.operational_feasibility !== undefined ? (w.operational_feasibility * 100).toFixed(0) : '20';
                const confW = w.decision_confidence !== undefined ? (w.decision_confidence * 100).toFixed(0) : '10';
                return (
                  <div style={{ display: 'flex', gap: '14px', fontSize: '10px' }}>
                    <span style={{ color: '#a855f7', fontWeight: 600 }}>■ Cost Savings ({costW}%)</span>
                    <span style={{ color: '#3b82f6', fontWeight: 600 }}>■ Performance Safety ({perfW}%)</span>
                    <span style={{ color: '#10b981', fontWeight: 600 }}>■ Operational Feasibility ({feasW}%)</span>
                    <span style={{ color: '#f59e0b', fontWeight: 600 }}>■ Decision Confidence ({confW}%)</span>
                    <span style={{ color: 'var(--text-muted)', fontWeight: 800 }}>Total Score</span>
                  </div>
                );
              })()}
            </div>

            {/* Alternatives List Rows */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {alternatives.alternative_rankings && alternatives.alternative_rankings.length > 0 ? (
                alternatives.alternative_rankings.map((alt: any, idx: number) => {
                  const isPrimary = alt.is_primary;
                  const isCompliant = alt.is_policy_compliant;

                  const costScore = alt.stacked_factor_scores?.cost_savings || 0.0;
                  const safetyScore = alt.stacked_factor_scores?.safety || 0.0;
                  const feasScore = alt.stacked_factor_scores?.feasibility || 0.0;
                  const confScore = alt.stacked_factor_scores?.confidence || 0.0;
                  
                  const computedTotal = costScore + safetyScore + feasScore + confScore;
                  const totalScoreVal = isCompliant ? (alt.decision_score !== undefined && alt.decision_score !== null ? alt.decision_score : computedTotal) : null;
                  const barTotal = totalScoreVal && totalScoreVal > 0 ? totalScoreVal : (computedTotal > 0 ? computedTotal : 1.0);

                  let displayReason = alt.policy_reason || alt.rationale || 'Excluded by Policy: Governance rule evaluation';
                  if (displayReason.includes('is excluded from ranking.')) {
                    displayReason = displayReason.split('is excluded from ranking.').pop()?.trim() || displayReason;
                  }
                  if (!displayReason.startsWith('Excluded by Policy') && !displayReason.startsWith('Blocked by')) {
                    displayReason = `Excluded by Policy: ${displayReason}`;
                  }

                  return (
                    <div key={idx} style={{ display: 'grid', gridTemplateColumns: '170px 1fr 90px 90px', gap: '16px', alignItems: 'center', padding: '10px 14px', borderRadius: 'var(--radius-sm)', backgroundColor: isPrimary ? 'rgba(59, 130, 246, 0.04)' : 'rgba(255,255,255,0.01)', border: `1px solid ${isPrimary ? 'rgba(59, 130, 246, 0.2)' : 'var(--border-subtle)'}` }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        {isPrimary ? (
                          <span style={{ padding: '2px 6px', borderRadius: '4px', backgroundColor: 'rgba(168, 85, 247, 0.15)', color: '#a855f7', fontSize: '9px', fontWeight: 800, display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                            ★ PRIMARY
                          </span>
                        ) : (
                          <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', minWidth: '12px' }}>{idx + 1}</span>
                        )}
                        <span style={{ fontSize: '12px', fontWeight: 700, color: 'var(--text-main)' }}>{alt.decision}</span>
                      </div>

                      {/* Segmented Stacked Progress Bar */}
                      {!isCompliant ? (
                        <div style={{ fontSize: '11px', color: 'var(--danger)', fontStyle: 'italic', backgroundColor: 'rgba(239, 68, 68, 0.05)', padding: '4px 10px', borderRadius: '4px', border: '1px solid rgba(239, 68, 68, 0.15)' }}>
                          {displayReason}
                        </div>
                      ) : (
                        <div style={{ display: 'flex', height: '18px', borderRadius: '4px', overflow: 'hidden', backgroundColor: 'rgba(255,255,255,0.03)' }}>
                          <div style={{ width: `${Math.max(0, (costScore / barTotal) * 100)}%`, backgroundColor: '#a855f7', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '9px', fontWeight: 800, color: '#fff' }}>{costScore.toFixed(2)}</div>
                          <div style={{ width: `${Math.max(0, (safetyScore / barTotal) * 100)}%`, backgroundColor: '#3b82f6', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '9px', fontWeight: 800, color: '#fff' }}>{safetyScore.toFixed(2)}</div>
                          <div style={{ width: `${Math.max(0, (feasScore / barTotal) * 100)}%`, backgroundColor: '#10b981', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '9px', fontWeight: 800, color: '#fff' }}>{feasScore.toFixed(2)}</div>
                          <div style={{ width: `${Math.max(0, (confScore / barTotal) * 100)}%`, backgroundColor: '#f59e0b', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '9px', fontWeight: 800, color: '#000' }}>{confScore.toFixed(2)}</div>
                        </div>
                      )}

                      <div style={{ textAlign: 'right', fontSize: '14px', fontWeight: 800, color: '#f8fafc', fontFamily: 'var(--font-mono)' }}>
                        {isCompliant && totalScoreVal !== null ? totalScoreVal.toFixed(2) : '—'}
                      </div>

                      <div style={{ textAlign: 'right' }}>
                        <span style={{ padding: '2px 7px', borderRadius: '4px', fontSize: '10px', fontWeight: 800, backgroundColor: isCompliant ? 'var(--success-glow)' : 'var(--danger-glow)', color: isCompliant ? 'var(--success)' : 'var(--danger)' }}>
                          {isCompliant ? 'Compliant' : 'Blocked'}
                        </span>
                      </div>
                    </div>
                  );
                })
              ) : (
                <div style={{ textAlign: 'center', padding: '16px', color: 'var(--text-muted)', fontSize: '12px' }}>No alternative decisions recorded.</div>
              )}
            </div>

            <div style={{ fontSize: '10px', color: 'var(--text-muted)' }}>
              ☆ Scores are calculated based on heuristic weights and normalized factors. Only policy-compliant actions are eligible for execution.
            </div>
          </div>

          {/* Section 4: Bottom Split - Policy Validation & Audit Snapshot */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '16px' }}>
            
            {/* Left: Policy Validation Panel */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <h3 style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '6px', margin: 0 }}>
                <span>Policy Validation</span>
                <HelpCircle size={13} style={{ color: 'var(--text-muted)' }} />
              </h3>
              
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr 1.5fr', fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                  <span>Policy Check</span>
                  <span>Status</span>
                  <span>Rule / Details</span>
                </div>

                {audit.governance && audit.governance.length > 0 ? (
                  audit.governance.map((gov: any, idx: number) => {
                    const isApproved = gov.status === 'Approved';
                    const isPending = gov.status === 'Pending Approval';
                    const statusBg = isApproved ? 'var(--success-glow)' : (isPending ? 'rgba(245, 158, 11, 0.12)' : 'var(--danger-glow)');
                    const statusColor = isApproved ? 'var(--success)' : (isPending ? '#f59e0b' : 'var(--danger)');
                    
                    return (
                      <div key={idx} style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr 1.5fr', fontSize: '11px', alignItems: 'center', padding: '3px 0' }}>
                        <span style={{ color: 'var(--text-main)', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
                          <ShieldCheck size={13} style={{ color: statusColor, flexShrink: 0 }} />
                          <span>{gov.policy_name || gov.policy_id || 'Governance Policy'}</span>
                        </span>
                        <div>
                          <span style={{ padding: '1px 6px', borderRadius: '4px', fontSize: '9px', fontWeight: 800, backgroundColor: statusBg, color: statusColor, display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                            {isApproved ? '✓ Approved' : (isPending ? '⚠ Pending Approval' : '✕ Blocked')}
                          </span>
                        </div>
                        <span style={{ color: 'var(--text-muted)', fontSize: '10px' }}>{gov.reason || 'Policy compliance passed.'}</span>
                      </div>
                    );
                  })
                ) : (
                  <div style={{ padding: '12px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '11px' }}>
                    No policy evaluation checks recorded for this resource.
                  </div>
                )}
              </div>

              {(() => {
                const govs = audit.governance || [];
                const isBlocked = govs.some((g: any) => g.status === 'Blocked' || g.status === 'Denied' || g.status === 'Failed');
                const isPending = govs.some((g: any) => g.status === 'Pending Approval');
                
                if (isBlocked) {
                  return (
                    <div style={{ marginTop: 'auto', backgroundColor: 'var(--danger-glow)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 'var(--radius-sm)', padding: '10px 14px', color: 'var(--danger)', fontSize: '11px', display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 700 }}>
                      <AlertTriangle size={14} />
                      <span>✕ This recommendation is blocked by one or more governance policies.</span>
                    </div>
                  );
                }
                if (isPending) {
                  return (
                    <div style={{ marginTop: 'auto', backgroundColor: 'rgba(245, 158, 11, 0.08)', border: '1px solid rgba(245, 158, 11, 0.25)', borderRadius: 'var(--radius-sm)', padding: '10px 14px', color: '#f59e0b', fontSize: '11px', display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 700 }}>
                      <AlertTriangle size={14} />
                      <span>⚠ Policy validation completed. Operator approval is required before execution.</span>
                    </div>
                  );
                }
                return (
                  <div style={{ marginTop: 'auto', backgroundColor: 'var(--success-glow)', border: '1px solid rgba(16, 185, 129, 0.2)', borderRadius: 'var(--radius-sm)', padding: '10px 14px', color: 'var(--success)', fontSize: '11px', display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 700 }}>
                    <CheckCircle2 size={14} />
                    <span>✓ All applicable policies passed. This recommendation is policy-compliant.</span>
                  </div>
                );
              })()}
            </div>

            {/* Right: Audit Snapshot Panel (4 Sub-Grid Cards) */}
            <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <h3 style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '6px', margin: 0 }}>
                <span>Audit Snapshot</span>
                <HelpCircle size={13} style={{ color: 'var(--text-muted)' }} />
              </h3>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '12px' }}>
                
                {/* 1. Resource Snapshot Card */}
                <div style={{ backgroundColor: 'rgba(255,255,255,0.015)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '10px' }}>
                  <div style={{ fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                    <Layers size={13} style={{ color: '#a855f7' }} />
                    <span style={{ color: '#a855f7' }}>Resource Snapshot</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Resource ID:</span>
                    <span style={{ color: '#f8fafc', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>{audit.resource?.resource_id}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Service:</span>
                    <span style={{ color: 'var(--text-main)', fontWeight: 700 }}>{audit.resource?.resource_type?.toUpperCase()}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Region:</span>
                    <span style={{ color: 'var(--text-main)' }}>{audit.resource?.region}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>State:</span>
                    <span style={{ color: 'var(--success)', fontWeight: 700 }}>{audit.resource?.state}</span>
                  </div>
                </div>

                {/* 2. Decision Snapshot Card */}
                <div style={{ backgroundColor: 'rgba(255,255,255,0.015)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '10px' }}>
                  <div style={{ fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                    <Database size={13} style={{ color: 'var(--primary)' }} />
                    <span style={{ color: 'var(--primary)' }}>Decision Snapshot</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Decision:</span>
                    <span style={{ color: '#f8fafc', fontWeight: 700 }}>{audit.decision?.action || 'N/A'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Decision Score:</span>
                    <span style={{ color: 'var(--primary)', fontWeight: 800, fontFamily: 'var(--font-mono)' }}>{audit.decision?.score !== undefined && audit.decision?.score !== null ? audit.decision.score.toFixed(2) : 'N/A'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Confidence:</span>
                    <span style={{ color: '#8b5cf6', fontWeight: 700 }}>{audit.decision?.confidence !== undefined && audit.decision?.confidence !== null ? `${(audit.decision.confidence * 100).toFixed(0)}%` : 'N/A'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Model Version:</span>
                    <span style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>{summary.model_version ? (summary.model_version.charAt(0).toUpperCase() + summary.model_version.slice(1)) : 'N/A'}</span>
                  </div>
                </div>

                {/* 3. Automation Snapshot Card */}
                <div style={{ backgroundColor: 'rgba(255,255,255,0.015)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '10px' }}>
                  <div style={{ fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                    <Activity size={13} style={{ color: 'var(--success)' }} />
                    <span style={{ color: 'var(--success)' }}>Automation Snapshot</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Last Action:</span>
                    <span style={{ color: '#f8fafc', fontWeight: 700 }}>{audit.automation?.[0]?.action || 'N/A'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Status:</span>
                    {audit.automation?.[0] ? (
                      <span style={{ padding: '1px 4px', borderRadius: '3px', backgroundColor: audit.automation[0].status === 'SUCCESS' ? 'var(--success-glow)' : 'var(--danger-glow)', color: audit.automation[0].status === 'SUCCESS' ? 'var(--success)' : 'var(--danger)', fontWeight: 800 }}>
                        {audit.automation[0].status}
                      </span>
                    ) : 'N/A'}
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Execution Mode:</span>
                    <span style={{ color: 'var(--text-muted)' }}>{audit.automation?.[0]?.execution_type || 'N/A'}</span>
                  </div>
                  <div style={{ marginTop: '2px', textAlign: 'right' }}>
                    <a href="#/audit" style={{ color: 'var(--primary)', fontSize: '10px', textDecoration: 'none', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                      <span>View Automation Logs</span>
                      <ArrowRight size={9} />
                    </a>
                  </div>
                </div>

                {/* 4. ROI Validation Card */}
                <div style={{ backgroundColor: 'rgba(255,255,255,0.015)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '10px' }}>
                  <div style={{ fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '5px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '4px' }}>
                    <TrendingUp size={13} style={{ color: '#f59e0b' }} />
                    <span style={{ color: '#f59e0b' }}>ROI Validation</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Predicted Savings:</span>
                    <span style={{ color: 'var(--text-muted)' }}>{audit.realized_roi?.predicted_savings !== undefined && audit.realized_roi?.predicted_savings !== null ? `$${audit.realized_roi.predicted_savings.toFixed(2)}/mo` : 'N/A'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Realized Savings:</span>
                    <span style={{ color: 'var(--success)', fontWeight: 800 }}>{audit.realized_roi?.realized_savings !== undefined && audit.realized_roi?.realized_savings !== null ? `$${audit.realized_roi.realized_savings.toFixed(2)}/mo` : 'N/A'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Realization Rate:</span>
                    <span style={{ color: 'var(--success)', fontWeight: 900, fontFamily: 'var(--font-mono)' }}>
                      {audit.realized_roi?.realization_rate !== undefined && audit.realized_roi?.realization_rate !== null
                        ? `${audit.realized_roi.realization_rate}%`
                        : (audit.realized_roi?.predicted_savings > 0 
                          ? `${((audit.realized_roi.realized_savings / audit.realized_roi.predicted_savings) * 100).toFixed(2)}%`
                          : 'N/A')}
                    </span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-dark)' }}>Tracking Window:</span>
                    <span style={{ color: 'var(--text-muted)' }}>{audit.realized_roi?.tracking_window_days !== undefined && audit.realized_roi?.tracking_window_days !== null ? `${audit.realized_roi.tracking_window_days} Days` : 'N/A'}</span>
                  </div>
                </div>

              </div>

              <div style={{ fontSize: '10px', color: 'var(--text-muted)', marginTop: '2px' }}>
                ⓘ This audit snapshot is sourced from live system records across decision, policy, automation, and ROI feedback.
              </div>
            </div>

          </div>

        </div>
      )}

    </div>
  );
};
