import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ToastProvider } from './components/Toast';
import { AuthProvider } from './context/AuthContext';
import { NutritionCacheProvider } from './context/NutritionCacheContext';
import {
  ProtectedRoute,
  OnboardingRoute,
  PublicAuthRoute,
} from './components/ProtectedRoute';
import { healthAPI } from './services/api';
import DashboardLayout from './layouts/DashboardLayout';
import Dashboard from './pages/Dashboard';
import HealthProfile from './pages/HealthProfile';
import FoodDiary from './pages/FoodDiary';
import SymptomAssessment from './pages/SymptomAssessment';
import BloodReports from './pages/BloodReports';
import DeficiencyAnalysis from './pages/DeficiencyAnalysis';
import Recommendations from './pages/Recommendations';
import DietPlan from './pages/DietPlan';
import Login from './pages/Login';
import Signup from './pages/Signup';
import ForgotPassword from './pages/ForgotPassword';
import ProfileSetup from './pages/ProfileSetup';

export default function App() {
  useEffect(() => {
    healthAPI
      .check()
      .then((data) => {
        console.log('[Vitanex AI API] Backend connected:', data);
      })
      .catch((err) => {
        console.warn('[Vitanex AI API] Backend connectivity check:', err.message);
      });
  }, []);

  return (
    <ToastProvider>
      <AuthProvider>
        <NutritionCacheProvider>
          <BrowserRouter>
            <Routes>
              {/* Public Authentication Routes (Redirect if already authenticated) */}
              <Route element={<PublicAuthRoute />}>
                <Route path="/login" element={<Login />} />
                <Route path="/signup" element={<Signup />} />
                <Route path="/forgot-password" element={<ForgotPassword />} />
              </Route>

              {/* Onboarding Route (Requires authentication & incomplete profile) */}
              <Route element={<OnboardingRoute />}>
                <Route path="/profile-setup" element={<ProfileSetup />} />
              </Route>

              {/* Protected Application Routes (Requires authentication & completed profile) */}
              <Route element={<ProtectedRoute />}>
                <Route element={<DashboardLayout />}>
                  <Route path="/dashboard" element={<Dashboard />} />
                  <Route path="/health-profile" element={<HealthProfile />} />
                  <Route path="/food-diary" element={<FoodDiary />} />
                  <Route path="/symptom-assessment" element={<SymptomAssessment />} />
                  <Route path="/blood-reports" element={<BloodReports />} />
                  <Route path="/deficiency-analysis" element={<DeficiencyAnalysis />} />
                  <Route path="/recommendations" element={<Recommendations />} />
                  <Route path="/diet-plan" element={<DietPlan />} />
                </Route>
              </Route>

              {/* Root & Fallback Route */}
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </BrowserRouter>
        </NutritionCacheProvider>
      </AuthProvider>
    </ToastProvider>
  );
}
