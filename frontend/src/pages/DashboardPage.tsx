import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Container,
  Typography,
  Grid,
  Card,
  CardContent,
  CardActions,
  Button,
  Box,
  CircularProgress,
  Alert,
  Paper,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Chip,
} from '@mui/material';
import {
  People as PeopleIcon,
  Assessment as AssessmentIcon,
  TrendingUp as TrendingUpIcon,
  Add as AddIcon,
} from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import MainLayout from '@/components/Layout/MainLayout';
import { patientService } from '@/services/patientService';
import { useAuth } from '@/contexts/AuthContext';
import { Patient, TextAnalysis, VoiceAnalysis } from '@/types';

const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState({
    totalPatients: 0,
    totalAnalyses: 0,
    averageScore: 0,
  });
  const [recentPatients, setRecentPatients] = useState<Patient[]>([]);
  const [recentAnalyses, setRecentAnalyses] = useState<(TextAnalysis | VoiceAnalysis)[]>([]);

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      setLoading(true);
      setError(null);

      // Load patients
      const patientsResponse = await patientService.getPatients(1, 100);
      const patients = patientsResponse.items;

      // Calculate stats
      let totalAnalyses = 0;
      let totalScore = 0;
      const allAnalyses: (TextAnalysis | VoiceAnalysis)[] = [];

      for (const patient of (patients || []).slice(0, 10)) {
        try {
          const analyses = await patientService.getPatientAnalyses(patient.id);
          const textAnalyses = analyses.textAnalyses || [];
          const voiceAnalyses = analyses.voiceAnalyses || [];
          
          totalAnalyses += textAnalyses.length + voiceAnalyses.length;
          
          textAnalyses.forEach(a => {
            totalScore += a.depressionScore;
            allAnalyses.push(a);
          });
          
          voiceAnalyses.forEach(a => {
            totalScore += a.depressionScore;
            allAnalyses.push(a);
          });
        } catch (err) {
          // Skip if patient analyses fail
        }
      }

      // Sort analyses by date
      allAnalyses.sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());

      setStats({
        totalPatients: (patients || []).length,
        totalAnalyses,
        averageScore: totalAnalyses > 0 ? totalScore / totalAnalyses : 0,
      });
      setRecentPatients((patients || []).slice(0, 5));
      setRecentAnalyses(allAnalyses.slice(0, 10));
    } catch (err: any) {
      setError('Failed to load dashboard data');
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

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const getAnalysisType = (analysis: TextAnalysis | VoiceAnalysis): string => {
    return 'inputText' in analysis ? 'Text' : 'Voice';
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

  return (
    <MainLayout>
      <Helmet>
        <title>Dashboard - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="lg" sx={{ mt: 4, mb: 4 }}>
        <Box sx={{ mb: 4 }}>
          <Typography variant="h4" component="h1" gutterBottom>
            Welcome back, {user?.firstName}!
          </Typography>
          <Typography variant="body1" color="text.secondary">
            Here's an overview of your depression analysis system.
          </Typography>
        </Box>

        {error && (
          <Alert severity="error" sx={{ mb: 3 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        {/* Stats Cards */}
        <Grid container spacing={3} sx={{ mb: 4 }}>
          <Grid item xs={12} sm={6} md={4}>
            <Card>
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <PeopleIcon color="primary" sx={{ fontSize: 40, mr: 2 }} />
                  <Box>
                    <Typography color="text.secondary" variant="body2">
                      Total Patients
                    </Typography>
                    <Typography variant="h4">{stats.totalPatients}</Typography>
                  </Box>
                </Box>
              </CardContent>
              <CardActions>
                <Button size="small" onClick={() => navigate('/patients')}>
                  View All
                </Button>
              </CardActions>
            </Card>
          </Grid>

          <Grid item xs={12} sm={6} md={4}>
            <Card>
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <AssessmentIcon color="secondary" sx={{ fontSize: 40, mr: 2 }} />
                  <Box>
                    <Typography color="text.secondary" variant="body2">
                      Total Analyses
                    </Typography>
                    <Typography variant="h4">{stats.totalAnalyses}</Typography>
                  </Box>
                </Box>
              </CardContent>
              <CardActions>
                <Button size="small" onClick={() => navigate('/text-analysis')}>
                  New Analysis
                </Button>
              </CardActions>
            </Card>
          </Grid>

          <Grid item xs={12} sm={6} md={4}>
            <Card>
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <TrendingUpIcon color="info" sx={{ fontSize: 40, mr: 2 }} />
                  <Box>
                    <Typography color="text.secondary" variant="body2">
                      Average Score
                    </Typography>
                    <Typography variant="h4">{stats.averageScore.toFixed(1)}</Typography>
                  </Box>
                </Box>
              </CardContent>
            </Card>
          </Grid>
        </Grid>

        {/* Quick Actions */}
        <Paper sx={{ p: 3, mb: 4 }}>
          <Typography variant="h6" gutterBottom>
            Quick Actions
          </Typography>
          <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap' }}>
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              onClick={() => navigate('/patients')}
            >
              Add Patient
            </Button>
            <Button
              variant="outlined"
              startIcon={<AssessmentIcon />}
              onClick={() => navigate('/text-analysis')}
            >
              Text Analysis
            </Button>
            <Button
              variant="outlined"
              startIcon={<AssessmentIcon />}
              onClick={() => navigate('/voice-analysis')}
            >
              Voice Analysis
            </Button>
          </Box>
        </Paper>

        <Grid container spacing={3}>
          {/* Recent Patients */}
          <Grid item xs={12} md={6}>
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                Recent Patients
              </Typography>
              {recentPatients.length > 0 ? (
                <TableContainer>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Name</TableCell>
                        <TableCell>Age</TableCell>
                        <TableCell>Actions</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {recentPatients.map((patient) => (
                        <TableRow key={patient.id}>
                          <TableCell>{patient.fullName}</TableCell>
                          <TableCell>{patient.age}</TableCell>
                          <TableCell>
                            <Button
                              size="small"
                              onClick={() => navigate(`/patients/${patient.id}`)}
                            >
                              View
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              ) : (
                <Alert severity="info">No patients yet</Alert>
              )}
            </Paper>
          </Grid>

          {/* Recent Analyses */}
          <Grid item xs={12} md={6}>
            <Paper sx={{ p: 3 }}>
              <Typography variant="h6" gutterBottom>
                Recent Analyses
              </Typography>
              {recentAnalyses.length > 0 ? (
                <TableContainer>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Type</TableCell>
                        <TableCell>Score</TableCell>
                        <TableCell>Severity</TableCell>
                        <TableCell>Date</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {recentAnalyses.map((analysis) => (
                        <TableRow key={analysis.id}>
                          <TableCell>{getAnalysisType(analysis)}</TableCell>
                          <TableCell>{analysis.depressionScore.toFixed(1)}</TableCell>
                          <TableCell>
                            <Chip
                              label={analysis.severityLevel}
                              color={getSeverityColor(analysis.severityLevel) as any}
                              size="small"
                              sx={{ textTransform: 'capitalize' }}
                            />
                          </TableCell>
                          <TableCell>{formatDate(analysis.createdAt)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              ) : (
                <Alert severity="info">No analyses yet</Alert>
              )}
            </Paper>
          </Grid>
        </Grid>
      </Container>
    </MainLayout>
  );
};

export default DashboardPage;
