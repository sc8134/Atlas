import { useEffect, useState, useCallback } from 'react'
import { getModelDownloadStatus, type ModelDownloadStatus } from '../api/client'

const POLL_INTERVAL_MS = 2000
const STORAGE_KEY = 'ai-splash-dismissed'

function formatEta(seconds: number): string {
  if (seconds <= 0) return ''
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  if (m > 0) {
    return `${m}m ${s}s`
  }
  return `${s}s`
}

export default function AiModelSplash() {
  const [visible, setVisible] = useState(false)
  const [status, setStatus] = useState<ModelDownloadStatus | null>(null)

  const checkAndSetVisibility = useCallback((data: ModelDownloadStatus) => {
    setStatus(data)
    if (data.state === 'ready') {
      // Auto-dismiss without touching localStorage
      setVisible(false)
    } else if (
      (data.state === 'not_started' || data.state === 'downloading') &&
      !localStorage.getItem(STORAGE_KEY)
    ) {
      setVisible(true)
    }
  }, [])

  useEffect(() => {
    // Initial check
    getModelDownloadStatus()
      .then(checkAndSetVisibility)
      .catch(() => {})
  }, [checkAndSetVisibility])

  useEffect(() => {
    if (!visible) return
    const id = window.setInterval(() => {
      getModelDownloadStatus()
        .then(checkAndSetVisibility)
        .catch(() => {})
    }, POLL_INTERVAL_MS)
    return () => window.clearInterval(id)
  }, [visible, checkAndSetVisibility])

  function handleDismiss() {
    localStorage.setItem(STORAGE_KEY, 'true')
    setVisible(false)
  }

  if (!visible || status === null) return null

  const pct = status.progress_pct ?? 0
  const dlMb = status.downloaded_mb ?? 0
  const totalMb = status.total_mb ?? 0
  const speedMbps = status.speed_mbps ?? 0
  const etaSec = status.eta_seconds ?? 0
  const isDownloading = status.state === 'downloading'

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: 'rgba(15, 15, 26, 0.92)',
        backdropFilter: 'blur(8px)',
      }}
    >
      <div
        style={{
          backgroundColor: '#13131f',
          border: '1px solid #1e1b4b',
          borderRadius: 16,
          padding: '40px 48px',
          maxWidth: 480,
          width: '90%',
          display: 'flex',
          flexDirection: 'column',
          gap: 20,
        }}
      >
        {/* Icon */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div
            style={{
              width: 40,
              height: 40,
              borderRadius: 10,
              background: 'linear-gradient(135deg, #7c3aed, #8b5cf6)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
              <path
                d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 14H9V8h2v8zm4 0h-2V8h2v8z"
                fill="#fff"
              />
            </svg>
          </div>
          <div>
            <h2
              style={{
                margin: 0,
                color: '#c4b5fd',
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: 700,
                fontSize: 18,
                letterSpacing: '0.02em',
              }}
            >
              Setting up Atlas AI
            </h2>
          </div>
        </div>

        {/* Subtitle */}
        <p
          style={{
            margin: 0,
            color: '#6d6d8a',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 13,
            lineHeight: 1.5,
          }}
        >
          Downloading AI model in the background (2.3 GB). Atlas is fully usable
          while this happens.
        </p>

        {/* Progress bar */}
        <div>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              marginBottom: 8,
            }}
          >
            <span
              style={{
                color: '#c4b5fd',
                fontFamily: '"JetBrains Mono", monospace',
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              {isDownloading && totalMb > 0
                ? `${dlMb.toFixed(0)} MB / ${totalMb.toFixed(0)} MB`
                : isDownloading
                ? 'Starting…'
                : 'Waiting to start…'}
            </span>
            <span
              style={{
                color: '#8b5cf6',
                fontFamily: '"JetBrains Mono", monospace',
                fontSize: 12,
                fontWeight: 700,
              }}
            >
              {pct.toFixed(0)}%
            </span>
          </div>
          <div
            style={{
              height: 8,
              borderRadius: 4,
              backgroundColor: '#1e1b4b',
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                height: '100%',
                borderRadius: 4,
                width: `${pct}%`,
                background: 'linear-gradient(90deg, #7c3aed, #8b5cf6)',
                transition: 'width 0.5s ease',
              }}
            />
          </div>
        </div>

        {/* Speed + ETA */}
        {isDownloading && (speedMbps > 0 || etaSec > 0) && (
          <div
            style={{
              display: 'flex',
              gap: 24,
            }}
          >
            {speedMbps > 0 && (
              <div>
                <span
                  style={{
                    color: '#4a4a6a',
                    fontSize: 10,
                    fontFamily: 'Inter, system-ui, sans-serif',
                    textTransform: 'uppercase',
                    letterSpacing: '1.5px',
                    fontWeight: 600,
                  }}
                >
                  Speed
                </span>
                <p
                  style={{
                    margin: '2px 0 0',
                    color: '#c4b5fd',
                    fontFamily: '"JetBrains Mono", monospace',
                    fontSize: 13,
                    fontWeight: 600,
                  }}
                >
                  {speedMbps.toFixed(1)} MB/s
                </p>
              </div>
            )}
            {etaSec > 0 && (
              <div>
                <span
                  style={{
                    color: '#4a4a6a',
                    fontSize: 10,
                    fontFamily: 'Inter, system-ui, sans-serif',
                    textTransform: 'uppercase',
                    letterSpacing: '1.5px',
                    fontWeight: 600,
                  }}
                >
                  ETA
                </span>
                <p
                  style={{
                    margin: '2px 0 0',
                    color: '#c4b5fd',
                    fontFamily: '"JetBrains Mono", monospace',
                    fontSize: 13,
                    fontWeight: 600,
                  }}
                >
                  {formatEta(etaSec)}
                </p>
              </div>
            )}
          </div>
        )}

        {/* Continue button */}
        <button
          type="button"
          onClick={handleDismiss}
          style={{
            marginTop: 4,
            padding: '12px 24px',
            borderRadius: 8,
            border: 'none',
            background: 'linear-gradient(135deg, #7c3aed, #8b5cf6)',
            color: '#ffffff',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 600,
            fontSize: 14,
            cursor: 'pointer',
            letterSpacing: '0.02em',
            transition: 'opacity 0.15s',
          }}
          onMouseEnter={(e) => {
            ;(e.currentTarget as HTMLButtonElement).style.opacity = '0.85'
          }}
          onMouseLeave={(e) => {
            ;(e.currentTarget as HTMLButtonElement).style.opacity = '1'
          }}
        >
          Continue to Atlas
        </button>
      </div>
    </div>
  )
}
