import React, { useEffect, useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';

export interface HeroFeatureItem {
  icon: LucideIcon;
  line1: string;
  line2: string;
}

export interface HeroActionConfig {
  label: string;
  to?: string;
  onClick?: () => void;
  icon?: LucideIcon;
  iconAfter?: boolean;
}

export interface CurvedHeroSectionProps {
  titlePrefix?: string;
  titleHighlight?: string;
  eyebrow?: string;
  subtitle: string;
  tagline: string;
  features: HeroFeatureItem[];
  primaryAction: HeroActionConfig;
  secondaryAction: HeroActionConfig;
  footerNote: string;
  videoUrl: string | null;
  fallbackImageUrl: string;
  mediaCaption: string;
}

/**
 * Dual-layer video/poster renderer inside the clipped semi-circular hero region:
 * - Synchronized blurred cover layer fills the full clipped arc seamlessly.
 * - Foreground contain layer preserves the complete 16:9 frame without cropping or distortion.
 */
const DualLayerCurvedMedia: React.FC<{
  videoUrl: string | null;
  fallbackImageUrl: string;
  caption: string;
  videoFailed: boolean;
  onVideoError: () => void;
}> = ({ videoUrl, fallbackImageUrl, caption, videoFailed, onVideoError }) => {
  const showVideo = Boolean(videoUrl && !videoFailed);
  const fgRef = useRef<HTMLVideoElement | null>(null);
  const bgRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (!showVideo) return;
    const fg = fgRef.current;
    const bg = bgRef.current;
    if (!fg || !bg) return;

    const syncTime = () => {
      if (Math.abs(bg.currentTime - fg.currentTime) > 0.12) {
        try {
          bg.currentTime = fg.currentTime;
        } catch {
          // ignore initial seek while loading metadata
        }
      }
    };
    const syncPlay = () => {
      syncTime();
      if (bg.paused) {
        void bg.play().catch(() => {});
      }
    };
    const syncPause = () => {
      if (!bg.paused) {
        bg.pause();
      }
    };

    fg.addEventListener('play', syncPlay);
    fg.addEventListener('pause', syncPause);
    fg.addEventListener('seeked', syncTime);
    fg.addEventListener('timeupdate', syncTime);
    return () => {
      fg.removeEventListener('play', syncPlay);
      fg.removeEventListener('pause', syncPause);
      fg.removeEventListener('seeked', syncTime);
      fg.removeEventListener('timeupdate', syncTime);
    };
  }, [showVideo, videoUrl]);

  return (
    <div className="relative w-full h-full overflow-hidden bg-[#101D35]">
      {showVideo ? (
        <>
          <video
            ref={bgRef}
            src={videoUrl!}
            autoPlay
            loop
            muted
            playsInline
            preload="auto"
            aria-hidden="true"
            tabIndex={-1}
            className="absolute inset-0 w-full h-full object-cover object-center scale-115 blur-xl brightness-[0.45] pointer-events-none select-none"
          />
          <video
            ref={fgRef}
            src={videoUrl!}
            poster={fallbackImageUrl}
            autoPlay
            loop
            muted
            playsInline
            preload="auto"
            aria-label={caption}
            onError={onVideoError}
            className="relative z-10 w-full h-full object-contain object-center block"
          />
        </>
      ) : (
        <>
          <img
            src={fallbackImageUrl}
            alt=""
            aria-hidden="true"
            className="absolute inset-0 w-full h-full object-cover object-center scale-110 blur-lg brightness-[0.65] pointer-events-none select-none"
          />
          <img
            src={fallbackImageUrl}
            alt={caption}
            className="relative z-10 w-full h-full object-contain object-center block"
          />
        </>
      )}

      {/* Subtle inner arc edge depth blending into Royal Navy left */}
      <div
        className="absolute inset-0 z-20 pointer-events-none"
        style={{
          background:
            'linear-gradient(90deg, rgba(16,29,53,0.42) 0%, rgba(16,29,53,0.12) 15%, transparent 34%)',
        }}
      />
    </div>
  );
};

const HeroActionControl: React.FC<{
  action: HeroActionConfig;
  variant: 'primary' | 'secondary';
}> = ({ action, variant }) => {
  const Icon = action.icon;
  const className =
    variant === 'primary'
      ? 'inline-flex items-center gap-2 rounded-full nv-btn-primary px-5 sm:px-6 py-2.5 text-xs sm:text-sm font-bold shadow-md hover:brightness-105 transition cursor-pointer'
      : 'inline-flex items-center gap-2 rounded-full bg-[#172B49]/90 border border-[#B9C9D9]/60 text-[#F2F5F8] hover:bg-[#1E3557] px-5 sm:px-6 py-2.5 text-xs sm:text-sm font-semibold transition cursor-pointer';

  const content = (
    <>
      {Icon && !action.iconAfter && (
        <Icon className={`w-4 h-4 ${variant === 'secondary' ? 'text-[#8DBBE8]' : ''}`} />
      )}
      <span>{action.label}</span>
      {Icon && action.iconAfter && (
        <Icon className={`w-4 h-4 ${variant === 'secondary' ? 'text-[#8DBBE8]' : ''}`} />
      )}
    </>
  );

  if (action.to) {
    return (
      <Link to={action.to} className={className}>
        {content}
      </Link>
    );
  }
  return (
    <button type="button" onClick={action.onClick} className={className}>
      {content}
    </button>
  );
};

export const CurvedHeroSection: React.FC<CurvedHeroSectionProps> = ({
  titlePrefix = 'NYAYA',
  titleHighlight = 'VISION',
  eyebrow,
  subtitle,
  tagline,
  features,
  primaryAction,
  secondaryAction,
  footerNote,
  videoUrl,
  fallbackImageUrl,
  mediaCaption,
}) => {
  const uid = useId().replace(/:/g, '_');
  const desktopClipId = `nv_hero_arc_desktop_${uid}`;
  const mobileClipId = `nv_hero_arc_mobile_${uid}`;
  const [videoFailed, setVideoFailed] = useState(false);

  useEffect(() => {
    setVideoFailed(false);
  }, [videoUrl]);

  return (
    <section
      className="relative w-full bg-[#101D35] overflow-hidden border-b border-[#8DBBE8]/35 lg:h-[435px] xl:h-[452px] 2xl:h-[510px]"
      style={{
        backgroundImage: 'radial-gradient(circle at 20% 42%, #172B49 0%, #101D35 72%)',
      }}
    >
      {/* Inline SVG clipPaths for curved semi-circular desktop & mobile/tablet masks */}
      <svg width="0" height="0" className="absolute pointer-events-none" aria-hidden="true">
        <defs>
          <clipPath id={desktopClipId} clipPathUnits="objectBoundingBox">
            <path d="M 0.16 0 C 0.015 0.28, 0.015 0.72, 0.075 1 L 1 1 L 1 0 Z" />
          </clipPath>
          <clipPath id={mobileClipId} clipPathUnits="objectBoundingBox">
            <path d="M 0.09 0 C -0.01 0.30, -0.01 0.70, 0.09 1 L 1 1 L 1 0 Z" />
          </clipPath>
        </defs>
      </svg>

      {/* Desktop Right-Side Curved Semi-Circular Video Container directly clipped to the arc */}
      <div
        className="hidden lg:block absolute top-0 bottom-0 right-0 z-10 overflow-hidden"
        style={{
          left: '42%',
          right: 0,
          clipPath: `url(#${desktopClipId})`,
          WebkitClipPath: `url(#${desktopClipId})`,
        }}
      >
        <DualLayerCurvedMedia
          videoUrl={videoUrl}
          fallbackImageUrl={fallbackImageUrl}
          caption={mediaCaption}
          videoFailed={videoFailed}
          onVideoError={() => setVideoFailed(true)}
        />
      </div>

      {/* Desktop Curved Edge Outline matching exact clipPath boundary */}
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="hidden lg:block absolute top-0 bottom-0 h-full pointer-events-none z-20"
        style={{ left: '42%', width: '58%' }}
        aria-hidden="true"
      >
        <path
          d="M 12.5 0 C -1 30, -1 70, 4.5 100"
          fill="none"
          stroke="rgba(185, 201, 217, 0.35)"
          strokeWidth="0.4"
        />
        <path
          d="M 16 0 C 1.5 28, 1.5 72, 7.5 100"
          fill="none"
          stroke="#8DBBE8"
          strokeWidth="0.65"
          strokeOpacity="0.92"
        />
      </svg>

      {/* Left Navy Content Column aligned inside max-w-[1440px] */}
      <div className="max-w-[1440px] mx-auto relative lg:h-full flex flex-col justify-center">
        <div className="relative z-20 lg:w-[41%] max-w-[540px] px-5 sm:px-8 xl:px-10 py-7 lg:py-10 flex flex-col justify-center">
          <div className="flex items-center gap-2.5 mb-3">
            <div className="w-14 h-[2px] bg-[#8DBBE8]/80" />
            {eyebrow && (
              <span className="text-[10px] font-bold uppercase tracking-widest text-[#8DBBE8]">
                {eyebrow}
              </span>
            )}
          </div>

          <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-none">
            <span className="text-[#F2F5F8]">{titlePrefix} </span>
            <span className="text-[#8DBBE8]">{titleHighlight}</span>
          </h1>

          <p className="text-sm sm:text-base text-[#F2F5F8]/95 mt-2.5 font-medium">{subtitle}</p>
          <p className="text-sm sm:text-base italic font-medium text-[#8DBBE8] mt-0.5">{tagline}</p>

          {/* Three Feature Pillars */}
          <div className="mt-6 grid grid-cols-3 gap-3 sm:gap-6 max-w-md">
            {features.map((feat) => {
              const Icon = feat.icon;
              return (
                <div key={feat.line1} className="flex flex-col items-center text-center">
                  <div className="w-12 h-12 rounded-full border border-[#8DBBE8]/60 bg-[#172B49]/90 flex items-center justify-center shadow-[0_0_22px_rgba(141,187,232,0.18)]">
                    <Icon className="w-5 h-5 text-[#8DBBE8]" />
                  </div>
                  <div className="mt-2 text-xs text-[#F2F5F8]/95 leading-tight font-medium">
                    <div>{feat.line1}</div>
                    <div className="text-[#B9C9D9]">{feat.line2}</div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Hero CTA Row */}
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <HeroActionControl action={primaryAction} variant="primary" />
            <HeroActionControl action={secondaryAction} variant="secondary" />
          </div>

          <div className="mt-3 text-[11px] text-[#B9C9D9]/85">{footerNote}</div>
        </div>

        {/* Tablet & Mobile Responsive Curved Video Area preserving the semi-circular left arc */}
        <div className="lg:hidden relative mx-4 sm:mx-8 mb-6 max-w-2xl aspect-video rounded-r-2xl overflow-hidden bg-[#101D35] shadow-lg">
          <div
            className="w-full h-full overflow-hidden"
            style={{
              clipPath: `url(#${mobileClipId})`,
              WebkitClipPath: `url(#${mobileClipId})`,
            }}
          >
            <DualLayerCurvedMedia
              videoUrl={videoUrl}
              fallbackImageUrl={fallbackImageUrl}
              caption={mediaCaption}
              videoFailed={videoFailed}
              onVideoError={() => setVideoFailed(true)}
            />
          </div>
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="absolute inset-0 w-full h-full pointer-events-none z-30"
            aria-hidden="true"
          >
            <path
              d="M 9 0 C -1 30, -1 70, 9 100"
              fill="none"
              stroke="#8DBBE8"
              strokeWidth="0.9"
              strokeOpacity="0.9"
            />
          </svg>
        </div>
      </div>
    </section>
  );
};
