// Keep imported plans predictable before they reach rendering or paid APIs.
export function validateResolution(plan) {
  if (!plan || typeof plan !== 'object' || Array.isArray(plan) ||
      typeof plan.visual_context !== 'string' || !plan.visual_context.trim() ||
      !Array.isArray(plan.historical_entities)) {
    throw new Error('Cần có visual_context dạng văn bản và historical_entities dạng danh sách.')
  }
  if (plan.historical_entities.length > 16) throw new Error('Tối đa 16 thực thể.')
  const entities = plan.historical_entities.map((item, index) => {
    if (!item || typeof item.designation !== 'string' || !item.designation.trim() ||
        item.designation.trim().length > 160 || typeof item.confidence !== 'number' ||
        !Number.isFinite(item.confidence) || item.confidence < 0.65 || item.confidence > 1 ||
        ['source_entity', 'relation_type'].some(key => item[key] != null && typeof item[key] !== 'string')) {
      throw new Error(`Thực thể ${index + 1}: cần tên hợp lệ và confidence từ 0.65 đến 1; các trường mô tả phải là văn bản.`)
    }
    return { ...item, designation: item.designation.trim() }
  })
  const result = { visual_context: plan.visual_context.trim(), historical_entities: entities }
  if (typeof plan.resolver_source === 'string') result.resolver_source = plan.resolver_source
  return result
}

export function reusableResolution(enabled, plan, planKey, currentKey) {
  return enabled && plan && planKey === currentKey ? plan : undefined
}
