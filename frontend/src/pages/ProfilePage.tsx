import React, { useEffect, useState } from 'react';
import { CheckCircle2, KeyRound, Settings, Shield, UserCheck } from 'lucide-react';
import { adminApi, api, getStoredTokenExpiry } from '../api/client';
import type { SystemSettings, UserPublic, UserRole } from '../types/rule';

interface Props {
  user: UserPublic;
  onUserUpdated: (user: UserPublic) => void;
}

const ROLE_PERMISSIONS: Record<UserRole, string[]> = {
  admin: [
    'Manage users, roles, and account activation',
    'Manage Legal Metrology rules & thresholds',
    'Configure system security & upload settings',
    'Access all inspections, products, reports & full audit logs',
  ],
  inspector: [
    'Upload packaged product images & create scans/inspections',
    'Run local OCR extraction & submit manual OCR corrections',
    'Evaluate evidence, add field inspection notes & complete inspections',
  ],
  reviewer: [
    'Review compliance findings & update verification statuses',
    'Add reviewer comments & approve, return, or reopen inspections',
    'Read access to products, rules & audit history',
  ],
  viewer: [
    'Read-only access to authorized dashboard metrics, inspections, evidence & products',
    'View preserved official Legal Metrology source documents',
  ],
};

export const ProfilePage: React.FC<Props> = ({ user, onUserUpdated }) => {
  const [fullName, setFullName] = useState(user.full_name);
  const [department, setDepartment] = useState(user.department || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [sysSettings, setSysSettings] = useState<SystemSettings | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPwd, setSavingPwd] = useState(false);
  const [savingSys, setSavingSys] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const expiry = getStoredTokenExpiry();

  useEffect(() => {
    if (user.role === 'admin') {
      adminApi.getSettings().then(setSysSettings).catch(() => {});
    }
  }, [user.role]);

  const handleSaveSystemSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sysSettings) return;
    setMsg(null);
    setErr(null);
    setSavingSys(true);
    try {
      const updated = await adminApi.updateSettings({
        allow_self_registration: sysSettings.allow_self_registration,
        max_image_size_mb: sysSettings.max_image_size_mb,
        ocr_low_confidence_threshold: sysSettings.ocr_low_confidence_threshold,
        session_expire_minutes: sysSettings.session_expire_minutes,
      });
      setSysSettings(updated);
      setMsg('System settings updated successfully.');
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : 'Failed to update system settings');
    } finally {
      setSavingSys(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    setSavingProfile(true);
    try {
      const updated = await api.updateProfile({ full_name: fullName.trim(), department: department.trim() });
      onUserUpdated(updated);
      setMsg('Profile updated.');
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : 'Profile update failed');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePwd = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    setSavingPwd(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setMsg('Password updated successfully (Argon2 hashed).');
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : 'Password change failed');
    } finally {
      setSavingPwd(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 border-l-4 border-l-[#C89B3C] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-lg bg-[#0F1E36] text-[#C89B3C] flex items-center justify-center">
            <UserCheck className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-[#0F1E36]">{user.full_name}</h2>
            <p className="text-xs text-slate-600">{user.email} • Role: <strong className="uppercase">{user.role}</strong></p>
          </div>
        </div>
        {expiry && (
          <div className="text-xs text-slate-600 bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-lg">
            Session Expires: <strong>{new Date(expiry).toLocaleString()}</strong>
          </div>
        )}
      </div>

      {msg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl p-3 text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> {msg}
        </div>
      )}
      {err && <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-sm">{err}</div>}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <form onSubmit={handleSaveProfile} className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          <h3 className="text-sm font-bold text-[#0F1E36]">Profile Details</h3>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
            <input
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <button type="submit" disabled={savingProfile} className="px-4 py-2 rounded-lg bg-[#0F1E36] text-white text-xs font-semibold border-b-2 border-[#C89B3C] disabled:opacity-60 cursor-pointer">
            {savingProfile ? 'Saving...' : 'Save Profile'}
          </button>
        </form>

        <form onSubmit={handleChangePwd} className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          <h3 className="text-sm font-bold text-[#0F1E36] flex items-center gap-1.5">
            <KeyRound className="w-4 h-4 text-[#C89B3C]" /> Change Password
          </h3>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">New Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <button type="submit" disabled={savingPwd} className="px-4 py-2 rounded-lg bg-[#0F1E36] text-white text-xs font-semibold border-b-2 border-[#C89B3C] disabled:opacity-60 cursor-pointer">
            {savingPwd ? 'Updating...' : 'Update Password'}
          </button>
        </form>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-2">
        <h3 className="text-sm font-bold text-[#0F1E36] flex items-center gap-1.5">
          <Shield className="w-4 h-4 text-[#C89B3C]" /> Role Permissions ({user.role.toUpperCase()})
        </h3>
        <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1">
          {ROLE_PERMISSIONS[user.role].map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      </div>

      {user.role === 'admin' && sysSettings && (
        <form onSubmit={handleSaveSystemSettings} className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          <h3 className="text-sm font-bold text-[#0F1E36] flex items-center gap-1.5">
            <Settings className="w-4 h-4 text-[#C89B3C]" /> Global System Settings (Administrator)
          </h3>
          <label className="flex items-center gap-2 text-xs text-[#0F1E36]">
            <input
              type="checkbox"
              checked={sysSettings.allow_self_registration}
              onChange={(e) => setSysSettings({ ...sysSettings, allow_self_registration: e.target.checked })}
            />
            Permit public self-registration (strictly creates read-only Viewer accounts)
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Max Image Size (MB)</label>
              <input
                type="number"
                min={1}
                max={50}
                value={sysSettings.max_image_size_mb}
                onChange={(e) => setSysSettings({ ...sysSettings, max_image_size_mb: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">OCR Low Conf Threshold (%)</label>
              <input
                type="number"
                min={30}
                max={95}
                value={sysSettings.ocr_low_confidence_threshold}
                onChange={(e) => setSysSettings({ ...sysSettings, ocr_low_confidence_threshold: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Session Expiry (Minutes)</label>
              <input
                type="number"
                min={15}
                max={1440}
                value={sysSettings.session_expire_minutes}
                onChange={(e) => setSysSettings({ ...sysSettings, session_expire_minutes: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
            </div>
          </div>
          <button type="submit" disabled={savingSys} className="px-4 py-2 rounded-lg bg-[#0F1E36] text-white text-xs font-semibold border-b-2 border-[#C89B3C] disabled:opacity-60 cursor-pointer">
            {savingSys ? 'Saving...' : 'Save System Settings'}
          </button>
        </form>
      )}
    </div>
  );
};
