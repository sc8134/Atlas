export type FilterStatus = '' | 'downloading' | 'completed' | 'failed' | 'pending'

interface FilterTabsProps {
  active: FilterStatus
  onChange: (status: FilterStatus) => void
}

const TABS: { label: string; value: FilterStatus }[] = [
  { label: 'All', value: '' },
  { label: 'Active', value: 'downloading' },
  { label: 'Completed', value: 'completed' },
  { label: 'Failed', value: 'failed' },
  { label: 'Queued', value: 'pending' },
]

export default function FilterTabs({ active, onChange }: FilterTabsProps) {
  return (
    <div
      className="flex items-center gap-1 px-1"
      role="tablist"
      aria-label="Filter downloads by status"
    >
      {TABS.map((tab) => {
        const isActive = tab.value === active
        return (
          <button
            key={tab.value}
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(tab.value)}
            className="px-3 rounded transition-colors"
            style={{
              height: 28,
              backgroundColor: isActive ? 'rgba(245, 158, 11, 0.1)' : 'transparent',
              color: isActive ? '#f59e0b' : '#94a3b8',
              fontSize: 13,
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: isActive ? 600 : 400,
              border: isActive ? '1px solid rgba(245,158,11,0.3)' : '1px solid transparent',
              borderRadius: 6,
            }}
          >
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}
