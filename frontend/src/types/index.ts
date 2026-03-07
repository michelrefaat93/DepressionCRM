/**
 * Type definitions for Depression Analysis CRM Frontend
 */

// User types
export interface User {
  id: string;
  email: string;
  firstName: string;
  lastName: string;
  role: 'admin' | 'doctor' | 'researcher';
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface AuthTokens {
  accessToken: string;
  refreshToken: string;
  tokenType: string;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface RegisterData {
  email: string;
  password: string;
  firstName: string;
  lastName: string;
  role: 'doctor' | 'researcher';
}

// Patient types
export interface Patient {
  id: string;
  fullName: string;
  age: number;
  dateOfBirth: string;
  maritalStatus: 'single' | 'married' | 'divorced';
  employmentStatus: 'student' | 'employee' | 'unemployed' | 'other';
  createdAt: string;
  updatedAt: string;
  analysisCount?: number;
}

export interface PatientCreate {
  fullName: string;
  age: number;
  dateOfBirth: string;
  maritalStatus: 'single' | 'married' | 'divorced';
  employmentStatus: 'student' | 'employee' | 'unemployed' | 'other';
}

export interface PatientUpdate extends Partial<PatientCreate> {}

// Analysis types
export interface TextAnalysis {
  id: string;
  patientId: string;
  inputText: string;
  depressionScore: number;
  severityLevel: 'normal' | 'mild' | 'moderate' | 'severe';
  confidenceScore?: number;
  featureImportance?: Record<string, number>;
  modelVersion: string;
  createdAt: string;
}

export interface VoiceAnalysis {
  id: string;
  patientId: string;
  durationSeconds: number;
  depressionScore: number;
  severityLevel: 'normal' | 'mild' | 'moderate' | 'severe';
  confidenceScore?: number;
  modelVersion: string;
  spectrogramPath?: string;
  createdAt: string;
}

export interface TextAnalysisRequest {
  patientId: string;
  text: string;
}

export interface VoiceAnalysisRequest {
  patientId: string;
  audioFile: File;
}

// Report types
export interface Report {
  id: string;
  patientId: string;
  reportType: 'pdf' | 'csv';
  generatedAt: string;
  downloadUrl: string;
}

export interface ReportRequest {
  patientId: string;
  reportType: 'pdf' | 'csv';
  includeHistory: boolean;
  anonymize: boolean;
}

// Dashboard types
export interface DashboardStats {
  totalPatients: number;
  totalAnalyses: number;
  averageDepressionScore: number;
  recentAnalyses: (TextAnalysis | VoiceAnalysis)[];
}

// API Response types
export interface ApiResponse<T> {
  data: T;
  message?: string;
  success: boolean;
}

export interface ApiError {
  detail: string;
  status: number;
}

export interface PaginatedResponse<T> {
  patients?: T[];  // For patient endpoints
  items?: T[];     // For other endpoints
  total?: number;
  totalCount?: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

// Form types
export interface FormErrors {
  [key: string]: string;
}

// Chart data types
export interface ChartDataPoint {
  date: string;
  score: number;
  severity: string;
}

export interface TrendData {
  labels: string[];
  datasets: {
    label: string;
    data: number[];
    borderColor: string;
    backgroundColor: string;
  }[];
}
