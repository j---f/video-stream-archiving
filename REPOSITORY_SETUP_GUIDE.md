# Repository Setup Guide

This guide provides step-by-step instructions for setting up the Video Stream Archiving System repository on GitHub and preparing it for collaborative development.

## 🚀 Quick Setup

### Prerequisites

- GitHub CLI installed and authenticated
- AWS CLI configured with appropriate permissions
- Git configured with user information

### Automated Setup

The repository includes an automated setup script that handles all configuration:

```bash
# Run the complete setup script
./scripts/setup_github_repo.sh
```

This script will:
- Create the GitHub repository
- Configure repository settings
- Set up branch protection rules
- Create initial release
- Set up project boards and labels
- Enable GitHub Pages

## 📋 Manual Setup Steps

If you prefer to set up the repository manually, follow these steps:

### 1. Create GitHub Repository

```bash
# Create new repository
gh repo create video-stream-archiving \
  --description "A production-ready, serverless video stream archiving system built on AWS Lambda" \
  --public \
  --source=. \
  --remote=origin \
  --topics "video,streaming,archiving,aws,lambda,serverless,cdk"

# Add remote origin (replace with your repository URL)
git remote add origin https://github.com/your-username/video-stream-archiving.git

# Push to GitHub
git push -u origin main
git push -u origin develop
git push --tags
```

### 2. Configure Repository Settings

#### Basic Settings
- Repository name: `video-stream-archiving`
- Description: `A production-ready, serverless video stream archiving system built on AWS Lambda`
- Website: `https://your-org.github.io/video-stream-archiving/`
- Topics: `video,streaming,archiving,aws,lambda,serverless,cdk,youtube,twitch,facebook,instagram`

#### Features to Enable
- ✅ Issues
- ✅ Discussions
- ✅ Projects
- ✅ Wiki
- ✅ GitHub Pages (source: `/docs`, folder: `/docs`)
- ✅ Security advisories
- ✅ Dependabot alerts
- ✅ Code scanning alerts

### 3. Set Up Branch Protection Rules

Configure branch protection for the `main` branch:

#### Required Status Checks
- `ci/ci` - Continuous integration
- `build` - Build verification
- `test` - Test suite
- `lint` - Code linting
- `security` - Security scanning

#### Protection Rules
- Require pull request reviews before merging (1 reviewer)
- Dismiss stale PR approvals when new commits are pushed
- Require review from CODEOWNERS
- Restrict pushes that create matching branches
- Include administrators
- Allow force pushes
- Allow deletions
- Require conversation resolution before merging

### 4. Create Labels

Create the following labels for issue management:

#### Priority Labels
- `priority/critical` (red) - Critical issues requiring immediate attention
- `priority/high` (orange) - High priority issues
- `priority/medium` (yellow) - Medium priority issues
- `priority/low` (blue) - Low priority issues

#### Type Labels
- `bug` (red) - Bug reports
- `enhancement` (green) - Feature requests
- `documentation` (purple) - Documentation issues
- `good first issue` (pink) - Good for newcomers
- `help wanted` (blue) - Community help requested
- `question` (gray) - Questions

#### Special Labels
- `security` (red) - Security-related issues
- `performance` (orange) - Performance-related issues
- `testing` (yellow) - Testing-related issues
- `deployment` (blue) - Deployment-related issues
- `infrastructure` (purple) - Infrastructure-related issues
- `monitoring` (green) - Monitoring-related issues

### 5. Set Up Milestones

Create milestones for roadmap tracking:

#### v1.1.0 (Q1 2024)
- Additional platform support (TikTok, Twitter Spaces)
- ML-based content analysis
- Advanced video processing and transcoding
- Webhook integrations

#### v1.2.0 (Q2 2024)
- Multi-region deployment support
- GraphQL API for integrations
- Real-time streaming analytics
- Mobile app for monitoring

#### v2.0.0 (Q3 2024)
- Advanced security features
- Performance optimizations
- Enhanced monitoring dashboard
- Community marketplace for adapters

### 6. Configure GitHub Actions

The repository includes comprehensive GitHub Actions workflows:

#### CI/CD Pipeline
- **Lint**: Code quality checks (black, flake8, mypy)
- **Test**: Unit and integration tests with coverage
- **Security**: Security scanning (bandit, safety)
- **Build**: CDK synthesis and validation
- **Deploy**: Automated deployment to staging/production

#### Workflow Triggers
- Push to `main`: Full pipeline → Production deployment
- Push to `develop`: Full pipeline → Staging deployment
- Pull Request: Lint, Test, Security, Build → Staging deployment
- Release: Build and publish release

### 7. Enable GitHub Pages

Configure GitHub Pages for documentation:

```bash
# Enable GitHub Pages (via API)
gh api \
  --method POST \
  --header "Accept: application/vnd.github.v3+json" \
  "/repos/your-org/video-stream-archiving/pages" \
  --field source='{"branch":"main","path":"/docs"}'
```

### 8. Set Up Project Board

Create a GitHub Project board for issue tracking:

```bash
# Create project board
gh project create \
  --title "Video Stream Archiving" \
  --description "Project board for Video Stream Archiving development" \
  --public \
  --repo video-stream-archiving
```

### 9. Create Initial Release

The repository includes a comprehensive v1.0.0 release:

```bash
# Create release
gh release create v1.0.0 \
  --title "Video Stream Archiving System v1.0.0" \
  --notes-file RELEASE_NOTES.md \
  --latest
```

## 🔧 Development Workflow

### Branch Strategy

```
main (production)
├── develop (integration)
│   ├── feature/stream-detection
│   ├── feature/video-ingestion
│   ├── feature/metadata-processing
│   └── feature/monitoring
└── hotfix/critical-bug-fix
```

### Commit Convention

Follow conventional commits format:

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes
- `refactor`: Code refactoring
- `test`: Test changes
- `chore`: Maintenance tasks
- `perf`: Performance improvements
- `security`: Security fixes

### Pull Request Process

1. Create feature branch from `develop`
2. Make changes with proper commit messages
3. Run tests locally
4. Create pull request to `develop`
5. Address review feedback
6. Merge after approval
7. `develop` → `main` for releases

## 📊 Repository Health

### Badges

The repository includes comprehensive badges for:

- Build status
- Test coverage
- Code quality
- License
- Release version
- Repository metrics

### Metrics

Track the following metrics:

- Code coverage (target: >80%)
- Test pass rate (target: 100%)
- Build success rate (target: 100%)
- Security scan results (target: 0 high/critical issues)
- Performance benchmarks

### Quality Gates

Before merging to `main`, ensure:

- [ ] All tests pass
- [ ] Code coverage >80%
- [ ] No security vulnerabilities
- [ ] Documentation updated
- [ ] CHANGELOG updated
- [ ] Version bumped if needed

## 🔒 Security Configuration

### Branch Protection

- Require pull request reviews
- Require status checks to pass
- Include administrators
- Require conversation resolution
- Restrict force pushes
- Prevent branch deletion

### Access Control

- Use CODEOWNERS for critical files
- Implement review requirements for sensitive areas
- Configure team-based permissions
- Enable security advisories

### Automated Security

- Dependabot for dependency updates
- Code scanning for vulnerabilities
- Secret scanning for credentials
- Automated security testing

## 📚 Documentation

### Repository Structure

```
video-stream-archiving/
├── .github/                 # GitHub configuration
│   ├── workflows/           # GitHub Actions
│   ├── ISSUE_TEMPLATE/       # Issue templates
│   └── pull_request_template.md
├── docs/                    # Documentation
├── scripts/                  # Utility scripts
├── stacks/                   # CDK infrastructure
├── lambda/                   # Lambda functions
├── adapters/                 # Platform adapters
├── utils/                    # Shared utilities
├── tests/                    # Test suites
├── config/                   # Configuration files
├── requirements*.txt          # Python dependencies
├── package.json              # Node.js dependencies
├── pyproject.toml           # Python project config
├── README.md                 # Main documentation
├── CHANGELOG.md              # Version history
├── CONTRIBUTING.md           # Contribution guide
└── LICENSE                   # License information
```

### Documentation Standards

- README.md: Project overview and quick start
- CONTRIBUTING.md: Development guidelines
- CHANGELOG.md: Version history
- API.md: API documentation
- DEPLOYMENT.md: Deployment guide
- TROUBLESHOOTING.md: Common issues

## 🚀 Deployment

### Environments

- **Development**: `main` branch, minimal resources
- **Staging**: `develop` branch, production-like
- **Production**: Releases, full resources

### CI/CD Pipeline

```mermaid
graph LR
    A[Push to Branch] --> B{Branch Type}
    B -->|main| C[Full Pipeline]
    B -->|develop| D[Full Pipeline]
    B -->|PR| E[Lint/Test/Security]
    C --> F[Deploy to Production]
    D --> G[Deploy to Staging]
    E --> H[Deploy to Staging]
```

## 📞 Support

### Getting Help

1. **Documentation**: Check README and docs/
2. **Issues**: Create GitHub issue
3. **Discussions**: Start GitHub discussion
4. **Security**: Report via security advisory
5. **Email**: Contact maintainers

### Community

- **Contributors**: See README.md for list
- **Code of Conduct**: See CONTRIBUTING.md
- **License**: MIT License (see LICENSE file)

---

## ✅ Setup Checklist

After completing the setup, verify:

- [ ] Repository created on GitHub
- [ ] Remote origin configured
- [ ] Branch protection rules set
- [ ] Labels and milestones created
- [ ] CI/CD pipeline working
- [ ] Initial release created
- [ ] GitHub Pages enabled
- [ ] Project board configured
- [ ] Documentation accessible
- [ ] Team members added
- [ ] Notifications configured

## 🎯 Next Steps

Once the repository is set up:

1. **Clone for development**: `git clone https://github.com/your-org/video-stream-archiving.git`
2. **Set up development environment**: Follow README.md instructions
3. **Create feature branches**: `git checkout -b feature/new-feature`
4. **Start development**: Follow contributing guidelines
5. **Submit pull requests**: Use provided templates

---

This setup guide ensures the Video Stream Archiving System repository is properly configured for collaborative development, automated workflows, and community engagement.