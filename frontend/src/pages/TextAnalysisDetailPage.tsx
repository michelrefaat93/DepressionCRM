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
import { ArrowBack as ArrowBackIcon } from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import { Bar } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js';
import MainLayout from '@/components/Layout/MainLayout';
import { analysisService } from '@/services/analysisService';
import { TextAnalysis } from '@/types';

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const TextAnalysisDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<TextAnalysis | null>(null);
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
      const data = await analysisService.getTextAnalysis(id!);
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

  const getFeatureImportanceChart = () => {
    if (!analysis?.featureImportance) return null;

    const features = Object.entries(analysis.featureImportance)
      .sort(([, a], [, b]) => b - a)
      .slice(0, 10);

    return {
      labels: features.map(([name]) => name),
      datasets: [
        {
          label: 'Feature Importance',
          data: features.map(([, value]) => value),
          backgroundColor: 'rgba(75, 192, 192, 0.6)',
          borderColor: 'rgba(75, 192, 192, 1)',
          borderWidth: 1,
        },
      ],
    };
  };

  const chartOptions = {
    responsive: true,
    plugins: {
      legend: {
        display: false,
      },
      title: {
        display: true,
        text: 'Top 10 Important Features',
      },
    },
    scales: {
      y: {
        beginAtZero: true,
        title: {
          display: true,
          text: 'Importance Score',
        },
      },
    },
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
        <title>Text Analysis Details - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="lg" sx={{ mt: 4, mb: 4 }}>
        <Button startIcon={<ArrowBackIcon />} onClick={() => navigate(-1)} sx={{ mb: 3 }}>
          Back
        </Button>

        <Typography variant="h4" component="h1" gutterBottom>
          Text Analysis Details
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

          {/* Input Text */}
          <Grid item xs={12} md={8}>
            <Paper sx={{ p: 3, mb: 3 }}>
              <Typography variant="h6" gutterBottom>
                Input Text
              </Typography>
              <Divider sx={{ mb: 2 }} />
              <Typography variant="body1" sx={{ whiteSpace: 'pre-wrap' }}>
                {analysis.inputText}
              </Typography>
              <Box sx={{ mt: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Word Count: {analysis.inputText.trim().split(/\s+/).length}
                </Typography>
              </Box>
            </Paper>

            {/* Feature Importance */}
            {analysis.featureImportance && Object.keys(analysis.featureImportance).length > 0 && (
              <Paper sx={{ p: 3 }}>
                <Typography variant="h6" gutterBottom>
                  Feature Importance Analysis
                </Typography>
                <Divider sx={{ mb: 2 }} />
                <Typography variant="body2" color="text.secondary" paragraph>
                  This chart shows the most important words and features that contributed to the depression score.
                </Typography>
                <Bar data={getFeatureImportanceChart()!} options={chartOptions} />
              </Paper>
            )}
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
                  onClick={() => navigate(`/analyses/text/new?patientId=${analysis.patientId}`)}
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

export default TextAnalysisDetailPage;
