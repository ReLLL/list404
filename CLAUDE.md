- Python CLI application
- Update the README.md file with usage instructions whenever new parameters or command-line functionality



## Development Guidelines

### Testing Requirements
- **Write tests for all new features** unless explicitly told not to
- **Run tests before committing** to ensure code quality and functionality
- Use `pytest` to verify all tests pass before making commits (`pytest`)
- Tests should cover both happy path and edge cases for new functionality

### Commit Checklist
Before committing any changes, ensure
1. All tests pass (`pytest`)
2. Code passes type checking (`mypy .`)
3. Code passes linting (`flake8 .`)
4. New features have corresponding tests written

### Code Quality
Always use descriptive variable names