/**
 * Client-side portion & nutrient scaling utility mirroring Backend `utils/nutrition_calc.py`.
 * Supports 7 macronutrients (Energy, Protein, Carbs, Fat, Fiber, Sugar, Saturated Fat)
 * and 18 micronutrients without fabricating unavailable (`null`) nutrients.
 */

export const SUPPORTED_UNITS = ['g', 'ml', 'serving', 'piece'];

export const TRACKED_MICRONUTRIENTS = [
  { key: 'calcium', label: 'Calcium', unit: 'mg' },
  { key: 'iron', label: 'Iron', unit: 'mg' },
  { key: 'magnesium', label: 'Magnesium', unit: 'mg' },
  { key: 'potassium', label: 'Potassium', unit: 'mg' },
  { key: 'sodium', label: 'Sodium', unit: 'mg' },
  { key: 'zinc', label: 'Zinc', unit: 'mg' },
  { key: 'phosphorus', label: 'Phosphorus', unit: 'mg' },
  { key: 'vitamin_a', label: 'Vitamin A', unit: 'mcg' },
  { key: 'vitamin_b1', label: 'Vitamin B1 (Thiamine)', unit: 'mg' },
  { key: 'vitamin_b2', label: 'Vitamin B2 (Riboflavin)', unit: 'mg' },
  { key: 'vitamin_b3', label: 'Vitamin B3 (Niacin)', unit: 'mg' },
  { key: 'vitamin_b6', label: 'Vitamin B6', unit: 'mg' },
  { key: 'vitamin_b12', label: 'Vitamin B12', unit: 'mcg' },
  { key: 'vitamin_c', label: 'Vitamin C', unit: 'mg' },
  { key: 'vitamin_d', label: 'Vitamin D', unit: 'mcg' },
  { key: 'vitamin_e', label: 'Vitamin E', unit: 'mg' },
  { key: 'vitamin_k', label: 'Vitamin K', unit: 'mcg' },
  { key: 'folate', label: 'Folate', unit: 'mcg' },
];

function roundNutrient(value, decimals = 2) {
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
  if (!Number.isFinite(qty) || qty < 0) {
    throw new Error('Quantity must be a valid non-negative number.');
  }
  if (qty === 0) return 0;

  const baseQty = Number(reference?.base_quantity || 100);
  const baseUnit = String(reference?.base_unit || 'g').toLowerCase();
  const unit = String(consumedUnit || '').toLowerCase();
  const density = toOptNumber(reference?.density_g_per_ml);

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
    if (servingSize && servingUnit === 'ml' && baseUnit === 'g' && density && density > 0) {
      return (qty * servingSize * density) / baseQty;
    }
    if (servingSize && servingUnit === 'g' && baseUnit === 'ml' && density && density > 0) {
      return (qty * (servingSize / density)) / baseQty;
    }
    if (baseUnit === 'serving') {
      return qty / baseQty;
    }
    throw new Error('Standard serving weight in compatible units is unavailable for this food.');
  }

  if (unit === 'piece') {
    const pieceWeight = toOptNumber(reference?.piece_weight);
    const pieceUnit = String(reference?.piece_unit || baseUnit).toLowerCase();
    if (pieceWeight && pieceUnit === baseUnit) {
      return (qty * pieceWeight) / baseQty;
    }
    throw new Error('Per-piece weight is unavailable for this food.');
  }

  if (unit === 'g') {
    if (baseUnit === 'ml' && density && density > 0) {
      return (qty / density) / baseQty;
    }
    if (baseUnit === 'serving' && reference?.serving_size && String(reference?.serving_unit || '').toLowerCase() === 'g') {
      return qty / Number(reference.serving_size);
    }
  }

  if (unit === 'ml') {
    if (baseUnit === 'g' && density && density > 0) {
      return (qty * density) / baseQty;
    }
    if (baseUnit === 'serving' && reference?.serving_size && String(reference?.serving_unit || '').toLowerCase() === 'ml') {
      return qty / Number(reference.serving_size);
    }
  }

  throw new Error(`Unit "${unit}" is incompatible with this food's ${baseUnit} basis without density data.`);
}

export function calculatePortionNutrients(reference, consumedQuantity, consumedUnit) {
  const factor = computeScaleFactor(reference, consumedQuantity, consumedUnit);

  const scaleMacro = (raw) => {
    const num = toOptNumber(raw);
    return num === null ? null : roundNutrient(num * factor, 2);
  };

  const refMicros = reference?.micronutrients || {};
  const fiberRaw =
    reference?.fiber !== undefined && reference?.fiber !== null
      ? reference.fiber
      : refMicros?.fiber && typeof refMicros.fiber === 'object'
      ? refMicros.fiber.amount
      : refMicros?.fiber;

  const scaledMicros = {};
  TRACKED_MICRONUTRIENTS.forEach(({ key, label, unit }) => {
    const item = refMicros[key];
    const amt = item && typeof item === 'object' ? toOptNumber(item.amount) : toOptNumber(item);
    const itemUnit = (item && typeof item === 'object' && item.unit) || unit;
    const itemLabel = (item && typeof item === 'object' && item.label) || label;

    if (amt !== null) {
      scaledMicros[key] = {
        label: itemLabel,
        amount: roundNutrient(amt * factor, 3),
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
    scaleFactor: roundNutrient(factor, 6),
    calories: scaleMacro(reference?.calories),
    protein: scaleMacro(reference?.protein),
    carbohydrates: scaleMacro(reference?.carbohydrates),
    fat: scaleMacro(reference?.fat),
    fiber: scaleMacro(fiberRaw),
    sugar: scaleMacro(reference?.sugar),
    saturated_fat: scaleMacro(reference?.saturated_fat),
    micronutrients: scaledMicros,
  };
}
