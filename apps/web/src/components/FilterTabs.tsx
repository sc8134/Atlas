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
    <div className="flex items-center gap-1 px-1" role="tablist" aria-label="Filter downloads by status">
      {TABS.map((tab) => {
        const isActive = tab.value === active
        return (
          <button
            key={tab.value}
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(tab.value)}
            className="px-3 py-1 rounded text-sm font-medium transition-colors"
            style={{
              backgroundColor: isActive ? 'rgba(245, 158, 11, 0.1)' : 'transparent',
              color: isActive ? '#f59e0b' : '#475569',
            }}
          >
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}
