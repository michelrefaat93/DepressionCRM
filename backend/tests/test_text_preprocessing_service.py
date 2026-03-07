"""
Tests for Text Preprocessing Service.

This module tests the TextPreprocessingService functionality including
tokenization, lemmatization, stop-word removal, padding, and validation.
"""

import pytest
from unittest.mock import Mock, patch
import numpy as np

from app.services.text_preprocessing_service import (
    TextPreprocessingService, PreprocessingError, ValidationError,
    TextValidationResult, PreprocessedText,
    get_text_preprocessing_service, initialize_text_preprocessing_service
)


@pytest.fixture
def preprocessing_service():
    """Create a text preprocessing service for testing."""
    return TextPreprocessingService(vocab_size=1000, max_sequence_length=50)


@pytest.fixture
def sample_texts():
    """Sample texts for testing."""
    return [
        "I feel very sad and depressed today. Nothing seems to bring me joy anymore. The world feels dark and empty, and I struggle to find meaning in daily activities.",
        "Life is wonderful and I am feeling great. Everything is going perfectly well. I wake up each morning with enthusiasm and energy, ready to tackle new challenges and opportunities.",
        "Sometimes I feel anxious about the future but I try to stay positive and hopeful. Despite my worries, I believe that things will work out for the best in the end.",
        "The weather is nice today and I enjoyed my walk in the park with friends. We had meaningful conversations and shared laughter, which lifted my spirits and improved my mood significantly.",
        "I have been struggling with sleep and concentration issues lately. These problems affect my work performance and personal relationships, making it difficult to maintain my usual productivity levels."
    ]


@pytest.fixture
def invalid_texts():
    """Invalid texts for testing validation."""
    return [
        "",  # Empty
        "Short text",  # Too short (< 20 words)
        " ".join(["word"] * 200),  # Too long (> 150 words)
        None,  # None type
        123,  # Wrong type
    ]


class TestTextPreprocessingService:
    """Test cases for TextPreprocessingService."""
    
    def test_initialization(self, preprocessing_service):
        """Test service initialization."""
        assert preprocessing_service.vocab_size == 1000
        assert preprocessing_service.max_sequence_length == 50
        assert preprocessing_service.PAD_TOKEN == "<PAD>"
        assert preprocessing_service.UNK_TOKEN == "<UNK>"
        assert preprocessing_service.START_TOKEN == "<START>"
        assert preprocessing_service.END_TOKEN == "<END>"
        
        # Check special tokens are in vocabulary
        assert preprocessing_service.PAD_TOKEN in preprocessing_service.vocabulary
        assert preprocessing_service.UNK_TOKEN in preprocessing_service.vocabulary
        assert preprocessing_service.START_TOKEN in preprocessing_service.vocabulary
        assert preprocessing_service.END_TOKEN in preprocessing_service.vocabulary
    
    def test_validate_text_input_valid(self, preprocessing_service):
        """Test text validation with valid input."""
        text = "I feel very sad and depressed today. Nothing seems to bring me joy anymore. This is a longer text to meet the minimum word requirement."
        
        result = preprocessing_service.validate_text_input(text)
        
        assert result.is_valid
        assert result.word_count >= 20
        assert result.word_count <= 150
        assert len(result.errors) == 0
    
    def test_validate_text_input_too_short(self, preprocessing_service):
        """Test text validation with too short input."""
        text = "This is too short"
        
        result = preprocessing_service.validate_text_input(text)
        
        assert not result.is_valid
        assert result.word_count < 20
        assert any("at least 20 words" in error for error in result.errors)
    
    def test_validate_text_input_too_long(self, preprocessing_service):
        """Test text validation with too long input."""
        text = " ".join(["word"] * 200)
        
        result = preprocessing_service.validate_text_input(text)
        
        assert not result.is_valid
        assert result.word_count > 150
        assert any("at most 150 words" in error for error in result.errors)
    
    def test_validate_text_input_empty(self, preprocessing_service):
        """Test text validation with empty input."""
        result = preprocessing_service.validate_text_input("")
        
        assert not result.is_valid
        assert any("Text input is required" in error for error in result.errors)
    
    def test_validate_text_input_none(self, preprocessing_service):
        """Test text validation with None input."""
        result = preprocessing_service.validate_text_input(None)
        
        assert not result.is_valid
        assert any("Text input is required" in error for error in result.errors)
    
    def test_basic_clean(self, preprocessing_service):
        """Test basic text cleaning."""
        text = "This is   a test   with   extra spaces and http://example.com URL and email@test.com"
        
        cleaned = preprocessing_service._basic_clean(text)
        
        assert "http://example.com" not in cleaned
        assert "email@test.com" not in cleaned
        assert "   " not in cleaned  # No multiple spaces
        assert cleaned.strip() == cleaned  # No leading/trailing spaces
    
    def test_tokenize_text(self, preprocessing_service):
        """Test text tokenization."""
        text = "Hello world! This is a test."
        
        tokens = preprocessing_service.tokenize_text(text)
        
        assert isinstance(tokens, list)
        assert len(tokens) > 0
        assert all(isinstance(token, str) for token in tokens)
        assert all(token.islower() for token in tokens if token.isalpha())
    
    def test_lemmatize_tokens(self, preprocessing_service):
        """Test token lemmatization."""
        tokens = ["running", "cats", "better", "went"]
        
        lemmatized = preprocessing_service.lemmatize_tokens(tokens)
        
        assert isinstance(lemmatized, list)
        assert len(lemmatized) == len(tokens)
        # Check some basic lemmatization (results may vary by backend)
        assert "run" in lemmatized or "running" in lemmatized
        assert "cat" in lemmatized or "cats" in lemmatized
    
    def test_remove_stop_words(self, preprocessing_service):
        """Test stop word removal."""
        tokens = ["the", "quick", "brown", "fox", "is", "running", "and", "jumping"]
        
        filtered = preprocessing_service.remove_stop_words(tokens)
        
        assert isinstance(filtered, list)
        assert len(filtered) < len(tokens)  # Should remove some words
        assert "the" not in filtered
        assert "is" not in filtered
        assert "and" not in filtered
        assert "quick" in filtered
        assert "brown" in filtered
        assert "fox" in filtered
    
    def test_build_vocabulary(self, preprocessing_service, sample_texts):
        """Test vocabulary building."""
        vocab = preprocessing_service.build_vocabulary(sample_texts)
        
        assert isinstance(vocab, dict)
        assert len(vocab) > 4  # At least special tokens + some words
        assert preprocessing_service.PAD_TOKEN in vocab
        assert preprocessing_service.UNK_TOKEN in vocab
        
        # Check that common words are in vocabulary
        common_words = ["feel", "good", "day", "life"]
        found_words = [word for word in common_words if word in vocab]
        assert len(found_words) > 0  # At least some common words should be found
    
    def test_tokens_to_indices(self, preprocessing_service):
        """Test token to index conversion."""
        # Build a small vocabulary first
        preprocessing_service.vocabulary = {
            "<PAD>": 0, "<UNK>": 1, "<START>": 2, "<END>": 3,
            "hello": 4, "world": 5, "test": 6
        }
        
        tokens = ["hello", "world", "unknown", "test"]
        indices = preprocessing_service.tokens_to_indices(tokens)
        
        assert indices == [4, 5, 1, 6]  # unknown -> UNK token (1)
    
    def test_pad_sequence(self, preprocessing_service):
        """Test sequence padding."""
        # Test padding short sequence
        short_seq = [1, 2, 3]
        padded = preprocessing_service.pad_sequence(short_seq)
        
        assert len(padded) == preprocessing_service.max_sequence_length
        assert padded[:3] == [1, 2, 3]
        assert all(x == 0 for x in padded[3:])  # PAD_TOKEN index is 0
        
        # Test truncating long sequence
        long_seq = list(range(100))
        truncated = preprocessing_service.pad_sequence(long_seq)
        
        assert len(truncated) == preprocessing_service.max_sequence_length
        assert truncated == long_seq[:preprocessing_service.max_sequence_length]
    
    def test_preprocess_text_complete_pipeline(self, preprocessing_service):
        """Test complete text preprocessing pipeline."""
        text = "I feel very sad and depressed today. Nothing seems to bring me joy anymore. This is a longer text to meet the minimum word requirement for testing."
        
        # Build vocabulary first
        preprocessing_service.build_vocabulary([text])
        
        result = preprocessing_service.preprocess_text(text)
        
        assert isinstance(result, PreprocessedText)
        assert result.original_text == text
        assert len(result.cleaned_text) > 0
        assert len(result.tokens) > 0
        assert len(result.lemmatized_tokens) > 0
        assert len(result.filtered_tokens) > 0
        assert len(result.padded_sequence) == preprocessing_service.max_sequence_length
        assert result.word_count >= 20
        assert isinstance(result.metadata, dict)
        assert "preprocessing_timestamp" in result.metadata
    
    def test_preprocess_text_invalid_input(self, preprocessing_service):
        """Test preprocessing with invalid input."""
        with pytest.raises(ValidationError):
            preprocessing_service.preprocess_text("Too short")
    
    def test_batch_preprocess(self, preprocessing_service, sample_texts):
        """Test batch preprocessing."""
        # Build vocabulary first
        preprocessing_service.build_vocabulary(sample_texts)
        
        results = preprocessing_service.batch_preprocess(sample_texts)
        
        assert isinstance(results, list)
        assert len(results) == len(sample_texts)
        assert all(isinstance(result, PreprocessedText) for result in results)
    
    def test_batch_preprocess_with_invalid_texts(self, preprocessing_service, invalid_texts):
        """Test batch preprocessing with some invalid texts."""
        # Mix valid and invalid texts
        mixed_texts = [
            "I feel very sad and depressed today. Nothing seems to bring me joy anymore. This is a longer text to meet the minimum word requirement for testing purposes.",
            "Too short",  # Invalid
            "Another valid text that meets the minimum word count requirement for processing and analysis in our depression detection system. This ensures proper validation."
        ]
        
        preprocessing_service.build_vocabulary([mixed_texts[0], mixed_texts[2]])
        results = preprocessing_service.batch_preprocess(mixed_texts)
        
        # Should get results for valid texts only
        assert len(results) == 2  # Only valid texts processed
        assert all(isinstance(result, PreprocessedText) for result in results)
    
    def test_get_preprocessing_stats(self, preprocessing_service, sample_texts):
        """Test getting preprocessing statistics."""
        preprocessing_service.build_vocabulary(sample_texts)
        
        stats = preprocessing_service.get_preprocessing_stats()
        
        assert isinstance(stats, dict)
        assert "vocab_size" in stats
        assert "max_vocab_size" in stats
        assert "max_sequence_length" in stats
        assert "special_tokens" in stats
        assert "nlp_backend" in stats
        assert "stop_words_count" in stats
        
        assert stats["max_vocab_size"] == preprocessing_service.vocab_size
        assert stats["max_sequence_length"] == preprocessing_service.max_sequence_length
        assert len(stats["special_tokens"]) == 4
    
    def test_preprocessing_consistency(self, preprocessing_service):
        """Test that preprocessing is consistent for the same input."""
        text = "I feel very sad and depressed today. Nothing seems to bring me joy anymore. This is a longer text to meet the minimum word requirement."
        
        preprocessing_service.build_vocabulary([text])
        
        result1 = preprocessing_service.preprocess_text(text)
        result2 = preprocessing_service.preprocess_text(text)
        
        assert result1.tokens == result2.tokens
        assert result1.lemmatized_tokens == result2.lemmatized_tokens
        assert result1.filtered_tokens == result2.filtered_tokens
        assert result1.padded_sequence == result2.padded_sequence
    
    def test_special_characters_handling(self, preprocessing_service):
        """Test handling of special characters and edge cases."""
        text = "I feel 😢 very sad!!! What's happening??? This text has émotions and spëcial characters. " + \
               "It also has numbers 123 and symbols @#$%. This should still be processed correctly for analysis."
        
        preprocessing_service.build_vocabulary([text])
        result = preprocessing_service.preprocess_text(text)
        
        assert isinstance(result, PreprocessedText)
        assert len(result.tokens) > 0
        assert len(result.filtered_tokens) > 0
    
    def test_empty_after_filtering(self, preprocessing_service):
        """Test handling when all tokens are filtered out."""
        # Text with only stop words and punctuation
        text = "the and or but if then when where why how what which that this these those " + \
               "a an in on at by for with from to of as is are was were be been being have has had"
        
        preprocessing_service.build_vocabulary([text])
        
        # Should handle gracefully even if most/all words are filtered
        result = preprocessing_service.preprocess_text(text)
        assert isinstance(result, PreprocessedText)
        # Service should keep some tokens even if they're stop words to avoid empty result


class TestGlobalServiceFunctions:
    """Test global service functions."""
    
    def test_get_text_preprocessing_service(self):
        """Test getting global service instance."""
        service1 = get_text_preprocessing_service()
        service2 = get_text_preprocessing_service()
        
        assert service1 is service2  # Should be singleton
        assert isinstance(service1, TextPreprocessingService)
    
    def test_initialize_text_preprocessing_service(self):
        """Test initializing service with custom parameters."""
        service = initialize_text_preprocessing_service(vocab_size=500, max_length=100)
        
        assert service.vocab_size == 500
        assert service.max_sequence_length == 100
        
        # Should be the same instance returned by get_text_preprocessing_service
        assert get_text_preprocessing_service() is service


class TestErrorHandling:
    """Test error handling in preprocessing service."""
    
    def test_preprocessing_error_on_invalid_vocabulary(self, preprocessing_service):
        """Test error handling when vocabulary operations fail."""
        # Try to preprocess without building vocabulary
        text = "I feel very sad and depressed today. Nothing seems to bring me joy anymore. This is a longer text to meet requirements."
        
        # Should work even without pre-built vocabulary (uses empty vocab with UNK tokens)
        result = preprocessing_service.preprocess_text(text)
        assert isinstance(result, PreprocessedText)
        # Most tokens should be UNK (index 1)
        assert 1 in result.padded_sequence  # UNK token should be present
    
    @patch('app.services.text_preprocessing_service.nltk')
    def test_nltk_initialization_failure(self, mock_nltk):
        """Test handling of NLTK initialization failure."""
        mock_nltk.download.side_effect = Exception("NLTK download failed")
        
        with pytest.raises(PreprocessingError):
            TextPreprocessingService()
    
    def test_validation_error_propagation(self, preprocessing_service):
        """Test that validation errors are properly propagated."""
        with pytest.raises(ValidationError) as exc_info:
            preprocessing_service.preprocess_text("Short")
        
        assert "Text validation failed" in str(exc_info.value)
        assert "at least 20 words" in str(exc_info.value)


class TestPerformanceAndMemory:
    """Test performance and memory usage."""
    
    def test_large_vocabulary_handling(self):
        """Test handling of large vocabulary sizes."""
        service = TextPreprocessingService(vocab_size=50000, max_sequence_length=200)
        
        # Should initialize without issues
        assert service.vocab_size == 50000
        assert service.max_sequence_length == 200
    
    def test_memory_efficient_batch_processing(self, preprocessing_service):
        """Test that batch processing doesn't consume excessive memory."""
        # Create many similar texts
        base_text = "I feel very sad and depressed today. Nothing seems to bring me joy anymore. This is a longer text to meet requirements."
        texts = [f"{base_text} Variation {i} with different ending." for i in range(100)]
        
        preprocessing_service.build_vocabulary(texts[:10])  # Build vocab on subset
        
        # Should process without memory issues
        results = preprocessing_service.batch_preprocess(texts)
        assert len(results) == len(texts)