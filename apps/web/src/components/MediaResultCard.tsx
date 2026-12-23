/**
 * MediaResultCard – displays a single media search result with thumbnail,
 * duration/platform badges, and hover-activated action buttons.
 */

import { useState } from 'react'
import type { MediaSearchResult } from '../api/client'

interface MediaResultCardProps {
  result: MediaSearchResult
  onInspect: (url: string) => void
  onQuickDownload: (url: string) => void
}

function formatDuration(seconds: number | null): string {
  if (seconds === null || seconds <= 0) return ''
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${m}:${String(s).padStart(2, '0')}`
}

function formatViews(n: number | null): string {
  if (!n) return ''
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M views`
  if (n >= 1_000) return `${(n / 1_000).toFixed(0)}K views`
  return `${n} views`
}

function platformBadgeColor(platform: string): string {
  switch (platform.toLowerCase()) {
    case 'youtube':
      return 'rgba(220,38,38,0.9)'
    case 'soundcloud':
      return 'rgba(249,115,22,0.9)'
    default:
      return 'rgba(100,116,139,0.8)'
  }
}

function platformLabel(platform: string): string {
  switch (platform.toLowerCase()) {
    case 'youtube':
      return 'YT'
    case 'soundcloud':
      return 'SC'
    default:
      return platform.toUpperCase().slice(0, 3)
  }
}

export default function MediaResultCard({
  result,
  onInspect,
  onQuickDownload,
}: MediaResultCardProps) {
  const [hovering, setHovering] = useState(false)
  const [imgErr, setImgErr] = useState(false)

  const duration = formatDuration(result.duration_seconds)
  const views = formatViews(result.view_count)

  return (
    <div
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
      style={{
        backgroundColor: '#ffffff',
        border: `1px solid ${hovering ? '#f59e0b' : '#e2e8f0'}`,
        borderRadius: 12,
        overflow: 'hidden',
        boxShadow: hovering
          ? '0 4px 16px rgba(245,158,11,0.15)'
          : '0 1px 6px rgba(0,0,0,0.06)',
        transition: 'border-color 0.15s, box-shadow 0.15s',
        position: 'relative',
      }}
    >
      {/* Thumbnail area */}
      <div
        style={{
          position: 'relative',
          width: '100%',
          paddingTop: '56.25%',
          backgroundColor: '#f1f5f9',
        }}
      >
        {result.thumbnail_url && !imgErr ? (
          <img
            src={result.thumbnail_url}
            alt={result.title}
            loading="lazy"
            onError={() => setImgErr(true)}
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              objectFit: 'cover',
            }}
          />
        ) : (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: '#f1f5f9',
            }}
          >
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="10" stroke="#cbd5e1" strokeWidth="1.5" />
              <path
                d="M10 8l6 4-6 4V8z"
                fill="#cbd5e1"
              />
            </svg>
          </div>
        )}

        {/* Platform badge – top-right */}
        <span
          style={{
            position: 'absolute',
            top: 6,
            right: 6,
            backgroundColor: platformBadgeColor(result.platform),
            color: '#ffffff',
            fontSize: 9,
            fontWeight: 700,
            fontFamily: 'Inter, sans-serif',
            padding: '2px 6px',
            borderRadius: 4,
            letterSpacing: '0.5px',
          }}
        >
          {platformLabel(result.platform)}
        </span>

        {/* Duration badge – bottom-left */}
        {duration && (
          <span
            style={{
              position: 'absolute',
              bottom: 6,
              left: 6,
              backgroundColor: 'rgba(0,0,0,0.75)',
              color: '#ffffff',
              fontSize: 10,
              fontFamily: '"JetBrains Mono", monospace',
              fontWeight: 600,
              padding: '2px 6px',
              borderRadius: 4,
            }}
          >
            {duration}
          </span>
        )}

        {/* Hover action buttons */}
        {hovering && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 8,
              backgroundColor: 'rgba(0,0,0,0.3)',
            }}
          >
            {/* Inspect button */}
            <button
              type="button"
              onClick={() => onInspect(result.url)}
              title="Inspect formats"
              style={{
                width: 40,
                height: 40,
                borderRadius: '50%',
                backgroundColor: '#f59e0b',
                border: 'none',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              {/* Eye icon */}
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                <circle cx="12" cy="12" r="3" />
              </svg>
            </button>

            {/* Quick Download button */}
            <button
              type="button"
              onClick={() => onQuickDownload(result.url)}
              title="Quick download"
              style={{
                width: 40,
                height: 40,
                borderRadius: '50%',
                backgroundColor: '#10b981',
                border: 'none',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              {/* Download arrow icon */}
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 5v14M5 12l7 7 7-7" />
              </svg>
            </button>
          </div>
        )}
      </div>

      {/* Card body */}
      <div style={{ padding: '10px 12px' }}>
        <p
          style={{
            color: '#0f172a',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 600,
            fontSize: 12,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            display: '-webkit-box',
            WebkitLineClamp: 2,
            WebkitBoxOrient: 'vertical',
            marginBottom: 4,
            lineHeight: 1.4,
          }}
          title={result.title}
        >
          {result.title}
        </p>

        {result.channel && (
          <p
            style={{
              color: '#64748b',
              fontSize: 12,
              fontFamily: 'Inter, sans-serif',
              marginBottom: 4,
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {result.channel}
          </p>
        )}

        {views && (
          <p
            style={{
              color: '#94a3b8',
              fontSize: 11,
              fontFamily: '"JetBrains Mono", monospace',
            }}
          >
            {views}
          </p>
        )}
      </div>
    </div>
  )
}
