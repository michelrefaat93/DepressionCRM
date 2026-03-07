/**
 * Authentication Context
 */

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { User, LoginCredentials, RegisterData } from '@/types';
import authService from '@/services/authService';
import toast from 'react-hot-toast';

interface AuthContextType {
  user: User | null;
  loading: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  register: (data: RegisterData) => Promise<void>;
  logout: () => Promise<void>;
  isAuthenticated: boolean;
  hasRole: (role: string | string[]) => boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if user is already logged in
    const initAuth = async () => {
      try {
        if (authService.isAuthenticated()) {
          const storedUser = authService.getStoredUser();
          if (storedUser) {
            setUser(storedUser);
            // Optionally refresh user data from server
            try {
              const currentUser = await authService.getCurrentUser();
              setUser(currentUser);
            } catch (error) {
              console.error('Failed to refresh user data:', error);
              // If refresh fails, clear stored auth data
              authService.logout();
              setUser(null);
            }
          }
        }
      } catch (error) {
        console.error('Auth initialization error:', error);
        // Clear auth data on error
        authService.logout();
        setUser(null);
      } finally {
        setLoading(false);
      }
    };

    initAuth();
  }, []);

  const login = async (credentials: LoginCredentials) => {
    try {
      const { user: loggedInUser } = await authService.login(credentials);
      setUser(loggedInUser);
      toast.success('Login successful!');
    } catch (error: any) {
      // Handle different error response formats
      let message = 'Login failed';
      
      if (error.response?.data) {
        const data = error.response.data;
        
        // Check if it's a validation error array
        if (Array.isArray(data.detail)) {
          message = data.detail.map((err: any) => err.msg || err).join(', ');
        } else if (typeof data.detail === 'string') {
          message = data.detail;
        } else if (typeof data.detail === 'object' && data.detail.msg) {
          message = data.detail.msg;
        } else if (data.message) {
          message = data.message;
        }
      }
      
      toast.error(message);
      throw error;
    }
  };

  const register = async (data: RegisterData) => {
    try {
      const { user: registeredUser } = await authService.register(data);
      setUser(registeredUser);
      toast.success('Registration successful!');
    } catch (error: any) {
      // Handle different error response formats
      let message = 'Registration failed';
      
      if (error.response?.data) {
        const data = error.response.data;
        
        // Check if it's a validation error array
        if (Array.isArray(data.detail)) {
          message = data.detail.map((err: any) => err.msg || err).join(', ');
        } else if (typeof data.detail === 'string') {
          message = data.detail;
        } else if (typeof data.detail === 'object' && data.detail.msg) {
          message = data.detail.msg;
        } else if (data.message) {
          message = data.message;
        }
      }
      
      toast.error(message);
      throw error;
    }
  };

  const logout = async () => {
    try {
      await authService.logout();
      setUser(null);
      toast.success('Logged out successfully');
    } catch (error) {
      console.error('Logout error:', error);
      toast.error('Logout failed');
    }
  };

  const hasRole = (role: string | string[]): boolean => {
    if (!user) return false;
    if (Array.isArray(role)) {
      return role.includes(user.role);
    }
    return user.role === role;
  };

  const value: AuthContextType = {
    user,
    loading,
    login,
    register,
    logout,
    isAuthenticated: !!user,
    hasRole,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
