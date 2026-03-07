/**
 * Login Page Component
 * 
 * Provides secure login functionality with email and password.
 * Includes form validation and error handling.
 */

import React, { useState } from 'react';
import {
  Box,
  Button,
  Container,
  TextField,
  Typography,
  Paper,
  Link,
  Alert,
  InputAdornment,
  IconButton,
  CircularProgress,
} from '@mui/material';
import { Visibility, VisibilityOff, Login as LoginIcon } from '@mui/icons-material';
import { useNavigate, Link as RouterLink } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Helmet } from 'react-helmet-async';

const LoginPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const { login } = useAuth();
  const navigate = useNavigate();

  const validateEmail = (email: string): boolean => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return emailRegex.test(email);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    // Validation
    if (!email || !password) {
      setError('Please fill in all fields');
      return;
    }

    if (!validateEmail(email)) {
      setError('Please enter a valid email address');
      return;
    }

    if (password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }

    setLoading(true);
    try {
      await login({ email, password });
      navigate('/dashboard');
    } catch (error: any) {
      // Handle different error response formats
      let errorMessage = 'Login failed. Please check your credentials.';
      
      if (error.response?.data) {
        const data = error.response.data;
        
        // Check if it's a validation error array
        if (Array.isArray(data.detail)) {
          errorMessage = data.detail.map((err: any) => err.msg || err).join(', ');
        } else if (typeof data.detail === 'string') {
          errorMessage = data.detail;
        } else if (typeof data.detail === 'object' && data.detail.msg) {
          errorMessage = data.detail.msg;
        } else if (data.message) {
          errorMessage = data.message;
        }
      }
      
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const handleTogglePasswordVisibility = () => {
    setShowPassword(!showPassword);
  };

  return (
    <>
      <Helmet>
        <title>Login - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="sm">
        <Box
          sx={{
            mt: 8,
            mb: 4,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
          }}
        >
          <Paper elevation={3} sx={{ p: 4, width: '100%', borderRadius: 2 }}>
            <Box sx={{ textAlign: 'center', mb: 3 }}>
              <LoginIcon sx={{ fontSize: 48, color: 'primary.main', mb: 1 }} />
              <Typography variant="h4" component="h1" gutterBottom>
                Depression Analysis CRM
              </Typography>
              <Typography variant="body1" color="textSecondary">
                Clinical Research Platform
              </Typography>
            </Box>

            <Typography variant="h5" align="center" gutterBottom sx={{ mt: 2 }}>
              Sign In
            </Typography>

            {error && (
              <Alert severity="error" sx={{ mt: 2, mb: 2 }}>
                {error}
              </Alert>
            )}

            <Box component="form" onSubmit={handleSubmit} sx={{ mt: 3 }}>
              <TextField
                label="Email Address"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                fullWidth
                margin="normal"
                autoComplete="email"
                autoFocus
                disabled={loading}
                error={!!error && !validateEmail(email) && email.length > 0}
                helperText={
                  error && !validateEmail(email) && email.length > 0
                    ? 'Please enter a valid email'
                    : ''
                }
              />

              <TextField
                label="Password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                fullWidth
                margin="normal"
                autoComplete="current-password"
                disabled={loading}
                error={!!error && password.length > 0 && password.length < 8}
                helperText={
                  error && password.length > 0 && password.length < 8
                    ? 'Password must be at least 8 characters'
                    : ''
                }
                InputProps={{
                  endAdornment: (
                    <InputAdornment position="end">
                      <IconButton
                        onClick={handleTogglePasswordVisibility}
                        edge="end"
                        disabled={loading}
                      >
                        {showPassword ? <VisibilityOff /> : <Visibility />}
                      </IconButton>
                    </InputAdornment>
                  ),
                }}
              />

              <Button
                type="submit"
                variant="contained"
                fullWidth
                size="large"
                disabled={loading}
                sx={{ mt: 3, mb: 2, py: 1.5 }}
                startIcon={loading ? <CircularProgress size={20} /> : <LoginIcon />}
              >
                {loading ? 'Signing in...' : 'Sign In'}
              </Button>

              <Box sx={{ mt: 2, textAlign: 'center' }}>
                <Link
                  component={RouterLink}
                  to="/register"
                  underline="hover"
                  sx={{ display: 'block', mb: 1 }}
                >
                  Don't have an account? Register
                </Link>
                <Link
                  component={RouterLink}
                  to="/forgot-password"
                  underline="hover"
                  color="textSecondary"
                  sx={{ fontSize: '0.875rem' }}
                >
                  Forgot password?
                </Link>
              </Box>
            </Box>
          </Paper>

          <Typography variant="body2" color="textSecondary" align="center" sx={{ mt: 3 }}>
            For authorized clinical research personnel only
          </Typography>
        </Box>
      </Container>
    </>
  );
};

export default LoginPage;
