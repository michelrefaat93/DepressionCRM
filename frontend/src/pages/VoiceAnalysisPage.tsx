import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Container,
  Typography,
  Paper,
  Button,
  Box,
  Alert,
  CircularProgress,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  LinearProgress,
} from '@mui/material';
import {
  Mic as MicIcon,
  Stop as StopIcon,
  PlayArrow as PlayIcon,
  Send as SendIcon,
  Delete as DeleteIcon,
} from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import MainLayout from '@/components/Layout/MainLayout';
import { analysisService } from '@/services/analysisService';
import { patientService } from '@/services/patientService';
import { Patient, VoiceAnalysis } from '@/types';

const MIN_DURATION = 5;
const MAX_DURATION = 30;

const VoiceAnalysisPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const preselectedPatientId = searchParams.get('patientId');

  const [patients, setPatients] = useState<Patient[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>(preselectedPatientId || '');
  const [loading, setLoading] = useState(false);
  const [loadingPatients, setLoadingPatients] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<VoiceAnalysis | null>(null);

  const [isRecording, setIsRecording] = useState(false);
  const [recordingDuration, setRecordingDuration] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<NodeJS.Timeout | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    loadPatients();
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, []);

  const loadPatients = async () => {
    try {
      setLoadingPatients(true);
      const response = await patientService.getPatients(1, 1000);
      console.log('=== VOICE ANALYSIS - PATIENT LOADING DEBUG ===');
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

  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = () => {
        const blob = new Blob(audioChunksRef.current, { type: 'audio/wav' });
        setAudioBlob(blob);
        const url = URL.createObjectURL(blob);
        setAudioUrl(url);
        stream.getTracks().forEach(track => track.stop());
      };

      mediaRecorder.start();
      setIsRecording(true);
      setRecordingDuration(0);

      timerRef.current = setInterval(() => {
        setRecordingDuration((prev) => {
          const newDuration = prev + 1;
          if (newDuration >= MAX_DURATION) {
            stopRecording();
          }
          return newDuration;
        });
      }, 1000);
    } catch (err) {
      setError('Failed to access microphone. Please grant permission.');
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    }
  };

  const playAudio = () => {
    if (audioUrl && audioRef.current) {
      audioRef.current.play();
      setIsPlaying(true);
    }
  };

  const deleteRecording = () => {
    if (audioUrl) {
      URL.revokeObjectURL(audioUrl);
    }
    setAudioBlob(null);
    setAudioUrl(null);
    setRecordingDuration(0);
    setIsPlaying(false);
  };

  const handleSubmit = async () => {
    if (!audioBlob || !selectedPatientId) return;

    try {
      setLoading(true);
      setError(null);
      setResult(null);

      const file = new File([audioBlob], 'recording.wav', { type: 'audio/wav' });
      const analysis = await analysisService.createVoiceAnalysis({
        patientId: selectedPatientId,
        audioFile: file,
      });

      setResult(analysis);
      deleteRecording();
    } catch (err: any) {
      console.error('Voice analysis error:', err);
      let errorMessage = 'Failed to perform voice analysis';
      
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

  const formatDuration = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const isValidDuration = recordingDuration >= MIN_DURATION && recordingDuration <= MAX_DURATION;
  const canSubmit = selectedPatientId && audioBlob && isValidDuration && !loading;

  const getDurationColor = () => {
    if (recordingDuration < MIN_DURATION) return 'error';
    if (recordingDuration > MAX_DURATION * 0.8) return 'warning';
    return 'success';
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
        <title>Voice Analysis - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="md" sx={{ mt: 4, mb: 4 }}>
        <Typography variant="h4" component="h1" gutterBottom>
          Voice Analysis
        </Typography>
        <Typography variant="body1" color="text.secondary" paragraph>
          Record patient's voice (5-30 seconds) to analyze depression indicators from speech patterns.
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
            <Box sx={{ mb: 2 }}>
              <Typography variant="body2" color="text.secondary">
                Recording Duration
              </Typography>
              <Typography variant="body1">{result.durationSeconds} seconds</Typography>
            </Box>
            <Box sx={{ mt: 3 }}>
              <Button
                variant="contained"
                onClick={() => navigate(`/analyses/voice/${result.id}`)}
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
          <FormControl fullWidth sx={{ mb: 3 }}>
            <InputLabel>Select Patient</InputLabel>
            <Select
              value={selectedPatientId}
              onChange={(e) => setSelectedPatientId(e.target.value)}
              label="Select Patient"
              disabled={loadingPatients || isRecording || !!result}
            >
              {patients.map((patient) => (
                <MenuItem key={patient.id} value={patient.id}>
                  {patient.fullName} (Age: {patient.age})
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <Box sx={{ textAlign: 'center', mb: 3 }}>
            <Box
              sx={{
                width: 200,
                height: 200,
                borderRadius: '50%',
                bgcolor: isRecording ? 'error.light' : 'primary.light',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                margin: '0 auto',
                mb: 2,
                animation: isRecording ? 'pulse 1.5s ease-in-out infinite' : 'none',
                '@keyframes pulse': {
                  '0%': { transform: 'scale(1)', opacity: 1 },
                  '50%': { transform: 'scale(1.05)', opacity: 0.8 },
                  '100%': { transform: 'scale(1)', opacity: 1 },
                },
              }}
            >
              <Typography variant="h3" color="white">
                {formatDuration(recordingDuration)}
              </Typography>
            </Box>

            {isRecording && (
              <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                Recording... {recordingDuration < MIN_DURATION && `(${MIN_DURATION - recordingDuration}s until minimum)`}
              </Typography>
            )}

            {!isRecording && !audioBlob && (
              <Button
                variant="contained"
                size="large"
                startIcon={<MicIcon />}
                onClick={startRecording}
                disabled={!selectedPatientId || !!result}
              >
                Start Recording
              </Button>
            )}

            {isRecording && (
              <Button
                variant="contained"
                size="large"
                color="error"
                startIcon={<StopIcon />}
                onClick={stopRecording}
              >
                Stop Recording
              </Button>
            )}
          </Box>

          {!isRecording && recordingDuration > 0 && (
            <Box sx={{ mb: 3 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                <Typography variant="body2" color="text.secondary">
                  Duration: {formatDuration(recordingDuration)} / {formatDuration(MAX_DURATION)}
                </Typography>
                <Typography
                  variant="body2"
                  color={
                    isValidDuration
                      ? 'success.main'
                      : recordingDuration < MIN_DURATION
                      ? 'error.main'
                      : 'error.main'
                  }
                >
                  {isValidDuration
                    ? 'Valid duration'
                    : recordingDuration < MIN_DURATION
                    ? `Too short (minimum ${MIN_DURATION}s)`
                    : `Too long (maximum ${MAX_DURATION}s)`}
                </Typography>
              </Box>
              <LinearProgress
                variant="determinate"
                value={(recordingDuration / MAX_DURATION) * 100}
                color={getDurationColor()}
                sx={{ height: 8, borderRadius: 1 }}
              />
            </Box>
          )}

          {audioBlob && (
            <Box sx={{ mb: 3 }}>
              <audio
                ref={audioRef}
                src={audioUrl || ''}
                onEnded={() => setIsPlaying(false)}
                style={{ display: 'none' }}
              />
              <Box sx={{ display: 'flex', justifyContent: 'center', gap: 2 }}>
                <Button
                  variant="outlined"
                  startIcon={<PlayIcon />}
                  onClick={playAudio}
                  disabled={isPlaying}
                >
                  Play Recording
                </Button>
                <Button
                  variant="outlined"
                  color="error"
                  startIcon={<DeleteIcon />}
                  onClick={deleteRecording}
                  disabled={loading}
                >
                  Delete
                </Button>
              </Box>
            </Box>
          )}

          <Box sx={{ display: 'flex', justifyContent: 'space-between', mt: 3 }}>
            <Button
              variant="outlined"
              onClick={() => navigate('/patients')}
              disabled={loading || isRecording}
            >
              Cancel
            </Button>
            <Button
              variant="contained"
              startIcon={loading ? <CircularProgress size={20} /> : <SendIcon />}
              onClick={handleSubmit}
              disabled={!canSubmit}
            >
              {loading ? 'Analyzing...' : 'Analyze Voice'}
            </Button>
          </Box>
        </Paper>
      </Container>
    </MainLayout>
  );
};

export default VoiceAnalysisPage;
