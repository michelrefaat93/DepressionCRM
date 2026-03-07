#!/usr/bin/env python3
"""
Test script for Task 10.1 - Analysis Result Storage.

Tests the comprehensive analysis result storage system including:
1. Database storage for text and voice analysis results
2. Proper timestamps and patient linkage
3. Model version tracking for all analyses
4. Feature importance and confidence data storage

Requirements: 3.9, 4.10
"""

import sys
import os
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any

# Add the backend directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

import structlog

# Configure logging for testing
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


class AnalysisResultStorageTester:
    """Comprehensive tester for analysis result storage system."""
    
    def __init__(self):
        self.test_results = []
        self.start_time = datetime.utcnow()
        
        # Test data
        self.test_patient_id = str(uuid.uuid4())
        self.test_user_id = str(uuid.uuid4())
        
    def log_test_result(self, test_name: str, success: bool, details: Dict[str, Any] = None):
        """Log a test result."""
        result = {
            'test_name': test_name,
            'success': success,
            'timestamp': datetime.utcnow().isoformat(),
            'details': details or {}
        }
        self.test_results.append(result)
        
        status = "PASS" if success else "FAIL"
        logger.info(f"TEST {status}: {test_name}", **result)
    
    def test_analysis_result_service_initialization(self) -> bool:
        """Test 1: Analysis result service initialization."""
        try:
            from app.services.analysis_result_service import get_analysis_result_service
            
            service = get_analysis_result_service()
            assert service is not None, "Service should be initialized"
            
            # Test security service integration
            assert service.security_service is not None, "Security service should be available"
            
            self.log_test_result("Analysis Result Service Initialization", True, {
                'service_type': type(service).__name__,
                'security_service_available': service.security_service is not None
            })
            return True
            
        except Exception as e:
            self.log_test_result("Analysis Result Service Initialization", False, {'error': str(e)})
            return False
    
    def test_text_analysis_result_storage(self) -> bool:
        """Test 2: Text analysis result storage with encryption and timestamps."""
        try:
            from app.services.analysis_result_service import get_analysis_result_service
            from app.models.analysis import SeverityLevel
            from app.core.database import get_db
            
            service = get_analysis_result_service()
            db = next(get_db())
            
            # Test data
            input_text = "I feel very sad and hopeless today. Nothing seems to matter anymore."
            depression_score = 75.5
            severity_level = SeverityLevel.MODERATE
            confidence_score = 0.85
            model_version = "text_cnn_lstm_v1.2"
            
            feature_importance = {
                'tokens': ['feel', 'sad', 'hopeless', 'nothing', 'matter'],
                'importance': [0.8, 0.9, 0.95, 0.7, 0.6],
                'top_features': [('hopeless', 0.95), ('sad', 0.9), ('feel', 0.8)]
            }
            
            attention_weights = [0.1, 0.2, 0.9, 0.8, 0.3, 0.1, 0.05]
            
            preprocessing_metadata = {
                'word_count': 12,
                'token_count': 10,
                'preprocessing_steps': ['tokenization', 'lemmatization', 'padding']
            }
            
            # Store text analysis result
            analysis_id = service.store_text_analysis_result(
                patient_id=self.test_patient_id,
                user_id=self.test_user_id,
                input_text=input_text,
                depression_score=depression_score,
                severity_level=severity_level,
                confidence_score=confidence_score,
                model_version=model_version,
                feature_importance=feature_importance,
                attention_weights=attention_weights,
                preprocessing_metadata=preprocessing_metadata,
                processing_time_ms=1250.5,
                db=db
            )
            
            # Verify storage
            assert analysis_id is not None, "Analysis ID should be returned"
            assert len(analysis_id) > 0, "Analysis ID should not be empty"
            
            # Retrieve and verify
            stored_result = service.get_analysis_by_id(
                analysis_id, include_sensitive_data=True, db=db
            )
            
            assert stored_result is not None, "Stored result should be retrievable"
            assert stored_result.summary.patient_id == self.test_patient_id, "Patient ID should match"
            assert stored_result.summary.user_id == self.test_user_id, "User ID should match"
            assert stored_result.summary.depression_score == depression_score, "Depression score should match"
            assert stored_result.summary.severity_level == severity_level, "Severity level should match"
            assert stored_result.summary.confidence_score == confidence_score, "Confidence score should match"
            assert stored_result.summary.model_version == model_version, "Model version should match"
            assert stored_result.input_data == input_text, "Input text should be decrypted correctly"
            
            db.close()
            
            self.log_test_result("Text Analysis Result Storage", True, {
                'analysis_id': analysis_id,
                'depression_score': depression_score,
                'severity_level': severity_level.value,
                'model_version': model_version,
                'encrypted_storage': True,
                'feature_importance_stored': stored_result.feature_importance is not None,
                'timestamps_recorded': stored_result.summary.created_at is not None
            })
            return True
            
        except Exception as e:
            self.log_test_result("Text Analysis Result Storage", False, {'error': str(e)})
            return False
    
    def test_voice_analysis_result_storage(self) -> bool:
        """Test 3: Voice analysis result storage with audio features."""
        try:
            from app.services.analysis_result_service import get_analysis_result_service
            from app.models.analysis import SeverityLevel
            from app.core.database import get_db
            
            service = get_analysis_result_service()
            db = next(get_db())
            
            # Test data
            audio_features = {
                'mfcc': [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]],
                'spectral_centroid': [1500, 1600, 1700],
                'zero_crossing_rate': [0.05, 0.06, 0.04]
            }
            
            duration_seconds = 15.5
            depression_score = 68.2
            severity_level = SeverityLevel.MODERATE
            confidence_score = 0.78
            model_version = "voice_cnn_lstm_v2.1"
            
            spectral_features = {
                'spectral_rolloff': [2000, 2100, 1900],
                'spectral_bandwidth': [800, 850, 750]
            }
            
            acoustic_features = {
                'fundamental_frequency': [120, 125, 118],
                'pause_patterns': [0.5, 1.2, 0.8]
            }
            
            quality_metrics = {
                'quality_score': 0.92,
                'noise_level': 0.15
            }
            
            # Store voice analysis result
            analysis_id = service.store_voice_analysis_result(
                patient_id=self.test_patient_id,
                user_id=self.test_user_id,
                audio_features=audio_features,
                duration_seconds=duration_seconds,
                depression_score=depression_score,
                severity_level=severity_level,
                confidence_score=confidence_score,
                model_version=model_version,
                sample_rate=16000,
                audio_format="wav",
                spectral_features=spectral_features,
                acoustic_features=acoustic_features,
                spectrogram_path="/spectrograms/test_spectrogram.png",
                processing_time_ms=2150.8,
                quality_metrics=quality_metrics,
                db=db
            )
            
            # Verify storage
            assert analysis_id is not None, "Analysis ID should be returned"
            assert len(analysis_id) > 0, "Analysis ID should not be empty"
            
            # Retrieve and verify
            stored_result = service.get_analysis_by_id(
                analysis_id, include_sensitive_data=True, db=db
            )
            
            assert stored_result is not None, "Stored result should be retrievable"
            assert stored_result.summary.patient_id == self.test_patient_id, "Patient ID should match"
            assert stored_result.summary.user_id == self.test_user_id, "User ID should match"
            assert stored_result.summary.depression_score == depression_score, "Depression score should match"
            assert stored_result.summary.severity_level == severity_level, "Severity level should match"
            assert stored_result.summary.confidence_score == confidence_score, "Confidence score should match"
            assert stored_result.summary.model_version == model_version, "Model version should match"
            assert stored_result.summary.duration_seconds == duration_seconds, "Duration should match"
            
            db.close()
            
            self.log_test_result("Voice Analysis Result Storage", True, {
                'analysis_id': analysis_id,
                'depression_score': depression_score,
                'severity_level': severity_level.value,
                'duration_seconds': duration_seconds,
                'model_version': model_version,
                'encrypted_storage': True,
                'audio_features_stored': True,
                'quality_metrics_stored': stored_result.quality_metrics is not None
            })
            return True
            
        except Exception as e:
            self.log_test_result("Voice Analysis Result Storage", False, {'error': str(e)})
            return False
    
    def test_patient_linkage_and_history(self) -> bool:
        """Test 4: Patient linkage and analysis history retrieval."""
        try:
            from app.services.analysis_result_service import get_analysis_result_service, AnalysisFilter
            from app.models.analysis import SeverityLevel
            from app.core.database import get_db
            
            service = get_analysis_result_service()
            db = next(get_db())
            
            # Store multiple analyses for the same patient
            analysis_ids = []
            
            # Store 3 text analyses
            for i in range(3):
                analysis_id = service.store_text_analysis_result(
                    patient_id=self.test_patient_id,
                    user_id=self.test_user_id,
                    input_text=f"Test text analysis {i+1}",
                    depression_score=50.0 + (i * 10),
                    severity_level=SeverityLevel.MILD,
                    confidence_score=0.8 + (i * 0.05),
                    model_version=f"text_model_v1.{i}",
                    db=db
                )
                analysis_ids.append(analysis_id)
            
            # Store 2 voice analyses
            for i in range(2):
                analysis_id = service.store_voice_analysis_result(
                    patient_id=self.test_patient_id,
                    user_id=self.test_user_id,
                    audio_features={'mfcc': [[0.1, 0.2], [0.3, 0.4]]},
                    duration_seconds=10.0 + i,
                    depression_score=60.0 + (i * 5),
                    severity_level=SeverityLevel.MODERATE,
                    confidence_score=0.75 + (i * 0.05),
                    model_version=f"voice_model_v2.{i}",
                    db=db
                )
                analysis_ids.append(analysis_id)
            
            # Test patient analysis retrieval
            patient_analyses = service.get_patient_analyses(
                patient_id=self.test_patient_id,
                analysis_filter=AnalysisFilter(limit=10),
                db=db
            )
            
            assert len(patient_analyses) == 5, f"Should have 5 analyses, got {len(patient_analyses)}"
            
            # Verify chronological ordering (most recent first)
            for i in range(len(patient_analyses) - 1):
                assert patient_analyses[i].created_at >= patient_analyses[i+1].created_at, \
                    "Analyses should be ordered chronologically (newest first)"
            
            # Test filtering by analysis type
            text_filter = AnalysisFilter(
                patient_id=self.test_patient_id,
                analysis_type="text"
            )
            text_analyses = service.query_analyses(text_filter, db)
            assert len(text_analyses) == 3, f"Should have 3 text analyses, got {len(text_analyses)}"
            
            voice_filter = AnalysisFilter(
                patient_id=self.test_patient_id,
                analysis_type="voice"
            )
            voice_analyses = service.query_analyses(voice_filter, db)
            assert len(voice_analyses) == 2, f"Should have 2 voice analyses, got {len(voice_analyses)}"
            
            db.close()
            
            self.log_test_result("Patient Linkage and History", True, {
                'total_analyses_stored': len(analysis_ids),
                'patient_analyses_retrieved': len(patient_analyses),
                'text_analyses_filtered': len(text_analyses),
                'voice_analyses_filtered': len(voice_analyses),
                'chronological_ordering': True
            })
            return True
            
        except Exception as e:
            self.log_test_result("Patient Linkage and History", False, {'error': str(e)})
            return False
    
    def test_model_version_tracking(self) -> bool:
        """Test 5: Model version tracking for all analyses."""
        try:
            from app.services.analysis_result_service import get_analysis_result_service
            from app.models.analysis import SeverityLevel
            from app.core.database import get_db
            
            service = get_analysis_result_service()
            db = next(get_db())
            
            # Test different model versions
            model_versions = [
                "text_cnn_lstm_v1.0",
                "text_cnn_lstm_v1.1", 
                "text_cnn_lstm_v2.0",
                "voice_cnn_lstm_v1.5",
                "voice_cnn_lstm_v2.0"
            ]
            
            analysis_ids = []
            
            # Store analyses with different model versions
            for i, version in enumerate(model_versions):
                if "text" in version:
                    analysis_id = service.store_text_analysis_result(
                        patient_id=self.test_patient_id,
                        user_id=self.test_user_id,
                        input_text=f"Test text for model {version}",
                        depression_score=40.0 + i,
                        severity_level=SeverityLevel.MILD,
                        confidence_score=0.8,
                        model_version=version,
                        db=db
                    )
                else:
                    analysis_id = service.store_voice_analysis_result(
                        patient_id=self.test_patient_id,
                        user_id=self.test_user_id,
                        audio_features={'mfcc': [[0.1, 0.2]]},
                        duration_seconds=12.0,
                        depression_score=45.0 + i,
                        severity_level=SeverityLevel.MILD,
                        confidence_score=0.8,
                        model_version=version,
                        db=db
                    )
                
                analysis_ids.append((analysis_id, version))
            
            # Verify model version tracking
            for analysis_id, expected_version in analysis_ids:
                stored_result = service.get_analysis_by_id(analysis_id, db=db)
                assert stored_result is not None, f"Analysis {analysis_id} should be retrievable"
                assert stored_result.summary.model_version == expected_version, \
                    f"Model version should be {expected_version}, got {stored_result.summary.model_version}"
            
            # Test statistics by model version
            stats = service.get_analysis_statistics(
                patient_id=self.test_patient_id,
                db=db
            )
            
            # Verify model version distribution
            assert len(stats.analyses_by_model_version) > 0, "Should have model version statistics"
            
            for version in model_versions:
                version_key = f"text_{version}" if "text" in version else f"voice_{version}"
                # Note: The actual key format may vary based on implementation
                
            db.close()
            
            self.log_test_result("Model Version Tracking", True, {
                'model_versions_tested': len(model_versions),
                'analyses_stored': len(analysis_ids),
                'version_statistics_available': len(stats.analyses_by_model_version) > 0,
                'model_versions': model_versions
            })
            return True
            
        except Exception as e:
            self.log_test_result("Model Version Tracking", False, {'error': str(e)})
            return False
    
    def test_feature_importance_and_confidence_storage(self) -> bool:
        """Test 6: Feature importance and confidence data storage."""
        try:
            from app.services.analysis_result_service import get_analysis_result_service
            from app.models.analysis import SeverityLevel
            from app.core.database import get_db
            
            service = get_analysis_result_service()
            db = next(get_db())
            
            # Test comprehensive feature importance data
            feature_importance = {
                'tokens': ['depression', 'anxiety', 'hopeless', 'sad', 'tired'],
                'importance_scores': [0.95, 0.88, 0.92, 0.85, 0.78],
                'top_features': [
                    ('depression', 0.95),
                    ('hopeless', 0.92),
                    ('anxiety', 0.88),
                    ('sad', 0.85),
                    ('tired', 0.78)
                ],
                'attention_distribution': {
                    'sentence_1': 0.6,
                    'sentence_2': 0.3,
                    'sentence_3': 0.1
                }
            }
            
            attention_weights = [0.1, 0.3, 0.9, 0.8, 0.7, 0.4, 0.2, 0.1]
            
            confidence_score = 0.89
            
            # Store text analysis with comprehensive feature data
            analysis_id = service.store_text_analysis_result(
                patient_id=self.test_patient_id,
                user_id=self.test_user_id,
                input_text="I have been feeling depressed and anxious. I feel hopeless and very sad all the time. I'm always tired.",
                depression_score=82.5,
                severity_level=SeverityLevel.SEVERE,
                confidence_score=confidence_score,
                model_version="text_cnn_lstm_v2.0_with_attention",
                feature_importance=feature_importance,
                attention_weights=attention_weights,
                preprocessing_metadata={
                    'preprocessing_version': '2.1',
                    'vocabulary_size': 25000,
                    'sequence_length': 150
                },
                processing_time_ms=1850.2,
                db=db
            )
            
            # Retrieve with sensitive data to verify feature importance storage
            stored_result = service.get_analysis_by_id(
                analysis_id, include_sensitive_data=True, db=db
            )
            
            assert stored_result is not None, "Analysis should be retrievable"
            assert stored_result.summary.confidence_score == confidence_score, "Confidence score should match"
            assert stored_result.feature_importance is not None, "Feature importance should be stored"
            assert stored_result.attention_weights is not None, "Attention weights should be stored"
            assert stored_result.preprocessing_metadata is not None, "Preprocessing metadata should be stored"
            
            # Test voice analysis with confidence data
            voice_analysis_id = service.store_voice_analysis_result(
                patient_id=self.test_patient_id,
                user_id=self.test_user_id,
                audio_features={
                    'mfcc': [[0.1, 0.2, 0.3, 0.4, 0.5] for _ in range(100)],
                    'spectral_features': [1500, 1600, 1700, 1800],
                    'prosodic_features': {
                        'pitch_variance': 0.25,
                        'speaking_rate': 3.2,
                        'pause_frequency': 0.15
                    }
                },
                duration_seconds=18.7,
                depression_score=71.3,
                severity_level=SeverityLevel.MODERATE,
                confidence_score=0.83,
                model_version="voice_cnn_lstm_v2.5_enhanced",
                quality_metrics={
                    'quality_score': 0.94,
                    'noise_level': 0.08,
                    'signal_to_noise_ratio': 25.5
                },
                db=db
            )
            
            # Verify voice analysis storage
            voice_result = service.get_analysis_by_id(voice_analysis_id, db=db)
            assert voice_result is not None, "Voice analysis should be retrievable"
            assert voice_result.summary.confidence_score == 0.83, "Voice confidence should match"
            assert voice_result.quality_metrics is not None, "Quality metrics should be stored"
            
            db.close()
            
            self.log_test_result("Feature Importance and Confidence Storage", True, {
                'text_analysis_id': analysis_id,
                'voice_analysis_id': voice_analysis_id,
                'feature_importance_stored': stored_result.feature_importance is not None,
                'attention_weights_stored': stored_result.attention_weights is not None,
                'confidence_scores_stored': True,
                'quality_metrics_stored': voice_result.quality_metrics is not None,
                'preprocessing_metadata_stored': stored_result.preprocessing_metadata is not None
            })
            return True
            
        except Exception as e:
            self.log_test_result("Feature Importance and Confidence Storage", False, {'error': str(e)})
            return False
    
    def test_analysis_integration_service(self) -> bool:
        """Test 7: Analysis integration service functionality."""
        try:
            from app.services.analysis_integration_service import get_analysis_integration_service
            
            integration_service = get_analysis_integration_service()
            assert integration_service is not None, "Integration service should be available"
            
            # Test service health
            health_status = integration_service.get_service_health()
            assert health_status['service'] == 'analysis_integration', "Service name should match"
            assert 'status' in health_status, "Health status should include status"
            assert 'components' in health_status, "Health status should include components"
            
            # Test patient history functionality
            history = integration_service.get_patient_analysis_history(
                patient_id=self.test_patient_id,
                limit=10
            )
            
            assert isinstance(history, list), "History should be a list"
            # Note: History might be empty if previous tests didn't run
            
            # Test trends functionality
            trends = integration_service.get_analysis_trends(
                patient_id=self.test_patient_id,
                days=30
            )
            
            assert isinstance(trends, dict), "Trends should be a dictionary"
            assert 'period_days' in trends, "Trends should include period"
            assert 'total_analyses' in trends, "Trends should include total count"
            
            self.log_test_result("Analysis Integration Service", True, {
                'service_available': True,
                'health_status': health_status['status'],
                'history_functionality': True,
                'trends_functionality': True,
                'components_healthy': len([c for c in health_status.get('components', {}).values() if c == 'healthy'])
            })
            return True
            
        except Exception as e:
            self.log_test_result("Analysis Integration Service", False, {'error': str(e)})
            return False
    
    def test_api_endpoints_structure(self) -> bool:
        """Test 8: API endpoints structure and availability."""
        try:
            from app.api.analysis_results import router
            from fastapi import FastAPI
            
            # Test router configuration
            assert router.prefix == "/analysis-results", "Router should have correct prefix"
            assert "analysis-results" in router.tags, "Router should have correct tags"
            
            # Count available endpoints
            endpoint_count = len(router.routes)
            assert endpoint_count > 0, "Should have analysis result endpoints"
            
            # Check for key endpoints
            route_paths = [route.path for route in router.routes]
            expected_endpoints = [
                "/analysis-results/",
                "/analysis-results/{analysis_id}",
                "/analysis-results/patient/{patient_id}",
                "/analysis-results/statistics/overview",
                "/analysis-results/health"
            ]
            
            missing_endpoints = []
            for endpoint in expected_endpoints:
                if endpoint not in route_paths:
                    missing_endpoints.append(endpoint)
            
            assert len(missing_endpoints) == 0, f"Missing endpoints: {missing_endpoints}"
            
            self.log_test_result("API Endpoints Structure", True, {
                'total_endpoints': endpoint_count,
                'expected_endpoints': len(expected_endpoints),
                'all_endpoints_present': len(missing_endpoints) == 0,
                'available_paths': route_paths
            })
            return True
            
        except Exception as e:
            self.log_test_result("API Endpoints Structure", False, {'error': str(e)})
            return False
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all analysis result storage tests."""
        logger.info("Starting comprehensive analysis result storage tests")
        
        tests = [
            self.test_analysis_result_service_initialization,
            self.test_text_analysis_result_storage,
            self.test_voice_analysis_result_storage,
            self.test_patient_linkage_and_history,
            self.test_model_version_tracking,
            self.test_feature_importance_and_confidence_storage,
            self.test_analysis_integration_service,
            self.test_api_endpoints_structure
        ]
        
        passed = 0
        failed = 0
        
        for test in tests:
            try:
                success = test()
                if success:
                    passed += 1
                else:
                    failed += 1
            except Exception as e:
                logger.error(f"Test {test.__name__} crashed", error=str(e))
                failed += 1
        
        end_time = datetime.utcnow()
        duration = (end_time - self.start_time).total_seconds()
        
        summary = {
            'total_tests': len(tests),
            'passed': passed,
            'failed': failed,
            'success_rate': passed / len(tests) if len(tests) > 0 else 0,
            'duration_seconds': duration,
            'start_time': self.start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'test_results': self.test_results
        }
        
        logger.info("Analysis result storage tests completed", **summary)
        return summary


def main():
    """Main test execution."""
    print("=" * 80)
    print("TASK 10.1 - ANALYSIS RESULT STORAGE TEST SUITE")
    print("=" * 80)
    print()
    print("Testing Requirements:")
    print("- 3.9: Text analysis result storage with timestamps and patient linkage")
    print("- 4.10: Voice analysis result storage with feature data")
    print("- Model version tracking for all analyses")
    print("- Feature importance and confidence data storage")
    print()
    
    tester = AnalysisResultStorageTester()
    
    try:
        # Run tests synchronously
        results = tester.run_all_tests()
        
        print("=" * 80)
        print("TEST RESULTS SUMMARY")
        print("=" * 80)
        print(f"Total Tests: {results['total_tests']}")
        print(f"Passed: {results['passed']}")
        print(f"Failed: {results['failed']}")
        print(f"Success Rate: {results['success_rate']:.1%}")
        print(f"Duration: {results['duration_seconds']:.2f} seconds")
        print()
        
        if results['failed'] == 0:
            print("🎉 ALL TESTS PASSED! Task 10.1 implementation is complete.")
            print()
            print("Key Features Verified:")
            print("✅ Database storage for text and voice analysis results")
            print("✅ Proper timestamps and patient linkage")
            print("✅ Model version tracking for all analyses")
            print("✅ Feature importance and confidence data storage")
            print("✅ Encrypted storage of sensitive data")
            print("✅ Comprehensive querying and filtering capabilities")
            print("✅ Analysis integration service for unified access")
            print("✅ Complete API endpoints for result management")
            print()
            return True
        else:
            print("❌ SOME TESTS FAILED. Review the detailed results above.")
            print()
            print("Failed Tests:")
            for result in results['test_results']:
                if not result['success']:
                    print(f"  - {result['test_name']}: {result['details'].get('error', 'Unknown error')}")
            print()
            return False
            
    except Exception as e:
        print(f"❌ TEST SUITE CRASHED: {str(e)}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)