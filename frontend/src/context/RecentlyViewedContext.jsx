import React, { createContext, useState, useEffect, useCallback } from 'react';

const RecentlyViewedContext = createContext();

const STORAGE_KEY = 'recentlyViewed';
const MAX_ITEMS = 12;

export const RecentlyViewedProvider = ({ children }) => {
  const [recentlyViewed, setRecentlyViewed] = useState([]);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) setRecentlyViewed(JSON.parse(saved));
    } catch (e) {
      console.error('Failed to load recently viewed', e);
    }
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(recentlyViewed));
    } catch (e) {
      console.error('Failed to save recently viewed', e);
    }
  }, [recentlyViewed]);

  const addRecentlyViewed = useCallback((product) => {
    if (!product?.id) return;
    setRecentlyViewed((prev) => {
      const filtered = prev.filter((p) => String(p.id) !== String(product.id));
      return [product, ...filtered].slice(0, MAX_ITEMS);
    });
  }, []);

  const clearRecentlyViewed = useCallback(() => setRecentlyViewed([]), []);

  return (
    <RecentlyViewedContext.Provider
      value={{ recentlyViewed, addRecentlyViewed, clearRecentlyViewed }}
    >
      {children}
    </RecentlyViewedContext.Provider>
  );
};

export default RecentlyViewedContext;
