"""
Recommendations Service.
Prepares modular architecture for future machine learning recommendation models.
Currently serves standardized demonstration recommendations aligned with frontend.
"""

from typing import Dict, Any, List, Optional
from services.supabase_service import get_demo_user_id

# Structured demonstration recommendations
DEMO_RECOMMENDED_FOODS = [
    {
        "id": "food_1",
        "name": "Baby Spinach & Kale Greens",
        "category": "Leafy Vegetables",
        "serving": "100g fresh leaves",
        "calories": 23,
        "protein": 2.9,
        "carbs": 3.6,
        "fat": 0.4,
        "biomarkerSupport": ["Hemoglobin", "Iron", "Vitamin C"],
        "benefit": "Rich in natural dietary folate, non-heme iron, and micronutrients supporting oxygen transport.",
        "icon": "Salad",
    },
    {
        "id": "food_2",
        "name": "Atlantic Salmon Fillet",
        "category": "Healthy Proteins & Fats",
        "serving": "120g portion",
        "calories": 242,
        "protein": 24.0,
        "carbs": 0.0,
        "fat": 15.0,
        "biomarkerSupport": ["Vitamin D", "Omega-3 EPA/DHA", "Vitamin B12"],
        "benefit": "Superior bioavailability of natural Vitamin D3 and anti-inflammatory Omega-3 fatty acids.",
        "icon": "Fish",
    },
    {
        "id": "food_3",
        "name": "Greek Yogurt (Plain, Unsweetened)",
        "category": "Dairy & Probiotics",
        "serving": "1 cup (200g)",
        "calories": 130,
        "protein": 17.0,
        "carbs": 6.0,
        "fat": 4.0,
        "biomarkerSupport": ["Calcium", "Vitamin B12", "Gut Microbiome"],
        "benefit": "Dense calcium matrix with active probiotic cultures supporting gut nutrient absorption.",
        "icon": "Milk",
    },
    {
        "id": "food_4",
        "name": "Sprouted Lentils & Chickpeas",
        "category": "Legumes & Plant Protein",
        "serving": "1 cup cooked (180g)",
        "calories": 230,
        "protein": 18.0,
        "carbs": 40.0,
        "fat": 1.0,
        "biomarkerSupport": ["Serum Iron", "Dietary Fiber", "Folate"],
        "benefit": "Sprouting enhances micronutrient bioavailability and reduces phytates.",
        "icon": "Wheat",
    },
    {
        "id": "food_5",
        "name": "Chia Seeds & Raw Almonds",
        "category": "Nuts & Seeds",
        "serving": "1 oz (28g)",
        "calories": 160,
        "protein": 6.0,
        "carbs": 6.0,
        "fat": 14.0,
        "biomarkerSupport": ["Calcium", "Magnesium", "Vitamin E"],
        "benefit": "Heart-healthy monounsaturated fats and essential minerals for cellular health.",
        "icon": "Nut",
    },
]

DEMO_MEAL_PLAN = [
    {
        "time": "8:00 AM",
        "meal": "Breakfast",
        "title": "Bioavailable Iron & Vitamin D Morning Bowl",
        "description": "Boiled pasture-raised eggs, sautéed baby spinach in cold-pressed olive oil, and rolled whole oats with fortified almond milk.",
        "calories": 420,
        "protein": 22,
        "carbs": 49,
        "fat": 16,
        "keyNutrients": ["Vitamin D: ~280 IU", "Dietary Iron: ~4.5 mg", "Protein: 22g"],
    },
    {
        "time": "1:00 PM",
        "meal": "Lunch",
        "title": "Mediterranean Salmon & Sprouted Lentil Plate",
        "description": "Wild-caught salmon fillet seasoned with lemon juice and turmeric, served over sprouted brown lentils, steamed broccoli florets, and a citrus dressing.",
        "calories": 560,
        "protein": 42,
        "carbs": 48,
        "fat": 20,
        "keyNutrients": ["Omega-3: 2.1g", "Vitamin B12: 3.4 µg", "Vitamin C: 65 mg"],
    },
    {
        "time": "4:30 PM",
        "meal": "Evening Snack",
        "title": "Raw Almonds & Green Tea Infusion",
        "description": "Raw soaked almonds paired with freshly brewed organic green tea for steady polyphenol absorption without interfering with mineral uptake.",
        "calories": 150,
        "protein": 6,
        "carbs": 5,
        "fat": 13,
        "keyNutrients": ["Vitamin E: 7.3 mg", "Magnesium: 76 mg"],
    },
    {
        "time": "7:30 PM",
        "meal": "Dinner",
        "title": "Fortified Bone Broth & Rainbow Vegetable Bowl",
        "description": "Slow-simmered bone broth (or rich mushroom-miso broth) loaded with shredded zucchini, carrots, bell peppers, and grilled firm tofu.",
        "calories": 360,
        "protein": 24,
        "carbs": 32,
        "fat": 12,
        "keyNutrients": ["Calcium: ~320 mg", "Electrolytes (Potassium): 780 mg"],
    },
]

DEMO_TIPS = [
    {
        "id": "tip_1",
        "title": "Pair Vitamin C with Plant-Based Iron",
        "description": "Non-heme iron from greens and legumes absorbs up to 3x better when consumed alongside citrus fruits, bell peppers, or amla.",
    },
    {
        "id": "tip_2",
        "title": "Take Vitamin D with Healthy Dietary Fats",
        "description": "Vitamin D is fat-soluble. Consuming eggs, avocados, or nuts with your Vitamin D source optimizes lymphatic transport.",
    },
    {
        "id": "tip_3",
        "title": "Space Tea & Coffee 60 Minutes from Iron-Rich Meals",
        "description": "Tannins and polyphenols in black tea and coffee bind to dietary iron and decrease intestinal absorption.",
    },
]


class RecommendationService:
    @staticmethod
    def get_recommendations(user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Returns nutrition recommendations.
        Prepared for seamless integration with future ML recommendation engines.
        """
        uid = user_id or get_demo_user_id()

        return {
            "user_id": uid,
            "status": "success",
            "model_version": "vitanex-heuristic-v1.0",
            "recommended_foods": DEMO_RECOMMENDED_FOODS,
            "meal_plan": DEMO_MEAL_PLAN,
            "nutrition_tips": DEMO_TIPS,
            "disclaimer": (
                "These dietary recommendations are provided for educational and wellness purposes only. "
                "Always consult a qualified healthcare provider before making major dietary adjustments."
            ),
        }

