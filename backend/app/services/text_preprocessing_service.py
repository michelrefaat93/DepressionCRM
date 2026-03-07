"""
Text Preprocessing Service for Depression Analysis CRM.

This service provides comprehensive text preprocessing capabilities including
tokenization, lemmatization, stop-word removal, padding, and normalization
for the depression analysis CNN-LSTM models.
"""

import re
import string
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import structlog

import nltk
import spacy
from textblob import TextBlob
import torch
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.core.config import settings

logger = structlog.get_logger()


class PreprocessingError(Exception):
    """Raised when text preprocessing fails."""
    pass


class ValidationError(Exception):
    """Raised when text validation fails."""
    pass


@dataclass
class TextValidationResult:
    """Result of text validation."""
    is_valid: bool
    word_count: int
    char_count: int
    errors: List[str]
    warnings: List[str]


@dataclass
class PreprocessedText:
    """Result of text preprocessing."""
    original_text: str
    cleaned_text: str
    tokens: List[str]
    lemmatized_tokens: List[str]
    filtered_tokens: List[str]
    padded_sequence: List[int]
    word_count: int
    vocabulary_indices: Dict[str, int]
    metadata: Dict[str, Any]


class TextPreprocessingService:
    """
    Comprehensive text preprocessing service for depression analysis.
    
    Provides tokenization, lemmatization, stop-word removal, padding,
    and normalization capabilities for CNN-LSTM model input.
    """
    
    def __init__(self, vocab_size: int = 20000, max_sequence_length: int = 150):
        self.vocab_size = vocab_size
        self.max_sequence_length = max_sequence_length
        
        # Initialize NLP models
        self._initialize_nlp_models()
        
        # Initialize vocabulary
        self.vocabulary: Dict[str, int] = {}
        self.reverse_vocabulary: Dict[int, str] = {}
        self.word_frequencies: Dict[str, int] = {}
        
        # Special tokens
        self.PAD_TOKEN = "<PAD>"
        self.UNK_TOKEN = "<UNK>"
        self.START_TOKEN = "<START>"
        self.END_TOKEN = "<END>"
        
        # Initialize special tokens in vocabulary
        self._initialize_special_tokens()
        
        logger.info(
            "Text preprocessing service initialized",
            vocab_size=self.vocab_size,
            max_sequence_length=self.max_sequence_length
        )
    
    def _initialize_nlp_models(self):
        """Initialize NLTK and spaCy models."""
        try:
            # Download required NLTK data
            nltk.download('punkt', quiet=True)
            nltk.download('stopwords', quiet=True)
            nltk.download('wordnet', quiet=True)
            nltk.download('averaged_perceptron_tagger', quiet=True)
            nltk.download('omw-1.4', quiet=True)
            
            # Initialize NLTK components
            from nltk.corpus import stopwords
            from nltk.stem import WordNetLemmatizer
            from nltk.tokenize import word_tokenize
            
            self.stop_words = set(stopwords.words('english'))
            self.lemmatizer = WordNetLemmatizer()
            self.tokenizer = word_tokenize
            
            # Try to load spaCy model
            try:
                self.nlp = spacy.load("en_core_web_sm")
            except OSError:
                logger.warning("spaCy model 'en_core_web_sm' not found, using NLTK only")
                self.nlp = None
            
            logger.info("NLP models initialized successfully")
            
        except Exception as e:
            logger.error("Failed to initialize NLP models", exc_info=e)
            raise PreprocessingError(f"Failed to initialize NLP models: {str(e)}")
    
    def _initialize_special_tokens(self):
        """Initialize special tokens in vocabulary."""
        special_tokens = [self.PAD_TOKEN, self.UNK_TOKEN, self.START_TOKEN, self.END_TOKEN]
        
        for i, token in enumerate(special_tokens):
            self.vocabulary[token] = i
            self.reverse_vocabulary[i] = token
    
    def validate_text_input(self, text: str) -> TextValidationResult:
        """
        Validate text input according to requirements.
        
        Args:
            text: Input text to validate
            
        Returns:
            TextValidationResult: Validation results
        """
        errors = []
        warnings = []
        
        # Basic validation
        if not text or not isinstance(text, str):
            errors.append("Text input is required and must be a string")
            return TextValidationResult(
                is_valid=False,
                word_count=0,
                char_count=0,
                errors=errors,
                warnings=warnings
            )
        
        # Clean and count words
        cleaned_text = self._basic_clean(text)
        words = cleaned_text.split()
        word_count = len(words)
        char_count = len(text)
        
        # Word count validation (20-150 words as per requirements)
        if word_count < 20:
            errors.append(f"Text must contain at least 20 words (found {word_count})")
        elif word_count > 150:
            errors.append(f"Text must contain at most 150 words (found {word_count})")
        
        # Character count validation
        if char_count > 2000:
            warnings.append(f"Text is quite long ({char_count} characters)")
        
        # Content validation
        if len(cleaned_text.strip()) == 0:
            errors.append("Text contains no meaningful content")
        
        # Check for excessive repetition
        unique_words = set(word.lower() for word in words)
        if len(unique_words) < word_count * 0.3:
            warnings.append("Text contains significant repetition")
        
        # Check for non-English characters (basic check)
        non_ascii_ratio = sum(1 for c in text if ord(c) > 127) / len(text)
        if non_ascii_ratio > 0.1:
            warnings.append("Text contains significant non-ASCII characters")
        
        is_valid = len(errors) == 0
        
        return TextValidationResult(
            is_valid=is_valid,
            word_count=word_count,
            char_count=char_count,
            errors=errors,
            warnings=warnings
        )
    
    def _basic_clean(self, text: str) -> str:
        """
        Perform basic text cleaning.
        
        Args:
            text: Input text
            
        Returns:
            str: Cleaned text
        """
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text.strip())
        
        # Remove URLs
        text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)
        
        # Remove email addresses
        text = re.sub(r'\S+@\S+', '', text)
        
        # Remove excessive punctuation
        text = re.sub(r'[.]{2,}', '.', text)
        text = re.sub(r'[!]{2,}', '!', text)
        text = re.sub(r'[?]{2,}', '?', text)
        
        return text.strip()
    
    def tokenize_text(self, text: str) -> List[str]:
        """
        Tokenize text into words.
        
        Args:
            text: Input text
            
        Returns:
            List[str]: List of tokens
        """
        try:
            # Use spaCy if available, otherwise NLTK
            if self.nlp:
                doc = self.nlp(text)
                tokens = [token.text.lower() for token in doc if not token.is_space]
            else:
                tokens = [token.lower() for token in self.tokenizer(text)]
            
            # Filter out pure punctuation and empty tokens
            tokens = [
                token for token in tokens 
                if token and not all(c in string.punctuation for c in token)
            ]
            
            return tokens
            
        except Exception as e:
            logger.error("Tokenization failed", exc_info=e)
            raise PreprocessingError(f"Tokenization failed: {str(e)}")
    
    def lemmatize_tokens(self, tokens: List[str]) -> List[str]:
        """
        Lemmatize tokens to their base forms.
        
        Args:
            tokens: List of tokens
            
        Returns:
            List[str]: List of lemmatized tokens
        """
        try:
            lemmatized = []
            
            if self.nlp:
                # Use spaCy for lemmatization
                text = " ".join(tokens)
                doc = self.nlp(text)
                lemmatized = [token.lemma_.lower() for token in doc if not token.is_space]
            else:
                # Use NLTK WordNet lemmatizer
                for token in tokens:
                    # Get POS tag for better lemmatization
                    pos_tag = nltk.pos_tag([token])[0][1]
                    
                    # Convert POS tag to WordNet format
                    if pos_tag.startswith('V'):
                        pos = 'v'  # verb
                    elif pos_tag.startswith('N'):
                        pos = 'n'  # noun
                    elif pos_tag.startswith('R'):
                        pos = 'r'  # adverb
                    elif pos_tag.startswith('J'):
                        pos = 'a'  # adjective
                    else:
                        pos = 'n'  # default to noun
                    
                    lemmatized.append(self.lemmatizer.lemmatize(token, pos))
            
            return lemmatized
            
        except Exception as e:
            logger.error("Lemmatization failed", exc_info=e)
            raise PreprocessingError(f"Lemmatization failed: {str(e)}")
    
    def remove_stop_words(self, tokens: List[str]) -> List[str]:
        """
        Remove stop words from tokens.
        
        Args:
            tokens: List of tokens
            
        Returns:
            List[str]: Filtered tokens without stop words
        """
        try:
            # Filter out stop words and very short words
            filtered_tokens = [
                token for token in tokens 
                if token not in self.stop_words and len(token) > 1
            ]
            
            # Ensure we don't remove all tokens
            if not filtered_tokens and tokens:
                # Keep the longest tokens if all were filtered
                filtered_tokens = sorted(tokens, key=len, reverse=True)[:5]
            
            return filtered_tokens
            
        except Exception as e:
            logger.error("Stop word removal failed", exc_info=e)
            raise PreprocessingError(f"Stop word removal failed: {str(e)}")
    
    def build_vocabulary(self, texts: List[str]) -> Dict[str, int]:
        """
        Build vocabulary from a collection of texts.
        
        Args:
            texts: List of texts to build vocabulary from
            
        Returns:
            Dict[str, int]: Vocabulary mapping words to indices
        """
        try:
            word_freq = {}
            
            # Count word frequencies
            for text in texts:
                validation = self.validate_text_input(text)
                if not validation.is_valid:
                    continue
                
                tokens = self.tokenize_text(text)
                lemmatized = self.lemmatize_tokens(tokens)
                filtered = self.remove_stop_words(lemmatized)
                
                for token in filtered:
                    word_freq[token] = word_freq.get(token, 0) + 1
            
            # Sort by frequency and take top vocab_size - special_tokens
            sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
            
            # Reserve space for special tokens
            vocab_words = sorted_words[:self.vocab_size - len(self.vocabulary)]
            
            # Add words to vocabulary
            for word, freq in vocab_words:
                if word not in self.vocabulary:
                    idx = len(self.vocabulary)
                    self.vocabulary[word] = idx
                    self.reverse_vocabulary[idx] = word
                    self.word_frequencies[word] = freq
            
            logger.info(
                "Vocabulary built",
                total_words=len(self.vocabulary),
                unique_words=len(vocab_words)
            )
            
            return self.vocabulary
            
        except Exception as e:
            logger.error("Vocabulary building failed", exc_info=e)
            raise PreprocessingError(f"Vocabulary building failed: {str(e)}")
    
    def tokens_to_indices(self, tokens: List[str]) -> List[int]:
        """
        Convert tokens to vocabulary indices.
        
        Args:
            tokens: List of tokens
            
        Returns:
            List[int]: List of vocabulary indices
        """
        indices = []
        unk_idx = self.vocabulary.get(self.UNK_TOKEN, 1)
        
        for token in tokens:
            idx = self.vocabulary.get(token, unk_idx)
            indices.append(idx)
        
        return indices
    
    def pad_sequence(self, indices: List[int]) -> List[int]:
        """
        Pad or truncate sequence to fixed length.
        
        Args:
            indices: List of vocabulary indices
            
        Returns:
            List[int]: Padded sequence
        """
        pad_idx = self.vocabulary.get(self.PAD_TOKEN, 0)
        
        if len(indices) > self.max_sequence_length:
            # Truncate from the end
            return indices[:self.max_sequence_length]
        else:
            # Pad with PAD_TOKEN
            padding_length = self.max_sequence_length - len(indices)
            return indices + [pad_idx] * padding_length
    
    def preprocess_text(self, text: str) -> PreprocessedText:
        """
        Complete text preprocessing pipeline.
        
        Args:
            text: Input text
            
        Returns:
            PreprocessedText: Preprocessed text with all transformations
            
        Raises:
            ValidationError: If text validation fails
            PreprocessingError: If preprocessing fails
        """
        try:
            # Validate input
            validation = self.validate_text_input(text)
            if not validation.is_valid:
                raise ValidationError(f"Text validation failed: {', '.join(validation.errors)}")
            
            # Basic cleaning
            cleaned_text = self._basic_clean(text)
            
            # Tokenization
            tokens = self.tokenize_text(cleaned_text)
            
            # Lemmatization
            lemmatized_tokens = self.lemmatize_tokens(tokens)
            
            # Stop word removal
            filtered_tokens = self.remove_stop_words(lemmatized_tokens)
            
            # Convert to indices
            indices = self.tokens_to_indices(filtered_tokens)
            
            # Pad sequence
            padded_sequence = self.pad_sequence(indices)
            
            # Create metadata
            metadata = {
                "original_length": len(text),
                "cleaned_length": len(cleaned_text),
                "token_count": len(tokens),
                "lemmatized_count": len(lemmatized_tokens),
                "filtered_count": len(filtered_tokens),
                "sequence_length": len(padded_sequence),
                "validation_warnings": validation.warnings,
                "preprocessing_timestamp": str(np.datetime64('now'))
            }
            
            result = PreprocessedText(
                original_text=text,
                cleaned_text=cleaned_text,
                tokens=tokens,
                lemmatized_tokens=lemmatized_tokens,
                filtered_tokens=filtered_tokens,
                padded_sequence=padded_sequence,
                word_count=validation.word_count,
                vocabulary_indices=dict(list(self.vocabulary.items())[:100]),  # Sample for debugging
                metadata=metadata
            )
            
            logger.debug(
                "Text preprocessing completed",
                word_count=result.word_count,
                token_count=len(result.tokens),
                filtered_count=len(result.filtered_tokens)
            )
            
            return result
            
        except ValidationError:
            raise
        except Exception as e:
            logger.error("Text preprocessing failed", exc_info=e)
            raise PreprocessingError(f"Text preprocessing failed: {str(e)}")
    
    def batch_preprocess(self, texts: List[str]) -> List[PreprocessedText]:
        """
        Preprocess multiple texts in batch.
        
        Args:
            texts: List of input texts
            
        Returns:
            List[PreprocessedText]: List of preprocessed texts
        """
        results = []
        errors = []
        
        for i, text in enumerate(texts):
            try:
                result = self.preprocess_text(text)
                results.append(result)
            except (ValidationError, PreprocessingError) as e:
                logger.warning(f"Failed to preprocess text {i}: {str(e)}")
                errors.append((i, str(e)))
        
        if errors:
            logger.info(f"Batch preprocessing completed with {len(errors)} errors")
        
        return results
    
    def get_preprocessing_stats(self) -> Dict[str, Any]:
        """
        Get preprocessing service statistics.
        
        Returns:
            Dict[str, Any]: Service statistics
        """
        return {
            "vocab_size": len(self.vocabulary),
            "max_vocab_size": self.vocab_size,
            "max_sequence_length": self.max_sequence_length,
            "special_tokens": [self.PAD_TOKEN, self.UNK_TOKEN, self.START_TOKEN, self.END_TOKEN],
            "nlp_backend": "spacy" if self.nlp else "nltk",
            "stop_words_count": len(self.stop_words),
            "word_frequencies_sample": dict(list(self.word_frequencies.items())[:10])
        }


# Global preprocessing service instance
_preprocessing_service: Optional[TextPreprocessingService] = None


def get_text_preprocessing_service() -> TextPreprocessingService:
    """Get the global text preprocessing service instance."""
    global _preprocessing_service
    if _preprocessing_service is None:
        _preprocessing_service = TextPreprocessingService()
    return _preprocessing_service


def initialize_text_preprocessing_service(vocab_size: int = 20000, max_length: int = 150) -> TextPreprocessingService:
    """Initialize the text preprocessing service with custom parameters."""
    global _preprocessing_service
    _preprocessing_service = TextPreprocessingService(vocab_size, max_length)
    return _preprocessing_service