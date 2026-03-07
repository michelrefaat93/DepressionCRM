/**
 * Application Routes Configuration
 */

import React, { Suspense, lazy } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { CircularProgress, Box } from '@mui/material';
import { useAuth } from '@/contexts/AuthContext';

// Lazy load pages for code splitting
const LoginPage = lazy(() => import('@/pages/LoginPage'));
const RegisterPage = lazy(() => import('@/pages/RegisterPage'));
const DashboardPage = lazy(() => import('@/pages/DashboardPage'));
const PatientsPage = lazy(() => import('@/pages/PatientsPage'));
const PatientDetailPage = lazy(() => import('@/pages/PatientDetailPage'));
const TextAnalysisPage = lazy(() => import('@/pages/TextAnalysisPage'));
const TextAnalysisDetailPage = lazy(() => import('@/pages/TextAnalysisDetailPage'));
const VoiceAnalysisPage = lazy(() => import('@/pages/VoiceAnalysisPage'));
const VoiceAnalysisDetailPage = lazy(() => import('@/pages/VoiceAnalysisDetailPage'));
const ReportsPage = lazy(() => import('@/pages/ReportsPage'));
const ProfilePage = lazy(() => import('@/pages/ProfilePage'));
const NotFoundPage = lazy(() => import('@/pages/NotFoundPage'));

// Loading component
const LoadingFallback = () => (
  <Box
    display="flex"
    justifyContent="center"
    alignItems="center"
    minHeight="100vh"
  >
    <CircularProgress />
  </Box>
);

// Protected Route wrapper
interface ProtectedRouteProps {
  children: React.ReactElement;
  requiredRole?: string | string[];
}

const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children, requiredRole }) => {
  const { isAuthenticated, hasRole, loading } = useAuth();

  if (loading) {
    return <LoadingFallback />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (requiredRole && !hasRole(requiredRole)) {
    return <Navigate to="/dashboard" replace />;
  }

  return children;
};

// Public Route wrapper (redirect to dashboard if already authenticated)
interface PublicRouteProps {
  children: React.ReactElement;
}

const PublicRoute: React.FC<PublicRouteProps> = ({ children }) => {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return <LoadingFallback />;
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  return children;
};

// Main Routes Component
export const AppRoutes: React.FC = () => {
  return (
    <Suspense fallback={<LoadingFallback />}>
      <Routes>
        {/* Public Routes */}
        <Route
          path="/login"
          element={
            <PublicRoute>
              <LoginPage />
            </PublicRoute>
          }
        />
        <Route
          path="/register"
          element={
            <PublicRoute>
              <RegisterPage />
            </PublicRoute>
          }
        />

        {/* Protected Routes */}
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <DashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/patients"
          element={
            <ProtectedRoute>
              <PatientsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/patients/:id"
          element={
            <ProtectedRoute>
              <PatientDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/text-analysis"
          element={
            <ProtectedRoute requiredRole={['admin', 'doctor', 'researcher']}>
              <TextAnalysisPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analyses/text/new"
          element={
            <ProtectedRoute requiredRole={['admin', 'doctor', 'researcher']}>
              <TextAnalysisPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analyses/text/:id"
          element={
            <ProtectedRoute>
              <TextAnalysisDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/voice-analysis"
          element={
            <ProtectedRoute requiredRole={['admin', 'doctor', 'researcher']}>
              <VoiceAnalysisPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analyses/voice/new"
          element={
            <ProtectedRoute requiredRole={['admin', 'doctor', 'researcher']}>
              <VoiceAnalysisPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analyses/voice/:id"
          element={
            <ProtectedRoute>
              <VoiceAnalysisDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analyses/new"
          element={
            <ProtectedRoute requiredRole={['doctor', 'researcher']}>
              <TextAnalysisPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/reports"
          element={
            <ProtectedRoute>
              <ReportsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/profile"
          element={
            <ProtectedRoute>
              <ProfilePage />
            </ProtectedRoute>
          }
        />

        {/* Default Routes */}
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
};

export default AppRoutes;
