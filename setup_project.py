"""
setup_project.py
================
Auto-generation script that bootstraps the entire project folder structure.

Run ONCE from any directory:
    python setup_project.py

What it does:
  1. Creates all required directories.
  2. Writes placeholder __init__.py into each package.
  3. Creates an empty data/index.json file.
  4. Prints a success summary.

After running this script, install dependencies and launch the app:
    pip install requests beautifulsoup4 lxml
    cd web_crawler_project
    python main.py
"""

import os
import json

# ---------------------------------------------------------------------------
# Project structure definition
# ---------------------------------------------------------------------------
BASE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_crawler_project")

DIRECTORIES = [
    "crawler",
    "parser",
    "models",
    "indexer",
    "search",
    "ui",
    "utils",
    "data",
]

# Packages that need an __init__.py
PACKAGES = ["crawler", "parser", "models", "indexer", "search", "ui", "utils"]


def create_directories() -> None:
    for directory in DIRECTORIES:
        path = os.path.join(BASE_DIR, directory)
        os.makedirs(path, exist_ok=True)
        print(f"  [DIR]  Created: {path}")


def create_init_files() -> None:
    for package in PACKAGES:
        init_path = os.path.join(BASE_DIR, package, "__init__.py")
        if not os.path.exists(init_path):
            with open(init_path, "w") as f:
                f.write(f'"""Package: {package}"""\n')
            print(f"  [NEW]  {init_path}")
        else:
            print(f"  [OK]   {init_path} already exists.")


def create_empty_index() -> None:
    index_path = os.path.join(BASE_DIR, "data", "index.json")
    if not os.path.exists(index_path):
        with open(index_path, "w") as f:
            json.dump({}, f)
        print(f"  [NEW]  {index_path}")
    else:
        print(f"  [OK]   {index_path} already exists.")


def print_tree() -> None:
    print("\nProject structure:")
    print(f"  {os.path.basename(BASE_DIR)}/")
    for item in sorted(os.listdir(BASE_DIR)):
        full = os.path.join(BASE_DIR, item)
        if os.path.isdir(full):
            print(f"  ├── {item}/")
            for sub in sorted(os.listdir(full)):
                print(f"  │   └── {sub}")
        else:
            print(f"  ├── {item}")


def main() -> None:
    print("=" * 60)
    print("  Web Crawler & Mini Search Engine — Project Setup")
    print("=" * 60)

    print("\n[1/3] Creating directories…")
    create_directories()

    print("\n[2/3] Creating __init__.py files…")
    create_init_files()

    print("\n[3/3] Creating empty index.json…")
    create_empty_index()

    print_tree()

    print("\n" + "=" * 60)
    print("  Setup complete! Next steps:")
    print("  1. pip install requests beautifulsoup4 lxml spacy scikit-learn textblob")
    print("  2. python -m spacy download en_core_web_sm")
    print(f"  3. cd {os.path.basename(BASE_DIR)}")
    print("  4. python main.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
