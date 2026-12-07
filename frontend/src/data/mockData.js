/**
 * Neutral Application Reference Metadata (Zero User-Specific Fake Data)
 *
 * Contains only questionnaire definitions and clearly labeled general educational
 * nutrition reference items. User profiles, food logs, blood reports, and symptom
 * histories are fetched strictly from Supabase via the authenticated FastAPI backend.
 */

export const SYMPTOM_QUESTIONS = [
  {
    id: 'fatigue',
    title: 'Fatigue & Low Energy',
    question: 'How often have you experienced unusual tiredness or daytime fatigue over the past 2 weeks?',
    options: ['Never', 'Occasionally', 'Frequently', 'Daily'],
    tags: ['Iron', 'Vitamin B12', 'Calories'],
  },
  {
    id: 'hair-loss',
    title: 'Hair Loss or Thinning',
    question: 'Have you noticed increased hair shedding or brittle hair strands recently?',
    options: ['None', 'Mild', 'Moderate', 'Noticeable'],
    tags: ['Protein', 'Iron', 'Biotin'],
  },
  {
    id: 'skin-problems',
    title: 'Skin Problems',
    question: 'Do you experience dry, flaky skin, slow healing, or frequent skin irritation?',
    options: ['None', 'Mild', 'Moderate', 'Frequent'],
    tags: ['Vitamin E', 'Healthy Fats', 'Hydration'],
  },
  {
    id: 'muscle-weakness',
    title: 'Muscle Weakness or Soreness',
    question: 'Have you felt unusual muscle weakness, cramps, or slower workout recovery?',
    options: ['Never', 'Rarely', 'Sometimes', 'Often'],
    tags: ['Protein', 'Calcium', 'Vitamin D'],
  },
  {
    id: 'mood-changes',
    title: 'Mood Changes',
    question: 'Have you noticed irritability, low mood, or difficulty focusing during daily tasks?',
    options: ['Never', 'Occasionally', 'Frequently', 'Persistent'],
    tags: ['Vitamin B12', 'Omega-3', 'Vitamin D'],
  },
  {
    id: 'sleep-problems',
    title: 'Sleep Problems',
    question: 'How would you describe any difficulty falling asleep or staying asleep at night?',
    options: ['No issues', 'Mild restlessness', 'Frequent waking', 'Poor sleep'],
    tags: ['Magnesium', 'Routine', 'Hydration'],
  },
];

export const GENERAL_EDUCATIONAL_FOODS = [
  {
    id: 'eggs',
    name: 'Eggs',
    category: 'High Protein',
    highlight: '6g protein / egg',
    benefit: 'Complete amino acid profile with Vitamin B12 and choline.',
    emoji: '🥚',
  },
  {
    id: 'milk',
    name: 'Milk / Fortified Yogurt',
    category: 'Calcium & Vitamin D',
    highlight: '8g protein / 250 ml',
    benefit: 'Rich source of dietary calcium and steady hydration.',
    emoji: '🥛',
  },
  {
    id: 'spinach',
    name: 'Spinach',
    category: 'Leafy Greens',
    highlight: 'Iron & Folate',
    benefit: 'Nutrient-dense greens supporting hemoglobin and fiber intake.',
    emoji: '🥬',
  },
  {
    id: 'almonds',
    name: 'Almonds',
    category: 'Healthy Fats',
    highlight: 'Vitamin E & Mg',
    benefit: 'Heart-healthy monounsaturated fats and plant protein.',
    emoji: '🌰',
  },
  {
    id: 'lentils',
    name: 'Lentils & Dal',
    category: 'Plant Protein',
    highlight: '18g protein / cup',
    benefit: 'Fiber-rich legume providing sustained energy and iron.',
    emoji: '🍲',
  },
  {
    id: 'banana',
    name: 'Banana',
    category: 'Clean Energy',
    highlight: 'Potassium & B6',
    benefit: 'Quick natural carbohydrates great before or after activity.',
    emoji: '🍌',
  },
  {
    id: 'oats',
    name: 'Oats',
    category: 'Whole Grains',
    highlight: 'Beta-glucan Fiber',
    benefit: 'Sustained-release energy for balanced morning blood sugar.',
    emoji: '🥣',
  },
  {
    id: 'paneer',
    name: 'Paneer / Tofu',
    category: 'Protein Matrix',
    highlight: 'Calcium & Protein',
    benefit: 'Slow-digesting protein supporting muscle recovery.',
    emoji: '🧀',
  },
];

export const GENERAL_MEAL_TEMPLATES = [
  {
    id: 'plan-breakfast',
    mealType: 'Breakfast',
    foodName: 'Oats, Milk & Banana Bowl',
    description: 'General balanced morning template combining whole grains, potassium, and protein.',
    calories: 450,
    protein: 16,
    prepTime: '10 mins',
    colorTheme: 'emerald',
    illustrationType: 'breakfast',
  },
  {
    id: 'plan-lunch',
    mealType: 'Lunch',
    foodName: 'Balanced Protein, Dal & Steamed Rice',
    description: 'General midday plate combining lean protein, legumes, and complex carbohydrates.',
    calories: 580,
    protein: 35,
    prepTime: '25 mins',
    colorTheme: 'forest',
    illustrationType: 'lunch',
  },
  {
    id: 'plan-snacks',
    mealType: 'Evening Snacks',
    foodName: 'Soaked Almonds & Crisp Apple',
    description: 'Light afternoon pairing combining healthy fats, crunch, and natural dietary fiber.',
    calories: 205,
    protein: 4,
    prepTime: '2 mins',
    colorTheme: 'teal',
    illustrationType: 'snack',
  },
  {
    id: 'plan-dinner',
    mealType: 'Dinner',
    foodName: 'Whole Wheat Chapati, Paneer/Tofu & Greens',
    description: 'Lightly cooked protein and seasonal vegetables served with whole wheat chapatis.',
    calories: 500,
    protein: 20,
    prepTime: '20 mins',
    colorTheme: 'sage',
    illustrationType: 'dinner',
  },
];

export const NUTRITION_TIPS = [
  {
    id: 'tip-1',
    title: 'Distribute Protein Evenly',
    description: 'Include a steady protein source in each main meal to support daily tissue recovery.',
  },
  {
    id: 'tip-2',
    title: 'Pair Iron with Vitamin C',
    description: 'Combine leafy greens like spinach or lentils with citrus or tomatoes to aid iron absorption.',
  },
  {
    id: 'tip-3',
    title: 'Prioritize Consistent Hydration',
    description: 'Keep steady hydration throughout the day to support digestion and daily energy.',
  },
  {
    id: 'tip-4',
    title: 'Include Whole-Food Micronutrients',
    description: 'Rotate colorful vegetables, nuts, seeds, and grains daily to cover essential vitamins and minerals.',
  },
];
