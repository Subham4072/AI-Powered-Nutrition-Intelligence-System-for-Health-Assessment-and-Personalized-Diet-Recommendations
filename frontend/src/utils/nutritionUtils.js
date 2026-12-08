/**
 * Client-side portion & nutrient scaling utility mirroring Backend `utils/nutrition_calc.py`.
 * Never treats unavailable (`null`/`undefined`) nutrients as confirmed zero.
 */

export const SUPPORTED_UNITS = ['g', 'ml', 'serving', 'piece'];

export const TRACKED_MICRONUTRIENTS = [
  { key: 'vitamin_a', label: 'Vitamin A', unit: 'mcg' },
  { key: 'vitamin_c', label: 'Vitamin C', unit: 'mg' },
  { key: 'vitamin_d', label: 'Vitamin D', unit: 'mcg' },
  { key: 'vitamin_b12', label: 'Vitamin B12', unit: 'mcg' },
  { key: 'iron', label: 'Iron', unit: 'mg' },
  { key: 'calcium', label: 'Calcium', unit: 'mg' },
  { key: 'potassium', label: 'Potassium', unit: 'mg' },
  { key: 'fiber', label: 'Dietary Fiber', unit: 'g' },
  { key: 'sodium', label: 'Sodium', unit: 'mg' },
];

function roundNutrient(value, decimals = 1) {
  const factor = Math.pow(10, decimals);
  const r = Math.round(Number(value) * factor) / factor;
  return Object.is(r, -0) ? 0 : r;
}

function toOptNumber(val) {
  if (val === null || val === undefined || val === '') return null;
  const n = Number(val);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

export function computeScaleFactor(reference, consumedQuantity, consumedUnit) {
  const qty = Number(consumedQuantity);
  if (!Number.isFinite(qty) || qty <= 0) {
    throw new Error('Quantity must be greater than zero.');
  }

  const baseQty = Number(reference?.base_quantity || 100);
  const baseUnit = String(reference?.base_unit || 'g').toLowerCase();
  const unit = String(consumedUnit || '').toLowerCase();

  if (!SUPPORTED_UNITS.includes(unit)) {
    throw new Error(`Unsupported unit "${consumedUnit}".`);
  }

  if (unit === baseUnit) {
    return qty / baseQty;
  }

  if (unit === 'serving') {
    const servingSize = toOptNumber(reference?.serving_size);
    const servingUnit = String(reference?.serving_unit || baseUnit).toLowerCase();
    if (servingSize && servingUnit === baseUnit) {
      return (qty * servingSize) / baseQty;
    }
    if (baseUnit === 'serving') {
      return qty / baseQty;
    }
    throw new Error('Standard serving weight is unavailable for this food.');
  }

  if (unit === 'piece') {
    const pieceWeight = toOptNumber(reference?.piece_weight);
    const pieceUnit = String(reference?.piece_unit || baseUnit).toLowerCase();
    if (pieceWeight && pieceUnit === baseUnit) {
      return (qty * pieceWeight) / baseQty;
    }
    throw new Error('Per-piece weight is unavailable for this food.');
  }

  if (unit === 'g' && baseUnit === 'serving' && reference?.serving_size && String(reference?.serving_unit || '').toLowerCase() === 'g') {
    return qty / Number(reference.serving_size);
  }

  if (unit === 'ml' && baseUnit === 'serving' && reference?.serving_size && String(reference?.serving_unit || '').toLowerCase() === 'ml') {
    return qty / Number(reference.serving_size);
  }

  throw new Error(`Unit "${unit}" is incompatible with this food's ${baseUnit} basis.`);
}

export function calculatePortionNutrients(reference, consumedQuantity, consumedUnit) {
  const factor = computeScaleFactor(reference, consumedQuantity, consumedUnit);

  const scaleMacro = (raw) => {
    const num = toOptNumber(raw);
    return num === null ? null : roundNutrient(num * factor, 1);
  };

  const refMicros = reference?.micronutrients || {};
  const scaledMicros = {};

  TRACKED_MICRONUTRIENTS.forEach(({ key, label, unit }) => {
    const item = refMicros[key];
    const amt = item && typeof item === 'object' ? toOptNumber(item.amount) : toOptNumber(item);
    const itemUnit = (item && typeof item === 'object' && item.unit) || unit;
    const itemLabel = (item && typeof item === 'object' && item.label) || label;

    if (amt !== null) {
      const dec = itemUnit === 'mcg' ? 2 : 1;
      scaledMicros[key] = {
        label: itemLabel,
        amount: roundNutrient(amt * factor, dec),
        unit: itemUnit,
        available: true,
      };
    } else {
      scaledMicros[key] = {
        label: itemLabel,
        amount: null,
        unit: itemUnit,
        available: false,
      };
    }
  });

  return {
    scaleFactor: roundNutrient(factor, 4),
    calories: scaleMacro(reference?.calories),
    protein: scaleMacro(reference?.protein),
    carbohydrates: scaleMacro(reference?.carbohydrates),
    fat: scaleMacro(reference?.fat),
    micronutrients: scaledMicros,
  };
}

