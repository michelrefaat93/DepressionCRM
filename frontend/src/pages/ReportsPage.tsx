import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Container,
  Typography,
  Paper,
  Grid,
  Button,
  Box,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Checkbox,
  FormControlLabel,
  Alert,
  CircularProgress,
} from '@mui/material';
import { Download as DownloadIcon, PictureAsPdf as PdfIcon, TableChart as CsvIcon } from '@mui/icons-material';
import { Helmet } from 'react-helmet-async';
import MainLayout from '@/components/Layout/MainLayout';
import { patientService } from '@/services/patientService';
import { Patient } from '@/types';

const ReportsPage: React.FC = () => {
  const navigate = useNavigate();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>('');
  const [reportType, setReportType] = useState<'pdf' | 'csv'>('pdf');
  const [includeHistory, setIncludeHistory] = useState(true);
  const [anonymize, setAnonymize] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingPatients, setLoadingPatients] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadPatients();
  }, []);

  const loadPatients = async () => {
    try {
      setLoadingPatients(true);
      const response = await patientService.getPatients(1, 1000);
      setPatients(response.patients || []);
    } catch (err: any) {
      setError('Failed to load patients');
    } finally {
      setLoadingPatients(false);
    }
  };

  const handleGenerateReport = async () => {
    if (!selectedPatientId) {
      setError('Please select a patient');
      return;
    }

    try {
      setLoading(true);
      setError(null);
      
      // TODO: Implement report generation API call
      // const report = await reportService.generateReport({
      //   patientId: selectedPatientId,
      //   reportType,
      //   includeHistory,
      //   anonymize,
      // });
      
      // Placeholder for now
      alert(`Report generation for ${reportType.toUpperCase()} format will be implemented with backend integration`);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to generate report');
    } finally {
      setLoading(false);
    }
  };

  return (
    <MainLayout>
      <Helmet>
        <title>Reports - Depression Analysis CRM</title>
      </Helmet>
      <Container maxWidth="md" sx={{ mt: 4, mb: 4 }}>
        <Typography variant="h4" component="h1" gutterBottom>
          Generate Reports
        </Typography>
        <Typography variant="body1" color="text.secondary" paragraph>
          Generate PDF or CSV reports for patient analysis data.
        </Typography>

        {error && (
          <Alert severity="error" sx={{ mb: 3 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        <Paper sx={{ p: 3 }}>
          <Grid container spacing={3}>
            <Grid item xs={12}>
              <FormControl fullWidth>
                <InputLabel>Select Patient</InputLabel>
                <Select
                  value={selectedPatientId}
                  onChange={(e) => setSelectedPatientId(e.target.value)}
                  label="Select Patient"
                  disabled={loadingPatients}
                >
                  {patients.map((patient) => (
                    <MenuItem key={patient.id} value={patient.id}>
                      {patient.fullName} (Age: {patient.age})
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Grid>

            <Grid item xs={12}>
              <FormControl fullWidth>
                <InputLabel>Report Type</InputLabel>
                <Select
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value as 'pdf' | 'csv')}
                  label="Report Type"
                >
                  <MenuItem value="pdf">
                    <Box sx={{ display: 'flex', alignItems: 'center' }}>
                      <PdfIcon sx={{ mr: 1 }} />
                      PDF Report
                    </Box>
                  </MenuItem>
                  <MenuItem value="csv">
                    <Box sx={{ display: 'flex', alignItems: 'center' }}>
                      <CsvIcon sx={{ mr: 1 }} />
                      CSV Export
                    </Box>
                  </MenuItem>
                </Select>
              </FormControl>
            </Grid>

            <Grid item xs={12}>
              <FormControlLabel
                control={
                  <Checkbox
                    checked={includeHistory}
                    onChange={(e) => setIncludeHistory(e.target.checked)}
                  />
                }
                label="Include complete analysis history"
              />
            </Grid>

            <Grid item xs={12}>
              <FormControlLabel
                control={
                  <Checkbox
                    checked={anonymize}
                    onChange={(e) => setAnonymize(e.target.checked)}
                  />
                }
                label="Anonymize patient data (for research)"
              />
            </Grid>

            <Grid item xs={12}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', mt: 2 }}>
                <Button
                  variant="outlined"
                  onClick={() => navigate('/dashboard')}
                  disabled={loading}
                >
                  Cancel
                </Button>
                <Button
                  variant="contained"
                  startIcon={loading ? <CircularProgress size={20} /> : <DownloadIcon />}
                  onClick={handleGenerateReport}
                  disabled={!selectedPatientId || loading}
                >
                  {loading ? 'Generating...' : 'Generate Report'}
                </Button>
              </Box>
            </Grid>
          </Grid>
        </Paper>

        <Alert severity="info" sx={{ mt: 3 }}>
          <Typography variant="body2">
            <strong>Note:</strong> Report generation will be fully functional once integrated with the backend API.
            PDF reports will include patient information, analysis history, and depression score trends.
            CSV exports are suitable for statistical analysis in external tools.
          </Typography>
        </Alert>
      </Container>
    </MainLayout>
  );
};

export default ReportsPage;
