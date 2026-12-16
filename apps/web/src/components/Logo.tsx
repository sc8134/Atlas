interface LogoProps {
  size?: number
}

export default function Logo({ size = 40 }: LogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      aria-label="Atlas logo"
    >
      {/* Outer amber ring */}
      <circle cx="32" cy="32" r="31" fill="none" stroke="#f59e0b" strokeWidth="1.5" opacity="0.6" />
      {/* Dark navy background circle */}
      <circle cx="32" cy="32" r="28" fill="#070d1a" />
      {/* Globe longitude lines (cyan) */}
      <ellipse cx="32" cy="32" rx="1" ry="18" fill="none" stroke="#06b6d4" strokeWidth="1" opacity="0.7" />
      <ellipse cx="32" cy="32" rx="8" ry="18" fill="none" stroke="#06b6d4" strokeWidth="1" opacity="0.5" transform="rotate(-30 32 32)" />
      <ellipse cx="32" cy="32" rx="8" ry="18" fill="none" stroke="#06b6d4" strokeWidth="1" opacity="0.5" transform="rotate(30 32 32)" />
      {/* Globe latitude lines (cyan) */}
      <ellipse cx="32" cy="32" rx="18" ry="1" fill="none" stroke="#06b6d4" strokeWidth="1" opacity="0.7" />
      <ellipse cx="32" cy="23" rx="13" ry="1" fill="none" stroke="#06b6d4" strokeWidth="1" opacity="0.5" />
      <ellipse cx="32" cy="41" rx="13" ry="1" fill="none" stroke="#06b6d4" strokeWidth="1" opacity="0.5" />
      {/* Outer globe circle outline */}
      <circle cx="32" cy="32" r="18" fill="none" stroke="#06b6d4" strokeWidth="1.2" opacity="0.8" />
      {/* Amber orbit ellipse with glow */}
      <defs>
        <filter id="orbit-glow" x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="1.5" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <ellipse
        cx="32" cy="32"
        rx="26" ry="9"
        fill="none"
        stroke="#f59e0b"
        strokeWidth="1.8"
        opacity="0.9"
        transform="rotate(-20 32 32)"
        filter="url(#orbit-glow)"
      />
      {/* White A letterform */}
      <text
        x="32" y="38"
        textAnchor="middle"
        fontFamily="'Space Grotesk', sans-serif"
        fontWeight="700"
        fontSize="18"
        fill="#f1f5f9"
      >
        A
      </text>
      {/* Amber satellite dot on orbit */}
      <circle cx="54" cy="26" r="2.5" fill="#f59e0b" opacity="0.9" />
    </svg>
  )
}
