import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import api from '../lib/api';
import logo from '../assets/logo.png';
import {
  ArrowLeft,
  ShieldCheck,
  Building2,
  FileText,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RefreshCw,
  Sparkles,
  Lock,
  Download,
  MessageSquare,
  Send
} from 'lucide-react';
import OfficerPolicyAssistant from '../components/OfficerPolicyAssistant';
import { useAuth } from '../context/AuthContext';
import useJob from '../hooks/useJob';
import NotificationBell from '../components/NotificationBell';

const REASON_CODES = [
  ['LOW_SCORE', 'Low credit score'],
  ['LOW_DSCR', 'Low cash-flow coverage'],
  ['INSUFFICIENT_HISTORY', 'Insufficient history'],
  ['DOCUMENT_ISSUE', 'Document issue'],
  ['HIGH_EXISTING_DEBT', 'High existing debt'],
  ['POLICY_EXCLUSION', 'Policy exclusion'],
  ['OTHER', 'Other'],
];
const REQUEST_DOCUMENT_TYPES = ['BANK_STATEMENT', 'GST_RETURN', 'KYC', 'OTHER'];

function ApplicationDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const isBankAdmin = user?.role === 'BANK_ADMIN';

  const [appData, setAppData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailError, setDetailError] = useState('');
  const [activeTab, setActiveTab] = useState('overview');
  const [newNote, setNewNote] = useState('');
  const [rerunningScore, setRerunningScore] = useState(false);
  const [decisionAction, setDecisionAction] = useState('APPROVE');
  const [reasonCodes, setReasonCodes] = useState([]);
  const [rejectionReason, setRejectionReason] = useState('');
  const [justification, setJustification] = useState('');
  const [requestInfo, setRequestInfo] = useState('');
  const [requestedDocumentTypes, setRequestedDocumentTypes] = useState([]);
  const [requestDueDate, setRequestDueDate] = useState('');
  const [openRequestCount, setOpenRequestCount] = useState(0);
  const [disbursement, setDisbursement] = useState(null);
  const [disbursementError, setDisbursementError] = useState('');
  const [disbursementLoading, setDisbursementLoading] = useState(false);
  const [memo, setMemo] = useState(null);
  const [memoLanguage, setMemoLanguage] = useState('en-IN');
  const [memoLoading, setMemoLoading] = useState(false);
  const [memoError, setMemoError] = useState('');
  const [memoWarning, setMemoWarning] = useState(false);
  const [audioUrl, setAudioUrl] = useState('');
  const [audioLoading, setAudioLoading] = useState(false);
  const [memoJobId, setMemoJobId] = useState(null);
  const [translationJobId, setTranslationJobId] = useState(null);
  const [audioJobId, setAudioJobId] = useState(null);
  const memoJob = useJob(memoJobId);
  const translationJob = useJob(translationJobId);
  const audioJob = useJob(audioJobId);
  const [policyCheck, setPolicyCheck] = useState(null);
  const [policyLoading, setPolicyLoading] = useState(false);
  const [policyQuestion, setPolicyQuestion] = useState('');
  const [policyAnswer, setPolicyAnswer] = useState(null);
  const [policyError, setPolicyError] = useState('');
  const [assistantOpen, setAssistantOpen] = useState(false);
  // Task 2+6: optimistic-lock version & conflict toast
  const [appVersion, setAppVersion] = useState(0);
  const [conflictError, setConflictError] = useState('');

  // Task 6: actions allowed per status (server enforces; this just hides unavailable buttons)
  const ACTIONS_FOR_STATUS = {
    SUBMITTED:               ['APPROVE', 'REJECT', 'REQUEST_INFO'],
    UNDER_REVIEW:            ['APPROVE', 'COUNTER_OFFER', 'REJECT', 'REQUEST_INFO', 'ESCALATE'],
    PRE_APPROVED:            ['APPROVE', 'REJECT', 'REQUEST_INFO', 'ESCALATE'],
    PENDING_SECOND_APPROVAL: ['SECOND_APPROVE', 'REJECT', 'ESCALATE'],
    INFO_REQUESTED:          [],
    ESCALATED:               ['APPROVE', 'REJECT'],
    APPROVED:                [],
    DISBURSING:              [],
    DISBURSED:               [],
    DISBURSEMENT_FAILED:     [],
    RETRYING:                [],
    FAILED_FINAL:            [],
    REJECTED:                [],
    COUNTER_OFFERED:         ['APPROVE', 'REJECT'],
  };

  function getAllowedActions(currentStatus, role) {
    const base = ACTIONS_FOR_STATUS[currentStatus] || [];
    if (role === 'BANK_ADMIN') return [];
    if (role === 'JUNIOR_UNDERWRITER') {
      return base.filter(a => ['REQUEST_INFO', 'ESCALATE', 'APPROVE', 'COUNTER_OFFER'].includes(a));
    }
    return base;
  }

  const loadMemo = async (language = memoLanguage) => {
    setMemoLoading(true);
    setMemoWarning(false);
    setMemoError('');
    setMemoJobId(null);
    setTranslationJobId(null);
    try {
      if (language === 'en-IN') {
        try {
          const response = await api.get(`/api/applications/${id}/explanation/`);
          setMemo(response.data.memo || response.data);
          setMemoLoading(false);
          return;
        } catch (cachedError) {
          if (cachedError.response?.status !== 404) throw cachedError;
        }
        const response = await api.post(`/api/applications/${id}/explanation/`, {});
        setMemoJobId(response.data.job_id);
      } else {
        const response = await api.get(
          `/api/applications/${id}/explanation/localized?lang=${language}`
        );
        setTranslationJobId(response.data.job_id);
      }
    } catch (error) {
      setMemoError(error.response?.data?.error || 'Unable to start the memo job.');
      setMemoLoading(false);
    }
  };

  const loadAudio = async () => {
    setAudioLoading(true);
    setAudioJobId(null);
    try {
      const response = await api.get(
        `/api/applications/${id}/explanation/audio?lang=${memoLanguage}`
      );
      setAudioJobId(response.data.job_id);
    } catch (error) {
      setMemoError(error.response?.data?.error || 'Unable to start the audio job.');
      setAudioLoading(false);
    }
  };

  // Apply completed background jobs in the same shapes the endpoints used to return.
  useEffect(() => {
    if (memoJob.jobId !== memoJobId || memoJob.pending) return;
    setMemoLoading(false);
    if (memoJob.success && memoJob.result) setMemo(memoJob.result);
    else if (memoJob.error) setMemoError(memoJob.error);
  }, [memoJob, memoJobId]);

  useEffect(() => {
    if (translationJob.jobId !== translationJobId || translationJob.pending) return;
    setMemoLoading(false);
    if (translationJob.success && translationJob.result) {
      setMemo(translationJob.result.memo || translationJob.result);
      setMemoWarning(Boolean(translationJob.result.warning));
    } else if (translationJob.error) {
      setMemoError(translationJob.error);
    }
  }, [translationJob, translationJobId]);

  useEffect(() => {
    if (audioJob.jobId !== audioJobId || audioJob.pending) return;
    setAudioLoading(false);
    if (audioJob.success && audioJob.result?.audio_base64) {
      const binary = atob(audioJob.result.audio_base64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
      const blob = new Blob([bytes], { type: audioJob.result.content_type || 'audio/wav' });
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      setAudioUrl(URL.createObjectURL(blob));
    } else if (audioJob.error) {
      setMemoError(audioJob.error);
    }
  }, [audioJob, audioJobId]);

  const runPolicyCheck = async () => {
    setPolicyLoading(true);
    setPolicyError('');
    try {
      const response = await api.post(
        `/api/officer/applications/${id}/policy-check`,
        {}
      );
      setPolicyCheck(response.data);
    } catch (error) {
      setPolicyError(error.response?.data?.error || 'Unable to run the policy check.');
    } finally {
      setPolicyLoading(false);
    }
  };

  const askPolicyAssistant = async () => {
    if (!policyQuestion.trim()) return;
    setPolicyLoading(true);
    try {
      const response = await api.post(
        '/api/officer/policy-assistant',
        { question: policyQuestion, application_id: id }
      );
      setPolicyAnswer(response.data);
    } finally {
      setPolicyLoading(false);
    }
  };

  useEffect(() => () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl);
  }, [audioUrl]);

  const downloadDecisionReport = async () => {
    const response = await api.get(`/api/applications/${id}/decision-report/`, {
      responseType: 'blob',
    });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement('a');
    link.href = url;
    link.download = `creditflow-decision-${id}.pdf`;
    link.click();
    URL.revokeObjectURL(url);
  };

  useEffect(() => {
    fetchApplicationDetail();
  }, [id]);

  useEffect(() => {
    api.get('/api/underwriter/info-requests/open/')
      .then((res) => setOpenRequestCount(res.data?.count || 0))
      .catch(() => {});
  }, [id]);

  useEffect(() => {
    const refreshApplication = () => fetchApplicationDetail(true);
    const refreshInterval = window.setInterval(refreshApplication, 10000);
    window.addEventListener('focus', refreshApplication);
    return () => {
      window.clearInterval(refreshInterval);
      window.removeEventListener('focus', refreshApplication);
    };
  }, [id]);

  useEffect(() => {
    let timer;
    const pollDisbursement = async () => {
      try {
        const response = await api.get(`/api/applications/${id}/disburse/`);
        const current = response.data.disbursement;
        setDisbursement(current);
        if (current?.status === 'PROCESSING' || current?.status === 'RETRYING') {
          timer = setTimeout(pollDisbursement, 5000);
        }
      } catch (error) {
        setDisbursementError('Unable to load disbursement status.');
      }
    };
    if (isBankAdmin) return;
    if (appData?.status === 'APPROVED' || appData?.status === 'DISBURSING' ||
        appData?.status === 'DISBURSED' || appData?.status === 'DISBURSEMENT_FAILED') {
      pollDisbursement();
    }
    return () => clearTimeout(timer);
  }, [id, appData?.status]);

  const startDisbursement = async () => {
    setDisbursementLoading(true);
    setDisbursementError('');
    try {
      const response = await api.post(
        `/api/applications/${id}/disburse/`,
        {},
        { headers: { 'Idempotency-Key': `loan-${id}` } }
      );
      setDisbursement(response.data.disbursement);
      setAppData(prev => ({ ...prev, status: 'DISBURSING' }));
    } catch (error) {
      setDisbursementError(error.response?.data?.error?.message || 'Unable to start disbursement.');
    } finally {
      setDisbursementLoading(false);
    }
  };

  const retryDisbursement = async () => {
    setDisbursementLoading(true);
    setDisbursementError('');
    try {
      const response = await api.post(`/api/applications/${id}/disburse/retry/`, {});
      setDisbursement(response.data.disbursement);
      setAppData(prev => ({ ...prev, status: 'DISBURSING' }));
    } catch (error) {
      setDisbursementError(error.response?.data?.error?.message || 'Unable to retry disbursement.');
    } finally {
      setDisbursementLoading(false);
    }
  };

  const fetchApplicationDetail = async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await api.get(`/api/applications/${id}/`);
      setAppData(res.data);
      // Task 2: track version for optimistic locking
      if (res.data?.version !== undefined) setAppVersion(res.data.version);
    } catch (err) {
      setDetailError(
        err.response?.status === 403
          ? 'You do not have permission to view this application.'
          : err.response?.status === 404
            ? 'This application was not found.'
            : 'Unable to load this application.'
      );
      if (!silent) setAppData(null);
      return;
      // Robust mock fallback matching all requirements
      setAppData({
        id: id || 101,
        status: 'UNDER_REVIEW',
        requested_amount: 120000,
        approved_amount: 90000,
        currency: 'USD',
        tenure_months: 36,
        loan_purpose: 'Equipment Purchase & Working Capital',
        applicant: {
          name: 'David Miller',
          email: 'david@apexlogistics.com',
          company_name: 'Apex Logistics & Supply',
          industry: 'Manufacturing & Transport',
          gst_pan_masked: 'GSTIN: 36••••••••••2Z9 | PAN: AB•••••12F',
          annual_revenue: 540000,
          monthly_cashflow: 41000
        },
        credit_score_data: {
          score: 685,
          max_score: 850,
          tier: 'Tier B - Moderate Risk',
          model_version: 'XGBoost_v3.4_SHAP',
          history: [
            { version: 'v3.2', score: 672, date: '2026-07-10' },
            { version: 'v3.4', score: 685, date: '2026-08-30' }
          ]
        },
        shap_factors: {
          contributions: [
            { feature: 'Monthly Inbound Cashflow Stability', impact: '+45 pts', direction: 'positive', plain_text: 'Consistent inflows from logistics contracts support repayment.' },
            { feature: 'Existing Equipment Debt Obligations', impact: '-30 pts', direction: 'negative', plain_text: 'High revolving commercial loan limits reduce net liquidity.' },
            { feature: 'GST Filing Regularity', impact: '+25 pts', direction: 'positive', plain_text: 'Filed on-time for the past 12 consecutive quarters.' },
            { feature: 'Industry Risk Multiplier', impact: '-10 pts', direction: 'negative', plain_text: 'Transport sector experiences seasonal fuel cost volatility.' }
          ],
          rule_adjustments: []
        },
        dscr_breakdown: {
          current_dscr: 1.32,
          policy_minimum: 1.25,
          net_operating_income: 145000,
          total_debt_service: 109800,
          status: 'PASS'
        },
        documents: [
          { id: 1, name: '12_Month_Bank_Statement.pdf', type: 'PDF', size: '2.4 MB', verified: true },
          { id: 2, name: 'GST_Returns_FY25_26.pdf', type: 'PDF', size: '1.8 MB', verified: true },
          { id: 3, name: 'Equipment_Vendor_Invoice.pdf', type: 'PDF', size: '850 KB', verified: false }
        ],
        comparable_applications: [
          { id: 92, company: 'Metro Freight Co.', amount: 150000, score: 690, outcome: 'APPROVED' },
          { id: 84, company: 'Swiftline Carriers', amount: 100000, score: 675, outcome: 'APPROVED' },
          { id: 71, company: 'Highway Transit', amount: 130000, score: 660, outcome: 'REJECTED' }
        ],
        notes: [
          { id: 1, author: 'Officer Smith', text: 'Verified equipment quote with vendor directly.', timestamp: 'Aug 30, 2026 11:00 AM' }
        ],
        timeline: [
          { action: 'Application Submitted', actor: 'David Miller', timestamp: 'Aug 30, 2026 10:15 AM' },
          { action: 'Automated XGBoost Scoring Executed', actor: 'System ML Engine', timestamp: 'Aug 30, 2026 10:16 AM' },
          { action: 'Assigned to Senior Underwriter', actor: 'Admin Router', timestamp: 'Aug 30, 2026 10:20 AM' }
        ]
      });
    } finally {
      if (!silent) setLoading(false);
    }
  };

  const handleRerunScore = async () => {
    setRerunningScore(true);
    try {
      const response = await api.post(`/api/applications/${id}/score/`, {});
      await fetchApplicationDetail();
      if (response.data?.model_version) {
        setToastMessage(`Score re-run with ${response.data.model_version}`);
      }
    } finally {
      setRerunningScore(false);
    }
  };

  const handleAddNote = async () => {
    if (!newNote.trim()) return;
    try {
      await api.post(`/api/applications/${id}/notes/`, { text: newNote });
      setNewNote('');
      await fetchApplicationDetail();
    } catch (error) {
      alert(error.response?.data?.error?.message || 'Unable to save note.');
    }
  };

  // Decision Modal Form Section snippet for ApplicationDetail.jsx or modal


const handleExecuteDecision = async () => {
  try {
    const payload = {
      action: decisionAction,
      approved_amount: appData.approved_amount,
      tenure_months: appData.tenure_months,
      interest_rate: 9.5,
      reason_codes: reasonCodes,
      notes: decisionAction === 'REQUEST_INFO' ? requestInfo : decisionAction === 'REJECT' ? rejectionReason : newNote,
      ml_override_justification: justification,
      version: appVersion,
    };

    const res = await api.post(`/api/applications/${id}/decision/`, payload);
    if (res.data?.version !== undefined) setAppVersion(res.data.version);
    alert(res.data.message);
  } catch (err) {
    if (err.response?.status === 409) {
      setConflictError('This application was updated by someone else. Reload.');
    }
    console.error("Decision submission error:", err);
  }
};

  if (loading) {
    return (
      <div className="officer-light min-h-screen bg-[var(--cf-page)] text-slate-800 flex items-center justify-center">
        <RefreshCw className="w-8 h-8 animate-spin text-[#26e6b6]" />
      </div>
    );
  }
  if (!appData) {
    return (
      <div className="officer-light min-h-screen bg-[var(--cf-page)] text-slate-800 flex flex-col items-center justify-center gap-4">
        <AlertTriangle className="h-10 w-10 text-amber-400" />
        <p>{detailError || 'Application details are unavailable.'}</p>
        <button onClick={() => navigate('/loan-officer-dashboard')} className="rounded-lg bg-[#26e6b6] px-4 py-2 font-bold text-slate-950">
          Back to applications
        </button>
      </div>
    );
  }

  return (
    <div className="officer-light min-h-screen bg-[var(--cf-page)] text-slate-800 font-sans flex flex-col">

      {/* Top Header */}
      <header className="border-b border-slate-800 bg-[#111726]/90 backdrop-blur-md px-6 py-4 flex items-center justify-between sticky top-0 z-20">
        <div className="flex items-center gap-4">
          <button
            onClick={() => navigate('/loan-officer-dashboard')}
            className="p-2 rounded-xl bg-slate-800 text-slate-300 hover:text-white hover:bg-slate-700 transition"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <img src={logo} alt="CreditFlow" className="h-8 w-auto object-contain" />
          <div>
            <h1 className="text-base font-bold text-white flex items-center gap-2">
              Application #{appData.id} — {appData.applicant.company_name}
            </h1>
            <p className="text-[11px] text-slate-400">Detailed Underwriting & Risk Analysis Console</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <NotificationBell />
          {openRequestCount > 0 && (
            <span className="px-3 py-1.5 rounded-full bg-blue-500/15 border border-blue-400/40 text-[11px] font-bold text-blue-200">
              {openRequestCount} open info request{openRequestCount === 1 ? '' : 's'}
            </span>
          )}
          <button
            onClick={downloadDecisionReport}
            className="flex items-center gap-1.5 px-3 py-2 bg-[#182032] border border-slate-700 rounded-xl text-xs font-bold text-slate-300 hover:text-white transition"
          >
            <Download className="w-4 h-4 text-[#26e6b6]" />
            <span>Download Report PDF</span>
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 p-6 md:p-10 max-w-7xl mx-auto w-full space-y-8">
        <div className="flex justify-end">
          <button onClick={() => setAssistantOpen(true)} className="flex items-center gap-2 rounded-xl bg-[#26e6b6] px-4 py-2 text-xs font-bold text-slate-950">
            <MessageSquare size={15} /> Policy Assistant
          </button>
        </div>
        {assistantOpen && (
          <OfficerPolicyAssistant
            applicationId={id}
            applicationLabel={`${appData.applicant.company_name} #${appData.id}`}
            onClose={() => setAssistantOpen(false)}
          />
        )}

        {/* Header Summary Card */}
        <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl grid grid-cols-1 md:grid-cols-4 gap-6">
          <div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">Applicant / Company</span>
            <p className="text-lg font-extrabold text-white mt-1">{appData.applicant.company_name}</p>
            <p className="text-xs text-slate-400">{appData.applicant.name} • {appData.applicant.email}</p>
            <p className="text-[11px] text-[#26e6b6] mt-1 font-mono flex items-center gap-1">
              <Lock className="w-3 h-3" /> {appData.applicant.gst_pan_masked}
            </p>
          </div>

          <div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">Requested Capital</span>
            <p className="text-2xl font-extrabold text-white mt-1">
              {appData.currency === 'INR' ? '₹' : '$'}{appData.requested_amount.toLocaleString()}
            </p>
            <p className="text-xs text-slate-400">{appData.loan_purpose} ({appData.tenure_months} mos)</p>
          </div>

          <div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">ML Score & Tier</span>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-2xl font-extrabold text-emerald-400">{appData.credit_score_data.score}</span>
              <span className="text-xs text-slate-400">/ 850</span>
            </div>
            <p className="text-xs font-semibold text-[#26e6b6] mt-0.5">{appData.credit_score_data.tier}</p>
          </div>

          <div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">DSCR vs Policy Min</span>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-2xl font-extrabold text-white">{appData.dscr_breakdown.current_dscr}x</span>
              <span className="px-2 py-0.5 bg-emerald-500/20 text-emerald-400 rounded-md text-[10px] font-bold border border-emerald-500/30">
                Min {appData.dscr_breakdown.policy_minimum}x (PASS)
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">NOI: ${appData.dscr_breakdown.net_operating_income.toLocaleString()}</p>
          </div>
        </div>

        {/* Data Provenance Panel */}
        {appData.data_provenance && (
          <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-[#26e6b6]" />
                <h3 className="text-sm font-bold text-white uppercase tracking-wider">Data Provenance</h3>
              </div>
              <span className={`px-2.5 py-1 rounded-full text-[10px] font-bold border ${
                appData.data_provenance.is_verified
                  ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
                  : 'bg-amber-500/20 text-amber-400 border-amber-500/30'
              }`}>
                {appData.data_provenance.is_verified ? 'Verified (3+ Mos)' : 'Unverified / Incomplete'}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="bg-[#182032] border border-slate-700/60 rounded-2xl p-4">
                <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">Verified Total</span>
                <p className="text-xl font-extrabold text-emerald-400 mt-1">
                  ${(appData.data_provenance.verified_total || 0).toLocaleString('en-US', { minimumFractionDigits: 2 })}
                </p>
                <p className="text-[10px] text-slate-400 mt-0.5">{appData.data_provenance.verified_count || 0} verified transactions</p>
              </div>
              <div className="bg-[#182032] border border-slate-700/60 rounded-2xl p-4">
                <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">Unverified Total</span>
                <p className="text-xl font-extrabold text-amber-400 mt-1">
                  ${(appData.data_provenance.unverified_total || 0).toLocaleString('en-US', { minimumFractionDigits: 2 })}
                </p>
                <p className="text-[10px] text-slate-400 mt-0.5">{appData.data_provenance.unverified_count || 0} self-entered (excluded from score)</p>
              </div>
              <div className="bg-[#182032] border border-slate-700/60 rounded-2xl p-4">
                <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">Months Covered</span>
                <p className="text-xl font-extrabold text-white mt-1">
                  {appData.data_provenance.months_covered || 0} Month{appData.data_provenance.months_covered === 1 ? '' : 's'}
                </p>
                <p className="text-[10px] text-slate-400 mt-0.5">3 distinct verified months required for auto-approval</p>
              </div>
            </div>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="flex items-center gap-3 border-b border-slate-800 pb-3">
          {['overview', 'scorecard', 'financials', 'documents', 'timeline'].map(tab => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-4 py-2 rounded-xl text-xs font-bold capitalize transition ${
                activeTab === tab
                  ? 'bg-[#26e6b6] text-slate-950 shadow-md'
                  : 'bg-[#141b2d] text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>

        {/* Tab 1: Overview & SHAP Explanation */}
        {activeTab === 'overview' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            
            {/* SHAP Plain-English Explanations */}
            <div className="lg:col-span-2 bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-[#26e6b6]" /> Explainable AI (SHAP) - Top Factors
                </h3>
                <span className="text-xs text-slate-400">Model: {appData.credit_score_data.model_version}</span>
              </div>
              <p className="text-xs text-slate-400">Plain-English attribution of features influencing the automated credit score.</p>

              <div className="rounded-2xl border border-[#26e6b6]/30 bg-[#26e6b6]/5 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-bold text-white">AI credit memo</h4>
                  <div className="flex items-center gap-2">
                    <select value={memoLanguage} onChange={(event) => {
                      setMemoLanguage(event.target.value);
                      loadMemo(event.target.value);
                    }} className="bg-[#182032] border border-slate-700 rounded-lg px-2 py-1 text-xs text-white">
                      <option value="en-IN">English</option>
                      <option value="hi-IN">Hindi</option>
                      <option value="mr-IN">Marathi</option>
                    </select>
                    <button onClick={() => loadMemo()} disabled={memoLoading}
                      className="px-3 py-1 bg-[#26e6b6] text-slate-950 rounded-lg text-xs font-bold disabled:opacity-50">
                      {memoLoading ? 'Loading...' : 'Generate'}
                    </button>
                  </div>
                </div>
                <p className="text-[11px] text-slate-400">AI-generated explanation. The decision is made by the scoring model.</p>
                {memoError && <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-[11px] text-rose-300">{memoError}</p>}
                {memoWarning && <p className="text-[11px] text-amber-300 bg-amber-400/10 border border-amber-400/30 rounded-lg p-2">Translation numbers could not be verified; English is shown.</p>}
                {memo?.fidelity && <p className={`text-[11px] ${memo.fidelity.numbers_preserved ? 'text-emerald-300' : 'text-amber-300'}`}>
                  Number check: {memo.fidelity.numbers_preserved ? 'passed' : 'warning'}
                </p>}
                {memo && <div className="space-y-2 text-xs">
                  <p className="text-slate-200">{memo.decision_summary}</p>
                  <div className="space-y-1">
                    {memo.risk_factors?.map((factor) => (
                      <p key={factor.feature} className="text-slate-300"><strong>{factor.feature}</strong>: {factor.explanation} <span className="text-[#26e6b6]">({factor.impact})</span></p>
                    ))}
                  </div>
                  <ul className="list-disc list-inside text-slate-300">
                    {memo.improvement_tips?.map((tip) => <li key={tip}>{tip}</li>)}
                  </ul>
                  {memo.policy_citations?.length > 0 && (
                    <div className="text-[11px] text-slate-400">
                      Policy citations: {memo.policy_citations.map((citation) => (
                        <span key={citation.clause_id} className="inline-block rounded bg-slate-700 px-2 py-1 mr-1">
                          {citation.clause_id} · {citation.heading}
                        </span>
                      ))}
                    </div>
                  )}
                  {memoLanguage !== 'en-IN' && <button onClick={loadAudio} disabled={audioLoading}
                    className="px-3 py-1 border border-slate-700 rounded-lg text-xs text-white disabled:opacity-50">
                    {audioLoading ? 'Preparing audio...' : 'Play translated audio'}
                  </button>}
                  {audioUrl && <audio controls src={audioUrl} className="w-full" />}
                </div>}
                <button onClick={runPolicyCheck} disabled={policyLoading}
                  className="mt-3 px-3 py-1 border border-slate-700 rounded-lg text-xs text-white disabled:opacity-50">
                  {policyLoading ? 'Checking policy...' : policyCheck ? 'Re-run policy check' : 'Run policy check'}
                </button>
                {policyError && <p className="mt-2 text-[11px] text-rose-300">{policyError}</p>}
                <p className="text-[11px] text-slate-500">AI-assisted. The decision is made by the officer and the scoring model.</p>
                {policyCheck && <div className="mt-2 space-y-1 text-xs text-slate-300">
                  {policyCheck.matched_clauses?.map((clause) => (
                    <details key={clause.clause_id} className="rounded border border-slate-700 p-2">
                      <summary>{clause.clause_id} · {clause.heading}</summary>
                      <p className="mt-1 text-slate-400">{clause.text}</p>
                    </details>
                  ))}
                  {policyCheck.suggested_review_flags?.length > 0 && (
                    <div className="rounded-lg border border-amber-400/30 bg-amber-400/10 p-2 text-amber-200">
                      <strong>Suggested review flags:</strong> {policyCheck.suggested_review_flags.join(', ')}
                    </div>
                  )}
                  <p className="text-slate-500">{policyCheck.disclaimer}</p>
                </div>}
              </div>

              <div className="space-y-3 mt-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wide">Feature contributions (TreeSHAP)</h3>
                  <span className="text-[10px] text-slate-500">
                    {appData.credit_score_data?.model_version}
                  </span>
                </div>
                {(appData.shap_factors?.contributions || []).map((factor, idx) => (
                  <div key={idx} className="p-4 bg-[#182032] rounded-2xl border border-slate-800 flex items-center justify-between gap-4">
                    <div>
                      <h4 className="text-xs font-bold text-white">{factor.feature}</h4>
                      <p className="text-[11px] text-slate-400 mt-0.5">{factor.plain_text}</p>
                    </div>
                    <span className={`px-3 py-1 rounded-xl text-xs font-extrabold whitespace-nowrap ${
                      factor.direction === 'positive' ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' : 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
                    }`}>
                      {factor.impact}
                    </span>
                  </div>
                ))}
                {(appData.shap_factors?.rule_adjustments || []).length > 0 && (
                  <div className="p-4 bg-[#182032] rounded-2xl border border-slate-800">
                    <h4 className="text-xs font-bold text-white">Rule-based adjustments (max ±40 pts)</h4>
                    <ul className="mt-1.5 space-y-1">
                      {appData.shap_factors.rule_adjustments.map((adj) => (
                        <li key={adj.id} className="flex items-center justify-between text-[11px] text-slate-300">
                          <span>{adj.name}</span>
                          <span className={adj.impact >= 0 ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                            {adj.impact >= 0 ? `+${adj.impact}` : adj.impact} pts
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>

            {/* Comparable Past Applications */}
            <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
              <h3 className="text-base font-bold text-white">Comparable Past Loans</h3>
              <p className="text-xs text-slate-400">Similar risk profiles evaluated previously.</p>

              <div className="space-y-3 mt-3">
                {appData.comparable_applications.map(comp => (
                  <div key={comp.id} className="p-3.5 bg-[#182032] rounded-xl border border-slate-800 text-xs flex items-center justify-between">
                    <div>
                      <p className="font-bold text-white">{comp.company}</p>
                      <p className="text-[10px] text-slate-400">${comp.requested_amount.toLocaleString()} • Score {comp.score}</p>
                    </div>
                    <span className="px-2 py-1 bg-emerald-500/20 text-emerald-400 rounded-md font-bold text-[10px]">
                      {comp.outcome}
                    </span>
                  </div>
                ))}
              </div>
            </div>

          </div>
        )}

        {/* Tab 2: Credit Score Gauge & Re-run History */}
        {activeTab === 'scorecard' && (
          <div className="bg-[#111726] border border-slate-800 rounded-3xl p-8 shadow-xl grid grid-cols-1 md:grid-cols-2 gap-8">
            <div className="space-y-6">
              <h3 className="text-xl font-bold text-white">XGBoost Credit Scorecard</h3>
              <div className="p-6 bg-[#182032] rounded-2xl border border-slate-800 flex flex-col items-center justify-center text-center">
                <span className="text-xs text-slate-400 uppercase tracking-widest font-bold">Calculated Credit Score</span>
                <div className="text-6xl font-black text-[#26e6b6] my-3">{appData.credit_score_data.score}</div>
                <span className="px-3 py-1 bg-slate-800 rounded-full text-xs font-bold text-slate-300">
                  {appData.credit_score_data.tier}
                </span>
                <button
                  onClick={handleRerunScore}
                  disabled={rerunningScore}
                  className="mt-6 px-5 py-2.5 bg-[#26e6b6] text-slate-950 font-bold rounded-xl text-xs hover:bg-[#1fc49a] transition flex items-center gap-2"
                >
                  <RefreshCw className={`w-4 h-4 ${rerunningScore ? 'animate-spin' : ''}`} />
                  <span>{rerunningScore ? 'Re-running ML Model...' : 'Re-run Credit Score'}</span>
                </button>
              </div>
            </div>

            <div className="space-y-4">
              <h3 className="text-base font-bold text-white">Score Version History</h3>
              <div className="space-y-2">
                {appData.credit_score_data.history.map((h, i) => (
                  <div key={i} className="p-4 bg-[#182032] rounded-xl border border-slate-800 flex items-center justify-between text-xs">
                    <div>
                      <p className="font-bold text-white">Model Version: {h.version}</p>
                      <p className="text-[10px] text-slate-400">Evaluated on {h.date}</p>
                    </div>
                    <span className="text-base font-extrabold text-emerald-400">{h.score} / 850</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Tab 3: Financials Chart & DSCR Breakdown */}
        {activeTab === 'financials' && (
          <div className="bg-[#111726] border border-slate-800 rounded-3xl p-8 shadow-xl space-y-6">
            <h3 className="text-xl font-bold text-white">12-Month Financial Snapshot & DSCR Policy Compliance</h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="p-5 bg-[#182032] rounded-2xl border border-slate-800">
                <span className="text-xs text-slate-400">Net Operating Income (NOI)</span>
                <p className="text-2xl font-bold text-white mt-1">${appData.dscr_breakdown.net_operating_income.toLocaleString()}</p>
              </div>
              <div className="p-5 bg-[#182032] rounded-2xl border border-slate-800">
                <span className="text-xs text-slate-400">Total Annual Debt Service</span>
                <p className="text-2xl font-bold text-white mt-1">${appData.dscr_breakdown.total_debt_service.toLocaleString()}</p>
              </div>
              <div className="p-5 bg-[#182032] rounded-2xl border border-slate-800">
                <span className="text-xs text-slate-400">Calculated DSCR Ratio</span>
                <p className="text-2xl font-bold text-emerald-400 mt-1">{appData.dscr_breakdown.current_dscr}x</p>
              </div>
            </div>
            <div className="bg-[#182032] rounded-2xl border border-slate-800 p-5">
              <div className="flex items-center justify-between mb-4">
                <span className="text-xs font-bold text-slate-300">Monthly revenue and operating expenses</span>
                <span className="text-[10px] text-slate-500">Last 12 months</span>
              </div>
              <div className="h-40 flex items-end gap-2">
                {appData.financials.map((month) => {
                  const maxRevenue = Math.max(...appData.financials.map((item) => item.revenue), 1);
                  return (
                    <div key={month.month} className="flex-1 h-full flex items-end gap-0.5" title={`${month.month}: ${month.revenue.toLocaleString()}`}>
                      <div className="w-1/2 bg-[#26e6b6] rounded-t-sm" style={{ height: `${month.revenue / maxRevenue * 100}%` }} />
                      <div className="w-1/2 bg-amber-400/70 rounded-t-sm" style={{ height: `${month.operating_expenses / maxRevenue * 100}%` }} />
                    </div>
                  );
                })}
              </div>
              <div className="flex justify-end gap-4 text-[10px] text-slate-400 mt-3">
                <span><i className="inline-block w-2 h-2 bg-[#26e6b6] rounded-sm mr-1" />Revenue</span>
                <span><i className="inline-block w-2 h-2 bg-amber-400 rounded-sm mr-1" />Expenses</span>
              </div>
            </div>
          </div>
        )}

        {/* Tab 4: Documents Verification */}
        {activeTab === 'documents' && (
          <div className="bg-[#111726] border border-slate-800 rounded-3xl p-8 shadow-xl space-y-6">
            <h3 className="text-xl font-bold text-white">Uploaded Verification Documents</h3>
            <p className="text-xs text-slate-400">Documents supplied by the business owner are listed here. Verify only documents that support the application and request missing items through the action panel below.</p>
            <div className="space-y-3">
              {appData.documents.length === 0 && <p className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">No applicant documents were uploaded.</p>}
              {appData.documents.map((doc, index) => (
                <div key={doc.id || `${doc.name}-${index}`} className="p-4 bg-[#182032] rounded-2xl border border-slate-800 flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <FileText className="w-5 h-5 text-[#26e6b6]" />
                    <div>
                      <p className="font-bold text-white text-xs">{doc.name}</p>
                      <p className="text-[10px] text-slate-400">{doc.size} • Uploaded by applicant</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className={`px-3 py-1 rounded-lg text-xs font-bold ${doc.verified ? 'bg-emerald-500/20 text-emerald-400' : 'bg-amber-500/20 text-amber-400'}`}>
                      {doc.verified ? 'Verified ✓' : 'Pending Review'}
                    </span>
                    {doc.id && doc.status !== 'VERIFIED' && (
                      <button
                        onClick={async () => {
                          await api.patch(`/api/applications/${id}/documents/${doc.id}/`, { status: 'VERIFIED' });
                          fetchApplicationDetail();
                        }}
                        className="px-2 py-1 rounded-lg bg-emerald-500 text-slate-950 text-[10px] font-bold"
                      >Verify</button>
                    )}
                    {doc.id && doc.status !== 'REJECTED' && (
                      <button
                        onClick={async () => {
                          await api.patch(`/api/applications/${id}/documents/${doc.id}/`, { status: 'REJECTED', rejection_reason: 'Document requires review.' });
                          fetchApplicationDetail();
                        }}
                        className="px-2 py-1 rounded-lg bg-rose-500 text-white text-[10px] font-bold"
                      >Reject</button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 5: Timeline & Internal Notes */}
        {activeTab === 'timeline' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
              <h3 className="text-base font-bold text-white">Activity Timeline</h3>
              <div className="space-y-3">
                {appData.timeline.map((t, idx) => (
                  <div key={idx} className="p-3 bg-[#182032] rounded-xl border border-slate-800 text-xs">
                    <p className="font-bold text-white">{t.action}</p>
                    <p className="text-[10px] text-slate-400">{t.actor} • {t.timestamp}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
              <h3 className="text-base font-bold text-white">Internal Underwriter Notes</h3>
              <div className="space-y-3 max-h-60 overflow-y-auto">
                {appData.notes.map(n => (
                  <div key={n.id} className="p-3 bg-[#182032] rounded-xl border border-slate-800 text-xs">
                    <p className="text-slate-200">{n.text}</p>
                    <p className="text-[10px] text-slate-400 mt-1">{n.author} • {n.timestamp}</p>
                  </div>
                ))}
              </div>
              <div className="flex gap-2 pt-2">
                <input
                  type="text"
                  value={newNote}
                  onChange={(e) => setNewNote(e.target.value)}
                  placeholder="Add internal compliance note..."
                  className="flex-1 bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2 text-xs focus:outline-none focus:border-[#26e6b6]"
                />
                <button
                  onClick={handleAddNote}
                  className="px-4 py-2 bg-[#26e6b6] text-slate-950 font-bold rounded-xl text-xs hover:bg-[#1fc49a] transition"
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        )}

        {!isBankAdmin && (appData.status === 'APPROVED' || appData.status === 'DISBURSING' ||
         appData.status === 'DISBURSED' || appData.status === 'DISBURSEMENT_FAILED') ? (
          <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl space-y-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="text-lg font-bold text-white">Disbursement</h3>
                <p className="text-xs text-slate-400">Sandbox gateway with idempotent processing and signed webhooks.</p>
              </div>
              {appData.status === 'APPROVED' && (
                <button onClick={startDisbursement} disabled={disbursementLoading}
                  className="px-4 py-2 bg-[#26e6b6] text-slate-950 rounded-xl text-xs font-extrabold disabled:opacity-50">
                  {disbursementLoading ? 'Starting...' : 'Start disbursement'}
                </button>
              )}
              {disbursement?.status === 'RETRYING' && (
                <button onClick={retryDisbursement} disabled={disbursementLoading}
                  className="px-4 py-2 bg-amber-400 text-slate-950 rounded-xl text-xs font-extrabold disabled:opacity-50">
                  Retry
                </button>
              )}
            </div>
            <div className="grid grid-cols-4 gap-2">
              {['PROCESSING', 'DISBURSED', 'RETRYING', 'FAILED_FINAL'].map((step) => (
                <div key={step} className={`rounded-xl p-3 text-center text-[10px] font-bold ${
                  disbursement?.status === step ? 'bg-[#26e6b6] text-slate-950' : 'bg-[#182032] text-slate-500'
                }`}>
                  {step.replace('_', ' ')}
                </div>
              ))}
            </div>
            {disbursement && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs text-slate-400">
                <span>Attempt {disbursement.attempt_count} / {disbursement.max_attempts}</span>
                <span>Gateway ref: <strong className="text-white">{disbursement.gateway_reference || 'Pending'}</strong></span>
                <span>Started: {new Date(disbursement.started_at).toLocaleString()}</span>
                {disbursement.failure_reason && <span className="text-rose-400 md:col-span-3">{disbursement.failure_reason}</span>}
              </div>
            )}
            {disbursementError && <p className="text-xs text-rose-400">{disbursementError}</p>}
          </div>
        ) : null}

        {/* ================= DECISION & UNDERWRITING ACTION PANEL ================= */}
        {!isBankAdmin && (
        <div className="bg-[#111726] border border-slate-800 rounded-3xl p-6 shadow-xl space-y-6 mt-6">
        <h3 className="text-lg font-bold text-white">Underwriting Decision & Action Engine</h3>
        
        {(() => {
          const allowedActions = getAllowedActions(appData.status, user?.role);
          if (allowedActions.length === 0) {
            return (
              <p className="text-xs text-slate-400 italic">
                No actions available for status <strong className="text-white">{appData.status}</strong>.
              </p>
            );
          }
          return null;
        })()}

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            {[
            { id: 'APPROVE', label: 'Approve Loan', color: 'bg-emerald-500 text-slate-950' },
            { id: 'COUNTER_OFFER', label: 'Counter-Offer', color: 'bg-amber-400 text-slate-950' },
            { id: 'REJECT', label: 'Reject', color: 'bg-rose-500 text-white' },
            { id: 'REQUEST_INFO', label: 'Request Info', color: 'bg-blue-500 text-white' },
            { id: 'ESCALATE', label: 'Escalate', color: 'bg-purple-500 text-white' },
            { id: 'SECOND_APPROVE', label: 'Second Approve', color: 'bg-teal-500 text-white' },
            ].filter(btn => getAllowedActions(appData.status, user?.role).includes(btn.id)).map(btn => (
            <button
                key={btn.id}
                type="button"
                onClick={() => setDecisionAction(btn.id)}
                className={`py-3 rounded-xl font-bold text-xs transition border ${
                decisionAction === btn.id
                    ? `${btn.color} border-transparent shadow-lg scale-105`
                    : 'bg-[#182032] border-slate-800 text-slate-400 hover:border-slate-700'
                }`}
            >
                {btn.label}
            </button>
            ))}
        </div>

        {(decisionAction === 'APPROVE' || decisionAction === 'COUNTER_OFFER') && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="text-xs text-slate-400">
              Approved amount
              <input
                type="number"
                min="1"
                max={appData.requested_amount}
                value={appData.approved_amount || appData.requested_amount}
                onChange={(event) => setAppData(prev => ({ ...prev, approved_amount: event.target.value }))}
                className="mt-1 w-full bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2"
              />
            </label>
            <label className="text-xs text-slate-400">
              Tenure (months)
              <input
                type="number"
                min="1"
                max="120"
                value={appData.tenure_months}
                onChange={(event) => setAppData(prev => ({ ...prev, tenure_months: event.target.value }))}
                className="mt-1 w-full bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2"
              />
            </label>
            <div className="text-xs text-slate-400 rounded-xl border border-slate-800 bg-[#182032] p-3">
              Rate is assigned by the server from the application risk tier.
              <span className="block text-white font-bold mt-1">{appData.risk_tier || 'Policy tier'}</span>
            </div>
          </div>
        )}
        {(decisionAction === 'REJECT' || decisionAction === 'COUNTER_OFFER') && (
          <div className="space-y-2">
            <p className="text-xs text-slate-400">Pick at least one reason code. The owner sees these in plain language.</p>
            <div className="flex flex-wrap gap-2">
              {REASON_CODES.map(([code, label]) => (
                <label
                  key={code}
                  className={`cursor-pointer px-3 py-1.5 rounded-full border text-[11px] font-bold ${
                    reasonCodes.includes(code)
                      ? 'bg-[#26e6b6] border-transparent text-slate-950'
                      : 'bg-[#182032] border-slate-700 text-slate-400'
                  }`}
                >
                  <input
                    type="checkbox"
                    className="sr-only"
                    checked={reasonCodes.includes(code)}
                    onChange={() => setReasonCodes(prev => prev.includes(code)
                      ? prev.filter(item => item !== code) : [...prev, code])}
                  />
                  {label}
                </label>
              ))}
            </div>
            <textarea
              value={rejectionReason}
              onChange={(event) => setRejectionReason(event.target.value)}
              placeholder="Explain the decision in plain language for the review record."
              className="w-full bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2 min-h-20"
            />
          </div>
        )}
        {decisionAction === 'REQUEST_INFO' && (
          <label className="block text-xs text-slate-400">
            Documents or information needed from the business owner
            <textarea
              value={requestInfo}
              onChange={(event) => setRequestInfo(event.target.value)}
              placeholder="Example: Latest 6-month bank statement and GST return for the previous quarter."
              className="mt-1 w-full bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2 min-h-20"
            />
            <span className="block mt-1 text-[11px] text-slate-500">This message is saved with the request and tells the applicant what to provide next.</span>
            <span className="block mt-3">Documents to upload (optional)</span>
            <span className="flex flex-wrap gap-2 mt-1">
              {REQUEST_DOCUMENT_TYPES.map((type) => (
                <label key={type} className={`cursor-pointer px-3 py-1.5 rounded-full border text-[11px] font-bold ${
                  requestedDocumentTypes.includes(type)
                    ? 'bg-blue-500 border-transparent text-white'
                    : 'bg-[#182032] border-slate-700 text-slate-400'
                }`}>
                  <input
                    type="checkbox"
                    className="sr-only"
                    checked={requestedDocumentTypes.includes(type)}
                    onChange={() => setRequestedDocumentTypes(prev => prev.includes(type)
                      ? prev.filter(item => item !== type) : [...prev, type])}
                  />
                  {type.replace('_', ' ')}
                </label>
              ))}
            </span>
            <span className="block mt-3">Due date (optional)</span>
            <input
              type="datetime-local"
              value={requestDueDate}
              onChange={(event) => setRequestDueDate(event.target.value)}
              className="mt-1 w-full bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2"
            />
          </label>
        )}
        {decisionAction === 'ESCALATE' && (
          <div className="rounded-xl border border-violet-200 bg-violet-50 p-4 text-xs text-slate-600">
            <p className="font-bold text-slate-900">When to escalate</p>
            <p className="mt-1">Use this when the case needs a senior underwriter, policy exception, fraud review, or a decision outside your approval authority. Add the reason in the internal note before submitting.</p>
          </div>
        )}
        {(decisionAction === 'APPROVE' || decisionAction === 'REJECT') && (
          <label className="block text-xs text-slate-400">
            Additional explanation for an unusual model decision (only required for Tier D approval or Tier A rejection)
            <textarea
              value={justification}
              onChange={(event) => setJustification(event.target.value)}
              className="mt-1 w-full bg-[#182032] border border-slate-700 text-white rounded-xl px-3 py-2 min-h-20"
            />
          </label>
        )}
        <div className="flex flex-col gap-2">
          {conflictError && (
            <p className="text-xs text-amber-400 font-semibold">{conflictError}</p>
          )}
          <div className="flex justify-end pt-4 border-t border-slate-800">
            <button
            onClick={async () => {
                setConflictError('');
                try {
                if (decisionAction === 'REQUEST_INFO' && !requestInfo.trim()) {
                  alert('List the documents or information needed before sending this request.');
                  return;
                }
                if (['REJECT', 'COUNTER_OFFER'].includes(decisionAction) && !reasonCodes.length) {
                  alert('Select at least one reason code before submitting.');
                  return;
                }
                if (['REJECT', 'COUNTER_OFFER'].includes(decisionAction) && !rejectionReason.trim()) {
                  alert('Explain the decision in plain language before submitting.');
                  return;
                }
                const payload = {
                    action: decisionAction,
                    approved_amount: appData.approved_amount,
                    tenure_months: appData.tenure_months,
                    interest_rate: 9.5,
                    reason_codes: reasonCodes,
                    notes: decisionAction === 'REQUEST_INFO' ? requestInfo
                      : ['REJECT', 'COUNTER_OFFER'].includes(decisionAction) ? rejectionReason : newNote,
                    requested_document_types: requestedDocumentTypes,
                    due_date: requestDueDate || undefined,
                    ml_override_justification: justification,
                    version: appVersion,
                };

                const res = await api.post(`/api/applications/${id}/decision/`, payload);
                if (res.data?.version !== undefined) setAppVersion(res.data.version);
                if (decisionAction === 'REQUEST_INFO') setOpenRequestCount(count => count + 1);
                alert(res.data.message || 'Decision recorded.');
                fetchApplicationDetail();
                } catch (err) {
                if (err.response?.status === 409) {
                  setConflictError('This application was updated by someone else. Reload.');
                } else {
                  console.error("Decision submission error:", err);
                  alert(err.response?.data?.error?.message || 'Failed to submit underwriting decision.');
                }
                }
            }}
            className="px-6 py-3 bg-[#26e6b6] text-slate-950 font-extrabold text-xs rounded-xl hover:bg-[#1fc49a] transition shadow-lg shadow-[#26e6b6]/20"
            >
            Commit Decision ({decisionAction})
            </button>
          </div>
        </div>
        </div>
        )}

      </main>
    </div>
  );
}

export default ApplicationDetail;