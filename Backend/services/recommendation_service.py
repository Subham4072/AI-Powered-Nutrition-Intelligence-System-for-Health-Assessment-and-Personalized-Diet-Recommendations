"""
Recommendations Service.

Serves general educational whole-food nutrition information and general meal guide examples.
Clearly distinguished from user-specific ML predictions (no ML models are active yet).
"""

from typing import Dict, Any, Optional
from utils.auth_deps import AuthenticatedUser
from services.health_service import HealthService

GENERAL_EDUCATIONAL_FOODS = [
    {
        "id": "food_1",
        "name": "Leafy Greens (Spinach & Kale)",
        "category": "Leafy Vegetables",
        "highlight": "Iron & Folate",
        "benefit": "Nutrient-dense greens supporting dietary folate, non-heme iron, and daily fiber intake.",
    },
    {
        "id": "food_2",
        "name": "Plain Yogurt / Curd",
        "category": "Probiotics & Calcium",
        "highlight": "Calcium & B12",
        "benefit": "Provides calcium and probiotic cultures supporting gut nutrient absorption.",
    },
    {
        "id": "food_3",
        "name": "Lentils & Chickpeas",
        "category": "Plant Protein & Fiber",
        "highlight": "Protein & Iron",
        "benefit": "Versatile legumes providing slow-digesting carbohydrates, fiber, and dietary iron.",
    },
    {
        "id": "food_4",
        "name": "Almonds & Seeds",
        "category": "Healthy Fats",
        "highlight": "Vitamin E & Magnesium",
        "benefit": "Heart-healthy monounsaturated fats and essential minerals.",
    },
    {
        "id": "food_5",
        "name": "Whole Rolled Oats",
        "category": "Whole Grains",
        "highlight": "Beta-Glucan Fiber",
        "benefit": "Sustained-release complex carbohydrates supporting steady daily energy.",
    },
    {
        "id": "food_6",
        "name": "Seasonal Citrus & Berries",
        "category": "Antioxidants & Vitamin C",
        "highlight": "Vitamin C",
        "benefit": "Vitamin C helps enhance plant-based non-heme iron absorption.",
    },
]

GENERAL_NUTRITION_TIPS = [
    {
        "id": "tip-1",
        "title": "Pair Vitamin C with Plant-Based Iron",
        "description": "Non-heme iron from leafy greens and legumes absorbs more effectively alongside citrus fruits or bell peppers.",
    },
    {
        "id": "tip-2",
        "title": "Balance Each Meal Around Protein & Fiber",
        "description": "Combining complex carbohydrates with protein and healthy fats helps sustain steady energy.",
    },
    {
        "id": "tip-3",
        "title": "Prioritize Consistent Hydration",
        "description": "Maintain steady water intake throughout the day to support digestion and recovery.",
    },
    {
        "id": "tip-4",
        "title": "Include Colorful Whole-Food Micronutrients",
        "description": "Rotate varied vegetables, nuts, seeds, and whole grains across the week.",
    },
]


class RecommendationService:
    @staticmethod
    def get_recommendations(user: AuthenticatedUser) -> Dict[str, Any]:
        """
        Return general educational nutritional guidance contextualized with the user's saved profile.
        Does NOT fabricate ML predictions.
        """
        profile: Optional[Dict[str, Any]] = None
        try:
            profile = HealthService.get_profile(user)
        except Exception:
            profile = None

        return {
            "user_id": user.id,
            "is_ml_generated": False,
            "guidance_type": "General Educational Nutrition Guide",
            "profile_context": {
                "dietary_preference": profile.get("dietary_preference") if profile else None,
                "health_goal": profile.get("health_goal") if profile else None,
            },
            "educational_foods": GENERAL_EDUCATIONAL_FOODS,
            "nutrition_tips": GENERAL_NUTRITION_TIPS,
            "disclaimer": (
                "General educational nutrition reference only — not personalized clinical advice "
                "or machine learning predictions."
            ),
        }
