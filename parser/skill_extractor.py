"""
skill_extractor.py
------------------
Extracts technology skills from raw job description text using a curated
taxonomy with multi-word pattern matching. Inherits from BaseParser so it
plugs cleanly into the existing parsing pipeline.

Usage:
    extractor = SkillExtractor()
    skills = extractor.parse("We need someone with React, Node.js, and PostgreSQL experience")
    # → ['React', 'Node.js', 'PostgreSQL']
"""

import re
from parser.base_parser import BaseParser


# ──────────────────────────────────────────────
# SKILL TAXONOMY  (add more skills here freely)
# ──────────────────────────────────────────────
SKILL_TAXONOMY = {
    "languages": [
        "python", "java", "javascript", "typescript", "go", "golang", "rust",
        "c++", "c#", "ruby", "php", "swift", "kotlin", "scala", "r", "matlab",
        "perl", "bash", "shell", "powershell", "dart", "elixir", "haskell",
        "lua", "groovy", "objective-c"
    ],
    "frontend": [
        "react", "react.js", "reactjs", "angular", "angularjs", "vue", "vue.js",
        "vuejs", "next.js", "nextjs", "nuxt.js", "nuxtjs", "svelte", "sveltekit",
        "html", "css", "sass", "scss", "tailwind", "tailwindcss", "bootstrap",
        "jquery", "webpack", "vite", "redux", "zustand", "mobx",
        "storybook", "figma", "framer"
    ],
    "backend": [
        "django", "flask", "fastapi", "spring", "spring boot", "node.js",
        "nodejs", "express", "express.js", "rails", "ruby on rails", "laravel",
        "asp.net", ".net", "hibernate", "microservices", "rest api", "restful",
        "graphql", "grpc", "websocket", "celery", "rabbitmq", "kafka",
        "socket.io", "nestjs", "nest.js"
    ],
    "data_ml": [
        "machine learning", "deep learning", "neural networks", "nlp",
        "natural language processing", "computer vision", "tensorflow",
        "pytorch", "keras", "scikit-learn", "sklearn", "pandas", "numpy",
        "matplotlib", "seaborn", "plotly", "opencv", "hugging face",
        "huggingface", "transformers", "llm", "large language models",
        "generative ai", "gen ai", "data science", "data analysis",
        "statistics", "regression", "classification", "clustering",
        "reinforcement learning", "feature engineering", "xgboost",
        "lightgbm", "catboost", "mlflow", "wandb", "langchain"
    ],
    "devops_cloud": [
        "docker", "kubernetes", "k8s", "aws", "amazon web services",
        "azure", "gcp", "google cloud", "ci/cd", "jenkins", "github actions",
        "gitlab ci", "terraform", "ansible", "puppet", "chef",
        "linux", "unix", "nginx", "apache", "devops", "cloud computing",
        "serverless", "lambda", "ec2", "s3", "cloudformation", "helm",
        "prometheus", "grafana", "datadog", "elk stack", "argocd"
    ],
    "databases": [
        "mysql", "postgresql", "postgres", "mongodb", "redis", "sqlite",
        "oracle", "sql server", "mssql", "cassandra", "elasticsearch",
        "dynamodb", "firebase", "supabase", "sql", "nosql", "neo4j",
        "influxdb", "clickhouse", "couchdb", "hbase"
    ],
    "data_engineering": [
        "apache spark", "spark", "hadoop", "apache kafka", "airflow",
        "apache airflow", "dbt", "snowflake", "databricks", "etl",
        "data pipeline", "bigquery", "hive", "flink", "nifi",
        "data warehouse", "data lake", "delta lake", "dask"
    ],
    "mobile": [
        "android", "ios", "react native", "flutter", "xamarin",
        "swift", "kotlin", "objective-c", "ionic", "capacitor", "expo"
    ],
    "tools_practices": [
        "git", "github", "gitlab", "bitbucket", "jira", "confluence",
        "postman", "insomnia", "agile", "scrum", "kanban", "tdd",
        "unit testing", "pytest", "jest", "selenium", "cypress",
        "load testing", "api testing", "microservices", "system design",
        "design patterns", "solid principles", "object oriented",
        "functional programming"
    ],
    "security": [
        "cybersecurity", "penetration testing", "oauth", "jwt",
        "ssl", "tls", "encryption", "owasp", "sso", "iam"
    ]
}

# ──────────────────────────────────────────────
# ALIAS MAP: raw match → canonical display name
# ──────────────────────────────────────────────
_ALIASES = {
    "react.js": "React", "reactjs": "React", "react": "React",
    "node.js": "Node.js", "nodejs": "Node.js",
    "vue.js": "Vue.js", "vuejs": "Vue.js", "vue": "Vue.js",
    "next.js": "Next.js", "nextjs": "Next.js",
    "nuxt.js": "Nuxt.js", "nuxtjs": "Nuxt.js",
    "nest.js": "NestJS", "nestjs": "NestJS",
    "express.js": "Express.js",
    "golang": "Go",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL",
    "sklearn": "Scikit-learn", "scikit-learn": "Scikit-learn",
    "k8s": "Kubernetes",
    "spring boot": "Spring Boot",
    "machine learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "natural language processing": "NLP",
    "computer vision": "Computer Vision",
    "large language models": "LLM",
    "rest api": "REST API", "restful": "REST API",
    "ci/cd": "CI/CD",
    "google cloud": "GCP",
    "amazon web services": "AWS",
    "generative ai": "Generative AI", "gen ai": "Generative AI",
    "data science": "Data Science",
    "data analysis": "Data Analysis",
    "github actions": "GitHub Actions",
    "ruby on rails": "Ruby on Rails",
    "apache spark": "Apache Spark",
    "apache kafka": "Apache Kafka",
    "apache airflow": "Apache Airflow",
    "data pipeline": "Data Pipelines",
    "data warehouse": "Data Warehouse",
    "hugging face": "HuggingFace", "huggingface": "HuggingFace",
    "tailwindcss": "Tailwind CSS", "tailwind": "Tailwind CSS",
    "react native": "React Native",
    "unit testing": "Unit Testing",
    "design patterns": "Design Patterns",
    "object oriented": "OOP",
    "functional programming": "Functional Programming",
    "solid principles": "SOLID Principles",
    "system design": "System Design",
    "sql server": "SQL Server", "mssql": "SQL Server",
    "elk stack": "ELK Stack",
    "reinforcement learning": "Reinforcement Learning",
    "feature engineering": "Feature Engineering",
    "penetration testing": "Penetration Testing",
}


def _canonical(raw: str) -> str:
    """Return the canonical display name for a matched skill."""
    low = raw.lower()
    if low in _ALIASES:
        return _ALIASES[low]
    return raw.title()


class SkillExtractor(BaseParser):
    """
    Extracts canonical skill names from free-form job description text.

    Inherits BaseParser and implements parse() so it fits the existing
    parsing pipeline without any architectural changes.
    """

    def __init__(self):
        # Flatten taxonomy into a sorted list (longest first to avoid
        # partial matches — "machine learning" before "machine")
        all_skills = {
            skill
            for skills in SKILL_TAXONOMY.values()
            for skill in skills
        }
        sorted_skills = sorted(all_skills, key=len, reverse=True)

        # Pre-compile regex patterns for performance
        self._patterns: list[tuple[re.Pattern, str]] = []
        for skill in sorted_skills:
            pattern = re.compile(r'\b' + re.escape(skill) + r'\b', re.IGNORECASE)
            self._patterns.append((pattern, _canonical(skill)))

    # ─── BaseParser interface ──────────────────────────────────────

    def parse(self, text: str) -> list[str]:
        """
        Extract and return a deduplicated list of canonical skill names
        found in the given text.

        :param text: Raw job description / page text.
        :return:     List of canonical skill names (e.g. ['Python', 'React']).
        """
        found: set[str] = set()
        for pattern, canonical in self._patterns:
            if pattern.search(text):
                found.add(canonical)
        return list(found)

    # ─── Role normalization ────────────────────────────────────────

    def extract_role(self, title: str) -> str:
        """
        Normalize a raw job title into a broad canonical role category.
        """
        t = title.lower()

        role_map = [
            (["frontend", "front-end", "front end", "ui developer",
              "react developer", "angular developer", "vue developer"],   "Frontend Developer"),
            (["backend", "back-end", "back end", "server-side",
              "api developer", "api engineer"],                            "Backend Developer"),
            (["full stack", "fullstack", "full-stack", "mern", "mean"],   "Full Stack Developer"),
            (["data scientist", "data science"],                           "Data Scientist"),
            (["data analyst", "business analyst", "bi analyst",
              "analytics engineer"],                                       "Data Analyst"),
            (["machine learning", "ml engineer", "ai engineer",
              "deep learning", "nlp engineer", "computer vision"],         "ML/AI Engineer"),
            (["data engineer", "etl developer", "pipeline engineer",
              "analytics engineer"],                                       "Data Engineer"),
            (["devops", "site reliability", "sre", "platform engineer",
              "cloud engineer", "infrastructure"],                         "DevOps Engineer"),
            (["android developer", "ios developer", "mobile developer",
              "flutter developer", "react native"],                        "Mobile Developer"),
            (["python developer", "python engineer"],                      "Python Developer"),
            (["java developer", "java engineer"],                          "Java Developer"),
            (["software engineer", "software developer", "sde", "swe",
              "software development"],                                     "Software Engineer"),
        ]

        for keywords, role in role_map:
            if any(kw in t for kw in keywords):
                return role

        return "Software Engineer"
