import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { AlertOctagon, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

export type ToastVariant = 'success' | 'error' | 'warning' | 'info';

export interface ToastOptions {
  duration?: number;
  dedupKey?: string;
}

interface ToastRecord {
  id: string;
  variant: ToastVariant;
  message: string;
  duration: number;
  exiting: boolean;
  dedupSignature: string;
}

export interface ToastContextValue {
  notify: (variant: ToastVariant, message: string, options?: ToastOptions) => void;
  success: (message: string, options?: ToastOptions) => void;
  error: (message: string, options?: ToastOptions) => void;
  warning: (message: string, options?: ToastOptions) => void;
  info: (message: string, options?: ToastOptions) => void;
  dismiss: (id: string) => void;
  clearAll: () => void;
}

const DEFAULT_DURATIONS: Record<ToastVariant, number> = {
  success: 4000,
  info: 4000,
  warning: 6000,
  error: 7000,
};

const MAX_VISIBLE_TOASTS = 4;
const DEDUP_WINDOW_MS = 1500;
const EXIT_ANIMATION_MS = 270;

const VARIANT_META: Record<
  ToastVariant,
  {
    icon: React.FC<{ className?: string }>;
    borderAccent: string;
    iconWrap: string;
    iconColor: string;
    barColor: string;
    label: string;
  }
> = {
  success: {
    icon: CheckCircle2,
    borderAccent: 'border-l-emerald-600',
    iconWrap: 'bg-emerald-50 border-emerald-200',
    iconColor: 'text-emerald-700',
    barColor: 'bg-emerald-600',
    label: 'Success',
  },
  error: {
    icon: AlertOctagon,
    borderAccent: 'border-l-red-600',
    iconWrap: 'bg-red-50 border-red-200',
    iconColor: 'text-red-700',
    barColor: 'bg-red-600',
    label: 'Error',
  },
  warning: {
    icon: AlertTriangle,
    borderAccent: 'border-l-amber-500',
    iconWrap: 'bg-amber-50 border-amber-200',
    iconColor: 'text-amber-700',
    barColor: 'bg-amber-500',
    label: 'Warning',
  },
  info: {
    icon: Info,
    borderAccent: 'border-l-[#3B82F6]',
    iconWrap: 'bg-[#EAF3FC] border-[#8DBBE8]',
    iconColor: 'text-[#172B49]',
    barColor: 'bg-[#8DBBE8]',
    label: 'Info',
  },
};

const ToastContext = createContext<ToastContextValue | null>(null);

const ToastCard: React.FC<{
  item: ToastRecord;
  onStartDismiss: (id: string) => void;
}> = ({ item, onStartDismiss }) => {
  const meta = VARIANT_META[item.variant];
  const Icon = meta.icon;

  const [paused, setPaused] = useState(false);
  const remainingRef = useRef<number>(item.duration);
  const startedAtRef = useRef<number>(Date.now());
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    if (item.exiting || item.duration <= 0) return;

    if (paused) {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      const elapsed = Date.now() - startedAtRef.current;
      remainingRef.current = Math.max(0, remainingRef.current - elapsed);
      return;
    }

    startedAtRef.current = Date.now();
    timerRef.current = window.setTimeout(() => {
      timerRef.current = null;
      onStartDismiss(item.id);
    }, remainingRef.current);

    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [paused, item.exiting, item.duration, item.id, onStartDismiss]);

  return (
    <div
      role={item.variant === 'error' ? 'alert' : 'status'}
      aria-live={item.variant === 'error' ? 'assertive' : 'polite'}
      aria-atomic="true"
      tabIndex={0}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          e.stopPropagation();
          onStartDismiss(item.id);
        }
      }}
      data-toast-variant={item.variant}
      data-toast-paused={paused ? 'true' : 'false'}
      className={`pointer-events-auto relative overflow-hidden rounded-xl border border-[#B9C9D9]/90 border-l-4 ${meta.borderAccent} bg-white/95 backdrop-blur-md text-[#101D35] shadow-[0_10px_28px_rgba(16,29,53,0.16)] px-3.5 py-2.5 flex items-start gap-2.5 outline-none focus:ring-2 focus:ring-[#8DBBE8] ${
        item.exiting ? 'nv-toast-exit' : 'nv-toast-enter'
      }`}
    >
      <div
        className={`w-7 h-7 rounded-lg border flex items-center justify-center shrink-0 mt-0.5 ${meta.iconWrap}`}
        aria-hidden="true"
      >
        <Icon className={`w-4 h-4 ${meta.iconColor}`} />
      </div>

      <div className="min-w-0 flex-1 pr-1">
        <div className="text-[10px] font-bold uppercase tracking-wider text-[#172B49]/65 leading-none mb-1">
          {meta.label}
        </div>
        <p className="text-xs font-semibold text-[#101D35] leading-snug break-words">
          {item.message}
        </p>
      </div>

      <button
        type="button"
        aria-label="Close notification"
        onClick={() => onStartDismiss(item.id)}
        className="p-1 -mr-1 -mt-0.5 rounded-md text-[#172B49]/55 hover:text-[#101D35] hover:bg-[#F2F5F8] transition cursor-pointer shrink-0 focus:outline-none focus:ring-2 focus:ring-[#8DBBE8]"
      >
        <X className="w-3.5 h-3.5" />
      </button>

      {/* Subtle accent underline */}
      <div className={`absolute bottom-0 left-0 right-0 h-[2px] opacity-30 ${meta.barColor}`} aria-hidden="true" />
    </div>
  );
};

export const ToastProvider: React.FC<{
  children: React.ReactNode;
  offsetTop?: boolean;
}> = ({ children, offsetTop = true }) => {
  const [toasts, setToasts] = useState<ToastRecord[]>([]);
  const recentDedupRef = useRef<Map<string, number>>(new Map());
  const exitTimersRef = useRef<Map<string, number>>(new Map());

  useEffect(() => {
    const timers = exitTimersRef.current;
    return () => {
      timers.forEach((t) => window.clearTimeout(t));
      timers.clear();
    };
  }, []);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => {
      const exists = prev.find((t) => t.id === id);
      if (!exists || exists.exiting) return prev;
      return prev.map((t) => (t.id === id ? { ...t, exiting: true } : t));
    });

    if (!exitTimersRef.current.has(id)) {
      const rmTimer = window.setTimeout(() => {
        exitTimersRef.current.delete(id);
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, EXIT_ANIMATION_MS);
      exitTimersRef.current.set(id, rmTimer);
    }
  }, []);

  const notify = useCallback(
    (variant: ToastVariant, message: string, options?: ToastOptions) => {
      const clean = message.trim();
      if (!clean) return;
      const now = Date.now();
      const dedupSignature = options?.dedupKey || `${variant}:${clean}`;
      const prevTs = recentDedupRef.current.get(dedupSignature);
      if (prevTs && now - prevTs < DEDUP_WINDOW_MS) {
        return;
      }
      recentDedupRef.current.set(dedupSignature, now);
      if (recentDedupRef.current.size > 40) {
        for (const [k, ts] of recentDedupRef.current.entries()) {
          if (now - ts > DEDUP_WINDOW_MS) recentDedupRef.current.delete(k);
        }
      }

      const id = `toast-${now}-${Math.random().toString(36).slice(2, 7)}`;
      const duration = options?.duration ?? DEFAULT_DURATIONS[variant];

      setToasts((prev) => {
        // Avoid duplicating an identical active non-exiting toast
        if (prev.some((t) => !t.exiting && t.dedupSignature === dedupSignature)) {
          return prev;
        }
        const active = prev.filter((t) => !t.exiting);
        let nextList = prev;
        if (active.length >= MAX_VISIBLE_TOASTS) {
          const oldestActive = active[0];
          nextList = prev.filter((t) => t.id !== oldestActive.id);
        }
        return [
          ...nextList,
          {
            id,
            variant,
            message: clean,
            duration,
            exiting: false,
            dedupSignature,
          },
        ];
      });
    },
    [],
  );

  const clearAll = useCallback(() => {
    setToasts([]);
  }, []);

  const value = useMemo<ToastContextValue>(
    () => ({
      notify,
      success: (msg, opts) => notify('success', msg, opts),
      error: (msg, opts) => notify('error', msg, opts),
      warning: (msg, opts) => notify('warning', msg, opts),
      info: (msg, opts) => notify('info', msg, opts),
      dismiss,
      clearAll,
    }),
    [notify, dismiss, clearAll],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <section
        aria-label="Application notifications"
        className={`fixed ${
          offsetTop ? 'top-16 sm:top-[64px]' : 'top-4 sm:top-5'
        } right-4 sm:right-5 z-[120] flex flex-col gap-2.5 w-[calc(100vw-2rem)] sm:w-[360px] max-w-[calc(100vw-2rem)] pointer-events-none`}
      >
        {toasts.map((item) => (
          <ToastCard key={item.id} item={item} onStartDismiss={dismiss} />
        ))}
      </section>
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used within a ToastProvider');
  }
  return ctx;
}
