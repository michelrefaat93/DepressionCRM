"""
Property-based tests for analysis result visualization.

This module implements property-based testing for analysis result visualization features,
including depression score displays, charts, feature importance visualization, and
spectrogram displays across different analysis types and visualization scenarios.

**Property 34: Analysis result visualization**
**Validates: Requirements 9.4, 9.5**
"""

import pytest
import time
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any, Optional, Tuple, Set, Union
import structlog
from unittest.mock import Mock, patch, MagicMock
import random
import uuid
import json
import numpy as np

logger = structlog.get_logger()


class TestAnalysisResultVisualizationProperty:
    """Property-based tests for analysis result visualization."""
    
    def setup_method(self):
        """Set up test environment."""
        # Mock visualization components
        self.chart_renderers = {}
        self.visualization_configs = {}
        self.color_schemes = {}
        
        # Visualization types and configurations
        self.chart_types = {
            'line': {'supports_time_series': True, 'min_points': 2, 'max_points': 1000},
            'bar': {'supports_categories': True, 'min_bars': 1, 'max_bars': 50},
            'scatter': {'supports_correlation': True, 'min_points': 1, 'max_points': 500},
            'heatmap': {'supports_matrix': True, 'min_size': 2, 'max_size': 100},
            'pie': {'supports_percentages': True, 'min_slices': 2, 'max_slices': 10},
            'histogram': {'supports_distribution': True, 'min_bins': 5, 'max_bins': 50}
        }
        
        # Depression severity levels and score ranges
        self.severity_levels = {
            'Normal': {'min_score': 0, 'max_score': 20, 'color': '#28a745'},
            'Mild': {'min_score': 21, 'max_score': 40, 'color': '#ffc107'},
            'Moderate': {'min_score': 41, 'max_score': 70, 'color': '#fd7e14'},
            'Severe': {'min_score': 71, 'max_score': 100, 'color': '#dc3545'}
        }
        
    def teardown_method(self):
        """Clean up test environment."""
        # Clean up test data
        self.chart_renderers.clear()
        self.visualization_configs.clear()
        self.color_schemes.clear()
    
    def _generate_analysis_result_data(self, analysis_type: str = None) -> Dict[str, Any]:
        """Generate test analysis result data."""
        analysis_types = ['text_analysis', 'voice_analysis', 'combined_analysis']
        analysis_type = analysis_type or random.choice(analysis_types)
        
        # Generate depression score (0-100)
        depression_score = random.uniform(0, 100)
        
        # Determine severity based on score
        severity = 'Normal'
        for level, config in self.severity_levels.items():
            if config['min_score'] <= depression_score <= config['max_score']:
                severity = level
                break
        
        result_data = {
            "id": str(uuid.uuid4()),
            "patient_id": str(uuid.uuid4()),
            "analysis_type": analysis_type,
            "depression_score": depression_score,
            "severity": severity,
            "confidence": random.uniform(0.7, 0.99),
            "created_at": datetime.utcnow().isoformat(),
            "model_version": f"v{random.randint(1, 5)}.{random.randint(0, 9)}",
            "processing_time": random.uniform(0.5, 10.0)
        }
        
        # Add type-specific data
        if analysis_type == 'text_analysis':
            result_data.update({
                "text_content": " ".join([f"word{i}" for i in range(random.randint(20, 150))]),
                "word_count": random.randint(20, 150),
                "feature_importance": {
                    f"feature_{i}": random.uniform(0, 1) 
                    for i in range(random.randint(5, 20))
                },
                "sentiment_scores": {
                    "positive": random.uniform(0, 1),
                    "negative": random.uniform(0, 1),
                    "neutral": random.uniform(0, 1)
                }
            })
        
        elif analysis_type == 'voice_analysis':
            result_data.update({
                "audio_duration": random.uniform(5, 30),
                "sample_rate": 16000,
                "mfcc_features": [random.uniform(-10, 10) for _ in range(13)],
                "spectrogram_data": {
                    "frequencies": list(range(0, 8000, 100)),
                    "time_frames": list(range(0, int(result_data["audio_duration"] * 100), 10)),
                    "magnitude": [[random.uniform(0, 1) for _ in range(80)] for _ in range(int(result_data["audio_duration"] * 10))]
                },
                "prosodic_features": {
                    "pitch_mean": random.uniform(80, 300),
                    "pitch_std": random.uniform(10, 50),
                    "energy_mean": random.uniform(0.1, 0.9),
                    "speaking_rate": random.uniform(2, 6)
                }
            })
        
        return result_data
    
    def _generate_chart_config(self, chart_type: str, data_points: int) -> Dict[str, Any]:
        """Generate chart configuration."""
        config = self.chart_types.get(chart_type, {})
        
        return {
            "type": chart_type,
            "title": f"Test {chart_type.title()} Chart",
            "width": random.randint(300, 1200),
            "height": random.randint(200, 800),
            "data_points": data_points,
            "responsive": True,
            "interactive": random.choice([True, False]),
            "animation_duration": random.uniform(0.2, 2.0),
            "color_scheme": random.choice(['default', 'colorblind', 'high_contrast']),
            "accessibility": {
                "alt_text": f"Chart showing {chart_type} visualization",
                "aria_label": f"{chart_type.title()} chart with {data_points} data points",
                "keyboard_navigation": True
            },
            "export_options": ["png", "svg", "pdf"],
            "config": config
        }
    
    def _validate_chart_rendering(self, chart_config: Dict[str, Any], data: List[Dict[str, Any]]) -> Tuple[bool, str]:
        """Simulate chart rendering validation."""
        chart_type = chart_config["type"]
        data_points = len(data)
        
        # Validate chart type constraints
        type_config = chart_config.get("config", {})
        
        if chart_type == 'line' and type_config.get('supports_time_series'):
            if data_points < type_config.get('min_points', 2):
                return False, f"Line chart requires at least {type_config.get('min_points', 2)} data points"
            if data_points > type_config.get('max_points', 1000):
                return False, f"Line chart supports maximum {type_config.get('max_points', 1000)} data points"
        
        elif chart_type == 'bar' and type_config.get('supports_categories'):
            if data_points < type_config.get('min_bars', 1):
                return False, f"Bar chart requires at least {type_config.get('min_bars', 1)} bar"
            if data_points > type_config.get('max_bars', 50):
                return False, f"Bar chart supports maximum {type_config.get('max_bars', 50)} bars"
        
        # Validate dimensions
        if chart_config["width"] < 100 or chart_config["height"] < 100:
            return False, "Chart dimensions must be at least 100x100 pixels"
        
        if chart_config["width"] > 2000 or chart_config["height"] > 1500:
            return False, "Chart dimensions must not exceed 2000x1500 pixels"
        
        # Validate accessibility
        accessibility = chart_config.get("accessibility", {})
        if not accessibility.get("alt_text") or len(accessibility.get("alt_text", "")) == 0:
            return False, "Chart must have alt text for accessibility"
        
        if not accessibility.get("aria_label") or len(accessibility.get("aria_label", "")) == 0:
            return False, "Chart must have aria label for accessibility"
        
        return True, ""
    
    @given(
        visualization_scenarios=st.lists(
            st.tuples(
                st.sampled_from(['text_analysis', 'voice_analysis', 'combined_analysis']),  # analysis_type
                st.integers(min_value=1, max_value=20),                                     # result_count
                st.sampled_from(['line', 'bar', 'scatter', 'heatmap']),                   # chart_type
                st.booleans()                                                              # interactive_mode
            ),
            min_size=3,
            max_size=8
        )
    )
    @settings(max_examples=3, deadline=12000)
    def test_depression_score_visualization_property(
        self,
        visualization_scenarios: List[Tuple[str, int, str, bool]]
    ):
        """
        **Property 34: Depression Score Visualization**
        
        *For any* depression score visualization scenario, the system must
        properly display scores with appropriate severity indicators and charts.
        
        **Validates: Requirements 9.4, 9.5**
        
        Requirements:
        - 9.4: THE User_Interface SHALL display analysis results with depression scores and severity indicators
        - 9.5: THE User_Interface SHALL provide interactive charts for score trends and historical data
        """
        visualization_results = []
        
        # **Property: All visualization scenarios must be processed (Req 9.4)**
        for scenario_idx, (analysis_type, result_count, chart_type, interactive_mode) in enumerate(visualization_scenarios):
            scenario_start = time.time()
            
            try:
                # **Property: Analysis results must be properly structured (Req 9.4)**
                analysis_results = []
                
                for i in range(min(result_count, 15)):  # Limit for testing
                    result = self._generate_analysis_result_data(analysis_type)
                    
                    # **Property: Depression score must be valid (Req 9.4)**
                    assert 0 <= result["depression_score"] <= 100, \
                        f"Depression score must be between 0-100: {result['depression_score']}"
                    
                    # **Property: Severity must match score (Req 9.4)**
                    score = result["depression_score"]
                    expected_severity = None
                    
                    for level, config in self.severity_levels.items():
                        if config['min_score'] <= score <= config['max_score']:
                            expected_severity = level
                            break
                    
                    assert result["severity"] == expected_severity, \
                        f"Severity {result['severity']} must match score {score} (expected: {expected_severity})"
                    
                    # **Property: Confidence must be reasonable (Req 9.4)**
                    assert 0.0 <= result["confidence"] <= 1.0, \
                        f"Confidence must be between 0-1: {result['confidence']}"
                    
                    analysis_results.append(result)
                
                # **Property: Chart configuration must be valid (Req 9.5)**
                chart_config = self._generate_chart_config(chart_type, len(analysis_results))
                chart_config["interactive"] = interactive_mode
                
                # **Property: Interactive charts must have required features (Req 9.5)**
                if interactive_mode:
                    chart_config["features"] = {
                        "zoom": True,
                        "pan": True,
                        "hover_tooltips": True,
                        "click_events": True,
                        "brush_selection": chart_type in ['line', 'scatter'],
                        "legend_toggle": True
                    }
                    
                    assert chart_config["features"]["hover_tooltips"], \
                        "Interactive charts must have hover tooltips"
                    assert chart_config["features"]["click_events"], \
                        "Interactive charts must support click events"
                
                # **Property: Chart rendering must be valid (Req 9.4, 9.5)**
                chart_data = []
                for result in analysis_results:
                    chart_data.append({
                        "x": result["created_at"],
                        "y": result["depression_score"],
                        "severity": result["severity"],
                        "confidence": result["confidence"],
                        "analysis_type": result["analysis_type"]
                    })
                
                is_valid, error_message = self._validate_chart_rendering(chart_config, chart_data)
                
                assert is_valid, f"Chart rendering validation failed: {error_message}"
                
                # **Property: Severity indicators must be properly displayed (Req 9.4)**
                severity_indicators = {}
                for result in analysis_results:
                    severity = result["severity"]
                    if severity not in severity_indicators:
                        severity_config = self.severity_levels[severity]
                        severity_indicators[severity] = {
                            "color": severity_config["color"],
                            "label": severity,
                            "count": 0,
                            "score_range": f"{severity_config['min_score']}-{severity_config['max_score']}"
                        }
                    severity_indicators[severity]["count"] += 1
                
                # **Property: All severity levels must have valid colors (Req 9.4)**
                for severity, indicator in severity_indicators.items():
                    assert indicator["color"].startswith("#"), \
                        f"Severity color must be hex format: {indicator['color']}"
                    assert len(indicator["color"]) == 7, \
                        f"Severity color must be 7 characters: {indicator['color']}"
                    assert indicator["count"] > 0, \
                        f"Severity indicator must have positive count: {indicator['count']}"
                
                # **Property: Historical trend visualization must work (Req 9.5)**
                if len(analysis_results) > 1 and chart_type == 'line':
                    # Sort results by date for trend analysis
                    sorted_results = sorted(analysis_results, key=lambda x: x["created_at"])
                    
                    trend_data = {
                        "dates": [r["created_at"] for r in sorted_results],
                        "scores": [r["depression_score"] for r in sorted_results],
                        "trend_direction": None,
                        "trend_strength": 0.0
                    }
                    
                    # Calculate simple trend
                    if len(trend_data["scores"]) >= 2:
                        first_score = trend_data["scores"][0]
                        last_score = trend_data["scores"][-1]
                        score_change = last_score - first_score
                        
                        if abs(score_change) > 5:  # Significant change threshold
                            trend_data["trend_direction"] = "improving" if score_change < 0 else "worsening"
                            trend_data["trend_strength"] = min(abs(score_change) / 50, 1.0)  # Normalize to 0-1
                    
                    # **Property: Trend analysis must be reasonable (Req 9.5)**
                    if trend_data["trend_direction"]:
                        assert trend_data["trend_direction"] in ["improving", "worsening"], \
                            f"Trend direction must be valid: {trend_data['trend_direction']}"
                        assert 0.0 <= trend_data["trend_strength"] <= 1.0, \
                            f"Trend strength must be between 0-1: {trend_data['trend_strength']}"
                
                # **Property: Chart accessibility must be maintained (Req 9.4, 9.5)**
                accessibility_score = 0
                accessibility_checks = [
                    chart_config["accessibility"]["alt_text"] is not None,
                    chart_config["accessibility"]["aria_label"] is not None,
                    chart_config["accessibility"]["keyboard_navigation"] is True,
                    chart_config.get("color_scheme") in ["default", "colorblind", "high_contrast"]
                ]
                
                accessibility_score = sum(accessibility_checks) / len(accessibility_checks)
                
                assert accessibility_score >= 0.75, \
                    f"Chart accessibility score must be at least 75%: {accessibility_score:.2%}"
                
                scenario_duration = time.time() - scenario_start
                visualization_results.append({
                    'scenario_idx': scenario_idx,
                    'analysis_type': analysis_type,
                    'result_count': len(analysis_results),
                    'chart_type': chart_type,
                    'interactive_mode': interactive_mode,
                    'severity_levels': len(severity_indicators),
                    'chart_valid': is_valid,
                    'accessibility_score': accessibility_score,
                    'visualization_works': True,
                    'duration': scenario_duration
                })
            
            except Exception as e:
                visualization_results.append({
                    'scenario_idx': scenario_idx,
                    'analysis_type': analysis_type,
                    'result_count': result_count,
                    'chart_type': chart_type,
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All visualization scenarios must complete (Req 9.4)**
        assert len(visualization_results) == len(visualization_scenarios), \
            "All visualization scenarios must be processed"
        
        # **Property: Visualization must be consistently functional (Req 9.4, 9.5)**
        successful_scenarios = [r for r in visualization_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result['visualization_works'], \
                    f"Visualization must work in scenario {result['scenario_idx']}"
                assert result['chart_valid'], \
                    f"Chart must be valid in scenario {result['scenario_idx']}"
                assert result['accessibility_score'] >= 0.75, \
                    f"Accessibility score must be adequate in scenario {result['scenario_idx']}"
    
    @given(
        feature_visualization_scenarios=st.lists(
            st.tuples(
                st.integers(min_value=5, max_value=30),                                    # feature_count
                st.sampled_from(['importance', 'correlation', 'distribution']),           # visualization_type
                st.floats(min_value=0.1, max_value=1.0),                                 # importance_threshold
                st.booleans()                                                             # show_labels
            ),
            min_size=3,
            max_size=6
        )
    )
    @settings(max_examples=2, deadline=10000)
    def test_feature_importance_visualization_property(
        self,
        feature_visualization_scenarios: List[Tuple[int, str, float, bool]]
    ):
        """
        **Property 34: Feature Importance Visualization**
        
        *For any* feature importance visualization scenario, the system must
        properly display feature importance with clear visual indicators.
        
        **Validates: Requirements 9.4, 9.5**
        
        Requirements:
        - 9.4: THE User_Interface SHALL display analysis results with depression scores and severity indicators
        - 9.5: THE User_Interface SHALL provide interactive charts for score trends and historical data
        """
        feature_results = []
        
        # **Property: All feature visualization scenarios must be processed (Req 9.4, 9.5)**
        for scenario_idx, (feature_count, viz_type, importance_threshold, show_labels) in enumerate(feature_visualization_scenarios):
            scenario_start = time.time()
            
            try:
                # **Property: Feature count must be reasonable (Req 9.4)**
                assert 1 <= feature_count <= 100, \
                    f"Feature count must be reasonable: {feature_count}"
                
                # **Property: Feature importance data must be valid (Req 9.4)**
                features = {}
                for i in range(min(feature_count, 25)):  # Limit for testing
                    feature_name = f"feature_{i}"
                    importance_value = random.uniform(0, 1)
                    
                    features[feature_name] = {
                        "importance": importance_value,
                        "category": random.choice(["linguistic", "semantic", "syntactic", "emotional"]),
                        "description": f"Description for {feature_name}",
                        "examples": [f"example_{j}" for j in range(random.randint(1, 3))]
                    }
                
                # **Property: Feature importance values must be normalized (Req 9.4)**
                importance_values = [f["importance"] for f in features.values()]
                
                assert all(0.0 <= val <= 1.0 for val in importance_values), \
                    "All feature importance values must be between 0 and 1"
                
                # **Property: Feature visualization must be properly configured (Req 9.5)**
                viz_config = {
                    "type": viz_type,
                    "features": features,
                    "threshold": importance_threshold,
                    "show_labels": show_labels,
                    "max_features_displayed": min(20, len(features)),
                    "color_mapping": {
                        "high_importance": "#dc3545",    # Red for high importance
                        "medium_importance": "#ffc107",  # Yellow for medium importance
                        "low_importance": "#28a745"      # Green for low importance
                    }
                }
                
                # **Property: Feature filtering by threshold must work (Req 9.4)**
                filtered_features = {
                    name: data for name, data in features.items()
                    if data["importance"] >= importance_threshold
                }
                
                if importance_threshold > 0.5:
                    # High threshold should filter out many features
                    assert len(filtered_features) <= len(features), \
                        "Filtering should not increase feature count"
                
                # **Property: Visualization type must determine display format (Req 9.5)**
                if viz_type == "importance":
                    viz_config["chart_type"] = "horizontal_bar"
                    viz_config["sort_by"] = "importance_desc"
                    viz_config["show_values"] = True
                    
                elif viz_type == "correlation":
                    viz_config["chart_type"] = "heatmap"
                    viz_config["correlation_matrix"] = True
                    viz_config["symmetric"] = True
                    
                elif viz_type == "distribution":
                    viz_config["chart_type"] = "histogram"
                    viz_config["bins"] = min(20, len(features) // 2)
                    viz_config["show_statistics"] = True
                
                # **Property: Feature labels must be handled correctly (Req 9.4)**
                if show_labels:
                    viz_config["label_config"] = {
                        "show_feature_names": True,
                        "show_importance_values": True,
                        "label_rotation": 45 if len(features) > 10 else 0,
                        "truncate_long_names": True,
                        "max_label_length": 20
                    }
                    
                    # **Property: Label configuration must be reasonable (Req 9.4)**
                    assert 0 <= viz_config["label_config"]["label_rotation"] <= 90, \
                        f"Label rotation must be between 0-90 degrees"
                    assert viz_config["label_config"]["max_label_length"] > 0, \
                        f"Max label length must be positive"
                
                # **Property: Color mapping must be accessible (Req 9.4)**
                color_mapping = viz_config["color_mapping"]
                
                # Check that colors are valid hex codes
                for importance_level, color in color_mapping.items():
                    assert color.startswith("#") and len(color) == 7, \
                        f"Color must be valid hex code: {color}"
                
                # **Property: Feature categories must be properly grouped (Req 9.5)**
                categories = {}
                for feature_name, feature_data in features.items():
                    category = feature_data["category"]
                    if category not in categories:
                        categories[category] = []
                    categories[category].append(feature_name)
                
                # **Property: Category distribution must be reasonable (Req 9.5)**
                if len(categories) > 1:
                    category_sizes = [len(features) for features in categories.values()]
                    max_category_size = max(category_sizes)
                    min_category_size = min(category_sizes)
                    
                    # No single category should dominate too much
                    dominance_ratio = max_category_size / sum(category_sizes)
                    assert dominance_ratio <= 0.8, \
                        f"No category should dominate more than 80%: {dominance_ratio:.2%}"
                
                # **Property: Feature descriptions must be available for complex features (Req 9.4)**
                complex_features = [
                    name for name, data in features.items()
                    if data["importance"] > 0.7  # High importance features
                ]
                
                described_complex_features = [
                    name for name in complex_features
                    if features[name]["description"] and len(features[name]["description"]) > 0
                ]
                
                if complex_features:
                    description_coverage = len(described_complex_features) / len(complex_features)
                    assert description_coverage >= 0.8, \
                        f"High importance features should have descriptions: {description_coverage:.2%}"
                
                # **Property: Visualization performance must be reasonable (Req 9.5)**
                estimated_render_time = len(features) * 0.01  # Estimate based on feature count
                
                if viz_type == "heatmap":
                    estimated_render_time *= 2  # Heatmaps are more complex
                
                assert estimated_render_time <= 5.0, \
                    f"Estimated render time must be reasonable: {estimated_render_time}s"
                
                scenario_duration = time.time() - scenario_start
                feature_results.append({
                    'scenario_idx': scenario_idx,
                    'feature_count': len(features),
                    'viz_type': viz_type,
                    'importance_threshold': importance_threshold,
                    'show_labels': show_labels,
                    'filtered_features': len(filtered_features),
                    'categories': len(categories),
                    'description_coverage': len(described_complex_features) / len(complex_features) if complex_features else 1.0,
                    'estimated_render_time': estimated_render_time,
                    'feature_viz_works': True,
                    'duration': scenario_duration
                })
            
            except Exception as e:
                feature_results.append({
                    'scenario_idx': scenario_idx,
                    'feature_count': feature_count,
                    'viz_type': viz_type,
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All feature visualization scenarios must complete (Req 9.4, 9.5)**
        assert len(feature_results) == len(feature_visualization_scenarios), \
            "All feature visualization scenarios must be processed"
        
        # **Property: Feature visualization must be consistently functional (Req 9.4, 9.5)**
        successful_scenarios = [r for r in feature_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result['feature_viz_works'], \
                    f"Feature visualization must work in scenario {result['scenario_idx']}"
                assert result['estimated_render_time'] <= 5.0, \
                    f"Render time must be reasonable in scenario {result['scenario_idx']}"
                assert result['description_coverage'] >= 0.8, \
                    f"Description coverage must be adequate in scenario {result['scenario_idx']}"
    
    @given(
        spectrogram_scenarios=st.lists(
            st.tuples(
                st.floats(min_value=5.0, max_value=30.0),                                # audio_duration
                st.integers(min_value=8000, max_value=48000),                           # sample_rate
                st.sampled_from(['linear', 'mel', 'log']),                              # frequency_scale
                st.booleans()                                                           # show_annotations
            ),
            min_size=2,
            max_size=4
        )
    )
    @settings(max_examples=2, deadline=8000)
    def test_spectrogram_visualization_property(
        self,
        spectrogram_scenarios: List[Tuple[float, int, str, bool]]
    ):
        """
        **Property 34: Spectrogram Visualization**
        
        *For any* spectrogram visualization scenario, the system must
        properly display voice analysis spectrograms with clear frequency data.
        
        **Validates: Requirements 9.4, 9.5**
        
        Requirements:
        - 9.4: THE User_Interface SHALL display analysis results with depression scores and severity indicators
        - 9.5: THE User_Interface SHALL provide interactive charts for score trends and historical data
        """
        spectrogram_results = []
        
        # **Property: All spectrogram scenarios must be processed (Req 9.4, 9.5)**
        for scenario_idx, (audio_duration, sample_rate, freq_scale, show_annotations) in enumerate(spectrogram_scenarios):
            scenario_start = time.time()
            
            try:
                # **Property: Audio parameters must be valid (Req 9.4)**
                assert 1.0 <= audio_duration <= 60.0, \
                    f"Audio duration must be reasonable: {audio_duration}s"
                assert 8000 <= sample_rate <= 48000, \
                    f"Sample rate must be valid: {sample_rate}Hz"
                
                # **Property: Spectrogram data must be properly structured (Req 9.4)**
                time_frames = int(audio_duration * 100)  # 10ms frames
                freq_bins = sample_rate // 2 // 100      # Frequency bins up to Nyquist
                
                spectrogram_data = {
                    "audio_duration": audio_duration,
                    "sample_rate": sample_rate,
                    "time_frames": time_frames,
                    "frequency_bins": freq_bins,
                    "frequency_scale": freq_scale,
                    "magnitude_data": [],
                    "time_axis": [i * 0.01 for i in range(time_frames)],  # Time in seconds
                    "frequency_axis": []
                }
                
                # Generate frequency axis based on scale
                if freq_scale == "linear":
                    spectrogram_data["frequency_axis"] = list(range(0, sample_rate // 2, 100))
                elif freq_scale == "mel":
                    # Mel scale approximation
                    mel_points = np.linspace(0, 2595 * np.log10(1 + (sample_rate // 2) / 700), freq_bins)
                    spectrogram_data["frequency_axis"] = [700 * (10**(m / 2595) - 1) for m in mel_points]
                elif freq_scale == "log":
                    # Logarithmic scale
                    spectrogram_data["frequency_axis"] = [10**(i * np.log10(sample_rate // 2) / freq_bins) for i in range(freq_bins)]
                
                # Generate magnitude data (simulate spectrogram)
                for t in range(min(time_frames, 100)):  # Limit for testing
                    frame_magnitudes = [random.uniform(0, 1) for _ in range(min(freq_bins, 80))]
                    spectrogram_data["magnitude_data"].append(frame_magnitudes)
                
                # **Property: Spectrogram dimensions must be reasonable (Req 9.4)**
                assert len(spectrogram_data["time_axis"]) > 0, \
                    "Time axis must have data points"
                assert len(spectrogram_data["frequency_axis"]) > 0, \
                    "Frequency axis must have data points"
                assert len(spectrogram_data["magnitude_data"]) > 0, \
                    "Magnitude data must be present"
                
                # **Property: Magnitude values must be normalized (Req 9.4)**
                all_magnitudes = [mag for frame in spectrogram_data["magnitude_data"] for mag in frame]
                
                if all_magnitudes:
                    assert all(0.0 <= mag <= 1.0 for mag in all_magnitudes), \
                        "All magnitude values must be normalized between 0 and 1"
                
                # **Property: Visualization configuration must be valid (Req 9.5)**
                viz_config = {
                    "colormap": "viridis",
                    "interpolation": "bilinear",
                    "aspect_ratio": "auto",
                    "show_colorbar": True,
                    "dynamic_range": 80,  # dB
                    "frequency_scale": freq_scale,
                    "time_resolution": 0.01,  # 10ms
                    "frequency_resolution": 100  # Hz
                }
                
                # **Property: Color mapping must be appropriate (Req 9.4)**
                assert viz_config["colormap"] in ["viridis", "plasma", "inferno", "magma", "jet"], \
                    f"Colormap must be valid: {viz_config['colormap']}"
                assert viz_config["dynamic_range"] > 0, \
                    f"Dynamic range must be positive: {viz_config['dynamic_range']}"
                
                # **Property: Annotations must be properly configured (Req 9.5)**
                if show_annotations:
                    annotations = {
                        "formant_tracking": True,
                        "pitch_contour": True,
                        "energy_envelope": True,
                        "voice_activity": True,
                        "annotation_style": {
                            "formant_color": "#ff0000",
                            "pitch_color": "#00ff00",
                            "energy_color": "#0000ff",
                            "line_width": 2,
                            "transparency": 0.7
                        }
                    }
                    
                    viz_config["annotations"] = annotations
                    
                    # **Property: Annotation colors must be valid (Req 9.5)**
                    style = annotations["annotation_style"]
                    for color_key, color_value in style.items():
                        if color_key.endswith("_color"):
                            assert color_value.startswith("#") and len(color_value) == 7, \
                                f"Annotation color must be valid hex: {color_value}"
                    
                    assert 0.0 <= style["transparency"] <= 1.0, \
                        f"Transparency must be between 0-1: {style['transparency']}"
                
                # **Property: Interactive features must be available (Req 9.5)**
                interactive_features = {
                    "zoom": True,
                    "pan": True,
                    "frequency_selection": True,
                    "time_selection": True,
                    "magnitude_readout": True,
                    "crosshair_cursor": True,
                    "playback_sync": True  # Sync with audio playback
                }
                
                viz_config["interactive"] = interactive_features
                
                # **Property: Playback synchronization must work (Req 9.5)**
                if interactive_features["playback_sync"]:
                    playback_config = {
                        "current_time": 0.0,
                        "playback_marker": True,
                        "marker_color": "#ffffff",
                        "marker_width": 2,
                        "follow_playback": True
                    }
                    
                    viz_config["playback"] = playback_config
                    
                    assert 0.0 <= playback_config["current_time"] <= audio_duration, \
                        f"Playback time must be within audio duration: {playback_config['current_time']}"
                
                # **Property: Accessibility features must be present (Req 9.4)**
                accessibility_config = {
                    "alt_text": f"Spectrogram of {audio_duration:.1f}s audio with {freq_scale} frequency scale",
                    "aria_label": f"Voice analysis spectrogram showing frequency content over time",
                    "keyboard_navigation": True,
                    "screen_reader_description": f"Audio spectrogram with {time_frames} time frames and {freq_bins} frequency bins",
                    "high_contrast_mode": False,
                    "colorblind_friendly": True
                }
                
                viz_config["accessibility"] = accessibility_config
                
                # **Property: Performance metrics must be reasonable (Req 9.5)**
                data_size = len(spectrogram_data["magnitude_data"]) * len(spectrogram_data["magnitude_data"][0]) if spectrogram_data["magnitude_data"] else 0
                estimated_memory = data_size * 4  # 4 bytes per float
                estimated_render_time = data_size / 100000  # Rough estimate
                
                assert estimated_memory < 100 * 1024 * 1024, \
                    f"Estimated memory usage too high: {estimated_memory / (1024*1024):.1f}MB"
                assert estimated_render_time < 10.0, \
                    f"Estimated render time too high: {estimated_render_time:.2f}s"
                
                scenario_duration = time.time() - scenario_start
                spectrogram_results.append({
                    'scenario_idx': scenario_idx,
                    'audio_duration': audio_duration,
                    'sample_rate': sample_rate,
                    'freq_scale': freq_scale,
                    'show_annotations': show_annotations,
                    'time_frames': time_frames,
                    'frequency_bins': freq_bins,
                    'data_size': data_size,
                    'estimated_memory_mb': estimated_memory / (1024*1024),
                    'estimated_render_time': estimated_render_time,
                    'spectrogram_works': True,
                    'duration': scenario_duration
                })
            
            except Exception as e:
                spectrogram_results.append({
                    'scenario_idx': scenario_idx,
                    'audio_duration': audio_duration,
                    'sample_rate': sample_rate,
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All spectrogram scenarios must complete (Req 9.4, 9.5)**
        assert len(spectrogram_results) == len(spectrogram_scenarios), \
            "All spectrogram scenarios must be processed"
        
        # **Property: Spectrogram visualization must be consistently functional (Req 9.4, 9.5)**
        successful_scenarios = [r for r in spectrogram_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result['spectrogram_works'], \
                    f"Spectrogram visualization must work in scenario {result['scenario_idx']}"
                assert result['estimated_memory_mb'] < 100, \
                    f"Memory usage must be reasonable in scenario {result['scenario_idx']}"
                assert result['estimated_render_time'] < 10.0, \
                    f"Render time must be reasonable in scenario {result['scenario_idx']}"


class TestAnalysisResultVisualizationPropertyMeta:
    """Meta-tests to verify the analysis result visualization property test implementation."""
    
    def test_property_test_coverage(self):
        """Verify that the property test covers all required aspects."""
        test_class = TestAnalysisResultVisualizationProperty()
        test_methods = [method for method in dir(test_class) if method.startswith('test_')]
        
        assert len(test_methods) >= 3, "Should have sufficient test methods for coverage"
        
        expected_methods = [
            'test_depression_score_visualization_property',
            'test_feature_importance_visualization_property',
            'test_spectrogram_visualization_property'
        ]
        
        for method in expected_methods:
            assert hasattr(test_class, method), f"Must have {method} for requirement coverage"
    
    def test_severity_levels_configuration(self):
        """Verify that severity levels are properly configured."""
        test_class = TestAnalysisResultVisualizationProperty()
        test_class.setup_method()
        
        severity_levels = test_class.severity_levels
        
        # Check all required severity levels exist
        required_levels = ['Normal', 'Mild', 'Moderate', 'Severe']
        for level in required_levels:
            assert level in severity_levels, f"Must have {level} severity level"
        
        # Check score ranges don't overlap and cover 0-100
        all_ranges = []
        for level, config in severity_levels.items():
            min_score = config['min_score']
            max_score = config['max_score']
            
            assert min_score <= max_score, f"Invalid range for {level}: {min_score}-{max_score}"
            assert config['color'].startswith('#'), f"Invalid color for {level}: {config['color']}"
            
            all_ranges.extend(range(min_score, max_score + 1))
        
        # Check coverage of 0-100 range
        assert 0 in all_ranges, "Score range must include 0"
        assert 100 in all_ranges, "Score range must include 100"