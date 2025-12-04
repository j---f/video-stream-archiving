"""
Version information for Video Stream Archiving System.

This module provides version information following semantic versioning (SemVer).
Format: MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]

Example versions:
- 1.0.0 (stable release)
- 1.1.0-alpha.1 (pre-release)
- 1.2.3+build.123 (build metadata)
"""

__version__ = "1.0.0"
__version_info__ = (1, 0, 0)

# Version metadata
__release_date__ = "2023-12-04"
__build_date__ = "2023-12-04"
__git_commit__ = None  # Will be set during build process
__git_branch__ = None  # Will be set during build process


def get_version() -> str:
    """
    Get the current version string.
    
    Returns:
        The version string following semantic versioning.
    """
    return __version__


def get_version_info() -> tuple:
    """
    Get the version as a tuple of integers.
    
    Returns:
        Tuple of (major, minor, patch) version numbers.
    """
    return __version_info__


def is_prerelease() -> bool:
    """
    Check if the current version is a pre-release.
    
    Returns:
        True if the version contains pre-release identifiers.
    """
    return "-" in __version__


def is_stable() -> bool:
    """
    Check if the current version is stable (no pre-release identifiers).
    
    Returns:
        True if the version is stable.
    """
    return not is_prerelease()


def get_build_info() -> dict:
    """
    Get build information including git details.
    
    Returns:
        Dictionary containing build metadata.
    """
    return {
        "version": __version__,
        "version_info": __version_info__,
        "release_date": __release_date__,
        "build_date": __build_date__,
        "git_commit": __git_commit,
        "git_branch": __git_branch,
        "is_prerelease": is_prerelease(),
        "is_stable": is_stable(),
    }


def version_tuple_to_string(version_tuple: tuple) -> str:
    """
    Convert a version tuple to a string.
    
    Args:
        version_tuple: Tuple of (major, minor, patch) version numbers.
        
    Returns:
        Version string in format "MAJOR.MINOR.PATCH".
    """
    if len(version_tuple) >= 3:
        return f"{version_tuple[0]}.{version_tuple[1]}.{version_tuple[2]}"
    return ".".join(map(str, version_tuple))


def version_string_to_tuple(version_string: str) -> tuple:
    """
    Convert a version string to a tuple of integers.
    
    Args:
        version_string: Version string in format "MAJOR.MINOR.PATCH".
        
    Returns:
        Tuple of (major, minor, patch) version numbers.
    """
    # Remove pre-release and build metadata
    clean_version = version_string.split("-")[0].split("+")[0]
    
    try:
        parts = clean_version.split(".")
        return tuple(int(part) for part in parts[:3])
    except (ValueError, IndexError):
        raise ValueError(f"Invalid version string: {version_string}")


def compare_versions(version1: str, version2: str) -> int:
    """
    Compare two version strings.
    
    Args:
        version1: First version string.
        version2: Second version string.
        
    Returns:
        -1 if version1 < version2
         0 if version1 == version2
         1 if version1 > version2
    """
    v1_tuple = version_string_to_tuple(version1)
    v2_tuple = version_string_to_tuple(version2)
    
    if v1_tuple < v2_tuple:
        return -1
    elif v1_tuple > v2_tuple:
        return 1
    else:
        return 0


# Version compatibility information
SUPPORTED_PYTHON_VERSIONS = ["3.8", "3.9", "3.10", "3.11"]
MINIMUM_CDK_VERSION = "2.50.0"
MINIMUM_NODE_VERSION = "16.0.0"

# API version information
API_VERSION = "v1"
API_VERSION_INFO = (1, 0)


def get_api_version() -> str:
    """
    Get the current API version.
    
    Returns:
        API version string.
    """
    return API_VERSION


def get_api_version_info() -> tuple:
    """
    Get the API version as a tuple.
    
    Returns:
        Tuple of API version numbers.
    """
    return API_VERSION_INFO


# Feature flags based on version
FEATURES = {
    "multi_platform_support": True,
    "advanced_monitoring": True,
    "security_compliance": True,
    "automated_deployment": True,
    "api_v2": False,  # Will be enabled in v2.0.0
    "ml_processing": False,  # Will be enabled in v1.1.0
}


def is_feature_enabled(feature_name: str) -> bool:
    """
    Check if a feature is enabled in the current version.
    
    Args:
        feature_name: Name of the feature to check.
        
    Returns:
        True if the feature is enabled.
    """
    return FEATURES.get(feature_name, False)


def get_enabled_features() -> list:
    """
    Get list of enabled features.
    
    Returns:
        List of enabled feature names.
    """
    return [name for name, enabled in FEATURES.items() if enabled]


# Version compatibility checks
def is_python_compatible(python_version: str) -> bool:
    """
    Check if a Python version is compatible.
    
    Args:
        python_version: Python version string (e.g., "3.9.7").
        
    Returns:
        True if the Python version is supported.
    """
    major_minor = ".".join(python_version.split(".")[:2])
    return major_minor in SUPPORTED_PYTHON_VERSIONS


def is_cdk_compatible(cdk_version: str) -> bool:
    """
    Check if an AWS CDK version is compatible.
    
    Args:
        cdk_version: CDK version string.
        
    Returns:
        True if the CDK version is supported.
    """
    return compare_versions(cdk_version, MINIMUM_CDK_VERSION) >= 0


def is_node_compatible(node_version: str) -> bool:
    """
    Check if a Node.js version is compatible.
    
    Args:
        node_version: Node.js version string.
        
    Returns:
        True if the Node.js version is supported.
    """
    return compare_versions(node_version, MINIMUM_NODE_VERSION) >= 0


# Version upgrade information
def get_upgrade_path(current_version: str) -> list:
    """
    Get recommended upgrade path from current version.
    
    Args:
        current_version: Current version string.
        
    Returns:
        List of recommended version upgrades.
    """
    current_tuple = version_string_to_tuple(current_version)
    current_tuple = (current_tuple[0], current_tuple[1], current_tuple[2] + 1)
    
    return [
        version_tuple_to_string(current_tuple),  # Next patch
        version_tuple_to_string((current_tuple[0], current_tuple[1] + 1, 0)),  # Next minor
        version_tuple_to_string((current_tuple[0] + 1, 0, 0)),  # Next major
    ]


# Version validation
def validate_version(version_string: str) -> bool:
    """
    Validate if a version string follows semantic versioning.
    
    Args:
        version_string: Version string to validate.
        
    Returns:
        True if the version string is valid.
    """
    try:
        version_string_to_tuple(version_string)
        return True
    except ValueError:
        return False


# Version information for display
def get_version_banner() -> str:
    """
    Get a formatted version banner for display.
    
    Returns:
        Formatted version string with additional information.
    """
    banner = f"Video Stream Archiving System v{__version__}"
    
    if is_prerelease():
        banner += " (Pre-release)"
    
    if __git_commit:
        banner += f" - Commit: {__git_commit[:8]}"
    
    return banner


# Update version information during build
def update_build_info(git_commit: str = None, git_branch: str = None, build_date: str = None):
    """
    Update build information during the build process.
    
    Args:
        git_commit: Git commit hash.
        git_branch: Git branch name.
        build_date: Build date string.
    """
    global __git_commit, __git_branch, __build_date
    
    if git_commit:
        __git_commit = git_commit
    if git_branch:
        __git_branch = git_branch
    if build_date:
        __build_date = build_date


# Export main version information
__all__ = [
    "__version__",
    "__version_info__",
    "__release_date__",
    "__build_date__",
    "__git_commit__",
    "__git_branch__",
    "get_version",
    "get_version_info",
    "is_prerelease",
    "is_stable",
    "get_build_info",
    "version_tuple_to_string",
    "version_string_to_tuple",
    "compare_versions",
    "get_api_version",
    "get_api_version_info",
    "is_feature_enabled",
    "get_enabled_features",
    "is_python_compatible",
    "is_cdk_compatible",
    "is_node_compatible",
    "get_upgrade_path",
    "validate_version",
    "get_version_banner",
    "update_build_info",
]