import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  FileCheck2,
  Lock,
  Mail,
  Scale,
  ScanLine,
  ShieldCheck,
  User,
} from 'lucide-react';
import { api, setStoredToken } from '../api/client';
import type { UserPublic } from '../types/rule';

interface Props {
  onLogin: (user: UserPublic) => void;
  sessionNotice?: string | null;
}

export const LoginPage: React.FC<Props> = ({ onLogin, sessionNotice }) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [allowRegister, setAllowRegister] = useState(false);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState('');
  const [department, setDepartment] = useState('');

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .registrationStatus()
      .then((res) => setAllowRegister(res.allow_self_registration))
      .catch(() => setAllowRegister(false));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await api.login(email, password)
          : await api.register({ email, full_name: fullName, password, department: department || undefined });
      setStoredToken(res.access_token, res.expires_at);
      onLogin(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#081222] via-[#0F1E36] to-[#162B4D] flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-12 rounded-2xl overflow-hidden shadow-2xl border border-[#C89B3C]/40 bg-white nv-fade-in">
        {/* Left Institutional Brief */}
        <div className="lg:col-span-5 bg-[#0F1E36] text-white p-7 sm:p-8 flex flex-col justify-between border-b-2 lg:border-b-0 lg:border-r-2 border-[#C89B3C]">
          <div className="space-y-6">
            <div className="flex items-center gap-3.5">
              <div className="w-12 h-12 rounded-xl bg-[#C89B3C]/15 border border-[#C89B3C] flex items-center justify-center shrink-0">
                <ShieldCheck className="w-7 h-7 text-[#C89B3C]" />
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-widest text-[#DDB75F]">
                  Government Technology • SIH26034
                </div>
                <h1 className="text-2xl font-bold tracking-wide">NYAYA VISION</h1>
              </div>
            </div>

            <div className="space-y-2 border-l-2 border-[#C89B3C]/70 pl-3.5">
              <p className="text-sm font-semibold text-white">
                Legal Metrology Packaged Commodity Compliance Platform
              </p>
              <p className="text-xs text-slate-300 leading-relaxed">
                Real-world packaged product photography quality screening, offline OCR extraction, statutory declaration parsing, and Gazette-referenced evidence reporting.
              </p>
            </div>

            <div className="space-y-3 pt-2">
              {[
                { icon: ScanLine, text: 'OpenCV blur, glare, contrast & multi-side capture inspection' },
                { icon: Scale, text: 'Legal Metrology (Packaged Commodities) Rules, 2011 Engine' },
                { icon: FileCheck2, text: 'Bounding-box evidence tracing & PDF/DOCX compliance dossiers' },
                { icon: CheckCircle2, text: '100% local offline execution • Zero paid cloud APIs' },
              ].map((item, idx) => {
                const Icon = item.icon;
                return (
                  <div key={idx} className="flex items-start gap-2.5 text-xs text-slate-200">
                    <Icon className="w-4 h-4 text-[#C89B3C] shrink-0 mt-0.5" />
                    <span>{item.text}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="pt-6 mt-6 border-t border-white/15 text-[11px] text-slate-400">
            Team <strong className="text-[#DDB75F]">NYAYA TECH</strong> • Department of Consumer Affairs Reference Framework
          </div>
        </div>

        {/* Right Sign-In Form */}
        <div className="lg:col-span-7 p-6 sm:p-8 flex flex-col justify-center">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h2 className="text-lg font-bold text-[#0F1E36]">
                  {mode === 'login' ? 'Authorized Portal Sign In' : 'Viewer Account Registration'}
                </h2>
                <p className="text-xs text-slate-500">Authenticated JWT + Argon2 RBAC Session</p>
              </div>
            </div>

            {sessionNotice && (
              <div className="flex items-start gap-2 rounded-lg bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{sessionNotice}</span>
              </div>
            )}

            {error && (
              <div className="flex items-start gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-800">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {allowRegister && (
              <div className="flex rounded-lg bg-slate-100 p-1 text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => {
                    setMode('login');
                    setError(null);
                  }}
                  className={`flex-1 py-1.5 rounded-md cursor-pointer transition ${
                    mode === 'login' ? 'bg-[#0F1E36] text-white' : 'text-slate-600'
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode('register');
                    setEmail('');
                    setPassword('');
                    setError(null);
                  }}
                  className={`flex-1 py-1.5 rounded-md cursor-pointer transition ${
                    mode === 'register' ? 'bg-[#0F1E36] text-white' : 'text-slate-600'
                  }`}
                >
                  Register (Viewer)
                </button>
              </div>
            )}

            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-[#0F1E36] mb-1">
                    Full Name
                  </label>
                  <div className="relative">
                    <User className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                    <input
                      required
                      minLength={2}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                      placeholder="Full Name"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-[#0F1E36] mb-1">
                    Department / Organization
                  </label>
                  <div className="relative">
                    <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                    <input
                      value={department}
                      onChange={(e) => setDepartment(e.target.value)}
                      className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                      placeholder="Optional"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label htmlFor="login-email" className="block text-xs font-semibold uppercase tracking-wider text-[#0F1E36] mb-1">
                Official Email
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                <input
                  id="login-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:border-[#C89B3C]"
                  placeholder="Enter your authorized email"
                />
              </div>
            </div>

            <div>
              <label htmlFor="login-password" className="block text-xs font-semibold uppercase tracking-wider text-[#0F1E36] mb-1">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={mode === 'register' ? 8 : 6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-9 pr-10 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:border-[#C89B3C]"
                  placeholder={mode === 'register' ? 'Min 8 characters' : 'Enter your password'}
                />
                <button
                  type="button"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-2.5 top-2.5 p-0.5 text-slate-400 hover:text-[#0F1E36] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-lg bg-[#0F1E36] hover:bg-[#162B4D] text-white font-semibold text-sm border-b-2 border-[#C89B3C] transition disabled:opacity-60 cursor-pointer"
            >
              {loading
                ? 'Authenticating...'
                : mode === 'login'
                ? 'Sign In to NYAYA VISION'
                : 'Create Read-Only Viewer Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
