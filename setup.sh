#!/bin/bash
set -euo pipefail

# Portable in-place sed: GNU sed needs `-i`, BSD/macOS sed needs `-i ''`.
# Detect the flavor once and expose it as an array so call sites can do:
#   "${SED_INPLACE[@]}" -e '...' file
if sed --version >/dev/null 2>&1; then
    SED_INPLACE=(sed -i)
else
    SED_INPLACE=(sed -i '')
fi

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║        Flutter + FastAPI Project Setup                       ║${NC}"
echo -e "${BLUE}╚══════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Install uv if not present
install_uv() {
    if command -v uv >/dev/null 2>&1; then
        return 0
    fi

    echo -e "${YELLOW}Installing uv...${NC}"

    if [[ "$OSTYPE" == "darwin"* ]] && command -v brew >/dev/null 2>&1; then
        brew install uv
    else
        curl -LsSf https://astral.sh/uv/install.sh | sh
        # Add to PATH for current session
        export PATH="$HOME/.local/bin:$PATH"
    fi

    echo -e "${GREEN}uv installed!${NC}"
}

# Check for required tools
check_requirements() {
    echo -e "${YELLOW}Checking requirements...${NC}"

    local missing=()

    command -v flutter >/dev/null 2>&1 || missing+=("flutter")

    # Install uv if not present
    install_uv || {
        echo -e "${RED}Failed to install uv${NC}"
        exit 1
    }

    if [ ${#missing[@]} -ne 0 ]; then
        echo -e "${RED}Missing required tools: ${missing[*]}${NC}"
        echo "Please install them before continuing."
        exit 1
    fi

    echo -e "${GREEN}All requirements met!${NC}"
}

# Load configuration
# Read a features.<name>.enabled boolean from scaffold.config.yaml.
# Prints "true" / "false" / "" (when the flag is absent).
feature_enabled() {
    awk -v feat="$1" '
        /^  [a-z_]+:[[:space:]]*$/ { cur = $1; sub(/:$/, "", cur); in_feat = (cur == feat) }
        in_feat && /^    enabled:/ { v = $2; gsub(/[^a-z]/, "", v); print v; exit }
    ' scaffold.config.yaml
}

# Read a scalar value (`key: value`) that lives inside a given top-level yaml
# block (e.g. `design_system:`). Scoping the lookup to the block avoids the
# foot-gun of grepping a generic key like `primary:`/`enabled:` across the
# whole file and matching the wrong section.
#
#   yaml_block_value design_system primary   ->  #6750A4
#
# Matches the key at any indentation deeper than the block header, so nested
# keys (e.g. design_system.colors.primary) are reachable. Strips surrounding
# quotes and trailing comments. Prints the first match within the block.
yaml_block_value() {
    awk -v block="$1" -v key="$2" '
        # Top-level block header (no indentation): start/stop scoping.
        /^[a-zA-Z0-9_]+:[[:space:]]*$/ {
            cur = $1; sub(/:$/, "", cur); in_block = (cur == block); next
        }
        in_block {
            if (match($0, "^[[:space:]]+" key ":[[:space:]]*")) {
                val = substr($0, RLENGTH + 1)
                if (val ~ /^"/) {
                    # Quoted value: take the content between the first quotes
                    # (a trailing # inside is data, not a comment).
                    sub(/^"/, "", val); sub(/".*$/, "", val)
                } else {
                    # Unquoted: strip a trailing comment, then surrounding space.
                    sub(/[[:space:]]+#.*$/, "", val)
                    gsub(/^[[:space:]]+|[[:space:]]+$/, "", val)
                }
                print val; exit
            }
        }
    ' scaffold.config.yaml
}

# Include or remove optional Flutter feature slices based on scaffold.config.yaml.
# Disabled features: remove the slice + leave its deps commented in pubspec.
# Enabled features: keep the slice + uncomment its deps. Runs after templates
# are processed and before `flutter pub get`.
gate_features() {
    [ -d flutter ] || return 0
    echo -e "${YELLOW}Applying feature flags...${NC}"

    # In-app purchases (RevenueCat)
    if [[ "$FEATURE_IAP" == "true" ]]; then
        echo "   + in_app_purchases (RevenueCat)"
        "${SED_INPLACE[@]}" 's/# purchases_flutter:/purchases_flutter:/; s/# purchases_ui_flutter:/purchases_ui_flutter:/' flutter/pubspec.yaml
    else
        rm -rf flutter/lib/features/purchases 2>/dev/null || true
        if [ -f flutter/lib/main.dart ]; then
            "${SED_INPLACE[@]}" '/IAP_WIRING/d' flutter/lib/main.dart
        fi
    fi

    # Offline data layer (Hive + connectivity_plus)
    if [[ "$FEATURE_OFFLINE" == "true" ]]; then
        echo "   + offline (hive + connectivity_plus)"
        "${SED_INPLACE[@]}" 's/# hive:/hive:/; s/# hive_flutter:/hive_flutter:/; s/# connectivity_plus:/connectivity_plus:/' flutter/pubspec.yaml
    else
        rm -rf flutter/lib/core/offline 2>/dev/null || true
    fi

    # Mobile hardening (screenshot protection + root/jailbreak detection)
    if [[ "$FEATURE_HARDENING" == "true" ]]; then
        echo "   + mobile_hardening (screen_protector + jailbreak detection)"
        "${SED_INPLACE[@]}" 's/# screen_protector:/screen_protector:/; s/# flutter_jailbreak_detection:/flutter_jailbreak_detection:/' flutter/pubspec.yaml
    else
        rm -f flutter/lib/core/security/secure_screen.dart 2>/dev/null || true
        rm -f flutter/lib/core/security/integrity_check.dart 2>/dev/null || true
    fi
}

load_config() {
    if [ ! -f "scaffold.config.yaml" ]; then
        echo -e "${RED}Error: scaffold.config.yaml not found!${NC}"
        echo "Please create it from scaffold.config.yaml.example"
        exit 1
    fi

    echo -e "${YELLOW}Loading configuration...${NC}"

    # Extract key values using grep/sed (extract value between quotes)
    PROJECT_NAME=$(grep "^  name:" scaffold.config.yaml | sed 's/.*: *"\([^"]*\)".*/\1/')
    DISPLAY_NAME=$(grep "^  display_name:" scaffold.config.yaml | sed 's/.*: *"\([^"]*\)".*/\1/')
    DESCRIPTION=$(grep "^  description:" scaffold.config.yaml | sed 's/.*: *"\([^"]*\)".*/\1/')
    BUNDLE_ID=$(grep "^  bundle_id:" scaffold.config.yaml | sed 's/.*: *"\([^"]*\)".*/\1/')
    DEEP_LINK_SCHEME=$(grep "^  deep_link_scheme:" scaffold.config.yaml | sed 's/.*: *"\([^"]*\)".*/\1/')
    TEAM_ID=$(grep "^  team_id:" scaffold.config.yaml | sed 's/.*: *"\([^"]*\)".*/\1/')

    # Auth provider — validated against the backend's auth provider registry,
    # the single source of truth for the provider list. A typo fails the
    # scaffold here rather than silently producing a backend that rejects it.
    AUTH_PROVIDER=$(yaml_block_value auth provider)
    if command -v python3 >/dev/null 2>&1; then
        if ! PYTHONPATH=backend python3 - "$AUTH_PROVIDER" <<'PY'
import sys
try:
    from app.services.auth.registry import provider_names
except Exception:
    sys.exit(0)  # registry unavailable here; skip (backend validates at boot)
name = (sys.argv[1] or "none").lower()
allowed = sorted(set(provider_names()) | {"none"})
if name not in allowed:
    sys.stderr.write(f"auth.provider {sys.argv[1]!r} is unknown; valid: {allowed}\n")
    sys.exit(1)
PY
        then
            echo -e "${RED}Error: invalid auth.provider in scaffold.config.yaml${NC}" >&2
            exit 1
        fi
    fi

    # Dart-safe project name (hyphens -> underscores, lowercase)
    DART_PROJECT_NAME=$(echo "$PROJECT_NAME" | tr '-' '_' | tr '[:upper:]' '[:lower:]')

    # Optional feature flags (off by default for a general-purpose scaffold)
    FEATURE_IAP=$(feature_enabled "in_app_purchases")
    FEATURE_OFFLINE=$(feature_enabled "offline")
    FEATURE_HARDENING=$(feature_enabled "mobile_hardening")

    # Load design system defaults (scoped to the design_system: block so a
    # generic key like `primary:`/`style:` can't match another section).
    DS_PRIMARY=$(yaml_block_value design_system primary)
    DS_SECONDARY=$(yaml_block_value design_system secondary)
    DS_TERTIARY=$(yaml_block_value design_system tertiary)
    DS_ERROR=$(yaml_block_value design_system error)
    DS_NEUTRAL=$(yaml_block_value design_system neutral)
    DS_STYLE=$(yaml_block_value design_system style)
    DS_HEADING_FONT=$(yaml_block_value design_system heading)
    DS_BODY_FONT=$(yaml_block_value design_system body)
    DS_MONO_FONT=$(yaml_block_value design_system mono)
    DS_CORNERS=$(yaml_block_value design_system corners)
    DS_DENSITY=$(yaml_block_value design_system density)
    DS_ELEVATION=$(yaml_block_value design_system elevation)

    # Compute default derived values from yaml
    DS_PRIMARY_HEX=$(echo "$DS_PRIMARY" | tr -d '#')
    DS_SECONDARY_HEX=$(echo "$DS_SECONDARY" | tr -d '#')
    DS_TERTIARY_HEX=$(echo "$DS_TERTIARY" | tr -d '#')
    DS_ERROR_HEX=$(echo "$DS_ERROR" | tr -d '#')
    DS_NEUTRAL_HEX=$(echo "$DS_NEUTRAL" | tr -d '#')

    case $DS_DENSITY in
        compact)  DS_DENSITY_MULTIPLIER="0.75" ;;
        spacious) DS_DENSITY_MULTIPLIER="1.25" ;;
        *)        DS_DENSITY_MULTIPLIER="1.0" ;;
    esac

    case $DS_CORNERS in
        none)   DS_RADIUS_BASE="0" ;;
        small)  DS_RADIUS_BASE="4" ;;
        large)  DS_RADIUS_BASE="16" ;;
        pill)   DS_RADIUS_BASE="999" ;;
        *)      DS_RADIUS_BASE="8" ;;
    esac

    if [[ "$DS_STYLE" == "dark_first" ]]; then
        DS_DEFAULT_THEME_MODE="ThemeMode.dark"
    else
        DS_DEFAULT_THEME_MODE="ThemeMode.system"
    fi

    # Default component library (can be overridden in configure_design_system)
    DS_COMPONENT_LIB="material"
    DS_SHADCN_EXPORT=""
    DS_FORUI_THEME="zinc"
    DS_ADD_ANIMATE=true

    echo -e "${GREEN}Configuration loaded:${NC}"
    echo "  Project: $PROJECT_NAME"
    echo "  Dart name: $DART_PROJECT_NAME"
    echo "  Display: $DISPLAY_NAME"
    echo "  Bundle:  $BUNDLE_ID"
    echo "  Features: in_app_purchases=${FEATURE_IAP:-false} offline=${FEATURE_OFFLINE:-false} mobile_hardening=${FEATURE_HARDENING:-false}"
}

# Configure design system interactively
configure_design_system() {
    echo ""
    echo -e "${BLUE}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║                    Design System Setup                       ║${NC}"
    echo -e "${BLUE}╚══════════════════════════════════════════════════════════════╝${NC}"
    echo ""

    # Step 1: Component library selection (FIRST)
    echo -e "${YELLOW}1. Component Library${NC}"
    echo ""
    echo "   1) shadcn_flutter  - 84 components, full design system (Recommended)"
    echo "   2) shadcn_ui       - 30+ components, works alongside Material"
    echo "   3) forui           - Minimal, built-in color themes"
    echo "   4) Material only   - Use only built-in Material 3 components"
    echo ""
    read -p "   Choose [1-4] (default: 1): " component_choice
    component_choice=${component_choice:-1}
    case $component_choice in
        1) DS_COMPONENT_LIB="shadcn_flutter" ;;
        2) DS_COMPONENT_LIB="shadcn_ui" ;;
        3) DS_COMPONENT_LIB="forui" ;;
        4) DS_COMPONENT_LIB="material" ;;
        *) DS_COMPONENT_LIB="shadcn_flutter" ;;
    esac

    # Step 2: Library-specific options
    DS_FORUI_THEME="zinc"
    if [[ "$DS_COMPONENT_LIB" == "forui" ]]; then
        # Forui has built-in themes, select one
        echo ""
        echo -e "${YELLOW}2. Forui Color Theme${NC}"
        echo ""
        echo "   1) zinc    - Neutral gray (default)"
        echo "   2) slate   - Cool gray"
        echo "   3) blue    - Professional blue"
        echo "   4) green   - Fresh green"
        echo "   5) red     - Bold red"
        echo "   6) rose    - Soft pink"
        echo "   7) orange  - Warm orange"
        echo "   8) yellow  - Bright yellow"
        echo "   9) violet  - Purple violet"
        echo ""
        read -p "   Choose [1-9] (default: 1): " forui_theme_choice
        forui_theme_choice=${forui_theme_choice:-1}
        case $forui_theme_choice in
            1) DS_FORUI_THEME="zinc" ;;
            2) DS_FORUI_THEME="slate" ;;
            3) DS_FORUI_THEME="blue" ;;
            4) DS_FORUI_THEME="green" ;;
            5) DS_FORUI_THEME="red" ;;
            6) DS_FORUI_THEME="rose" ;;
            7) DS_FORUI_THEME="orange" ;;
            8) DS_FORUI_THEME="yellow" ;;
            9) DS_FORUI_THEME="violet" ;;
            *) DS_FORUI_THEME="zinc" ;;
        esac
        echo ""
    else
        # For non-forui: customize colors, typography, etc.
        local step=2

        # Primary color
        echo ""
        echo -e "${YELLOW}${step}. Primary Brand Color${NC}"
        echo ""
        echo "   Common choices:"
        echo "   - #6750A4 (Purple)  - Creative, premium"
        echo "   - #1976D2 (Blue)    - Trust, professional"
        echo "   - #388E3C (Green)   - Growth, health, finance"
        echo "   - #D32F2F (Red)     - Energy, urgency"
        echo "   - #F57C00 (Orange)  - Friendly, playful"
        echo ""
        read -p "   Enter hex color (default: $DS_PRIMARY): " primary_input
        DS_PRIMARY=${primary_input:-$DS_PRIMARY}
        ((step++))

        # Typography
        echo ""
        echo -e "${YELLOW}${step}. Typography${NC}"
        echo ""
        echo "   Popular font pairings:"
        echo "   1) Inter / Inter           - Clean, modern, highly readable (Recommended)"
        echo "   2) Poppins / Open Sans     - Friendly, geometric"
        echo "   3) Roboto / Roboto         - Material Design native"
        echo "   4) Montserrat / Lato       - Elegant, editorial"
        echo "   5) Custom                  - Enter your own Google Fonts"
        echo ""
        read -p "   Choose [1-5] (default: 1): " font_choice
        font_choice=${font_choice:-1}
        case $font_choice in
            1) DS_HEADING_FONT="Inter"; DS_BODY_FONT="Inter" ;;
            2) DS_HEADING_FONT="Poppins"; DS_BODY_FONT="Open Sans" ;;
            3) DS_HEADING_FONT="Roboto"; DS_BODY_FONT="Roboto" ;;
            4) DS_HEADING_FONT="Montserrat"; DS_BODY_FONT="Lato" ;;
            5)
                read -p "   Heading font: " DS_HEADING_FONT
                read -p "   Body font: " DS_BODY_FONT
                ;;
        esac
        ((step++))

        # Corner radius
        echo ""
        echo -e "${YELLOW}${step}. Corner Radius${NC}"
        echo ""
        echo "   1) none   (0px)   - Sharp, technical, brutalist"
        echo "   2) small  (4px)   - Subtle, professional"
        echo "   3) medium (8px)   - Balanced, modern (Recommended)"
        echo "   4) large  (16px)  - Soft, friendly"
        echo "   5) pill   (999px) - Fully rounded, playful"
        echo ""
        local corner_default=3
        [[ "$DS_CORNERS" == "none" ]] && corner_default=1
        [[ "$DS_CORNERS" == "small" ]] && corner_default=2
        [[ "$DS_CORNERS" == "large" ]] && corner_default=4
        [[ "$DS_CORNERS" == "pill" ]] && corner_default=5
        read -p "   Choose [1-5] (default: $corner_default): " corner_choice
        corner_choice=${corner_choice:-$corner_default}
        case $corner_choice in
            1) DS_CORNERS="none" ;;
            2) DS_CORNERS="small" ;;
            3) DS_CORNERS="medium" ;;
            4) DS_CORNERS="large" ;;
            5) DS_CORNERS="pill" ;;
        esac
        ((step++))

        # Density
        echo ""
        echo -e "${YELLOW}${step}. Spacing Density${NC}"
        echo ""
        echo "   1) compact  - Tight spacing, more content visible. Best for: data-heavy apps"
        echo "   2) default  - Balanced whitespace (Recommended)"
        echo "   3) spacious - Generous padding. Best for: reading apps, luxury feel"
        echo ""
        local density_default=2
        [[ "$DS_DENSITY" == "compact" ]] && density_default=1
        [[ "$DS_DENSITY" == "spacious" ]] && density_default=3
        read -p "   Choose [1-3] (default: $density_default): " density_choice
        density_choice=${density_choice:-$density_default}
        case $density_choice in
            1) DS_DENSITY="compact" ;;
            2) DS_DENSITY="default" ;;
            3) DS_DENSITY="spacious" ;;
        esac
        ((step++))

        # Visual style
        echo ""
        echo -e "${YELLOW}${step}. Visual Style${NC}"
        echo ""
        echo "   1) minimal    - Clean, flat, lots of whitespace"
        echo "   2) bold       - Strong colors, prominent elements"
        echo "   3) soft       - Rounded, gentle gradients"
        echo "   4) dark_first - Dark theme as default"
        echo ""
        local style_default=1
        [[ "$DS_STYLE" == "bold" ]] && style_default=2
        [[ "$DS_STYLE" == "soft" ]] && style_default=3
        [[ "$DS_STYLE" == "dark_first" ]] && style_default=4
        read -p "   Choose style [1-4] (default: $style_default): " style_choice
        style_choice=${style_choice:-$style_default}
        case $style_choice in
            1) DS_STYLE="minimal" ;;
            2) DS_STYLE="bold" ;;
            3) DS_STYLE="soft" ;;
            4) DS_STYLE="dark_first" ;;
        esac
    fi

    # Compute derived values for templates

    # Strip # from hex colors
    DS_PRIMARY_HEX=$(echo "$DS_PRIMARY" | tr -d '#')
    DS_SECONDARY_HEX=$(echo "$DS_SECONDARY" | tr -d '#')
    DS_TERTIARY_HEX=$(echo "$DS_TERTIARY" | tr -d '#')
    DS_ERROR_HEX=$(echo "$DS_ERROR" | tr -d '#')
    DS_NEUTRAL_HEX=$(echo "$DS_NEUTRAL" | tr -d '#')

    # Density multiplier
    case $DS_DENSITY in
        compact)  DS_DENSITY_MULTIPLIER="0.75" ;;
        default)  DS_DENSITY_MULTIPLIER="1.0" ;;
        spacious) DS_DENSITY_MULTIPLIER="1.25" ;;
        *)        DS_DENSITY_MULTIPLIER="1.0" ;;
    esac

    # Radius base (in pixels)
    case $DS_CORNERS in
        none)   DS_RADIUS_BASE="0" ;;
        small)  DS_RADIUS_BASE="4" ;;
        medium) DS_RADIUS_BASE="8" ;;
        large)  DS_RADIUS_BASE="16" ;;
        pill)   DS_RADIUS_BASE="999" ;;
        *)      DS_RADIUS_BASE="8" ;;
    esac

    # Default theme mode
    if [[ "$DS_STYLE" == "dark_first" ]]; then
        DS_DEFAULT_THEME_MODE="ThemeMode.dark"
    else
        DS_DEFAULT_THEME_MODE="ThemeMode.system"
    fi

    # Animation library (works with any component library)
    echo ""
    echo -e "${YELLOW}Add Animations?${NC}"
    echo ""
    echo "   flutter_animate - Declarative animations, effects, and transitions"
    echo ""
    read -p "   Add flutter_animate? [Y/n]: " add_animate
    if [[ "$add_animate" =~ ^[Nn]$ ]]; then
        DS_ADD_ANIMATE=false
    else
        DS_ADD_ANIMATE=true
    fi

    # Component categories (if using shadcn)
    if [[ "$DS_COMPONENT_LIB" == "shadcn_flutter" ]] || [[ "$DS_COMPONENT_LIB" == "shadcn_ui" ]]; then
        echo ""
        echo -e "${YELLOW}Component Categories${NC}"
        echo "   Select which component categories to include (comma-separated):"
        echo ""
        echo "   1) forms      - Button, Input, Select, Checkbox, Radio, Switch, DatePicker"
        echo "   2) feedback   - Alert, Dialog, Toast, Progress, Skeleton"
        echo "   3) layout     - Card, Divider, Stepper, Tabs, Accordion"
        echo "   4) navigation - Breadcrumb, Menu, Pagination, Tabs"
        echo "   5) data       - Avatar, Badge, Table, Calendar"
        echo "   6) all        - Include all components (Recommended)"
        echo ""
        read -p "   Choose categories [e.g., 1,2,3 or 6] (default: 6): " category_input
        category_input=${category_input:-6}

        DS_COMPONENTS_FORMS=false
        DS_COMPONENTS_FEEDBACK=false
        DS_COMPONENTS_LAYOUT=false
        DS_COMPONENTS_NAVIGATION=false
        DS_COMPONENTS_DATA=false

        if [[ "$category_input" == *"6"* ]] || [[ "$category_input" == "all" ]]; then
            DS_COMPONENTS_FORMS=true
            DS_COMPONENTS_FEEDBACK=true
            DS_COMPONENTS_LAYOUT=true
            DS_COMPONENTS_NAVIGATION=true
            DS_COMPONENTS_DATA=true
        else
            [[ "$category_input" == *"1"* ]] && DS_COMPONENTS_FORMS=true
            [[ "$category_input" == *"2"* ]] && DS_COMPONENTS_FEEDBACK=true
            [[ "$category_input" == *"3"* ]] && DS_COMPONENTS_LAYOUT=true
            [[ "$category_input" == *"4"* ]] && DS_COMPONENTS_NAVIGATION=true
            [[ "$category_input" == *"5"* ]] && DS_COMPONENTS_DATA=true
        fi
    fi

    # Set component theme export based on component library
    case $DS_COMPONENT_LIB in
        shadcn_flutter)
            DS_SHADCN_EXPORT="export 'shadcn_theme.dart';"
            ;;
        forui)
            DS_SHADCN_EXPORT="export 'forui_theme.dart';"
            ;;
        *)
            # shadcn_ui works with Material, material-only needs no extra theme
            DS_SHADCN_EXPORT="// Using Material components"
            ;;
    esac
    echo ""

    # Summary
    echo -e "${GREEN}Design System Configuration:${NC}"
    echo "   Style:      $DS_STYLE"
    echo "   Primary:    $DS_PRIMARY"
    echo "   Fonts:      $DS_HEADING_FONT / $DS_BODY_FONT"
    echo "   Corners:    $DS_CORNERS"
    echo "   Density:    $DS_DENSITY"
    echo "   Components: $DS_COMPONENT_LIB"
    if [[ "$DS_ADD_ANIMATE" == "true" ]]; then
        echo "   Animations: flutter_animate"
    fi
    echo ""
}

# Replace placeholders in files
replace_placeholders() {
    local file=$1

    if [ -f "$file" ]; then
        "${SED_INPLACE[@]}" \
            -e "s/{{PROJECT_NAME}}/${PROJECT_NAME}/g" \
            -e "s/{{DART_PROJECT_NAME}}/${DART_PROJECT_NAME}/g" \
            -e "s/{{DISPLAY_NAME}}/${DISPLAY_NAME}/g" \
            -e "s/{{DESCRIPTION}}/${DESCRIPTION}/g" \
            -e "s/{{BUNDLE_ID}}/${BUNDLE_ID}/g" \
            -e "s/{{DEEP_LINK_SCHEME}}/${DEEP_LINK_SCHEME}/g" \
            -e "s/{{TEAM_ID}}/${TEAM_ID}/g" \
            -e "s/{{DS_PRIMARY}}/${DS_PRIMARY}/g" \
            -e "s/{{DS_SECONDARY}}/${DS_SECONDARY}/g" \
            -e "s/{{DS_TERTIARY}}/${DS_TERTIARY}/g" \
            -e "s/{{DS_ERROR}}/${DS_ERROR}/g" \
            -e "s/{{DS_NEUTRAL}}/${DS_NEUTRAL}/g" \
            -e "s/{{DS_STYLE}}/${DS_STYLE}/g" \
            -e "s/{{DS_HEADING_FONT}}/${DS_HEADING_FONT}/g" \
            -e "s/{{DS_BODY_FONT}}/${DS_BODY_FONT}/g" \
            -e "s/{{DS_MONO_FONT}}/${DS_MONO_FONT}/g" \
            -e "s/{{DS_CORNERS}}/${DS_CORNERS}/g" \
            -e "s/{{DS_DENSITY}}/${DS_DENSITY}/g" \
            -e "s/{{DS_ELEVATION}}/${DS_ELEVATION}/g" \
            -e "s/{{DS_PRIMARY_HEX}}/${DS_PRIMARY_HEX}/g" \
            -e "s/{{DS_SECONDARY_HEX}}/${DS_SECONDARY_HEX}/g" \
            -e "s/{{DS_TERTIARY_HEX}}/${DS_TERTIARY_HEX}/g" \
            -e "s/{{DS_ERROR_HEX}}/${DS_ERROR_HEX}/g" \
            -e "s/{{DS_NEUTRAL_HEX}}/${DS_NEUTRAL_HEX}/g" \
            -e "s/{{DS_DENSITY_MULTIPLIER}}/${DS_DENSITY_MULTIPLIER}/g" \
            -e "s/{{DS_RADIUS_BASE}}/${DS_RADIUS_BASE}/g" \
            -e "s/{{DS_DEFAULT_THEME_MODE}}/${DS_DEFAULT_THEME_MODE}/g" \
            -e "s/{{DS_COMPONENT_LIB}}/${DS_COMPONENT_LIB}/g" \
            -e "s/{{DS_FORUI_THEME}}/${DS_FORUI_THEME}/g" \
            -e "s|{{DS_SHADCN_EXPORT}}|${DS_SHADCN_EXPORT}|g" \
            "$file"
    fi
}

# Process a single template file with all placeholder replacements
process_single_template() {
    local input_file=$1
    local output_file=$2

    # Ensure output directory exists
    mkdir -p "$(dirname "$output_file")"

    sed -e "s/{{PROJECT_NAME}}/${PROJECT_NAME}/g" \
        -e "s/{{DART_PROJECT_NAME}}/${DART_PROJECT_NAME}/g" \
        -e "s/{{DISPLAY_NAME}}/${DISPLAY_NAME}/g" \
        -e "s/{{DESCRIPTION}}/${DESCRIPTION}/g" \
        -e "s/{{BUNDLE_ID}}/${BUNDLE_ID}/g" \
        -e "s/{{DEEP_LINK_SCHEME}}/${DEEP_LINK_SCHEME}/g" \
        -e "s/{{TEAM_ID}}/${TEAM_ID}/g" \
        -e "s/{{DS_PRIMARY}}/${DS_PRIMARY}/g" \
        -e "s/{{DS_SECONDARY}}/${DS_SECONDARY}/g" \
        -e "s/{{DS_TERTIARY}}/${DS_TERTIARY}/g" \
        -e "s/{{DS_ERROR}}/${DS_ERROR}/g" \
        -e "s/{{DS_NEUTRAL}}/${DS_NEUTRAL}/g" \
        -e "s/{{DS_STYLE}}/${DS_STYLE}/g" \
        -e "s/{{DS_HEADING_FONT}}/${DS_HEADING_FONT}/g" \
        -e "s/{{DS_BODY_FONT}}/${DS_BODY_FONT}/g" \
        -e "s/{{DS_MONO_FONT}}/${DS_MONO_FONT}/g" \
        -e "s/{{DS_CORNERS}}/${DS_CORNERS}/g" \
        -e "s/{{DS_DENSITY}}/${DS_DENSITY}/g" \
        -e "s/{{DS_ELEVATION}}/${DS_ELEVATION}/g" \
        -e "s/{{DS_PRIMARY_HEX}}/${DS_PRIMARY_HEX}/g" \
        -e "s/{{DS_SECONDARY_HEX}}/${DS_SECONDARY_HEX}/g" \
        -e "s/{{DS_TERTIARY_HEX}}/${DS_TERTIARY_HEX}/g" \
        -e "s/{{DS_ERROR_HEX}}/${DS_ERROR_HEX}/g" \
        -e "s/{{DS_NEUTRAL_HEX}}/${DS_NEUTRAL_HEX}/g" \
        -e "s/{{DS_DENSITY_MULTIPLIER}}/${DS_DENSITY_MULTIPLIER}/g" \
        -e "s/{{DS_RADIUS_BASE}}/${DS_RADIUS_BASE}/g" \
        -e "s/{{DS_DEFAULT_THEME_MODE}}/${DS_DEFAULT_THEME_MODE}/g" \
        -e "s/{{DS_COMPONENT_LIB}}/${DS_COMPONENT_LIB}/g" \
        -e "s/{{DS_FORUI_THEME}}/${DS_FORUI_THEME}/g" \
        -e "s|{{DS_SHADCN_EXPORT}}|${DS_SHADCN_EXPORT}|g" \
        "$input_file" > "$output_file"

    echo -e "${GREEN}Generated ${output_file}${NC}"
}

# Process all template files
process_templates() {
    echo -e "${YELLOW}Processing templates...${NC}"

    # Process Flutter templates from flutter/templates/ folder
    # Output to flutter/ (removing templates/ from path)
    if [ -d "flutter/templates" ]; then
        find flutter/templates -type f -name "*.template" | while read -r file; do
            # Remove 'flutter/templates/' prefix and '.template' suffix
            local relative_path="${file#flutter/templates/}"
            local output="flutter/${relative_path%.template}"
            process_single_template "$file" "$output"
        done
    fi

    # Process other .template files (non-Flutter)
    find . -type f -name "*.template" \
        -not -path "./.git/*" \
        -not -path "./flutter/templates/*" | while read -r file; do
        local output="${file%.template}"
        process_single_template "$file" "$output"
    done

    # Process regular files in-place (for any remaining placeholders)
    find . -type f \( -name "*.yaml" -o -name "*.yml" -o -name "*.json" -o -name "*.md" \
        -o -name "*.py" -o -name "*.dart" -o -name "*.sh" -o -name "*.toml" \
        -o -name "*.txt" -o -name "*.example" -o -name "Dockerfile" -o -name "*.plist" \) \
        -not -path "./.git/*" \
        -not -path "./flutter/templates/*" \
        -not -path "./setup.sh" | while read -r file; do
        replace_placeholders "$file"
    done

    # Remove flutter/pubspec.yaml and pubspec.lock from .gitignore: this is an
    # application (not a package), so both the manifest and the lockfile should
    # be committed for reproducible builds.
    if [ -f .gitignore ]; then
        "${SED_INPLACE[@]}" \
            -e '/^flutter\/pubspec\.yaml$/d' \
            -e '/^flutter\/pubspec\.lock$/d' \
            .gitignore
    fi

    # Fail loudly if any template token survived processing — a silent literal
    # {{TOKEN}} shipping into a generated project is a correctness bug.
    local residual
    residual=$(grep -rlE '\{\{[A-Z0-9_]+\}\}' . \
        --exclude-dir=.git \
        --exclude-dir=node_modules \
        --exclude-dir=.venv \
        --exclude-dir=venv \
        --exclude-dir=templates \
        --exclude='*.template' \
        --exclude='setup.sh' \
        2>/dev/null || true)
    if [ -n "$residual" ]; then
        echo -e "${RED}Error: unresolved template placeholders remain in:${NC}" >&2
        echo "$residual" | sed 's/^/  - /' >&2
        echo -e "${RED}Aborting — generated project would contain literal {{TOKENS}}.${NC}" >&2
        exit 1
    fi

    echo -e "${GREEN}Templates processed!${NC}"
}

# Setup Python virtual environment
setup_backend() {
    echo -e "${YELLOW}Setting up backend...${NC}"

    cd backend

    # Read required Python version from .python-version
    local python_version="3.13"
    if [ -f ".python-version" ]; then
        python_version=$(cat .python-version | tr -d '[:space:]')
    fi

    echo -e "${BLUE}Required Python version: ${python_version}${NC}"

    # Install Python version via uv
    echo -e "${YELLOW}Installing Python ${python_version} via uv...${NC}"
    uv python install "$python_version"

    # Remove existing venv if it exists with wrong Python version
    for venv_dir in .venv venv; do
        if [ -d "$venv_dir" ]; then
            local venv_python_version
            venv_python_version=$(./$venv_dir/bin/python --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | head -1)

            if [ "$venv_python_version" != "${python_version%.*}" ]; then
                echo -e "${YELLOW}Removing existing ${venv_dir} (Python ${venv_python_version}) to use Python ${python_version}...${NC}"
                rm -rf "$venv_dir"
            fi
        fi
    done

    # Create virtual environment with uv
    uv venv --python "$python_version"
    source .venv/bin/activate

    # Install dependencies with uv (much faster than pip)
    echo -e "${YELLOW}Installing dependencies...${NC}"
    uv pip install -r requirements.txt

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

    # Generate platform files (ios, android, web, etc.) if missing
    if [ ! -d "ios/Runner" ] || [ ! -d "android/app" ] || [ ! -d "web" ]; then
        echo -e "${YELLOW}Generating platform files...${NC}"
        flutter create . --project-name "$DART_PROJECT_NAME" --org "${BUNDLE_ID%.*}"
    fi

    # Add component library dependency if selected
    # Version constraints ensure compatibility with current Flutter SDK
    case $DS_COMPONENT_LIB in
        shadcn_flutter)
            echo -e "${YELLOW}Adding shadcn_flutter components...${NC}"
            flutter pub add 'shadcn_flutter:^0.0.52'
            ;;
        shadcn_ui)
            echo -e "${YELLOW}Adding shadcn_ui components...${NC}"
            flutter pub add 'shadcn_ui:^0.10.0'
            ;;
        forui)
            echo -e "${YELLOW}Adding forui components...${NC}"
            flutter pub add 'forui:^0.20.0'
            ;;
    esac

    # Hive local storage is enabled by the `offline` feature flag (see
    # gate_features); it stores JSON only, so no hive_generator / forui conflict.

    # Add animation library if selected (works with any component library)
    if [[ "${DS_ADD_ANIMATE:-false}" == "true" ]]; then
        echo -e "${YELLOW}Adding flutter_animate...${NC}"
        flutter pub add flutter_animate
    fi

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

# Check if cloned from template and reset git history
check_template_clone() {
    if [ ! -d ".git" ]; then
        return 0
    fi

    local origin_url
    origin_url=$(git remote get-url origin 2>/dev/null || echo "")

    if [[ "$origin_url" == *"flutter-fastapi-scaffold"* ]]; then
        echo ""
        echo -e "${YELLOW}Detected: You cloned the template repository directly.${NC}"
        echo -e "For future projects, consider using the ${GREEN}\"Use this template\"${NC} button on GitHub."
        echo ""
        echo -e "Removing template git history for a fresh start..."
        rm -rf .git
        echo -e "${GREEN}Git history cleared!${NC}"
        echo ""
    fi
}

# Initialize git repository or update existing
setup_git() {
    echo -e "${YELLOW}Setting up git repository...${NC}"

    if [ ! -d ".git" ]; then
        git init
        git add .
        git commit -m "Initial project setup"
        echo -e "${GREEN}Git repository initialized!${NC}"
    elif [ -n "$(git status --porcelain)" ]; then
        # Add changes and amend initial commit
        git add .
        git commit --amend -m "Initial project setup"
        echo -e "${GREEN}Project setup committed!${NC}"
    else
        echo -e "${GREEN}Git repository already up to date.${NC}"
    fi
}

# Detect OS type
detect_os() {
    if [[ "$OSTYPE" == "darwin"* ]]; then
        echo "macos"
    elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
        if [[ -f /etc/debian_version ]]; then
            echo "debian"
        elif [[ -f /etc/arch-release ]]; then
            echo "arch"
        elif [[ -f /etc/fedora-release ]]; then
            echo "fedora"
        elif [[ -f /etc/redhat-release ]]; then
            echo "rhel"
        elif [[ -f /etc/alpine-release ]]; then
            echo "alpine"
        else
            echo "linux"
        fi
    elif [[ "$OSTYPE" == "msys" ]] || [[ "$OSTYPE" == "cygwin" ]]; then
        echo "windows"
    else
        echo "unknown"
    fi
}

# Detect current shell
detect_shell() {
    local shell_name
    shell_name=$(basename "$SHELL")
    echo "$shell_name"
}

# Get shell config file
get_shell_config() {
    local shell_name=$1
    case $shell_name in
        zsh)  echo "$HOME/.zshrc" ;;
        bash)
            if [[ -f "$HOME/.bash_profile" ]]; then
                echo "$HOME/.bash_profile"
            else
                echo "$HOME/.bashrc"
            fi
            ;;
        fish) echo "$HOME/.config/fish/config.fish" ;;
        *)    echo "$HOME/.profile" ;;
    esac
}

# Install direnv based on OS
install_direnv() {
    local os_type=$1

    echo -e "${YELLOW}Installing direnv for ${os_type}...${NC}"

    case $os_type in
        macos)
            if command -v brew &> /dev/null; then
                brew install direnv
            else
                echo -e "${RED}Homebrew not found. Installing via curl...${NC}"
                curl -sfL https://direnv.net/install.sh | bash
            fi
            ;;
        debian)
            sudo apt-get update && sudo apt-get install -y direnv
            ;;
        arch)
            sudo pacman -S --noconfirm direnv
            ;;
        fedora)
            sudo dnf install -y direnv
            ;;
        rhel)
            sudo yum install -y direnv || {
                echo -e "${YELLOW}direnv not in repos, installing via curl...${NC}"
                curl -sfL https://direnv.net/install.sh | bash
            }
            ;;
        alpine)
            sudo apk add direnv
            ;;
        linux)
            # Generic Linux - try curl installer
            echo -e "${YELLOW}Using universal installer...${NC}"
            curl -sfL https://direnv.net/install.sh | bash
            export PATH="$HOME/.local/bin:$PATH"
            ;;
        windows)
            if command -v scoop &> /dev/null; then
                scoop install direnv
            elif command -v choco &> /dev/null; then
                choco install direnv
            else
                echo -e "${RED}Please install direnv manually: https://direnv.net/docs/installation.html${NC}"
                return 1
            fi
            ;;
        *)
            echo -e "${RED}Unknown OS. Please install direnv manually: https://direnv.net/docs/installation.html${NC}"
            return 1
            ;;
    esac
}

# Configure shell hook for direnv
configure_shell_hook() {
    local shell_name=$1
    local config_file=$2
    local hook_line

    case $shell_name in
        zsh)
            hook_line='eval "$(direnv hook zsh)"'
            ;;
        bash)
            hook_line='eval "$(direnv hook bash)"'
            ;;
        fish)
            hook_line='direnv hook fish | source'
            ;;
        *)
            echo -e "${YELLOW}Unknown shell: $shell_name. Please add direnv hook manually.${NC}"
            return 1
            ;;
    esac

    # Check if hook already exists
    if grep -q "direnv hook" "$config_file" 2>/dev/null; then
        echo -e "${GREEN}direnv hook already configured in $config_file${NC}"
        return 0
    fi

    # Add hook to config file
    echo "" >> "$config_file"
    echo "# direnv hook - added by setup.sh" >> "$config_file"
    echo "$hook_line" >> "$config_file"

    echo -e "${GREEN}Added direnv hook to $config_file${NC}"
    return 0
}

# Setup direnv for script shortcuts
setup_direnv() {
    echo -e "${YELLOW}Setting up direnv...${NC}"

    local os_type
    local shell_name
    local config_file
    local needs_restart=false

    os_type=$(detect_os)
    shell_name=$(detect_shell)
    config_file=$(get_shell_config "$shell_name")

    echo -e "${BLUE}Detected: OS=${os_type}, Shell=${shell_name}${NC}"

    # Install direnv if not present
    if ! command -v direnv &> /dev/null; then
        install_direnv "$os_type" || {
            echo -e "${RED}Failed to install direnv${NC}"
            return 1
        }
        needs_restart=true
    else
        echo -e "${GREEN}direnv already installed${NC}"
    fi

    # Configure shell hook
    if ! grep -q "direnv hook" "$config_file" 2>/dev/null; then
        configure_shell_hook "$shell_name" "$config_file"
        needs_restart=true
    fi

    # Allow direnv for this directory
    direnv allow . 2>/dev/null || true

    echo -e "${GREEN}direnv configured!${NC}"

    if [[ "$needs_restart" == true ]]; then
        echo ""
        echo -e "${YELLOW}NOTE: Restart your terminal or run:${NC}"
        echo -e "   ${BLUE}source $config_file${NC}"
        echo ""
    fi
}

# Install Claude Code skills from skills.sh
setup_skills() {
    echo -e "${YELLOW}Installing Claude Code skills from skills.sh...${NC}"

    if ! command -v npx &> /dev/null; then
        echo -e "${YELLOW}npx not found, skipping skills installation.${NC}"
        echo "Run './scripts/install-skills' later after installing Node.js"
        return
    fi

    ./scripts/install-skills all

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
    echo "3. Start development (direnv adds scripts/ to PATH):"
    echo -e "   ${YELLOW}run-dev${NC}                     # Start backend"
    echo -e "   ${YELLOW}cd flutter && flutter run${NC}  # Run Flutter app"
    echo ""
    echo "4. Run tests:"
    echo -e "   ${YELLOW}run-test${NC}"
    echo ""
    echo "5. Manage MCP servers:"
    echo -e "   ${YELLOW}mcp-switch list${NC}            # Show profiles"
    echo -e "   ${YELLOW}mcp-switch enable github${NC}   # Enable profile"
    echo ""
    echo "6. Install more Claude Code skills:"
    echo -e "   ${YELLOW}install-skills list${NC}     # See categories"
    echo "   Browse more at: https://skills.sh"
    echo ""
}

# Main execution
main() {
    # First: check if cloned from template and clear git history
    check_template_clone

    check_requirements
    load_config

    echo ""
    echo -e "${YELLOW}What would you like to set up?${NC}"
    echo "1) Everything + Claude Code skills (recommended)"
    echo "2) Everything (no skills)"
    echo "3) Backend only"
    echo "4) Flutter only"
    echo "5) Just process templates (no installs)"
    echo ""
    read -p "Choose option [1-5]: " choice

    # Configure design system for Flutter-related options
    case $choice in
        1|2|4)
            configure_design_system
            ;;
    esac

    # Process templates after design system is configured
    process_templates

    # Clean up unused component theme files after template processing
    case $DS_COMPONENT_LIB in
        shadcn_flutter)
            # Only shadcn_flutter uses shadcn_theme.dart
            rm -f flutter/lib/core/theme/forui_theme.dart 2>/dev/null || true
            ;;
        forui)
            rm -f flutter/lib/core/theme/shadcn_theme.dart 2>/dev/null || true
            ;;
        *)
            # shadcn_ui uses Material, material-only needs no extra theme files
            rm -f flutter/lib/core/theme/shadcn_theme.dart 2>/dev/null || true
            rm -f flutter/lib/core/theme/forui_theme.dart 2>/dev/null || true
            ;;
    esac

    # Include/remove optional feature slices per scaffold.config.yaml
    gate_features

    case $choice in
        1)
            setup_backend
            setup_flutter
            setup_git
            setup_precommit
            setup_direnv
            setup_skills
            ;;
        2)
            setup_backend
            setup_flutter
            setup_git
            setup_precommit
            setup_direnv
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
