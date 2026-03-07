import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Container,
  Typography,
  Paper,
  Box,
  Button,
  Chip,
  CircularProgress,
  Alert,
  Divider,
  Grid,
  Card,
  CardContent,
} from '@mui/material';
import { ArrowBack as ArrowBackIcon, GraphicEq as GraphicEqIcon } from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import MainLayout from '@/components/Layout/MainLayout';
import { analysisService } from '@/services/analysisService';
import { VoiceAnalysis } from '@/types';

const VoiceAnalysisDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<VoiceAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (id) {
      loadAnalysis();
    }
  }, [id]);

  const loadAnalysis = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await analysisService.getVoiceAnalysis(id!);
      setAnalysis(data);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load analysis');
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

  const formatDuration = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  if (loading) {
    return (
      <MainLayout>
        <Container sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '60vh' }}>
          <CircularProgress />
        </Container>
      </MainLayout>
    );
  }

  if (error || !analysis) {
    return (
      <MainLayout>
        <Container sx={{ mt: 4 }}>
          <Alert severity="error">{error || 'Analysis not found'}</Alert>
          <Button onClick={() => navigate(-1)} sx={{ mt: 2 }}>
            Go Back
          </Button>
        </Container>
      </MainLayout>
    );
  }

  return (
    <MainLayout>
      <Helmet>
        <title>Voice Analysis Details - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="lg" sx={{ mt: 4, mb: 4 }}>
        <Button startIcon={<ArrowBackIcon />} onClick={() => navigate(-1)} sx={{ mb: 3 }}>
          Back
        </Button>

        <Typography variant="h4" component="h1" gutterBottom>
          Voice Analysis Details
        </Typography>

        <Grid container spacing={3}>
          {/* Analysis Results */}
          <Grid item xs={12} md={4}>
            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom>
                  Depression Score
                </Typography>
                <Typography variant="h2" color="primary" gutterBottom>
                  {analysis.depressionScore.toFixed(1)}
                </Typography>
                <Divider sx={{ my: 2 }} />
                <Box sx={{ mb: 2 }}>
                  <Typography variant="body2" color="text.secondary">
                    Severity Level
                  </Typography>
                  <Chip
                    label={analysis.severityLevel}
                    color={getSeverityColor(analysis.severityLevel) as any}
                    sx={{ textTransform: 'capitalize', mt: 1 }}
                  />
                </Box>
                {analysis.confidenceScore && (
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="body2" color="text.secondary">
                      Confidence Score
                    </Typography>
                    <Typography variant="h6">{(analysis.confidenceScore * 100).toFixed(1)}%</Typography>
                  </Box>
                )}
                <Box sx={{ mb: 2 }}>
                  <Typography variant="body2" color="text.secondary">
                    Recording Duration
                  </Typography>
                  <Typography variant="h6">{formatDuration(analysis.durationSeconds)}</Typography>
                </Box>
                <Box sx={{ mb: 2 }}>
                  <Typography variant="body2" color="text.secondary">
                    Model Version
                  </Typography>
                  <Typography variant="body1">{analysis.modelVersion}</Typography>
                </Box>
                <Box>
                  <Typography variant="body2" color="text.secondary">
                    Analysis Date
                  </Typography>
                  <Typography variant="body1">
                    {new Date(analysis.createdAt).toLocaleString()}
                  </Typography>
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* Audio Information and Spectrogram */}
          <Grid item xs={12} md={8}>
            <Paper sx={{ p: 3, mb: 3 }}>
              <Typography variant="h6" gutterBottom>
                <GraphicEqIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Audio Analysis
              </Typography>
              <Divider sx={{ mb: 2 }} />
              <Grid container spacing={2}>
                <Grid item xs={6}>
                  <Box>
                    <Typography variant="body2" color="text.secondary">
                      Duration
                    </Typography>
                    <Typography variant="h6">{analysis.durationSeconds} seconds</Typography>
                  </Box>
                </Grid>
                <Grid item xs={6}>
                  <Box>
                    <Typography variant="body2" color="text.secondary">
                      Sample Rate
                    </Typography>
                    <Typography variant="h6">16 kHz</Typography>
                  </Box>
                </Grid>
              </Grid>
            </Paper>

            {/* Spectrogram Visualization */}
            {analysis.spectrogramPath && (
              <Paper sx={{ p: 3, mb: 3 }}>
                <Typography variant="h6" gutterBottom>
                  Spectrogram Visualization
                </Typography>
                <Divider sx={{ mb: 2 }} />
                <Typography variant="body2" color="text.secondary" paragraph>
                  Visual representation of the audio frequency content over time.
                </Typography>
                <Box
                  sx={{
                    width: '100%',
                    height: 300,
                    bgcolor: 'grey.100',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    borderRadius: 1,
                  }}
                >
                  <img
                    src={analysis.spectrogramPath}
                    alt="Spectrogram"
                    style={{ maxWidth: '100%', maxHeight: '100%' }}
                    onError={(e) => {
                      (e.target as HTMLImageElement).style.display = 'none';
                    }}
                  />
                  <Typography variant="body2" color="text.secondary">
                    Spectrogram visualization
                  </Typography>
                </Box>
              </Paper>
            )}

            {/* Acoustic Features */}
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                Acoustic Features Analyzed
              </Typography>
              <Divider sx={{ mb: 2 }} />
              <Typography variant="body2" color="text.secondary" paragraph>
                The analysis examined various acoustic features including:
              </Typography>
              <Grid container spacing={2}>
                <Grid item xs={6}>
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="body2" fontWeight="bold">
                      MFCC Features
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      13 coefficients + deltas
                    </Typography>
                  </Box>
                </Grid>
                <Grid item xs={6}>
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="body2" fontWeight="bold">
                      Pitch Analysis
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      Fundamental frequency patterns
                    </Typography>
                  </Box>
                </Grid>
                <Grid item xs={6}>
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="body2" fontWeight="bold">
                      Energy Levels
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      Speech intensity variations
                    </Typography>
                  </Box>
                </Grid>
                <Grid item xs={6}>
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="body2" fontWeight="bold">
                      Temporal Patterns
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      Speech rate and pauses
                    </Typography>
                  </Box>
                </Grid>
              </Grid>
            </Paper>
          </Grid>

          {/* Actions */}
          <Grid item xs={12}>
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                Actions
              </Typography>
              <Divider sx={{ mb: 2 }} />
              <Box sx={{ display: 'flex', gap: 2 }}>
                <Button
                  variant="contained"
                  onClick={() => navigate(`/patients/${analysis.patientId}`)}
                >
                  View Patient
                </Button>
                <Button
                  variant="outlined"
                  onClick={() => navigate(`/analyses/voice/new?patientId=${analysis.patientId}`)}
                >
                  New Analysis for This Patient
                </Button>
              </Box>
            </Paper>
          </Grid>
        </Grid>
      </Container>
    </MainLayout>
  );
};

export default VoiceAnalysisDetailPage;
