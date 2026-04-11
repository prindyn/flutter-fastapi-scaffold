#!/bin/bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║        Flutter + FastAPI Scaffold Setup                      ║${NC}"
echo -e "${BLUE}╚══════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check for required tools
check_requirements() {
    echo -e "${YELLOW}Checking requirements...${NC}"

    local missing=()

    command -v python3 >/dev/null 2>&1 || missing+=("python3")
    command -v flutter >/dev/null 2>&1 || missing+=("flutter")
    command -v pip >/dev/null 2>&1 || missing+=("pip")

    if [ ${#missing[@]} -ne 0 ]; then
        echo -e "${RED}Missing required tools: ${missing[*]}${NC}"
        echo "Please install them before continuing."
        exit 1
    fi

    echo -e "${GREEN}All requirements met!${NC}"
}

# Parse YAML config (simple parser)
parse_yaml() {
    local file=$1
    local prefix=$2
    local s='[[:space:]]*'
    local w='[a-zA-Z0-9_]*'

    sed -ne "s|^\($s\)\($w\)$s:$s\"\(.*\)\"$s\$|\1\2=\"\3\"|p" \
        -e "s|^\($s\)\($w\)$s:$s\(.*\)$s\$|\1\2=\"\3\"|p" "$file" |
    sed -e 's/[[:space:]]*#.*//' \
        -e 's/^[[:space:]]*//' \
        -e '/^$/d' \
        -e "s/^/${prefix}/"
}

# Load configuration
load_config() {
    if [ ! -f "scaffold.config.yaml" ]; then
        echo -e "${RED}Error: scaffold.config.yaml not found!${NC}"
        echo "Please create it from scaffold.config.yaml.example"
        exit 1
    fi

    echo -e "${YELLOW}Loading configuration...${NC}"

    # Extract key values using grep/sed (simple approach)
    PROJECT_NAME=$(grep "^  name:" scaffold.config.yaml | sed 's/.*: *"\?\([^"]*\)"\?/\1/' | tr -d ' ')
    DISPLAY_NAME=$(grep "^  display_name:" scaffold.config.yaml | sed 's/.*: *"\?\([^"]*\)"\?/\1/')
    BUNDLE_ID=$(grep "^  bundle_id:" scaffold.config.yaml | sed 's/.*: *"\?\([^"]*\)"\?/\1/' | tr -d ' ')
    DEEP_LINK_SCHEME=$(grep "^  deep_link_scheme:" scaffold.config.yaml | sed 's/.*: *"\?\([^"]*\)"\?/\1/' | tr -d ' ')
    TEAM_ID=$(grep "^  team_id:" scaffold.config.yaml | sed 's/.*: *"\?\([^"]*\)"\?/\1/' | tr -d ' ')

    echo -e "${GREEN}Configuration loaded:${NC}"
    echo "  Project: $PROJECT_NAME"
    echo "  Display: $DISPLAY_NAME"
    echo "  Bundle:  $BUNDLE_ID"
}

# Replace placeholders in files
replace_placeholders() {
    local file=$1

    if [ -f "$file" ]; then
        sed -i '' \
            -e "s/{{PROJECT_NAME}}/${PROJECT_NAME}/g" \
            -e "s/{{DISPLAY_NAME}}/${DISPLAY_NAME}/g" \
            -e "s/{{BUNDLE_ID}}/${BUNDLE_ID}/g" \
            -e "s/{{DEEP_LINK_SCHEME}}/${DEEP_LINK_SCHEME}/g" \
            -e "s/{{TEAM_ID}}/${TEAM_ID}/g" \
            "$file" 2>/dev/null || true
    fi
}

# Process all template files
process_templates() {
    echo -e "${YELLOW}Processing templates...${NC}"

    # Find all files and replace placeholders
    find . -type f \( -name "*.yaml" -o -name "*.yml" -o -name "*.json" -o -name "*.md" \
        -o -name "*.py" -o -name "*.dart" -o -name "*.sh" -o -name "*.toml" \
        -o -name "*.txt" -o -name "*.example" -o -name "Dockerfile" -o -name "*.plist" \) \
        -not -path "./.git/*" \
        -not -path "./setup.sh" | while read -r file; do
        replace_placeholders "$file"
    done

    echo -e "${GREEN}Templates processed!${NC}"
}

# Setup Python virtual environment
setup_backend() {
    echo -e "${YELLOW}Setting up backend...${NC}"

    cd backend

    # Create virtual environment
    python3 -m venv venv
    source venv/bin/activate

    # Install dependencies
    pip install --upgrade pip
    pip install -r requirements.txt

    # Copy env file
    if [ ! -f ".env" ]; then
        cp .env.example .env
        echo -e "${YELLOW}Created .env from .env.example - please edit with your values${NC}"
    fi

    deactivate
    cd ..

    echo -e "${GREEN}Backend setup complete!${NC}"
}

# Setup Flutter project
setup_flutter() {
    echo -e "${YELLOW}Setting up Flutter...${NC}"

    cd flutter

    # Get dependencies
    flutter pub get

    # Copy env file
    if [ ! -f ".env" ]; then
        cp .env.example .env
        echo -e "${YELLOW}Created .env from .env.example - please edit with your values${NC}"
    fi

    cd ..

    echo -e "${GREEN}Flutter setup complete!${NC}"
}

# Setup pre-commit hooks
setup_precommit() {
    echo -e "${YELLOW}Setting up pre-commit hooks...${NC}"

    pip install pre-commit
    pre-commit install

    echo -e "${GREEN}Pre-commit hooks installed!${NC}"
}

# Initialize git repository
setup_git() {
    echo -e "${YELLOW}Initializing git repository...${NC}"

    if [ ! -d ".git" ]; then
        git init
        git add .
        git commit -m "Initial scaffold setup"
    fi

    echo -e "${GREEN}Git repository initialized!${NC}"
}

# Install Claude Code skills from skills.sh
setup_skills() {
    echo -e "${YELLOW}Installing Claude Code skills from skills.sh...${NC}"

    if ! command -v npx &> /dev/null; then
        echo -e "${YELLOW}npx not found, skipping skills installation.${NC}"
        echo "Run './scripts/install-skills.sh' later after installing Node.js"
        return
    fi

    ./scripts/install-skills.sh all

    echo -e "${GREEN}Skills installed!${NC}"
}

# Print next steps
print_next_steps() {
    echo ""
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║                    Setup Complete!                           ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "${BLUE}Next steps:${NC}"
    echo ""
    echo "1. Configure environment files:"
    echo "   - backend/.env"
    echo "   - flutter/.env"
    echo ""
    echo "2. Set up GitHub repository secrets (see docs/SECRETS.md)"
    echo ""
    echo "3. Start development:"
    echo "   ${YELLOW}./scripts/dev.sh${NC}           # Start backend"
    echo "   ${YELLOW}cd flutter && flutter run${NC}  # Run Flutter app"
    echo ""
    echo "4. Run tests:"
    echo "   ${YELLOW}./scripts/test.sh${NC}"
    echo ""
    echo "5. Install more Claude Code skills:"
    echo "   ${YELLOW}./scripts/install-skills.sh list${NC}  # See categories"
    echo "   Browse more at: https://skills.sh"
    echo ""
}

# Main execution
main() {
    check_requirements
    load_config
    process_templates

    echo ""
    echo -e "${YELLOW}What would you like to set up?${NC}"
    echo "1) Everything + Claude Code skills (recommended)"
    echo "2) Everything (no skills)"
    echo "3) Backend only"
    echo "4) Flutter only"
    echo "5) Just process templates (no installs)"
    echo ""
    read -p "Choose option [1-5]: " choice

    case $choice in
        1)
            setup_backend
            setup_flutter
            setup_precommit
            setup_git
            setup_skills
            ;;
        2)
            setup_backend
            setup_flutter
            setup_precommit
            setup_git
            ;;
        3)
            setup_backend
            ;;
        4)
            setup_flutter
            ;;
        5)
            echo "Templates processed. Skipping installations."
            ;;
        *)
            echo -e "${RED}Invalid option${NC}"
            exit 1
            ;;
    esac

    print_next_steps
}

main "$@"
