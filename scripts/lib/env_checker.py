"""
Environment Checker Module.

Validates required environment variables and provides interactive setup wizard
for onboarding new developers or deployments.
"""

import os
from pathlib import Path
from typing import List, Optional

import questionary
from rich.console import Console

console = Console()

# Required environment variables
REQUIRED_ENV_VARS = [
    "GITLAB_TOKEN",
    "QDRANT_URL",
]

# Optional with defaults
OPTIONAL_ENV_VARS = {
    "COLLECTION_NAME": "team_brain",
    "CHUNK_SIZE": "500",
    "CHUNK_OVERLAP": "50",
    "RETRIEVAL_TOP_K": "5",
}


def check_env_file() -> bool:
    """
    Check if .env file exists.
    
    Returns:
        True if .env exists, False otherwise.
    """
    return Path(".env").exists()


def validate_required_vars() -> List[str]:
    """
    Check which required variables are missing from environment.
    
    Returns:
        List of missing required variable names.
    """
    missing = []
    for var_name in REQUIRED_ENV_VARS:
        if not os.getenv(var_name):
            missing.append(var_name)
    return missing


async def interactive_setup() -> bool:
    """
    Interactive onboarding wizard for environment setup.
    
    Creates .env file from .env.example and prompts for required values.
    
    Returns:
        True if setup completed successfully, False if cancelled.
    """
    console.print("\n[yellow]⚠️  No .env file found![/yellow]")
    console.print("[dim]This is required for Team Brain to function.[/dim]\n")
    
    # Confirm setup
    should_setup = await questionary.confirm(
        "Create .env file now?",
        default=True,
    ).ask_async()
    
    if not should_setup:
        console.print("[red]Setup cancelled. Exiting.[/red]")
        return False
    
    # Copy from .env.example
    env_example = Path(".env.example")
    if not env_example.exists():
        console.print("[red]Error: .env.example not found![/red]")
        console.print("[dim]Expected location: .env.example[/dim]")
        return False
    
    console.print("\n[cyan]Creating .env from .env.example...[/cyan]")
    
    # Read template
    with open(env_example, "r", encoding="utf-8") as f:
        env_content = f.read()
    
    # Interactive prompts for required vars
    console.print("\n[bold]Please provide the following required values:[/bold]\n")
    
    # GitLab Token
    gitlab_token = await questionary.password(
        "GitLab Personal Access Token (glpat-...):",
        validate=lambda x: x.startswith("glpat-") or "Token must start with 'glpat-'",
    ).ask_async()
    
    if not gitlab_token:
        console.print("[red]GitLab token is required. Setup cancelled.[/red]")
        return False
    
    # Qdrant URL
    qdrant_url = await questionary.text(
        "Qdrant URL:",
        default="http://localhost:6333",
    ).ask_async()
    
    if not qdrant_url:
        qdrant_url = "http://localhost:6333"
    
    # Replace placeholders in template
    env_content = env_content.replace(
        "GITLAB_TOKEN=glpat-YOUR_GITLAB_TOKEN_HERE",
        f"GITLAB_TOKEN={gitlab_token}",
    )
    env_content = env_content.replace(
        "QDRANT_URL=http://localhost:6333",
        f"QDRANT_URL={qdrant_url}",
    )
    
    # Write .env file
    with open(".env", "w", encoding="utf-8") as f:
        f.write(env_content)
    
    console.print("\n[green]✓ Created .env file successfully![/green]")
    console.print("[dim]File location: .env[/dim]\n")
    
    console.print("[yellow]Please restart Team Brain Dashboard for changes to take effect.[/yellow]\n")
    
    return True


def load_env() -> bool:
    """
    Load environment variables from .env file.
    
    Returns:
        True if loaded successfully, False otherwise.
    """
    from dotenv import load_dotenv
    
    if not check_env_file():
        return False
    
    load_dotenv()
    return True
