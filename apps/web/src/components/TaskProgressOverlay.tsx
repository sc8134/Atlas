/**
 * TaskProgressOverlay – animated progress card shown while a backend task runs.
 *
 * Usage:
 *   <TaskProgressOverlay
 *     visible={loading}
 *     status="Scanning downloads folder…"
 *     percent={null}          // null = indeterminate spinner only
 *   />
 *
 *   <TaskProgressOverlay
 *     visible={downloading}
 *     status="Fetching file list…"
 *     percent={42}            // 0-100 = deterministic bar
 *     detail="Downloaded 420 KB of 1 MB"
 *   />
 */

interface TaskProgressOverlayProps {
  /** Whether the overlay is visible. When false the component renders nothing. */
  visible: boolean
  /** Primary status line shown below the spinner. */
  status?: string
  /** Optional secondary detail line. */
  detail?: string
  /**
   * Progress value 0–100 for a determinate bar.
   * Omit or pass null for the indeterminate (pulsing) bar.
   */
  percent?: number | null
  /** If true the overlay covers the entire viewport (default: false = inline). */
  fullscreen?: boolean
}

/** Spinning ring icon, amber to match Atlas design tokens. */
function SpinnerRing() {
  return (
    <svg
      width="40"
      height="40"
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
      style={{ animation: 'atlasSpinnerRotate 0.9s linear infinite' }}
    >
      {/* Track */}
      <circle cx="20" cy="20" r="15" stroke="#f1f5f9" strokeWidth="3" />
      {/* Arc */}
      <circle
        cx="20"
        cy="20"
        r="15"
        stroke="#f59e0b"
        strokeWidth="3"
        strokeLinecap="round"
        strokeDasharray="60 36"
        strokeDashoffset="0"
      />
    </svg>
  )
}

export default function TaskProgressOverlay({
  visible,
  status = 'Working…',
  detail,
  percent = null,
  fullscreen = false,
}: TaskProgressOverlayProps) {
  if (!visible) return null

  const indeterminate = percent === null

  const wrapper: React.CSSProperties = fullscreen
    ? {
        position: 'fixed',
        inset: 0,
        zIndex: 60,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: 'rgba(240, 242, 245, 0.75)',
        backdropFilter: 'blur(4px)',
        WebkitBackdropFilter: 'blur(4px)',
      }
    : {
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '40px 24px',
      }

  return (
    <div style={wrapper} role="status" aria-live="polite" aria-label={status}>
      <div
        className="animate-fade-slide-up"
        style={{
          backgroundColor: '#ffffff',
          border: '1px solid #e2e8f0',
          borderRadius: 16,
          boxShadow: '0 8px 32px rgba(0, 0, 0, 0.10)',
          padding: '32px 40px',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 16,
          minWidth: 280,
          maxWidth: 400,
        }}
      >
        {/* Amber spinner */}
        <SpinnerRing />

        {/* Status text */}
        <p
          style={{
            color: '#0f172a',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 600,
            fontSize: 14,
            margin: 0,
            textAlign: 'center',
          }}
        >
          {status}
        </p>

        {/* Progress bar */}
        <div
          style={{
            width: '100%',
            height: 4,
            borderRadius: 2,
            backgroundColor: '#f1f5f9',
            overflow: 'hidden',
            position: 'relative',
          }}
        >
          {indeterminate ? (
            <div
              style={{
                position: 'absolute',
                height: '100%',
                width: '40%',
                borderRadius: 2,
                background: 'linear-gradient(90deg, #f59e0b 0%, #fbbf24 100%)',
                animation: 'atlasProgressSweep 1.4s ease-in-out infinite',
              }}
            />
          ) : (
            <div
              style={{
                height: '100%',
                borderRadius: 2,
                background: 'linear-gradient(90deg, #f59e0b 0%, #fbbf24 100%)',
                width: `${Math.min(100, Math.max(0, percent ?? 0))}%`,
                transition: 'width 0.4s ease-out',
              }}
            />
          )}
        </div>

        {/* Detail line */}
        {detail && (
          <p
            style={{
              color: '#94a3b8',
              fontFamily: '"JetBrains Mono", monospace',
              fontSize: 11,
              margin: 0,
              textAlign: 'center',
            }}
          >
            {detail}
          </p>
        )}

        {/* Percent label for determinate bar */}
        {!indeterminate && percent !== null && (
          <p
            style={{
              color: '#b45309',
              fontFamily: '"JetBrains Mono", monospace',
              fontSize: 13,
              fontWeight: 700,
              margin: 0,
            }}
          >
            {Math.round(percent)}%
          </p>
        )}
      </div>

      {/* Keyframes injected once into the page via a <style> tag */}
      <style>{`
        @keyframes atlasSpinnerRotate {
          from { transform: rotate(0deg); }
          to   { transform: rotate(360deg); }
        }
        @keyframes atlasProgressSweep {
          0%   { left: -40%; }
          60%  { left: 100%; }
          100% { left: 100%; }
        }
      `}</style>
    </div>
  )
}
