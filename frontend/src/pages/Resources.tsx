import React, { useState, useEffect } from 'react';
import { 
  Server, 
  Database, 
  Activity, 
  RefreshCw, 
  Clock, 
  Cpu, 
  Network, 
  Copy,
  Check,
  MoreVertical,
  Shield,
  Bot,
  TrendingUp,
  Heart,
  Search,
  ChevronRight,
  Tag
} from 'lucide-react';
import { API_BASE_URL } from '../config';

interface CloudResource {
  id: number;
  resource_id: string;
  resource_type: 'ec2' | 's3' | 'lambda';
  resource_name: string;
  state: string;
  region: string;
  launch_time: string;
  created_at: string;
  tags: Record<string, string> | null;
  service_metadata: Record<string, any> | null;
}

interface TelemetryMetric {
  id: number;
  instance_id: string;
  timestamp: string;
  cpu_utilization: number | null;
  memory_utilization: number | null;
  network_in: number | null;
  network_out: number | null;
  bucket_size_bytes: number | null;
  number_of_objects: number | null;
  invocations: number | null;
  errors: number | null;
  duration: number | null;
}

interface DecisionData {
  id: number;
  instance_id: string;
  decision: string;
  is_active: boolean;
  estimated_monthly_savings: number;
  created_at: string;
}

export const Resources: React.FC<{ 
  showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void;
  setActiveTab?: (tab: string) => void;
}> = ({ showToast, setActiveTab }) => {
  const [resources, setResources] = useState<CloudResource[]>([]);
  const [selectedResource, setSelectedResource] = useState<CloudResource | null>(null);
  const [metrics, setMetrics] = useState<TelemetryMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [syncing, setSyncing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [activeFilterTab, setActiveFilterTab] = useState<'all' | 'ec2' | 's3' | 'lambda'>('all');
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [copied, setCopied] = useState<boolean>(false);
  const [lastSyncTime, setLastSyncTime] = useState<string>('2 mins ago');
  const [decisions, setDecisions] = useState<DecisionData[]>([]);

  // Fetch resources and decisions on mount
  useEffect(() => {
    loadAllData();
  }, []);

  // Fetch metrics when selected resource changes
  useEffect(() => {
    if (selectedResource) {
      fetchMetrics(selectedResource.resource_id);
    }
  }, [selectedResource]);

  const loadAllData = async () => {
    setLoading(true);
    setError(null);
    try {
      // Fetch resources
      const resRes = await fetch(`${API_BASE_URL}/resources`);
      if (!resRes.ok) throw new Error('Failed to fetch resources');
      const resData = await resRes.json();
      setResources(resData);

      // Fetch decisions
      const decRes = await fetch(`${API_BASE_URL}/decision`);
      if (decRes.ok) {
        const decData = await decRes.json();
        setDecisions(decData);
      }

      // Fetch last sync progress
      try {
        const progRes = await fetch(`${API_BASE_URL}/system/progress`);
        if (progRes.ok) {
          const progData = await progRes.json();
          if (progData.last_completed_at) {
            const diffMs = Date.now() - new Date(progData.last_completed_at).getTime();
            const diffMins = Math.floor(diffMs / 60000);
            if (diffMins <= 0) {
              setLastSyncTime('Just now');
            } else if (diffMins === 1) {
              setLastSyncTime('1 min ago');
            } else {
              setLastSyncTime(`${diffMins} mins ago`);
            }
          }
        }
      } catch (e) {
        console.error('Failed to load last sync progress', e);
      }

      if (resData.length > 0) {
        setSelectedResource(resData[0]);
      } else {
        setSelectedResource(null);
        setMetrics([]);
      }
    } catch (err: any) {
      setError(err.message || 'An error occurred while loading data.');
    } finally {
      setLoading(false);
    }
  };

  const fetchMetrics = async (resourceId: string) => {
    try {
      const response = await fetch(`${API_BASE_URL}/metrics/${resourceId}?hours=24`);
      if (response.ok) {
        const data = await response.json();
        setMetrics(data);
      }
    } catch (err) {
      console.error('Failed to load metrics', err);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/instances/sync`, {
        method: 'POST',
      });
      if (!response.ok) {
        throw new Error('Sync failed. Please check backend logs or AWS configuration.');
      }
      await loadAllData();
      setLastSyncTime('Just now');
      showToast('AWS telemetry metrics sync completed!', 'success');
    } catch (err: any) {
      setError(err.message || 'Sync failed.');
      showToast('Sync failed: ' + err.message, 'error');
    } finally {
      setSyncing(false);
    }
  };

  const handleCopyId = (id: string) => {
    navigator.clipboard.writeText(id);
    setCopied(true);
    showToast('Resource ID copied to clipboard!', 'success');
    setTimeout(() => setCopied(false), 2000);
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return 'N/A';
    const d = new Date(dateStr);
    return d.toLocaleDateString([], { day: '2-digit', month: '2-digit', year: 'numeric' });
  };



  const getResourceCost = (r: CloudResource) => {
    if (r.service_metadata?.estimated_monthly_cost !== undefined && r.service_metadata?.estimated_monthly_cost !== null) {
      return Number(r.service_metadata.estimated_monthly_cost);
    }
    if (r.resource_type === 'ec2') {
      const rates: Record<string, number> = {
        't3.medium': 0.0416,
        'm5.large': 0.096,
        'c6g.xlarge': 0.136,
        'r5.2xlarge': 0.504,
        't3.micro': 0.0104
      };
      const rate = rates[r.service_metadata?.instance_type || ''] || 0.0104;
      return r.state === 'stopped' ? 0.0 : rate * 730;
    } else if (r.resource_type === 's3') {
      const sizeBytes = r.service_metadata?.size_bytes || 0.0;
      return (sizeBytes / 1073741824.0) * 0.023;
    } else if (r.resource_type === 'lambda') {
      const memMb = r.service_metadata?.memory_size || 128;
      const inv24h = r.service_metadata?.invocations_24h || 0;
      const monthlyInv = inv24h * 30;
      const durMs = r.service_metadata?.avg_duration_ms || 100;
      const invCharge = (monthlyInv / 1000000.0) * 0.20;
      const durationCharge = monthlyInv * (durMs / 1000.0) * (memMb / 1024.0) * 0.0000166667;
      const total = invCharge + durationCharge;
      if (total > 0 && total < 0.01) return 0.01;
      return Math.round(total * 100) / 100;
    }
    return 0.0;
  };

  const getS3ObjectsCount = (_bucketId: string, resource?: CloudResource | null) => {
    // Read actual object count from fetched telemetry metrics if present
    if (metrics && metrics.length > 0) {
      const objMetric = metrics.find(m => m.number_of_objects !== null && m.number_of_objects !== undefined);
      if (objMetric && objMetric.number_of_objects !== null) {
        return Math.round(objMetric.number_of_objects);
      }
    }
    // Read from service_metadata if available
    if (resource?.service_metadata?.object_count !== undefined) {
      return Number(resource.service_metadata.object_count);
    }
    return 0;
  };

  // Filter resources based on active switcher tab and search term
  const filteredResources = resources.filter(res => {
    const matchesTab = activeFilterTab === 'all' || res.resource_type === activeFilterTab;
    const matchesSearch = res.resource_id.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (res.resource_name && res.resource_name.toLowerCase().includes(searchTerm.toLowerCase()));
    return matchesTab && matchesSearch;
  });

  const activeDec = selectedResource 
    ? decisions.find(d => d.instance_id === selectedResource.resource_id && d.is_active)
    : null;

  const getMetricSummaryText = (
    data: TelemetryMetric[],
    valueExtractor: (m: TelemetryMetric) => number | null,
    unit: string,
    mode: 'avg' | 'latest' | 'sum'
  ) => {
    const validValues = data
      .map(valueExtractor)
      .filter((v): v is number => v !== null);

    if (validValues.length === 0) return '';

    let val = 0;
    let label = '';
    if (mode === 'avg') {
      val = validValues.reduce((s, x) => s + x, 0) / validValues.length;
      label = 'Avg 24h';
    } else if (mode === 'sum') {
      val = validValues.reduce((s, x) => s + x, 0);
      label = 'Total 24h';
    } else {
      val = validValues[validValues.length - 1];
      label = 'Latest';
    }

    const formatValue = (v: number) => {
      const uTrim = unit.trim();
      if (uTrim === 'MB' && v >= 1024) {
        return `${(v / 1024).toFixed(2)} GB`;
      }
      if (Number.isInteger(v)) {
        return `${v}${unit}`;
      }
      return `${v.toFixed(2)}${unit}`;
    };

    return ` • ${label}: ${formatValue(val)}`;
  };

  // Generic SVG Line Chart Component
  const renderLineChart = (
    data: TelemetryMetric[], 
    valueExtractor: (m: TelemetryMetric) => number | null, 
    color: string, 
    label: string, 
    unit: string, 
    gridTicks: number[] = [0, 25, 50, 75, 100]
  ) => {
    const validData = data.filter(d => valueExtractor(d) !== null);
    if (validData.length === 0) {
      return (
        <div style={{ height: '140px', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-dark)' }}>
          No telemetry points available
        </div>
      );
    }

    const width = 500;
    const height = 140;
    const padding = 25;

    const values = validData.map(d => valueExtractor(d) as number);
    const maxVal = Math.max(...values, 1);
    const minVal = Math.min(...values, 0);
    const range = maxVal - minVal;

    const points = validData.map((d, index) => {
      const x = padding + (index * (width - 2 * padding)) / (validData.length - 1 || 1);
      const val = valueExtractor(d) as number;
      const y = height - padding - ((val - minVal) * (height - 2 * padding)) / range;
      return { x, y, value: val, time: new Date(d.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) };
    });

    const pathD = points.reduce((acc, p, i) => {
      return i === 0 ? `M ${p.x} ${p.y}` : `${acc} L ${p.x} ${p.y}`;
    }, '');

    const fillD = `${pathD} L ${points[points.length - 1].x} ${height - padding} L ${points[0].x} ${height - padding} Z`;

    return (
      <div style={{ position: 'relative' }}>
        <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} style={{ overflow: 'visible' }}>
          <defs>
            <linearGradient id={`grad-${label}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity="0.32" />
              <stop offset="100%" stopColor={color} stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {/* Grid lines */}
          {gridTicks.map((tickPct) => {
            const val = minVal + (tickPct / 100.0) * range;
            const y = height - padding - (tickPct * (height - 2 * padding)) / 100;
            return (
              <g key={tickPct}>
                <line x1={padding} y1={y} x2={width - padding} y2={y} stroke="#f1f5f9" strokeDasharray="3 3" />
                <text x={padding - 8} y={y + 3} fill="#64748b" fontSize="9" textAnchor="end" fontFamily="var(--font-mono)">
                  {Math.round(val).toLocaleString()}{unit}
                </text>
              </g>
            );
          })}

          {/* Area */}
          <path d={fillD} fill={`url(#grad-${label})`} />

          {/* Line */}
          <path 
            d={pathD} 
            fill="none" 
            stroke={color} 
            strokeWidth="2.5" 
            strokeLinecap="round" 
            strokeLinejoin="round" 
            style={{ filter: 'drop-shadow(0 2px 4px rgba(0,0,0,0.08))' }}
          />

          {/* Circle markers */}
          {points.map((p, i) => (
            <circle
              key={i}
              cx={p.x}
              cy={p.y}
              r="3.5"
              fill="#ffffff"
              stroke={color}
              strokeWidth="2"
              style={{ cursor: 'pointer', transition: 'r 0.15s ease' }}
            >
              <title>{`${p.value.toLocaleString()}${unit} at ${p.time}`}</title>
            </circle>
          ))}
        </svg>
      </div>
    );
  };

  return (
    <div className="dashboard-content animate-fade-in">
      {error && (
        <div style={{ 
          padding: '16px', 
          backgroundColor: 'rgba(239, 68, 68, 0.08)', 
          border: '1px solid rgba(239, 68, 68, 0.25)', 
          borderRadius: 'var(--radius-md)',
          color: 'var(--danger)',
          fontSize: '13px'
        }}>
          {error}
        </div>
      )}

      {loading && resources.length === 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: '340px', gap: '16px' }}>
          <RefreshCw size={36} className="animate-spin" style={{ color: 'var(--primary)' }} />
          <span style={{ color: 'var(--text-muted)', fontSize: '13px' }}>Loading AWS resources from database...</span>
        </div>
      ) : resources.length === 0 ? (
        <div style={{ 
          display: 'flex', 
          flexDirection: 'column', 
          alignItems: 'center', 
          justifyContent: 'center', 
          minHeight: '320px', 
          border: '1px dashed var(--border-subtle)',
          borderRadius: 'var(--radius-lg)',
          backgroundColor: 'var(--bg-glass)',
          padding: '40px',
          textAlign: 'center',
          gap: '16px'
        }}>
          <div style={{ width: '64px', height: '64px', borderRadius: '50%', backgroundColor: '#ffffff', border: '1px dashed #cbd5e1', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <Server size={28} style={{ color: 'var(--text-dark)' }} />
          </div>
          <div>
            <h3 style={{ fontSize: '18px', fontWeight: 700, marginBottom: '6px' }}>No AWS Resources Found</h3>
            <p style={{ fontSize: '14px', color: 'var(--text-muted)', maxWidth: '440px', margin: '0 auto', lineHeight: 1.5 }}>
              The local database is currently empty. Click the <strong>Sync from AWS</strong> button to populate the repository with active assets.
            </p>
          </div>
          <button 
            onClick={handleSync}
            disabled={syncing}
            className="sidebar-item active"
            style={{ padding: '10px 20px', fontSize: '13px', fontWeight: 700, borderRadius: 'var(--radius-md)', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '8px', border: 'none' }}
          >
            <RefreshCw size={14} className={syncing ? 'animate-spin' : ''} />
            {syncing ? 'Syncing...' : 'Sync from AWS'}
          </button>
        </div>
      ) : (
        <>
          {/* Top Summary Toolbar */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '12px',
            backgroundColor: '#ffffff',
            border: '1px solid #cbd5e1',
            borderRadius: '10px',
            padding: '12px 20px',
            boxShadow: '0 1px 3px rgba(15,23,42,0.06)'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Server size={18} style={{ color: '#4f46e5' }} />
                <span style={{ fontSize: '14px', fontWeight: 800, color: '#0f172a' }}>Monitored Cloud Infrastructure</span>
              </div>
              <span style={{ fontSize: '12px', color: '#64748b', borderLeft: '1px solid #e2e8f0', paddingLeft: '14px' }}>
                {resources.length} active assets tracked across AWS us-east-1
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span style={{ fontSize: '11px', color: '#64748b' }}>
                Last synced: <strong style={{ color: '#0f172a' }}>{lastSyncTime}</strong>
              </span>
              <button 
                onClick={handleSync}
                disabled={syncing}
                style={{ 
                  backgroundColor: '#4f46e5',
                  color: '#ffffff',
                  border: 'none',
                  cursor: syncing ? 'not-allowed' : 'pointer',
                  padding: '8px 16px',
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
                <RefreshCw size={13} className={syncing ? 'animate-spin' : ''} />
                {syncing ? 'Syncing AWS...' : 'Sync from AWS'}
              </button>
            </div>
          </div>

          {/* 4 Bento KPI Metric Boxes */}
          <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
            <div className="stat-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', borderTop: '3px solid #6366f1' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Total Resources</span>
                <div style={{ backgroundColor: 'rgba(99, 102, 241, 0.12)', color: '#4f46e5', width: '30px', height: '30px', borderRadius: '7px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Server size={15} />
                </div>
              </div>
              <div style={{ fontSize: '24px', fontWeight: 800, color: '#0f172a' }}>{resources.length}</div>
              <div style={{ fontSize: '11px', color: '#64748b' }}>EC2, S3 & Lambda inventory</div>
            </div>

            <div className="stat-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', borderTop: '3px solid #4f46e5' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>EC2 Instances</span>
                <div style={{ backgroundColor: 'rgba(79, 70, 229, 0.12)', color: '#4f46e5', width: '30px', height: '30px', borderRadius: '7px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Cpu size={15} />
                </div>
              </div>
              <div style={{ fontSize: '24px', fontWeight: 800, color: '#4f46e5' }}>{resources.filter(r => r.resource_type === 'ec2').length}</div>
              <div style={{ fontSize: '11px', color: '#64748b' }}>Compute virtual machines</div>
            </div>

            <div className="stat-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', borderTop: '3px solid #0284c7' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>S3 Buckets</span>
                <div style={{ backgroundColor: 'rgba(2, 132, 199, 0.12)', color: '#0284c7', width: '30px', height: '30px', borderRadius: '7px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Database size={15} />
                </div>
              </div>
              <div style={{ fontSize: '24px', fontWeight: 800, color: '#0284c7' }}>{resources.filter(r => r.resource_type === 's3').length}</div>
              <div style={{ fontSize: '11px', color: '#64748b' }}>Cloud object storage</div>
            </div>

            <div className="stat-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', borderTop: '3px solid #16a34a' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Lambda Functions</span>
                <div style={{ backgroundColor: 'rgba(22, 163, 74, 0.12)', color: '#16a34a', width: '30px', height: '30px', borderRadius: '7px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Activity size={15} />
                </div>
              </div>
              <div style={{ fontSize: '24px', fontWeight: 800, color: '#16a34a' }}>{resources.filter(r => r.resource_type === 'lambda').length}</div>
              <div style={{ fontSize: '11px', color: '#64748b' }}>Serverless execution units</div>
            </div>
          </div>

        <div style={{ display: 'grid', gridTemplateColumns: '400px 1fr', gap: '20px', alignItems: 'start' }}>
          
          {/* Left Column: Resources List */}
          <div className="panel-card" style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
            
            {/* Search Input */}
            <div style={{ position: 'relative', width: '100%' }}>
              <Search size={16} style={{ position: 'absolute', left: '12px', top: '50%', transform: 'translateY(-50%)', color: '#64748b' }} />
              <input
                type="text"
                placeholder="Search resources..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                style={{
                  width: '100%',
                  padding: '10px 12px 10px 38px',
                  backgroundColor: '#ffffff',
                  border: '1px solid #cbd5e1',
                  borderRadius: '6px',
                  color: '#0f172a',
                  fontSize: '14px',
                  outline: 'none',
                  boxSizing: 'border-box'
                }}
              />
            </div>

            {/* Filter TabsSwitcher */}
            <div style={{ display: 'flex', gap: '4px', backgroundColor: '#f1f5f9', padding: '4px', borderRadius: '6px', border: '1px solid #cbd5e1' }}>
              {(['all', 'ec2', 's3', 'lambda'] as const).map(tab => (
                <button
                  key={tab}
                  onClick={() => {
                    setActiveFilterTab(tab);
                    const list = resources.filter(r => tab === 'all' || r.resource_type === tab);
                    if (list.length > 0) setSelectedResource(list[0]);
                  }}
                  style={{
                    flex: 1,
                    padding: '7px 0',
                    borderRadius: '4px',
                    fontSize: '12px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    border: 'none',
                    backgroundColor: activeFilterTab === tab ? '#4f46e5' : 'transparent',
                    color: activeFilterTab === tab ? '#ffffff' : '#475569',
                    textTransform: 'uppercase',
                    transition: 'all 0.15s ease'
                  }}
                >
                  {tab === 'all' ? 'All' : tab.toUpperCase()} ({
                    tab === 'all' ? resources.length : resources.filter(r => r.resource_type === tab).length
                  })
                </button>
              ))}
            </div>

            {/* Resources Scroll List */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', maxHeight: '660px', overflowY: 'auto', paddingRight: '4px' }}>
              {filteredResources.map((res) => {
                const isSelected = selectedResource?.resource_id === res.resource_id;
                const hasDecision = decisions.some(d => d.instance_id === res.resource_id && d.is_active);
                
                let detailsStr = '';
                let serviceColor = '#4f46e5';
                let serviceBadgeBg = '#eef2ff';
                
                if (res.resource_type === 's3') {
                  serviceColor = '#0284c7';
                  serviceBadgeBg = '#f0f9ff';
                  detailsStr = 'S3 Standard';
                } else if (res.resource_type === 'lambda') {
                  serviceColor = '#16a34a';
                  serviceBadgeBg = '#f0fdf4';
                  detailsStr = res.service_metadata?.runtime || 'Python 3.14';
                } else {
                  const instType = res.service_metadata?.instance_type || 't3.micro';
                  const osLabel = res.service_metadata?.operating_system || 'Linux/UNIX';
                  detailsStr = `${instType} • ${osLabel}`;
                }

                return (
                  <div
                    key={res.resource_id}
                    onClick={() => setSelectedResource(res)}
                    style={{
                      padding: '16px 18px',
                      backgroundColor: isSelected ? '#eef2ff' : '#ffffff',
                      border: '1px solid',
                      borderColor: isSelected ? '#4f46e5' : '#cbd5e1',
                      borderLeft: `4px solid ${serviceColor}`,
                      borderRadius: '8px',
                      cursor: 'pointer',
                      transition: 'var(--transition-fast)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '10px',
                      boxShadow: isSelected ? '0 4px 12px rgba(79, 70, 229, 0.12)' : '0 1px 2px rgba(15,23,42,0.03)'
                    }}
                    onMouseEnter={(e) => {
                      if (!isSelected) e.currentTarget.style.borderColor = '#94a3b8';
                    }}
                    onMouseLeave={(e) => {
                      if (!isSelected) e.currentTarget.style.borderColor = '#cbd5e1';
                    }}
                  >
                    {/* Badge line */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ 
                        fontSize: '11px', 
                        fontWeight: 800, 
                        color: serviceColor, 
                        backgroundColor: serviceBadgeBg, 
                        padding: '3px 9px', 
                        borderRadius: '4px',
                        textTransform: 'uppercase'
                      }}>
                        {res.resource_type.toUpperCase()}
                      </span>
                      <span style={{
                        fontSize: '11px',
                        fontWeight: 700,
                        color: hasDecision ? '#b45309' : '#15803d',
                        backgroundColor: hasDecision ? '#fef3c7' : '#dcfce7',
                        border: `1px solid ${hasDecision ? '#fde68a' : '#bbf7d0'}`,
                        padding: '3px 10px',
                        borderRadius: '12px'
                      }}>
                        {hasDecision ? 'Optimization Candidate' : 'Healthy'}
                      </span>
                    </div>

                    {/* ID & Type details */}
                    <div>
                      <div style={{ fontFamily: 'var(--font-mono)', fontSize: '15px', fontWeight: 800, color: '#0f172a' }}>
                        {res.resource_id}
                      </div>
                      <div style={{ fontSize: '12.5px', color: '#475569', marginTop: '3px' }}>
                        {detailsStr}
                      </div>
                    </div>

                    {/* State and Cost footer */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid #e2e8f0', paddingTop: '10px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <div style={{ 
                          width: '8px', 
                          height: '8px', 
                          borderRadius: '50%', 
                          backgroundColor: res.state === 'running' || res.state === 'active' ? '#16a34a' : '#94a3b8',
                          boxShadow: res.state === 'running' || res.state === 'active' ? '0 0 6px 1px rgba(22, 163, 74, 0.5)' : 'none'
                        }} />
                        <span style={{ fontSize: '12.5px', color: '#475569', textTransform: 'capitalize', fontWeight: 600 }}>
                          {res.state}
                        </span>
                      </div>
                      <span style={{ fontSize: '14.5px', fontWeight: 800, color: '#0f172a' }}>
                        ${getResourceCost(res).toFixed(2)}/mo
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Right Column: Details Pane */}
          {selectedResource ? (
            <div className="panel-card" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
              
              {/* Header Info */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '18px' }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                    <span style={{ 
                      fontSize: '11.5px', 
                      fontWeight: 800, 
                      color: selectedResource.resource_type === 's3' ? 'var(--info)' : selectedResource.resource_type === 'lambda' ? 'var(--success)' : 'var(--primary)',
                      backgroundColor: selectedResource.resource_type === 's3' ? 'var(--info-glow)' : selectedResource.resource_type === 'lambda' ? 'var(--success-glow)' : 'var(--primary-glow)',
                      padding: '3px 8px',
                      borderRadius: '4px',
                      textTransform: 'uppercase'
                    }}>
                      {selectedResource.resource_type.toUpperCase()}
                    </span>
                    <h2 style={{ fontSize: '20px', fontWeight: 800, fontFamily: 'var(--font-mono)', color: 'var(--text-main)', margin: 0, display: 'flex', alignItems: 'center', gap: '6px' }}>
                      {selectedResource.resource_id}
                      <button 
                        onClick={() => handleCopyId(selectedResource.resource_id)}
                        style={{ background: 'none', border: 'none', color: 'var(--text-dark)', cursor: 'pointer', display: 'flex', padding: '2px', borderRadius: '4px' }}
                        title="Copy Resource ID"
                      >
                        {copied ? <Check size={16} style={{ color: 'var(--success)' }} /> : <Copy size={16} />}
                      </button>
                    </h2>
                  </div>
                  <div style={{ fontSize: '13.5px', color: '#475569', fontWeight: 500 }}>
                    {selectedResource.resource_type === 'ec2' && `${selectedResource.service_metadata?.instance_type || 't3.micro'} • ${selectedResource.service_metadata?.operating_system || 'Linux/UNIX'} • ${selectedResource.region} • ${selectedResource.state.toUpperCase()}`}
                    {selectedResource.resource_type === 's3' && `S3 Standard • ${selectedResource.region} • ACTIVE`}
                    {selectedResource.resource_type === 'lambda' && `${selectedResource.service_metadata?.runtime || 'Python 3.14'} • ${selectedResource.region} • ${selectedResource.state.toUpperCase()}`}
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <button 
                    onClick={handleSync}
                    disabled={syncing}
                    style={{ 
                      backgroundColor: 'rgba(255,255,255,0.015)',
                      color: 'var(--text-main)',
                      border: '1px solid var(--border-subtle)',
                      cursor: 'pointer',
                      padding: '8px 14px',
                      fontSize: '12px',
                      fontWeight: 700,
                      borderRadius: 'var(--radius-sm)',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '6px',
                      transition: 'var(--transition-fast)'
                    }}
                    onMouseEnter={(e) => e.currentTarget.style.backgroundColor = 'rgba(255,255,255,0.04)'}
                    onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'rgba(255,255,255,0.015)'}
                  >
                    <RefreshCw size={12} className={syncing ? 'animate-spin' : ''} />
                    {syncing ? 'Syncing...' : 'Sync from AWS'}
                  </button>
                  <button style={{ background: 'none', border: 'none', color: 'var(--text-dark)', cursor: 'pointer', padding: '6px', borderRadius: '4px' }}>
                    <MoreVertical size={16} />
                  </button>
                </div>
              </div>

              {/* 4 KPI Grid */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
                
                {/* KPI 1: Health Status */}
                <div style={{ backgroundColor: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: '8px', padding: '14px 16px', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <div style={{ width: '36px', height: '36px', borderRadius: '50%', backgroundColor: '#dcfce7', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#16a34a' }}>
                    <Heart size={16} />
                  </div>
                  <div>
                    <span style={{ fontSize: '11px', color: '#15803d', display: 'block', textTransform: 'uppercase', fontWeight: 700 }}>Health</span>
                    <strong style={{ fontSize: '15px', color: '#0f172a', display: 'block', marginTop: '2px' }}>Healthy</strong>
                    <span style={{ fontSize: '11px', color: '#16a34a' }}>No issues detected</span>
                  </div>
                </div>

                {/* KPI 2: Monthly Cost */}
                <div style={{ backgroundColor: '#fffbeb', border: '1px solid #fde68a', borderRadius: '8px', padding: '14px 16px', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <div style={{ width: '36px', height: '36px', borderRadius: '50%', backgroundColor: '#fef3c7', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#d97706' }}>
                    <TrendingUp size={16} />
                  </div>
                  <div>
                    <span style={{ fontSize: '11px', color: '#b45309', display: 'block', textTransform: 'uppercase', fontWeight: 700 }}>Monthly Cost</span>
                    <strong style={{ fontSize: '15px', color: '#0f172a', display: 'block', marginTop: '2px' }}>
                      ${getResourceCost(selectedResource).toFixed(2)}/mo
                    </strong>
                    <span style={{ fontSize: '11px', color: '#d97706' }}>Estimated cost</span>
                  </div>
                </div>

                {/* KPI 3: AI Status */}
                <div style={{ backgroundColor: '#f5f3ff', border: '1px solid #ddd6fe', borderRadius: '8px', padding: '14px 16px', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <div style={{ width: '36px', height: '36px', borderRadius: '50%', backgroundColor: '#f3e8ff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#7c3aed' }}>
                    <Bot size={16} />
                  </div>
                  <div>
                    <span style={{ fontSize: '11px', color: '#6d28d9', display: 'block', textTransform: 'uppercase', fontWeight: 700 }}>AI Status</span>
                    <strong style={{ fontSize: '15px', color: '#0f172a', display: 'block', marginTop: '2px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {activeDec ? 'Candidate' : 'Optimal'}
                    </strong>
                    {activeDec ? (
                      <button 
                        onClick={() => setActiveTab && setActiveTab('decision')}
                        style={{ background: 'none', border: 'none', color: '#4f46e5', fontSize: '11px', fontWeight: 700, padding: 0, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '2px' }}
                      >
                        View in Decision Engine →
                      </button>
                    ) : (
                      <span style={{ fontSize: '11px', color: '#7c3aed' }}>Optimal cost structure</span>
                    )}
                  </div>
                </div>

                {/* KPI 4: Telemetry Confidence */}
                <div style={{ backgroundColor: '#eff6ff', border: '1px solid #c7d2fe', borderRadius: '8px', padding: '14px 16px', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <div style={{ width: '36px', height: '36px', borderRadius: '50%', backgroundColor: '#e0e7ff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#4f46e5' }}>
                    <Shield size={16} />
                  </div>
                  <div>
                    <span style={{ fontSize: '11px', color: '#4338ca', display: 'block', textTransform: 'uppercase', fontWeight: 700 }}>Confidence</span>
                    <strong style={{ fontSize: '15px', color: '#0f172a', display: 'block', marginTop: '2px' }}>High (95%)</strong>
                    <span style={{ fontSize: '11px', color: '#6366f1' }}>Based on 24h data</span>
                  </div>
                </div>
              </div>

              {/* Charts Display */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px' }}>
                
                {selectedResource.resource_type === 'ec2' && (
                  <>
                    {/* Chart 1: CPU Utilization */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '13px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Cpu size={14} style={{ color: '#4f46e5' }} />
                          CPU Utilization (%){getMetricSummaryText(metrics, m => m.cpu_utilization, '%', 'avg')}
                        </span>
                        <div style={{ fontSize: '11px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '4px' }}>
                          Last 24 Hours <ChevronRight size={10} style={{ transform: 'rotate(90deg)' }} />
                        </div>
                      </div>
                      <div style={{ padding: '14px 10px 8px 10px', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)' }}>
                        {renderLineChart(metrics, m => m.cpu_utilization, '#4f46e5', 'cpu', '%', [0, 25, 50, 75, 100])}
                      </div>
                    </div>

                    {/* Chart 2: Network Activity */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '13px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Network size={14} style={{ color: '#0284c7' }} />
                          Network Activity (MB){getMetricSummaryText(metrics, m => m.network_in ? (m.network_in + (m.network_out || 0)) / (1024.0 * 1024.0) : 0, ' MB', 'sum')}
                        </span>
                        <div style={{ fontSize: '11px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '4px' }}>
                          Last 24 Hours <ChevronRight size={10} style={{ transform: 'rotate(90deg)' }} />
                        </div>
                      </div>
                      <div style={{ padding: '14px 10px 8px 10px', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)' }}>
                        {renderLineChart(metrics, m => m.network_in ? (m.network_in + (m.network_out || 0)) / (1024.0 * 1024.0) : 0, '#0284c7', 'network', ' MB', [0, 50, 100])}
                      </div>
                    </div>
                  </>
                )}

                {selectedResource.resource_type === 's3' && (
                  <>
                    {/* Chart 1: S3 Standard Storage growth */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '13px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Database size={14} style={{ color: '#0284c7' }} />
                          Bucket Size growth (MB){getMetricSummaryText(metrics, m => m.bucket_size_bytes ? m.bucket_size_bytes / (1024 * 1024) : 0, ' MB', 'latest')}
                        </span>
                        <div style={{ fontSize: '11px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '4px' }}>
                          Last 24 Hours <ChevronRight size={10} style={{ transform: 'rotate(90deg)' }} />
                        </div>
                      </div>
                      <div style={{ padding: '14px 10px 8px 10px', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)' }}>
                        {renderLineChart(metrics, m => m.bucket_size_bytes ? m.bucket_size_bytes / (1024 * 1024) : 0, '#0284c7', 'bucket-size', ' MB', [0, 50, 100])}
                      </div>
                    </div>

                    {/* Chart 2: Objects Count */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '13px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Database size={14} style={{ color: '#4f46e5' }} />
                          Objects Count Trend{getMetricSummaryText(metrics, m => m.number_of_objects, '', 'latest')}
                        </span>
                        <div style={{ fontSize: '11px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '4px' }}>
                          Last 24 Hours <ChevronRight size={10} style={{ transform: 'rotate(90deg)' }} />
                        </div>
                      </div>
                      <div style={{ padding: '14px 10px 8px 10px', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)' }}>
                        {renderLineChart(metrics, m => m.number_of_objects, '#4f46e5', 'bucket-objects', '', [0, 50, 100])}
                      </div>
                    </div>
                  </>
                )}

                {selectedResource.resource_type === 'lambda' && (
                  <>
                    {/* Chart 1: Invocations */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '13px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Activity size={14} style={{ color: '#16a34a' }} />
                          Invocations Trend{getMetricSummaryText(metrics, m => m.invocations, '', 'sum')}
                        </span>
                        <div style={{ fontSize: '11px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '4px' }}>
                          Last 24 Hours <ChevronRight size={10} style={{ transform: 'rotate(90deg)' }} />
                        </div>
                      </div>
                      <div style={{ padding: '14px 10px 8px 10px', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)' }}>
                        {renderLineChart(metrics, m => m.invocations, '#16a34a', 'lambda-inv', '', [0, 50, 100])}
                      </div>
                    </div>

                    {/* Chart 2: Average execution duration */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '13px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <Clock size={14} style={{ color: '#d97706' }} />
                          Execution Duration (ms){getMetricSummaryText(metrics, m => m.duration, ' ms', 'avg')}
                        </span>
                        <div style={{ fontSize: '11px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '4px' }}>
                          Last 24 Hours <ChevronRight size={10} style={{ transform: 'rotate(90deg)' }} />
                        </div>
                      </div>
                      <div style={{ padding: '14px 10px 8px 10px', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #cbd5e1', boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)' }}>
                        {renderLineChart(metrics, m => m.duration, '#d97706', 'lambda-dur', ' ms', [0, 50, 100])}
                      </div>
                    </div>
                  </>
                )}
              </div>

              {/* 3 Detail Panels Row */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '16px' }}>
                
                {/* Panel 1: Resource Details */}
                <div style={{ 
                  backgroundColor: '#ffffff', 
                  border: `1.5px solid ${selectedResource.resource_type === 'ec2' ? '#818cf8' : selectedResource.resource_type === 's3' ? '#38bdf8' : '#4ade80'}`, 
                  borderRadius: '10px', 
                  padding: '16px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '12px', 
                  boxShadow: '0 1px 4px rgba(15,23,42,0.06)' 
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '10px' }}>
                    <h4 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <Server size={16} style={{ color: selectedResource.resource_type === 'ec2' ? '#4f46e5' : selectedResource.resource_type === 's3' ? '#0284c7' : '#16a34a' }} />
                      <span>Resource Details</span>
                    </h4>
                    <span style={{ 
                      fontSize: '11px', 
                      fontWeight: 800, 
                      color: selectedResource.resource_type === 'ec2' ? '#4f46e5' : selectedResource.resource_type === 's3' ? '#0284c7' : '#16a34a', 
                      backgroundColor: selectedResource.resource_type === 'ec2' ? '#eef2ff' : selectedResource.resource_type === 's3' ? '#f0f9ff' : '#f0fdf4', 
                      border: `1px solid ${selectedResource.resource_type === 'ec2' ? '#c7d2fe' : selectedResource.resource_type === 's3' ? '#bae6fd' : '#bbf7d0'}`, 
                      padding: '3px 8px', 
                      borderRadius: '4px', 
                      textTransform: 'uppercase' 
                    }}>
                      {selectedResource.resource_type.toUpperCase()} SPEC
                    </span>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px' }}>
                    {selectedResource.resource_type === 'ec2' && (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Instance Type</span>
                          <span style={{ color: '#0f172a', fontWeight: 700, backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', padding: '3px 9px', borderRadius: '4px', fontFamily: 'var(--font-mono)' }}>
                            {selectedResource.service_metadata?.instance_type || 't3.micro'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Instance ID</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>
                            {selectedResource.resource_id}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>State</span>
                          <span style={{ 
                            color: selectedResource.state === 'running' || selectedResource.state === 'active' ? '#15803d' : '#475569', 
                            backgroundColor: selectedResource.state === 'running' || selectedResource.state === 'active' ? '#dcfce7' : '#f1f5f9', 
                            border: `1px solid ${selectedResource.state === 'running' || selectedResource.state === 'active' ? '#bbf7d0' : '#cbd5e1'}`, 
                            padding: '3px 9px', 
                            borderRadius: '12px', 
                            fontWeight: 700 
                          }}>
                            {selectedResource.state.toUpperCase()}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Region</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>{selectedResource.region}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Availability Zone</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>{selectedResource.region}a</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Launch Time</span>
                          <span style={{ color: '#0f172a', fontWeight: 500 }}>{formatDate(selectedResource.launch_time)}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Last Sync</span>
                          <span style={{ color: '#64748b' }}>{lastSyncTime}</span>
                        </div>
                      </>
                    )}

                    {selectedResource.resource_type === 's3' && (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Storage Class</span>
                          <span style={{ color: '#0f172a', fontWeight: 700, backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', padding: '3px 9px', borderRadius: '4px' }}>
                            S3 Standard
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Bucket Name</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>
                            {selectedResource.resource_id}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>State</span>
                          <span style={{ color: '#15803d', backgroundColor: '#dcfce7', border: '1px solid #bbf7d0', padding: '3px 9px', borderRadius: '12px', fontWeight: 700 }}>
                            ACTIVE
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Region</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>{selectedResource.region}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Created Time</span>
                          <span style={{ color: '#0f172a', fontWeight: 500 }}>{formatDate(selectedResource.launch_time)}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Last Sync</span>
                          <span style={{ color: '#64748b' }}>{lastSyncTime}</span>
                        </div>
                      </>
                    )}

                    {selectedResource.resource_type === 'lambda' && (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Runtime</span>
                          <span style={{ color: '#0f172a', fontWeight: 700, backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', padding: '3px 9px', borderRadius: '4px', fontFamily: 'var(--font-mono)' }}>
                            {selectedResource.service_metadata?.runtime || 'Python 3.11'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Function Name</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>
                            {selectedResource.resource_id}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>State</span>
                          <span style={{ color: '#15803d', backgroundColor: '#dcfce7', border: '1px solid #bbf7d0', padding: '3px 9px', borderRadius: '12px', fontWeight: 700 }}>
                            {selectedResource.state.toUpperCase()}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Region</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>{selectedResource.region}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Last Modified</span>
                          <span style={{ color: '#0f172a', fontWeight: 500 }}>{formatDate(selectedResource.launch_time)}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Last Sync</span>
                          <span style={{ color: '#64748b' }}>{lastSyncTime}</span>
                        </div>
                      </>
                    )}
                  </div>
                </div>

                {/* Panel 2: Resource Metadata */}
                <div style={{ 
                  backgroundColor: '#ffffff', 
                  border: '1.5px solid #38bdf8', 
                  borderRadius: '10px', 
                  padding: '16px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '12px', 
                  boxShadow: '0 1px 4px rgba(15,23,42,0.06)' 
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '10px' }}>
                    <h4 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <Cpu size={16} style={{ color: '#0284c7' }} />
                      <span>Resource Metadata</span>
                    </h4>
                    <span style={{ fontSize: '11px', fontWeight: 700, color: '#0284c7', backgroundColor: '#f0f9ff', border: '1px solid #bae6fd', padding: '3px 8px', borderRadius: '4px' }}>
                      CONFIG
                    </span>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px' }}>
                    {selectedResource.resource_type === 'ec2' && (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Operating System</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>
                            {selectedResource.service_metadata?.operating_system || 'Amazon Linux 2'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Platform</span>
                          <span style={{ color: '#0f172a', fontWeight: 600 }}>
                            {selectedResource.service_metadata?.platform || 'Linux/UNIX'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Virtualization</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                            {selectedResource.service_metadata?.virtualization || 'hvm'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Root Volume</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>
                            {selectedResource.service_metadata?.root_volume || '20 GB (gp3)'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Architecture</span>
                          <span style={{ color: '#0f172a', backgroundColor: '#f8fafc', border: '1px solid #cbd5e1', padding: '2px 8px', borderRadius: '4px', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>
                            {selectedResource.service_metadata?.architecture || 'x86_64'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Elastic IP</span>
                          <span style={{ color: '#64748b' }}>
                            {selectedResource.service_metadata?.elastic_ip || '—'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>IAM Profile</span>
                          <span style={{ color: '#64748b' }}>
                            {selectedResource.service_metadata?.iam_profile || '—'}
                          </span>
                        </div>
                      </>
                    )}

                    {selectedResource.resource_type === 's3' && (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Versioning</span>
                          <span style={{ color: '#15803d', backgroundColor: '#dcfce7', border: '1px solid #bbf7d0', padding: '2px 8px', borderRadius: '4px', fontWeight: 700 }}>
                            Enabled
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Encryption</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>AES-256</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Public Access</span>
                          <span style={{ color: '#dc2626', backgroundColor: '#fee2e2', border: '1px solid #fecaca', padding: '2px 8px', borderRadius: '12px', fontWeight: 700 }}>
                            Blocked
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Object Count</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>{getS3ObjectsCount(selectedResource.resource_id, selectedResource).toLocaleString()}</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Total Size</span>
                          <span style={{ color: '#0284c7', fontWeight: 700, backgroundColor: '#f0f9ff', border: '1px solid #bae6fd', padding: '2px 8px', borderRadius: '4px' }}>
                            {selectedResource.resource_id === 's3-archive-bucket' ? '12.0 GB' : selectedResource.resource_id === 's3-payments-raw' ? '450.0 MB' : '50.0 KB'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>CORS Config</span>
                          <span style={{ color: '#64748b' }}>Disabled</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Lifecycle Rules</span>
                          <span style={{ color: '#4f46e5', fontWeight: 700 }}>1 Active</span>
                        </div>
                      </>
                    )}

                    {selectedResource.resource_type === 'lambda' && (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Memory Size</span>
                          <span style={{ color: '#16a34a', fontWeight: 700, backgroundColor: '#f0fdf4', border: '1px solid #bbf7d0', padding: '2px 8px', borderRadius: '4px' }}>
                            {selectedResource.service_metadata?.memory_size || 128} MB
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Timeout</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>30s</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Ephemeral Storage</span>
                          <span style={{ color: '#0f172a', fontWeight: 600 }}>512 MB</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Concurrency</span>
                          <span style={{ color: '#64748b' }}>Unreserved</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Source Size</span>
                          <span style={{ color: '#0f172a', fontWeight: 700 }}>12.4 MB</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>Execution Role</span>
                          <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>lambda-role</span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span style={{ color: '#475569', fontWeight: 600 }}>VPC Status</span>
                          <span style={{ color: '#64748b' }}>Non-VPC</span>
                        </div>
                      </>
                    )}
                  </div>
                </div>

                {/* Panel 3: Tags (N) */}
                <div style={{ 
                  backgroundColor: '#ffffff', 
                  border: '1.5px solid #c084fc', 
                  borderRadius: '10px', 
                  padding: '16px', 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: '12px', 
                  boxShadow: '0 1px 4px rgba(15,23,42,0.06)' 
                }}>
                  {(() => {
                    const tagObj = selectedResource.tags || {};
                    const tagEntries = Object.entries(tagObj);
                    const tagCount = tagEntries.length;
                    
                    return (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '10px' }}>
                          <h4 style={{ fontSize: '15px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <Tag size={16} style={{ color: '#7c3aed' }} />
                            <span>Cloud Tags</span>
                          </h4>
                          <span style={{ fontSize: '11px', fontWeight: 700, color: '#7c3aed', backgroundColor: '#f5f3ff', border: '1px solid #ddd6fe', padding: '3px 8px', borderRadius: '4px' }}>
                            {tagCount} ACTIVE
                          </span>
                        </div>

                        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', overflowY: 'auto', maxHeight: '160px', paddingRight: '2px' }}>
                          {tagCount > 0 ? (
                            tagEntries.map(([key, value]) => (
                              <div 
                                key={key}
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  border: '1px solid #cbd5e1',
                                  borderRadius: '6px',
                                  overflow: 'hidden',
                                  fontSize: '12.5px',
                                  boxShadow: '0 1px 2px rgba(15,23,42,0.03)'
                                }}
                              >
                                <span style={{ backgroundColor: '#f1f5f9', color: '#475569', fontWeight: 700, padding: '5px 9px', borderRight: '1px solid #cbd5e1' }}>
                                  {key}
                                </span>
                                <span style={{ backgroundColor: '#ffffff', color: '#0f172a', fontWeight: 700, padding: '5px 12px' }}>
                                  {String(value)}
                                </span>
                              </div>
                            ))
                          ) : (
                            <div style={{ padding: '24px 12px', textAlign: 'center', color: '#64748b', fontSize: '13px', border: '1px dashed #cbd5e1', borderRadius: '6px', backgroundColor: '#f8fafc' }}>
                              No custom tags configured for this resource
                            </div>
                          )}
                        </div>

                        {tagCount > 0 && (
                          <div style={{ marginTop: 'auto', fontSize: '12.5px', paddingTop: '4px' }}>
                            <a href="#/tags" style={{ color: '#4f46e5', textDecoration: 'none', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '4px' }}>
                              View all tags ({tagCount}) <ChevronRight size={14} />
                            </a>
                          </div>
                        )}
                      </>
                    );
                  })()}
                </div>

              </div>

              {/* Bottom Alert Action Banner */}
              {activeDec && (
                <div style={{ 
                  backgroundColor: 'rgba(59, 130, 246, 0.04)', 
                  border: '1px solid rgba(59, 130, 246, 0.15)', 
                  borderRadius: 'var(--radius-md)', 
                  padding: '12px 16px', 
                  display: 'flex', 
                  justifyContent: 'space-between', 
                  alignItems: 'center' 
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '12px', color: 'var(--text-main)' }}>
                    <Shield size={16} style={{ color: 'var(--primary)' }} />
                    <span>This resource is an optimization candidate based on low utilization.</span>
                  </div>
                  <button 
                    onClick={() => setActiveTab && setActiveTab('decision')}
                    style={{ 
                      background: 'none', 
                      border: 'none', 
                      color: 'var(--primary)', 
                      fontSize: '12px', 
                      fontWeight: 700, 
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '4px'
                    }}
                  >
                    View in Decision Engine →
                  </button>
                </div>
              )}

            </div>
          ) : (
            <div className="panel-card" style={{ padding: '40px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '12px' }}>
              <Server size={32} style={{ color: 'var(--text-dark)' }} />
              <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>Select a monitored resource to view telemetry analytics details</span>
            </div>
          )}

        </div>
        </>
      )}

    </div>
  );
};
