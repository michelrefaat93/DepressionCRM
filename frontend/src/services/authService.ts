/**
 * Authentication Service
 */

import apiService from './api';
import { User, LoginCredentials, RegisterData, AuthTokens } from '@/types';

class AuthService {
  async login(credentials: LoginCredentials): Promise<{ user: User; tokens: AuthTokens }> {
    try {
      console.log('[AuthService] Login attempt:', credentials.email);
      
      // API returns: { access_token, refresh_token, token_type, expires_in, session_id, user }
      const response = await apiService.post<any>('/auth/login', credentials);
      
      console.log('[AuthService] Login response:', response);
      
      // Transform API response to expected format
      const tokens: AuthTokens = {
        accessToken: response.access_token,
        refreshToken: response.refresh_token,
        tokenType: response.token_type,
      };
      
      console.log('[AuthService] Transformed tokens:', tokens);
      
      // Transform user from snake_case to camelCase
      const user: User = {
        id: response.user.id,
        email: response.user.email,
        firstName: response.user.first_name || '',
        lastName: response.user.last_name || '',
        role: response.user.role,
        isActive: response.user.is_active,
        createdAt: response.user.created_at,
        updatedAt: response.user.updated_at || response.user.created_at,
      };
      
      console.log('[AuthService] Transformed user:', user);
      
      // Store tokens
      apiService.setTokens(tokens);
      
      // Store user info
      localStorage.setItem('user', JSON.stringify(user));
      
      console.log('[AuthService] Login successful');
      
      return { user, tokens };
    } catch (error) {
      console.error('[AuthService] Login error:', error);
      throw error;
    }
  }

  async register(data: RegisterData): Promise<{ user: User; tokens: AuthTokens }> {
    // Convert camelCase to snake_case for API
    const apiData = {
      email: data.email,
      password: data.password,
      first_name: data.firstName,
      last_name: data.lastName,
      role: data.role,
    };
    
    // API returns just the user for registration (no tokens)
    const user = await apiService.post<User>('/auth/register', apiData);
    
    // Store user info
    localStorage.setItem('user', JSON.stringify(user));
    
    // After registration, need to login to get tokens
    const loginResponse = await this.login({
      email: data.email,
      password: data.password,
    });
    
    return loginResponse;
  }

  async logout(): Promise<void> {
    try {
      await apiService.post('/auth/logout');
    } catch (error) {
      console.error('Logout error:', error);
    } finally {
      // Clear tokens and user info
      apiService.clearTokens();
      localStorage.removeItem('user');
    }
  }

  async getCurrentUser(): Promise<User> {
    const response = await apiService.get<any>('/auth/me');
    
    // Transform user from snake_case to camelCase
    const user: User = {
      id: response.id,
      email: response.email,
      firstName: response.first_name || '',
      lastName: response.last_name || '',
      role: response.role,
      isActive: response.is_active,
      createdAt: response.created_at,
      updatedAt: response.updated_at || response.created_at,
    };
    
    localStorage.setItem('user', JSON.stringify(user));
    return user;
  }

  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await apiService.put('/auth/change-password', {
      currentPassword,
      newPassword,
    });
  }

  async resetPassword(email: string): Promise<void> {
    await apiService.post('/auth/reset-password', { email });
  }

  async confirmPasswordReset(token: string, newPassword: string): Promise<void> {
    await apiService.post('/auth/confirm-reset-password', {
      token,
      newPassword,
    });
  }

  getStoredUser(): User | null {
    const userStr = localStorage.getItem('user');
    if (userStr) {
      try {
        return JSON.parse(userStr);
      } catch {
        return null;
      }
    }
    return null;
  }

  isAuthenticated(): boolean {
    return apiService.isAuthenticated();
  }
}

export const authService = new AuthService();
export default authService;
