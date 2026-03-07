import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Container,
  Typography,
  Paper,
  Grid,
  Box,
  Button,
  Chip,
  CircularProgress,
  Alert,
  Card,
  CardContent,
  Divider,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
} from '@mui/material';
import {
  Edit as EditIcon,
  Delete as DeleteIcon,
  Add as AddIcon,
  TrendingUp as TrendingUpIcon,
  Assessment as AssessmentIcon,
} from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import { Line } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js';
import MainLayout from '@/components/Layout/MainLayout';
import { patientService } from '@/services/patientService';
import { Patient, TextAnalysis, VoiceAnalysis } from '@/types';

// Register Chart.js components
ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend
);

const PatientDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [textAnalyses, setTextAnalyses] = useState<TextAnalysis[]>([]);
  const [voiceAnalyses, setVoiceAnalyses] = useState<VoiceAnalysis[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (id) {
      loadPatientData();
    }
  }, [id]);

  const loadPatientData = async () => {
    try {
      setLoading(true);
      setError(null);
      const [patientData, analysesData] = await Promise.all([
        patientService.getPatient(id!),
        patientService.getPatientAnalyses(id!),
      ]);
      setPatient(patientData);
      setTextAnalyses(analysesData.textAnalyses || []);
      setVoiceAnalyses(analysesData.voiceAnalyses || []);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load patient data');
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async () => {
    try {
      setDeleting(true);
      await patientService.deletePatient(id!);
      navigate('/patients');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to delete patient');
      setDeleting(false);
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

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  // Prepare chart data
  const getChartData = () => {
    const allAnalyses = [
      ...textAnalyses.map(a => ({ date: a.createdAt, score: a.depressionScore, type: 'Text' })),
      ...voiceAnalyses.map(a => ({ date: a.createdAt, score: a.depressionScore, type: 'Voice' })),
    ].sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime());

    return {
      labels: allAnalyses.map(a => formatDate(a.date)),
      datasets: [
        {
          label: 'Depression Score',
          data: allAnalyses.map(a => a.score),
          borderColor: 'rgb(75, 192, 192)',
          backgroundColor: 'rgba(75, 192, 192, 0.2)',
          tension: 0.1,
        },
      ],
    };
  };

  const chartOptions = {
    responsive: true,
    plugins: {
      legend: {
        position: 'top' as const,
      },
      title: {
        display: true,
        text: 'Depression Score Trends',
      },
    },
    scales: {
      y: {
        beginAtZero: true,
        max: 100,
        title: {
          display: true,
          text: 'Depression Score',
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

  if (error || !patient) {
    return (
      <MainLayout>
        <Container sx={{ mt: 4 }}>
          <Alert severity="error">{error || 'Patient not found'}</Alert>
          <Button onClick={() => navigate('/patients')} sx={{ mt: 2 }}>
            Back to Patients
          </Button>
        </Container>
      </MainLayout>
    );
  }

  return (
    <MainLayout>
      <Helmet>
        <title>{patient.fullName} - Patient Details</title>
      </Helmet>
      <Container maxWidth="lg" sx={{ mt: 4, mb: 4 }}>
        {/* Header */}
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
          <Typography variant="h4" component="h1">
            Patient Details
          </Typography>
          <Box>
            <Button
              variant="outlined"
              startIcon={<EditIcon />}
              onClick={() => navigate(`/patients/${id}/edit`)}
              sx={{ mr: 1 }}
            >
              Edit
            </Button>
            <Button
              variant="outlined"
              color="error"
              startIcon={<DeleteIcon />}
              onClick={() => setDeleteDialogOpen(true)}
            >
              Delete
            </Button>
          </Box>
        </Box>

        <Grid container spacing={3}>
          {/* Patient Information */}
          <Grid item xs={12} md={4}>
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                Patient Information
              </Typography>
              <Divider sx={{ mb: 2 }} />
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Full Name
                </Typography>
                <Typography variant="body1">{patient.fullName}</Typography>
              </Box>
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Age
                </Typography>
                <Typography variant="body1">{patient.age} years</Typography>
              </Box>
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Date of Birth
                </Typography>
                <Typography variant="body1">{new Date(patient.dateOfBirth).toLocaleDateString()}</Typography>
              </Box>
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Marital Status
                </Typography>
                <Typography variant="body1" sx={{ textTransform: 'capitalize' }}>
                  {patient.maritalStatus}
                </Typography>
              </Box>
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Employment Status
                </Typography>
                <Typography variant="body1" sx={{ textTransform: 'capitalize' }}>
                  {patient.employmentStatus}
                </Typography>
              </Box>
              <Box sx={{ mb: 2 }}>
                <Typography variant="body2" color="text.secondary">
                  Total Analyses
                </Typography>
                <Typography variant="body1">{textAnalyses.length + voiceAnalyses.length}</Typography>
              </Box>
            </Paper>
          </Grid>

          {/* Analysis Summary and Chart */}
          <Grid item xs={12} md={8}>
            <Paper sx={{ p: 3, mb: 3 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
                <Typography variant="h6">
                  <TrendingUpIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                  Depression Score Trends
                </Typography>
                <Button
                  variant="contained"
                  startIcon={<AddIcon />}
                  onClick={() => navigate(`/analyses/new?patientId=${id}`)}
                >
                  New Analysis
                </Button>
              </Box>
              {textAnalyses.length + voiceAnalyses.length > 0 ? (
                <Line data={getChartData()} options={chartOptions} />
              ) : (
                <Alert severity="info">No analysis data available yet</Alert>
              )}
            </Paper>

            {/* Quick Stats */}
            <Grid container spacing={2} sx={{ mb: 3 }}>
              <Grid item xs={6}>
                <Card>
                  <CardContent>
                    <Typography color="text.secondary" gutterBottom>
                      Text Analyses
                    </Typography>
                    <Typography variant="h4">{textAnalyses.length}</Typography>
                  </CardContent>
                </Card>
              </Grid>
              <Grid item xs={6}>
                <Card>
                  <CardContent>
                    <Typography color="text.secondary" gutterBottom>
                      Voice Analyses
                    </Typography>
                    <Typography variant="h4">{voiceAnalyses.length}</Typography>
                  </CardContent>
                </Card>
              </Grid>
            </Grid>
          </Grid>

          {/* Text Analyses History */}
          <Grid item xs={12}>
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                <AssessmentIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Text Analysis History
              </Typography>
              <Divider sx={{ mb: 2 }} />
              {textAnalyses.length > 0 ? (
                <TableContainer>
                  <Table>
                    <TableHead>
                      <TableRow>
                        <TableCell>Date</TableCell>
                        <TableCell>Score</TableCell>
                        <TableCell>Severity</TableCell>
                        <TableCell>Confidence</TableCell>
                        <TableCell>Model Version</TableCell>
                        <TableCell>Actions</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {textAnalyses.map((analysis) => (
                        <TableRow key={analysis.id}>
                          <TableCell>{formatDate(analysis.createdAt)}</TableCell>
                          <TableCell>{analysis.depressionScore.toFixed(1)}</TableCell>
                          <TableCell>
                            <Chip
                              label={analysis.severityLevel}
                              color={getSeverityColor(analysis.severityLevel) as any}
                              size="small"
                              sx={{ textTransform: 'capitalize' }}
                            />
                          </TableCell>
                          <TableCell>
                            {analysis.confidenceScore ? `${(analysis.confidenceScore * 100).toFixed(1)}%` : 'N/A'}
                          </TableCell>
                          <TableCell>{analysis.modelVersion}</TableCell>
                          <TableCell>
                            <Button
                              size="small"
                              onClick={() => navigate(`/analyses/text/${analysis.id}`)}
                            >
                              View Details
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              ) : (
                <Alert severity="info">No text analyses available</Alert>
              )}
            </Paper>
          </Grid>

          {/* Voice Analyses History */}
          <Grid item xs={12}>
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                <AssessmentIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Voice Analysis History
              </Typography>
              <Divider sx={{ mb: 2 }} />
              {voiceAnalyses.length > 0 ? (
                <TableContainer>
                  <Table>
                    <TableHead>
                      <TableRow>
                        <TableCell>Date</TableCell>
                        <TableCell>Duration</TableCell>
                        <TableCell>Score</TableCell>
                        <TableCell>Severity</TableCell>
                        <TableCell>Confidence</TableCell>
                        <TableCell>Model Version</TableCell>
                        <TableCell>Actions</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {voiceAnalyses.map((analysis) => (
                        <TableRow key={analysis.id}>
                          <TableCell>{formatDate(analysis.createdAt)}</TableCell>
                          <TableCell>{analysis.durationSeconds}s</TableCell>
                          <TableCell>{analysis.depressionScore.toFixed(1)}</TableCell>
                          <TableCell>
                            <Chip
                              label={analysis.severityLevel}
                              color={getSeverityColor(analysis.severityLevel) as any}
                              size="small"
                              sx={{ textTransform: 'capitalize' }}
                            />
                          </TableCell>
                          <TableCell>
                            {analysis.confidenceScore ? `${(analysis.confidenceScore * 100).toFixed(1)}%` : 'N/A'}
                          </TableCell>
                          <TableCell>{analysis.modelVersion}</TableCell>
                          <TableCell>
                            <Button
                              size="small"
                              onClick={() => navigate(`/analyses/voice/${analysis.id}`)}
                            >
                              View Details
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              ) : (
                <Alert severity="info">No voice analyses available</Alert>
              )}
            </Paper>
          </Grid>
        </Grid>

        {/* Delete Confirmation Dialog */}
        <Dialog open={deleteDialogOpen} onClose={() => setDeleteDialogOpen(false)}>
          <DialogTitle>Delete Patient</DialogTitle>
          <DialogContent>
            <Typography>
              Are you sure you want to delete {patient.fullName}? This action cannot be undone and will delete all
              associated analyses.
            </Typography>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setDeleteDialogOpen(false)} disabled={deleting}>
              Cancel
            </Button>
            <Button onClick={handleDelete} color="error" disabled={deleting}>
              {deleting ? <CircularProgress size={24} /> : 'Delete'}
            </Button>
          </DialogActions>
        </Dialog>
      </Container>
    </MainLayout>
  );
};

export default PatientDetailPage;
