import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Container,
  Typography,
  Paper,
  TextField,
  Button,
  Box,
  Alert,
  CircularProgress,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  LinearProgress,
  Chip,
} from '@mui/material';
import { Send as SendIcon } from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import MainLayout from '@/components/Layout/MainLayout';
import { analysisService } from '@/services/analysisService';
import { patientService } from '@/services/patientService';
import { Patient, TextAnalysis } from '@/types';

const MIN_WORDS = 20;
const MAX_WORDS = 150;

const TextAnalysisPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const preselectedPatientId = searchParams.get('patientId');

  const [patients, setPatients] = useState<Patient[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>(preselectedPatientId || '');
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadingPatients, setLoadingPatients] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TextAnalysis | null>(null);

  useEffect(() => {
    loadPatients();
  }, []);

  const loadPatients = async () => {
    try {
      setLoadingPatients(true);
      const response = await patientService.getPatients(1, 1000);
      console.log('=== PATIENT LOADING DEBUG ===');
      console.log('Raw response:', response);
      console.log('Patients array:', response.patients);
      console.log('Number of patients:', response.patients?.length || 0);
      if (response.patients && response.patients.length > 0) {
        console.log('First patient:', response.patients[0]);
        console.log('First patient fullName:', response.patients[0].fullName);
      }
      setPatients(response.patients || []);
      console.log('Patients state set to:', response.patients || []);
    } catch (err: any) {
      console.error('Error loading patients:', err);
      setError('Failed to load patients');
    } finally {
      setLoadingPatients(false);
    }
  };

  const countWords = (text: string): number => {
    return text.trim().split(/\s+/).filter(word => word.length > 0).length;
  };

  const wordCount = countWords(text);
  const isValidWordCount = wordCount >= MIN_WORDS && wordCount <= MAX_WORDS;
  const canSubmit = selectedPatientId && text.trim() && isValidWordCount && !loading;

  const getWordCountColor = () => {
    if (wordCount < MIN_WORDS) return 'error';
    if (wordCount > MAX_WORDS) return 'error';
    if (wordCount >= MIN_WORDS && wordCount <= MAX_WORDS * 0.8) return 'success';
    return 'warning';
  };

  const getWordCountProgress = () => {
    return Math.min((wordCount / MAX_WORDS) * 100, 100);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;

    try {
      setLoading(true);
      setError(null);
      setResult(null);

      const analysis = await analysisService.createTextAnalysis({
        patientId: selectedPatientId,
        text: text.trim(),
      });

      setResult(analysis);
      setText('');
    } catch (err: any) {
      console.error('Text analysis error:', err);
      let errorMessage = 'Failed to perform text analysis';
      
      if (err.response?.data?.detail) {
        const detail = err.response.data.detail;
        // Handle validation errors (array of error objects)
        if (Array.isArray(detail)) {
          errorMessage = detail.map((e: any) => e.msg || JSON.stringify(e)).join(', ');
        } else if (typeof detail === 'string') {
          errorMessage = detail;
        } else {
          errorMessage = JSON.stringify(detail);
        }
      }
      
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const getSeverityColor = (severity: string) => {
    switch (severity.toLowerCase()) {
      case 'normal':
        return 'success';
      case 'mild':
        return 'info';
      case 'moderate':
        return 'warning';
      case 'severe':
        return 'error';
      default:
        return 'default';
    }
  };

  return (
    <MainLayout>
      <Helmet>
        <title>Text Analysis - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="md" sx={{ mt: 4, mb: 4 }}>
        <Typography variant="h4" component="h1" gutterBottom>
          Text Analysis
        </Typography>
        <Typography variant="body1" color="text.secondary" paragraph>
          Enter text from the patient (20-150 words) to analyze depression indicators.
        </Typography>

        {error && (
          <Alert severity="error" sx={{ mb: 3 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        {result && (
          <Paper sx={{ p: 3, mb: 3, bgcolor: 'success.light' }}>
            <Typography variant="h6" gutterBottom>
              Analysis Complete
            </Typography>
            <Box sx={{ mb: 2 }}>
              <Typography variant="body2" color="text.secondary">
                Depression Score
              </Typography>
              <Typography variant="h4">{result.depressionScore.toFixed(1)}</Typography>
            </Box>
            <Box sx={{ mb: 2 }}>
              <Typography variant="body2" color="text.secondary">
                Severity Level
              </Typography>
              <Chip
                label={result.severityLevel}
                color={getSeverityColor(result.severityLevel) as any}
                sx={{ textTransform: 'capitalize', mt: 1 }}
              />
            </Box>
            {result.confidenceScore && (
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Confidence
                </Typography>
                <Typography variant="body1">{(result.confidenceScore * 100).toFixed(1)}%</Typography>
              </Box>
            )}
            <Box sx={{ mt: 3 }}>
              <Button
                variant="contained"
                onClick={() => navigate(`/analyses/text/${result.id}`)}
                sx={{ mr: 1 }}
              >
                View Details
              </Button>
              <Button
                variant="outlined"
                onClick={() => {
                  setResult(null);
                  setSelectedPatientId(preselectedPatientId || '');
                }}
              >
                New Analysis
              </Button>
            </Box>
          </Paper>
        )}

        <Paper sx={{ p: 3 }}>
          <form onSubmit={handleSubmit}>
            <FormControl fullWidth sx={{ mb: 3 }}>
              <InputLabel>Select Patient</InputLabel>
              <Select
                value={selectedPatientId}
                onChange={(e) => setSelectedPatientId(e.target.value)}
                label="Select Patient"
                disabled={loadingPatients || !!result}
              >
                {patients.map((patient) => (
                  <MenuItem key={patient.id} value={patient.id}>
                    {patient.fullName} (Age: {patient.age})
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <TextField
              fullWidth
              multiline
              rows={8}
              label="Patient Text"
              placeholder="Enter text from the patient here (20-150 words)..."
              value={text}
              onChange={(e) => setText(e.target.value)}
              disabled={loading || !!result}
              error={text.length > 0 && !isValidWordCount}
              helperText={
                text.length > 0 && !isValidWordCount
                  ? wordCount < MIN_WORDS
                    ? `Too short. Need at least ${MIN_WORDS} words.`
                    : `Too long. Maximum ${MAX_WORDS} words allowed.`
                  : ' '
              }
              sx={{ mb: 2 }}
            />

            <Box sx={{ mb: 3 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                <Typography variant="body2" color="text.secondary">
                  Word Count: {wordCount} / {MAX_WORDS}
                </Typography>
                <Typography
                  variant="body2"
                  color={
                    isValidWordCount
                      ? 'success.main'
                      : wordCount === 0
                      ? 'text.secondary'
                      : 'error.main'
                  }
                >
                  {wordCount === 0
                    ? `Minimum ${MIN_WORDS} words required`
                    : isValidWordCount
                    ? 'Valid length'
                    : wordCount < MIN_WORDS
                    ? `${MIN_WORDS - wordCount} more words needed`
                    : `${wordCount - MAX_WORDS} words over limit`}
                </Typography>
              </Box>
              <LinearProgress
                variant="determinate"
                value={getWordCountProgress()}
                color={getWordCountColor()}
                sx={{ height: 8, borderRadius: 1 }}
              />
            </Box>

            <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
              <Button
                variant="outlined"
                onClick={() => navigate('/patients')}
                disabled={loading}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="contained"
                startIcon={loading ? <CircularProgress size={20} /> : <SendIcon />}
                disabled={!canSubmit}
              >
                {loading ? 'Analyzing...' : 'Analyze Text'}
              </Button>
            </Box>
          </form>
        </Paper>
      </Container>
    </MainLayout>
  );
};

export default TextAnalysisPage;
