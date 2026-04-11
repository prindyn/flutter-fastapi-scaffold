#!/bin/bash
set -e

# Install recommended Claude Code skills from skills.sh
# Usage:
#   ./scripts/install-skills.sh           # Install all recommended skills
#   ./scripts/install-skills.sh core      # Install core skills only
#   ./scripts/install-skills.sh list      # List available categories

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║        Claude Code Skills Installer (skills.sh)              ║${NC}"
echo -e "${BLUE}╚══════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check for npx
if ! command -v npx &> /dev/null; then
    echo "npx is required. Please install Node.js first."
    exit 1
fi

install_skill() {
    local repo=$1
    local name=$2
    echo -e "  ${GREEN}+${NC} Installing $name..."
    npx skills add "$repo" 2>/dev/null || echo "    (already installed or unavailable)"
}

install_core() {
    echo -e "${YELLOW}Installing Core skills...${NC}"
    install_skill "obra/superpowers" "systematic-debugging (41K+ installs)"
    install_skill "obra/superpowers" "test-driven-development (35K+ installs)"
    install_skill "github/awesome-copilot" "git-commit (18K+ installs)"
    install_skill "github/awesome-copilot" "conventional-commit (7.8K+ installs)"
    echo ""
}

install_code_review() {
    echo -e "${YELLOW}Installing Code Review skills...${NC}"
    install_skill "obra/superpowers" "requesting-code-review (39K+ installs)"
    install_skill "obra/superpowers" "receiving-code-review (32K+ installs)"
    install_skill "wshobson/agents" "code-review-excellence (10K+ installs)"
    echo ""
}

install_backend() {
    echo -e "${YELLOW}Installing Backend/API skills...${NC}"
    install_skill "wshobson/agents" "fastapi-templates (11K+ installs)"
    install_skill "wshobson/agents" "api-design-principles (15K+ installs)"
    install_skill "supercent-io/skills-template" "api-documentation (11K+ installs)"
    install_skill "supercent-io/skills-template" "backend-testing (11K+ installs)"
    echo ""
}

install_mobile() {
    echo -e "${YELLOW}Installing Mobile/Flutter skills...${NC}"
    install_skill "madteacher/mad-agents-skills" "flutter-animations (11K+ installs)"
    install_skill "expo/skills" "building-native-ui (24K+ installs)"
    install_skill "wshobson/agents" "mobile-ios-design (9.9K+ installs)"
    install_skill "wshobson/agents" "mobile-android-design (9.3K+ installs)"
    echo ""
}

install_testing() {
    echo -e "${YELLOW}Installing Testing skills...${NC}"
    install_skill "supercent-io/skills-template" "testing-strategies (10K+ installs)"
    install_skill "currents-dev/playwright-best-practices-skill" "playwright-best-practices (20K+ installs)"
    echo ""
}

install_deployment() {
    echo -e "${YELLOW}Installing Deployment/DevOps skills...${NC}"
    install_skill "vercel-labs/agent-skills" "deploy-to-vercel (23K+ installs)"
    install_skill "sickn33/antigravity-awesome-skills" "docker-expert (10K+ installs)"
    install_skill "github/awesome-copilot" "multi-stage-dockerfile (8.2K+ installs)"
    install_skill "xixu-me/skills" "github-actions-docs (42K+ installs)"
    echo ""
}

install_git() {
    echo -e "${YELLOW}Installing Git skills...${NC}"
    install_skill "obra/superpowers" "using-git-worktrees (26K+ installs)"
    install_skill "github/awesome-copilot" "gh-cli (13K+ installs)"
    echo ""
}

install_security() {
    echo -e "${YELLOW}Installing Security skills...${NC}"
    install_skill "supercent-io/skills-template" "security-best-practices (10K+ installs)"
    echo ""
}

case "${1:-all}" in
    all)
        echo -e "${YELLOW}Installing all recommended skills for Flutter + FastAPI...${NC}"
        echo ""
        install_core
        install_code_review
        install_backend
        install_mobile
        install_testing
        install_deployment
        install_git
        install_security
        ;;
    core)
        install_core
        ;;
    review|code-review)
        install_code_review
        ;;
    backend|api|fastapi)
        install_backend
        ;;
    mobile|flutter)
        install_mobile
        ;;
    testing|test)
        install_testing
        ;;
    deployment|deploy|devops)
        install_deployment
        ;;
    git)
        install_git
        ;;
    security)
        install_security
        ;;
    list)
        echo "Available skill categories:"
        echo ""
        echo "  all        - Install all recommended skills"
        echo "  core       - Debugging, TDD, git commits"
        echo "  review     - Code review best practices"
        echo "  backend    - FastAPI, API design"
        echo "  mobile     - Flutter, iOS, Android design"
        echo "  testing    - Testing strategies, Playwright"
        echo "  deployment - Docker, Vercel, GitHub Actions"
        echo "  git        - Git worktrees, gh CLI"
        echo "  security   - Security best practices"
        echo ""
        echo "Usage: $0 [category]"
        echo ""
        echo "Browse more skills at: https://skills.sh"
        ;;
    *)
        echo "Unknown category: $1"
        echo "Run '$0 list' to see available categories"
        exit 1
        ;;
esac

echo -e "${GREEN}Done!${NC}"
echo ""
echo "Skills installed to .claude/skills/"
echo "Browse more at: https://skills.sh"
