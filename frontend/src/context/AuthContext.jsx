import React, { createContext, useState, useEffect, useCallback } from 'react';
import axiosInstance from '../api/axios';
import { restoreSession, STORAGE_KEYS, SESSION_STATUS } from './sessionRestore';
import { setAccessToken, clearAccessToken, purgeLegacyTokens } from './tokenStorage';

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [loading, setLoading] = useState(true);
    // 'authenticated' | 'anonymous' | 'unavailable'. 'unavailable' means the
    // session was kept but the server could not confirm it.
    const [sessionStatus, setSessionStatus] = useState(SESSION_STATUS.ANONYMOUS);

    const checkUserLoggedIn = useCallback(async () => {
        // Tokens written by older builds are a standing XSS target; drop them.
        purgeLegacyTokens((key) => localStorage.removeItem(key));

        // Show the cached user while the authoritative profile loads, so a slow
        // network does not blank the UI. The cache is never trusted for
        // authorisation: it may predate a field (is_staff) or come from an older
        // response shape.
        const cached = localStorage.getItem(STORAGE_KEYS.user);
        if (cached) {
            try {
                setUser(JSON.parse(cached));
            } catch {
                // restoreSession clears the corrupt entry below.
            }
        }

        // Await the authoritative profile BEFORE clearing loading. Route guards
        // evaluate on the first render after loading flips, so a background
        // refresh would let them act on stale data.
        const { user: restored, status } = await restoreSession({
            getItem: (key) => localStorage.getItem(key),
            setItem: (key, value) => localStorage.setItem(key, value),
            removeItem: (key) => localStorage.removeItem(key),
            fetchProfile: () => axiosInstance
                .get('/user/me/', { skipAuthRedirect: true })
                .then((r) => r.data),
        });

        setUser(restored);
        setSessionStatus(status);
        setLoading(false);
    }, []);

    // Check localStorage on page load
    useEffect(() => {
        checkUserLoggedIn();
    }, [checkUserLoggedIn]);

    /** Re-attempt the profile fetch after a server/network failure. */
    const retrySession = useCallback(async () => {
        setLoading(true);
        await checkUserLoggedIn();
    }, [checkUserLoggedIn]);

    const login = (userData, tokens) => {
        setUser(userData);
        setSessionStatus(SESSION_STATUS.AUTHENTICATED);
        localStorage.setItem(STORAGE_KEYS.user, JSON.stringify(userData));
        // Access token stays in memory only. The refresh token is already an
        // HttpOnly cookie set by the login response, so it is never touched here.
        setAccessToken(tokens?.access);
    };

    const logout = () => {
        setUser(null);
        setSessionStatus(SESSION_STATUS.ANONYMOUS);
        clearAccessToken();
        localStorage.removeItem(STORAGE_KEYS.user);
        // Ask the server to expire the HttpOnly refresh cookie. Without this the
        // cookie would still mint new access tokens after "sign out".
        axiosInstance.post('/user/logout/', {}).catch(() => {
            // Best effort: the local session is already gone.
        });
    };

    return (
        <AuthContext.Provider
            value={{ user, login, logout, loading, sessionStatus, retrySession }}
        >
            {!loading && children}
        </AuthContext.Provider>
    );
};

export default AuthContext;