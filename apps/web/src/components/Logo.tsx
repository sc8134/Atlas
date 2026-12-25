interface LogoProps {
  size?: number
}

/**
 * Atlas globe logo with purple/violet gradient tones.
 * The same SVG structure as logo.svg is preserved; only stroke/fill colors
 * have been shifted from cyan/amber to purple/violet.
 */
export default function Logo({ size = 40 }: LogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      aria-label="Atlas logo"
    >
      <defs>
        <filter id="orbit-glow-purple" x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="1.5" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <linearGradient id="logo-purple-grad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#8b5cf6" />
          <stop offset="100%" stopColor="#7c3aed" />
        </linearGradient>
      </defs>

      {/* Outer purple ring */}
      <circle cx="32" cy="32" r="31" fill="none" stroke="#7c3aed" strokeWidth="1.5" opacity="0.7" />
      {/* Dark navy background circle */}
      <circle cx="32" cy="32" r="28" fill="#0f0f1a" />

      {/* Globe longitude lines (purple/violet) */}
      <ellipse cx="32" cy="32" rx="1" ry="18" fill="none" stroke="#8b5cf6" strokeWidth="1" opacity="0.8" />
      <ellipse cx="32" cy="32" rx="8" ry="18" fill="none" stroke="#8b5cf6" strokeWidth="1" opacity="0.55" transform="rotate(-30 32 32)" />
      <ellipse cx="32" cy="32" rx="8" ry="18" fill="none" stroke="#8b5cf6" strokeWidth="1" opacity="0.55" transform="rotate(30 32 32)" />

      {/* Globe latitude lines (purple/violet) */}
      <ellipse cx="32" cy="32" rx="18" ry="1" fill="none" stroke="#8b5cf6" strokeWidth="1" opacity="0.8" />
      <ellipse cx="32" cy="23" rx="13" ry="1" fill="none" stroke="#8b5cf6" strokeWidth="1" opacity="0.55" />
      <ellipse cx="32" cy="41" rx="13" ry="1" fill="none" stroke="#8b5cf6" strokeWidth="1" opacity="0.55" />

      {/* Outer globe circle outline */}
      <circle cx="32" cy="32" r="18" fill="none" stroke="url(#logo-purple-grad)" strokeWidth="1.4" opacity="0.9" />

      {/* Purple orbit ellipse with glow */}
      <ellipse
        cx="32" cy="32"
        rx="26" ry="9"
        fill="none"
        stroke="#7c3aed"
        strokeWidth="1.8"
        opacity="0.95"
        transform="rotate(-20 32 32)"
        filter="url(#orbit-glow-purple)"
      />

      {/* White A letterform */}
      <text
        x="32" y="38"
        textAnchor="middle"
        fontFamily="Inter, system-ui, sans-serif"
        fontWeight="700"
        fontSize="18"
        fill="#f1f5f9"
      >
        A
      </text>

      {/* Violet satellite dot on orbit */}
      <circle cx="54" cy="26" r="2.5" fill="#8b5cf6" opacity="0.95" />
    </svg>
  )
}
