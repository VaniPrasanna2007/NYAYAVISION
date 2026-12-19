import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Edit3, History, Plus, Search, Settings, Shield, Users, X } from 'lucide-react';
import { adminApi } from '../api/client';
import { ErrorBanner, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import { useToast } from '../context/ToastContext';
import type { AuditLogEntry, SystemSettings, UserPublic, UserRole } from '../types/rule';
import { formatIstDateTime } from '../utils/dateTime';

type AdminTab = 'users' | 'settings' | 'audit';

export const AdminPortalPage: React.FC<{ currentUser: UserPublic }> = ({ currentUser }) => {
  const toast = useToast();
  const [tab, setTab] = useState<AdminTab>('users');
  const [users, setUsers] = useState<UserPublic[]>([]);
  const [userSearch, setUserSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [auditSearch, setAuditSearch] = useState('');
  const [auditActor, setAuditActor] = useState('');
  const [auditPage, setAuditPage] = useState(1);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditTotalPages, setAuditTotalPages] = useState(1);

  const [error, setError] = useState<string | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [creatingUser, setCreatingUser] = useState(false);
  const [savingSettings, setSavingSettings] = useState(false);

  const [showCreateUser, setShowCreateUser] = useState(false);
  const [newUser, setNewUser] = useState({
    email: '',
    full_name: '',
    password: '',
    role: 'inspector' as UserRole,
    department: '',
  });
  const [editingUser, setEditingUser] = useState<UserPublic | null>(null);
  const [editUserForm, setEditUserForm] = useState({
    full_name: '',
    department: '',
    role: 'inspector' as UserRole,
    is_active: true,
  });
  const [savingEditUser, setSavingEditUser] = useState(false);

  const loadUsers = async () => {
    const res = await adminApi.listUsers({ search: userSearch, role: roleFilter });
    setUsers(res.items);
  };

  const loadSettings = async () => {
    setSettings(await adminApi.getSettings());
  };

  const loadAudit = async () => {
    const res = await adminApi.listAuditLogs({
      action: auditSearch || undefined,
      actor_email: auditActor || undefined,
      page: auditPage,
    });
    setAuditLogs(res.items);
    setAuditTotal(res.total);
    setAuditTotalPages(res.total_pages);
  };

  useEffect(() => {
    setError(null);
    if (tab === 'users') void loadUsers().catch((e) => setError(e.message));
    if (tab === 'settings') void loadSettings().catch((e) => setError(e.message));
    if (tab === 'audit') void loadAudit().catch((e) => setError(e.message));
  }, [tab, userSearch, roleFilter, auditSearch, auditActor, auditPage]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError(null);
    setSuccess(null);
    setCreatingUser(true);
    try {
      await adminApi.createUser({
        email: newUser.email,
        full_name: newUser.full_name,
        password: newUser.password,
        role: newUser.role,
        department: newUser.department || undefined,
      });
      setShowCreateUser(false);
      setNewUser({ email: '', full_name: '', password: '', role: 'inspector', department: '' });
      toast.success('User account created.');
      await loadUsers();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to create user';
      setModalError(m);
      toast.error(m);
    } finally {
      setCreatingUser(false);
    }
  };

  const handleOpenEditUser = (u: UserPublic) => {
    setModalError(null);
    setEditingUser(u);
    setEditUserForm({
      full_name: u.full_name,
      department: u.department || '',
      role: u.role,
      is_active: u.is_active,
    });
  };

  const handleSaveEditUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingUser) return;
    setModalError(null);
    setSuccess(null);
    setSavingEditUser(true);
    try {
      const isSelf = editingUser.email === currentUser.email;
      await adminApi.updateUser(editingUser.id, {
        full_name: editUserForm.full_name.trim(),
        department: editUserForm.department.trim(),
        ...(isSelf ? {} : { role: editUserForm.role, is_active: editUserForm.is_active }),
      });
      toast.success(`Updated user ${editingUser.email}.`);
      setEditingUser(null);
      await loadUsers();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to update user';
      setModalError(m);
      toast.error(m);
    } finally {
      setSavingEditUser(false);
    }
  };

  const handleToggleUser = async (u: UserPublic, updates: { is_active?: boolean; role?: UserRole }) => {
    setError(null);
    setSuccess(null);
    try {
      await adminApi.updateUser(u.id, updates);
      toast.success(`Updated ${u.email}.`);
      await loadUsers();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Update failed';
      setError(m);
      toast.error(m);
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setError(null);
    setSuccess(null);
    setSavingSettings(true);
    try {
      const updated = await adminApi.updateSettings({
        allow_self_registration: settings.allow_self_registration,
        max_image_size_mb: settings.max_image_size_mb,
        ocr_low_confidence_threshold: settings.ocr_low_confidence_threshold,
        session_expire_minutes: settings.session_expire_minutes,
      });
      setSettings(updated);
      toast.success('System security & pipeline settings updated.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to update settings';
      setError(m);
      toast.error(m);
    } finally {
      setSavingSettings(false);
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<Shield className="w-5 h-5" />}
        title="Admin Portal"
        subtitle="Manage RBAC accounts, global system settings, and immutable audit logs."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Admin' }]}
        actions={
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'users' as AdminTab, label: 'Users & Roles', icon: Users },
              { id: 'settings' as AdminTab, label: 'Settings', icon: Settings },
              { id: 'audit' as AdminTab, label: 'Audit Logs', icon: History },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setTab(t.id)}
                  className={`flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold cursor-pointer transition ${
                    tab === t.id ? 'nv-tab-active' : 'nv-tab-idle'
                  }`}
                >
                  <Icon className={`w-4 h-4 ${tab === t.id ? 'text-[#8DBBE8]' : 'text-[#172B49]'}`} /> {t.label}
                </button>
              );
            })}
          </div>
        }
      />

      {error && <ErrorBanner message={error} />}

      {tab === 'users' && (
        <div className="space-y-4">
          <div className="nv-card p-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-3 flex-1">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-4 h-4 text-[#172B49]/45 absolute left-3 top-2.5" />
                <input
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                  placeholder="Search email, name, department..."
                  className="nv-input w-full pl-9 pr-3 py-1.5 text-xs"
                />
              </div>
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                className="nv-select px-3 py-1.5 text-xs"
              >
                <option value="">All Roles</option>
                <option value="admin">Administrator</option>
                <option value="inspector">Inspector</option>
                <option value="reviewer">Reviewer</option>
                <option value="viewer">Viewer</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => {
                setModalError(null);
                setShowCreateUser(true);
              }}
              className="nv-btn-ice inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold cursor-pointer"
            >
              <Plus className="w-4 h-4" /> Create User
            </button>
          </div>

          <div className="hidden lg:block nv-card overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="nv-panel-header text-xs uppercase tracking-wider">
                  <th className="py-3 px-4">User</th>
                  <th className="py-3 px-4">Department</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Last Login</th>
                  <th className="py-3 px-4">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#B9C9D9]/45">
                {users.map((u) => {
                  const isSelf = u.email === currentUser.email;
                  return (
                    <tr key={u.id} className="hover:bg-[#F2F5F8]/70 transition">
                      <td className="py-3 px-4">
                        <div className="font-semibold text-[#101D35]">{u.full_name}</div>
                        <div className="text-xs text-[#172B49]/65">{u.email}</div>
                      </td>
                      <td className="py-3 px-4 text-xs text-[#172B49]">{u.department || '—'}</td>
                      <td className="py-3 px-4">
                        <select
                          disabled={isSelf}
                          value={u.role}
                          onChange={(e) => void handleToggleUser(u, { role: e.target.value as UserRole })}
                          className="nv-select px-2.5 py-1 text-xs disabled:bg-[#F2F5F8] disabled:opacity-70"
                        >
                          <option value="admin">admin</option>
                          <option value="inspector">inspector</option>
                          <option value="reviewer">reviewer</option>
                          <option value="viewer">viewer</option>
                        </select>
                      </td>
                      <td className="py-3 px-4 text-xs">
                        <StatusBadge status={u.is_active ? 'ACTIVE' : 'DISABLED'} />
                      </td>
                      <td className="py-3 px-4 text-xs text-[#172B49]/70">
                        {u.last_login_at ? formatIstDateTime(u.last_login_at) : 'Never'}
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleOpenEditUser(u)}
                            className="nv-btn-secondary flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold cursor-pointer"
                          >
                            <Edit3 className="w-3 h-3 text-[#172B49]" /> Edit
                          </button>
                          <button
                            type="button"
                            disabled={isSelf}
                            onClick={() => void handleToggleUser(u, { is_active: !u.is_active })}
                            className="nv-btn-secondary px-2.5 py-1 rounded-lg text-xs font-semibold disabled:opacity-40 cursor-pointer"
                          >
                            {u.is_active ? 'Disable' : 'Activate'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="lg:hidden space-y-3">
            {users.map((u) => {
              const isSelf = u.email === currentUser.email;
              return (
                <div key={u.id} className="nv-card p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-[#101D35] truncate">{u.full_name}</div>
                      <div className="text-[#172B49]/65 truncate">{u.email}</div>
                    </div>
                    <StatusBadge status={u.is_active ? 'ACTIVE' : 'DISABLED'} className="shrink-0" />
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#172B49]/75">
                    <span>Dept: <strong>{u.department || '—'}</strong></span>
                    <span>Role: <strong className="uppercase">{u.role}</strong></span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-[#B9C9D9]/40">
                    <button
                      type="button"
                      onClick={() => handleOpenEditUser(u)}
                      className="nv-btn-secondary flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer"
                    >
                      <Edit3 className="w-3 h-3 text-[#172B49]" /> Edit
                    </button>
                    <button
                      type="button"
                      disabled={isSelf}
                      onClick={() => void handleToggleUser(u, { is_active: !u.is_active })}
                      className="nv-btn-secondary px-2.5 py-1 rounded-lg font-semibold disabled:opacity-40 cursor-pointer"
                    >
                      {u.is_active ? 'Disable' : 'Activate'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {tab === 'settings' && settings && (
        <form onSubmit={handleSaveSettings} className="nv-card p-6 max-w-2xl space-y-4">
          <h3 className="text-sm font-bold text-[#101D35]">Global Security &amp; System Settings</h3>
          <label className="flex items-center gap-2 text-xs font-medium text-[#101D35] cursor-pointer">
            <input
              type="checkbox"
              checked={settings.allow_self_registration}
              onChange={(e) => setSettings({ ...settings, allow_self_registration: e.target.checked })}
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
                value={settings.max_image_size_mb}
                onChange={(e) => setSettings({ ...settings, max_image_size_mb: Number(e.target.value) })}
                className="nv-input w-full px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-[#172B49] mb-1">OCR Low Conf Threshold (%)</label>
              <input
                type="number"
                min={30}
                max={95}
                value={settings.ocr_low_confidence_threshold}
                onChange={(e) => setSettings({ ...settings, ocr_low_confidence_threshold: Number(e.target.value) })}
                className="nv-input w-full px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-[#172B49] mb-1">Session Expiry (Minutes)</label>
              <input
                type="number"
                min={15}
                max={1440}
                value={settings.session_expire_minutes}
                onChange={(e) => setSettings({ ...settings, session_expire_minutes: Number(e.target.value) })}
                className="nv-input w-full px-3 py-2"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={savingSettings}
            className="nv-btn-navy px-4 py-2 rounded-lg text-xs font-semibold disabled:opacity-60 cursor-pointer"
          >
            {savingSettings ? 'Saving Settings...' : 'Save System Settings'}
          </button>
        </form>
      )}

      {tab === 'audit' && (
        <div className="space-y-3">
          <div className="nv-card p-3.5 grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              aria-label="Filter audit logs by action"
              value={auditSearch}
              onChange={(e) => {
                setAuditPage(1);
                setAuditSearch(e.target.value);
              }}
              placeholder="Filter by action (e.g. AUTH_LOGIN, RULE_UPDATED, ADMIN_USER)..."
              className="nv-input w-full px-3 py-2 text-xs"
            />
            <input
              aria-label="Filter audit logs by actor email"
              value={auditActor}
              onChange={(e) => {
                setAuditPage(1);
                setAuditActor(e.target.value);
              }}
              placeholder="Filter by actor email..."
              className="nv-input w-full px-3 py-2 text-xs"
            />
          </div>
          <div className="nv-card overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="nv-panel-header uppercase tracking-wider">
                  <th className="py-2.5 px-4">Timestamp</th>
                  <th className="py-2.5 px-4">Action</th>
                  <th className="py-2.5 px-4">Actor</th>
                  <th className="py-2.5 px-4">Resource</th>
                  <th className="py-2.5 px-4">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#B9C9D9]/45 font-mono">
                {auditLogs.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-6 text-center text-[#172B49]/65 font-sans">
                      No audit events match your filter.
                    </td>
                  </tr>
                ) : (
                  auditLogs.map((a, idx) => (
                    <tr key={idx} className="hover:bg-[#F2F5F8]/70 transition">
                      <td className="py-2.5 px-4 whitespace-nowrap text-[#172B49]">{formatIstDateTime(a.timestamp)}</td>
                      <td className="py-2.5 px-4 font-bold text-[#101D35]">{a.action}</td>
                      <td className="py-2.5 px-4 text-[#172B49]">{a.actor_email}</td>
                      <td className="py-2.5 px-4 text-[#172B49]">{a.resource_type}: {a.resource_id}</td>
                      <td className="py-2.5 px-4 text-[#172B49]/75">
                        {a.details && Object.keys(a.details).length > 0
                          ? Object.entries(a.details)
                              .map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`)
                              .join(' • ')
                          : '—'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between text-xs text-[#172B49]/75">
            <span>
              Page {auditPage} of {auditTotalPages} ({auditTotal} audit entries)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={auditPage <= 1}
                onClick={() => setAuditPage((p) => p - 1)}
                className="nv-btn-secondary flex items-center gap-1 px-3 py-1.5 rounded-lg disabled:opacity-40 cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={auditPage >= auditTotalPages}
                onClick={() => setAuditPage((p) => p + 1)}
                className="nv-btn-secondary flex items-center gap-1 px-3 py-1.5 rounded-lg disabled:opacity-40 cursor-pointer"
              >
                Next <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}

      {showCreateUser && (
        <div role="dialog" aria-modal="true" aria-label="Create User Account" className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-[#8DBBE8]">
            <div className="bg-[#101D35] text-white px-5 py-3.5 flex justify-between items-center border-b-2 border-[#8DBBE8]">
              <h3 className="font-bold text-sm">Create User Account</h3>
              <button type="button" aria-label="Close create user modal" onClick={() => setShowCreateUser(false)} className="cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handleCreateUser} className="p-5 space-y-3 text-sm">
              {modalError && <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-xs">{modalError}</div>}
              <input
                type="email"
                required
                placeholder="Email *"
                value={newUser.email}
                onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <input
                required
                minLength={2}
                placeholder="Full Name *"
                value={newUser.full_name}
                onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Password (min 8 chars) *"
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <select
                aria-label="New user role"
                value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value as UserRole })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white"
              >
                <option value="inspector">Inspector</option>
                <option value="reviewer">Reviewer</option>
                <option value="viewer">Viewer</option>
                <option value="admin">Administrator</option>
              </select>
              <input
                placeholder="Department"
                value={newUser.department}
                onChange={(e) => setNewUser({ ...newUser, department: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <button
                type="submit"
                disabled={creatingUser}
                className="w-full py-2 rounded-lg bg-[#101D35] text-white font-semibold border-b-2 border-[#8DBBE8] disabled:opacity-60 cursor-pointer"
              >
                {creatingUser ? 'Creating Account...' : 'Create Account'}
              </button>
            </form>
          </div>
        </div>
      )}

      {editingUser && (
        <div role="dialog" aria-modal="true" aria-label={`Edit User ${editingUser.email}`} className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-[#8DBBE8]">
            <div className="bg-[#101D35] text-white px-5 py-3.5 flex justify-between items-center border-b-2 border-[#8DBBE8]">
              <div>
                <h3 className="font-bold text-sm">Edit User Account</h3>
                <div className="text-[11px] text-[#8DBBE8]">{editingUser.email}</div>
              </div>
              <button type="button" aria-label="Close edit user modal" onClick={() => setEditingUser(null)} className="cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handleSaveEditUser} className="p-5 space-y-3 text-sm">
              {modalError && <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-xs">{modalError}</div>}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
                <input
                  required
                  minLength={2}
                  value={editUserForm.full_name}
                  onChange={(e) => setEditUserForm({ ...editUserForm, full_name: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
                <input
                  value={editUserForm.department}
                  onChange={(e) => setEditUserForm({ ...editUserForm, department: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Role</label>
                  <select
                    disabled={editingUser.email === currentUser.email}
                    value={editUserForm.role}
                    onChange={(e) => setEditUserForm({ ...editUserForm, role: e.target.value as UserRole })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white disabled:bg-slate-100"
                  >
                    <option value="inspector">Inspector</option>
                    <option value="reviewer">Reviewer</option>
                    <option value="viewer">Viewer</option>
                    <option value="admin">Administrator</option>
                  </select>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-700 pt-5">
                  <input
                    type="checkbox"
                    disabled={editingUser.email === currentUser.email}
                    checked={editUserForm.is_active}
                    onChange={(e) => setEditUserForm({ ...editUserForm, is_active: e.target.checked })}
                  />
                  Account Active
                </label>
              </div>
              <button
                type="submit"
                disabled={savingEditUser}
                className="w-full py-2 rounded-lg bg-[#101D35] text-white font-semibold border-b-2 border-[#8DBBE8] disabled:opacity-60 cursor-pointer"
              >
                {savingEditUser ? 'Saving Changes...' : 'Save User Changes'}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
