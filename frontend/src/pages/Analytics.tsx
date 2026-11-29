import React, { useState, useEffect } from 'react';
import { 
  RefreshCw,
  Play,
  Search,
  ChevronDown,
  LineChart,
  Activity,
  CheckCircle,
  ShieldAlert,
  Zap,
  Eye,
  Server,
  DollarSign,
  Brain
} from 'lucide-react';
import { API_BASE_URL } from '../config';

interface PredictionData {
  instance_id: string;
  instance_type?: string;
  state?: string;
  idle_probability: number;
  hourly_rate: number;
  base_monthly_cost: number;
  predicted_monthly_cost: number;
  active_ratio: number;
  cpu_forecast: Array<{ timestamp: string; cpu_predicted: number }>;
  reasoning?: any;
  utilization_profile?: string;
  optimization_potential_score?: number;
  performance_risk_score?: number;
  confidence?: number;
  rule_name?: string;
  recommendation?: string;
  service_metadata?: any;
}

interface AnomalyData {
  id: number;
  instance_id: string;
  timestamp: string;
  cpu_utilization: number;
  mean_cpu: number;
  std_dev: number;
  z_score: number;
  type: string;
  metric_label: string;
}

interface CloudResource {
  resource_id: string;
  resource_type: 'ec2' | 's3' | 'lambda';
  resource_name: string;
  state: string;
  created_at?: string;
  launch_time?: string;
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

const formatAnomalyValue = (val: number, label: string) => {
  if (val === null || val === undefined) return '0.0';
  const l = label ? label.toLowerCase() : '';
  if (l.includes('cpu') || l.includes('utilization')) {
    return `${val.toFixed(1)}%`;
  }
  if (l.includes('storage') || l.includes('size') || l.includes('mb') || l.includes('bytes')) {
    return `${val.toFixed(2)} MB`;
  }
  if (l.includes('invocation')) {
    return `${Math.round(val).toLocaleString()} req`;
  }
  return val.toFixed(1);
};

const getAnomalyLabel = (anom: AnomalyData) => {
  if (anom.metric_label) return anom.metric_label;
  const id = (anom.instance_id || '').toLowerCase();
  if (id.includes('lambda')) return 'Invocations';
  if (id.includes('s3') || id.includes('bucket')) return 'Storage Size';
  return 'CPU Utilization';
};

export const Analytics: React.FC<{ showToast: (msg: string, type?: 'success' | 'error' | 'warning') => void }> = ({ showToast }) => {

  const [predictions, setPredictions] = useState<PredictionData[]>([]);
  const [anomalies, setAnomalies] = useState<AnomalyData[]>([]);
  const [resources, setResources] = useState<CloudResource[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [runningAnalysis, setRunningAnalysis] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedInstanceId, setSelectedInstanceId] = useState<string>('');
  const [historicalCpu, setHistoricalCpu] = useState<Array<{ timestamp: string; cpu_utilization: number; is_anomaly?: boolean }>>([]);
  
  const [activeResourceTab, setActiveResourceTab] = useState<'ec2' | 's3' | 'lambda'>('ec2');
  
  const [expandedRows, setExpandedRows] = useState<Record<string, boolean>>({});

  const [showAllAnomalies, setShowAllAnomalies] = useState<boolean>(false);

  const [searchTerm, setSearchTerm] = useState<string>('');
  const [utilizationProfile, setUtilizationProfile] = useState<string>('all');
  const [optPotential, setOptPotential] = useState<string>('all');
  const [riskLevel, setRiskLevel] = useState<string>('all');
  const [aiConfidence, setAiConfidence] = useState<string>('all');

  const [selectedMetric, setSelectedMetric] = useState<string>('cpu');
  const [selectedTimeRange, setSelectedTimeRange] = useState<string>('24h');
  const [hoveredChartPoint, setHoveredChartPoint] = useState<any | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    if (selectedInstanceId) {
      loadHistoricalTelemetry(selectedInstanceId, selectedMetric, selectedTimeRange);
    }
  }, [selectedInstanceId, selectedMetric, selectedTimeRange]);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const resRes = await fetch(`${API_BASE_URL}/resources`);
      let resList: CloudResource[] = [];
      if (resRes.ok) {
        resList = await resRes.json();
        setResources(resList);
      }

      const predRes = await fetch(`${API_BASE_URL}/prediction?include_summary=true`);
      if (!predRes.ok) throw new Error("Failed to load cost forecasts from backend");
      const data = await predRes.json();
      
      let predList: PredictionData[] = [];
      if (data && data.predictions) {
        predList = data.predictions;
        setPredictions(predList);
      } else {
        predList = data || [];
        setPredictions(predList);
      }

      const anomRes = await fetch(`${API_BASE_URL}/analytics`);
      if (anomRes.ok) {
        const anomData = await anomRes.json();
        setAnomalies(anomData.anomalies || []);
      }

      const defaultRes = resList.find(r => r.resource_type === 'ec2');
      if (defaultRes) {
        setSelectedInstanceId(defaultRes.resource_id);
      } else if (resList.length > 0) {
        setSelectedInstanceId(resList[0].resource_id);
      }
    } catch (err: any) {
      setError(err.message || 'An error occurred while fetching AI analytics.');
      showToast('Error loading AI Analytics data', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleRunAnalysis = async () => {
    setRunningAnalysis(true);
    showToast('AI forecasting engine triggered!', 'success');
    setTimeout(async () => {
      await fetchData();
      setRunningAnalysis(false);
      showToast('AI projections and cost forecasts updated!', 'success');
    }, 1500);
  };

  const loadHistoricalTelemetry = async (resourceId: string, metric: string, timeRange?: string) => {
    try {
      const tr = timeRange || selectedTimeRange;
      const hours = tr === '12h' ? 12 : 24;
      const res = await fetch(`${API_BASE_URL}/metrics/${resourceId}?hours=${hours}`);
      if (res.ok) {
        const data = await res.json();
        const resAnomalies = anomalies.filter(a => a.instance_id === resourceId);
        
        const formatted = data.map((m: any) => {
          let val = null;
          if (metric === 'cpu') {
            val = m.cpu_utilization;
          } else if (metric === 'memory') {
            val = m.memory_utilization;
          } else if (metric === 'size') {
            val = m.bucket_size_bytes !== null && m.bucket_size_bytes !== undefined ? m.bucket_size_bytes / (1024 * 1024) : null;
          } else if (metric === 'objects') {
            val = m.number_of_objects;
          } else if (metric === 'invocations') {
            val = m.invocations;
          } else if (metric === 'duration') {
            val = m.duration;
          }
          const isAnom = resAnomalies.some(a => {
            const timeDiff = Math.abs(new Date(a.timestamp).getTime() - new Date(m.timestamp).getTime());
            return timeDiff < 60000 * 30;
          });
          return {
            timestamp: m.timestamp,
            cpu_utilization: val,
            is_anomaly: isAnom
          };
        });
        setHistoricalCpu(formatted);
      }
    } catch (e) {
      console.error("Failed to load historical telemetry for forecast workspace", e);
    }
  };

  const getResourceName = (instId: string) => {
    return resources.find(r => r.resource_id === instId)?.resource_name || instId;
  };

  const getResourceType = (instId: string): 'ec2' | 's3' | 'lambda' => {
    const res = resources.find(r => r.resource_id === instId);
    if (res) return res.resource_type;
    if (instId.startsWith('i-')) return 'ec2';
    if (instId.includes('bucket') || instId.includes('s3') || instId.includes('dataset')) return 's3';
    if (instId.includes('fn') || instId.includes('lambda') || instId.includes('func') || instId.includes('handler')) return 'lambda';
    return 'ec2';
  };

  const getProfileType = (pred: PredictionData) => {
    return pred.utilization_profile || 'Steady';
  };

  const getProfileBadge = (profile: string) => {
    let color = '#8b5cf6';
    let bg = 'rgba(139, 92, 246, 0.08)';
    let border = 'rgba(139, 92, 246, 0.2)';
    
    const p = profile.toLowerCase();
    if (p === 'steady') {
      color = 'var(--success)';
      bg = 'var(--success-glow)';
      border = 'rgba(16, 185, 129, 0.2)';
    } else if (p === 'inactive') {
      color = 'var(--text-muted)';
      bg = 'rgba(255,255,255,0.02)';
      border = 'var(--border-subtle)';
    } else if (p === 'cyclic') {
      color = 'var(--warning)';
      bg = 'var(--warning-glow)';
      border = 'rgba(245, 158, 11, 0.2)';
    }
    
    return (
      <span style={{
        padding: '4px 10px',
        borderRadius: '5px',
        fontSize: '11.5px',
        fontWeight: 800,
        color: color,
        backgroundColor: bg,
        border: `1px solid ${border}`,
        textTransform: 'uppercase'
      }}>
        {profile}
      </span>
    );
  };

  const handleViewDetails = (instId: string) => {
    setExpandedRows(prev => ({
      ...prev,
      [instId]: !prev[instId]
    }));
  };

  const getFindingTitle = (pred: PredictionData): string => {
    return pred.rule_name || 'No Active Alert';
  };

  const getFindingReason = (pred: PredictionData): string => {
    if (pred.reasoning && typeof pred.reasoning === 'object' && pred.reasoning.reason) {
      return pred.reasoning.reason;
    }
    const type = getResourceType(pred.instance_id);
    const waste = pred.idle_probability;
    if (type === 'ec2') {
      return waste > 70 
        ? 'CPU utilization remained below 5% for the entire 24h observation window.'
        : 'Workload maintains low active duty ratio with low average CPU utilization.';
    } else if (type === 's3') {
      return waste > 70
        ? 'Bucket objects have not been accessed or modified over the observation window.'
        : 'Infrequently accessed data identified; candidate for lower-cost storage class transition.';
    } else {
      return waste > 70
        ? 'Zero execution invocations recorded during observation period.'
        : 'Allocated memory size exceeds actual execution peak requirements.';
    }
  };

  const getRiskText = (pred: PredictionData): string => {
    const risk = pred.performance_risk_score;
    if (risk === undefined || risk === null) return 'Low';
    if (risk >= 0.8) return 'High';
    if (risk >= 0.5) return 'Medium';
    return 'Low';
  };

  const getRecommendationText = (pred: PredictionData): string => {
    return pred.recommendation || 'Recommend Keep Running';
  };

  const getPerformanceInsight = (pred: PredictionData): string => {
    const type = getResourceType(pred.instance_id);
    const waste = pred.idle_probability;
    if (type === 'ec2') {
      return waste > 70 ? 'Low CPU utilization detected (avg < 5%)' : 'High idle probability during off-peak hours';
    } else if (type === 's3') {
      return waste > 70 ? 'Storage rarely accessed over observation window' : 'Standard storage tier underutilized';
    } else {
      return waste > 70 ? 'No Lambda invocations recorded in 24h' : 'Memory over-provisioned relative to execution peak';
    }
  };

  const filteredPredictions = predictions.filter(pred => {
    const type = getResourceType(pred.instance_id);
    if (type !== activeResourceTab) return false;

    const profile = getProfileType(pred).toLowerCase();
    const matchesProfile = utilizationProfile === 'all' || profile === utilizationProfile.toLowerCase();

    const potScore = pred.optimization_potential_score ?? 0.0;
    let potential = 'low';
    if (potScore >= 0.80) potential = 'high';
    else if (potScore >= 0.50) potential = 'medium';
    const matchesPotential = optPotential === 'all' || potential === optPotential.toLowerCase();

    const riskScore = pred.performance_risk_score ?? 0.0;
    let risk = 'low';
    if (riskScore >= 0.80) risk = 'high';
    else if (riskScore >= 0.50) risk = 'medium';
    const matchesRisk = riskLevel === 'all' || risk === riskLevel.toLowerCase();

    const confScore = pred.confidence ?? 0.95;
    let confStr = 'high';
    if (confScore < 0.75) confStr = 'low';
    else if (confScore < 0.90) confStr = 'medium';
    const matchesConf = aiConfidence === 'all' || confStr === aiConfidence.toLowerCase();

    const matchesSearch = pred.instance_id.toLowerCase().includes(searchTerm.toLowerCase()) ||
                          getResourceName(pred.instance_id).toLowerCase().includes(searchTerm.toLowerCase());

    return matchesProfile && matchesPotential && matchesRisk && matchesConf && matchesSearch;
  });

  const renderWorkspaceChart = (history: any[], pred: PredictionData | undefined) => {
    if (loading) {
      return (
        <div style={{ height: '220px', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '12px', color: 'var(--text-muted)' }}>
          <RefreshCw size={24} className="animate-spin" style={{ color: 'var(--primary)' }} />
          <span style={{ fontSize: '12px' }}>Loading Forecast Telemetry Workspace...</span>
        </div>
      );
    }

    const forecastKey = `${selectedMetric}_forecast`;
    const forecastData = pred ? (pred as any)[forecastKey] : null;
    const hasForecast = forecastData && forecastData.length > 0;

    const isMissingTelemetry = history.length === 0 || history.every(h => h.cpu_utilization === null || h.cpu_utilization === undefined);
    
    if (isMissingTelemetry) {
      const metricLabel = selectedMetric === 'cpu' ? 'CPU Utilization' : selectedMetric === 'memory' ? 'Memory Utilization' : selectedMetric === 'size' ? 'Bucket Size' : selectedMetric === 'objects' ? 'Objects Count' : selectedMetric === 'invocations' ? 'Invocations' : 'Duration';
      return (
        <div style={{ height: '220px', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '10px', color: 'var(--text-muted)', border: '1px dashed var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: '24px' }}>
          <LineChart size={32} style={{ color: 'var(--text-dark)' }} />
          <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-main)' }}>No {metricLabel} Telemetry Available</span>
          <span style={{ fontSize: '11px', color: 'var(--text-dark)', maxWidth: '340px', textAlign: 'center', lineHeight: 1.4 }}>
            No CloudWatch data points were found for {metricLabel} on this resource over the selected observation window.
          </span>
        </div>
      );
    }

    const width = 720;
    const height = 220;
    const paddingLeft = 45;
    const paddingRight = 20;
    const paddingTop = 20;
    const paddingBottom = 35;

    const histVals = (history.map(h => h.cpu_utilization).filter(v => v !== null && v !== undefined) as number[]);
    const predVals = hasForecast ? forecastData.map((f: any) => f.cpu_predicted) : [];
    const allVals = [...histVals, ...predVals];
    
    const maxVal = Math.max(...allVals, 10);
    const minVal = 0;
    const range = maxVal - minVal || 1;

    const totalPoints = history.length + (hasForecast ? forecastData.length : 0);
    
    const histPoints = history.map((h: any, i: number) => {
      const val = h.cpu_utilization ?? 0.0;
      const x = paddingLeft + (i * (width - paddingLeft - paddingRight)) / (totalPoints - 1 || 1);
      const y = height - paddingBottom - ((val - minVal) * (height - paddingTop - paddingBottom)) / range;
      return { x, y, val: val, isAnom: h.is_anomaly, label: 'Historical', time: h.timestamp };
    });

    const predStartIdx = history.length;
    const predPoints: any[] = hasForecast ? forecastData.map((f: any, i: number) => {
      const idx = predStartIdx + i;
      const x = paddingLeft + (idx * (width - paddingLeft - paddingRight)) / (totalPoints - 1 || 1);
      const y = height - paddingBottom - ((f.cpu_predicted - minVal) * (height - paddingTop - paddingBottom)) / range;
      const yUpper = Math.max(paddingTop, y - 14);
      const yLower = Math.min(height - paddingBottom, y + 14);
      return { x, y, yUpper, yLower, val: f.cpu_predicted, label: 'Forecast', time: f.timestamp };
    }) : [];

    const histD = histPoints.reduce((acc: string, p: any, i: number) => {
      return i === 0 ? `M ${p.x} ${p.y}` : `${acc} L ${p.x} ${p.y}`;
    }, '');

    let predD = '';
    if (histPoints.length > 0 && predPoints.length > 0) {
      const lastHist = histPoints[histPoints.length - 1];
      predD = `M ${lastHist.x} ${lastHist.y}`;
      predPoints.forEach((p: any) => {
        predD += ` L ${p.x} ${p.y}`;
      });
    } else {
      predD = predPoints.reduce((acc: string, p: any, i: number) => {
        return i === 0 ? `M ${p.x} ${p.y}` : `${acc} L ${p.x} ${p.y}`;
      }, '');
    }

    let confBandD = '';
    if (predPoints.length > 0) {
      const upperPath = predPoints.map((p: any, i: number) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.yUpper}`).join(' ');
      const lowerPath = predPoints.slice().reverse().map((p: any) => `L ${p.x} ${p.yLower}`).join(' ');
      confBandD = `${upperPath} ${lowerPath} Z`;
    }

    let histAreaD = '';
    if (histPoints.length > 0) {
      histAreaD = `${histD} L ${histPoints[histPoints.length - 1].x} ${height - paddingBottom} L ${histPoints[0].x} ${height - paddingBottom} Z`;
    }

    return (
      <div style={{ position: 'relative' }}>
        {hoveredChartPoint && (
          <div style={{
            position: 'absolute',
            left: `${(hoveredChartPoint.x / width) * 100}%`,
            top: `${(hoveredChartPoint.y / height) * 100}%`,
            transform: 'translate(-50%, -120%)',
            backgroundColor: '#1e293b',
            border: '1px solid rgba(255,255,255,0.15)',
            borderRadius: '6px',
            padding: '6px 10px',
            fontSize: '10px',
            color: '#f1f5f9',
            boxShadow: '0 4px 12px rgba(0,0,0,0.5)',
            pointerEvents: 'none',
            zIndex: 20,
            whiteSpace: 'nowrap'
          }}>
            <div style={{ fontWeight: 800, color: hoveredChartPoint.label === 'Forecast' ? '#3b82f6' : '#8b5cf6' }}>
              {hoveredChartPoint.label} ({hoveredChartPoint.val.toFixed(1)}{(selectedMetric === 'cpu' || selectedMetric === 'memory') ? '%' : selectedMetric === 'size' ? ' MB' : selectedMetric === 'objects' ? ' Objects' : selectedMetric === 'invocations' ? ' Invs' : selectedMetric === 'duration' ? ' ms' : ''})
            </div>
            <div style={{ color: 'var(--text-dark)', marginTop: '2px' }}>
              {hoveredChartPoint.isAnom ? '⚠️ Telemetry Anomaly' : 'CloudWatch Telemetry'}
            </div>
          </div>
        )}

        <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} style={{ overflow: 'visible' }}>
          <defs>
            <linearGradient id="histGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8b5cf6" stopOpacity="0.15" />
              <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0.0" />
            </linearGradient>
            <linearGradient id="confBandGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.12" />
              <stop offset="100%" stopColor="#3b82f6" stopOpacity="0.03" />
            </linearGradient>
          </defs>

          {[0, 25, 50, 75, 100].map((tick) => {
            const val = minVal + (tick / 100.0) * range;
            const y = height - paddingBottom - (tick * (height - paddingTop - paddingBottom)) / 100;
            return (
              <g key={tick}>
                <line x1={paddingLeft} y1={y} x2={width - paddingRight} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
                <text x={paddingLeft - 8} y={y + 3} fill="#475569" fontSize="10" textAnchor="end" fontFamily="var(--font-mono)" fontWeight="600">
                  {Math.round(val)}{(selectedMetric === 'cpu' || selectedMetric === 'memory') ? '%' : selectedMetric === 'size' ? 'MB' : selectedMetric === 'objects' ? 'Objs' : selectedMetric === 'invocations' ? 'Invs' : selectedMetric === 'duration' ? 'ms' : ''}
                </text>
              </g>
            );
          })}

          {confBandD && <path d={confBandD} fill="url(#confBandGrad)" stroke="rgba(59, 130, 246, 0.3)" strokeDasharray="3 3" />}
          {histAreaD && <path d={histAreaD} fill="url(#histGrad)" />}
          {histD && <path d={histD} fill="none" stroke="#6366f1" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />}
          {predD && <path d={predD} fill="none" stroke="#0ea5e9" strokeWidth="2.5" strokeDasharray="5 5" strokeLinecap="round" strokeLinejoin="round" />}

          {histPoints.filter(p => p.isAnom).map((p, i) => (
            <g key={`anom-${i}`} onMouseEnter={() => setHoveredChartPoint(p)} onMouseLeave={() => setHoveredChartPoint(null)} style={{ cursor: 'pointer' }}>
              <circle cx={p.x} cy={p.y} r="8" fill="rgba(239, 68, 68, 0.2)" stroke="#ef4444" strokeWidth="2" className="animate-pulse" />
              <circle cx={p.x} cy={p.y} r="3.5" fill="#ef4444" />
            </g>
          ))}

          {predPoints.map((p, i) => (
            <g key={`pred-${i}`} onMouseEnter={() => setHoveredChartPoint(p)} onMouseLeave={() => setHoveredChartPoint(null)} style={{ cursor: 'pointer' }}>
              <circle cx={p.x} cy={p.y} r="4" fill="#ffffff" stroke="#0ea5e9" strokeWidth="2" />
            </g>
          ))}

          <text x={paddingLeft} y={height - 8} fill="#475569" fontSize="10" fontWeight="600" fontFamily="var(--font-mono)">Historical (-24h)</text>
          <text x={width / 2} y={height - 8} fill="#64748b" fontSize="10" fontWeight="600" textAnchor="middle" fontFamily="var(--font-mono)">Observation Window</text>
          <text x={width - paddingRight} y={height - 8} fill="#0ea5e9" fontSize="10" fontWeight="700" textAnchor="end" fontFamily="var(--font-mono)">AI Forecast (+7d)</text>
        </svg>
      </div>
    );
  };

  const renderResourceDetailsPanel = (pred: PredictionData) => {
    const type = getResourceType(pred.instance_id);
    const savings = Math.max(0, pred.base_monthly_cost - pred.predicted_monthly_cost);
    const savingsPercent = pred.base_monthly_cost > 0 ? Math.round((savings / pred.base_monthly_cost) * 100) : 0;
    const resAnomCount = anomalies.filter(a => a.instance_id === pred.instance_id).length;

    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
        {/* ROW 1: 3 BENTO CARDS WITH COLORFUL BORDERS AND LIGHT BACKGROUNDS */}
        <div style={{ display: 'grid', gridTemplateColumns: '1.1fr 1fr 1fr', gap: '16px', fontSize: '13px' }}>
          
          {/* CARD 1: RESOURCE CONFIGURATION SPECS (Indigo Accent) */}
          <div style={{
            backgroundColor: '#f8fafc',
            border: '1.5px solid #818cf8',
            borderRadius: '8px',
            padding: '16px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 6px rgba(99, 102, 241, 0.05)'
          }}>
            <div style={{
              fontWeight: 800,
              color: '#4338ca',
              fontSize: '12px',
              textTransform: 'uppercase',
              letterSpacing: '0.5px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}>
              <Server size={14} style={{ color: '#6366f1' }} />
              Resource Specs & Attributes
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Resource ID:</span>
              <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>{pred.instance_id}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Service Type:</span>
              <span style={{ color: '#0f172a', textTransform: 'uppercase', fontWeight: 700 }}>{type}</span>
            </div>
            {type === 'ec2' ? (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: '#475569', fontWeight: 600 }}>Instance Type:</span>
                  <span style={{ color: '#0f172a', fontWeight: 700 }}>{pred.instance_type || 't3.medium'}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: '#475569', fontWeight: 600 }}>Lifecycle State:</span>
                  <span style={{ color: pred.state === 'running' ? '#16a34a' : '#ea580c', fontWeight: 700, textTransform: 'capitalize' }}>
                    {pred.state || 'running'}
                  </span>
                </div>
              </>
            ) : type === 's3' ? (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: '#475569', fontWeight: 600 }}>Storage Class:</span>
                  <span style={{ color: '#0f172a', fontWeight: 700 }}>{pred.service_metadata?.storage_class || 'S3 Standard'}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: '#475569', fontWeight: 600 }}>Lifecycle Policy:</span>
                  <span style={{ color: pred.service_metadata?.lifecycle_policy ? '#0f172a' : '#d97706', fontWeight: 700 }}>
                    {pred.service_metadata?.lifecycle_policy || 'Unconfigured'}
                  </span>
                </div>
              </>
            ) : (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: '#475569', fontWeight: 600 }}>Allocated Memory:</span>
                  <span style={{ color: '#0f172a', fontWeight: 700 }}>
                    {pred.service_metadata?.memory_size ? `${pred.service_metadata.memory_size} MB` : '128 MB'}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: '#475569', fontWeight: 600 }}>Timeout Limit:</span>
                  <span style={{ color: '#0f172a', fontWeight: 700 }}>
                    {pred.service_metadata?.timeout ? `${pred.service_metadata.timeout}s` : '300s'}
                  </span>
                </div>
                {pred.service_metadata?.runtime && (
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: '#475569', fontWeight: 600 }}>Runtime:</span>
                    <span style={{ color: '#0f172a', fontWeight: 700 }}>{pred.service_metadata.runtime}</span>
                  </div>
                )}
              </>
            )}
          </div>

          {/* CARD 2: COST & SAVINGS OVERVIEW (Mint/Emerald Accent) */}
          <div style={{
            backgroundColor: '#f0fdf4',
            border: '1.5px solid #86efac',
            borderRadius: '8px',
            padding: '16px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 6px rgba(22, 163, 74, 0.05)'
          }}>
            <div style={{
              fontWeight: 800,
              color: '#15803d',
              fontSize: '12px',
              textTransform: 'uppercase',
              letterSpacing: '0.5px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}>
              <DollarSign size={14} style={{ color: '#16a34a' }} />
              Financials & Projected Savings
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Hourly Rate:</span>
              <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)' }}>${pred.hourly_rate.toFixed(4)}/hr</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Base Monthly Cost:</span>
              <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>${pred.base_monthly_cost.toFixed(2)}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Optimized Forecast:</span>
              <span style={{ color: '#0f172a', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>${pred.predicted_monthly_cost.toFixed(2)}</span>
            </div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              borderTop: '1.5px solid #bbf7d0',
              paddingTop: '8px'
            }}>
              <span style={{ color: '#15803d', fontWeight: 800 }}>Projected Savings:</span>
              <span style={{ color: '#16a34a', fontFamily: 'var(--font-mono)', fontWeight: 800, fontSize: '14px' }}>
                ${savings.toFixed(2)}/mo {savingsPercent > 0 && `(${savingsPercent}%)`}
              </span>
            </div>
          </div>

          {/* CARD 3: TELEMETRY UTILIZATION PROFILE (Warm Amber Accent) */}
          <div style={{
            backgroundColor: '#fffbeb',
            border: '1.5px solid #fde68a',
            borderRadius: '8px',
            padding: '16px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 6px rgba(217, 119, 6, 0.05)'
          }}>
            <div style={{
              fontWeight: 800,
              color: '#b45309',
              fontSize: '12px',
              textTransform: 'uppercase',
              letterSpacing: '0.5px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}>
              <Activity size={14} style={{ color: '#d97706' }} />
              Telemetry Utilization Profile
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Pattern Profile:</span>
              {getProfileBadge(getProfileType(pred))}
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Waste Probability:</span>
              <span style={{ color: '#dc2626', fontWeight: 800, fontSize: '14px' }}>{pred.idle_probability}%</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Active Duty Ratio:</span>
              <span style={{ color: '#0284c7', fontWeight: 700 }}>
                {type === 'ec2' ? `${(pred.active_ratio * 100).toFixed(0)}%` : 'Cloud Telemetry Active'}
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid #fef08a', paddingTop: '8px' }}>
              <span style={{ color: '#475569', fontWeight: 600 }}>Telemetry Spikes:</span>
              <span style={{ color: resAnomCount > 0 ? '#dc2626' : '#16a34a', fontWeight: 700 }}>
                {resAnomCount > 0 ? `${resAnomCount} Active Anomalies` : '0 (Normal 3σ baseline)'}
              </span>
            </div>
          </div>
        </div>

        {/* ROW 2: 2 REASONING & RISK CARDS (Warm Orange & Sky Blue) */}
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '16px' }}>
          
          {/* CARD 4: PERFORMANCE & RISK INSIGHT (Warm Orange Accent) */}
          <div style={{
            padding: '16px',
            backgroundColor: '#fff7ed',
            border: '1.5px solid #fdba74',
            borderRadius: '8px',
            boxShadow: '0 2px 6px rgba(234, 88, 12, 0.05)'
          }}>
            <div style={{
              fontWeight: 800,
              color: '#c2410c',
              marginBottom: '8px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              fontSize: '12px'
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <ShieldAlert size={16} />
                Performance & Workload Risk
              </div>
              <span style={{
                fontSize: '11px',
                fontWeight: 800,
                padding: '2px 8px',
                borderRadius: '4px',
                backgroundColor: getRiskText(pred) === 'High' ? '#fee2e2' : '#dcfce7',
                color: getRiskText(pred) === 'High' ? '#dc2626' : '#16a34a'
              }}>
                {getRiskText(pred)} Risk
              </span>
            </div>
            <div style={{ color: '#7c2d12', fontSize: '13px', lineHeight: 1.5 }}>
              {getPerformanceInsight(pred)}
            </div>
          </div>

          {/* CARD 5: REASON & OPTIMIZATION ACTION (Sky/Blue Accent) */}
          <div style={{
            padding: '16px',
            backgroundColor: '#eff6ff',
            border: '1.5px solid #93c5fd',
            borderRadius: '8px',
            boxShadow: '0 2px 6px rgba(37, 99, 235, 0.05)'
          }}>
            <div style={{
              fontWeight: 800,
              color: '#1d4ed8',
              marginBottom: '8px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              fontSize: '12px'
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Zap size={16} />
                AI Root Cause & Recommendation
              </div>
              <span style={{
                fontSize: '11px',
                fontWeight: 800,
                padding: '3px 10px',
                borderRadius: '6px',
                backgroundColor: '#dbeafe',
                color: '#1d4ed8',
                border: '1px solid #bfdbfe'
              }}>
                {getRecommendationText(pred)}
              </span>
            </div>
            <div style={{ color: '#1e3a8a', fontSize: '13px', lineHeight: 1.5 }}>
              {getFindingReason(pred)}
            </div>
          </div>

        </div>
      </div>
    );
  };

  return (
    <div className="dashboard-content animate-fade-in">
      {/* 1. TOP HEADER TOOLBAR: Eliminates wasted empty top space */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        {/* Service Category Navigation Tabs */}
        <div style={{ display: 'flex', gap: '8px' }}>
          {(['ec2', 's3', 'lambda'] as const).map(tab => {
            const list = resources.filter(r => r.resource_type === tab);
            const count = list.length;
            const isActive = activeResourceTab === tab;
            return (
              <button
                key={tab}
                onClick={() => {
                  setActiveResourceTab(tab);
                  if (tab === 's3') {
                    setSelectedMetric('size');
                  } else if (tab === 'lambda') {
                    setSelectedMetric('invocations');
                  } else {
                    setSelectedMetric('cpu');
                  }
                  if (list.length > 0) {
                    setSelectedInstanceId(list[0].resource_id);
                  } else {
                    setSelectedInstanceId('');
                  }
                }}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  padding: '8px 16px',
                  borderRadius: '100px',
                  fontSize: '13px',
                  fontWeight: 700,
                  cursor: 'pointer',
                  border: isActive ? '1px solid #6366f1' : '1px solid #cbd5e1',
                  backgroundColor: isActive ? '#6366f1' : '#ffffff',
                  color: isActive ? '#ffffff' : '#334155',
                  boxShadow: isActive ? '0 2px 8px rgba(99, 102, 241, 0.25)' : '0 1px 2px rgba(0,0,0,0.04)',
                  transition: 'all 0.2s ease'
                }}
              >
                {tab === 'ec2' ? 'EC2 Instances' : tab === 's3' ? 'S3 Buckets' : 'Lambda Functions'}
                <span style={{ 
                  fontSize: '11px', 
                  fontWeight: 800,
                  padding: '2px 8px',
                  borderRadius: '50px',
                  backgroundColor: isActive ? 'rgba(255,255,255,0.2)' : '#f1f5f9',
                  color: isActive ? '#ffffff' : '#475569'
                }}>
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        {/* Action Buttons & Engine Status */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{ 
            display: 'flex', 
            alignItems: 'center', 
            gap: '8px',
            backgroundColor: '#ffffff',
            border: '1px solid #cbd5e1',
            borderRadius: 'var(--radius-md)',
            padding: '6px 14px',
            fontSize: '12px',
            boxShadow: '0 1px 2px rgba(0,0,0,0.04)'
          }}>
            <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#10b981' }} className="animate-pulse" />
            <span style={{ color: '#0f172a', fontWeight: 700 }}>Analytics Engine</span>
            <span style={{ color: '#16a34a', fontWeight: 800 }}>Live</span>
          </div>

          <button 
            onClick={handleRunAnalysis}
            disabled={runningAnalysis || loading}
            style={{ 
              backgroundColor: '#6366f1',
              color: '#ffffff',
              border: 'none',
              cursor: runningAnalysis || loading ? 'not-allowed' : 'pointer',
              padding: '9px 18px',
              fontSize: '13px',
              fontWeight: 700,
              borderRadius: 'var(--radius-md)',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'var(--transition-fast)',
              boxShadow: '0 2px 8px rgba(99, 102, 241, 0.25)'
            }}
          >
            <Play size={13} fill="#fff" />
            {runningAnalysis ? 'Analyzing...' : 'Run Analysis'}
          </button>

          <button 
            onClick={fetchData}
            disabled={loading}
            style={{ 
              backgroundColor: '#ffffff',
              color: '#334155',
              border: '1px solid #cbd5e1',
              cursor: loading ? 'not-allowed' : 'pointer',
              padding: '9px 14px',
              fontSize: '13px',
              fontWeight: 700,
              borderRadius: 'var(--radius-md)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              transition: 'var(--transition-fast)',
              boxShadow: '0 1px 2px rgba(0,0,0,0.04)'
            }}
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div style={{ 
          padding: '14px 18px', 
          backgroundColor: '#fef2f2', 
          border: '1px solid #fecaca', 
          borderRadius: 'var(--radius-md)',
          color: '#dc2626',
          fontSize: '13px',
          fontWeight: 600
        }}>
          {error}
        </div>
      )}

      {/* 2. BENTO ROW: 4 STAT KPI CARDS */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
        <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '4px', border: '1.5px solid #818cf8', borderRadius: '10px' }}>
          <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Active Resources</span>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#0f172a' }}>
            {resources.filter(r => r.resource_type === activeResourceTab).length}
          </div>
          <span style={{ fontSize: '11px', color: '#16a34a', fontWeight: 600 }}>100% Telemetry Monitored</span>
        </div>

        <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '4px', border: '1.5px solid #fbbf24', borderRadius: '10px' }}>
          <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Average Waste Risk</span>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#d97706' }}>
            {predictions.filter(p => getResourceType(p.instance_id) === activeResourceTab).length > 0 
              ? `${Math.round(predictions.filter(p => getResourceType(p.instance_id) === activeResourceTab).reduce((acc, p) => acc + (p.idle_probability || 0), 0) / (predictions.filter(p => getResourceType(p.instance_id) === activeResourceTab).length || 1))}%`
              : '0%'}
          </div>
          <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 600 }}>Underutilization baseline</span>
        </div>

        <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '4px', border: '1.5px solid #f87171', borderRadius: '10px' }}>
          <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Anomalies Detected</span>
          <div style={{ fontSize: '24px', fontWeight: 800, color: anomalies.length > 0 ? '#dc2626' : '#16a34a', display: 'flex', alignItems: 'center', gap: '8px' }}>
            {anomalies.length}
            {anomalies.length > 0 && (
              <span style={{ fontSize: '11px', fontWeight: 800, padding: '2px 8px', borderRadius: '12px', backgroundColor: '#fee2e2', color: '#dc2626' }}>
                Active Spikes
              </span>
            )}
          </div>
          <span style={{ fontSize: '11px', color: '#64748b', fontWeight: 600 }}>Exceeding 3σ variance</span>
        </div>

        <div className="panel-card" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '4px', border: '1.5px solid #34d399', borderRadius: '10px' }}>
          <span style={{ fontSize: '11px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>AI Model Confidence</span>
          <div style={{ fontSize: '24px', fontWeight: 800, color: '#059669' }}>
            {(() => {
              const servicePreds = predictions.filter(p => getResourceType(p.instance_id) === activeResourceTab);
              const currentPreds = servicePreds.length > 0 ? servicePreds : predictions;
              if (currentPreds.length === 0) return 'N/A';
              const validPreds = currentPreds.filter(p => p.confidence !== undefined && p.confidence !== null);
              if (validPreds.length === 0) return 'N/A';
              const avg = validPreds.reduce((acc, p) => acc + Number(p.confidence), 0) / validPreds.length;
              return `${(avg * 100).toFixed(1)}%`;
            })()}
          </div>
          <span style={{ fontSize: '11px', color: '#16a34a', fontWeight: 600 }}>Active {activeResourceTab.toUpperCase()} Evaluation</span>
        </div>
      </div>

      {/* 3. FILTER TOOLBAR: High-contrast light styling */}
      <div className="panel-card" style={{ padding: '16px 20px', display: 'grid', gridTemplateColumns: '1.2fr repeat(4, 1fr)', gap: '14px', alignItems: 'center', border: '1.5px solid #cbd5e1', borderRadius: '10px' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Search Resource</label>
          <div style={{ position: 'relative', width: '100%' }}>
            <Search size={14} style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b' }} />
            <input
              type="text"
              placeholder="Search resource ID or name..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px 8px 32px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: 'var(--radius-sm)',
                color: '#0f172a',
                fontSize: '13px',
                outline: 'none'
              }}
            />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Utilization Profile</label>
          <div style={{ position: 'relative' }}>
            <select
              value={utilizationProfile}
              onChange={(e) => setUtilizationProfile(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: 'var(--radius-sm)',
                color: '#0f172a',
                fontSize: '13px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Profiles</option>
              <option value="steady">Steady</option>
              <option value="bursty">Bursty</option>
              <option value="inactive">Inactive</option>
              <option value="cyclic">Cyclic</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Optimization Potential</label>
          <div style={{ position: 'relative' }}>
            <select
              value={optPotential}
              onChange={(e) => setOptPotential(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: 'var(--radius-sm)',
                color: '#0f172a',
                fontSize: '13px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Potential</option>
              <option value="high">High (&gt;70% waste)</option>
              <option value="medium">Medium (30-70% waste)</option>
              <option value="low">Low (&lt;30% waste)</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>Performance Risk</label>
          <div style={{ position: 'relative' }}>
            <select
              value={riskLevel}
              onChange={(e) => setRiskLevel(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: 'var(--radius-sm)',
                color: '#0f172a',
                fontSize: '13px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Risk</option>
              <option value="low">Low Risk</option>
              <option value="medium">Medium Risk</option>
              <option value="high">High Risk</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <label style={{ fontSize: '11px', color: '#475569', fontWeight: 700, textTransform: 'uppercase' }}>AI Confidence</label>
          <div style={{ position: 'relative' }}>
            <select
              value={aiConfidence}
              onChange={(e) => setAiConfidence(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                backgroundColor: '#ffffff',
                border: '1px solid #cbd5e1',
                borderRadius: 'var(--radius-sm)',
                color: '#0f172a',
                fontSize: '13px',
                cursor: 'pointer',
                appearance: 'none',
                outline: 'none'
              }}
            >
              <option value="all">All Confidence</option>
              <option value="high">High (&gt;90%)</option>
              <option value="medium">Medium (75-90%)</option>
              <option value="low">Low (&lt;75%)</option>
            </select>
            <ChevronDown size={14} style={{ position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
          </div>
        </div>
      </div>

      {/* 4. BENTO ROW 2: DISTINCT BOXES FOR FORECAST WORKSPACE & ANOMALIES DETECTED */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.75fr 1.1fr', gap: '20px', alignItems: 'stretch' }}>
        {/* BOX 1: FORECAST WORKSPACE */}
        <div className="panel-card" style={{ padding: '22px', display: 'flex', flexDirection: 'column', gap: '16px', border: '1.5px solid #818cf8', borderRadius: '10px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
            <h2 style={{ fontSize: '16px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <LineChart size={20} style={{ color: '#6366f1' }} />
              Forecast Workspace
            </h2>
            <div style={{ display: 'flex', gap: '14px', fontSize: '11px', fontWeight: 700 }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px', color: '#475569' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#6366f1' }} />
                Historical
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px', color: '#475569' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#0ea5e9' }} />
                AI Forecast
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px', color: '#475569' }}>
                <span style={{ width: '12px', height: '6px', borderRadius: '2px', backgroundColor: 'rgba(14, 165, 233, 0.3)' }} />
                Confidence Band
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px', color: '#dc2626' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#ef4444' }} />
                Anomaly
              </span>
            </div>
          </div>

          {/* Sub-toolbar inside Forecast Workspace */}
          <div style={{ display: 'flex', gap: '14px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px 14px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: 1 }}>
              <span style={{ fontSize: '10px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>METRIC</span>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedMetric}
                  onChange={(e) => setSelectedMetric(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '6px 10px',
                    backgroundColor: '#ffffff',
                    border: '1px solid #cbd5e1',
                    borderRadius: '6px',
                    color: '#0f172a',
                    fontSize: '12px',
                    cursor: 'pointer',
                    appearance: 'none',
                    outline: 'none'
                  }}
                >
                  {activeResourceTab === 'ec2' && (
                    <>
                      <option value="cpu">CPU Utilization (%)</option>
                      <option value="memory">Memory Utilization (%)</option>
                    </>
                  )}
                  {activeResourceTab === 's3' && (
                    <>
                      <option value="size">Bucket Size (MB)</option>
                      <option value="objects">Number of Objects</option>
                    </>
                  )}
                  {activeResourceTab === 'lambda' && (
                    <>
                      <option value="invocations">Invocations Count</option>
                      <option value="duration">Execution Duration (ms)</option>
                    </>
                  )}
                </select>
                <ChevronDown size={13} style={{ position: 'absolute', right: '8px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', width: '200px' }}>
              <span style={{ fontSize: '10px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>TIME RANGE</span>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedTimeRange}
                  onChange={(e) => setSelectedTimeRange(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '6px 10px',
                    backgroundColor: '#ffffff',
                    border: '1px solid #cbd5e1',
                    borderRadius: '6px',
                    color: '#0f172a',
                    fontSize: '12px',
                    cursor: 'pointer',
                    appearance: 'none',
                    outline: 'none'
                  }}
                >
                  <option value="24h">Observation: 24h (+4h AI Forecast)</option>
                  <option value="12h">Observation: 12h (+4h AI Forecast)</option>
                </select>
                <ChevronDown size={13} style={{ position: 'absolute', right: '8px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', width: '200px' }}>
              <span style={{ fontSize: '10px', color: '#475569', fontWeight: 800, textTransform: 'uppercase' }}>ACTIVE RESOURCE</span>
              <div style={{ position: 'relative' }}>
                <select
                  value={selectedInstanceId}
                  onChange={(e) => setSelectedInstanceId(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '6px 10px',
                    backgroundColor: '#ffffff',
                    border: '1px solid #cbd5e1',
                    borderRadius: '6px',
                    color: '#0f172a',
                    fontSize: '12px',
                    cursor: 'pointer',
                    appearance: 'none',
                    outline: 'none'
                  }}
                >
                  {resources.filter(r => r.resource_type === activeResourceTab).map(r => (
                    <option key={r.resource_id} value={r.resource_id}>
                      {r.resource_id}
                    </option>
                  ))}
                </select>
                <ChevronDown size={13} style={{ position: 'absolute', right: '8px', top: '50%', transform: 'translateY(-50%)', color: '#64748b', pointerEvents: 'none' }} />
              </div>
            </div>
          </div>

          {/* Internal Chart Well Container */}
          <div style={{ backgroundColor: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '14px', flexGrow: 1 }}>
            {renderWorkspaceChart(historicalCpu, predictions.find(p => p.instance_id === selectedInstanceId))}
          </div>
        </div>

        {/* BOX 2: ANOMALIES DETECTED - Crisp Independent Cards */}
        <div className="panel-card" style={{ padding: '22px', display: 'flex', flexDirection: 'column', gap: '16px', border: '1.5px solid #f87171', borderRadius: '10px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
            <h2 style={{ fontSize: '16px', fontWeight: 800, color: '#0f172a', margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Activity size={18} style={{ color: '#ef4444' }} />
              Anomalies Detected
            </h2>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span style={{ fontSize: '11px', fontWeight: 800, padding: '3px 8px', borderRadius: '12px', backgroundColor: '#fee2e2', color: '#dc2626' }}>
                {anomalies.length} Events
              </span>
              {anomalies.length > 3 && (
                <button
                  onClick={() => setShowAllAnomalies(prev => !prev)}
                  style={{
                    background: 'none',
                    border: 'none',
                    color: '#6366f1',
                    fontSize: '12px',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {showAllAnomalies ? 'Less' : 'View All'}
                </button>
              )}
            </div>
          </div>

          {/* Anomalies List with distinct box borders */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', overflowY: 'auto', maxHeight: showAllAnomalies ? '460px' : '320px', paddingRight: '4px' }}>
            {loading && anomalies.length === 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                <div style={{ height: '54px', backgroundColor: '#f1f5f9', borderRadius: '8px' }} />
                <div style={{ height: '54px', backgroundColor: '#f1f5f9', borderRadius: '8px' }} />
              </div>
            ) : anomalies.length === 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '220px', color: '#64748b', fontSize: '13px', gap: '12px', textAlign: 'center' }}>
                <div style={{ width: '44px', height: '44px', borderRadius: '50%', backgroundColor: '#dcfce7', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#16a34a' }}>
                  <CheckCircle size={24} />
                </div>
                <div>
                  <div style={{ fontWeight: 800, color: '#0f172a', fontSize: '14px' }}>No Telemetry Anomalies Detected</div>
                  <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px', maxWidth: '280px' }}>
                    All continuous metrics operate within normal 3σ confidence bounds.
                  </div>
                </div>
              </div>
            ) : (
              (showAllAnomalies ? anomalies : anomalies.slice(0, 4)).map((anom, idx) => {
                const date = new Date(anom.timestamp);
                const formattedTime = date.toLocaleString([], { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' });
                const anomLabel = getAnomalyLabel(anom);
                return (
                  <div 
                    key={anom.id || idx} 
                    className="anomaly-item-box"
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: '#ef4444' }} />
                        <strong style={{ fontSize: '13px', color: '#0f172a', fontFamily: 'var(--font-mono)' }}>
                          {anom.instance_id}
                        </strong>
                      </div>
                      <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 8px', borderRadius: '4px', backgroundColor: '#fee2e2', color: '#dc2626', border: '1px solid #fca5a5', textTransform: 'uppercase' }}>
                        Critical
                      </span>
                    </div>
                    <div style={{ fontSize: '12px', color: '#334155', marginTop: '6px', fontWeight: 500 }}>
                      Spike in <strong style={{ color: '#0f172a' }}>{anomLabel}</strong> (Obs: {formatAnomalyValue(anom.cpu_utilization, anomLabel)} vs Mean: {formatAnomalyValue(anom.mean_cpu, anomLabel)})
                    </div>
                    <div style={{ fontSize: '11px', color: '#64748b', marginTop: '6px', display: 'flex', justifyContent: 'space-between', borderTop: '1px solid #e2e8f0', paddingTop: '6px' }}>
                      <span>Z-Score: <strong style={{ color: '#dc2626' }}>{anom.z_score ? anom.z_score.toFixed(2) : '3.2'}σ</strong></span>
                      <span>{formattedTime}</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
      <div className="panel-card" style={{ padding: '24px', border: '1.5px solid #818cf8', borderRadius: '10px' }}>
        <h2 style={{ fontSize: '17px', fontWeight: 800, color: '#0f172a', margin: '0 0 16px 0', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Brain size={18} style={{ color: '#6366f1' }} />
          AI Predictions Inventory ({filteredPredictions.length})
        </h2>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13.5px' }}>
            <thead>
              <tr style={{ borderBottom: '2px solid #e2e8f0', color: '#475569' }}>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Resource ID</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Service</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Rule Triggered</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Utilization Profile</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Optimization Potential</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Performance Risk</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px', textAlign: 'center' }}>Anomalies</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>AI Confidence</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>Last Evaluated</th>
                <th style={{ padding: '12px 16px', fontWeight: 700, fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.4px', textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && predictions.length === 0 ? (
                <tr>
                  <td colSpan={10} style={{ padding: '40px', textAlign: 'center' }}>
                    <RefreshCw size={24} className="animate-spin" style={{ color: 'var(--primary)' }} />
                  </td>
                </tr>
              ) : filteredPredictions.length === 0 ? (
                <tr>
                  <td colSpan={10} style={{ padding: '40px', textAlign: 'center', color: '#64748b', fontSize: '14px' }}>
                    No prediction inventory items match your selected filters.
                  </td>
                </tr>
              ) : (
                filteredPredictions.map((pred) => {
                  const type = getResourceType(pred.instance_id);
                  const isExpanded = !!expandedRows[pred.instance_id];
                  const profile = getProfileType(pred);
                  const resAnomCount = anomalies.filter(a => a.instance_id === pred.instance_id).length;
                  
                  const matchedRes = resources.find(r => r.resource_id === pred.instance_id);
                  const evalTimestamp = (pred as any).last_evaluated || (pred as any).timestamp || matchedRes?.created_at || matchedRes?.launch_time;
                  
                  let serviceColor = '#6366f1';
                  let serviceBadgeBg = '#eef2ff';
                  if (type === 's3') {
                    serviceColor = '#0284c7';
                    serviceBadgeBg = '#e0f2fe';
                  } else if (type === 'lambda') {
                    serviceColor = '#16a34a';
                    serviceBadgeBg = '#dcfce7';
                  }

                  const optVal = Math.round((pred.optimization_potential_score ?? (pred.idle_probability / 100.0)) * 100);
                  let optBadge = <span style={{ padding: '4px 9px', borderRadius: '5px', fontSize: '11px', fontWeight: 800, backgroundColor: '#fee2e2', color: '#dc2626', border: '1px solid #fecaca' }}>HIGH ({optVal}%)</span>;
                  if (optVal < 30) {
                    optBadge = <span style={{ padding: '4px 9px', borderRadius: '5px', fontSize: '11px', fontWeight: 800, backgroundColor: '#dcfce7', color: '#16a34a', border: '1px solid #bbf7d0' }}>LOW ({optVal}%)</span>;
                  } else if (optVal <= 70) {
                    optBadge = <span style={{ padding: '4px 9px', borderRadius: '5px', fontSize: '11px', fontWeight: 800, backgroundColor: '#fef3c7', color: '#d97706', border: '1px solid #fde68a' }}>MEDIUM ({optVal}%)</span>;
                  }

                  const riskVal = Math.round((pred.performance_risk_score ?? 0.1) * 100);
                  let riskBadge = <span style={{ padding: '4px 9px', borderRadius: '5px', fontSize: '11px', fontWeight: 800, backgroundColor: '#dcfce7', color: '#16a34a' }}>LOW RISK ({riskVal}%)</span>;
                  if (riskVal >= 70) {
                    riskBadge = <span style={{ padding: '4px 9px', borderRadius: '5px', fontSize: '11px', fontWeight: 800, backgroundColor: '#fee2e2', color: '#dc2626' }}>HIGH RISK ({riskVal}%)</span>;
                  } else if (riskVal >= 30) {
                    riskBadge = <span style={{ padding: '4px 9px', borderRadius: '5px', fontSize: '11px', fontWeight: 800, backgroundColor: '#fef3c7', color: '#d97706' }}>MED RISK ({riskVal}%)</span>;
                  }

                  return (
                    <React.Fragment key={pred.instance_id}>
                      <tr 
                        style={{ 
                          borderBottom: isExpanded ? 'none' : '1px solid #f1f5f9',
                          backgroundColor: isExpanded ? 'rgba(99, 102, 241, 0.06)' : 'transparent',
                          borderLeft: isExpanded ? '4px solid #6366f1' : '4px solid transparent',
                          transition: 'all 0.15s ease'
                        }}
                        onMouseEnter={(e) => !isExpanded && (e.currentTarget.style.backgroundColor = '#f8fafc')}
                        onMouseLeave={(e) => !isExpanded && (e.currentTarget.style.backgroundColor = 'transparent')}
                      >
                        <td style={{ padding: '12px 16px' }}>
                          <div style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, fontSize: '13.5px', color: '#0f172a' }}>
                            {pred.instance_id}
                          </div>
                          <div style={{ fontSize: '12px', color: '#64748b', marginTop: '2px' }}>
                            {getResourceName(pred.instance_id)}
                          </div>
                        </td>
                        <td style={{ padding: '12px 16px' }}>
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
                        <td style={{ padding: '12px 16px', color: '#0f172a', fontWeight: 700, fontSize: '13.5px' }}>
                          {getFindingTitle(pred)}
                        </td>
                        <td style={{ padding: '12px 16px' }}>
                          {getProfileBadge(profile)}
                        </td>
                        <td style={{ padding: '12px 16px' }}>
                          {optBadge}
                        </td>
                        <td style={{ padding: '12px 16px' }}>
                          {riskBadge}
                        </td>
                        <td style={{ padding: '12px 16px', textAlign: 'center' }}>
                          {resAnomCount > 0 ? (
                            <span style={{ 
                              padding: '3px 8px', 
                              borderRadius: '10px', 
                              backgroundColor: '#fee2e2', 
                              color: '#dc2626', 
                              fontWeight: 800,
                              fontSize: '11px'
                            }}>
                              {resAnomCount}
                            </span>
                          ) : (
                            <span style={{ color: '#94a3b8', fontSize: '13px' }}>0</span>
                          )}
                        </td>
                        <td style={{ padding: '12px 16px', fontWeight: 800, fontSize: '13.5px', color: '#16a34a' }}>
                          {pred.confidence ? `${(pred.confidence * 100).toFixed(0)}%` : `${Math.round((1 - (pred.performance_risk_score ?? 0.06)) * 100)}%`}
                        </td>
                        <td style={{ padding: '12px 16px', color: '#64748b', fontSize: '13px', whiteSpace: 'nowrap' }}>
                          {formatRelativeTime(evalTimestamp)}
                        </td>
                        <td style={{ padding: '12px 16px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                          <button
                            onClick={() => handleViewDetails(pred.instance_id)}
                            style={{
                              backgroundColor: isExpanded ? 'rgba(99, 102, 241, 0.2)' : 'rgba(99, 102, 241, 0.08)',
                              color: '#6366f1',
                              border: '1px solid #c7d2fe',
                              borderRadius: '6px',
                              padding: '6px 14px',
                              fontSize: '12px',
                              fontWeight: 700,
                              cursor: 'pointer',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '5px',
                              transition: 'all 0.15s ease'
                            }}
                          >
                            <Eye size={13} />
                            {isExpanded ? 'Hide Details' : 'View Details'}
                          </button>
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr>
                          <td colSpan={10} style={{ padding: '12px 16px 22px 16px', backgroundColor: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
                            <div className="details-panel-container" style={{
                              backgroundColor: '#ffffff',
                              border: '1.5px solid #818cf8',
                              borderRadius: '10px',
                              boxShadow: '0 4px 16px rgba(99, 102, 241, 0.08)',
                              padding: '20px 24px',
                              margin: '6px 0 12px 0',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '16px'
                            }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid #e2e8f0', paddingBottom: '12px' }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                  <div style={{
                                    width: '34px',
                                    height: '34px',
                                    borderRadius: '8px',
                                    backgroundColor: '#eef2ff',
                                    display: 'flex',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    color: '#6366f1',
                                    border: '1px solid #c7d2fe'
                                  }}>
                                    <Eye size={17} />
                                  </div>
                                  <div>
                                    <div style={{ fontSize: '11px', color: '#475569', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                                      Resource Intelligence & Telemetry Assessment
                                    </div>
                                    <div style={{ fontSize: '14px', fontWeight: 800, color: '#0f172a', display: 'flex', alignItems: 'center', gap: '8px', marginTop: '2px' }}>
                                      <span style={{ fontFamily: 'var(--font-mono)' }}>{pred.instance_id}</span>
                                      <span style={{ fontSize: '12px', color: '#64748b', fontWeight: 500 }}>({getResourceName(pred.instance_id)})</span>
                                    </div>
                                  </div>
                                </div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                  <span style={{
                                    padding: '5px 12px',
                                    borderRadius: '6px',
                                    fontSize: '11px',
                                    fontWeight: 800,
                                    backgroundColor: '#eef2ff',
                                    color: '#4f46e5',
                                    border: '1px solid #c7d2fe'
                                  }}>
                                    Action: {getRecommendationText(pred)}
                                  </span>
                                  <button
                                    onClick={() => handleViewDetails(pred.instance_id)}
                                    style={{
                                      background: '#f1f5f9',
                                      border: '1px solid #cbd5e1',
                                      borderRadius: 'var(--radius-sm)',
                                      color: '#334155',
                                      fontSize: '12px',
                                      fontWeight: 700,
                                      padding: '5px 12px',
                                      cursor: 'pointer',
                                      display: 'flex',
                                      alignItems: 'center',
                                      gap: '4px',
                                      transition: 'all 0.15s ease'
                                    }}
                                  >
                                    Close Details
                                  </button>
                                </div>
                              </div>
                              {renderResourceDetailsPanel(pred)}
                            </div>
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
    </div>
  );
};
