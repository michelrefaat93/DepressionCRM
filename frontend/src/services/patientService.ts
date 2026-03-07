/**
 * Patient Service
 */

import apiService from './api';
import { Patient, PatientCreate, PatientUpdate, PaginatedResponse, TextAnalysis, VoiceAnalysis } from '@/types';

// Helper function to convert snake_case to camelCase
function toCamelCase(obj: any): any {
  if (Array.isArray(obj)) {
    return obj.map(toCamelCase);
  } else if (obj !== null && typeof obj === 'object') {
    return Object.keys(obj).reduce((result: any, key: string) => {
      const camelKey = key.replace(/_([a-z])/g, (_, letter) => letter.toUpperCase());
      result[camelKey] = toCamelCase(obj[key]);
      return result;
    }, {});
  }
  return obj;
}

// Helper function to convert camelCase to snake_case
function toSnakeCase(obj: any): any {
  if (Array.isArray(obj)) {
    return obj.map(toSnakeCase);
  } else if (obj !== null && typeof obj === 'object') {
    return Object.keys(obj).reduce((result: any, key: string) => {
      const snakeKey = key.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`);
      result[snakeKey] = toSnakeCase(obj[key]);
      return result;
    }, {});
  }
  return obj;
}

class PatientService {
  async getPatients(page: number = 1, pageSize: number = 10): Promise<PaginatedResponse<Patient>> {
    try {
      const response = await apiService.get<any>(`/patients?page=${page}&page_size=${pageSize}`);
      console.log('Raw API response:', response);
      const camelCased = toCamelCase(response);
      console.log('CamelCased response:', camelCased);
      return camelCased;
    } catch (error) {
      console.error('Error in getPatients:', error);
      throw error;
    }
  }

  async getPatient(id: string): Promise<Patient> {
    const response = await apiService.get<any>(`/patients/${id}`);
    return toCamelCase(response);
  }

  async createPatient(data: PatientCreate): Promise<Patient> {
    const backendData = toSnakeCase(data);
    const response = await apiService.post<any>('/patients', backendData);
    return toCamelCase(response);
  }

  async updatePatient(id: string, data: PatientUpdate): Promise<Patient> {
    const backendData = toSnakeCase(data);
    const response = await apiService.put<any>(`/patients/${id}`, backendData);
    return toCamelCase(response);
  }

  async deletePatient(id: string): Promise<void> {
    return apiService.delete<void>(`/patients/${id}`);
  }

  async getPatientAnalyses(id: string): Promise<{ textAnalyses: TextAnalysis[]; voiceAnalyses: VoiceAnalysis[] }> {
    const response = await apiService.get<any>(`/patients/${id}/analyses`);
    return toCamelCase(response);
  }

  async searchPatients(query: string): Promise<Patient[]> {
    const response = await apiService.get<any>(`/patients/search?q=${encodeURIComponent(query)}`);
    return toCamelCase(response);
  }
}

export const patientService = new PatientService();
export default patientService;
