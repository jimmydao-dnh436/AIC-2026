// DropArea.jsx — 7×7 drop grid (kế thừa từ AIC-2025)
import { useEffect, useState } from 'react'

const COL_LABELS = ['a','b','c','d','e','f','g']

export default function DropArea({ droppedItems, onDrop, onRemove, onStateChange }) {
  const [objectState, setObjectState] = useState([])

  const handleAdd = obj => setObjectState(prev => [...prev, obj])
  const handleRemove = key => setObjectState(prev => prev.filter(v => v.key !== key))

  // Build detection string giống AIC-2025
  const groupedString = Object.values(
    objectState.reduce((acc, item) => {
      if (!acc[item.label]) acc[item.label] = []
      acc[item.label].push(item.key)
      return acc
    }, {})
  ).map(arr => arr.join(' ')).join(', ')

  useEffect(() => {
    if (onStateChange) onStateChange(groupedString)
  }, [groupedString, onStateChange])

  return (
    <div>
      <div style={{ fontSize:11, color:'var(--text-muted)', textTransform:'uppercase', letterSpacing:'.06em', marginBottom:6 }}>
        📍 Spatial Drop Area (7×7)
      </div>
      <div style={{
        display:'grid', gridTemplateRows:'repeat(7,1fr)', gridTemplateColumns:'repeat(7,1fr)',
        width:'100%', aspectRatio:'1', border:'1px solid var(--border)', borderRadius:8,
      }}>
        {Array.from({ length:49 }).map((_, index) => {
          const row = Math.floor(index / 7)
          const col = index % 7
          const colLabel = COL_LABELS[col]

          const itemInCell = droppedItems.find(
            item => item.position.row === row && item.position.col === colLabel
          )

          const handleCellDrop = e => {
            e.preventDefault()
            const data = e.dataTransfer.getData('item')
            if (!data) return
            const item = JSON.parse(data)
            const itemKey = `${colLabel}${row}${item.label}`
            onDrop(item, { row, col: colLabel })
            handleAdd({ key: itemKey, label: item.label })
          }

          return (
            <div
              key={`${row}-${col}`}
              onDrop={handleCellDrop}
              onDragOver={e => e.preventDefault()}
              style={{
                borderRight: col === 6 ? 'none' : '1px dashed var(--border-dim)',
                borderBottom: row === 6 ? 'none' : '1px dashed var(--border-dim)',
                display:'flex', alignItems:'center', justifyContent:'center',
                position:'relative', minHeight:0,
              }}
            >
              {itemInCell && (
                <>
                  <span style={{ fontSize:14 }} title={itemInCell.label}>
                    {itemInCell.icon ?? '📦'}
                  </span>
                  <button
                    onClick={() => {
                      onRemove(droppedItems.indexOf(itemInCell))
                      handleRemove(`${colLabel}${row}${itemInCell.label}`)
                    }}
                    style={{
                      position:'absolute', top:1, right:1,
                      width:12, height:12, fontSize:8,
                      border:'none', background:'var(--danger)', color:'white',
                      cursor:'pointer', borderRadius:2, lineHeight:'12px', padding:0,
                    }}
                  >×</button>
                </>
              )}
            </div>
          )
        })}
      </div>
      {groupedString && (
        <div style={{ fontSize:10, color:'var(--cyan)', fontFamily:'var(--font-mono)', marginTop:4, wordBreak:'break-all' }}>
          {groupedString}
        </div>
      )}
    </div>
  )
}
