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

/**
 * Short unit label to show next to a price, e.g. "/ doz", "/ pc", "/ box".
 *
 * `unit` holds what one orderable unit contains ("1 pack", "12 pcs", "1 pc").
 * The price on the card is the price of ONE such unit, so the suffix has to
 * say what it covers — a bare "₹100" leaves the buyer guessing whether that
 * is per piece, per dozen or per box.
 *
 * Returns '' when the unit is unknown so callers never render a dangling "/".
 */
export const formatPriceUnit = (unitLabel) => {
    const safe = String(unitLabel || '').trim();
    if (!safe) return '';

    // A bare number ("12") says nothing about what it counts.
    if (/^\d+$/.test(safe)) return '';

    // "12 pcs" / "1 dozen" -> the thing being priced is the count + noun.
    const match = safe.match(/^(\d+)\s*(.+)$/);
    if (!match) {
        // A bare noun like "box" or "dozen" is already a per-unit label.
        return safe.toLowerCase();
    }

    const pieces = parseInt(match[1], 10);
    const base = match[2].trim();
    if (!base) return '';

    // A single-piece unit ("1 pack", "1 pc") is just the piece itself.
    if (pieces <= 1) return shortenUnit(base);

    return `${pieces} ${shortenUnit(base, pieces)}`;
};

/** "pieces" -> "pcs", "packets" -> "pkt" and so on; pluralised by count. */
const shortenUnit = (word, count = 1) => {
    const lower = word.toLowerCase();
    const aliases = {
        piece: 'pc',
        pieces: 'pcs',
        pcs: 'pcs',
        pc: 'pc',
        packet: 'pkt',
        packets: 'pkt',
        pkt: 'pkt',
        pack: 'pack',
        packs: 'pack',
        box: 'box',
        boxes: 'box',
        dozen: 'doz',
        dozens: 'doz',
        doz: 'doz',
        unit: 'unit',
        units: 'unit',
        set: 'set',
        sets: 'set',
        pair: 'pair',
        pairs: 'pair',
    };
    const label = aliases[lower] || lower;
    const pluralisable = ['pc', 'pkt', 'pack', 'box', 'unit', 'set', 'pair'];
    if (count > 1 && pluralisable.includes(label)) {
        return `${label}s`;
    }
    return label;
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
