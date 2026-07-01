"""
GitHub Profile Parser — Unstructured Source
Uses GitHub's public REST API to extract:
  - Name, bio, location, email
  - Public repositories with languages, stars, forks
  - Per-repo complexity scoring (heuristic + optional LLM)
  - Aggregated skill extraction from repository languages

Rate Limit Note: Unauthenticated requests are limited to 60/hour.
Set GITHUB_TOKEN env var for 5,000 req/hr authenticated access.
"""

import os
import re
import math
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urlparse

from candidate_transformer.parsers.base import BaseParser
from candidate_transformer.utils import canonicalize_skill, normalize_country

logger = logging.getLogger(__name__)

# GitHub language → canonical skill mapping (extends the global one)
GITHUB_LANG_SKILL_MAP = {
    "python": "Python",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "java": "Java",
    "c++": "C++",
    "c": "C",
    "c#": "C#",
    "go": "Go",
    "rust": "Rust",
    "ruby": "Ruby",
    "php": "PHP",
    "swift": "Swift",
    "kotlin": "Kotlin",
    "scala": "Scala",
    "r": "R",
    "matlab": "MATLAB",
    "shell": "Shell Scripting",
    "bash": "Shell Scripting",
    "powershell": "PowerShell",
    "html": "HTML",
    "css": "CSS",
    "scss": "CSS",
    "sass": "CSS",
    "vue": "Vue.js",
    "dart": "Dart",
    "elixir": "Elixir",
    "haskell": "Haskell",
    "lua": "Lua",
    "perl": "Perl",
    "objective-c": "Objective-C",
    "fortran": "Fortran",
    "jupyter notebook": "Python",
    "dockerfile": "Docker",
    "hcl": "Terraform",
    "makefile": "Build Systems",
    "cmake": "Build Systems",
}

# Framework/tool detection from repo topics and descriptions
FRAMEWORK_KEYWORDS = {
    "react": "React",
    "angular": "Angular",
    "vue": "Vue.js",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "spring": "Spring",
    "express": "Express.js",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "keras": "Keras",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "aws": "AWS",
    "gcp": "GCP",
    "azure": "Azure",
    "graphql": "GraphQL",
    "redis": "Redis",
    "postgresql": "PostgreSQL",
    "mongodb": "MongoDB",
    "mysql": "MySQL",
    "machine-learning": "Machine Learning",
    "deep-learning": "Deep Learning",
    "nlp": "Natural Language Processing",
    "computer-vision": "Computer Vision",
    "data-science": "Data Science",
    "devops": "DevOps",
    "ci-cd": "CI/CD",
}


def _make_github_request(url: str, token: Optional[str] = None) -> Optional[Dict]:
    """Make a GET request to the GitHub API with proper headers and rate-limit handling."""
    import urllib.request
    import json as _json

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "CandidateTransformer/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            # Check rate limit headers
            remaining = resp.headers.get("X-RateLimit-Remaining")
            if remaining and int(remaining) < 5:
                reset_ts = int(resp.headers.get("X-RateLimit-Reset", 0))
                wait = max(0, reset_ts - int(time.time())) + 1
                logger.warning(f"GitHub rate limit nearly exhausted. Waiting {wait}s...")
                time.sleep(min(wait, 60))  # Cap wait at 60s

            return _json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        logger.error(f"GitHub API request failed for {url}: {e}")
        return None


def _extract_username_from_url(url_or_username: str) -> Optional[str]:
    """
    Extract a GitHub username from a URL or raw username string.
    Supports:
      - https://github.com/username
      - https://github.com/username/
      - github.com/username
      - @username
      - username
    """
    cleaned = url_or_username.strip().rstrip("/")

    # Full URL
    if "github.com" in cleaned:
        parsed = urlparse(cleaned if "://" in cleaned else f"https://{cleaned}")
        parts = [p for p in parsed.path.split("/") if p]
        if parts:
            return parts[0]
        return None

    # @username
    if cleaned.startswith("@"):
        return cleaned[1:]

    # Raw username (alphanumeric + hyphens)
    if re.match(r'^[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?$', cleaned):
        return cleaned

    return None


class ComplexityScorer:
    """
    Multi-factor heuristic to score the complexity of a GitHub repository.
    
    Factors (each normalized to 0.0 – 1.0):
      1. Size Score       — repo size in KB (logarithmic scale)
      2. Stars Score      — stargazers count (logarithmic)  
      3. Forks Score      — forks count (logarithmic)
      4. Language Count   — number of distinct languages
      5. File Proxy       — uses repo size as a proxy (size / avg_file_size)
      6. Has CI/CD        — bonus for having workflows / CI config
      7. Description Len  — longer descriptions suggest more mature projects
      8. Topics Count     — number of topics/tags

    Final score = weighted average, mapped to labels:
      0.0 – 0.3  → "trivial"
      0.3 – 0.5  → "simple"
      0.5 – 0.7  → "moderate"
      0.7 – 0.85 → "complex"
      0.85 – 1.0 → "highly_complex"
    """

    COMPLEXITY_LABELS = {
        (0.0, 0.3): "trivial",
        (0.3, 0.5): "simple",
        (0.5, 0.7): "moderate",
        (0.7, 0.85): "complex",
        (0.85, 1.01): "highly_complex",
    }

    @staticmethod
    def _log_normalize(value: float, midpoint: float) -> float:
        """Logarithmic normalization: maps value to [0, 1] with midpoint at 0.5."""
        if value <= 0:
            return 0.0
        return min(1.0, math.log1p(value) / math.log1p(midpoint * 10))

    def score_repo(
        self,
        repo_data: Dict[str, Any],
        languages: Dict[str, int],
    ) -> Dict[str, Any]:
        """
        Score a single repository's complexity.
        Returns dict with numeric score, label, and factor breakdown.
        """
        size_kb = repo_data.get("size", 0)
        stars = repo_data.get("stargazers_count", 0)
        forks = repo_data.get("forks_count", 0)
        desc = repo_data.get("description") or ""
        topics = repo_data.get("topics", [])
        has_wiki = repo_data.get("has_wiki", False)
        has_pages = repo_data.get("has_pages", False)
        open_issues = repo_data.get("open_issues_count", 0)

        # Factor 1: Size (log scale, midpoint = 1000 KB)
        size_score = self._log_normalize(size_kb, 1000)

        # Factor 2: Stars
        stars_score = self._log_normalize(stars, 100)

        # Factor 3: Forks
        forks_score = self._log_normalize(forks, 50)

        # Factor 4: Language diversity
        lang_count = len(languages) if languages else 0
        lang_score = min(1.0, lang_count / 8.0)

        # Factor 5: Estimated file count (size_kb / 5 as avg file = 5KB)
        est_files = max(1, size_kb / 5)
        files_score = self._log_normalize(est_files, 200)

        # Factor 6: Description quality
        desc_score = min(1.0, len(desc) / 200.0) if desc else 0.0

        # Factor 7: Topics / tags
        topics_score = min(1.0, len(topics) / 5.0)

        # Factor 8: Community signals (issues, wiki, pages)
        community_score = 0.0
        if has_wiki:
            community_score += 0.2
        if has_pages:
            community_score += 0.2
        community_score += self._log_normalize(open_issues, 20) * 0.6

        # Weighted combination
        weights = {
            "size": 0.20,
            "stars": 0.10,
            "forks": 0.10,
            "languages": 0.15,
            "files": 0.20,
            "description": 0.05,
            "topics": 0.10,
            "community": 0.10,
        }

        raw_score = (
            weights["size"] * size_score
            + weights["stars"] * stars_score
            + weights["forks"] * forks_score
            + weights["languages"] * lang_score
            + weights["files"] * files_score
            + weights["description"] * desc_score
            + weights["topics"] * topics_score
            + weights["community"] * community_score
        )
        raw_score = round(min(1.0, max(0.0, raw_score)), 3)

        # Map to label
        label = "trivial"
        for (lo, hi), lbl in self.COMPLEXITY_LABELS.items():
            if lo <= raw_score < hi:
                label = lbl
                break

        return {
            "score": raw_score,
            "label": label,
            "factors": {
                "size_kb": size_kb,
                "estimated_files": round(est_files),
                "stars": stars,
                "forks": forks,
                "language_count": lang_count,
                "topics_count": len(topics),
                "has_wiki": has_wiki,
                "has_pages": has_pages,
                "open_issues": open_issues,
            },
        }


class LLMComplexityEnhancer:
    """
    Optional LLM-based complexity assessment.
    Uses OpenAI's API (if OPENAI_API_KEY is set) to generate a brief
    qualitative assessment of project complexity from repo metadata.
    Falls back gracefully if unavailable.
    """

    @staticmethod
    def is_available() -> bool:
        return bool(os.environ.get("OPENAI_API_KEY"))

    @staticmethod
    def assess(repo_name: str, description: str, languages: List[str],
               heuristic_score: float, topics: List[str]) -> Optional[str]:
        """
        Ask the LLM for a one-sentence complexity assessment.
        Returns the assessment string or None if unavailable.
        """
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return None

        try:
            import urllib.request
            import json as _json

            prompt = (
                f"You are evaluating the complexity of a GitHub project.\n"
                f"Repository: {repo_name}\n"
                f"Description: {description or 'No description'}\n"
                f"Languages: {', '.join(languages) if languages else 'None detected'}\n"
                f"Topics: {', '.join(topics) if topics else 'None'}\n"
                f"Heuristic complexity score: {heuristic_score}/1.0\n\n"
                f"Provide a ONE sentence assessment of this project's technical complexity "
                f"and sophistication. Be specific about what makes it complex or simple."
            )

            payload = _json.dumps({
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 100,
                "temperature": 0.3,
            }).encode("utf-8")

            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            logger.warning(f"LLM complexity assessment failed for {repo_name}: {e}")
            return None


class GitHubParser(BaseParser):
    """
    Parser for GitHub profile URLs.
    
    Extracts:
      - Profile info (name, bio, email, location, blog/portfolio)
      - Public repositories with per-repo language breakdown
      - Per-repo complexity score (heuristic + optional LLM)
      - Aggregated skills from repository languages and topics
      - GitHub-specific analysis (top repos, primary languages, contribution stats)
    """

    def __init__(self, source_name: str = "github", max_repos: int = 30):
        super().__init__(source_name)
        self.token = os.environ.get("GITHUB_TOKEN")
        self.max_repos = max_repos
        self.scorer = ComplexityScorer()
        self.llm = LLMComplexityEnhancer()

    def parse(self, github_url_or_username: str) -> List[Dict[str, Any]]:
        """
        Parse a GitHub profile URL (or username) and return candidate records.
        
        Unlike file-based parsers, this takes a URL/username string rather than
        a file path. The CLI passes the GitHub URL directly.
        """
        username = _extract_username_from_url(github_url_or_username)
        if not username:
            logger.error(f"Could not extract GitHub username from: {github_url_or_username}")
            return []

        # 1. Fetch user profile
        profile = _make_github_request(
            f"https://api.github.com/users/{username}",
            self.token,
        )
        if not profile:
            logger.error(f"Failed to fetch GitHub profile for: {username}")
            return []

        # 2. Fetch repositories (paginated, up to max_repos)
        repos = self._fetch_repos(username)

        # 3. Fetch languages for each repo & score complexity
        repo_analyses = []
        aggregated_languages = {}  # language -> total bytes across all repos

        for repo in repos:
            repo_name = repo.get("name", "")
            
            # Skip forks by default (they don't represent original work)
            if repo.get("fork", False):
                continue

            # Fetch language breakdown for this repo
            languages = _make_github_request(
                f"https://api.github.com/repos/{username}/{repo_name}/languages",
                self.token,
            ) or {}

            # Aggregate languages
            for lang, bytes_count in languages.items():
                aggregated_languages[lang] = aggregated_languages.get(lang, 0) + bytes_count

            # Score complexity
            complexity = self.scorer.score_repo(repo, languages)

            # Optional LLM enhancement
            llm_assessment = None
            if self.llm.is_available() and complexity["score"] >= 0.4:
                # Only use LLM for non-trivial repos to save API calls
                llm_assessment = self.llm.assess(
                    repo_name=repo_name,
                    description=repo.get("description", ""),
                    languages=list(languages.keys()),
                    heuristic_score=complexity["score"],
                    topics=repo.get("topics", []),
                )

            repo_analyses.append({
                "name": repo_name,
                "full_name": repo.get("full_name", ""),
                "url": repo.get("html_url", ""),
                "description": repo.get("description"),
                "primary_language": repo.get("language"),
                "languages": languages,
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "topics": repo.get("topics", []),
                "created_at": repo.get("created_at"),
                "updated_at": repo.get("updated_at"),
                "complexity": complexity,
                "llm_assessment": llm_assessment,
            })

        # Sort repos by complexity score descending
        repo_analyses.sort(key=lambda r: r["complexity"]["score"], reverse=True)

        # 4. Build candidate record
        candidate = self._build_candidate_record(profile, repo_analyses, aggregated_languages)
        return [candidate] if candidate else []

    def _fetch_repos(self, username: str) -> List[Dict]:
        """Fetch public repos with pagination."""
        all_repos = []
        page = 1
        per_page = min(self.max_repos, 100)

        while len(all_repos) < self.max_repos:
            url = (
                f"https://api.github.com/users/{username}/repos"
                f"?type=owner&sort=updated&direction=desc"
                f"&per_page={per_page}&page={page}"
            )
            batch = _make_github_request(url, self.token)
            if not batch:
                break
            all_repos.extend(batch)
            if len(batch) < per_page:
                break  # No more pages
            page += 1

        return all_repos[: self.max_repos]

    def _build_candidate_record(
        self,
        profile: Dict[str, Any],
        repo_analyses: List[Dict[str, Any]],
        aggregated_languages: Dict[str, int],
    ) -> Optional[Dict[str, Any]]:
        """Build a raw candidate record from GitHub API data."""
        source_file = f"github:{profile.get('login', 'unknown')}"

        # --- Profile Fields ---
        full_name = profile.get("name") or profile.get("login", "Unknown Candidate")
        bio = profile.get("bio") or ""
        email = profile.get("email")  # May be null if not public
        location_str = profile.get("location") or ""
        blog = profile.get("blog") or ""
        company = profile.get("company") or ""
        twitter = profile.get("twitter_username")
        public_repos_count = profile.get("public_repos", 0)
        followers = profile.get("followers", 0)

        # --- Emails ---
        emails = []
        if email:
            emails.append(email.lower().strip())

        # --- Location Parsing ---
        location = {"city": None, "region": None, "country": None}
        if location_str:
            parts = [p.strip() for p in location_str.split(",")]
            if len(parts) == 1:
                # Could be city or country
                country = normalize_country(parts[0])
                if country and len(country) == 2:
                    location["country"] = country
                else:
                    location["city"] = parts[0]
            elif len(parts) == 2:
                location["city"] = parts[0]
                country = normalize_country(parts[1])
                if country:
                    location["country"] = country
                else:
                    location["region"] = parts[1]
            elif len(parts) >= 3:
                location["city"] = parts[0]
                location["region"] = parts[1]
                location["country"] = normalize_country(parts[-1])

        # --- Links ---
        github_url = profile.get("html_url", f"https://github.com/{profile.get('login', '')}")
        links = {
            "linkedin": None,
            "github": github_url,
            "portfolio": blog if blog and "linkedin.com" not in blog else None,
            "other": [],
        }
        if blog and "linkedin.com" in blog:
            links["linkedin"] = blog
        if twitter:
            links["other"].append(f"https://twitter.com/{twitter}")

        # --- Headline ---
        headline = None
        if bio:
            # Use bio as headline if it's short enough
            headline = bio if len(bio) <= 200 else bio[:197] + "..."
        elif company:
            headline = f"Developer at {company.lstrip('@')}"

        # --- Skills from Languages ---
        skills = []
        seen_skills = set()
        total_bytes = sum(aggregated_languages.values()) if aggregated_languages else 1

        for lang, byte_count in sorted(aggregated_languages.items(), key=lambda x: -x[1]):
            canonical = GITHUB_LANG_SKILL_MAP.get(lang.lower(), canonicalize_skill(lang))
            if canonical in seen_skills:
                continue
            seen_skills.add(canonical)

            # Confidence based on proportion of total code
            proportion = byte_count / total_bytes if total_bytes > 0 else 0
            # Higher proportion = higher confidence (min 0.5, max 0.95)
            confidence = round(min(0.95, max(0.50, 0.50 + proportion * 0.9)), 2)

            skills.append({
                "name": canonical,
                "confidence": confidence,
                "sources": [source_file],
            })

        # --- Skills from Repo Topics ---
        all_topics = set()
        for repo in repo_analyses:
            all_topics.update(repo.get("topics", []))

        for topic in all_topics:
            topic_lower = topic.lower().replace(" ", "-")
            if topic_lower in FRAMEWORK_KEYWORDS:
                canonical = FRAMEWORK_KEYWORDS[topic_lower]
                if canonical not in seen_skills:
                    seen_skills.add(canonical)
                    skills.append({
                        "name": canonical,
                        "confidence": 0.70,  # Topics are intentionally set
                        "sources": [source_file],
                    })

        # --- Experience (infer from company if available) ---
        experience = []
        if company:
            clean_company = company.lstrip("@").strip()
            experience.append({
                "company": clean_company,
                "title": "Software Developer",  # Generic inference
                "start": None,
                "end": None,
                "summary": f"Listed as current company on GitHub profile",
            })

        # --- GitHub Analysis (enrichment data) ---
        # Compute aggregate complexity
        if repo_analyses:
            avg_complexity = round(
                sum(r["complexity"]["score"] for r in repo_analyses) / len(repo_analyses), 3
            )
            max_complexity = max(r["complexity"]["score"] for r in repo_analyses)
        else:
            avg_complexity = 0.0
            max_complexity = 0.0

        # Primary languages (top 5 by bytes)
        primary_languages = [
            {"language": lang, "bytes": bytes_count, "percentage": round(bytes_count / total_bytes * 100, 1)}
            for lang, bytes_count in sorted(aggregated_languages.items(), key=lambda x: -x[1])[:5]
        ] if aggregated_languages else []

        github_analysis = {
            "username": profile.get("login"),
            "profile_url": github_url,
            "public_repos_count": public_repos_count,
            "followers": followers,
            "following": profile.get("following", 0),
            "account_created": profile.get("created_at"),
            "primary_languages": primary_languages,
            "top_repositories": repo_analyses[:10],  # Top 10 by complexity
            "aggregate_complexity": {
                "average_score": avg_complexity,
                "max_score": max_complexity,
                "total_repos_analyzed": len(repo_analyses),
                "complexity_distribution": self._compute_complexity_distribution(repo_analyses),
            },
            "total_stars": sum(r.get("stars", 0) for r in repo_analyses),
            "total_forks": sum(r.get("forks", 0) for r in repo_analyses),
            "unique_languages": len(aggregated_languages),
            "unique_topics": list(all_topics),
        }

        # --- Provenance & Confidence ---
        provenance = []
        confidence_scores = {}

        def add_prov(field: str, method: str, conf: float):
            provenance.append({"field": field, "source": source_file, "method": method})
            confidence_scores[field] = conf

        add_prov("full_name", "github_api_profile", 0.85 if profile.get("name") else 0.60)
        if emails:
            add_prov("emails", "github_api_profile", 0.90)
        if any(location.values()):
            add_prov("location", "github_api_profile", 0.75)
        add_prov("links", "github_api_profile", 0.95)
        if headline:
            add_prov("headline", "github_api_bio", 0.70)
        if skills:
            add_prov("skills", "github_api_language_analysis", 0.80)
        if experience:
            add_prov("experience", "github_api_company_inference", 0.50)
        add_prov("github_analysis", "github_api_repo_analysis", 0.90)

        return {
            "full_name": full_name,
            "emails": emails,
            "phones": [],
            "headline": headline,
            "location": location,
            "links": links,
            "skills": skills,
            "experience": experience,
            "education": [],
            "provenance": provenance,
            "confidence_scores": confidence_scores,
            "years_experience": None,
            "github_analysis": github_analysis,
        }

    def _compute_complexity_distribution(self, repo_analyses: List[Dict]) -> Dict[str, int]:
        """Count repos in each complexity bucket."""
        dist = {"trivial": 0, "simple": 0, "moderate": 0, "complex": 0, "highly_complex": 0}
        for repo in repo_analyses:
            label = repo.get("complexity", {}).get("label", "trivial")
            dist[label] = dist.get(label, 0) + 1
        return dist
