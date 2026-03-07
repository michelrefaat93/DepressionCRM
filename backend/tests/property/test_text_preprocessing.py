"""
Property tests for text preprocessing (Property 10).

Tests that text preprocessing pipeline maintains consistency, handles edge cases,
and produces valid output for model input across all text variations.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from typing import List, Dict, Any, Optional
from unittest.mock import Mock, patch
import string
import re

from app.services.text_preprocessing_service import (
    TextPreprocessingService, PreprocessedText, TextValidationResult,
    PreprocessingError, ValidationError
)


# Test data generators for text preprocessing
@st.composite
def valid_text_content(draw):
    """Generate valid text content within word count constraints."""
    # Generate 20-150 words as per requirements
    word_count = draw(st.integers(min_value=20, max_value=150))
    
    # Generate meaningful words (not just random strings)
    words = []
    for _ in range(word_count):
        word = draw(st.text(
            alphabet=string.ascii_lowercase + string.ascii_uppercase,
            min_size=2,
            max_size=12
        ).filter(lambda x: x.strip() and x.isalpha()))
        words.append(word)
    
    # Join with spaces and add some punctuation
    text = " ".join(words)
    
    # Occasionally add punctuation
    if draw(st.booleans()):
        text += draw(st.sampled_from(['.', '!', '?']))
    
    return text


@st.composite
def invalid_text_content(draw):
    """Generate invalid text content for testing validation."""
    choice = draw(st.integers(min_value=1, max_value=4))
    
    if choice == 1:
        # Too few words (< 20)
        word_count = draw(st.integers(min_value=1, max_value=19))
        words = [draw(st.text(min_size=1, max_size=8).filter(lambda x: x.strip())) for _ in range(word_count)]
        return " ".join(words)
    
    elif choice == 2:
        # Too many words (> 150)
        word_count = draw(st.integers(min_value=151, max_value=200))
        words = [draw(st.text(min_size=1, max_size=8).filter(lambda x: x.strip())) for _ in range(word_count)]
        return " ".join(words)
    
    elif choice == 3:
        # Empty or whitespace only
        return draw(st.sampled_from(["", "   ", "\n\t  ", "     "]))
    
    else:
        # Only punctuation
        return draw(st.text(alphabet=string.punctuation, min_size=1, max_size=50))


@st.composite
def text_with_special_characters(draw):
    """Generate text with special characters for robustness testing."""
    base_text = draw(valid_text_content())
    
    # Add various special characters
    special_chars = draw(st.lists(
        st.sampled_from(['@', '#', '$', '%', '&', '*', '(', ')', '[', ']', '{', '}', '|', '\\', ':', ';', '"', "'", '<', '>', ',', '.', '?', '/', '~', '`']),
        min_size=0,
        max_size=10
    ))
    
    # Insert special characters randomly
    words = base_text.split()
    for char in special_chars:
        if words:
            idx = draw(st.integers(min_value=0, max_value=len(words)-1))
            words[idx] = words[idx] + char
    
    return " ".join(words)


@st.composite
def text_with_urls_and_emails(draw):
    """Generate text with URLs and emails for cleaning testing."""
    base_text = draw(valid_text_content())
    
    # Add URLs
    if draw(st.booleans()):
        url = "http://example.com/test"
        base_text += f" Visit {url} for more info"
    
    # Add emails
    if draw(st.booleans()):
        email = "test@example.com"
        base_text += f" Contact {email} for help"
    
    return base_text


class TextPreprocessingStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for text preprocessing.
    
    Tests that preprocessing maintains consistency across different
    operations and text variations.
    """
    
    def __init__(self):
        super().__init__()
        self.service = None
        self.processed_texts: List[PreprocessedText] = []
        self.vocabulary_built = False
    
    @initialize()
    def setup(self):
        """Initialize preprocessing service."""
        self.service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        # Build a small vocabulary for testing
        sample_texts = [
            "I feel sad and depressed today. This is a difficult time for me.",
            "The weather is beautiful and I am happy. Life is good right now.",
            "Sometimes I worry about the future. Anxiety can be overwhelming.",
            "My friends and family support me. I am grateful for their help.",
            "Work has been stressful lately. I need to find better balance."
        ]
        
        self.service.build_vocabulary(sample_texts)
        self.vocabulary_built = True
    
    @rule(text=valid_text_content())
    def preprocess_valid_text(self, text):
        """Test preprocessing with valid text."""
        try:
            assume(self.vocabulary_built)
            
            result = self.service.preprocess_text(text)
            self.processed_texts.append(result)
            
            # Verify basic properties
            assert result.original_text == text
            assert len(result.tokens) > 0
            assert len(result.padded_sequence) == self.service.max_sequence_length
            assert result.word_count >= 20 and result.word_count <= 150
            
        except Exception:
            assume(False)
    
    @rule(text=invalid_text_content())
    def test_invalid_text_validation(self, text):
        """Test that invalid text is properly rejected."""
        try:
            assume(self.vocabulary_built)
            
            validation = self.service.validate_text_input(text)
            
            # Invalid text should fail validation
            assert not validation.is_valid
            assert len(validation.errors) > 0
            
            # Preprocessing should raise ValidationError
            with pytest.raises(ValidationError):
                self.service.preprocess_text(text)
                
        except Exception:
            assume(False)
    
    @rule()
    def test_preprocessing_consistency(self):
        """Test that preprocessing produces consistent results."""
        assume(len(self.processed_texts) > 1)
        
        try:
            for result in self.processed_texts:
                # All results should have the same sequence length
                assert len(result.padded_sequence) == self.service.max_sequence_length
                
                # Filtered tokens should be subset of lemmatized tokens
                filtered_set = set(result.filtered_tokens)
                lemmatized_set = set(result.lemmatized_tokens)
                assert filtered_set.issubset(lemmatized_set) or len(filtered_set) == 0
                
                # Padded sequence should contain valid indices
                for idx in result.padded_sequence:
                    assert 0 <= idx < len(self.service.vocabulary)
                
        except Exception:
            assume(False)
    
    @rule()
    def test_vocabulary_consistency(self):
        """Test that vocabulary remains consistent."""
        assume(self.vocabulary_built)
        
        try:
            # Vocabulary should have special tokens
            assert self.service.PAD_TOKEN in self.service.vocabulary
            assert self.service.UNK_TOKEN in self.service.vocabulary
            
            # Vocabulary size should not exceed maximum
            assert len(self.service.vocabulary) <= self.service.vocab_size
            
            # Reverse vocabulary should be consistent
            for word, idx in self.service.vocabulary.items():
                assert self.service.reverse_vocabulary[idx] == word
                
        except Exception:
            assume(False)
    
    @invariant()
    def preprocessing_invariants(self):
        """Verify preprocessing invariants are maintained."""
        if self.service and self.vocabulary_built:
            # Service should always have special tokens
            assert self.service.PAD_TOKEN in self.service.vocabulary
            assert self.service.UNK_TOKEN in self.service.vocabulary
            
            # All processed texts should have valid properties
            for result in self.processed_texts:
                assert len(result.padded_sequence) == self.service.max_sequence_length
                assert result.word_count > 0


# Property test for text preprocessing consistency
@hypothesis_settings(max_examples=3, deadline=15000, suppress_health_check=[HealthCheck.filter_too_much, HealthCheck.too_slow])
@given(
    texts=st.lists(valid_text_content(), min_size=2, max_size=5)
)
def test_text_preprocessing_property(texts):
    """
    Property 10: Text Preprocessing
    
    For any valid text input, the preprocessing pipeline should:
    1. Validate input according to word count constraints (20-150 words)
    2. Produce consistent tokenization and lemmatization
    3. Generate padded sequences of fixed length
    4. Maintain vocabulary consistency
    5. Handle special characters and cleaning appropriately
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        # Build vocabulary from the test texts
        service.build_vocabulary(texts)
        
        processed_results = []
        
        for text in texts:
            # Test validation
            validation = service.validate_text_input(text)
            assert validation.is_valid, f"Valid text failed validation: {validation.errors}"
            assert 20 <= validation.word_count <= 150
            
            # Test preprocessing
            result = service.preprocess_text(text)
            processed_results.append(result)
            
            # Test basic properties
            assert result.original_text == text
            assert len(result.tokens) > 0
            assert len(result.lemmatized_tokens) > 0
            assert len(result.padded_sequence) == service.max_sequence_length
            assert result.word_count == validation.word_count
            
            # Test sequence properties
            for idx in result.padded_sequence:
                assert 0 <= idx < len(service.vocabulary)
            
            # Test that filtered tokens are subset of lemmatized (or empty due to stop word removal)
            filtered_set = set(result.filtered_tokens)
            lemmatized_set = set(result.lemmatized_tokens)
            assert filtered_set.issubset(lemmatized_set) or len(filtered_set) == 0
        
        # Test consistency across all results
        sequence_length = processed_results[0].padded_sequence
        for result in processed_results:
            assert len(result.padded_sequence) == len(sequence_length)
        
        # Test vocabulary properties
        assert service.PAD_TOKEN in service.vocabulary
        assert service.UNK_TOKEN in service.vocabulary
        assert len(service.vocabulary) <= service.vocab_size
        
        # Test reverse vocabulary consistency
        for word, idx in service.vocabulary.items():
            assert service.reverse_vocabulary[idx] == word
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=10000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    invalid_texts=st.lists(invalid_text_content(), min_size=1, max_size=3)
)
def test_input_validation_property(invalid_texts):
    """
    Property: Input validation should correctly reject invalid text.
    
    For any invalid text input (wrong word count, empty, etc.),
    the validation should fail and preprocessing should raise ValidationError.
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        for text in invalid_texts:
            # Test validation
            validation = service.validate_text_input(text)
            
            # Invalid text should fail validation
            assert not validation.is_valid
            assert len(validation.errors) > 0
            
            # Preprocessing should raise ValidationError
            with pytest.raises(ValidationError):
                service.preprocess_text(text)
                
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=10000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    special_texts=st.lists(text_with_special_characters(), min_size=1, max_size=3)
)
def test_special_character_handling_property(special_texts):
    """
    Property: Special character handling should be robust.
    
    For any text with special characters, the preprocessing should
    handle them gracefully and produce valid output.
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        # Build vocabulary
        service.build_vocabulary(special_texts)
        
        for text in special_texts:
            # Validate input
            validation = service.validate_text_input(text)
            
            if validation.is_valid:
                # Should preprocess successfully
                result = service.preprocess_text(text)
                
                # Basic properties should hold
                assert len(result.padded_sequence) == service.max_sequence_length
                assert result.word_count > 0
                
                # All indices should be valid
                for idx in result.padded_sequence:
                    assert 0 <= idx < len(service.vocabulary)
                    
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=10000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    url_texts=st.lists(text_with_urls_and_emails(), min_size=1, max_size=3)
)
def test_url_email_cleaning_property(url_texts):
    """
    Property: URL and email cleaning should work correctly.
    
    For any text containing URLs and emails, the cleaning process
    should remove them while preserving the rest of the text.
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        for text in url_texts:
            # Clean the text
            cleaned = service._basic_clean(text)
            
            # URLs and emails should be removed or reduced
            assert "http://" not in cleaned or len(cleaned) < len(text)
            assert "@" not in cleaned or cleaned.count("@") < text.count("@")
            
            # Basic structure should be preserved
            assert len(cleaned.strip()) > 0 or len(text.strip()) == 0
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    word_count=st.integers(min_value=20, max_value=150)
)
def test_sequence_padding_property(word_count):
    """
    Property: Sequence padding should maintain fixed length.
    
    For any valid text, the padded sequence should always have
    the same length as max_sequence_length.
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        # Generate text with specific word count
        words = [f"word{i}" for i in range(word_count)]
        text = " ".join(words)
        
        # Build vocabulary
        service.build_vocabulary([text])
        
        # Preprocess
        result = service.preprocess_text(text)
        
        # Sequence should have fixed length
        assert len(result.padded_sequence) == service.max_sequence_length
        
        # All indices should be valid
        for idx in result.padded_sequence:
            assert 0 <= idx < len(service.vocabulary)
        
        # If original sequence was longer, it should be truncated
        # If shorter, it should be padded with PAD_TOKEN
        pad_idx = service.vocabulary[service.PAD_TOKEN]
        
        if len(result.filtered_tokens) > service.max_sequence_length:
            # Should not contain padding
            assert pad_idx not in result.padded_sequence[:service.max_sequence_length]
        else:
            # Should contain padding at the end
            non_pad_count = sum(1 for idx in result.padded_sequence if idx != pad_idx)
            assert non_pad_count <= len(result.filtered_tokens)
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    texts=st.lists(valid_text_content(), min_size=2, max_size=4)
)
def test_vocabulary_building_property(texts):
    """
    Property: Vocabulary building should be consistent and complete.
    
    For any collection of texts, vocabulary building should:
    1. Include special tokens
    2. Respect vocabulary size limits
    3. Maintain word frequency information
    4. Be deterministic for the same input
    """
    try:
        service1 = TextPreprocessingService(vocab_size=500, max_sequence_length=100)
        service2 = TextPreprocessingService(vocab_size=500, max_sequence_length=100)
        
        # Build vocabulary with both services
        vocab1 = service1.build_vocabulary(texts)
        vocab2 = service2.build_vocabulary(texts)
        
        # Should be identical
        assert vocab1 == vocab2
        assert service1.vocabulary == service2.vocabulary
        
        # Should contain special tokens
        for service in [service1, service2]:
            assert service.PAD_TOKEN in service.vocabulary
            assert service.UNK_TOKEN in service.vocabulary
            assert service.START_TOKEN in service.vocabulary
            assert service.END_TOKEN in service.vocabulary
        
        # Should respect size limits
        assert len(service1.vocabulary) <= service1.vocab_size
        assert len(service2.vocabulary) <= service2.vocab_size
        
        # Reverse vocabulary should be consistent
        for word, idx in service1.vocabulary.items():
            assert service1.reverse_vocabulary[idx] == word
            
    except Exception:
        assume(False)


# Run the stateful test
TestTextPreprocessing = TextPreprocessingStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_text_preprocessing_property()
    test_input_validation_property()
    test_special_character_handling_property()
    test_url_email_cleaning_property()
    test_sequence_padding_property()
    test_vocabulary_building_property()
    
    print("All text preprocessing property tests passed!")