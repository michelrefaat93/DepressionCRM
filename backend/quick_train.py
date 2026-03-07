"""
Quick training script for both text and voice models.

This script provides an easy way to train both models with sample data.
"""

import subprocess
import sys
from pathlib import Path
import argparse


def run_command(cmd: list, description: str):
    """Run a command and handle errors."""
    print(f"\n{'='*60}")
    print(f"{description}")
    print(f"{'='*60}\n")
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=False, text=True)
        print(f"\n✓ {description} completed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n✗ {description} failed with error code {e.returncode}")
        return False


def train_text_model(epochs: int = 50, batch_size: int = 32):
    """Train the text model with sample data."""
    cmd = [
        sys.executable,
        "train_text_model.py",
        "--create_sample_data",
        "--data_path", "data/text_training_data.csv",
        "--output_dir", "models/text",
        "--epochs", str(epochs),
        "--batch_size", str(batch_size),
        "--learning_rate", "0.001"
    ]
    
    return run_command(cmd, "Training Text CNN-LSTM Model")


def train_voice_model(epochs: int = 100, batch_size: int = 16):
    """Train the voice model with sample data."""
    cmd = [
        sys.executable,
        "train_voice_model.py",
        "--create_sample_data",
        "--data_path", "data/voice_training_data.csv",
        "--audio_dir", "data/audio",
        "--output_dir", "models/voice",
        "--epochs", str(epochs),
        "--batch_size", str(batch_size),
        "--learning_rate", "0.0001"
    ]
    
    return run_command(cmd, "Training Voice CNN-LSTM Model")


def main():
    parser = argparse.ArgumentParser(
        description='Quick training script for depression analysis models'
    )
    parser.add_argument(
        '--model',
        choices=['text', 'voice', 'both'],
        default='both',
        help='Which model to train (default: both)'
    )
    parser.add_argument(
        '--text_epochs',
        type=int,
        default=50,
        help='Number of epochs for text model (default: 50)'
    )
    parser.add_argument(
        '--voice_epochs',
        type=int,
        default=100,
        help='Number of epochs for voice model (default: 100)'
    )
    parser.add_argument(
        '--text_batch_size',
        type=int,
        default=32,
        help='Batch size for text model (default: 32)'
    )
    parser.add_argument(
        '--voice_batch_size',
        type=int,
        default=16,
        help='Batch size for voice model (default: 16)'
    )
    parser.add_argument(
        '--quick',
        action='store_true',
        help='Quick training mode (fewer epochs for testing)'
    )
    
    args = parser.parse_args()
    
    # Adjust epochs for quick mode
    if args.quick:
        text_epochs = 10
        voice_epochs = 20
        print("\n🚀 Quick training mode enabled (reduced epochs for testing)")
    else:
        text_epochs = args.text_epochs
        voice_epochs = args.voice_epochs
    
    print("\n" + "="*60)
    print("CNN-LSTM Depression Analysis Model Training")
    print("="*60)
    print(f"\nModel: {args.model}")
    print(f"Text epochs: {text_epochs}")
    print(f"Voice epochs: {voice_epochs}")
    print(f"Text batch size: {args.text_batch_size}")
    print(f"Voice batch size: {args.voice_batch_size}")
    
    # Create directories
    Path("data").mkdir(exist_ok=True)
    Path("models/text").mkdir(parents=True, exist_ok=True)
    Path("models/voice").mkdir(parents=True, exist_ok=True)
    
    results = []
    
    # Train models
    if args.model in ['text', 'both']:
        success = train_text_model(text_epochs, args.text_batch_size)
        results.append(('Text Model', success))
    
    if args.model in ['voice', 'both']:
        success = train_voice_model(voice_epochs, args.voice_batch_size)
        results.append(('Voice Model', success))
    
    # Print summary
    print("\n" + "="*60)
    print("Training Summary")
    print("="*60)
    
    for model_name, success in results:
        status = "✓ SUCCESS" if success else "✗ FAILED"
        print(f"{model_name}: {status}")
    
    all_success = all(success for _, success in results)
    
    if all_success:
        print("\n🎉 All models trained successfully!")
        print("\nTrained models saved to:")
        if args.model in ['text', 'both']:
            print("  - Text model: models/text/best_model.pt")
        if args.model in ['voice', 'both']:
            print("  - Voice model: models/voice/best_model.pt")
        print("\nYou can now use these models in the CRM application.")
    else:
        print("\n⚠️  Some models failed to train. Check the logs above for details.")
        sys.exit(1)


if __name__ == '__main__':
    main()
