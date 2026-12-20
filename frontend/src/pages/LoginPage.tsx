import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Camera,
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  FileText,
  Layers,
  Lock,
  Mail,
  Scale,
  ShieldCheck,
  User,
  Users,
} from 'lucide-react';
import { api, setStoredToken } from '../api/client';
import { HoloProductScanner } from '../components/auth/HoloProductScanner';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../i18n/LanguageContext';
import type { UILanguage } from '../i18n/translations';
import type { UserPublic } from '../types/rule';

interface Props {
  onLogin: (user: UserPublic) => void;
  sessionNotice?: string | null;
}

type LoginRoleTab = 'inspector' | 'reviewer' | 'viewer';
type ViewerSubTab = 'signin' | 'register';

interface DemoRoleCredential {
  email: string;
  password: string;
}

const ROLE_TABS: {
  id: LoginRoleTab;
  label: string;
  heading: string;
  emailLabel: string;
  emailPlaceholder: string;
  icon: React.FC<{ className?: string }>;
}[] = [
  {
    id: 'inspector',
    label: 'Inspector',
    heading: 'Field Inspector Login',
    emailLabel: 'Inspector ID / Official Email',
    emailPlaceholder: 'Enter authorized inspector email',
    icon: ShieldCheck,
  },
  {
    id: 'reviewer',
    label: 'Reviewer',
    heading: 'Reviewer Login',
    emailLabel: 'Reviewer ID / Official Email',
    emailPlaceholder: 'Enter authorized reviewer email',
    icon: Users,
  },
  {
    id: 'viewer',
    label: 'Viewer',
    heading: 'Viewer Sign In',
    emailLabel: 'Registered Email',
    emailPlaceholder: 'Enter registered viewer email',
    icon: Eye,
  },
];

const AMBIENT_PARTICLES = [
  { top: '12%', left: '8%', size: 6, delay: '0s', duration: '5.2s' },
  { top: '24%', left: '82%', size: 8, delay: '0.7s', duration: '6.4s' },
  { top: '38%', left: '16%', size: 5, delay: '1.2s', duration: '5.8s' },
  { top: '52%', left: '89%', size: 7, delay: '0.4s', duration: '6.1s' },
  { top: '68%', left: '11%', size: 6, delay: '1.6s', duration: '5.4s' },
  { top: '78%', left: '78%', size: 9, delay: '0.9s', duration: '6.8s' },
  { top: '18%', left: '54%', size: 5, delay: '1.9s', duration: '5.6s' },
  { top: '64%', left: '48%', size: 6, delay: '0.2s', duration: '6.0s' },
  { top: '86%', left: '34%', size: 5, delay: '1.1s', duration: '5.9s' },
  { top: '32%', left: '66%', size: 6, delay: '1.4s', duration: '6.5s' },
];

export const LoginPage: React.FC<Props> = ({ onLogin, sessionNotice }) => {
  const toast = useToast();
  const { language, setLanguage, t } = useLanguage();
  const [selectedRole, setSelectedRole] = useState<LoginRoleTab>('inspector');
  const [viewerTab, setViewerTab] = useState<ViewerSubTab>('signin');
  const [regAccountType, setRegAccountType] = useState<'consumer' | 'viewer'>('consumer');
  const [allowRegister, setAllowRegister] = useState(true);
  const [demoRoles, setDemoRoles] = useState<Record<string, DemoRoleCredential>>({});
  const [demoEnabled, setDemoEnabled] = useState(false);

  // Login state
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Viewer Registration state
  const [regFullName, setRegFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regDepartment, setRegDepartment] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');
  const [showRegPassword, setShowRegPassword] = useState(false);
  const [showRegConfirm, setShowRegConfirm] = useState(false);
  const [regConsent, setRegConsent] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [copiedField, setCopiedField] = useState<'email' | 'password' | null>(null);

  useEffect(() => {
    api
      .registrationStatus()
      .then((res) => setAllowRegister(res.allow_self_registration))
      .catch(() => setAllowRegister(false));
    api
      .demoCredentials()
      .then((res) => {
        setDemoEnabled(Boolean(res.enabled));
        setDemoRoles(res.roles || {});
      })
      .catch(() => {
        setDemoEnabled(false);
        setDemoRoles({});
      });
  }, []);

  const currentRoleMeta = ROLE_TABS.find((r) => r.id === selectedRole) || ROLE_TABS[0];
  const activeDemoCred = demoEnabled ? demoRoles[selectedRole] : undefined;

  const handleSelectRole = (role: LoginRoleTab) => {
    if (role === selectedRole) return;
    setSelectedRole(role);
    setViewerTab('signin');
    setEmail('');
    setPassword('');
    setShowPassword(false);
    setError(null);
    setSuccessNotice(null);
    setCopiedField(null);
  };

  const handleCopyText = async (field: 'email' | 'password', value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
      window.setTimeout(() => setCopiedField((prev) => (prev === field ? null : prev)), 1800);
    } catch {
      // Fallback copy if clipboard permission is restricted
      const ta = document.createElement('textarea');
      ta.value = value;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
        setCopiedField(field);
        window.setTimeout(() => setCopiedField((prev) => (prev === field ? null : prev)), 1800);
      } finally {
        document.body.removeChild(ta);
      }
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);
    setSuccessNotice(null);

    const cleanEmail = email.trim();
    if (!cleanEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.login(cleanEmail, password, selectedRole);
      setStoredToken(res.access_token, res.expires_at);
      onLogin(res.user);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Authentication failed';
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);
    setSuccessNotice(null);

    const cleanName = regFullName.trim();
    const cleanEmail = regEmail.trim().toLowerCase();

    if (cleanName.length < 2) {
      setError('Full name must be at least 2 characters.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (regPassword.length < 8 || !/[A-Za-z]/.test(regPassword) || !/\d/.test(regPassword)) {
      setError('Password must be at least 8 characters and include both letters and numbers.');
      return;
    }
    if (regPassword !== regConfirmPassword) {
      setError('Password and Confirm Password do not match.');
      return;
    }
    if (!regConsent) {
      setError('Please accept the Terms and Privacy consent notice to create a Viewer account.');
      return;
    }

    setLoading(true);
    try {
      await api.register({
        email: cleanEmail,
        full_name: cleanName,
        password: regPassword,
        department: regDepartment.trim() || undefined,
        account_type: regAccountType,
      });
      // Direct newly registered user cleanly to Viewer Sign In without auto-login
      setViewerTab('signin');
      setEmail(cleanEmail);
      setPassword('');
      setRegFullName('');
      setRegEmail('');
      setRegDepartment('');
      setRegPassword('');
      setRegConfirmPassword('');
      setRegConsent(false);
      toast.success(
        `Viewer account created for ${cleanEmail}. Sign in with your registered credentials.`,
        { dedupKey: `register-${cleanEmail}` },
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Viewer registration failed';
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-[100svh] w-full overflow-x-hidden flex flex-col lg:grid lg:grid-cols-12 bg-[#101D35]">
      {/* Compact Mobile/Tablet Top Brand Header (< lg screens) */}
      <div className="lg:hidden bg-gradient-to-r from-[#0A1426] via-[#132340] to-[#172B49] px-4 py-3.5 border-b border-[#8DBBE8]/30 flex items-center justify-center">
        <div className="flex items-center gap-3 max-w-full">
          <img
            src="/assets/nyaya-vision-emblem.png"
            alt="NYAYA VISION Official Logo"
            className="h-12 sm:h-14 w-auto shrink-0 object-contain select-none"
          />
          <div className="flex flex-col text-left">
            <div className="text-2xl sm:text-3xl font-extrabold tracking-tight leading-none select-none">
              <span className="text-[#F2F5F8]">NYAYA </span>
              <span className="text-[#7CC4FA]">VISION</span>
            </div>
            <p className="mt-1 text-xs sm:text-sm font-medium text-[#B9C9D9] tracking-wide whitespace-nowrap">
              Capture. Extract. Verify. Comply.
            </p>
          </div>
        </div>
      </div>

      {/* LEFT SIDE — Deep Royal Navy 3D Holographic Scanner Showcase */}
      <section
        aria-label="NYAYA VISION 3D Product Inspection Showcase"
        className="order-2 lg:order-1 lg:col-span-7 relative overflow-hidden bg-gradient-to-br from-[#0A1426] via-[#101D35] to-[#172B49] text-[#F2F5F8] px-5 sm:px-8 xl:px-10 py-4 lg:py-5 xl:py-6 flex flex-col justify-between lg:min-h-[100svh]"
      >
        {/* Subtle Animated Dotted Wave Ribbons & Curved Energy Lines (Background Layer) */}
        <svg
          className="pointer-events-none hidden sm:block absolute inset-0 w-full h-full opacity-55"
          viewBox="0 0 900 720"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="nvWaveGrad1" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.05" />
              <stop offset="50%" stopColor="#8DBBE8" stopOpacity="0.55" />
              <stop offset="100%" stopColor="#38BDF8" stopOpacity="0.05" />
            </linearGradient>
          </defs>
          <path
            d="M-40,140 C190,60 360,240 620,130 C760,70 860,120 940,95"
            fill="none"
            stroke="url(#nvWaveGrad1)"
            strokeWidth="1.5"
          />
          <path
            d="M-30,175 C210,95 380,275 640,165 C775,110 865,155 940,130"
            fill="none"
            stroke="#7DD3FC"
            strokeOpacity="0.45"
            strokeWidth="2.4"
            strokeDasharray="2 10"
            strokeLinecap="round"
            className="nv-wave-stream"
          />
          <path
            d="M-40,565 C180,635 390,460 660,575 C785,625 870,565 940,590"
            fill="none"
            stroke="url(#nvWaveGrad1)"
            strokeWidth="1.4"
          />
          <path
            d="M-20,595 C200,665 410,490 680,605 C800,655 880,595 940,620"
            fill="none"
            stroke="#8DBBE8"
            strokeOpacity="0.4"
            strokeWidth="2.2"
            strokeDasharray="2 12"
            strokeLinecap="round"
            className="nv-wave-stream"
          />
        </svg>

        {/* Subtle Floating Holographic Particles */}
        <div className="pointer-events-none hidden sm:block absolute inset-0 overflow-hidden" aria-hidden="true">
          {AMBIENT_PARTICLES.map((pt, idx) => (
            <span
              key={idx}
              className="nv-particle-dot absolute rounded-full bg-sky-300 shadow-[0_0_12px_rgba(56,189,248,0.85)]"
              style={{
                top: pt.top,
                left: pt.left,
                width: `${pt.size}px`,
                height: `${pt.size}px`,
                animationDelay: pt.delay,
                animationDuration: pt.duration,
              }}
            />
          ))}
        </div>

        {/* Left Upper Branding Composition (Official Emblem + Prominent NYAYA VISION + Single-Line Tagline) */}
        <div className="relative z-10 hidden lg:flex items-center">
          <div className="flex items-center gap-3.5 xl:gap-4">
            <img
              src="/assets/nyaya-vision-emblem.png"
              alt="NYAYA VISION Official Logo"
              className="h-14 xl:h-[68px] w-auto shrink-0 object-contain select-none drop-shadow-[0_8px_22px_rgba(8,16,34,0.55)]"
            />
            <div className="flex flex-col justify-center">
              <h1 className="text-3xl xl:text-[38px] font-extrabold tracking-tight leading-none select-none">
                <span className="text-[#F2F5F8]">NYAYA </span>
                <span className="text-[#7CC4FA]">VISION</span>
              </h1>
              <p className="mt-1.5 text-sm xl:text-[15px] font-medium text-[#B9C9D9] tracking-wide">
                {t('app.tagline')}
              </p>
            </div>
          </div>
        </div>

        {/* Left Central Continuous 3D Scanner */}
        <div className="relative z-10 my-auto py-1 xl:py-2">
          <HoloProductScanner />
        </div>

        {/* Left Bottom 4 Feature Indicators */}
        <div className="relative z-10 grid grid-cols-2 sm:grid-cols-4 gap-2 xl:gap-2.5 pt-2.5 border-t border-[#8DBBE8]/20">
          {[
            { icon: Camera, label: 'Scan Package' },
            { icon: FileText, label: 'Extract Information' },
            { icon: Scale, label: 'Verify Legal Rules' },
            { icon: Layers, label: 'Generate Inspection Report' },
          ].map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.label}
                className="flex flex-col items-center text-center gap-1 px-2 py-1.5 xl:py-2 rounded-xl bg-[#172B49]/45 border border-[#8DBBE8]/20 backdrop-blur-xs"
              >
                <div className="w-7 h-7 xl:w-8 xl:h-8 rounded-lg bg-[#101D35]/85 border border-[#8DBBE8]/45 flex items-center justify-center">
                  <Icon className="w-3.5 h-3.5 xl:w-4 xl:h-4 text-[#8DBBE8]" />
                </div>
                <span className="text-[11px] font-semibold text-[#F2F5F8] leading-tight">
                  {feat.label}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* RIGHT SIDE — Clean Ice-Blue / Platinum Backdrop + Glassmorphism Login Card */}
      <section
        aria-label="Secure Role Login"
        className="order-1 lg:order-2 lg:col-span-5 relative bg-gradient-to-br from-[#DCEAF7] via-[#E9F2FB] to-[#C6DAEE] px-4 sm:px-6 xl:px-8 py-4 sm:py-5 lg:py-4 flex items-center justify-center lg:min-h-[100svh]"
      >
        <div
          className="pointer-events-none absolute top-12 right-8 w-56 h-56 rounded-full bg-[#8DBBE8]/35 blur-3xl"
          aria-hidden="true"
        />

        <div className="relative z-10 w-full max-w-[430px] rounded-3xl bg-white/82 backdrop-blur-xl border border-white/95 shadow-[0_24px_60px_rgba(16,29,53,0.18)] p-4 sm:p-5 xl:p-6 nv-fade-in">
          <div className="flex justify-end mb-2">
            <select
              aria-label={t('nav.language')}
              value={language}
              onChange={(e) => setLanguage(e.target.value as UILanguage)}
              className="nv-select px-2.5 py-1 text-[11px] font-semibold"
            >
              <option value="en">English</option>
              <option value="te">తెలుగు</option>
              <option value="hi">हिन्दी</option>
            </select>
          </div>
          {/* Card Heading */}
          <div className="text-center space-y-0.5 mb-3">
            <div className="inline-flex items-center justify-center gap-2">
              <span className="w-6 h-6 xl:w-7 xl:h-7 rounded-lg bg-[#101D35] flex items-center justify-center shadow-sm">
                <ShieldCheck className="w-3.5 h-3.5 xl:w-4 xl:h-4 text-[#8DBBE8]" />
              </span>
              <h2 className="text-lg xl:text-xl font-extrabold text-[#101D35] tracking-tight">
                Secure Role Login
              </h2>
            </div>
            <p className="text-xs text-[#172B49]/75 font-medium">
              Access your NYAYA VISION workspace
            </p>
          </div>

          {/* Three Role Selector Buttons: Inspector | Reviewer | Viewer */}
          <div
            role="tablist"
            aria-label="Select workspace role"
            className="grid grid-cols-3 gap-2 mb-3.5"
          >
            {ROLE_TABS.map((role) => {
              const Icon = role.icon;
              const active = selectedRole === role.id;
              return (
                <button
                  key={role.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => handleSelectRole(role.id)}
                  className={`relative flex flex-col items-center justify-center gap-1 py-2 px-2 rounded-2xl border text-xs font-bold transition-all cursor-pointer ${
                    active
                      ? 'bg-gradient-to-b from-[#172B49] to-[#101D35] text-white border-[#101D35] shadow-[0_8px_20px_rgba(16,29,53,0.26)]'
                      : 'bg-white/90 text-[#172B49] border-[#B9C9D9] hover:border-[#8DBBE8] hover:bg-white'
                  }`}
                >
                  <Icon className={`w-4 h-4 ${active ? 'text-[#8DBBE8]' : 'text-[#172B49]/75'}`} />
                  <span className="truncate max-w-full">{t(`login.${role.id}`)}</span>
                  {active && (
                    <span
                      aria-hidden="true"
                      className="absolute -bottom-1.5 left-1/2 -translate-x-1/2 w-2.5 h-2.5 rotate-45 bg-[#101D35]"
                    />
                  )}
                </button>
              );
            })}
          </div>

          {/* Notices & Feedback */}
          {sessionNotice && (
            <div className="mb-2.5 rounded-xl bg-[#EAF3FC] border border-[#8DBBE8] px-3 py-1.5 text-xs text-[#101D35] flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-[#172B49] mt-0.5 shrink-0" />
              <span>{sessionNotice}</span>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mb-2.5 rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-800 flex items-start gap-2"
            >
              <AlertCircle className="w-4 h-4 text-red-700 mt-0.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Selected Role Panel (ONLY ONE role form rendered at a time) */}
          <div key={`${selectedRole}-${viewerTab}`} className="nv-role-panel-enter space-y-2.5">
            {/* Viewer Sub-tabs: Sign In | Register */}
            {selectedRole === 'viewer' && (
              <div className="grid grid-cols-2 rounded-xl bg-[#E6EFF8] border border-[#B9C9D9]/80 p-1 text-xs font-bold">
                <button
                  type="button"
                  onClick={() => {
                    setViewerTab('signin');
                    setError(null);
                  }}
                  className={`py-1 rounded-lg cursor-pointer transition ${
                    viewerTab === 'signin'
                      ? 'bg-[#101D35] text-white shadow-xs'
                      : 'text-[#172B49] hover:text-[#101D35]'
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setViewerTab('register');
                    setError(null);
                    setSuccessNotice(null);
                  }}
                  className={`py-1 rounded-lg cursor-pointer transition ${
                    viewerTab === 'register'
                      ? 'bg-[#101D35] text-white shadow-xs'
                      : 'text-[#172B49] hover:text-[#101D35]'
                  }`}
                >
                  Register
                </button>
              </div>
            )}

            {/* VIEWER REGISTRATION FORM */}
            {selectedRole === 'viewer' && viewerTab === 'register' ? (
              <form onSubmit={handleRegisterSubmit} className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-extrabold text-[#101D35]">Viewer Registration</h3>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#EAF3FC] text-[#172B49] border border-[#8DBBE8]/60">
                    Read-Only Role
                  </span>
                </div>

                {!allowRegister ? (
                  <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900">
                    Public Viewer registration is currently disabled by your Administrator. Please contact your Administrator or sign in with an existing registered Viewer account.
                  </div>
                ) : (
                  <>
                    <div>
                      <label htmlFor="reg-account-type" className="block text-[11px] font-bold text-[#101D35] mb-0.5">
                        {t('login.accountType')}
                      </label>
                      <select
                        id="reg-account-type"
                        value={regAccountType}
                        onChange={(e) => setRegAccountType(e.target.value as 'consumer' | 'viewer')}
                        className="nv-select w-full px-2.5 py-1.5 text-xs"
                      >
                        <option value="consumer">{t('login.accountConsumer')}</option>
                        <option value="viewer">{t('login.accountViewer')}</option>
                      </select>
                    </div>

                    <div>
                      <label htmlFor="reg-fullname" className="block text-[11px] font-bold text-[#101D35] mb-0.5">
                        {t('login.fullName')}
                      </label>
                      <div className="relative">
                        <User className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-3 top-2.5" />
                        <input
                          id="reg-fullname"
                          type="text"
                          required
                          minLength={2}
                          value={regFullName}
                          onChange={(e) => setRegFullName(e.target.value)}
                          placeholder="Enter your full name"
                          className="nv-input w-full pl-8 pr-3 py-1.5 text-xs"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div>
                        <label htmlFor="reg-email" className="block text-[11px] font-bold text-[#101D35] mb-0.5">
                          Email Address
                        </label>
                        <div className="relative">
                          <Mail className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-2.5 top-2.5" />
                          <input
                            id="reg-email"
                            type="email"
                            required
                            value={regEmail}
                            onChange={(e) => setRegEmail(e.target.value)}
                            placeholder="name@org.in"
                            className="nv-input w-full pl-8 pr-2.5 py-1.5 text-xs"
                          />
                        </div>
                      </div>

                      <div>
                        <label htmlFor="reg-dept" className="block text-[11px] font-bold text-[#101D35] mb-0.5">
                          Department <span className="font-normal text-[#172B49]/60">(opt.)</span>
                        </label>
                        <div className="relative">
                          <Building2 className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-2.5 top-2.5" />
                          <input
                            id="reg-dept"
                            type="text"
                            value={regDepartment}
                            onChange={(e) => setRegDepartment(e.target.value)}
                            placeholder="Consumer / Audit"
                            className="nv-input w-full pl-8 pr-2.5 py-1.5 text-xs"
                          />
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div>
                        <label htmlFor="reg-password" className="block text-[11px] font-bold text-[#101D35] mb-0.5">
                          Password
                        </label>
                        <div className="relative">
                          <Lock className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-2.5 top-2.5" />
                          <input
                            id="reg-password"
                            type={showRegPassword ? 'text' : 'password'}
                            required
                            minLength={8}
                            value={regPassword}
                            onChange={(e) => setRegPassword(e.target.value)}
                            placeholder="Min 8 chars (A-z + 0-9)"
                            className="nv-input w-full pl-8 pr-8 py-1.5 text-xs"
                          />
                          <button
                            type="button"
                            aria-label={showRegPassword ? 'Hide registration password' : 'Show registration password'}
                            onClick={() => setShowRegPassword((v) => !v)}
                            className="absolute right-2 top-1.5 p-0.5 text-[#172B49]/55 hover:text-[#101D35] cursor-pointer"
                          >
                            {showRegPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                          </button>
                        </div>
                      </div>

                      <div>
                        <label htmlFor="reg-confirm" className="block text-[11px] font-bold text-[#101D35] mb-0.5">
                          Confirm Password
                        </label>
                        <div className="relative">
                          <Lock className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-2.5 top-2.5" />
                          <input
                            id="reg-confirm"
                            type={showRegConfirm ? 'text' : 'password'}
                            required
                            minLength={8}
                            value={regConfirmPassword}
                            onChange={(e) => setRegConfirmPassword(e.target.value)}
                            placeholder="Re-enter password"
                            className="nv-input w-full pl-8 pr-8 py-1.5 text-xs"
                          />
                          <button
                            type="button"
                            aria-label={showRegConfirm ? 'Hide confirm password' : 'Show confirm password'}
                            onClick={() => setShowRegConfirm((v) => !v)}
                            className="absolute right-2 top-1.5 p-0.5 text-[#172B49]/55 hover:text-[#101D35] cursor-pointer"
                          >
                            {showRegConfirm ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                          </button>
                        </div>
                      </div>
                    </div>

                    <label className="flex items-start gap-2 text-[11px] text-[#172B49] cursor-pointer select-none leading-snug">
                      <input
                        type="checkbox"
                        checked={regConsent}
                        onChange={(e) => setRegConsent(e.target.checked)}
                        className="mt-0.5 rounded border-[#B9C9D9] text-[#101D35] focus:ring-[#8DBBE8]"
                      />
                      <span>
                        I agree to read-only Terms of Use and Privacy Notice. Public registration strictly provisions a Viewer account.
                      </span>
                    </label>

                    <button
                      type="submit"
                      disabled={loading}
                      className="w-full py-2 rounded-full bg-gradient-to-r from-[#101D35] to-[#172B49] hover:brightness-110 text-white font-bold text-xs shadow-md border-b-2 border-[#8DBBE8] inline-flex items-center justify-center gap-1.5 transition disabled:opacity-60 cursor-pointer"
                    >
                      <span>{loading ? 'Creating Viewer Account...' : 'Create Viewer Account'}</span>
                      {!loading && <ArrowRight className="w-3.5 h-3.5 text-[#8DBBE8]" />}
                    </button>
                  </>
                )}
              </form>
            ) : (
              /* ROLE SIGN IN FORM (Inspector / Reviewer / Viewer) */
              <form onSubmit={handleLoginSubmit} className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-extrabold text-[#101D35]">{currentRoleMeta.heading}</h3>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#EAF3FC] text-[#172B49] border border-[#8DBBE8]/60">
                    {currentRoleMeta.label} Role
                  </span>
                </div>

                <div>
                  <label htmlFor="login-email" className="block text-[11px] font-bold text-[#101D35] mb-1">
                    {currentRoleMeta.emailLabel}
                  </label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-[#172B49]/50 absolute left-3 top-2.5" />
                    <input
                      id="login-email"
                      type="email"
                      required
                      autoComplete="username"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder={currentRoleMeta.emailPlaceholder}
                      className="nv-input w-full pl-9 pr-3 py-2 text-xs sm:text-sm"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="login-password" className="block text-[11px] font-bold text-[#101D35] mb-1">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-[#172B49]/50 absolute left-3 top-2.5" />
                    <input
                      id="login-password"
                      type={showPassword ? 'text' : 'password'}
                      required
                      minLength={6}
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="nv-input w-full pl-9 pr-10 py-2 text-xs sm:text-sm"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      onClick={() => setShowPassword((prev) => !prev)}
                      className="absolute right-2.5 top-2 p-0.5 text-[#172B49]/55 hover:text-[#101D35] cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2 rounded-full bg-gradient-to-r from-[#101D35] to-[#172B49] hover:brightness-110 text-white font-bold text-sm shadow-lg border-b-2 border-[#8DBBE8] inline-flex items-center justify-center gap-2 transition disabled:opacity-60 cursor-pointer"
                >
                  <span>{loading ? 'Authenticating...' : 'Sign In'}</span>
                  {!loading && <ArrowRight className="w-4 h-4 text-[#8DBBE8]" />}
                </button>
              </form>
            )}

            {/* Compact Role-Specific Demo Credentials (rendered ONLY when backend dev config enables it) */}
            {activeDemoCred && (selectedRole !== 'viewer' || viewerTab === 'signin') && (
              <div className="pt-2.5 border-t border-[#B9C9D9]/70 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-bold text-[#172B49]/80">
                  <span>Demo Credentials – Copy &amp; Use</span>
                  <span className="text-[10px] uppercase tracking-wider text-[#101D35] font-mono">
                    {currentRoleMeta.label} Demo
                  </span>
                </div>
                <div className="rounded-xl bg-white/85 border border-[#B9C9D9] p-2 space-y-1 text-[11px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[#172B49]/70 shrink-0">Email:</span>
                    <code className="font-mono text-[#101D35] truncate flex-1">{activeDemoCred.email}</code>
                    <button
                      type="button"
                      aria-label={`Copy demo ${currentRoleMeta.label} email`}
                      onClick={() => void handleCopyText('email', activeDemoCred.email)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-[#B9C9D9] bg-[#F2F5F8] hover:border-[#8DBBE8] text-[10px] font-semibold text-[#101D35] cursor-pointer shrink-0"
                    >
                      {copiedField === 'email' ? (
                        <>
                          <Check className="w-3 h-3 text-emerald-700" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3" /> Copy
                        </>
                      )}
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[#172B49]/70 shrink-0">Pass:</span>
                    <code className="font-mono text-[#101D35] truncate flex-1">{activeDemoCred.password}</code>
                    <button
                      type="button"
                      aria-label={`Copy demo ${currentRoleMeta.label} password`}
                      onClick={() => void handleCopyText('password', activeDemoCred.password)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-[#B9C9D9] bg-[#F2F5F8] hover:border-[#8DBBE8] text-[10px] font-semibold text-[#101D35] cursor-pointer shrink-0"
                    >
                      {copiedField === 'password' ? (
                        <>
                          <Check className="w-3 h-3 text-emerald-700" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3" /> Copy
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Institutional Footer Disclaimer */}
          <div className="mt-3 pt-2.5 border-t border-[#B9C9D9]/65 text-center space-y-0.5 text-[11px] text-[#172B49]/80">
            <div className="inline-flex items-center justify-center gap-1.5 font-semibold text-[#101D35]">
              <Lock className="w-3 h-3 text-[#172B49]" />
              <span>Authorized Legal Metrology Personnel Only</span>
            </div>
            <div className="text-[10px] text-[#172B49]/70">
              Team NYAYA TECH • Government of India – Legal Metrology Framework
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};
