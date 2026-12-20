import { R1Summary } from './components/inspection/R1Summary';
import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
} from 'react-router-dom';
import {
  Bell,
  ChartNoAxesColumn,
  BookOpen,
  ClipboardCheck,
  FileCheck2,
  FileText,
  FileWarning,
  Globe,
  HelpCircle,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanLine,
  Shield,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import { api, getStoredToken, setOnSessionExpired, setStoredToken } from './api/client';
import { inspectionsApi } from './api/inspectionsApi';
import { OnboardingModal } from './components/onboarding/OnboardingModal';
import { ChangePasswordModal, getUserInitials } from './components/ui/ChangePasswordModal';
import { ToastProvider, useToast } from './context/ToastContext';
import { LanguageProvider, useLanguage } from './i18n/LanguageContext';
import type { UILanguage } from './i18n/translations';
import { LoginPage } from './pages/LoginPage';
import type { InspectionListItem } from './types/inspection';
import type { UserPublic, UserRole } from './types/rule';
import { clearAllScanSessionState, clearSingleScanDraft } from './utils/scanDraftStore';
import { formatIstDateTime } from './utils/dateTime';

const AdminPortalPage = lazy(() => import('./pages/AdminPortalPage').then((m) => ({ default: m.AdminPortalPage })));
const AdminRulesPage = lazy(() => import('./pages/AdminRulesPage').then((m) => ({ default: m.AdminRulesPage })));
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })));
const DashboardPage = lazy(() => import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })));
const EvidenceViewerPage = lazy(() => import('./pages/EvidenceViewerPage').then((m) => ({ default: m.EvidenceViewerPage })));
const InspectionsListPage = lazy(() => import('./pages/InspectionsListPage').then((m) => ({ default: m.InspectionsListPage })));
const OcrResultsHubPage = lazy(() => import('./pages/OcrResultsHubPage').then((m) => ({ default: m.OcrResultsHubPage })));
const ProductScanPage = lazy(() => import('./pages/ProductScanPage').then((m) => ({ default: m.ProductScanPage })));
const ProductsRepositoryPage = lazy(() => import('./pages/ProductsRepositoryPage').then((m) => ({ default: m.ProductsRepositoryPage })));
const ProfilePage = lazy(() => import('./pages/ProfilePage').then((m) => ({ default: m.ProfilePage })));
const ReportsPage = lazy(() => import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage })));
const ReviewHistoryPage = lazy(() => import('./pages/ReviewHistoryPage').then((m) => ({ default: m.ReviewHistoryPage })));
const ReviewQueuePage = lazy(() => import('./pages/ReviewQueuePage').then((m) => ({ default: m.ReviewQueuePage })));
const SavedResultsPage = lazy(() => import('./pages/SavedResultsPage').then((m) => ({ default: m.SavedResultsPage })));
const ScanOcrWorkspace = lazy(() => import('./pages/ScanOcrWorkspace').then((m) => ({ default: m.ScanOcrWorkspace })));
const NyayaSahayakPage = lazy(() => import('./pages/NyayaSahayakPage').then((m) => ({ default: m.NyayaSahayakPage })));
const ConsumerReportsPage = lazy(() => import('./pages/ConsumerReportsPage').then((m) => ({ default: m.ConsumerReportsPage })));

const RoleGuard: React.FC<{
  user: UserPublic;
  allowedRoles: UserRole[];
  children: React.ReactNode;
}> = ({ user, allowedRoles, children }) => {
  if (!allowedRoles.includes(user.role)) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center space-y-2 max-w-lg mx-auto mt-10">
        <ShieldAlert className="w-8 h-8 text-red-700 mx-auto" />
        <h3 className="text-base font-bold text-red-900">Access Denied (403)</h3>
        <p className="text-xs text-red-800">
          Your role (<strong>{user.role}</strong>) does not have permission to access this route.
        </p>
        <Link to="/" className="inline-block mt-2 px-4 py-1.5 rounded bg-[#101D35] text-[#F2F5F8] text-xs font-semibold">
          Return to Dashboard
        </Link>
      </div>
    );
  }
  return <>{children}</>;
};

const OcrRouteWrapper: React.FC = () => {
  const { scanId = '' } = useParams();
  const navigate = useNavigate();
  return (
    <ScanOcrWorkspace
      scanId={scanId}
      onBack={() => navigate('/inspections')}
      onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
    />
  );
};

const EvidenceRouteWrapper: React.FC<{ user: UserPublic }> = ({ user }) => {
  const { scanId = '' } = useParams();
  const navigate = useNavigate();
  return (
    <EvidenceViewerPage
      scanId={scanId}
      user={user}
      onBack={() => navigate(user.role === 'reviewer' ? '/review-queue' : '/inspections')}
    />
  );
};

const AuthenticatedShell: React.FC<{
  user: UserPublic;
  onUserUpdated: (u: UserPublic) => void;
  onLogout: () => void;
}> = ({ user, onUserUpdated, onLogout }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { language, setLanguage, t } = useLanguage();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [pwdModalOpen, setPwdModalOpen] = useState(false);
  const [onboardingOpen, setOnboardingOpen] = useState(() => {
    try {
      return localStorage.getItem(`nyaya_vision_onboarding_done_${user.role}`) !== '1';
    } catch {
      return false;
    }
  });
  const [pendingNotifs, setPendingNotifs] = useState<InspectionListItem[]>([]);

  const handleCloseOnboarding = (completed: boolean) => {
    setOnboardingOpen(false);
    if (completed) {
      try {
        localStorage.setItem(`nyaya_vision_onboarding_done_${user.role}`, '1');
      } catch {
        // Ignore storage restrictions
      }
    }
  };

  const refreshNotifs = useCallback(() => {
    if (user.role === 'viewer' || user.role === 'consumer') {
      setPendingNotifs([]);
      return;
    }
    const isReviewer = user.role === 'reviewer';
    inspectionsApi
      .manage({
        page: 1,
        page_size: 8,
        reviewer_scope: isReviewer ? 'queue' : undefined,
        inspection_status: isReviewer ? 'ACTIVE' : undefined,
        sort_by: 'updated_at',
        sort_dir: 'desc',
      })
      .then((res) => {
        const statuses = isReviewer
          ? ['SUBMITTED', 'IN_REVIEW', 'REOPENED']
          : ['SUBMITTED', 'IN_REVIEW', 'RETURNED', 'REOPENED'];
        setPendingNotifs(res.items.filter((it) => statuses.includes(it.inspection_status)));
      })
      .catch(() => setPendingNotifs([]));
  }, [user.role]);

  useEffect(() => {
    refreshNotifs();
  }, [location.pathname, refreshNotifs]);

  const isConsumerTier = user.role === 'viewer' || user.role === 'consumer';
  const navItems: { path: string; label: string; icon: React.FC<{ className?: string }>; roles: UserRole[] }[] =
    user.role === 'inspector'
      ? [
          { path: '/', label: t('nav.inspectorDashboard'), icon: LayoutDashboard, roles: ['inspector'] },
          { path: '/scan', label: t('nav.scan'), icon: ScanLine, roles: ['inspector'] },
          { path: '/ocr', label: t('nav.ocr'), icon: FileText, roles: ['inspector'] },
          { path: '/inspections', label: t('nav.inspections'), icon: History, roles: ['inspector'] },
          { path: '/reports', label: t('nav.reports'), icon: FileCheck2, roles: ['inspector'] },
          { path: '/consumer-reports', label: t('nav.consumerReports'), icon: FileWarning, roles: ['inspector'] },
        ]
      : user.role === 'reviewer'
      ? [
          { path: '/', label: t('nav.reviewerDashboard'), icon: LayoutDashboard, roles: ['reviewer'] },
          { path: '/review-queue', label: t('nav.reviewQueue'), icon: ClipboardCheck, roles: ['reviewer'] },
          { path: '/review-history', label: t('nav.reviewHistory'), icon: History, roles: ['reviewer'] },
          { path: '/reports', label: t('nav.reports'), icon: FileCheck2, roles: ['reviewer'] },
          { path: '/rules', label: t('nav.rules'), icon: BookOpen, roles: ['reviewer'] },
        ]
      : isConsumerTier
      ? [
          { path: '/', label: t('nav.sahayak'), icon: Sparkles, roles: ['viewer', 'consumer'] },
          { path: '/consumer-reports', label: t('nav.consumerReports'), icon: FileWarning, roles: ['viewer', 'consumer'] },
          { path: '/rules', label: t('nav.rules'), icon: BookOpen, roles: ['viewer', 'consumer'] },
        ]
      : [
          { path: '/', label: t('nav.dashboard'), icon: LayoutDashboard, roles: ['admin'] },
          { path: '/scan', label: t('nav.scan'), icon: ScanLine, roles: ['admin'] },
          { path: '/inspections', label: t('nav.allInspections'), icon: History, roles: ['admin'] },
          { path: '/reports', label: t('nav.reports'), icon: FileCheck2, roles: ['admin'] },
          { path: '/consumer-reports', label: t('nav.consumerReports'), icon: FileWarning, roles: ['admin'] },
          { path: '/rules', label: t('nav.rules'), icon: BookOpen, roles: ['admin'] },
          { path: '/admin', label: t('nav.admin'), icon: Shield, roles: ['admin'] },
        ];

  navItems.push({ path: '/r1', label: t('nav.r1'), icon: ChartNoAxesColumn, roles: ['admin', 'inspector', 'reviewer'] });
  const visibleNav = navItems.filter((n) => n.roles.includes(user.role));

  const isNavActive = (path: string) => {
    if (path === '/') return location.pathname === '/';
    if (path === '/ocr') return location.pathname === '/ocr' || location.pathname.endsWith('/ocr');
    if (path === '/review-queue') {
      return (
        location.pathname.startsWith('/review-queue') ||
        (user.role === 'reviewer' && location.pathname.startsWith('/inspections'))
      );
    }
    if (path === '/inspections') return location.pathname.startsWith('/inspections') && !location.pathname.endsWith('/ocr');
    return location.pathname.startsWith(path);
  };

  const isDashboard = location.pathname === '/' && !isConsumerTier;
  const isViewerSahayakFullScreen =
    isConsumerTier && (location.pathname === '/' || location.pathname === '/sahayak');

  const renderMobileLinks = (onSelect?: () => void) => (
    <nav aria-label="Mobile Navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
      {visibleNav.map((nav) => {
        const Icon = nav.icon;
        const active = isNavActive(nav.path);
        return (
          <Link
            key={nav.path}
            to={nav.path}
            onClick={() => {
              onSelect?.();
            }}
            className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-semibold transition ${
              active
                ? 'bg-gradient-to-r from-[#B9C9D9] to-[#8DBBE8] text-[#101D35]'
                : 'text-[#F2F5F8] hover:bg-[#172B49]'
            }`}
          >
            <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#101D35]' : 'text-[#8DBBE8]'}`} />
            <span className="truncate">{nav.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className={isViewerSahayakFullScreen ? 'min-h-[100dvh] bg-[#091224] flex flex-col text-[#F2F5F8]' : 'min-h-screen bg-[#F2F5F8] flex flex-col text-[#172B49]'}>
      {/* Royal Navy Horizontal Top Bar for Inspector/Reviewer/Admin & Viewer sub-routes */}
      {!isViewerSahayakFullScreen && (
      <header className="bg-gradient-to-r from-[#101D35] via-[#132340] to-[#172B49] text-[#F2F5F8] border-b border-[#8DBBE8]/30 px-3 sm:px-6 h-14 shrink-0 flex items-center sticky top-0 z-40 shadow-sm">
        <div className="max-w-[1440px] w-full mx-auto flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-[#8DBBE8]/40 hover:bg-[#172B49] cursor-pointer"
            >
              <Menu className="w-5 h-5 text-[#8DBBE8]" />
            </button>
            <Link to="/" aria-label="NYAYA VISION Home" className="flex items-center shrink-0">
              <img
                src="/assets/nyaya-vision-logo-header.png"
                alt="NYAYA VISION — Legal Metrology • AI-Powered Packaged Commodity Inspection"
                className="hidden sm:block h-[46px] lg:h-[50px] w-auto max-w-[245px] object-contain object-left select-none"
              />
              <img
                src="/assets/nyaya-vision-emblem.png"
                alt="NYAYA VISION"
                className="sm:hidden h-9 w-auto object-contain select-none"
              />
            </Link>

            <nav aria-label="Primary Top Navigation" className="hidden lg:flex items-center gap-1 ml-3 xl:ml-5">
              {visibleNav.map((nav) => {
                const Icon = nav.icon;
                const active = isNavActive(nav.path);
                return (
                  <Link
                    key={nav.path}
                    to={nav.path}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs transition whitespace-nowrap ${
                      active
                        ? 'bg-gradient-to-r from-[#B9C9D9] to-[#8DBBE8] text-[#101D35] font-bold shadow-xs'
                        : 'text-[#F2F5F8]/90 hover:bg-[#172B49] hover:text-white font-medium'
                    }`}
                  >
                    <Icon className={`w-3.5 h-3.5 shrink-0 ${active ? 'text-[#101D35]' : 'text-[#8DBBE8]'}`} />
                    <span>{nav.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0 relative">
            <label className="sr-only" htmlFor="header-ui-lang">
              {t('nav.language')}
            </label>
            <div className="inline-flex items-center gap-1 rounded-lg border border-[#8DBBE8]/35 bg-[#172B49]/70 px-1.5 py-1">
              <Globe className="w-3.5 h-3.5 text-[#8DBBE8] shrink-0 hidden sm:block" />
              <select
                id="header-ui-lang"
                aria-label={t('nav.language')}
                value={language}
                onChange={(e) => setLanguage(e.target.value as UILanguage)}
                className="bg-transparent text-[#F2F5F8] text-[11px] font-semibold focus:outline-none cursor-pointer"
              >
                <option value="en" className="text-[#101D35]">EN</option>
                <option value="te" className="text-[#101D35]">తెలుగు</option>
                <option value="hi" className="text-[#101D35]">हिन्दी</option>
              </select>
            </div>

            <button
              type="button"
              onClick={() => setOnboardingOpen(true)}
              aria-label={t('onboard.replay')}
              title={t('onboard.replay')}
              className="hidden sm:inline-flex items-center gap-1 px-2 py-1.5 rounded-lg border border-[#8DBBE8]/35 hover:bg-[#172B49] text-[11px] font-semibold text-[#F2F5F8] cursor-pointer transition"
            >
              <HelpCircle className="w-3.5 h-3.5 text-[#8DBBE8]" />
              <span className="hidden xl:inline">{t('nav.guide')}</span>
            </button>

            {/* Notification Bell (hidden for Consumer/Viewer assistant) */}
            {!isConsumerTier && (
            <div className="relative">
              <button
                type="button"
                aria-label="Workflow notifications"
                onClick={() => {
                  setPwdModalOpen(false);
                  setNotifOpen((o) => {
                    if (!o) refreshNotifs();
                    return !o;
                  });
                }}
                className="relative p-1.5 rounded-lg hover:bg-[#172B49] border border-transparent hover:border-[#8DBBE8]/40 cursor-pointer transition"
              >
                <Bell className="w-4 h-4 text-[#B9C9D9]" />
                {pendingNotifs.length > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-[#8DBBE8] text-[#101D35] text-[9px] font-bold flex items-center justify-center">
                    {pendingNotifs.length}
                  </span>
                )}
              </button>

              {notifOpen && (
                <>
                  <div className="fixed inset-0 z-40" onClick={() => setNotifOpen(false)} />
                  <div className="absolute right-0 mt-2 w-80 bg-white text-[#172B49] rounded-xl shadow-xl border border-[#B9C9D9] z-50 overflow-hidden text-xs">
                    <div className="nv-panel-header px-3.5 py-2.5 font-bold flex items-center justify-between">
                      <span>Pending Workflow Alerts ({pendingNotifs.length})</span>
                      <button type="button" onClick={() => setNotifOpen(false)} className="cursor-pointer">
                        <X className="w-3.5 h-3.5 text-[#8DBBE8]" />
                      </button>
                    </div>
                    <div className="divide-y divide-[#B9C9D9]/40 max-h-64 overflow-y-auto">
                      {pendingNotifs.length === 0 ? (
                        <div className="p-4 text-center text-[#172B49]/65">No pending review or return alerts.</div>
                      ) : (
                        pendingNotifs.map((n) => (
                          <button
                            key={n.scan_id}
                            type="button"
                            onClick={() => {
                              setNotifOpen(false);
                              navigate(`/inspections/${encodeURIComponent(n.scan_id)}/evidence`);
                            }}
                            className="w-full text-left px-3.5 py-2.5 hover:bg-[#F2F5F8] space-y-0.5 cursor-pointer transition"
                          >
                            <div className="flex items-center justify-between gap-2 font-bold text-[#101D35]">
                              <span className="truncate">{n.product_name}</span>
                              <span className="text-[10px] px-2 py-0.5 rounded-full nv-badge-review font-bold">
                                {n.inspection_status.replace(/_/g, ' ')}
                              </span>
                            </div>
                            <div className="text-[11px] font-mono text-[#172B49]/70">{n.inspection_id || n.scan_id}</div>
                            <div className="text-[10px] text-[#172B49]/65">
                              {formatIstDateTime(
                                n.last_decision_at || n.resubmitted_at || n.submitted_at || n.updated_at || n.created_at,
                              )}
                            </div>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>
            )}

            {/* Neat Circular Profile Icon -> Directly Opens Password Change Modal */}
            <button
              type="button"
              aria-label="Open change password"
              title={`${user.full_name} (${user.role.toUpperCase()}) — Change Password`}
              onClick={() => {
                setNotifOpen(false);
                setPwdModalOpen(true);
              }}
              className="w-9 h-9 rounded-full bg-[#8DBBE8]/20 border border-[#8DBBE8]/75 hover:bg-[#8DBBE8]/35 hover:border-[#8DBBE8] flex items-center justify-center text-xs font-extrabold text-[#F2F5F8] cursor-pointer transition shrink-0"
            >
              {getUserInitials(user.full_name, user.email)}
            </button>

            <button
              type="button"
              onClick={onLogout}
              className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-[#B9C9D9]/45 hover:bg-[#172B49] text-xs font-medium text-[#F2F5F8] cursor-pointer whitespace-nowrap transition"
            >
              <LogOut className="w-3.5 h-3.5 text-[#8DBBE8]" />
              <span>{t('nav.signOut')}</span>
            </button>
          </div>
        </div>
      </header>
      )}

      <OnboardingModal open={onboardingOpen} onClose={handleCloseOnboarding} />

      <ChangePasswordModal
        open={pwdModalOpen}
        user={user}
        onClose={() => setPwdModalOpen(false)}
      />

      {/* Mobile / Tablet Slide-over Navigation Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/55" onClick={() => setMobileMenuOpen(false)} />
          <aside className="relative w-64 max-w-[80vw] bg-[#101D35] text-[#F2F5F8] flex flex-col border-r border-[#8DBBE8]/40 z-10">
            <div className="px-4 py-3 border-b border-[#8DBBE8]/20 flex items-center justify-between">
              <img
                src="/assets/nyaya-vision-logo-header.png"
                alt="NYAYA VISION"
                className="h-9 w-auto max-w-[180px] object-contain object-left"
              />
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
                className="p-1 rounded hover:bg-[#172B49] cursor-pointer"
              >
                <X className="w-4 h-4 text-[#8DBBE8]" />
              </button>
            </div>
            {renderMobileLinks(() => setMobileMenuOpen(false))}
            <div className="p-3 border-t border-[#8DBBE8]/20 space-y-2">
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  setOnboardingOpen(true);
                }}
                className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg border border-[#8DBBE8]/35 hover:bg-[#172B49] text-xs font-semibold text-[#F2F5F8] cursor-pointer"
              >
                <HelpCircle className="w-3.5 h-3.5 text-[#8DBBE8]" />
                <span>{t('onboard.replay')}</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  onLogout();
                }}
                className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg border border-[#B9C9D9]/45 hover:bg-[#172B49] text-xs font-semibold text-[#F2F5F8] cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5 text-[#8DBBE8]" />
                <span>{t('nav.signOut')}</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content Area (Full-bleed for Dashboard Hero & Viewer NYAYA SAHAYAK; centered container for inner modules) */}
      <main
        className={
          isViewerSahayakFullScreen || isDashboard
            ? 'w-full flex-1 flex flex-col'
            : 'max-w-[1440px] w-full mx-auto px-3 sm:px-5 py-3.5 flex-1'
        }
      >
        <Suspense
          fallback={
            <div className={isViewerSahayakFullScreen ? 'flex-1 flex items-center justify-center p-6 text-xs text-[#B9C9D9]' : 'max-w-[1440px] mx-auto p-6'}>
              <div className={isViewerSahayakFullScreen ? 'px-6 py-4 rounded-xl bg-[#101D35]/80 border border-[#8DBBE8]/30' : 'nv-card p-8 text-center text-xs text-[#172B49]/70'}>
                Loading NYAYA SAHAYAK...
              </div>
            </div>
          }
        >
          <Routes>
            <Route
              path="/"
              element={
                isConsumerTier ? (
                  <NyayaSahayakPage
                    user={user}
                    onUserUpdated={onUserUpdated}
                    onOpenChangePassword={() => {
                      setNotifOpen(false);
                      setPwdModalOpen(true);
                    }}
                    onLogout={onLogout}
                  />
                ) : (
                  <DashboardPage
                    user={user}
                    onNewScan={() => navigate('/scan')}
                    onOpenInspections={() => navigate('/inspections')}
                    onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                  />
                )
              }
            />
            <Route
              path="/sahayak"
              element={
                <RoleGuard user={user} allowedRoles={['consumer', 'viewer', 'admin']}>
                  <NyayaSahayakPage
                    user={user}
                    onUserUpdated={onUserUpdated}
                    onOpenChangePassword={() => {
                      setNotifOpen(false);
                      setPwdModalOpen(true);
                    }}
                    onLogout={onLogout}
                  />
                </RoleGuard>
              }
            />
            <Route
              path="/consumer-reports"
              element={
                <RoleGuard user={user} allowedRoles={['consumer', 'viewer', 'inspector', 'admin']}>
                  <ConsumerReportsPage user={user} />
                </RoleGuard>
              }
            />
            <Route
              path="/scan"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector']}>
                  <ProductScanPage
                    user={user}
                    onOpenOcr={(id) => navigate(`/inspections/${encodeURIComponent(id)}/ocr`)}
                    onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                  />
                </RoleGuard>
              }
            />
            <Route
              path="/review-queue"
              element={
                <RoleGuard user={user} allowedRoles={['reviewer', 'admin']}>
                  <ReviewQueuePage user={user} />
                </RoleGuard>
              }
            />
            <Route
              path="/review-history"
              element={
                <RoleGuard user={user} allowedRoles={['reviewer', 'admin']}>
                  <ReviewHistoryPage />
                </RoleGuard>
              }
            />
            <Route
              path="/inspections"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  {user.role === 'reviewer' ? (
                    <ReviewQueuePage user={user} />
                  ) : (
                    <InspectionsListPage
                      user={user}
                      onOpenResults={(id) => navigate(`/inspections/${encodeURIComponent(id)}/results`)}
                      onOpenOcr={
                        ['admin', 'inspector'].includes(user.role)
                          ? (id) => navigate(`/inspections/${encodeURIComponent(id)}/ocr`)
                          : undefined
                      }
                      onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                    />
                  )}
                </RoleGuard>
              }
            />
            <Route
              path="/inspections/:scanId/results"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  <SavedResultsPage user={user} />
                </RoleGuard>
              }
            />
            <Route
              path="/ocr"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector']}>
                  <OcrResultsHubPage />
                </RoleGuard>
              }
            />
            <Route
              path="/inspections/:scanId/ocr"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector']}>
                  <OcrRouteWrapper />
                </RoleGuard>
              }
            />
            <Route
              path="/inspections/:scanId/evidence"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  <EvidenceRouteWrapper user={user} />
                </RoleGuard>
              }
            />
            <Route
              path="/products"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  <ProductsRepositoryPage
                    user={user}
                    onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                  />
                </RoleGuard>
              }
            />
            <Route
              path="/reports"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  <ReportsPage
                    user={user}
                    onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                  />
                </RoleGuard>
              }
            />
            <Route path="/r1" element={
              <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                <main className="mx-auto max-w-4xl space-y-4 py-4">
                  <h1 className="text-2xl font-bold text-slate-900">R1 Evaluation</h1>
                  <p className="text-sm text-slate-600">Phase 2 requires at least 85% correct field checks on 50 independently annotated package photos.</p>
                  <R1Summary expanded />
                </main>
              </RoleGuard>
            } />
            <Route
              path="/analytics"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  <AnalyticsPage onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)} />
                </RoleGuard>
              }
            />
            <Route
              path="/rules"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer', 'consumer', 'viewer']}>
                  <AdminRulesPage user={user} onLogout={onLogout} embedded />
                </RoleGuard>
              }
            />
            <Route
              path="/admin"
              element={
                <RoleGuard user={user} allowedRoles={['admin']}>
                  <AdminPortalPage currentUser={user} />
                </RoleGuard>
              }
            />
            <Route path="/settings" element={<ProfilePage user={user} onUserUpdated={onUserUpdated} />} />
            <Route path="/profile" element={<ProfilePage user={user} onUserUpdated={onUserUpdated} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
};

const AppContent: React.FC<{
  user: UserPublic | null;
  setUser: React.Dispatch<React.SetStateAction<UserPublic | null>>;
  checking: boolean;
  sessionNotice: string | null;
  setSessionNotice: React.Dispatch<React.SetStateAction<string | null>>;
}> = ({ user, setUser, checking, sessionNotice, setSessionNotice }) => {
  const toast = useToast();

  useEffect(() => {
    setOnSessionExpired((msg) => {
      void clearSingleScanDraft();
      clearAllScanSessionState();
      setUser(null);
      setSessionNotice(msg);
      toast.warning(msg, { dedupKey: 'session-expired' });
    });
  }, [setUser, setSessionNotice, toast]);

  const handleLogout = () => {
    void api.logout().catch(() => {});
    void clearSingleScanDraft();
    clearAllScanSessionState();
    if (user?.email) {
      sessionStorage.removeItem(`nyaya_sahayak_active_chat_${user.email.toLowerCase()}`);
    }
    if (window.location.pathname !== '/' || window.location.search) {
      window.history.replaceState(null, '', '/');
    }
    setStoredToken(null);
    setUser(null);
    setSessionNotice(null);
    toast.info('Signed out securely.', { dedupKey: 'logout' });
  };

  if (checking) {
    return (
      <div className="min-h-screen bg-[#101D35] text-[#F2F5F8] flex items-center justify-center text-sm">
        Initializing NYAYA VISION...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        sessionNotice={sessionNotice}
        onLogin={(u) => {
          if (window.location.pathname !== '/' || window.location.search) {
            window.history.replaceState(null, '', '/');
          }
          setSessionNotice(null);
          setUser(u);
          toast.success(`Signed in as ${u.full_name} (${u.role.toUpperCase()}).`, {
            dedupKey: `login-${u.email}`,
          });
        }}
      />
    );
  }

  return (
    <BrowserRouter>
      <AuthenticatedShell user={user} onUserUpdated={setUser} onLogout={handleLogout} />
    </BrowserRouter>
  );
};

export function App() {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [checking, setChecking] = useState(true);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setChecking(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        setSessionNotice(null);
      })
      .catch(() => setStoredToken(null))
      .finally(() => setChecking(false));
  }, []);

  return (
    <LanguageProvider>
      <ToastProvider offsetTop={Boolean(user)}>
        <AppContent
          user={user}
          setUser={setUser}
          checking={checking}
          sessionNotice={sessionNotice}
          setSessionNotice={setSessionNotice}
        />
      </ToastProvider>
    </LanguageProvider>
  );
}

export default App;
