import React, { useEffect, useState } from 'react';
import { Eye, EyeOff, KeyRound, Settings, Shield, UserCheck } from 'lucide-react';
import { adminApi, api, getStoredTokenExpiry } from '../api/client';
import { ErrorBanner, PageHeader, SectionNotice } from '../components/ui/DesignPrimitives';
import { useToast } from '../context/ToastContext';
import type { SystemSettings, UserPublic, UserRole } from '../types/rule';
import { formatIstDateTime } from '../utils/dateTime';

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
  consumer: [
    'Use NYAYA SAHAYAK multilingual label assistant (English, Telugu, Hindi)',
    'Submit suspicious packaged commodity reports and track own submission status',
    'View public Legal Metrology provisions (isolated from private inspection records)',
  ],
};

export const ProfilePage: React.FC<Props> = ({ user, onUserUpdated }) => {
  const toast = useToast();
  const [fullName, setFullName] = useState(user.full_name);
  const [department, setDepartment] = useState(user.department || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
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
      toast.success('Profile updated.');
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : 'Profile update failed';
      setErr(m);
      toast.error(m);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePwd = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    if (newPassword.length < 8) {
      setErr('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setErr('New password and confirmation do not match.');
      return;
    }
    setSavingPwd(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      toast.success('Password updated successfully (Argon2 hashed).');
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : 'Password change failed';
      setErr(m);
      toast.error(m);
    } finally {
      setSavingPwd(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-4 nv-fade-in">
      <PageHeader
        icon={<UserCheck className="w-5 h-5" />}
        title={user.full_name}
        subtitle={`${user.email} • ${user.role.toUpperCase()}`}
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Profile & Settings' }]}
        actions={
          expiry ? (
            <div className="text-xs text-[#172B49] bg-white border border-[#B9C9D9] px-3 py-1.5 rounded-xl shadow-2xs">
              Session Expires: <strong>{formatIstDateTime(expiry)}</strong>
            </div>
          ) : undefined
        }
      />

      {err && <ErrorBanner message={err} />}

      <div className="nv-card divide-y md:divide-y-0 md:divide-x divide-[#B9C9D9]/55 grid grid-cols-1 md:grid-cols-2">
        <form onSubmit={handleSaveProfile} className="p-5 space-y-3.5">
          <h3 className="text-sm font-bold text-[#101D35]">Profile Details</h3>
          <div>
            <label className="block text-xs font-semibold text-[#172B49] mb-1">Full Name</label>
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="nv-input w-full px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#172B49] mb-1">Department</label>
            <input
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              className="nv-input w-full px-3 py-2 text-sm"
            />
          </div>
          <button type="submit" disabled={savingProfile} className="nv-btn-navy px-4 py-2 rounded-lg text-xs font-semibold disabled:opacity-60 cursor-pointer">
            {savingProfile ? 'Saving...' : 'Save Profile'}
          </button>
        </form>

        <form onSubmit={handleChangePwd} className="p-5 space-y-3.5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#101D35] flex items-center gap-1.5">
              <KeyRound className="w-4 h-4 text-[#172B49]" /> Change Password
            </h3>
            <button
              type="button"
              onClick={() => setShowPwd((v) => !v)}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#172B49] hover:text-[#101D35] cursor-pointer"
            >
              {showPwd ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              {showPwd ? 'Hide' : 'Show'}
            </button>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#172B49] mb-1">Current Password</label>
            <input
              type={showPwd ? 'text' : 'password'}
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="nv-input w-full px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#172B49] mb-1">New Password (min 8 chars)</label>
            <input
              type={showPwd ? 'text' : 'password'}
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="nv-input w-full px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#172B49] mb-1">Confirm New Password</label>
            <input
              type={showPwd ? 'text' : 'password'}
              required
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="nv-input w-full px-3 py-2 text-sm"
            />
          </div>
          <button type="submit" disabled={savingPwd} className="nv-btn-navy px-4 py-2 rounded-lg text-xs font-semibold disabled:opacity-60 cursor-pointer">
            {savingPwd ? 'Updating...' : 'Update Password'}
          </button>
        </form>
      </div>

      <SectionNotice icon={<Shield className="w-4 h-4 text-[#172B49] shrink-0" />}>
        <strong className="text-[#101D35] uppercase mr-1.5">{user.role} Access:</strong>
        <span>{ROLE_PERMISSIONS[user.role].join(' • ')}</span>
      </SectionNotice>

      {user.role === 'admin' && sysSettings && (
        <form onSubmit={handleSaveSystemSettings} className="nv-card p-5 space-y-3.5">
          <h3 className="text-sm font-bold text-[#101D35] flex items-center gap-1.5">
            <Settings className="w-4 h-4 text-[#172B49]" /> Global System Settings (Administrator)
          </h3>
          <label className="flex items-center gap-2 text-xs text-[#101D35] cursor-pointer">
            <input
              type="checkbox"
              checked={sysSettings.allow_self_registration}
              onChange={(e) => setSysSettings({ ...sysSettings, allow_self_registration: e.target.checked })}
              className="accent-[#101D35]"
            />
            Permit public self-registration (strictly creates read-only Viewer accounts)
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div>
              <label className="block font-semibold text-[#172B49] mb-1">Max Image Size (MB)</label>
              <input
                type="number"
                min={1}
                max={50}
                value={sysSettings.max_image_size_mb}
                onChange={(e) => setSysSettings({ ...sysSettings, max_image_size_mb: Number(e.target.value) })}
                className="nv-input w-full px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-[#172B49] mb-1">OCR Low Conf Threshold (%)</label>
              <input
                type="number"
                min={30}
                max={95}
                value={sysSettings.ocr_low_confidence_threshold}
                onChange={(e) => setSysSettings({ ...sysSettings, ocr_low_confidence_threshold: Number(e.target.value) })}
                className="nv-input w-full px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-[#172B49] mb-1">Session Expiry (Minutes)</label>
              <input
                type="number"
                min={15}
                max={1440}
                value={sysSettings.session_expire_minutes}
                onChange={(e) => setSysSettings({ ...sysSettings, session_expire_minutes: Number(e.target.value) })}
                className="nv-input w-full px-3 py-2"
              />
            </div>
          </div>
          <button type="submit" disabled={savingSys} className="nv-btn-navy px-4 py-2 rounded-lg text-xs font-semibold disabled:opacity-60 cursor-pointer">
            {savingSys ? 'Saving...' : 'Save System Settings'}
          </button>
        </form>
      )}
    </div>
  );
};
