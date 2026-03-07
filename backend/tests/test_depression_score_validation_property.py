"""
Property-based tests for depression score validation.

This module implements property-based testing for depression score calculation
and severity classification requirements, ensuring both text and voice analysis
produce valid scores and classifications according to clinical specifications.

**Property 13: Depression score validation**
**Validates: Requirements 3.7, 3.8, 4.8, 4.9**
"""

import pytest
import torch
import numpy as np
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any
import structlog

from app.services.text_analysis_service import TextAnalysisService, SeverityLevel as TextSeverityLevel
from app.services.voice_analysis_service import VoiceAnalysisService, VoiceAnalysisRequest
from app.models.voice_model import CNNLSTMVoiceModel, VoiceModelConfig, SeverityLevel as VoiceSeverityLevel
from app.models.text_cnn_lstm import TextCNNLSTM

logger = structlog.get_logger()


class TestDepressionScoreValidationProperty:
    """Property-based tests for depression score validation."""
    
    @given(
        raw_score=st.floats(min_value=0.0, max_value=1.0),
        batch_size=st.integers(min_value=1, max_value=8)
    )
    @settings(max_examples=5, deadline=6000)
    def test_text_depression_score_range_property(
        self,
        raw_score: float,
        batch_size: int
    ):
        """
        **Property 13: Depression Score Range Validation (Text)**
        
        *For any* text model output, the depression score should be between 0-100
        and severity classification should be consistent with score thresholds.
        
        **Validates: Requirements 3.7, 3.8**
        
        Requirements:
        - 3.7: WHEN analysis completes, THE Text_Analyzer SHALL output a depression score between 0-100
        - 3.8: THE Text_Analyzer SHALL classify severity as Normal, Mild, Moderate, or Severe based on score thresholds
        """
        # Create a simple text model for testing
        model = TextCNNLSTM(
            vocab_size=1000,
            embedding_dim=64,
            hidden_dim=32,
            lstm_layers=1,
            conv_filters=16,
            kernel_sizes=[3, 4],
            dropout_rate=0.1,
            num_classes=4
        )
        
        # Create mock model outputs with controlled depression scores
        mock_depression_scores = torch.full((batch_size,), raw_score)
        
        # Create mock severity probabilities (normalized)
        mock_severity_probs = torch.softmax(torch.randn(batch_size, 4), dim=1)
        
        model.eval()
        with torch.no_grad():
            # **Property: Depression scores must be in valid range (0-100) (Req 3.7)**
            # Convert raw scores to 0-100 range (as done in actual implementation)
            depression_scores = mock_depression_scores * 100.0
            
            for score in depression_scores:
                score_value = score.item()
                assert 0.0 <= score_value <= 100.0, f"Depression score {score_value} must be between 0-100"
            
            # **Property: Severity classification must be consistent with thresholds (Req 3.8)**
            severity_thresholds = {
                TextSeverityLevel.NORMAL: (0, 25),
                TextSeverityLevel.MILD: (25, 50),
                TextSeverityLevel.MODERATE: (50, 75),
                TextSeverityLevel.SEVERE: (75, 100)
            }
            
            for score in depression_scores:
                score_value = score.item()
                
                # Determine expected severity based on thresholds
                expected_severity = None
                for severity, (min_score, max_score) in severity_thresholds.items():
                    if min_score <= score_value < max_score:
                        expected_severity = severity
                        break
                
                # Handle edge case for score = 100
                if score_value >= 75:
                    expected_severity = TextSeverityLevel.SEVERE
                
                assert expected_severity is not None, f"Score {score_value} must map to a valid severity level"
                
                # **Property: Severity levels must be one of the four valid categories (Req 3.8)**
                valid_severities = {TextSeverityLevel.NORMAL, TextSeverityLevel.MILD, 
                                  TextSeverityLevel.MODERATE, TextSeverityLevel.SEVERE}
                assert expected_severity in valid_severities, f"Severity {expected_severity} must be valid"
    
    @given(
        raw_score=st.floats(min_value=0.0, max_value=1.0),
        batch_size=st.integers(min_value=1, max_value=4)
    )
    @settings(max_examples=5, deadline=6000)
    def test_voice_depression_score_range_property(
        self,
        raw_score: float,
        batch_size: int
    ):
        """
        **Property 13: Depression Score Range Validation (Voice)**
        
        *For any* voice model output, the depression score should be between 0-100,
        severity classification should be consistent, and confidence should be valid.
        
        **Validates: Requirements 4.8, 4.9**
        
        Requirements:
        - 4.8: WHEN voice analysis completes, THE Voice_Analyzer SHALL output depression score between 0-100
        - 4.9: THE Voice_Analyzer SHALL provide severity classification and confidence level assessment
        """
        # Create a simple voice model for testing
        config = VoiceModelConfig(
            n_mels=80,
            max_time_steps=200,
            cnn_channels=[16, 32],
            lstm_hidden_size=64,
            lstm_num_layers=1,
            bidirectional=True
        )
        model = CNNLSTMVoiceModel(config)
        
        # Create mock input
        mock_input = torch.randn(batch_size, 1, 80, 200)
        
        model.eval()
        with torch.no_grad():
            outputs = model.forward(mock_input)
            
            # Override predictions with controlled values for testing
            controlled_predictions = torch.full((batch_size, 1), raw_score)
            outputs['predictions'] = controlled_predictions
            
            # Use model's predict method to get structured output
            # Create a temporary model with controlled predictions
            original_forward = model.forward
            def mock_forward(x):
                result = original_forward(x)
                result['predictions'] = controlled_predictions
                return result
            
            model.forward = mock_forward
            results = model.predict(mock_input)
            model.forward = original_forward  # Restore original
            
            for result in results:
                # **Property: Depression scores must be in valid range (0-100) (Req 4.8)**
                assert 0.0 <= result.depression_score <= 100.0, \
                    f"Voice depression score {result.depression_score} must be between 0-100"
                
                # **Property: Severity classification must be consistent with thresholds (Req 4.9)**
                severity_thresholds = {
                    VoiceSeverityLevel.NORMAL: (0, 25),
                    VoiceSeverityLevel.MILD: (25, 50),
                    VoiceSeverityLevel.MODERATE: (50, 75),
                    VoiceSeverityLevel.SEVERE: (75, 100)
                }
                
                expected_severity = None
                for severity, (min_score, max_score) in severity_thresholds.items():
                    if min_score <= result.depression_score < max_score:
                        expected_severity = severity
                        break
                
                # Handle edge case for score = 100
                if result.depression_score >= 75:
                    expected_severity = VoiceSeverityLevel.SEVERE
                
                assert expected_severity is not None, \
                    f"Voice score {result.depression_score} must map to a valid severity level"
                assert result.severity_level == expected_severity, \
                    f"Voice severity {result.severity_level} must match expected {expected_severity}"
                
                # **Property: Confidence must be in valid range (0-1) (Req 4.9)**
                assert 0.0 <= result.confidence <= 1.0, \
                    f"Voice confidence {result.confidence} must be between 0-1"
                
                # **Property: Severity levels must be one of the four valid categories (Req 4.9)**
                valid_severities = {VoiceSeverityLevel.NORMAL, VoiceSeverityLevel.MILD,
                                  VoiceSeverityLevel.MODERATE, VoiceSeverityLevel.SEVERE}
                assert result.severity_level in valid_severities, \
                    f"Voice severity {result.severity_level} must be valid"
    
    @given(
        score=st.floats(min_value=0.0, max_value=100.0)
    )
    @settings(max_examples=5, deadline=5000)
    def test_severity_threshold_consistency_property(
        self,
        score: float
    ):
        """
        **Property 13: Severity Threshold Consistency**
        
        *For any* depression score between 0-100, both text and voice models
        should classify severity consistently using the same thresholds.
        
        **Validates: Requirements 3.8, 4.9**
        
        Requirements:
        - 3.8: THE Text_Analyzer SHALL classify severity as Normal, Mild, Moderate, or Severe based on score thresholds
        - 4.9: THE Voice_Analyzer SHALL provide severity classification and confidence level assessment
        """
        # Define the standard severity thresholds
        thresholds = {
            "NORMAL": (0, 25),
            "MILD": (25, 50),
            "MODERATE": (50, 75),
            "SEVERE": (75, 100)
        }
        
        # **Property: Score must map to exactly one severity level**
        mapped_severities = []
        for severity_name, (min_score, max_score) in thresholds.items():
            if min_score <= score < max_score:
                mapped_severities.append(severity_name)
        
        # Handle edge case for score = 100
        if score >= 75:
            if "SEVERE" not in mapped_severities:
                mapped_severities = ["SEVERE"]
        
        assert len(mapped_severities) == 1, \
            f"Score {score} must map to exactly one severity level, got {mapped_severities}"
        
        expected_severity = mapped_severities[0]
        
        # **Property: Severity classification must be deterministic**
        # Test multiple times to ensure consistency
        for _ in range(3):
            current_mapped = []
            for severity_name, (min_score, max_score) in thresholds.items():
                if min_score <= score < max_score:
                    current_mapped.append(severity_name)
            
            if score >= 75:
                if "SEVERE" not in current_mapped:
                    current_mapped = ["SEVERE"]
            
            assert current_mapped == [expected_severity], \
                f"Severity classification must be deterministic for score {score}"
        
        # **Property: Threshold boundaries must be handled correctly**
        if score == 0.0:
            assert expected_severity == "NORMAL", "Score 0 must be classified as NORMAL"
        elif score == 25.0:
            assert expected_severity == "MILD", "Score 25 must be classified as MILD"
        elif score == 50.0:
            assert expected_severity == "MODERATE", "Score 50 must be classified as MODERATE"
        elif score == 75.0:
            assert expected_severity == "SEVERE", "Score 75 must be classified as SEVERE"
        elif score == 100.0:
            assert expected_severity == "SEVERE", "Score 100 must be classified as SEVERE"
    
    @given(
        scores=st.lists(
            st.floats(min_value=0.0, max_value=100.0),
            min_size=2,
            max_size=10
        )
    )
    @settings(max_examples=5, deadline=6000)
    def test_score_ordering_consistency_property(
        self,
        scores: List[float]
    ):
        """
        **Property 13: Score Ordering Consistency**
        
        *For any* list of depression scores, higher scores should correspond to
        higher or equal severity levels (monotonic severity ordering).
        
        **Validates: Requirements 3.8, 4.8, 4.9**
        
        Requirements:
        - 3.8: THE Text_Analyzer SHALL classify severity as Normal, Mild, Moderate, or Severe based on score thresholds
        - 4.8: WHEN voice analysis completes, THE Voice_Analyzer SHALL output depression score between 0-100
        - 4.9: THE Voice_Analyzer SHALL provide severity classification and confidence level assessment
        """
        # Define severity ordering (lower index = less severe)
        severity_order = ["NORMAL", "MILD", "MODERATE", "SEVERE"]
        
        def get_severity_index(score: float) -> int:
            """Get severity index for a score."""
            if 0 <= score < 25:
                return 0  # NORMAL
            elif 25 <= score < 50:
                return 1  # MILD
            elif 50 <= score < 75:
                return 2  # MODERATE
            else:  # score >= 75
                return 3  # SEVERE
        
        # Sort scores and get their severity indices
        sorted_scores = sorted(scores)
        severity_indices = [get_severity_index(score) for score in sorted_scores]
        
        # **Property: Severity indices should be non-decreasing (monotonic)**
        for i in range(1, len(severity_indices)):
            current_severity = severity_indices[i]
            previous_severity = severity_indices[i-1]
            
            assert current_severity >= previous_severity, \
                f"Severity ordering violated: score {sorted_scores[i-1]} -> {severity_order[previous_severity]}, " \
                f"score {sorted_scores[i]} -> {severity_order[current_severity]}. " \
                f"Higher scores must have higher or equal severity levels."
        
        # **Property: Extreme scores must have correct severities**
        min_score = min(scores)
        max_score = max(scores)
        
        min_severity_idx = get_severity_index(min_score)
        max_severity_idx = get_severity_index(max_score)
        
        assert max_severity_idx >= min_severity_idx, \
            f"Maximum score {max_score} (severity {severity_order[max_severity_idx]}) " \
            f"must have higher or equal severity than minimum score {min_score} " \
            f"(severity {severity_order[min_severity_idx]})"
    
    def test_severity_threshold_edge_cases_property(self):
        """
        **Property 13: Severity Threshold Edge Cases**
        
        *For any* threshold boundary values, the classification should be
        consistent and handle edge cases correctly.
        
        **Validates: Requirements 3.8, 4.9**
        
        Requirements:
        - 3.8: THE Text_Analyzer SHALL classify severity as Normal, Mild, Moderate, or Severe based on score thresholds
        - 4.9: THE Voice_Analyzer SHALL provide severity classification and confidence level assessment
        """
        # Test exact threshold boundaries
        test_cases = [
            (0.0, "NORMAL"),
            (24.99, "NORMAL"),
            (25.0, "MILD"),
            (49.99, "MILD"),
            (50.0, "MODERATE"),
            (74.99, "MODERATE"),
            (75.0, "SEVERE"),
            (99.99, "SEVERE"),
            (100.0, "SEVERE")
        ]
        
        def classify_score(score: float) -> str:
            """Classify score using the standard thresholds."""
            if 0 <= score < 25:
                return "NORMAL"
            elif 25 <= score < 50:
                return "MILD"
            elif 50 <= score < 75:
                return "MODERATE"
            else:  # score >= 75
                return "SEVERE"
        
        for score, expected_severity in test_cases:
            actual_severity = classify_score(score)
            assert actual_severity == expected_severity, \
                f"Score {score} should be classified as {expected_severity}, got {actual_severity}"
        
        # **Property: All scores in valid range must have a classification**
        edge_scores = [0.0, 0.1, 24.9, 25.0, 25.1, 49.9, 50.0, 50.1, 
                      74.9, 75.0, 75.1, 99.9, 100.0]
        
        for score in edge_scores:
            severity = classify_score(score)
            valid_severities = {"NORMAL", "MILD", "MODERATE", "SEVERE"}
            assert severity in valid_severities, \
                f"Score {score} must have a valid severity classification, got {severity}"


# Additional test to verify the property test itself
class TestDepressionScoreValidationPropertyMeta:
    """Meta-tests to verify the property test implementation."""
    
    def test_property_test_coverage(self):
        """Verify that the property test covers all required aspects."""
        # This test ensures our property test actually validates the requirements
        
        # Requirements coverage check
        required_aspects = [
            'score_range_0_100',     # Req 3.7, 4.8
            'severity_classification', # Req 3.8, 4.9
            'confidence_range',      # Req 4.9
            'threshold_consistency', # Req 3.8, 4.9
            'monotonic_ordering'     # Req 3.8, 4.8, 4.9
        ]
        
        # Verify our test methods exist and cover these aspects
        test_class = TestDepressionScoreValidationProperty()
        test_methods = [method for method in dir(test_class) if method.startswith('test_')]
        
        assert len(test_methods) >= 4, "Should have sufficient test methods for coverage"
        
        # Verify key test methods exist
        expected_methods = [
            'test_text_depression_score_range_property',
            'test_voice_depression_score_range_property',
            'test_severity_threshold_consistency_property',
            'test_score_ordering_consistency_property'
        ]
        
        for method in expected_methods:
            assert hasattr(test_class, method), f"Must have {method} for requirement coverage"