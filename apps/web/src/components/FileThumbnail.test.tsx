import { describe, it, expect } from 'vitest'
import { iconConfigForExtension, iconConfigForMediaType } from './FileThumbnail'

// ---- iconConfigForExtension -------------------------------------------

describe('iconConfigForExtension – video types', () => {
  for (const ext of ['mp4', 'mkv', 'webm', 'avi', 'mov', 'flv', 'm4v', 'wmv', 'mpg', 'mpeg']) {
    it(`classifies .${ext} as Video`, () => {
      expect(iconConfigForExtension(ext).label).toBe('Video')
    })
  }

  it('does NOT classify .ts as Video (TypeScript collision guard)', () => {
    expect(iconConfigForExtension('ts').label).not.toBe('Video')
  })
})

describe('iconConfigForExtension – audio types', () => {
  for (const ext of ['mp3', 'aac', 'flac', 'wav', 'ogg', 'm4a', 'wma', 'opus', 'alac']) {
    it(`classifies .${ext} as Audio`, () => {
      expect(iconConfigForExtension(ext).label).toBe('Audio')
    })
  }
})

describe('iconConfigForExtension – image types', () => {
  for (const ext of ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'tiff', 'svg', 'avif', 'ico']) {
    it(`classifies .${ext} as Image`, () => {
      expect(iconConfigForExtension(ext).label).toBe('Image')
    })
  }
})

describe('iconConfigForExtension – PDF', () => {
  it('classifies .pdf as PDF', () => {
    expect(iconConfigForExtension('pdf').label).toBe('PDF')
  })
})

describe('iconConfigForExtension – JSON', () => {
  for (const ext of ['json', 'jsonl', 'ndjson']) {
    it(`classifies .${ext} as JSON`, () => {
      expect(iconConfigForExtension(ext).label).toBe('JSON')
    })
  }
})

describe('iconConfigForExtension – executables/installers', () => {
  for (const ext of ['exe', 'msi', 'dmg', 'pkg', 'deb', 'rpm', 'appimage']) {
    it(`classifies .${ext} as App`, () => {
      expect(iconConfigForExtension(ext).label).toBe('App')
    })
  }
})

describe('iconConfigForExtension – archives', () => {
  for (const ext of ['zip', 'tar', 'gz', 'bz2', '7z', 'rar', 'xz', 'zst', 'tgz', 'tbz2']) {
    it(`classifies .${ext} as Archive`, () => {
      expect(iconConfigForExtension(ext).label).toBe('Archive')
    })
  }
})

describe('iconConfigForExtension – code files', () => {
  for (const ext of ['ts', 'tsx', 'js', 'jsx', 'py', 'rb', 'go', 'rs', 'cpp', 'c', 'cs', 'java',
                     'php', 'sh', 'ps1', 'html', 'css', 'yaml', 'yml', 'toml', 'sql']) {
    it(`classifies .${ext} as Code`, () => {
      expect(iconConfigForExtension(ext).label).toBe('Code')
    })
  }
})

describe('iconConfigForExtension – documents', () => {
  for (const ext of ['doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'md', 'csv', 'rtf']) {
    it(`classifies .${ext} as Doc`, () => {
      expect(iconConfigForExtension(ext).label).toBe('Doc')
    })
  }
})

describe('iconConfigForExtension – unknown extensions', () => {
  it('falls back to uppercased extension for unrecognised types', () => {
    expect(iconConfigForExtension('xyz').label).toBe('XYZ')
  })

  it('falls back to FILE for empty extension', () => {
    expect(iconConfigForExtension('').label).toBe('FILE')
  })

  it('strips leading dot before classifying', () => {
    expect(iconConfigForExtension('.mp4').label).toBe('Video')
  })
})

// ---- iconConfigForMediaType -------------------------------------------

describe('iconConfigForMediaType', () => {
  it('video → Video label', () => {
    expect(iconConfigForMediaType('video').label).toBe('Video')
  })

  it('audio → Audio label', () => {
    expect(iconConfigForMediaType('audio').label).toBe('Audio')
  })

  it('image → Image label', () => {
    expect(iconConfigForMediaType('image').label).toBe('Image')
  })

  it('document → Doc label', () => {
    expect(iconConfigForMediaType('document').label).toBe('Doc')
  })

  it('archive → Archive label', () => {
    expect(iconConfigForMediaType('archive').label).toBe('Archive')
  })

  it('unknown media type → File label', () => {
    // Cast to any to exercise the default branch
    expect(iconConfigForMediaType('unknown' as never).label).toBe('File')
  })
})
