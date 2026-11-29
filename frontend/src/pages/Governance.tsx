import React, { useState, useEffect } from 'react';
import { 
  ShieldCheck, 
  Sliders, 
  Search, 
  RefreshCw, 
  CheckCircle, 
  AlertTriangle, 
  Clock, 
  ChevronRight, 
  Check, 
  Ban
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
  status: string;
  reason: string;
  reviewed_by: string;
  updated_at: string;
  created_at: string;
  operator_status?: string;
  compliance_status?: string;
}

interface CloudResource {
  resource_id: string;
  resource_type: 'ec2' | 's3' | 'lambda';
  state: string;
  resource_name?: string;
}

export const Governance: React.FC<{ 
  showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void 
}> = ({ showToast }) => {
  // Top Active Tab: 'rules' | 'policies'
  const [activeGovernanceTab, setActiveGovernanceTab] = useState<'rules' | 'policies'>('rules');

  // Rules State
  const [candidates, setCandidates] = useState<OptimizationCandidate[]>([]);
  const [resources, setResources] = useState<CloudResource[]>([]);
  const [rulesLoading, setRulesLoading] = useState<boolean>(false);
  const [selectedCandidate, setSelectedCandidate] = useState<OptimizationCandidate | null>(null);
  const [ruleSearch, setRuleSearch] = useState<string>('');
  const [ruleServiceFilter, setRuleServiceFilter] = useState<string>('all');
  const [ruleSeverityFilter, setRuleSeverityFilter] = useState<string>('all');

  // Policy State
  const [policies, setPolicies] = useState<PolicyData[]>([]);
  const [evaluations, setEvaluations] = useState<PolicyEvaluationData[]>([]);
  const [decisions, setDecisions] = useState<any[]>([]);
  const [policyLoading, setPolicyLoading] = useState<boolean>(false);
  const [policySearch, setPolicySearch] = useState<string>('');
  const [complianceFilter, setComplianceFilter] = useState<string>('all');
  const [actioningId, setActioningId] = useState<number | null>(null);

  useEffect(() => {
    fetchRulesData();
    fetchPoliciesData();
  }, []);

  const fetchRulesData = async () => {
    setRulesLoading(true);
    try {
      const resRes = await fetch(`${API_BASE_URL}/resources`);
      if (resRes.ok) setResources(await resRes.json());

      const candRes = await fetch(`${API_BASE_URL}/recommendations?is_active=true&include_config=true`);
      if (candRes.ok) {
        const data = await candRes.json();
        setCandidates(data.candidates || data || []);
      }
    } catch (err: any) {
      console.error('Failed to load rules candidates', err);
    } finally {
      setRulesLoading(false);
    }
  };

  const fetchPoliciesData = async () => {
    setPolicyLoading(true);
    try {
      const polRes = await fetch(`${API_BASE_URL}/policy`);
      if (polRes.ok) setPolicies(await polRes.json());

      const evalRes = await fetch(`${API_BASE_URL}/policy/evaluations`);
      if (evalRes.ok) setEvaluations(await evalRes.json());

      const decRes = await fetch(`${API_BASE_URL}/decision`);
      if (decRes.ok) setDecisions(await decRes.json());
    } catch (err: any) {
      console.error('Failed to load policy evaluations', err);
    } finally {
      setPolicyLoading(false);
    }
  };

  // Policy Actions: Approve / Block / Manual Review
  const handlePolicyAction = async (evalId: number, action: 'approve' | 'block') => {
    setActioningId(evalId);
    try {
      const res = await fetch(`${API_BASE_URL}/policy/evaluations/${evalId}/${action}`, {
        method: 'POST'
      });
      if (res.ok) {
        showToast(`Policy evaluation successfully ${action === 'approve' ? 'approved' : 'blocked'}!`, 'success');
        fetchPoliciesData();
      } else {
        showToast(`Failed to ${action} policy evaluation`, 'error');
      }
    } catch (err) {
      showToast(`Error executing policy action`, 'error');
    } finally {
      setActioningId(null);
    }
  };

  // Filtered Rules Candidates
  const filteredCandidates = candidates.filter((c) => {
    const matchesSearch = c.instance_id.toLowerCase().includes(ruleSearch.toLowerCase()) ||
      c.rule_name.toLowerCase().includes(ruleSearch.toLowerCase()) ||
      (c.finding_reason || '').toLowerCase().includes(ruleSearch.toLowerCase());

    const res = resources.find(r => r.resource_id === c.instance_id);
    const serviceType = res?.resource_type || (c.instance_id.startsWith('i-') ? 'ec2' : c.instance_id.startsWith('vol-') ? 'ec2' : 's3');
    const matchesService = ruleServiceFilter === 'all' || serviceType === ruleServiceFilter;

    const matchesSeverity = ruleSeverityFilter === 'all' || (c.severity || '').toLowerCase() === ruleSeverityFilter.toLowerCase();

    return matchesSearch && matchesService && matchesSeverity;
  });

  // Filtered Policy Evaluations
  const filteredEvaluations = evaluations.filter((ev) => {
    const dec = decisions.find(d => d.id === ev.decision_id);
    const instanceId = dec?.instance_id || '';
    const matchesSearch = instanceId.toLowerCase().includes(policySearch.toLowerCase()) ||
      ev.reason.toLowerCase().includes(policySearch.toLowerCase());

    const status = (ev.operator_status || ev.status || '').toLowerCase();
    const matchesStatus = complianceFilter === 'all' || status.includes(complianceFilter.toLowerCase());

    return matchesSearch && matchesStatus;
  });

  return (
    <div className="dashboard-content">
      {/* Top Banner & Governance View Switcher */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        backgroundColor: '#ffffff',
        padding: '16px 24px',
        borderRadius: 'var(--radius-md)',
        border: '1px solid var(--border-subtle)',
        boxShadow: 'var(--shadow-card)',
        flexWrap: 'wrap',
        gap: '16px'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{
            width: '42px',
            height: '42px',
            borderRadius: '10px',
            backgroundColor: 'var(--bg-active)',
            color: 'var(--primary)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center'
          }}>
            <ShieldCheck size={24} />
          </div>
          <div>
            <h2 style={{ fontSize: '17px', fontWeight: 800, color: 'var(--text-main)' }}>
              Governance, Rules & Safety Guardrails
            </h2>
            <p style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              Unified management for threshold rule triggers, safety compliance checks, and automated approvals
            </p>
          </div>
        </div>

        {/* Tab Buttons */}
        <div style={{
          display: 'flex',
          backgroundColor: 'var(--bg-hover)',
          padding: '4px',
          borderRadius: '10px',
          border: '1px solid var(--border-subtle)',
          gap: '4px'
        }}>
          <button
            onClick={() => setActiveGovernanceTab('rules')}
            style={{
              padding: '8px 16px',
              borderRadius: '7px',
              border: 'none',
              fontSize: '13px',
              fontWeight: 700,
              cursor: 'pointer',
              backgroundColor: activeGovernanceTab === 'rules' ? '#ffffff' : 'transparent',
              color: activeGovernanceTab === 'rules' ? 'var(--primary)' : 'var(--text-muted)',
              boxShadow: activeGovernanceTab === 'rules' ? '0 1px 3px rgba(0,0,0,0.08)' : 'none',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'all 0.2s'
            }}
          >
            <Sliders size={15} />
            <span>Rules & Findings ({candidates.length})</span>
          </button>

          <button
            onClick={() => setActiveGovernanceTab('policies')}
            style={{
              padding: '8px 16px',
              borderRadius: '7px',
              border: 'none',
              fontSize: '13px',
              fontWeight: 700,
              cursor: 'pointer',
              backgroundColor: activeGovernanceTab === 'policies' ? '#ffffff' : 'transparent',
              color: activeGovernanceTab === 'policies' ? 'var(--primary)' : 'var(--text-muted)',
              boxShadow: activeGovernanceTab === 'policies' ? '0 1px 3px rgba(0,0,0,0.08)' : 'none',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'all 0.2s'
            }}
          >
            <ShieldCheck size={15} />
            <span>Policy Compliance ({evaluations.length})</span>
          </button>
        </div>
      </div>

      {/* ━━━ TAB 1: RULES & FINDINGS ━━━ */}
      {activeGovernanceTab === 'rules' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Rules Filter Bar */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '12px',
            backgroundColor: '#ffffff',
            padding: '12px 18px',
            borderRadius: 'var(--radius-md)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-card)',
            flexWrap: 'wrap'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flex: '1 1 260px' }}>
              <div style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                backgroundColor: 'var(--bg-hover)',
                border: '1px solid var(--border-subtle)',
                borderRadius: 'var(--radius-sm)',
                padding: '6px 12px',
                flex: 1
              }}>
                <Search size={15} style={{ color: 'var(--text-muted)' }} />
                <input
                  type="text"
                  placeholder="Search flagged resource or rule..."
                  value={ruleSearch}
                  onChange={(e) => setRuleSearch(e.target.value)}
                  style={{
                    border: 'none',
                    outline: 'none',
                    background: 'transparent',
                    fontSize: '13px',
                    color: 'var(--text-main)',
                    width: '100%'
                  }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <select
                value={ruleServiceFilter}
                onChange={(e) => setRuleServiceFilter(e.target.value)}
              >
                <option value="all">All Cloud Services</option>
                <option value="ec2">EC2 Compute</option>
                <option value="s3">S3 Storage</option>
                <option value="lambda">Lambda Functions</option>
              </select>

              <select
                value={ruleSeverityFilter}
                onChange={(e) => setRuleSeverityFilter(e.target.value)}
              >
                <option value="all">All Severities</option>
                <option value="high">High Severity</option>
                <option value="medium">Medium Severity</option>
                <option value="low">Low Severity</option>
              </select>

              <button
                onClick={fetchRulesData}
                disabled={rulesLoading}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 14px',
                  backgroundColor: 'var(--bg-hover)',
                  border: '1px solid var(--border-subtle)',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '13px',
                  fontWeight: 600,
                  color: 'var(--text-main)',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={rulesLoading ? 'animate-spin' : ''} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          {/* Candidates Grid */}
          <div style={{ display: 'grid', gridTemplateColumns: selectedCandidate ? '1fr 380px' : '1fr', gap: '16px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {rulesLoading ? (
                <div style={{ padding: '60px', textAlign: 'center' }}>
                  <div className="spinner" style={{ margin: '0 auto 12px' }} />
                  <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>Evaluating rules against infrastructure...</span>
                </div>
              ) : filteredCandidates.length === 0 ? (
                <div style={{
                  padding: '48px',
                  textAlign: 'center',
                  backgroundColor: '#ffffff',
                  borderRadius: 'var(--radius-md)',
                  border: '1px dashed var(--border-subtle)',
                  color: 'var(--text-muted)'
                }}>
                  <CheckCircle size={36} style={{ color: 'var(--success)', margin: '0 auto 12px' }} />
                  <div style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-main)' }}>No Rule Violations Found</div>
                  <div style={{ fontSize: '13px', marginTop: '4px' }}>All monitored cloud resources comply with cost efficiency thresholds.</div>
                </div>
              ) : (
                filteredCandidates.map((c) => {
                  const isSelected = selectedCandidate?.id === c.id;
                  const severityColor = c.severity?.toLowerCase() === 'high' ? 'var(--danger)' : c.severity?.toLowerCase() === 'medium' ? 'var(--warning)' : 'var(--info)';
                  const res = resources.find(r => r.resource_id === c.instance_id);

                  return (
                    <div
                      key={c.id}
                      onClick={() => setSelectedCandidate(c)}
                      style={{
                        backgroundColor: '#ffffff',
                        border: isSelected ? '2px solid var(--primary)' : '1px solid var(--border-subtle)',
                        borderRadius: 'var(--radius-md)',
                        padding: '16px 20px',
                        boxShadow: isSelected ? 'var(--shadow-hover)' : 'var(--shadow-card)',
                        cursor: 'pointer',
                        transition: 'all 0.2s',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '16px'
                      }}
                      onMouseEnter={(e) => { if (!isSelected) e.currentTarget.style.borderColor = 'var(--border-strong)'; }}
                      onMouseLeave={(e) => { if (!isSelected) e.currentTarget.style.borderColor = 'var(--border-subtle)'; }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
                        <div style={{
                          width: '38px',
                          height: '38px',
                          borderRadius: '8px',
                          backgroundColor: `${severityColor}15`,
                          color: severityColor,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          flexShrink: 0
                        }}>
                          <AlertTriangle size={18} />
                        </div>
                        <div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                            <span style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-main)' }}>
                              {c.instance_id}
                            </span>
                            {res?.resource_name && (
                              <span style={{ fontSize: '12px', color: 'var(--text-muted)', fontWeight: 500 }}>
                                ({res.resource_name})
                              </span>
                            )}
                            <span style={{
                              fontSize: '11px',
                              fontWeight: 700,
                              textTransform: 'uppercase',
                              padding: '2px 8px',
                              borderRadius: '4px',
                              backgroundColor: `${severityColor}15`,
                              color: severityColor
                            }}>
                              {c.severity}
                            </span>
                          </div>
                          <div style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
                            <strong>Rule:</strong> {c.rule_name} — {c.finding_reason}
                          </div>
                        </div>
                      </div>

                      <ChevronRight size={18} style={{ color: isSelected ? 'var(--primary)' : 'var(--text-dark)' }} />
                    </div>
                  );
                })
              )}
            </div>

            {/* Candidate Inspector Panel */}
            {selectedCandidate && (
              <div style={{
                backgroundColor: '#ffffff',
                border: '1px solid var(--border-subtle)',
                borderRadius: 'var(--radius-md)',
                padding: '20px',
                boxShadow: 'var(--shadow-card)',
                display: 'flex',
                flexDirection: 'column',
                gap: '16px',
                height: 'fit-content',
                position: 'sticky',
                top: '90px'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div>
                    <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Rule Finding Inspector</span>
                    <h3 style={{ fontSize: '16px', fontWeight: 800, color: 'var(--text-main)', marginTop: '2px' }}>
                      {selectedCandidate.instance_id}
                    </h3>
                  </div>
                  <button
                    onClick={() => setSelectedCandidate(null)}
                    style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontSize: '13px' }}
                  >
                    Close
                  </button>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '13px' }}>
                  <div style={{ padding: '10px 12px', backgroundColor: 'var(--bg-hover)', borderRadius: '6px' }}>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 600 }}>Triggered Rule</div>
                    <div style={{ fontWeight: 700, color: 'var(--text-main)', marginTop: '2px' }}>{selectedCandidate.rule_name}</div>
                  </div>

                  <div style={{ padding: '10px 12px', backgroundColor: 'var(--bg-hover)', borderRadius: '6px' }}>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 600 }}>Detection Summary</div>
                    <div style={{ color: 'var(--text-secondary)', marginTop: '2px' }}>{selectedCandidate.finding_reason}</div>
                  </div>

                  {selectedCandidate.metrics_summary && (
                    <div style={{ padding: '10px 12px', backgroundColor: 'var(--bg-hover)', borderRadius: '6px' }}>
                      <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 600, marginBottom: '6px' }}>Telemetry Telemetrics</div>
                      <pre style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: 'var(--text-main)', whiteSpace: 'pre-wrap' }}>
                        {JSON.stringify(selectedCandidate.metrics_summary, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ━━━ TAB 2: POLICY COMPLIANCE & ENFORCEMENT ━━━ */}
      {activeGovernanceTab === 'policies' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Active Policies Strip */}
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
            gap: '12px'
          }}>
            {policies.map((pol) => (
              <div
                key={pol.id}
                style={{
                  backgroundColor: '#ffffff',
                  border: '1px solid var(--border-subtle)',
                  borderRadius: 'var(--radius-md)',
                  padding: '14px 18px',
                  boxShadow: 'var(--shadow-card)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '12px'
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <div style={{
                    width: '32px',
                    height: '32px',
                    borderRadius: '8px',
                    backgroundColor: pol.is_enabled ? 'var(--success-glow)' : 'var(--bg-hover)',
                    color: pol.is_enabled ? 'var(--success)' : 'var(--text-muted)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center'
                  }}>
                    <ShieldCheck size={16} />
                  </div>
                  <div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-main)' }}>{pol.name}</div>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{pol.description}</div>
                  </div>
                </div>
                <span style={{
                  fontSize: '11px',
                  fontWeight: 700,
                  padding: '2px 8px',
                  borderRadius: '4px',
                  backgroundColor: pol.is_enabled ? 'var(--success-glow)' : 'var(--bg-hover)',
                  color: pol.is_enabled ? 'var(--success)' : 'var(--text-muted)'
                }}>
                  {pol.is_enabled ? 'Active' : 'Disabled'}
                </span>
              </div>
            ))}
          </div>

          {/* Filter Bar */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '12px',
            backgroundColor: '#ffffff',
            padding: '12px 18px',
            borderRadius: 'var(--radius-md)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-card)',
            flexWrap: 'wrap'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: '1 1 260px' }}>
              <div style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                backgroundColor: 'var(--bg-hover)',
                border: '1px solid var(--border-subtle)',
                borderRadius: 'var(--radius-sm)',
                padding: '6px 12px',
                flex: 1
              }}>
                <Search size={15} style={{ color: 'var(--text-muted)' }} />
                <input
                  type="text"
                  placeholder="Search policy evaluations or instance..."
                  value={policySearch}
                  onChange={(e) => setPolicySearch(e.target.value)}
                  style={{
                    border: 'none',
                    outline: 'none',
                    background: 'transparent',
                    fontSize: '13px',
                    color: 'var(--text-main)',
                    width: '100%'
                  }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <select
                value={complianceFilter}
                onChange={(e) => setComplianceFilter(e.target.value)}
              >
                <option value="all">All Evaluation Statuses</option>
                <option value="approved">Approved</option>
                <option value="blocked">Blocked</option>
                <option value="pending">Pending Review</option>
              </select>

              <button
                onClick={fetchPoliciesData}
                disabled={policyLoading}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '7px 14px',
                  backgroundColor: 'var(--bg-hover)',
                  border: '1px solid var(--border-subtle)',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '13px',
                  fontWeight: 600,
                  color: 'var(--text-main)',
                  cursor: 'pointer'
                }}
              >
                <RefreshCw size={14} className={policyLoading ? 'animate-spin' : ''} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          {/* Evaluations Table */}
          <div style={{
            backgroundColor: '#ffffff',
            borderRadius: 'var(--radius-md)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-card)',
            overflow: 'hidden'
          }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13px' }}>
              <thead>
                <tr style={{ backgroundColor: 'var(--bg-hover)', borderBottom: '1px solid var(--border-subtle)', color: 'var(--text-muted)', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                  <th style={{ padding: '12px 18px', fontWeight: 700 }}>Target Workload</th>
                  <th style={{ padding: '12px 18px', fontWeight: 700 }}>Decision Description</th>
                  <th style={{ padding: '12px 18px', fontWeight: 700 }}>Compliance Status</th>
                  <th style={{ padding: '12px 18px', fontWeight: 700 }}>Evaluation Reason</th>
                  <th style={{ padding: '12px 18px', fontWeight: 700 }}>Operator Review</th>
                </tr>
              </thead>
              <tbody>
                {policyLoading ? (
                  <tr>
                    <td colSpan={5} style={{ padding: '40px', textAlign: 'center' }}>
                      <div className="spinner" style={{ margin: '0 auto 10px' }} />
                      <span style={{ color: 'var(--text-muted)', fontSize: '13px' }}>Loading policy evaluations...</span>
                    </td>
                  </tr>
                ) : filteredEvaluations.length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ padding: '36px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No policy evaluations found matching your filters.
                    </td>
                  </tr>
                ) : (
                  filteredEvaluations.map((ev) => {
                    const dec = decisions.find(d => d.id === ev.decision_id);
                    const status = (ev.operator_status || ev.status || 'Pending').toLowerCase();
                    const isApproved = status.includes('approved') || status.includes('success');
                    const isBlocked = status.includes('blocked') || status.includes('reject');

                    const statusBg = isApproved ? 'var(--success-glow)' : isBlocked ? 'var(--danger-glow)' : 'var(--warning-glow)';
                    const statusColor = isApproved ? 'var(--success)' : isBlocked ? 'var(--danger)' : 'var(--warning)';

                    return (
                      <tr
                        key={ev.id}
                        style={{ borderBottom: '1px solid var(--border-subtle)', transition: 'background-color 0.15s' }}
                        onMouseEnter={(e) => e.currentTarget.style.backgroundColor = 'var(--bg-hover)'}
                        onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'transparent'}
                      >
                        <td style={{ padding: '14px 18px', fontWeight: 700, color: 'var(--text-main)' }}>
                          {dec?.instance_id || 'System Workload'}
                        </td>
                        <td style={{ padding: '14px 18px', color: 'var(--text-secondary)' }}>
                          {dec?.decision || 'Automated Action'}
                        </td>
                        <td style={{ padding: '14px 18px' }}>
                          <span style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            padding: '3px 8px',
                            borderRadius: '9999px',
                            fontSize: '11px',
                            fontWeight: 700,
                            backgroundColor: statusBg,
                            color: statusColor,
                            textTransform: 'capitalize'
                          }}>
                            {isApproved ? <Check size={11} /> : isBlocked ? <Ban size={11} /> : <Clock size={11} />}
                            {ev.operator_status || ev.status || 'Pending'}
                          </span>
                        </td>
                        <td style={{ padding: '14px 18px', color: 'var(--text-muted)', maxWidth: '340px' }}>
                          {ev.reason}
                        </td>
                        <td style={{ padding: '14px 18px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <button
                              onClick={() => handlePolicyAction(ev.id, 'approve')}
                              disabled={actioningId === ev.id || isApproved}
                              style={{
                                display: 'flex',
                                alignItems: 'center',
                                gap: '4px',
                                padding: '5px 10px',
                                backgroundColor: isApproved ? 'var(--bg-hover)' : 'var(--success)',
                                color: isApproved ? 'var(--text-muted)' : '#ffffff',
                                border: 'none',
                                borderRadius: '6px',
                                fontSize: '11px',
                                fontWeight: 700,
                                cursor: isApproved ? 'default' : 'pointer'
                              }}
                            >
                              <Check size={12} />
                              <span>Approve</span>
                            </button>

                            <button
                              onClick={() => handlePolicyAction(ev.id, 'block')}
                              disabled={actioningId === ev.id || isBlocked}
                              style={{
                                display: 'flex',
                                alignItems: 'center',
                                gap: '4px',
                                padding: '5px 10px',
                                backgroundColor: isBlocked ? 'var(--bg-hover)' : '#ffffff',
                                color: isBlocked ? 'var(--text-muted)' : 'var(--danger)',
                                border: isBlocked ? 'none' : '1px solid var(--danger)',
                                borderRadius: '6px',
                                fontSize: '11px',
                                fontWeight: 700,
                                cursor: isBlocked ? 'default' : 'pointer'
                              }}
                            >
                              <Ban size={12} />
                              <span>Block</span>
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
      )}
    </div>
  );
};
