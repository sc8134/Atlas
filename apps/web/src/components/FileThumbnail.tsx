/**
 * FileThumbnail – renders a visual thumbnail for any file type.
 *
 * For media library items:
 *   - image/video: attempts to load a real thumbnail from the API; falls back to an icon.
 *   - audio: music-note icon (no real preview available from the browser).
 *
 * For downloads (by file extension):
 *   - Maps common extensions to recognisable coloured icons.
 *   - Falls back to a generic document icon for unrecognised types.
 */

import { useState } from 'react'
import type { MediaItem } from '../api/client'
import { mediaThumbnailUrl } from '../api/client'

// ---- Colour palette for extension-based icons --------------------------

const ICON_AMBER = '#f59e0b'
const ICON_AMBER_BG = '#fef3c7'
const ICON_AMBER_BORDER = '#fde68a'
const ICON_AMBER_TEXT = '#b45309'

const ICON_RED = '#ef4444'
const ICON_RED_BG = '#fee2e2'
const ICON_RED_BORDER = '#fecaca'
const ICON_RED_TEXT = '#991b1b'

const ICON_BLUE = '#3b82f6'
const ICON_BLUE_BG = '#eff6ff'
const ICON_BLUE_BORDER = '#bfdbfe'
const ICON_BLUE_TEXT = '#1d4ed8'

const ICON_GREEN = '#10b981'
const ICON_GREEN_BG = '#d1fae5'
const ICON_GREEN_BORDER = '#6ee7b7'
const ICON_GREEN_TEXT = '#065f46'

const ICON_PURPLE = '#8b5cf6'
const ICON_PURPLE_BG = '#ede9fe'
const ICON_PURPLE_BORDER = '#c4b5fd'
const ICON_PURPLE_TEXT = '#5b21b6'

const ICON_SLATE = '#64748b'
const ICON_SLATE_BG = '#f1f5f9'
const ICON_SLATE_BORDER = '#e2e8f0'
const ICON_SLATE_TEXT = '#475569'

// ---- SVG icon primitives -----------------------------------------------

function VideoIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="1" y="4" width="15" height="14" rx="2" stroke={color} strokeWidth="1.5" />
      <path d="M16 9l5-3v10l-5-3V9z" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  )
}

function AudioIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M9 19H6a2 2 0 01-2-2v-1a2 2 0 012-2h3V6l8-2v10"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="17" cy="16" r="2" stroke={color} strokeWidth="1.5" />
      <circle cx="7" cy="17" r="2" stroke={color} strokeWidth="1.5" />
    </svg>
  )
}

function ImageIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3" y="3" width="18" height="18" rx="2" stroke={color} strokeWidth="1.5" />
      <circle cx="8.5" cy="8.5" r="1.5" stroke={color} strokeWidth="1.5" />
      <path d="M21 15l-5-5L5 21" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function DocumentIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"
        stroke={color}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M14 2v6h6M16 13H8M16 17H8M10 9H8"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

function ArchiveIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="2" y="4" width="20" height="4" rx="1" stroke={color} strokeWidth="1.5" />
      <path d="M4 8v11a1 1 0 001 1h14a1 1 0 001-1V8" stroke={color} strokeWidth="1.5" />
      <path d="M10 12h4" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      <path d="M12 10v4" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function PdfIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"
        stroke={color}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M14 2v6h6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      <text
        x="7"
        y="18"
        fontFamily="'JetBrains Mono', monospace"
        fontWeight="800"
        fontSize="5"
        fill={color}
      >
        PDF
      </text>
    </svg>
  )
}

function CodeIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"
        stroke={color}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M14 2v6h6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      <path d="M9 14l-2 2 2 2M15 14l2 2-2 2" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function ExeIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3" y="3" width="18" height="18" rx="3" stroke={color} strokeWidth="1.5" />
      <path d="M8 12h8M12 8v8" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function JsonIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"
        stroke={color}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M14 2v6h6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      <path d="M9 13c-.5 0-1 .3-1 1v.5c0 .3-.3.5-.5.5" stroke={color} strokeWidth="1.3" strokeLinecap="round" />
      <path d="M15 13c.5 0 1 .3 1 1v.5c0 .3.3.5.5.5" stroke={color} strokeWidth="1.3" strokeLinecap="round" />
      <circle cx="12" cy="15" r="0.5" fill={color} />
    </svg>
  )
}

function GenericFileIcon({ color = '#94a3b8', size = 40 }: { color?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"
        stroke={color}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M14 2v6h6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

// ---- Extension → icon config -------------------------------------------

interface IconConfig {
  Icon: (props: { color?: string; size?: number }) => React.JSX.Element
  color: string
  bg: string
  border: string
  textColor: string
  label: string
}

const CODE_EXTENSIONS = new Set([
  'ts', 'tsx', 'js', 'jsx', 'mjs', 'cjs',
  'py', 'rb', 'go', 'rs', 'cpp', 'c', 'h', 'cs', 'java', 'kt', 'swift',
  'php', 'sh', 'bash', 'zsh', 'ps1', 'lua', 'r', 'scala', 'dart',
  'html', 'css', 'scss', 'sass', 'less', 'vue', 'svelte',
  'yaml', 'yml', 'toml', 'ini', 'env', 'cfg', 'conf',
  'xml', 'graphql', 'sql',
])

const ARCHIVE_EXTENSIONS = new Set(['zip', 'tar', 'gz', 'bz2', '7z', 'rar', 'xz', 'zst', 'tgz', 'tbz2'])

export function iconConfigForExtension(ext: string): IconConfig {
  const e = ext.toLowerCase().replace(/^\./, '')

  // Video — NOTE: 'ts' is intentionally excluded here; TypeScript files (.ts) must
  // fall through to the CODE_EXTENSIONS check below.
  if (['mp4', 'mkv', 'webm', 'avi', 'mov', 'flv', 'm4v', 'wmv', 'mpg', 'mpeg'].includes(e)) {
    return {
      Icon: VideoIcon,
      color: ICON_AMBER,
      bg: ICON_AMBER_BG,
      border: ICON_AMBER_BORDER,
      textColor: ICON_AMBER_TEXT,
      label: 'Video',
    }
  }
  // Audio
  if (['mp3', 'aac', 'flac', 'wav', 'ogg', 'm4a', 'wma', 'opus', 'alac'].includes(e)) {
    return {
      Icon: AudioIcon,
      color: ICON_PURPLE,
      bg: ICON_PURPLE_BG,
      border: ICON_PURPLE_BORDER,
      textColor: ICON_PURPLE_TEXT,
      label: 'Audio',
    }
  }
  // Image
  if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'tiff', 'svg', 'avif', 'ico'].includes(e)) {
    return {
      Icon: ImageIcon,
      color: ICON_GREEN,
      bg: ICON_GREEN_BG,
      border: ICON_GREEN_BORDER,
      textColor: ICON_GREEN_TEXT,
      label: 'Image',
    }
  }
  // PDF
  if (e === 'pdf') {
    return {
      Icon: PdfIcon,
      color: ICON_RED,
      bg: ICON_RED_BG,
      border: ICON_RED_BORDER,
      textColor: ICON_RED_TEXT,
      label: 'PDF',
    }
  }
  // JSON
  if (e === 'json' || e === 'jsonl' || e === 'ndjson') {
    return {
      Icon: JsonIcon,
      color: ICON_AMBER,
      bg: ICON_AMBER_BG,
      border: ICON_AMBER_BORDER,
      textColor: ICON_AMBER_TEXT,
      label: 'JSON',
    }
  }
  // Executable / installer
  if (['exe', 'msi', 'dmg', 'pkg', 'deb', 'rpm', 'appimage'].includes(e)) {
    return {
      Icon: ExeIcon,
      color: ICON_BLUE,
      bg: ICON_BLUE_BG,
      border: ICON_BLUE_BORDER,
      textColor: ICON_BLUE_TEXT,
      label: 'App',
    }
  }
  // Archives
  if (ARCHIVE_EXTENSIONS.has(e)) {
    return {
      Icon: ArchiveIcon,
      color: ICON_AMBER,
      bg: ICON_AMBER_BG,
      border: ICON_AMBER_BORDER,
      textColor: ICON_AMBER_TEXT,
      label: 'Archive',
    }
  }
  // Code files
  if (CODE_EXTENSIONS.has(e)) {
    return {
      Icon: CodeIcon,
      color: ICON_BLUE,
      bg: ICON_BLUE_BG,
      border: ICON_BLUE_BORDER,
      textColor: ICON_BLUE_TEXT,
      label: 'Code',
    }
  }
  // Document
  if (['doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'md', 'csv', 'rtf'].includes(e)) {
    return {
      Icon: DocumentIcon,
      color: ICON_BLUE,
      bg: ICON_BLUE_BG,
      border: ICON_BLUE_BORDER,
      textColor: ICON_BLUE_TEXT,
      label: 'Doc',
    }
  }
  // Generic fallback
  return {
    Icon: GenericFileIcon,
    color: ICON_SLATE,
    bg: ICON_SLATE_BG,
    border: ICON_SLATE_BORDER,
    textColor: ICON_SLATE_TEXT,
    label: e.toUpperCase() || 'FILE',
  }
}

// ---- Media-type → icon config (for MediaLibraryPage) -------------------

export function iconConfigForMediaType(
  mediaType: MediaItem['media_type'],
): IconConfig {
  switch (mediaType) {
    case 'video':
      return {
        Icon: VideoIcon,
        color: ICON_AMBER,
        bg: ICON_AMBER_BG,
        border: ICON_AMBER_BORDER,
        textColor: ICON_AMBER_TEXT,
        label: 'Video',
      }
    case 'audio':
      return {
        Icon: AudioIcon,
        color: ICON_PURPLE,
        bg: ICON_PURPLE_BG,
        border: ICON_PURPLE_BORDER,
        textColor: ICON_PURPLE_TEXT,
        label: 'Audio',
      }
    case 'image':
      return {
        Icon: ImageIcon,
        color: ICON_GREEN,
        bg: ICON_GREEN_BG,
        border: ICON_GREEN_BORDER,
        textColor: ICON_GREEN_TEXT,
        label: 'Image',
      }
    case 'document':
      return {
        Icon: DocumentIcon,
        color: ICON_BLUE,
        bg: ICON_BLUE_BG,
        border: ICON_BLUE_BORDER,
        textColor: ICON_BLUE_TEXT,
        label: 'Doc',
      }
    case 'archive':
      return {
        Icon: ArchiveIcon,
        color: ICON_AMBER,
        bg: ICON_AMBER_BG,
        border: ICON_AMBER_BORDER,
        textColor: ICON_AMBER_TEXT,
        label: 'Archive',
      }
    default:
      return {
        Icon: GenericFileIcon,
        color: ICON_SLATE,
        bg: ICON_SLATE_BG,
        border: ICON_SLATE_BORDER,
        textColor: ICON_SLATE_TEXT,
        label: 'File',
      }
  }
}

// ---- Composed components -----------------------------------------------

/**
 * MediaItemThumbnail – for MediaLibraryPage grid cards.
 * Tries to load a real API thumbnail for image/video items; falls back to
 * a coloured icon for all types.
 */
interface MediaItemThumbnailProps {
  item: MediaItem
  /** width × height of the container (absolute-positioned inside a paddingTop wrapper) */
  iconSize?: number
}

export function MediaItemThumbnail({ item, iconSize = 36 }: MediaItemThumbnailProps) {
  const [imgError, setImgError] = useState(false)
  const cfg = iconConfigForMediaType(item.media_type)
  const { Icon } = cfg

  const canHaveRealThumb = item.media_type === 'image' || item.media_type === 'video'

  if (canHaveRealThumb && !imgError) {
    return (
      <>
        <img
          src={mediaThumbnailUrl(item.id)}
          alt={item.filename}
          onError={() => setImgError(true)}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'cover',
          }}
        />
      </>
    )
  }

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 4,
        backgroundColor: cfg.bg,
      }}
    >
      <Icon color={cfg.color} size={iconSize} />
    </div>
  )
}

/**
 * DownloadFileThumbnail – for DownloadRow list items.
 * Derives the icon from the file extension in the filename.
 */
interface DownloadFileThumbnailProps {
  filename: string
  size?: number
}

export function DownloadFileThumbnail({ filename, size = 28 }: DownloadFileThumbnailProps) {
  const dot = filename.lastIndexOf('.')
  const ext = dot !== -1 && dot < filename.length - 1 ? filename.slice(dot + 1) : ''
  const cfg = iconConfigForExtension(ext)
  const { Icon } = cfg

  return (
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 2,
        backgroundColor: cfg.bg,
        borderRadius: 6,
      }}
    >
      <Icon color={cfg.color} size={size} />
    </div>
  )
}
