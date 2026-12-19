import React from 'react';

const PARTICLES: { top: string; left: string; size: number; delay: string; duration: string; depth: number }[] = [
  { top: '9%', left: '14%', size: 3, delay: '0s', duration: '7.5s', depth: 0.85 },
  { top: '17%', left: '31%', size: 2, delay: '1.2s', duration: '8.4s', depth: 0.55 },
  { top: '13%', left: '71%', size: 3.5, delay: '0.6s', duration: '6.9s', depth: 0.9 },
  { top: '24%', left: '87%', size: 4, delay: '1.8s', duration: '8.1s', depth: 0.75 },
  { top: '34%', left: '8%', size: 2, delay: '2.2s', duration: '9.0s', depth: 0.5 },
  { top: '43%', left: '92%', size: 3, delay: '0.9s', duration: '7.2s', depth: 0.8 },
  { top: '58%', left: '17%', size: 3.5, delay: '1.4s', duration: '7.9s', depth: 0.7 },
  { top: '66%', left: '81%', size: 2.5, delay: '0.3s', duration: '8.8s', depth: 0.6 },
  { top: '76%', left: '25%', size: 3, delay: '1.9s', duration: '7.4s', depth: 0.8 },
  { top: '82%', left: '67%', size: 3, delay: '0.8s', duration: '6.8s', depth: 0.75 },
  { top: '89%', left: '43%', size: 2, delay: '2.5s', duration: '8.3s', depth: 0.5 },
  { top: '29%', left: '53%', size: 2.5, delay: '1.6s', duration: '7.7s', depth: 0.65 },
  { top: '49%', left: '40%', size: 2, delay: '2.9s', duration: '9.2s', depth: 0.45 },
  { top: '71%', left: '54%', size: 2.5, delay: '0.4s', duration: '8.0s', depth: 0.6 },
];

export const SahayakCosmicBackdrop: React.FC = () => (
  <div aria-hidden="true" className="fixed inset-0 pointer-events-none overflow-hidden z-0 nv-sahayak-bg">
    {/* Primary & secondary layered aurora depth */}
    <div
      className="absolute -top-1/4 -left-1/4 w-[150%] h-[95%] nv-sahayak-aurora"
      style={{
        background:
          'radial-gradient(ellipse 46% 36% at 32% 48%, rgba(141, 187, 232, 0.14), transparent 72%), radial-gradient(ellipse 42% 32% at 74% 42%, rgba(185, 201, 217, 0.11), transparent 70%)',
      }}
    />
    <div
      className="absolute -bottom-1/4 -right-1/4 w-[140%] h-[85%] nv-sahayak-aurora-rev"
      style={{
        background:
          'radial-gradient(ellipse 44% 34% at 62% 58%, rgba(141, 187, 232, 0.11), transparent 74%), radial-gradient(ellipse 35% 28% at 24% 68%, rgba(23, 43, 73, 0.55), transparent 72%)',
      }}
    />

    {/* Subtle atmospheric orbital halo behind the workspace */}
    <div
      className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[820px] h-[820px] rounded-full border border-[#8DBBE8]/[0.06] nv-sahayak-orbit-cw"
      style={{ animationDuration: '90s' }}
    />
    <div
      className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[620px] h-[620px] rounded-full border border-[#B9C9D9]/[0.05] nv-sahayak-orbit-ccw"
      style={{ animationDuration: '70s' }}
    />

    {/* Layered flowing luminous energy waves & light trails */}
    <svg
      viewBox="0 0 1440 720"
      preserveAspectRatio="none"
      className="absolute inset-0 w-full h-full opacity-55 nv-sahayak-wave-drift"
    >
      <defs>
        <linearGradient id="nvWaveGrad1" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="rgba(141,187,232,0)" />
          <stop offset="30%" stopColor="rgba(141,187,232,0.34)" />
          <stop offset="65%" stopColor="rgba(185,201,217,0.28)" />
          <stop offset="100%" stopColor="rgba(141,187,232,0)" />
        </linearGradient>
        <linearGradient id="nvWaveRibbon" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="rgba(141,187,232,0.02)" />
          <stop offset="50%" stopColor="rgba(141,187,232,0.09)" />
          <stop offset="100%" stopColor="rgba(23,43,73,0.02)" />
        </linearGradient>
      </defs>
      <path
        d="M -60 410 Q 320 250 720 350 T 1500 240 L 1500 470 Q 1080 540 720 420 T -60 520 Z"
        fill="url(#nvWaveRibbon)"
      />
      <path
        d="M -60 410 Q 320 250 720 350 T 1500 240"
        fill="none"
        stroke="url(#nvWaveGrad1)"
        strokeWidth="1.6"
      />
      <path
        d="M -60 462 Q 370 325 745 395 T 1500 302"
        fill="none"
        stroke="url(#nvWaveGrad1)"
        strokeWidth="1"
        opacity="0.7"
      />
    </svg>

    <svg
      viewBox="0 0 1440 720"
      preserveAspectRatio="none"
      className="absolute inset-0 w-full h-full opacity-40 nv-sahayak-wave-drift-rev"
    >
      <path
        d="M -60 215 Q 410 135 785 225 T 1500 175"
        fill="none"
        stroke="url(#nvWaveGrad1)"
        strokeWidth="1.15"
      />
      <path
        d="M -60 585 Q 460 510 860 570 T 1500 500"
        fill="none"
        stroke="url(#nvWaveGrad1)"
        strokeWidth="0.9"
        opacity="0.65"
      />
    </svg>

    {/* Soft floating micro light particles */}
    {PARTICLES.map((s, idx) => (
      <span
        key={idx}
        className="absolute rounded-full bg-[#B9C9D9] nv-sahayak-star"
        style={{
          top: s.top,
          left: s.left,
          width: `${s.size}px`,
          height: `${s.size}px`,
          opacity: s.depth,
          animationDelay: s.delay,
          animationDuration: s.duration,
          boxShadow: '0 0 10px rgba(141, 187, 232, 0.85)',
        }}
      />
    ))}
  </div>
);

export const SahayakOrbEmblem: React.FC<{ size?: 'sm' | 'hero' }> = ({ size = 'hero' }) => {
  if (size === 'sm') {
    return (
      <div className="relative w-9 h-9 flex items-center justify-center shrink-0">
        <div className="absolute inset-0 rounded-full border border-[#8DBBE8]/60 bg-[#172B49]/80 shadow-[0_0_14px_rgba(141,187,232,0.4)]" />
        <div className="absolute -inset-0.5 rounded-full border border-dashed border-[#8DBBE8]/45 nv-sahayak-orbit-cw" />
        <svg viewBox="0 0 40 40" className="w-5 h-5 relative z-10 text-[#F2F5F8]" fill="none">
          <path d="M20 7v20M13 13h14M10 31h20" stroke="#8DBBE8" strokeWidth="1.9" strokeLinecap="round" />
          <path d="M13 13l-3.5 7h7L13 13ZM27 13l-3.5 7h7L27 13Z" stroke="#F2F5F8" strokeWidth="1.5" strokeLinejoin="round" />
          <circle cx="20" cy="7" r="1.6" fill="#8DBBE8" />
        </svg>
      </div>
    );
  }

  return (
    <div className="relative w-44 h-44 sm:w-48 sm:h-48 mx-auto flex items-center justify-center select-none">
      {/* Radial ambient halo behind core */}
      <div
        className="absolute inset-2 rounded-full"
        style={{
          background: 'radial-gradient(circle, rgba(141, 187, 232, 0.36) 0%, rgba(141, 187, 232, 0.08) 55%, transparent 74%)',
        }}
      />

      {/* Luminous base horizon disk beneath the orb */}
      <div
        className="absolute -bottom-1 left-1/2 -translate-x-1/2 w-40 h-5 rounded-full blur-[2px]"
        style={{
          background: 'radial-gradient(ellipse at center, rgba(141, 187, 232, 0.65) 0%, rgba(141, 187, 232, 0.12) 60%, transparent 80%)',
        }}
      />
      <div className="absolute bottom-1 left-1/2 -translate-x-1/2 w-32 h-[2px] bg-gradient-to-r from-transparent via-[#8DBBE8] to-transparent opacity-90" />

      {/* Outer tilted orbital rings with glowing particles */}
      <svg viewBox="0 0 220 220" className="w-full h-full overflow-visible">
        <defs>
          <radialGradient id="orbShellGrad" cx="40%" cy="35%" r="65%">
            <stop offset="0%" stopColor="rgba(141, 187, 232, 0.42)" />
            <stop offset="55%" stopColor="rgba(23, 43, 73, 0.85)" />
            <stop offset="100%" stopColor="rgba(16, 29, 53, 0.96)" />
          </radialGradient>
          <linearGradient id="orbRingGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#F2F5F8" stopOpacity="0.88" />
            <stop offset="50%" stopColor="#8DBBE8" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#B9C9D9" stopOpacity="0.2" />
          </linearGradient>
        </defs>

        {/* Orbital Ring 1 (Clockwise) */}
        <g className="nv-sahayak-orbit-cw">
          <ellipse
            cx="110"
            cy="110"
            rx="94"
            ry="44"
            transform="rotate(-24 110 110)"
            fill="none"
            stroke="url(#orbRingGrad)"
            strokeWidth="1.4"
          />
          <circle cx="195" cy="72" r="3.8" fill="#F2F5F8" />
          <circle cx="25" cy="148" r="2.8" fill="#8DBBE8" />
        </g>

        {/* Orbital Ring 2 (Counter-Clockwise) */}
        <g className="nv-sahayak-orbit-ccw">
          <ellipse
            cx="110"
            cy="110"
            rx="92"
            ry="40"
            transform="rotate(28 110 110)"
            fill="none"
            stroke="rgba(141, 187, 232, 0.45)"
            strokeWidth="1.2"
          />
          <circle cx="188" cy="152" r="3.2" fill="#8DBBE8" />
          <circle cx="32" cy="68" r="2.5" fill="#B9C9D9" />
        </g>

        {/* Central Breathing AI + Legal Metrology Sphere */}
        <g className="nv-sahayak-core-breathe">
          <circle
            cx="110"
            cy="110"
            r="60"
            fill="url(#orbShellGrad)"
            stroke="#8DBBE8"
            strokeWidth="1.8"
          />
          <circle
            cx="110"
            cy="110"
            r="53"
            fill="none"
            stroke="rgba(242, 245, 248, 0.25)"
            strokeWidth="1"
            strokeDasharray="4 4"
          />

          {/* Scales of Justice */}
          <path d="M110 73v45" stroke="#F2F5F8" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx="110" cy="72" r="3.2" fill="#8DBBE8" />
          <path d="M84 85h52" stroke="#F2F5F8" strokeWidth="2.2" strokeLinecap="round" />
          {/* Left Pan */}
          <path d="M86 86l-10 18h20l-10-18Z" fill="rgba(141,187,232,0.16)" stroke="#F2F5F8" strokeWidth="1.7" strokeLinejoin="round" />
          {/* Right Pan */}
          <path d="M134 86l-10 18h20l-10-18Z" fill="rgba(141,187,232,0.16)" stroke="#F2F5F8" strokeWidth="1.7" strokeLinejoin="round" />

          {/* AI Processor Core Base */}
          <rect x="96" y="121" width="28" height="22" rx="4" fill="#101D35" stroke="#8DBBE8" strokeWidth="1.7" />
          {/* Microchip Pins */}
          <path
            d="M102 117v4M110 117v4M118 117v4M102 143v4M110 143v4M118 143v4M92 128h4M92 136h4M124 128h4M124 136h4"
            stroke="#8DBBE8"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <text
            x="110"
            y="136"
            textAnchor="middle"
            fill="#F2F5F8"
            fontSize="11"
            fontWeight="800"
            fontFamily="system-ui, sans-serif"
            letterSpacing="0.8"
          >
            AI
          </text>
        </g>
      </svg>
    </div>
  );
};
