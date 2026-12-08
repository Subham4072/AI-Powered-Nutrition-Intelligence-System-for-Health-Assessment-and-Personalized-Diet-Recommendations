import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { dashboardAPI, foodDiaryAPI } from '../services/api';
import { useAuth } from './AuthContext';

const NutritionCacheContext = createContext(null);

export function makeFoodDiaryKey(userId, dateStr) {
  return `food-diary:${userId}:${dateStr}`;
}

export function makeFoodSummaryKey(userId, dateStr) {
  return `food-diary-summary:${userId}:${dateStr}`;
}

export function makeDashboardKey(userId, dateStr) {
  return `dashboard-summary:${userId}:${dateStr}`;
}

export function NutritionCacheProvider({ children }) {
  const { user } = useAuth();
  const userId = user?.id || null;

  const [diaryByKey, setDiaryByKey] = useState({});
  const [dashboardByKey, setDashboardByKey] = useState({});
  const [summaryByKey, setSummaryByKey] = useState({});

  const diaryRef = useRef(diaryByKey);
  const dashboardRef = useRef(dashboardByKey);
  const inflightRef = useRef({});

  diaryRef.current = diaryByKey;
  dashboardRef.current = dashboardByKey;

  // Strictly purge user-specific cached data on logout or account switch
  useEffect(() => {
    setDiaryByKey({});
    setDashboardByKey({});
    setSummaryByKey({});
    inflightRef.current = {};
  }, [userId]);

  const fetchFoodDiary = useCallback(
    async (dateStr, { force = false } = {}) => {
      if (!userId || !dateStr) return null;
      const key = makeFoodDiaryKey(userId, dateStr);
      const sumKey = makeFoodSummaryKey(userId, dateStr);

      if (!force && diaryRef.current[key]) {
        return diaryRef.current[key];
      }

      if (inflightRef.current[key]) {
        return inflightRef.current[key];
      }

      const promise = foodDiaryAPI
        .getDaily(dateStr)
        .then((res) => {
          const data = res?.data || {
            date: dateStr,
            entries: [],
            meals: [],
            summary: null,
            totals: { calories: 0, protein: 0, carbohydrates: 0, fat: 0 },
          };
          setDiaryByKey((prev) => ({ ...prev, [key]: data }));
          if (data?.summary) {
            setSummaryByKey((prev) => ({ ...prev, [sumKey]: data.summary }));
          }
          return data;
        })
        .finally(() => {
          delete inflightRef.current[key];
        });

      inflightRef.current[key] = promise;
      return promise;
    },
    [userId]
  );

  const fetchDashboardSummary = useCallback(
    async (dateStr, { force = false } = {}) => {
      if (!userId || !dateStr) return null;
      const key = makeDashboardKey(userId, dateStr);

      if (!force && dashboardRef.current[key]) {
        return dashboardRef.current[key];
      }

      if (inflightRef.current[key]) {
        return inflightRef.current[key];
      }

      const promise = dashboardAPI
        .getSummary(dateStr)
        .then((res) => {
          const data = res?.data || null;
          setDashboardByKey((prev) => ({ ...prev, [key]: data }));
          return data;
        })
        .finally(() => {
          delete inflightRef.current[key];
        });

      inflightRef.current[key] = promise;
      return promise;
    },
    [userId]
  );

  const syncDateAfterMutation = useCallback(
    async (dateStr) => {
      if (!userId || !dateStr) return;
      const diaryKey = makeFoodDiaryKey(userId, dateStr);
      const sumKey = makeFoodSummaryKey(userId, dateStr);
      const dashKey = makeDashboardKey(userId, dateStr);

      const wasDashCached = Boolean(dashboardRef.current[dashKey]);

      // Invalidate previous cached summary & dashboard snapshot
      setDashboardByKey((prev) => {
        const copy = { ...prev };
        delete copy[dashKey];
        return copy;
      });
      setSummaryByKey((prev) => {
        const copy = { ...prev };
        delete copy[sumKey];
        return copy;
      });

      const refreshedDiary = await fetchFoodDiary(dateStr, { force: true });
      if (refreshedDiary) {
        setDiaryByKey((prev) => ({ ...prev, [diaryKey]: refreshedDiary }));
      }
      if (wasDashCached) {
        fetchDashboardSummary(dateStr, { force: true }).catch(() => {});
      }
    },
    [userId, fetchFoodDiary, fetchDashboardSummary]
  );

  const addFoodEntry = useCallback(
    async (payload, dateStr) => {
      const targetDate = payload.consumed_at || dateStr;
      const res = await foodDiaryAPI.addEntry(payload);
      await syncDateAfterMutation(targetDate);
      return res?.data;
    },
    [syncDateAfterMutation]
  );

  const updateFoodEntry = useCallback(
    async (entryId, payload, dateStr) => {
      const res = await foodDiaryAPI.updateEntry(entryId, payload);
      await syncDateAfterMutation(dateStr);
      if (payload.consumed_at && payload.consumed_at !== dateStr) {
        await syncDateAfterMutation(payload.consumed_at);
      }
      return res?.data;
    },
    [syncDateAfterMutation]
  );

  const deleteFoodEntry = useCallback(
    async (entryId, dateStr) => {
      await foodDiaryAPI.deleteEntry(entryId);
      await syncDateAfterMutation(dateStr);
    },
    [syncDateAfterMutation]
  );

  const getCachedDiary = useCallback(
    (dateStr) => {
      if (!userId || !dateStr) return null;
      return diaryByKey[makeFoodDiaryKey(userId, dateStr)] || null;
    },
    [userId, diaryByKey]
  );

  const getCachedDashboard = useCallback(
    (dateStr) => {
      if (!userId || !dateStr) return null;
      return dashboardByKey[makeDashboardKey(userId, dateStr)] || null;
    },
    [userId, dashboardByKey]
  );

  const getCachedSummary = useCallback(
    (dateStr) => {
      if (!userId || !dateStr) return null;
      return summaryByKey[makeFoodSummaryKey(userId, dateStr)] || null;
    },
    [userId, summaryByKey]
  );

  return (
    <NutritionCacheContext.Provider
      value={{
        fetchFoodDiary,
        fetchDashboardSummary,
        addFoodEntry,
        updateFoodEntry,
        deleteFoodEntry,
        getCachedDiary,
        getCachedDashboard,
        getCachedSummary,
      }}
    >
      {children}
    </NutritionCacheContext.Provider>
  );
}

export function useNutritionCache() {
  const ctx = useContext(NutritionCacheContext);
  if (!ctx) {
    throw new Error('useNutritionCache must be used within a NutritionCacheProvider');
  }
  return ctx;
}
