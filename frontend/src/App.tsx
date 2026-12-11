import React, { Suspense, lazy, useEffect, useState } from 'react';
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
  BarChart3,
  BookOpen,
  FileCheck2,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  ScanLine,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  UserCircle,
  X,
} from 'lucide-react';
import { api, getStoredToken, setOnSessionExpired, setStoredToken } from './api/client';
import { LoginPage } from './pages/LoginPage';
import type { UserPublic, UserRole } from './types/rule';

const AdminPortalPage = lazy(() => import('./pages/AdminPortalPage').then((m) => ({ default: m.AdminPortalPage })));
const AdminRulesPage = lazy(() => import('./pages/AdminRulesPage').then((m) => ({ default: m.AdminRulesPage })));
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })));
const DashboardPage = lazy(() => import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })));
const EvidenceViewerPage = lazy(() => import('./pages/EvidenceViewerPage').then((m) => ({ default: m.EvidenceViewerPage })));
const InspectionsListPage = lazy(() => import('./pages/InspectionsListPage').then((m) => ({ default: m.InspectionsListPage })));
const ProductScanPage = lazy(() => import('./pages/ProductScanPage').then((m) => ({ default: m.ProductScanPage })));
const ProductsRepositoryPage = lazy(() => import('./pages/ProductsRepositoryPage').then((m) => ({ default: m.ProductsRepositoryPage })));
const ProfilePage = lazy(() => import('./pages/ProfilePage').then((m) => ({ default: m.ProfilePage })));
const ReportsPage = lazy(() => import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage })));
const ScanOcrWorkspace = lazy(() => import('./pages/ScanOcrWorkspace').then((m) => ({ default: m.ScanOcrWorkspace })));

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
        <Link to="/" className="inline-block mt-2 px-4 py-1.5 rounded bg-[#0F1E36] text-white text-xs font-semibold">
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
  return <EvidenceViewerPage scanId={scanId} user={user} onBack={() => navigate('/inspections')} />;
};

const AuthenticatedShell: React.FC<{
  user: UserPublic;
  onUserUpdated: (u: UserPublic) => void;
  onLogout: () => void;
}> = ({ user, onUserUpdated, onLogout }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navItems: { path: string; label: string; icon: React.FC<{ className?: string }>; roles: UserRole[] }[] = [
    { path: '/', label: 'Dashboard', icon: LayoutDashboard, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
    { path: '/scan', label: 'Scan & Inspect', icon: ScanLine, roles: ['admin', 'inspector'] },
    { path: '/inspections', label: 'Inspections', icon: History, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
    { path: '/products', label: 'Products', icon: Package, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
    { path: '/reports', label: 'Reports', icon: FileCheck2, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
    { path: '/analytics', label: 'Analytics', icon: BarChart3, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
    { path: '/rules', label: 'Knowledge Base', icon: BookOpen, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
    { path: '/admin', label: 'Admin', icon: Shield, roles: ['admin'] },
    { path: '/settings', label: 'Settings', icon: Settings, roles: ['admin', 'inspector', 'reviewer', 'viewer'] },
  ];

  const visibleNav = navItems.filter((n) => n.roles.includes(user.role));

  const currentNavLabel =
    visibleNav.find((n) => (n.path === '/' ? location.pathname === '/' : location.pathname.startsWith(n.path)))
      ?.label ||
    (location.pathname.includes('/ocr')
      ? 'Product Detection & OCR'
      : location.pathname.includes('/evidence')
      ? 'Evidence Viewer'
      : location.pathname.startsWith('/profile')
      ? 'Settings & Profile'
      : 'Inspection Workspace');

  const renderSidebarLinks = (onSelect?: () => void) => (
    <nav aria-label="Primary Sidebar Navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
      {visibleNav.map((nav) => {
        const Icon = nav.icon;
        const active =
          nav.path === '/'
            ? location.pathname === '/'
            : nav.path === '/settings'
            ? location.pathname.startsWith('/settings') || location.pathname.startsWith('/profile')
            : location.pathname.startsWith(nav.path);
        return (
          <Link
            key={nav.path}
            to={nav.path}
            onClick={onSelect}
            className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-semibold transition ${
              active
                ? 'bg-[#0D3B32] text-[#DDB75F] border-l-2 border-[#C89B3C]'
                : 'text-slate-200 hover:bg-[#162B4D] hover:text-white'
            }`}
          >
            <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#C89B3C]' : 'text-slate-300'}`} />
            <span className="truncate">{nav.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-[#F4F6F9] flex">
      {/* Persistent Desktop Left Sidebar */}
      <aside className="hidden lg:flex lg:w-60 lg:flex-col lg:shrink-0 bg-[#0A1628] text-white border-r border-[#C89B3C]/30">
        <Link to="/" className="px-4 py-4 border-b border-white/10 flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-[#0D3B32] border border-[#C89B3C] flex items-center justify-center shrink-0">
            <ShieldCheck className="w-5 h-5 text-[#C89B3C]" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-bold tracking-wide text-white truncate">NYAYA VISION</div>
            <div className="text-[10px] text-[#DDB75F] uppercase tracking-wider truncate">Legal Metrology • SIH26034</div>
          </div>
        </Link>

        {renderSidebarLinks()}

        <div className="p-3.5 border-t border-white/10 text-[10px] text-slate-400 leading-relaxed">
          <div className="font-semibold text-[#DDB75F]">Preliminary Screening Tool</div>
          <div>Packaged Commodities Rules, 2011 • Not an official certificate.</div>
        </div>
      </aside>

      {/* Mobile / Tablet Slide-over Navigation Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/50" onClick={() => setMobileMenuOpen(false)} />
          <aside className="relative w-64 max-w-[80vw] bg-[#0A1628] text-white flex flex-col border-r border-[#C89B3C]/40 z-10">
            <div className="px-4 py-3.5 border-b border-white/10 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="w-5 h-5 text-[#C89B3C]" />
                <span className="font-bold text-sm">NYAYA VISION</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
                className="p-1 rounded hover:bg-[#162B4D] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            {renderSidebarLinks(() => setMobileMenuOpen(false))}
          </aside>
        </div>
      )}

      {/* Main Content Area + Consistent Top Bar */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-[#0F1E36] text-white border-b-2 border-[#C89B3C] px-4 sm:px-6 py-3 sticky top-0 z-30">
          <div className="max-w-7xl mx-auto flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                aria-label="Open navigation menu"
                onClick={() => setMobileMenuOpen(true)}
                className="lg:hidden p-1.5 rounded-lg border border-[#C89B3C]/40 hover:bg-[#162B4D] cursor-pointer"
              >
                <Menu className="w-5 h-5 text-[#C89B3C]" />
              </button>
              <div className="min-w-0">
                <div className="text-xs sm:text-sm font-bold tracking-wide truncate">{currentNavLabel}</div>
                <div className="text-[10px] text-[#DDB75F] truncate lg:hidden">NYAYA VISION • SIH26034</div>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3 shrink-0">
              {['admin', 'inspector'].includes(user.role) && !location.pathname.startsWith('/scan') && (
                <button
                  type="button"
                  onClick={() => navigate('/scan')}
                  className="hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#C89B3C] hover:bg-[#A87E25] text-[#0A1628] text-xs font-bold cursor-pointer"
                >
                  <ScanLine className="w-3.5 h-3.5" /> New Scan
                </button>
              )}
              <Link
                to="/settings"
                className="flex items-center gap-2 px-2.5 py-1 rounded-lg hover:bg-[#162B4D] text-right"
              >
                <UserCircle className="w-5 h-5 text-[#C89B3C] shrink-0" />
                <div className="hidden sm:block">
                  <div className="text-xs font-semibold">{user.full_name}</div>
                  <div className="text-[10px] uppercase tracking-wider text-[#DDB75F]">{user.role}</div>
                </div>
              </Link>
              <button
                type="button"
                onClick={onLogout}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#C89B3C]/50 hover:bg-[#162B4D] text-xs font-medium cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5 text-[#C89B3C]" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          </div>
        </header>

        <main className="max-w-7xl w-full mx-auto px-4 sm:px-6 py-5 flex-1">
          <Suspense
            fallback={
              <div className="nv-card p-8 text-center text-xs text-slate-500">
                Loading workspace module...
              </div>
            }
          >
            <Routes>
            <Route
              path="/"
              element={
                <DashboardPage
                  onNewScan={() => navigate('/scan')}
                  onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                />
              }
            />
            <Route
              path="/scan"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector']}>
                  <ProductScanPage
                    onOpenOcr={(id) => navigate(`/inspections/${encodeURIComponent(id)}/ocr`)}
                    onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                  />
                </RoleGuard>
              }
            />
            <Route
              path="/inspections"
              element={
                <InspectionsListPage
                  user={user}
                  onOpenOcr={
                    ['admin', 'inspector', 'reviewer'].includes(user.role)
                      ? (id) => navigate(`/inspections/${encodeURIComponent(id)}/ocr`)
                      : undefined
                  }
                  onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                />
              }
            />
            <Route
              path="/inspections/:scanId/ocr"
              element={
                <RoleGuard user={user} allowedRoles={['admin', 'inspector', 'reviewer']}>
                  <OcrRouteWrapper />
                </RoleGuard>
              }
            />
            <Route path="/inspections/:scanId/evidence" element={<EvidenceRouteWrapper user={user} />} />
            <Route
              path="/products"
              element={
                <ProductsRepositoryPage
                  user={user}
                  onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                />
              }
            />
            <Route
              path="/reports"
              element={
                <ReportsPage
                  user={user}
                  onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
                />
              }
            />
            <Route
              path="/analytics"
              element={<AnalyticsPage onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)} />}
            />
            <Route path="/rules" element={<AdminRulesPage user={user} onLogout={onLogout} embedded />} />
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

        <footer className="bg-white border-t border-slate-200 mt-auto py-3 px-4 sm:px-6">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
            <span>
              <strong className="text-[#0F1E36]">NYAYA VISION</strong> • Legal Metrology (Packaged Commodities) Rules, 2011 • SIH26034
            </span>
            <span>Preliminary Technical Screening Support — Not an Official Government Compliance Certificate</span>
          </div>
        </footer>
      </div>
    </div>
  );
};

export function App() {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [checking, setChecking] = useState(true);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  useEffect(() => {
    setOnSessionExpired((msg) => {
      setUser(null);
      setSessionNotice(msg);
    });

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

  const handleLogout = () => {
    void api.logout().catch(() => {});
    setStoredToken(null);
    setUser(null);
    setSessionNotice('Signed out securely.');
  };

  if (checking) {
    return (
      <div className="min-h-screen bg-[#0A1628] text-white flex items-center justify-center text-sm">
        Initializing NYAYA VISION...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        sessionNotice={sessionNotice}
        onLogin={(u) => {
          setSessionNotice(null);
          setUser(u);
        }}
      />
    );
  }

  return (
    <BrowserRouter>
      <AuthenticatedShell user={user} onUserUpdated={setUser} onLogout={handleLogout} />
    </BrowserRouter>
  );
}

export default App;
