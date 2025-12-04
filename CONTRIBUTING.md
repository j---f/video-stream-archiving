# Contributing to Video Stream Archiving System

Thank you for your interest in contributing to the Video Stream Archiving System! This document provides guidelines and information for contributors.

## 🚀 Getting Started

### Prerequisites

- Python 3.8+
- Node.js 16+
- AWS CLI configured
- AWS CDK installed
- Git

### Development Setup

1. **Fork the repository**
   ```bash
   # Fork the repository on GitHub, then clone your fork
   git clone https://github.com/your-username/video-stream-archiving.git
   cd video-stream-archiving
   ```

2. **Set up your development environment**
   ```bash
   # Create a virtual environment
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   
   # Install dependencies
   pip install -r requirements.txt
   pip install -r requirements-dev.txt
   
   # Install CDK dependencies
   npm install
   ```

3. **Set up pre-commit hooks**
   ```bash
   pre-commit install
   ```

4. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

## 📋 Development Workflow

### 1. Create an Issue

Before starting work, create an issue or comment on an existing one to discuss your proposed changes.

### 2. Create a Branch

Use descriptive branch names:
- `feature/feature-name` for new features
- `bugfix/bug-description` for bug fixes
- `hotfix/critical-fix` for urgent fixes
- `docs/documentation-update` for documentation changes

### 3. Make Your Changes

Follow these guidelines while developing:

#### Code Style
- Follow PEP 8 for Python code
- Use Black for code formatting
- Use isort for import sorting
- Include type hints for all functions
- Write comprehensive docstrings

#### Testing
- Write unit tests for new functionality
- Ensure all tests pass before submitting
- Maintain test coverage above 80%
- Add integration tests for complex workflows

#### Documentation
- Update README.md for user-facing changes
- Update API documentation for interface changes
- Add inline comments for complex logic
- Update configuration examples

### 4. Run Quality Checks

Before submitting your PR, run these checks:

```bash
# Format code
black .
isort .

# Lint code
flake8 .
mypy . --ignore-missing-imports

# Run security checks
bandit -r .
safety check

# Run tests
python tests/run_tests.py --type all --coverage
```

### 5. Submit a Pull Request

1. **Push your changes**
   ```bash
   git add .
   git commit -m "feat: add your feature description"
   git push origin feature/your-feature-name
   ```

2. **Create a Pull Request**
   - Use the PR template
   - Link to related issues
   - Describe your changes clearly
   - Add screenshots if applicable

3. **Address Review Feedback**
   - Respond to all comments
   - Make requested changes
   - Keep PR updated

## 🏗️ Project Structure

Understanding the project structure will help you make contributions in the right places:

```
video-stream-archiving/
├── stacks/              # CDK infrastructure stacks
├── lambda/              # Lambda function code
├── adapters/            # Platform adapters
├── utils/               # Shared utilities
├── tests/               # Test suites
├── config/              # Configuration files
├── docs/                # Documentation
└── scripts/             # Utility scripts
```

## 🧪 Testing Guidelines

### Unit Tests

- Test individual functions and classes
- Mock external dependencies
- Test edge cases and error conditions
- Aim for high code coverage

### Integration Tests

- Test component interactions
- Test AWS service integrations
- Use test fixtures and cleanup
- Test error scenarios

### Test Naming

- Use descriptive test names
- Follow the pattern: `test_<functionality>_<scenario>`
- Group related tests in classes

## 📝 Code Standards

### Python Guidelines

```python
# Use type hints
def process_video(video_path: str, quality: str = "high") -> Dict[str, Any]:
    """
    Process a video file with specified quality settings.
    
    Args:
        video_path: Path to the video file
        quality: Processing quality (low, medium, high)
        
    Returns:
        Dictionary containing processing results
        
    Raises:
        ProcessingError: If video processing fails
    """
    pass
```

### Error Handling

```python
# Use specific exceptions
try:
    result = process_video(video_path)
except VideoProcessingError as e:
    logger.error(f"Video processing failed: {e}")
    raise
except Exception as e:
    logger.error(f"Unexpected error: {e}")
    raise ProcessingError(f"Failed to process video: {e}")
```

### Logging

```python
import logging

logger = logging.getLogger(__name__)

def process_video(video_path: str) -> Dict[str, Any]:
    logger.info(f"Starting video processing for {video_path}")
    
    try:
        # Processing logic
        logger.debug("Video processing completed successfully")
        return result
    except Exception as e:
        logger.error(f"Video processing failed: {e}")
        raise
```

## 🔧 Development Tools

### Pre-commit Hooks

We use pre-commit hooks to ensure code quality:

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/psf/black
    rev: 22.3.0
    hooks:
      - id: black
  - repo: https://github.com/pycqa/isort
    rev: 5.10.1
    hooks:
      - id: isort
  - repo: https://github.com/pycqa/flake8
    rev: 4.0.1
    hooks:
      - id: flake8
```

### IDE Configuration

For VS Code users, include these settings in `.vscode/settings.json`:

```json
{
    "python.defaultInterpreterPath": "./venv/bin/python",
    "python.linting.enabled": true,
    "python.linting.flake8Enabled": true,
    "python.formatting.provider": "black",
    "editor.formatOnSave": true
}
```

## 🚀 Deployment

### Testing Your Changes

1. **Local Testing**
   ```bash
   # Deploy to development environment
   ./deploy.sh dev
   ```

2. **Staging Testing**
   - Changes are automatically deployed to staging when merged to develop
   - Test your changes in the staging environment

3. **Production Deployment**
   - Changes are deployed to production when merged to main
   - Ensure all tests pass and staging is verified

### Environment Variables

Never commit sensitive information:
- Use AWS Secrets Manager for API keys
- Use SSM Parameter Store for configuration
- Document required environment variables

## 📚 Documentation

### Updating Documentation

- Keep documentation in sync with code changes
- Use clear, concise language
- Include code examples
- Update diagrams and screenshots

### API Documentation

- Use docstrings for all public functions
- Include parameter types and return values
- Document error conditions
- Provide usage examples

## 🤝 Community Guidelines

### Code of Conduct

We are committed to providing a welcoming and inclusive environment. Please:

- Be respectful and considerate
- Use inclusive language
- Focus on constructive feedback
- Help others learn and grow

### Communication

- Use GitHub issues for bug reports and feature requests
- Use discussions for questions and ideas
- Be patient with responses
- Provide clear, detailed information

## 🏆 Recognition

Contributors are recognized in several ways:

- Contributors section in README
- Release notes mention significant contributors
- Annual contributor appreciation
- Opportunities for maintainership

## 📞 Getting Help

If you need help:

1. Check existing issues and documentation
2. Create a discussion for questions
3. Join our community channels (if available)
4. Contact maintainers for urgent issues

## 📄 License

By contributing, you agree that your contributions will be licensed under the same license as the project.

---

Thank you for contributing to the Video Stream Archiving System! 🎉