/**
 * Human label for a Minimum Order Quantity.
 *
 * `moq` counts orderable units and `unitLabel` says what one unit holds:
 * "1 pack" (the default) or a multi-piece pack such as "12 pcs".
 *
 * A single-piece unit adds nothing, so the MOQ reads as a bare number —
 * "100", not "100 1 pack". A multi-piece pack is reported as the total pieces
 * the minimum covers, so buyers see "100 pcs" instead of "10 × 10 pcs".
 */
export const formatMoq = (moq, unitLabel) => {
    const qty = Number(moq) || 1;
    const safeUnit = String(unitLabel || '').trim();
    const match = safeUnit.match(/^(\d+)\s*(.+)$/);
    if (!match) return String(qty);

    const pieces = parseInt(match[1], 10);
    const base = match[2].trim() || 'pcs';
    if (pieces <= 1) return String(qty);

    return `${qty * pieces} ${base}`;
};

export const formatCaseSize = (caseSize, unitLabel) => {
    if (!caseSize) return '';
    const safeUnit = String(unitLabel || '').trim();
    
    // Check if unitLabel starts with a number like "12 pcs" or "50 pcs"
    const match = safeUnit.match(/^(\d+)\s*(.*)$/);
    if (match) {
        const qtyInPack = parseInt(match[1], 10);
        const baseUnit = match[2].trim() || 'pcs';
        
        if (qtyInPack > 1) {
            // e.g. caseSize: 40, unitLabel: "12 pcs" -> "40 packs (480 pcs)"
            return `${caseSize} pack${caseSize > 1 ? 's' : ''} (${caseSize * qtyInPack} ${baseUnit})`;
        } else {
            // e.g. caseSize: 40, unitLabel: "1 pack" -> "40 packs"
            return `${caseSize} ${baseUnit || 'pack'}${caseSize > 1 && !baseUnit.endsWith('s') ? 's' : ''}`;
        }
    }
    
    if (safeUnit) {
        const lowerUnit = safeUnit.toLowerCase();
        if (['pack', 'packs', 'pcs', 'pieces', 'unit', 'units'].includes(lowerUnit)) {
             return `${caseSize} ${safeUnit}`;
        }
        return `${caseSize} pack${caseSize > 1 ? 's' : ''}`;
    }
    
    return `${caseSize} units`;
};
