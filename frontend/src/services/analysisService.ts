/**
 * Analysis Service
 */

import apiService from './api';
import { TextAnalysis, VoiceAnalysis, TextAnalysisRequest, VoiceAnalysisRequest } from '@/types';

class AnalysisService {
  async createTextAnalysis(data: TextAnalysisRequest): Promise<TextAnalysis> {
    // Convert camelCase to snake_case for backend
    const backendData = {
      patient_id: data.patientId,
      text: data.text
    };
    const response: any = await apiService.post('/analyses/text', backendData);
    
    // Convert snake_case response to camelCase
    return {
      id: response.id,
      patientId: response.patient_id,
      inputText: response.text || response.input_text,
      depressionScore: response.depression_score,
      severityLevel: response.severity_level,
      confidenceScore: response.severity_confidence || response.confidence_score,
      featureImportance: response.feature_importance,
      modelVersion: response.model_version,
      createdAt: response.analysis_timestamp || response.created_at
    };
  }

  async createVoiceAnalysis(data: VoiceAnalysisRequest): Promise<VoiceAnalysis> {
    const formData = new FormData();
    formData.append('patient_id', data.patientId);
    formData.append('audio_file', data.audioFile);

    const response: any = await apiService.post('/analyses/voice', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    
    // Convert snake_case response to camelCase
    return {
      id: response.id,
      patientId: response.patient_id,
      durationSeconds: response.duration_seconds,
      depressionScore: response.depression_score,
      severityLevel: response.severity_level,
      confidenceScore: response.severity_confidence || response.confidence_score,
      modelVersion: response.model_version,
      spectrogramPath: response.spectrogram_path,
      createdAt: response.analysis_timestamp || response.created_at
    };
  }

  async getTextAnalysis(id: string): Promise<TextAnalysis> {
    return apiService.get<TextAnalysis>(`/analyses/text/${id}`);
  }

  async getVoiceAnalysis(id: string): Promise<VoiceAnalysis> {
    return apiService.get<VoiceAnalysis>(`/analyses/voice/${id}`);
  }
}

export const analysisService = new AnalysisService();
export default analysisService;
