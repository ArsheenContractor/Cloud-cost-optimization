import React, { useState, useEffect } from 'react';
import {
  DollarSign,
  AlertTriangle,
  Cloud,
  Clipboard,
  Clock,
  ChevronRight,
  Server,
  Activity,
  ArrowUpRight,
  Sparkles,
  CheckCircle2,
  PieChart as PieChartIcon
} from 'lucide-react';
import { 
  ResponsiveContainer, 
  AreaChart, 
  Area, 
  XAxis, 
  YAxis, 
  Tooltip as RechartsTooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell
} from 'recharts';
import { API_BASE_URL } from '../config';
import { ScheduledExecutionBanner } from '../components/ScheduledExecutionBanner';
import { AnimatedNumber } from '../components/AnimatedNumber';

interface DashboardProps {
  setActiveTab?: (tab: string) => void;
  showToast?: (msg: string, type?: 'success' | 'error' | 'warning') => void;
}



export const Dashboard: React.FC<DashboardProps> = ({ setActiveTab: setParentTab, showToast }) => {
  const [resources, setResources] = useState<any[]>([]);
  const [avgCpuSeries, setAvgCpuSeries] = useState<number[]>([]);
  const [s3Series, setS3Series] = useState<number[]>([]);
  const [lambdaSeries, setLambdaSeries] = useState<number[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [estimatedSavings, setEstimatedSavings] = useState<number>(0);
  const [baselineCost, setBaselineCost] = useState<number>(0);
  const [decisions, setDecisions] = useState<any[]>([]);
  const [pipelineProgress, setPipelineProgress] = useState<any>(null);
  const [activeTab, setActiveTab] = useState<'ec2' | 's3' | 'lambda'>('ec2');
  const [selectedResourceId, setSelectedResourceId] = useState<string>('');
  const [telemetryLoading, setTelemetryLoading] = useState<boolean>(false);
  const [resourceSeries, setResourceSeries] = useState<number[]>([]);
  const [animationKey, setAnimationKey] = useState<number>(() => Date.now());
  const [activeDonutIndex, setActiveDonutIndex] = useState<number | null>(null);

  useEffect(() => { loadDashboardData(); }, []);

  // Auto-select the first resource of the active service tab and trigger animation
  useEffect(() => {
    const serviceResources = resources.filter(r => r.resource_type === activeTab);
    if (serviceResources.length > 0) {
      setSelectedResourceId(serviceResources[0].resource_id);
    } else {
      setSelectedResourceId('');
      setResourceSeries([]);
    }
    setAnimationKey(Date.now());
  }, [activeTab, resources]);

  // Fetch telemetry metrics for selected resource
  useEffect(() => {
    if (!selectedResourceId) {
      setResourceSeries([]);
      return;
    }

    let active = true;
    const fetchTelemetry = async () => {
      setTelemetryLoading(true);
      try {
        const response = await fetch(`${API_BASE_URL}/metrics/${selectedResourceId}?hours=24`);
        if (response.ok) {
          const data = await response.json();
          if (active) {
            let series: number[] = [];
            if (activeTab === 'ec2') {
              series = data.map((m: any) => m.cpu_utilization !== null ? m.cpu_utilization : 0);
            } else if (activeTab === 's3') {
              series = data.map((m: any) => m.bucket_size_bytes !== null ? m.bucket_size_bytes / (1024 * 1024) : 0);
            } else if (activeTab === 'lambda') {
              series = data.map((m: any) => m.invocations !== null ? m.invocations : 0);
            }
            setResourceSeries(series);
            setAnimationKey(Date.now());
          }
        }
      } catch (err) {
        console.error('Failed to fetch telemetry metrics', err);
      } finally {
        if (active) {
          setTelemetryLoading(false);
          setAnimationKey(Date.now());
        }
      }
    };

    fetchTelemetry();
    return () => { active = false; };
  }, [selectedResourceId, activeTab]);

  const loadDashboardData = async () => {
    setLoading(true);
    try {
      const resRes = await fetch(`${API_BASE_URL}/resources`);
      if (resRes.ok) setResources(await resRes.json());

      try {
        const roiRes = await fetch(`${API_BASE_URL}/roi`);
        if (roiRes.ok) {
          const d = await roiRes.json();
          setEstimatedSavings(d.projected_monthly_savings || 0);
          setBaselineCost(d.baseline_monthly_cost || 0);
        }
      } catch (e) { console.error('ROI fetch failed', e); }

      try {
        const decRes = await fetch(`${API_BASE_URL}/decision`);
        if (decRes.ok) {
          setDecisions(await decRes.json());
        } else {
          setDecisions([]);
        }
      } catch (e) {
        console.error('Decision fetch failed', e);
        setDecisions([]);
      }

      try {
        const progRes = await fetch(`${API_BASE_URL}/system/progress`);
        if (progRes.ok) setPipelineProgress(await progRes.json());
      } catch (e) { console.error('Progress fetch failed', e); }

      try {
        const metRes = await fetch(`${API_BASE_URL}/metrics?summary=true&hours=24`);
        if (metRes.ok) {
          const s = await metRes.json();
          setAvgCpuSeries(s.ec2 || []);
          setS3Series(s.s3 || []);
          setLambdaSeries(s.lambda || []);
        }
      } catch (e) { console.error('Metrics fetch failed', e); }


    } catch (err) {
      console.error('Dashboard load error', err);
    } finally {
      setLoading(false);
    }
  };

  // Derived Values
  const activeDecisions = decisions.filter(d => d.is_active);

  const topOpportunities = [...decisions]
    .filter(d => d.is_active && !d.decision.toLowerCase().includes('keep'))
    .sort((a, b) => {
      const savA = a.estimated_monthly_savings || 0;
      const savB = b.estimated_monthly_savings || 0;
      if (savB !== savA) return savB - savA;
      return (b.decision_score || 0) - (a.decision_score || 0);
    })
    .slice(0, 5);

  const avgConfidence = activeDecisions.length > 0
    ? Math.round((activeDecisions.reduce((s, d) => s + (d.confidence_score || 1), 0) / activeDecisions.length) * 100)
    : 0;

  const decisionsNeedingReview = activeDecisions.filter(d => {
    if (d.decision.toLowerCase().includes('keep')) return false;
    const opStatus = (d.operator_status || 'Pending').toLowerCase();
    return opStatus === 'pending';
  });
  const resourcesNeedingReview = Array.from(new Set(decisionsNeedingReview.map(d => d.instance_id))).length;

  const getLastSyncText = () => {
    if (!pipelineProgress?.last_run_timestamp) return 'Last sync: Pending initial run';
    try {
      const diff = Math.round((Date.now() - new Date(pipelineProgress.last_run_timestamp).getTime()) / 60000);
      if (diff < 1) return 'Last sync: Just now';
      if (diff === 1) return 'Last sync: 1 min ago';
      return `Last sync: ${diff} mins ago`;
    } catch { return 'Last sync: Recently'; }
  };

  // Format Recharts Telemetry Data
  const currentSeries = resourceSeries.length > 0 ? resourceSeries : (activeTab === 'ec2' ? avgCpuSeries : activeTab === 's3' ? s3Series : lambdaSeries);
  const chartData = currentSeries.map((val, idx) => {
    const totalPoints = currentSeries.length;
    const hourOffset = Math.round((24 * (totalPoints - 1 - idx)) / Math.max(1, totalPoints - 1));
    const d = new Date();
    d.setHours(d.getHours() - hourOffset);
    return {
      time: d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }),
      value: Math.round(val * 10) / 10
    };
  });

  const getUnit = () => {
    if (activeTab === 'ec2') return '% CPU';
    if (activeTab === 's3') return ' MB';
    return ' invocations';
  };

  if (loading) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '60vh', gap: 16 }}>
        <div className="spinner" />
        <span style={{ color: 'var(--text-muted)', fontSize: 13, fontWeight: 600 }}>Loading Cloud Cost Intelligence Platform…</span>
      </div>
    );
  }

  return (
    <div className="dashboard-content">
      {/* ━━━ SCHEDULED OPTIMIZATION BANNER ━━━ */}
      <ScheduledExecutionBanner showToast={showToast} onCancelled={loadDashboardData} />

      {/* ━━━ ROW 1: 4 KPI CARDS WITH ANIMATED COUNTERS ━━━ */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
        
        {/* Card 1: Cloud Resources */}
        <div 
          className="card-light"
          style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '12px', cursor: 'pointer' }}
          onClick={() => setParentTab && setParentTab('resources')}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                Total Resources
              </span>
              <div style={{ fontSize: '32px', fontWeight: 800, color: 'var(--text-main)', marginTop: '4px', lineHeight: 1 }}>
                <AnimatedNumber value={resources.length} />
              </div>
            </div>
            <div style={{
              width: '42px',
              height: '42px',
              borderRadius: '10px',
              backgroundColor: 'rgba(99, 102, 241, 0.12)',
              color: 'var(--primary)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <Cloud size={20} />
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', fontWeight: 600 }}>
            <span style={{ color: '#6366f1' }}>EC2: {resources.filter(r => r.resource_type === 'ec2').length}</span>
            <span style={{ color: '#cbd5e1' }}>•</span>
            <span style={{ color: '#10b981' }}>S3: {resources.filter(r => r.resource_type === 's3').length}</span>
            <span style={{ color: '#cbd5e1' }}>•</span>
            <span style={{ color: '#8b5cf6' }}>Lambda: {resources.filter(r => r.resource_type === 'lambda').length}</span>
          </div>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '10px', display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', color: 'var(--text-muted)' }}>
            <Clock size={12} />
            <span>{getLastSyncText()}</span>
          </div>
        </div>

        {/* Card 2: Pending Recommendations */}
        <div 
          className="card-light"
          style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '12px', cursor: 'pointer' }}
          onClick={() => setParentTab && setParentTab('decision')}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                Pending Actions
              </span>
              <div style={{ fontSize: '32px', fontWeight: 800, color: 'var(--text-main)', marginTop: '4px', lineHeight: 1 }}>
                <AnimatedNumber value={activeDecisions.length} />
              </div>
            </div>
            <div style={{
              width: '42px',
              height: '42px',
              borderRadius: '10px',
              backgroundColor: 'rgba(139, 92, 246, 0.12)',
              color: '#8b5cf6',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <Clipboard size={20} />
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', fontWeight: 600 }}>
            <span style={{ color: 'var(--danger)' }}>Critical: {activeDecisions.filter(d => d.risk_level?.toLowerCase() === 'high').length}</span>
            <span style={{ color: '#cbd5e1' }}>•</span>
            <span style={{ color: 'var(--warning)' }}>Pending: {activeDecisions.filter(d => (d.operator_status || 'Pending').toLowerCase() === 'pending').length}</span>
          </div>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '10px', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '11px', color: 'var(--primary)', fontWeight: 600 }}>
            <span>Review Decision Queue</span>
            <ArrowUpRight size={12} />
          </div>
        </div>

        {/* Card 3: Potential Monthly Savings */}
        <div 
          className="card-light"
          style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '12px', cursor: 'pointer' }}
          onClick={() => setParentTab && setParentTab('roi')}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                Projected Savings
              </span>
              <div style={{ fontSize: '32px', fontWeight: 800, color: 'var(--success)', marginTop: '4px', lineHeight: 1 }}>
                <AnimatedNumber value={estimatedSavings} prefix="$" decimals={2} suffix="/mo" />
              </div>
            </div>
            <div style={{
              width: '42px',
              height: '42px',
              borderRadius: '10px',
              backgroundColor: 'rgba(16, 185, 129, 0.12)',
              color: 'var(--success)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <DollarSign size={20} />
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--text-muted)' }}>
            <span>Unoptimized Baseline: <strong>${baselineCost.toFixed(2)}/mo</strong></span>
          </div>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '10px', display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', color: 'var(--text-muted)' }}>
            <span>Model Confidence:</span>
            <strong style={{ color: 'var(--success)' }}>{avgConfidence}%</strong>
          </div>
        </div>

        {/* Card 4: Resources Needing Review */}
        <div 
          className="card-light"
          style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '12px', cursor: 'pointer' }}
          onClick={() => setParentTab && setParentTab('governance')}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
                Needs Review
              </span>
              <div style={{ fontSize: '32px', fontWeight: 800, color: resourcesNeedingReview > 0 ? 'var(--warning)' : 'var(--text-main)', marginTop: '4px', lineHeight: 1 }}>
                <AnimatedNumber value={resourcesNeedingReview} />
              </div>
            </div>
            <div style={{
              width: '42px',
              height: '42px',
              borderRadius: '10px',
              backgroundColor: 'rgba(245, 158, 11, 0.12)',
              color: 'var(--warning)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center'
            }}>
              <AlertTriangle size={20} />
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--text-muted)' }}>
            <span>Optimization candidates awaiting operator approval</span>
          </div>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '10px', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '11px', color: 'var(--primary)', fontWeight: 600 }}>
            <span>Inspect Governance Guardrails</span>
            <ArrowUpRight size={12} />
          </div>
        </div>

      </div>

      {/* ━━━ ROW 2: BENTO GRID: TELEMETRY CHART + SERVICE SPEND DONUT ━━━ */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.9fr 1.1fr', gap: '20px', alignItems: 'stretch' }}>
        
        {/* Left Column: Interactive Telemetry Chart (Recharts) */}
        <div className="card-light" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '18px', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <h3 style={{ fontSize: '16px', fontWeight: 800, color: '#0f172a', display: 'flex', alignItems: 'center', gap: '8px', margin: 0 }}>
                <Activity size={18} style={{ color: '#4f46e5' }} />
                <span>Cloud Workload Telemetry (24h Window)</span>
              </h3>
              <p style={{ fontSize: '12px', color: '#64748b', margin: '2px 0 0 0' }}>
                Live CloudWatch utilization curves used for rightsizing & idle detection
              </p>
            </div>

            {/* Service Filter Tabs & Resource Selector */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <div style={{ display: 'flex', backgroundColor: '#f1f5f9', padding: '3px', borderRadius: '8px', border: '1px solid #cbd5e1' }}>
                {(['ec2', 's3', 'lambda'] as const).map((tab) => (
                  <button
                    key={tab}
                    onClick={() => {
                      setActiveTab(tab);
                      setAnimationKey(Date.now());
                    }}
                    style={{
                      padding: '5px 12px',
                      borderRadius: '6px',
                      border: 'none',
                      fontSize: '12px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      backgroundColor: activeTab === tab ? '#ffffff' : 'transparent',
                      color: activeTab === tab ? '#4f46e5' : '#64748b',
                      boxShadow: activeTab === tab ? '0 1px 3px rgba(0,0,0,0.08)' : 'none',
                      transition: 'all 0.15s'
                    }}
                  >
                    {tab.toUpperCase()}
                  </button>
                ))}
              </div>

              {/* Resource Selector Dropdown */}
              <select
                value={selectedResourceId}
                onChange={(e) => {
                  setSelectedResourceId(e.target.value);
                  setAnimationKey(Date.now());
                }}
                style={{ 
                  fontSize: '12px', 
                  padding: '6px 12px',
                  backgroundColor: '#ffffff',
                  border: '1px solid #cbd5e1',
                  borderRadius: '8px',
                  color: '#0f172a',
                  fontWeight: 600,
                  cursor: 'pointer',
                  outline: 'none'
                }}
              >
                {resources
                  .filter(r => r.resource_type === activeTab)
                  .map(r => (
                    <option key={r.resource_id} value={r.resource_id}>
                      {r.resource_name || r.resource_id} ({r.resource_id})
                    </option>
                  ))}
              </select>
            </div>
          </div>

          {/* Recharts Area Chart with Key to replay sweep animation */}
          <div style={{ width: '100%', height: '240px' }}>
            {telemetryLoading ? (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <div className="spinner" />
              </div>
            ) : chartData.length === 0 ? (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#64748b', fontSize: '13px' }}>
                No telemetry data available for this resource.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart key={`area-${animationKey}`} data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="telemetryGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                  <XAxis 
                    dataKey="time" 
                    tick={{ fontSize: 11, fill: '#64748b' }} 
                    axisLine={{ stroke: '#cbd5e1' }}
                    tickLine={false}
                  />
                  <YAxis 
                    tick={{ fontSize: 11, fill: '#64748b' }} 
                    axisLine={false}
                    tickLine={false}
                  />
                  <RechartsTooltip 
                    contentStyle={{ 
                      backgroundColor: '#ffffff', 
                      borderRadius: '8px', 
                      border: '1px solid #cbd5e1',
                      boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
                      fontSize: '12px',
                      fontWeight: 600
                    }}
                    formatter={(val: any) => [`${val}${getUnit()}`, 'Utilization']}
                    labelStyle={{ color: '#475569', fontSize: '11px', marginBottom: '4px' }}
                  />
                  <Area 
                    key={`area-curve-${animationKey}`}
                    type="monotone" 
                    dataKey="value" 
                    stroke="#4f46e5" 
                    strokeWidth={2.5} 
                    fillOpacity={1} 
                    fill="url(#telemetryGrad)"
                    isAnimationActive={true}
                    animationBegin={0}
                    animationDuration={850}
                    animationEasing="ease-out"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Right Column: Workload Capacity Allocation (Donut Chart Option A) */}
        <div className="card-light" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '14px', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <h3 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', display: 'flex', alignItems: 'center', gap: '8px', margin: 0 }}>
                <PieChartIcon size={17} style={{ color: '#4f46e5' }} />
                <span>Workload Capacity Allocation</span>
              </h3>
              <p style={{ fontSize: '11px', color: '#64748b', margin: '2px 0 0 0' }}>
                Compute, storage & serverless capacity distribution
              </p>
            </div>
            <span style={{ fontSize: '11px', fontWeight: 700, color: '#4f46e5', backgroundColor: '#eef2ff', padding: '3px 8px', borderRadius: '6px', border: '1px solid #c7d2fe' }}>
              3 Architecture Tiers
            </span>
          </div>

          {/* Donut Chart with Center Metric */}
          {(() => {
            const ec2Resources = resources.filter(r => r.resource_type === 'ec2');
            const s3Resources = resources.filter(r => r.resource_type === 's3');
            const lambdaResources = resources.filter(r => r.resource_type === 'lambda');
            const ec2Count = ec2Resources.length;
            const s3Count = s3Resources.length;
            const lambdaCount = lambdaResources.length;
            const totalWorkloads = ec2Count + s3Count + lambdaCount;

            const ec2Cost = ec2Resources.reduce((acc, r) => acc + (r.monthly_cost || 0), 0);
            const ec2Vcpus = ec2Resources.reduce((acc, r) => acc + (r.service_metadata?.vcpu || r.service_metadata?.cores || 1), 0);
            const ec2RamGb = ec2Resources.reduce((acc, r) => {
              const ram = r.service_metadata?.ram_gb || (r.service_metadata?.memory_mb ? r.service_metadata.memory_mb / 1024 : 1);
              return acc + ram;
            }, 0);

            const s3SizeBytes = s3Resources.reduce((acc, r) => {
              const size = r.service_metadata?.size_bytes || (r.service_metadata?.total_size_mb ? r.service_metadata.total_size_mb * 1048576 : 0);
              return acc + size;
            }, 0);
            const totalS3Bytes = s3SizeBytes > 0 ? s3SizeBytes : (s3Series.length > 0 ? s3Series[s3Series.length - 1] * 1048576 : 0);
            const s3SizeFormatted = totalS3Bytes >= 1073741824 
              ? `${(totalS3Bytes / 1073741824).toFixed(1)} GB` 
              : `${(totalS3Bytes / 1048576).toFixed(1)} MB`;

            const lambdaMemMb = lambdaResources.reduce((acc, r) => acc + (r.service_metadata?.memory_size || 128), 0);

            const ec2Pct = totalWorkloads > 0 ? Math.round((ec2Count / totalWorkloads) * 100) : 0;
            const s3Pct = totalWorkloads > 0 ? Math.round((s3Count / totalWorkloads) * 100) : 0;
            const lambdaPct = totalWorkloads > 0 ? Math.max(0, 100 - ec2Pct - s3Pct) : 0;

            const donutData = [
              {
                name: 'EC2 Compute',
                shortName: 'EC2 COMPUTE',
                value: ec2Pct,
                pct: `${ec2Pct}%`,
                metric: `${ec2Vcpus} vCPUs`,
                submetric: `${ec2RamGb.toFixed(0)} GB RAM • $${ec2Cost.toFixed(2)}/mo`,
                badge: `${ec2Count} Instances`,
                color: '#4f46e5',
                icon: '🌐'
              },
              {
                name: 'S3 Storage',
                shortName: 'S3 STORAGE',
                value: s3Pct,
                pct: `${s3Pct}%`,
                metric: s3SizeFormatted,
                submetric: `Standard Tier • ${s3Count} Buckets`,
                badge: `${s3Count} Buckets`,
                color: '#06b6d4',
                icon: '🛢️'
              },
              {
                name: 'Lambda Serverless',
                shortName: 'LAMBDA SERVERLESS',
                value: lambdaPct,
                pct: `${lambdaPct}%`,
                metric: `${lambdaMemMb} MB`,
                submetric: `Allocated RAM • ${lambdaCount} Functions`,
                badge: `${lambdaCount} Functions`,
                color: '#10b981',
                icon: 'λ'
              }
            ];

            const activeSlice = activeDonutIndex !== null ? donutData[activeDonutIndex] : null;

            return (
              <>
                <div style={{ position: 'relative', width: '100%', height: '210px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart key={`donut-${animationKey}`}>
                      <Pie
                        data={donutData}
                        cx="50%"
                        cy="50%"
                        innerRadius={68}
                        outerRadius={92}
                        paddingAngle={4}
                        dataKey="value"
                        isAnimationActive={true}
                        animationDuration={850}
                        animationEasing="ease-out"
                        onMouseEnter={(_, index) => setActiveDonutIndex(index)}
                        onMouseLeave={() => setActiveDonutIndex(null)}
                        onClick={(_, index) => setActiveDonutIndex(activeDonutIndex === index ? null : index)}
                      >
                        {donutData.map((entry, index) => (
                          <Cell 
                            key={`cell-${index}`} 
                            fill={entry.color} 
                            stroke={activeDonutIndex === index ? '#0f172a' : '#ffffff'} 
                            strokeWidth={activeDonutIndex === index ? 2.5 : 1.5}
                            style={{ cursor: 'pointer', outline: 'none' }}
                          />
                        ))}
                      </Pie>
                    </PieChart>
                  </ResponsiveContainer>

                  {/* Spacious Center Metric inside Donut Hole */}
                  <div 
                    style={{
                      position: 'absolute',
                      top: '50%',
                      left: '50%',
                      transform: 'translate(-50%, -50%)',
                      textAlign: 'center',
                      pointerEvents: 'none',
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      justifyContent: 'center',
                      maxWidth: '120px',
                      lineHeight: 1.2
                    }}
                  >
                    <span style={{ fontSize: '10px', fontWeight: 800, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                      {activeSlice ? activeSlice.shortName : 'TOTAL ALLOCATION'}
                    </span>
                    <span style={{ fontSize: '20px', fontWeight: 800, color: '#0f172a', margin: '2px 0' }}>
                      {activeSlice ? activeSlice.metric : `${totalWorkloads} Units`}
                    </span>
                    <span style={{ fontSize: '11px', fontWeight: 700, color: activeSlice ? activeSlice.color : '#4f46e5' }}>
                      {activeSlice ? `${activeSlice.pct} of Total` : '3 AWS Services'}
                    </span>
                  </div>
                </div>

                {/* Capacity Allocation Breakdown Cards Below Donut */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {donutData.map((item, idx) => {
                    const isSelected = activeDonutIndex === idx;

                    return (
                      <div 
                        key={item.name}
                        onClick={() => setActiveDonutIndex(isSelected ? null : idx)}
                        onMouseEnter={() => setActiveDonutIndex(idx)}
                        onMouseLeave={() => setActiveDonutIndex(null)}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          padding: '8px 12px',
                          backgroundColor: isSelected ? '#f1f5f9' : '#f8fafc',
                          border: `1px solid ${isSelected ? item.color : '#e2e8f0'}`,
                          borderRadius: '8px',
                          cursor: 'pointer',
                          transition: 'all 0.15s ease'
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                          <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: item.color, flexShrink: 0 }} />
                          <div style={{ display: 'flex', flexDirection: 'column' }}>
                            <span style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a' }}>
                              {item.icon} {item.name}
                            </span>
                            <span style={{ fontSize: '10px', color: '#64748b', fontWeight: 500 }}>
                              {item.submetric}
                            </span>
                          </div>
                        </div>

                        <div style={{ textAlign: 'right', display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
                          <span style={{ fontSize: '12px', fontWeight: 800, color: item.color }}>
                            {item.metric}
                          </span>
                          <span style={{ fontSize: '10px', fontWeight: 700, color: '#64748b' }}>
                            {item.pct}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            );
          })()}
        </div>

      </div>

      {/* ━━━ ROW 3: TOP OPTIMIZATION OPPORTUNITIES ━━━ */}
      <div className="card-light" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h3 style={{ fontSize: '16px', fontWeight: 800, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Sparkles size={18} style={{ color: 'var(--primary)' }} />
              <span>Top Cost Optimization Opportunities</span>
            </h3>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
              Highest ROI remediation actions ranked by multi-factor score
            </p>
          </div>

          <button
            onClick={() => setParentTab && setParentTab('decision')}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              padding: '6px 14px',
              backgroundColor: 'var(--bg-active)',
              color: 'var(--primary)',
              border: '1px solid rgba(99, 102, 241, 0.2)',
              borderRadius: '6px',
              fontSize: '12px',
              fontWeight: 700,
              cursor: 'pointer'
            }}
          >
            <span>View All ({activeDecisions.length})</span>
            <ChevronRight size={14} />
          </button>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {topOpportunities.length === 0 ? (
            <div style={{
              padding: '36px 24px',
              borderRadius: '12px',
              backgroundColor: '#f8fafc',
              border: '1px dashed #cbd5e1',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              textAlign: 'center',
              gap: '12px'
            }}>
              <div style={{
                width: '46px',
                height: '46px',
                borderRadius: '50%',
                backgroundColor: 'rgba(16, 185, 129, 0.12)',
                border: '1px solid rgba(16, 185, 129, 0.25)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#10b981'
              }}>
                <CheckCircle2 size={24} />
              </div>
              <div>
                <h4 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', margin: '0 0 4px 0' }}>
                  All Monitored Workloads Fully Optimized
                </h4>
                <p style={{ fontSize: '12px', color: '#64748b', maxWidth: '460px', margin: 0, lineHeight: 1.5 }}>
                  Every high-impact optimization opportunity for your EC2, S3, and Lambda resources has been reviewed and executed. Continuous telemetry scans remain active.
                </p>
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', justifyContent: 'center', marginTop: '4px' }}>
                <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '6px', backgroundColor: '#ecfdf5', color: '#059669', border: '1px solid #a7f3d0' }}>
                  🛡️ 100% Policy Compliant
                </span>
                <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '6px', backgroundColor: '#eef2ff', color: '#4f46e5', border: '1px solid #c7d2fe' }}>
                  ⚡ Realized Savings Active: +${estimatedSavings.toFixed(2)}/mo
                </span>
                <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '6px', backgroundColor: '#f1f5f9', color: '#475569', border: '1px solid #e2e8f0' }}>
                  ⏱️ Continuous Telemetry Scanning
                </span>
              </div>
            </div>
          ) : (
            topOpportunities.map((op) => (
              <div
                key={op.id}
                onClick={() => setParentTab && setParentTab('decision')}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '14px 18px',
                  backgroundColor: 'var(--bg-hover)',
                  borderRadius: 'var(--radius-md)',
                  border: '1px solid var(--border-subtle)',
                  cursor: 'pointer',
                  transition: 'all 0.15s'
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.borderColor = 'var(--primary)';
                  e.currentTarget.style.backgroundColor = 'var(--bg-active)';
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.borderColor = 'var(--border-subtle)';
                  e.currentTarget.style.backgroundColor = 'var(--bg-hover)';
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
                  <div style={{
                    width: '36px',
                    height: '36px',
                    borderRadius: '8px',
                    backgroundColor: '#ffffff',
                    border: '1px solid var(--border-subtle)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: 'var(--primary)'
                  }}>
                    <Server size={18} />
                  </div>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <span style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-main)' }}>
                        {op.instance_id}
                      </span>
                      <span style={{
                        fontSize: '11px',
                        fontWeight: 700,
                        padding: '2px 8px',
                        borderRadius: '4px',
                        backgroundColor: op.risk_level?.toLowerCase() === 'low' ? 'var(--success-glow)' : 'var(--warning-glow)',
                        color: op.risk_level?.toLowerCase() === 'low' ? 'var(--success)' : 'var(--warning)'
                      }}>
                        {op.risk_level || 'Low'} Risk
                      </span>
                    </div>
                    <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
                      {op.decision} — {op.rationale || 'Reduce cloud expenditure based on telemetry analysis'}
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontSize: '15px', fontWeight: 800, color: 'var(--success)' }}>
                      +${(op.estimated_monthly_savings || 0).toFixed(2)}/mo
                    </div>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                      Score: {(op.decision_score || 0).toFixed(2)}
                    </div>
                  </div>
                  <ChevronRight size={18} style={{ color: 'var(--text-dark)' }} />
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
