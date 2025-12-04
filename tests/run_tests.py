#!/usr/bin/env python3
"""
Test runner script for video stream archiving system.

This script runs unit and integration tests with proper environment setup.
"""

import os
import sys
import subprocess
import argparse
from pathlib import Path


def run_command(cmd, description):
    """Run a command and handle errors."""
    print(f"\n{'='*60}")
    print(f"Running: {description}")
    print(f"Command: {' '.join(cmd)}")
    print(f"{'='*60}")
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(result.stdout)
        if result.stderr:
            print(f"STDERR: {result.stderr}")
        return result.returncode == 0
    except subprocess.CalledProcessError as e:
        print(f"Error running command: {e}")
        print(f"STDOUT: {e.stdout}")
        print(f"STDERR: {e.stderr}")
        return False


def main():
    """Main test runner function."""
    parser = argparse.ArgumentParser(description='Run tests for video stream archiving system')
    parser.add_argument(
        '--type', 
        choices=['unit', 'integration', 'all'], 
        default='all',
        help='Type of tests to run'
    )
    parser.add_argument(
        '--coverage', 
        action='store_true',
        help='Generate coverage report'
    )
    parser.add_argument(
        '--verbose', '-v', 
        action='store_true',
        help='Verbose output'
    )
    parser.add_argument(
        '--parallel', '-n', 
        type=int,
        default=4,
        help='Number of parallel processes'
    )
    
    args = parser.parse_args()
    
    # Set environment variables for testing
    os.environ['ENVIRONMENT'] = 'testing'
    os.environ['AWS_REGION'] = 'us-east-1'
    os.environ['VIDEO_BUCKET'] = 'test-video-bucket'
    os.environ['THUMBNAIL_BUCKET'] = 'test-thumbnail-bucket'
    os.environ['DYNAMODB_TABLE'] = 'test-table'
    os.environ['EVENT_BUS_NAME'] = 'test-event-bus'
    
    # Change to project root
    project_root = Path(__file__).parent.parent
    os.chdir(project_root)
    
    success = True
    
    if args.type in ['unit', 'all']:
        print("\n🧪 Running Unit Tests")
        unit_cmd = [
            sys.executable, '-m', 'pytest',
            '-m', 'unit',
            '--tb=short',
            '-v'
        ]
        
        if args.coverage:
            unit_cmd.extend([
                '--cov=utils',
                '--cov=adapters',
                '--cov=lambda',
                '--cov=config_manager',
                '--cov-report=html',
                '--cov-report=term-missing'
            ])
        
        if args.verbose:
            unit_cmd.append('-vv')
        
        if args.parallel > 1:
            unit_cmd.extend(['-n', str(args.parallel)])
        
        success &= run_command(unit_cmd, "Unit Tests")
    
    if args.type in ['integration', 'all']:
        print("\n🔧 Running Integration Tests")
        integration_cmd = [
            sys.executable, '-m', 'pytest',
            '-m', 'integration',
            '--tb=short',
            '-v'
        ]
        
        if args.coverage:
            integration_cmd.extend([
                '--cov=utils',
                '--cov=adapters',
                '--cov=lambda',
                '--cov=config_manager',
                '--cov-report=html',
                '--cov-report=term-missing'
            ])
        
        if args.verbose:
            integration_cmd.append('-vv')
        
        if args.parallel > 1:
            integration_cmd.extend(['-n', str(args.parallel)])
        
        success &= run_command(integration_cmd, "Integration Tests")
    
    # Run linting if requested
    if args.type == 'all':
        print("\n🔍 Running Code Linting")
        lint_cmd = [
            sys.executable, '-m', 'flake8',
            'adapters/',
            'utils/',
            'lambda/',
            'config_manager.py',
            '--max-line-length=100',
            '--ignore=E203,W503'
        ]
        success &= run_command(lint_cmd, "Code Linting")
        
        print("\n🔍 Running Type Checking")
        type_check_cmd = [
            sys.executable, '-m', 'mypy',
            'adapters/',
            'utils/',
            'lambda/',
            'config_manager.py',
            '--ignore-missing-imports'
        ]
        success &= run_command(type_check_cmd, "Type Checking")
    
    # Print summary
    print(f"\n{'='*60}")
    if success:
        print("✅ All tests passed!")
        print(f"{'='*60}")
        
        if args.coverage:
            print("\n📊 Coverage reports generated:")
            print("  - HTML: htmlcov/index.html")
            print("  - Terminal: See above output")
        
        return 0
    else:
        print("❌ Some tests failed!")
        print(f"{'='*60}")
        return 1


if __name__ == '__main__':
    sys.exit(main())