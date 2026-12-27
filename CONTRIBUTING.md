# Contributing to py-gdelt

Thank you for your interest in contributing to py-gdelt! This document provides guidelines and instructions for contributing to the project.

## Development Setup

1. **Fork and clone the repository:**
   ```bash
   git clone https://github.com/YOUR_USERNAME/py-gdelt.git
   cd py-gdelt
   ```

2. **Install dependencies:**
   Building the documentation requires Python 3.11.5 or later for the llms.txt plugin. The client supports Python 3.11 and later.

   ```bash
   uv sync --all-extras
   ```

3. **Install pre-commit hooks:**
   ```bash
   uv run pre-commit install --install-hooks
   ```

## Development Workflow

### Making Changes

1. Create a new branch from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```

2. Make your changes following the code standards below

3. Run all checks locally:
   ```bash
   make ci  # Runs lint, typecheck, and coverage tests
   make doc-coverage  # Runs docstring coverage checks
   ```

4. Commit your changes using conventional commits (see below)

5. Push and create a pull request

### Available Make Targets

Run `make help` to see all available targets:

- `make install` - Install dependencies
- `make lint` - Run linting checks
- `make fmt` - Format code
- `make typecheck` - Run type checking
- `make test` - Run tests
- `make coverage` - Run tests with coverage report
- `make doc-coverage` - Check documentation coverage
- `make commit` - Interactive conventional commit helper
- [Release process](#versioning) - Review the automated version bump and publish a release
- `make changelog` - Generate changelog from commits
- `make clean` - Clean generated files

## Commit Message Format

This project follows [Conventional Commits](https://www.conventionalcommits.org/) specification.

### Format

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

### Types

- **feat**: A new feature
- **fix**: A bug fix
- **docs**: Documentation only changes
- **style**: Changes that don't affect code meaning (white-space, formatting, etc.)
- **refactor**: Code change that neither fixes a bug nor adds a feature
- **perf**: A code change that improves performance
- **test**: Adding missing tests or correcting existing tests
- **build**: Changes that affect the build system or external dependencies
- **ci**: Changes to CI configuration files and scripts
- **chore**: Other changes that don't modify src or test files
- **revert**: Reverts a previous commit

### Examples

```bash
feat: add GDELT event parser for GKG records
fix: correct timezone handling in date parsing
docs: update API documentation for query builder
test: add integration tests for BigQuery connector
refactor: simplify error handling in HTTP client
perf: optimize database query performance
ci: add documentation coverage enforcement
```

### Interactive Commit Helper

Use the interactive commit helper to ensure proper formatting:

```bash
make commit
```

This will guide you through creating a properly formatted commit message.

### Commit Message Rules

- Use lowercase for type and description
- Keep the header (first line) under 100 characters
- Use present tense ("add feature" not "added feature")
- Use imperative mood ("move cursor to..." not "moves cursor to...")
- Don't end the subject line with a period
- Separate subject from body with a blank line
- Wrap the body at 72 characters
- Use the body to explain what and why vs. how

## Code Standards

### Type Hints

All public functions and methods must have complete type hints:

```python
def fetch_events(
    start_date: datetime, end_date: datetime, *, limit: int | None = None
) -> list[Event]:
    """Fetch GDELT events within date range."""
    ...
```

### Docstrings

Use Google-style docstrings for all public functions, classes, and modules:

```python
def parse_event(data: dict[str, Any]) -> Event:
    """Parse raw GDELT event data into Event model.

    Args:
        data: Raw event data dictionary from GDELT API.

    Returns:
        Parsed Event instance.

    Raises:
        ValidationError: If data doesn't match expected schema.
    """
    ...
```

### Code Quality

- **Line length**: Maximum 100 characters
- **Formatting**: Ruff (automatically enforced)
- **Linting**: Ruff with strict rules
- **Type checking**: MyPy in strict mode
- **Test coverage**: Minimum 80% overall coverage
- **Documentation coverage**: Minimum 90% docstring coverage

All these checks run automatically via pre-commit hooks and CI.

## Testing

### Running Tests

```bash
# Run all tests
make test

# Run with coverage
make coverage

# Run only unit tests (fast)
uv run pytest tests/unit

# Run only integration tests
uv run pytest tests/integration
```

### Writing Tests

- Place unit tests in `tests/unit/`
- Place integration tests in `tests/integration/`
- Mark integration tests with `@pytest.mark.integration`
- Aim for high test coverage
- Use descriptive test names
- Include docstrings explaining what the test validates

Example:

```python
import pytest
from py_gdelt import EventParser


def test_parse_event_with_valid_data():
    """Test that EventParser correctly parses valid event data."""
    data = {...}
    event = EventParser.parse(data)
    assert event.id == "12345"
    assert event.date == datetime(2024, 1, 1)


@pytest.mark.integration
def test_fetch_events_from_api():
    """Test fetching events from live GDELT API."""
    ...
```

## Pull Request Process

1. **Update documentation**: If adding features, update relevant documentation
2. **Add tests**: New features and bug fixes should include tests
3. **Update changelog**: Add entry to CHANGELOG.md if using manual tracking
4. **Ensure CI passes**: All checks must pass before merge
5. **Get review**: Wait for maintainer review and address feedback
6. **Squash commits**: PRs may be squashed on merge

### PR Title Format

PR titles must follow Conventional Commits format (automatically validated):

✅ Good:
- `feat: add support for GKG v2 format`
- `fix: handle timezone conversion errors`
- `docs: improve API reference examples`

❌ Bad:
- `Feature: Add GKG support` (capitalized type)
- `Added new feature` (not following format)
- `WIP: working on it` (not descriptive)

## Versioning

This project uses [Semantic Versioning](https://semver.org/):

- **MAJOR**: Incompatible API changes
- **MINOR**: Backward-compatible new features
- **PATCH**: Backward-compatible bug fixes

Release Please prepares the release PR on pushes to `main`. Before 1.0, our
configuration maps fixes and features to a patch bump and breaking changes to
a minor bump. Leave version bumps, changelog updates and tags to Release Please.
Avoid running `make bump-version` for a release.

Review the version in `pyproject.toml`, the root entry in `uv.lock`, and
`.release-please-manifest.json` together. The release-please TOML selector uses
`name.value` because its parser wraps scalar values with source positions.
The installed distribution supplies `py_gdelt.__version__`. Run `uv sync` after
changing versions or before importing from a source checkout.

The [release workflow](.github/workflows/publish.yml) calls Release Please
directly. A release created with the [GitHub token](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)
doesn't start a second release-event workflow. When a release is created, the
same run checks its tag and commit, builds the sdist and wheel, verifies a clean
installation, and saves the distributions. **No push publishes to either index.**

### Configure trusted publishing after a repository transfer

1. In GitHub, allow Actions to open release PRs. Under **Settings → Environments**,
   verify that `test-pypi` and `pypi` allow the `main` branch. The workflow
   runs from `main` and checks out the release commit during the build.
   For additional protection, restrict both environments to `main` only,
   removing other branch and tag patterns such as `v*` and `[0-9]*`. Where
   another maintainer can approve deployments, consider requiring a
   production reviewer and preventing self-review.
2. As a project owner, open **Publishing** separately on
   [TestPyPI](https://test.pypi.org/manage/project/gdelt-py/settings/publishing/)
   and [PyPI](https://pypi.org/manage/project/gdelt-py/settings/publishing/).
   Configure a [GitHub trusted publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
   for each existing `gdelt-py` project using these exact values.

   | Index | Owner | Repository | Workflow filename | Environment |
   | --- | --- | --- | --- | --- |
   | TestPyPI | `rbw-apps` | `py-gdelt` | `publish.yml` | `test-pypi` |
   | PyPI | `rbw-apps` | `py-gdelt` | `publish.yml` | `pypi` |

3. Remove obsolete `RBozydar` publishers and any entries trusting an
   unrestricted environment or the old `testpypi` environment. Repository
   redirects do not transfer trust. Only the upload job requests an OIDC token.
   No API token is needed.

### Publish or recover a release

1. For the missed 0.1.14 publication, keep `gdelt-py-v0.1.14` intact. Its
   runtime and lock report 0.1.13. Merge the fix and review the **next**
   release PR (expected 0.1.15). Check the CI results for its exact commit.
   Review and approve any bot workflow awaiting approval. If the bot PR has
   no CI run, run **CI** on the release PR branch before merging.
2. After merging that release PR, check the **Release and publish** build
   summary and the published GitHub release. The stable `gdelt-py-vX.Y.Z`
   tag must resolve to the release's recorded commit on `main`.
3. Under **Actions → Release and publish → Run workflow**, select branch
   `main`, enter the exact tag (for example `gdelt-py-v0.1.15`), and choose
   `testpypi`. Verify both files and their SHA-256 hashes on TestPyPI. Smoke
   test the wheel in a clean environment with dependencies from PyPI.
4. Run the same workflow from `main` with the same tag and choose `pypi`.
   Approve the deployment if prompted. Both rebuilt files must match the
   non-yanked TestPyPI files by name and SHA-256. Verify both files on PyPI.

If trust fails, check the owner, repository, workflow filename and environment
on the affected index. Retry that dispatch only if the version is unused there.
After a successful TestPyPI run, retry production directly. A partial upload,
hash mismatch or bad release needs investigation and a fresh patch release
if the files must change. Never move a tag or overwrite a published version.

## Maintaining Lookup Data

### Regenerating Country Codes

The `countries.json` file contains FIPS-to-ISO country code mappings used by GDELT. This data is generated from the `geonamescache` package (a dev dependency).

**When to regenerate:** The FIPS 10-4 standard was withdrawn by NIST in 2008, so the data is essentially frozen. Regeneration should only be needed if `geonamescache` fixes errors or adds new territories.

**To regenerate `countries.json`:**

```bash
uv run python scripts/regenerate_countries.py
```

After regeneration, run `make ci` to verify the changes don't break any tests.

## Questions?

Feel free to open an issue for:
- Bug reports
- Feature requests
- Questions about development
- Suggestions for improvements

## License

By contributing, you agree that your contributions will be licensed under the same license as the project (MIT License).
