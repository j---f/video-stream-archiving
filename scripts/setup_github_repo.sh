#!/bin/bash

# Video Stream Archiving - GitHub Repository Setup Script
# This script helps set up a GitHub repository and configure it properly

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
REPO_NAME="video-stream-archiving"
REPO_DESCRIPTION="A production-ready, serverless video stream archiving system built on AWS Lambda"
REPO_HOMEPAGE="https://github.com/your-org/video-stream-archiving"
REPO_TOPICS="video,streaming,archiving,aws,lambda,serverless,cdk,youtube,twitch,facebook,instagram"

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if GitHub CLI is installed
check_github_cli() {
    if ! command -v gh &> /dev/null; then
        print_error "GitHub CLI (gh) is not installed. Please install it first:"
        echo "  macOS: brew install gh"
        echo "  Ubuntu: sudo apt install gh"
        echo "  Other: https://cli.github.com/manual/installation"
        exit 1
    fi
    
    # Check if authenticated
    if ! gh auth status &> /dev/null; then
        print_error "GitHub CLI is not authenticated. Please run:"
        echo "  gh auth login"
        exit 1
    fi
    
    print_success "GitHub CLI is installed and authenticated"
}

# Create GitHub repository
create_repository() {
    print_status "Creating GitHub repository: $REPO_NAME"
    
    # Check if repository already exists
    if gh repo view "$REPO_NAME" &> /dev/null; then
        print_warning "Repository '$REPO_NAME' already exists"
        read -p "Do you want to continue with existing repository? (y/n): " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            exit 1
        fi
    else
        # Create new repository
        gh repo create "$REPO_NAME" \
            --description "$REPO_DESCRIPTION" \
            --homepage "$REPO_HOMEPAGE" \
            --public \
            --source=. \
            --remote=origin \
            --push \
            --topics "$REPO_TOPICS"
        
        print_success "Repository created successfully"
    fi
}

# Configure repository settings
configure_repository() {
    print_status "Configuring repository settings"
    
    # Enable issues
    gh repo edit "$REPO_NAME" --enable-issues
    
    # Enable discussions
    gh repo edit "$REPO_NAME" --enable-discussions
    
    # Enable wikis
    gh repo edit "$REPO_NAME" --enable-wiki
    
    # Set default branch to main
    gh repo edit "$REPO_NAME" --default-branch main
    
    # Enable auto-merge
    gh repo edit "$REPO_NAME" --enable-auto-merge
    
    # Enable delete-branch-on-merge
    gh repo edit "$REPO_NAME" --enable-delete-branch-on-merge
    
    print_success "Repository settings configured"
}

# Set up branch protection rules
setup_branch_protection() {
    print_status "Setting up branch protection rules for main branch"
    
    # Create branch protection rule for main branch
    gh api \
        --method PUT \
        --header "Accept: application/vnd.github.v3+json" \
        "/repos/$(gh repo view --json owner,name --jq '.owner.login + "/" + .name')/branches/main/protection" \
        --field required_status_checks='{"strict":true,"contexts":["ci/ci","build","test","lint","security"]}' \
        --field enforce_admins='false' \
        --field required_pull_request_reviews='{"required_approving_review_count":1,"dismiss_stale_reviews":true,"require_code_owner_reviews":false}' \
        --field restrictions='{"users":[],"teams":[]}' \
        --field allow_force_pushes='false' \
        --field allow_deletions='false' \
        --field required_conversation_resolution='true' \
        --field lock_branch='false' \
        --field allow_fork_syncing='false' \
        --silent > /dev/null || print_warning "Could not set up branch protection rules"
    
    print_success "Branch protection rules configured"
}

# Create initial release
create_release() {
    print_status "Creating initial release v1.0.0"
    
    # Generate release notes
    RELEASE_NOTES="## Video Stream Archiving System v1.0.0

### 🚀 Features
- Multi-platform support (YouTube, Twitch, Facebook Live, Instagram)
- Serverless architecture with AWS Lambda
- Automatic stream detection and recording
- Event-driven processing with EventBridge
- Scalable storage with S3 lifecycle policies
- Comprehensive monitoring and alerting
- CI/CD pipeline with GitHub Actions
- Security best practices implementation

### 🏗️ Infrastructure
- AWS CDK-based infrastructure as code
- Multi-environment support (dev, staging, prod)
- Automated deployment scripts
- Infrastructure monitoring and health checks

### 🔧 Development Tools
- Code quality tools (black, flake8, mypy)
- Pre-commit hooks
- Comprehensive testing framework
- Documentation and contribution guidelines

### 📚 Documentation
- Comprehensive README
- API documentation
- Deployment guides
- Troubleshooting guides
- Contributing guidelines

### 🔒 Security
- End-to-end encryption
- IAM roles with principle of least privilege
- Secure credential management
- Security scanning and vulnerability detection

### 🧪 Testing
- Unit tests with pytest
- Integration tests
- Test coverage reporting
- Automated test execution

### 📦 Package Management
- Python package configuration (pyproject.toml)
- Node.js dependencies for CDK
- Semantic versioning
- Automated release management

---

## Installation

\`\`\`bash
git clone https://github.com/your-org/video-stream-archiving.git
cd video-stream-archiving
pip install -r requirements.txt
./deploy.sh dev
\`\`\`

## Quick Start

1. Configure AWS credentials
2. Set up platform API keys
3. Deploy infrastructure: \`./deploy.sh dev\`
4. Configure channels in SSM Parameter Store
5. Test the deployment

## Documentation

- [README](https://github.com/your-org/video-stream-archiving/blob/main/README.md)
- [API Documentation](https://github.com/your-org/video-stream-archiving/blob/main/docs/API.md)
- [Deployment Guide](https://github.com/your-org/video-stream-archiving/blob/main/docs/DEPLOYMENT.md)
- [Contributing Guide](https://github.com/your-org/video-stream-archiving/blob/main/CONTRIBUTING.md)

## Support

- Create an issue for bug reports
- Start a discussion for questions
- Check the troubleshooting guide

---

Built with ❤️ for the video streaming community"
    
    # Create release
    gh release create v1.0.0 \
        --title "Video Stream Archiving System v1.0.0" \
        --notes "$RELEASE_NOTES" \
        --latest
    
    print_success "Initial release v1.0.0 created"
}

# Set up project boards
setup_project_boards() {
    print_status "Setting up project boards"
    
    # Create project board
    gh project create \
        --title "Video Stream Archiving" \
        --description "Project board for Video Stream Archiving development" \
        --public \
        --repo "$REPO_NAME" \
        --format json > project_info.json || print_warning "Could not create project board"
    
    print_success "Project board setup completed"
}

# Create labels
create_labels() {
    print_status "Creating issue labels"
    
    # Define labels
    labels=(
        "bug:Bug fix:cc0000"
        "enhancement:Enhancement:84b6fb"
        "documentation:Documentation:0075ca"
        "good first issue:Good first issue:7057ff"
        "help wanted:Help wanted:008672"
        "priority/critical:Priority/Critical:e11d21"
        "priority/high:Priority/High:fb8500"
        "priority/medium:Priority/Medium:fbca04"
        "priority/low:Priority/Low:1d76db"
        "question:Question:d876e3"
        "wontfix:Won't fix:ffffff"
        "security:Security:b60205"
        "performance:Performance:1d76db"
        "testing:Testing:5319e7"
        "deployment:Deployment:006b75"
        "infrastructure:Infrastructure:5849d4"
        "monitoring:Monitoring:89648e"
    )
    
    # Create labels
    for label in "${labels[@]}"; do
        IFS=':' read -r name color description <<< "$label"
        gh label create "$name" \
            --color "$color" \
            --description "$description" \
            --repo "$REPO_NAME" \
            --force || true
    done
    
    print_success "Issue labels created"
}

# Create milestones
create_milestones() {
    print_status "Creating project milestones"
    
    # Define milestones
    milestones=(
        "v1.1.0:Additional platform support and ML processing:2024-03-01"
        "v1.2.0:Advanced video processing and transcoding:2024-06-01"
        "v2.0.0:Multi-region deployment and GraphQL API:2024-09-01"
    )
    
    # Create milestones
    for milestone in "${milestones[@]}"; do
        IFS=':' read -r title description due_date <<< "$milestone"
        gh milestone create "$title" \
            --description "$description" \
            --due "$due_date" \
            --repo "$REPO_NAME" \
            --title "$title" || true
    done
    
    print_success "Project milestones created"
}

# Enable GitHub Pages
setup_github_pages() {
    print_status "Setting up GitHub Pages"
    
    # Enable GitHub Pages with main branch
    gh api \
        --method POST \
        --header "Accept: application/vnd.github.v3+json" \
        "/repos/$(gh repo view --json owner,name --jq '.owner.login + "/" + .name')/pages" \
        --field source='{"branch":"main","path":"/docs"}' \
        --silent > /dev/null || print_warning "Could not enable GitHub Pages"
    
    print_success "GitHub Pages configured"
}

# Main execution
main() {
    echo "🚀 Video Stream Archiving - GitHub Repository Setup"
    echo "=================================================="
    echo
    
    check_github_cli
    create_repository
    configure_repository
    setup_branch_protection
    create_release
    setup_project_boards
    create_labels
    create_milestones
    setup_github_pages
    
    echo
    print_success "GitHub repository setup completed!"
    echo
    echo "Repository URL: https://github.com/your-org/$REPO_NAME"
    echo "Issues: https://github.com/your-org/$REPO_NAME/issues"
    echo "Discussions: https://github.com/your-org/$REPO_NAME/discussions"
    echo "Wiki: https://github.com/your-org/$REPO_NAME/wiki"
    echo "Pages: https://your-org.github.io/$REPO_NAME/"
    echo
    print_status "Next steps:"
    echo "1. Review and update repository settings"
    echo "2. Add team members as collaborators"
    echo "3. Configure additional integrations"
    echo "4. Set up notifications"
    echo "5. Start development on feature branches"
}

# Run main function
main "$@"