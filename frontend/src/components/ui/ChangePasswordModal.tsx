import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Eye, EyeOff, KeyRound, X } from 'lucide-react';
import { api } from '../../api/client';
import { useToast } from '../../context/ToastContext';
import type { UserPublic } from '../../types/rule';

interface Props {
  open: boolean;
  user: UserPublic;
  onClose: () => void;
}

export const getUserInitials = (fullName?: string, email?: string): string => {
  const src = (fullName || '').trim();
  if (src) {
    const parts = src.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    return src.slice(0, 2).toUpperCase();
  }
  return (email || 'NV').slice(0, 2).toUpperCase();
};

export const ChangePasswordModal: React.FC<Props> = ({ open, user, onClose }) => {
  const toast = useToast();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setCurrentPassword('');
    setNewPassword('');
    setConfirmPassword('');
    setShowCurrent(false);
    setShowNew(false);
    setShowConfirm(false);
    setError(null);
    setSuccess(null);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    if (currentPassword.length < 6) {
      setError('Please enter your current password.');
      return;
    }
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword === currentPassword) {
      setError('New password must be different from your current password.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }

    setSaving(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      toast.success('Password updated successfully.', { dedupKey: 'pwd-updated' });
      onClose();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to update password.';
      setError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-[#101D35]/70 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Change Password"
        className="bg-white border border-[#B9C9D9] rounded-2xl max-w-md w-full overflow-hidden shadow-2xl nv-fade-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="bg-[#101D35] text-[#F2F5F8] px-5 py-3.5 flex items-center justify-between gap-3 border-b border-[#8DBBE8]/30">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-full bg-[#8DBBE8]/20 border border-[#8DBBE8] flex items-center justify-center text-xs font-extrabold text-[#F2F5F8] shrink-0">
              {getUserInitials(user.full_name, user.email)}
            </div>
            <div className="min-w-0">
              <div className="text-sm font-bold text-white flex items-center gap-1.5">
                <KeyRound className="w-3.5 h-3.5 text-[#8DBBE8]" />
                Change Password
              </div>
              <div className="text-[11px] text-[#B9C9D9] truncate">
                {user.full_name} • <span className="uppercase">{user.role}</span>
              </div>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close change password dialog"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-[#172B49] text-[#B9C9D9] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-3.5 text-xs">
          {error && (
            <div className="bg-red-50 border border-red-200 text-red-900 rounded-xl px-3 py-2.5 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-red-700 shrink-0" />
              <span>{error}</span>
            </div>
          )}
          {success && (
            <div className="bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl px-3 py-2.5 flex items-center gap-2 font-medium">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
              <span>{success}</span>
            </div>
          )}

          <div>
            <label htmlFor="nv-cur-pwd" className="block font-semibold text-[#101D35] mb-1">
              Current Password
            </label>
            <div className="relative">
              <input
                id="nv-cur-pwd"
                type={showCurrent ? 'text' : 'password'}
                required
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter current password"
                className="nv-input w-full pl-3 pr-9 py-2 text-xs"
              />
              <button
                type="button"
                aria-label={showCurrent ? 'Hide current password' : 'Show current password'}
                onClick={() => setShowCurrent((v) => !v)}
                className="absolute right-2.5 top-2 text-[#172B49]/65 hover:text-[#101D35] cursor-pointer"
              >
                {showCurrent ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label htmlFor="nv-new-pwd" className="block font-semibold text-[#101D35] mb-1">
              New Password <span className="font-normal text-[#172B49]/65">(min 8 characters)</span>
            </label>
            <div className="relative">
              <input
                id="nv-new-pwd"
                type={showNew ? 'text' : 'password'}
                required
                minLength={8}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter new password"
                className="nv-input w-full pl-3 pr-9 py-2 text-xs"
              />
              <button
                type="button"
                aria-label={showNew ? 'Hide new password' : 'Show new password'}
                onClick={() => setShowNew((v) => !v)}
                className="absolute right-2.5 top-2 text-[#172B49]/65 hover:text-[#101D35] cursor-pointer"
              >
                {showNew ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label htmlFor="nv-confirm-pwd" className="block font-semibold text-[#101D35] mb-1">
              Confirm New Password
            </label>
            <div className="relative">
              <input
                id="nv-confirm-pwd"
                type={showConfirm ? 'text' : 'password'}
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                className="nv-input w-full pl-3 pr-9 py-2 text-xs"
              />
              <button
                type="button"
                aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                onClick={() => setShowConfirm((v) => !v)}
                className="absolute right-2.5 top-2 text-[#172B49]/65 hover:text-[#101D35] cursor-pointer"
              >
                {showConfirm ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-[#B9C9D9]/50">
            <button
              type="button"
              onClick={onClose}
              className="nv-btn-secondary px-3.5 py-2 rounded-lg text-xs font-semibold cursor-pointer"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={saving}
              className="nv-btn-navy px-4 py-2 rounded-lg text-xs font-bold disabled:opacity-60 cursor-pointer"
            >
              {saving ? 'Updating Password...' : 'Save New Password'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
