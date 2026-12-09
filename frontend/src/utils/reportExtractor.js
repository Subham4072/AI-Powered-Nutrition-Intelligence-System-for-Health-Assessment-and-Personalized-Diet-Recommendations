/**
 * Shared Biomarker Metadata & Reference Definitions (No Fabricated Defaults)
 */

export const BIOMARKER_CONFIG = [
  {
    key: 'hemoglobin',
    label: 'Hemoglobin (Hb)',
    shortLabel: 'Hemoglobin',
    category: 'Hematology',
    units: ['g/dL', 'gm/dL', 'g/L', 'g%'],
    defaultUnit: 'g/dL',
    note: 'Oxygen transport marker tracked alongside daily wellness.',
  },
  {
    key: 'vitamin_d',
    label: 'Vitamin D (25-OH)',
    shortLabel: 'Vitamin D',
    category: 'Vitamins',
    units: ['ng/mL', 'nmol/L'],
    defaultUnit: 'ng/mL',
    note: '25-Hydroxy Vitamin D laboratory measurement.',
  },
  {
    key: 'vitamin_b12',
    label: 'Vitamin B12 (Cobalamin)',
    shortLabel: 'Vitamin B12',
    category: 'Vitamins',
    units: ['pg/mL', 'pmol/L', 'ng/L'],
    defaultUnit: 'pg/mL',
    note: 'Vitamin B12 laboratory measurement.',
  },
  {
    key: 'serum_iron',
    label: 'Serum Iron',
    shortLabel: 'Serum Iron',
    category: 'Minerals',
    units: ['micro g/dL', 'µg/dL', 'ug/dL', 'mcg/dL', 'µmol/L'],
    defaultUnit: 'µg/dL',
    note: 'Serum iron measurement (distinct from Ferritin and TIBC).',
  },
  {
    key: 'calcium',
    label: 'Calcium',
    shortLabel: 'Calcium',
    category: 'Minerals',
    units: ['mg/dL', 'mmol/L', 'mEq/L'],
    defaultUnit: 'mg/dL',
    note: 'Total/serum calcium laboratory measurement.',
  },
];

/**
 * Evaluate a value strictly against a laboratory-supplied numeric range (e.g. "13.5 - 17.5").
 * Never invents reference ranges when none were provided on the report.
 */
export function evaluateAgainstLabRange(val, refRangeText) {
  if (val === null || val === undefined || val === '') {
    return 'Not Recorded';
  }
  const strVal = String(val).trim();
  const numMatch = strVal.match(/^([<>]=?\s*)?(\d+(?:\.\d+)?)$/);
  const num = numMatch ? parseFloat(numMatch[2]) : Number(strVal);
  if (Number.isNaN(num)) {
    return 'Not Recorded';
  }
  if (!refRangeText || typeof refRangeText !== 'string') {
    return 'Recorded (No lab range)';
  }
  const match = refRangeText.match(/(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)/i);
  if (!match) {
    return 'Recorded';
  }
  const min = parseFloat(match[1]);
  const max = parseFloat(match[2]);
  if (Number.isNaN(min) || Number.isNaN(max)) return 'Recorded';
  if (strVal.startsWith('<') || num < min) return 'Outside Range (Low)';
  if (strVal.startsWith('>') || num > max) return 'Outside Range (High)';
  return 'Within Lab Range';
}
