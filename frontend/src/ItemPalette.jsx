// ItemPalette.jsx — Drag-from palette (giống AIC-2025, giữ nguyên)
import React from 'react'

export default function ItemPalette({ items }) {
  const handleDragStart = (e, item) => {
    e.dataTransfer.setData('item', JSON.stringify(item))
  }

  const objects = items.filter(i => !i.isColor)
  const colors  = items.filter(i =>  i.isColor)

  return (
    <div>
      <h4 style={{ color:'var(--text-secondary)', fontSize:11, textTransform:'uppercase', letterSpacing:'.06em', marginBottom:8 }}>
        Objects &amp; Colors
      </h4>
      <div style={{ display:'flex', flexWrap:'wrap', gap:4, marginBottom:8 }}>
        {objects.map(item => (
          <div
            key={item.id}
            draggable
            onDragStart={e => handleDragStart(e, item)}
            title={item.label}
            style={{
              width:32, height:32, display:'flex', alignItems:'center', justifyContent:'center',
              background:'var(--bg-elevated)', borderRadius:6, cursor:'grab',
              border:'1px solid var(--border)', fontSize:18,
              transition:'background .15s', userSelect:'none'
            }}
            onMouseEnter={e => e.currentTarget.style.background='var(--accent-subtle)'}
            onMouseLeave={e => e.currentTarget.style.background='var(--bg-elevated)'}
          >
            {item.icon}
          </div>
        ))}
      </div>
      <div style={{ display:'flex', flexWrap:'wrap', gap:4 }}>
        {colors.map(item => (
          <div
            key={item.id}
            draggable
            onDragStart={e => handleDragStart(e, item)}
            title={item.label}
            style={{
              width:32, height:32, display:'flex', alignItems:'center', justifyContent:'center',
              background:'var(--bg-elevated)', borderRadius:6, cursor:'grab',
              border:'1px solid var(--border)', fontSize:16,
              userSelect:'none'
            }}
          >
            {item.icon}
          </div>
        ))}
      </div>
    </div>
  )
}
