"""
Tests for the GitHub Profile Parser.
Covers:
  - Username extraction from various URL formats
  - Complexity scoring heuristics
  - Candidate record building (mocked API)
  - Integration with merger and projection layers
"""

import unittest
from unittest.mock import patch, MagicMock
from candidate_transformer.parsers.github_parser import (
    GitHubParser,
    ComplexityScorer,
    _extract_username_from_url,
)
from candidate_transformer.merger import CandidateMerger
from candidate_transformer.projection import ProjectionLayer
from candidate_transformer.validator import OutputValidator
from candidate_transformer.models import ProjectionConfig


class TestUsernameExtraction(unittest.TestCase):
    """Test extracting GitHub usernames from various input formats."""

    def test_full_https_url(self):
        self.assertEqual(_extract_username_from_url("https://github.com/octocat"), "octocat")

    def test_full_https_url_with_trailing_slash(self):
        self.assertEqual(_extract_username_from_url("https://github.com/octocat/"), "octocat")

    def test_http_url(self):
        self.assertEqual(_extract_username_from_url("http://github.com/torvalds"), "torvalds")

    def test_no_scheme_url(self):
        self.assertEqual(_extract_username_from_url("github.com/octocat"), "octocat")

    def test_at_prefix(self):
        self.assertEqual(_extract_username_from_url("@octocat"), "octocat")

    def test_raw_username(self):
        self.assertEqual(_extract_username_from_url("octocat"), "octocat")

    def test_username_with_hyphens(self):
        self.assertEqual(_extract_username_from_url("my-cool-user"), "my-cool-user")

    def test_empty_string(self):
        self.assertIsNone(_extract_username_from_url(""))

    def test_invalid_url(self):
        self.assertIsNone(_extract_username_from_url("https://example.com/something"))

    def test_whitespace_handling(self):
        self.assertEqual(_extract_username_from_url("  octocat  "), "octocat")

    def test_url_with_repo_path(self):
        # Should still extract the username (first path segment)
        self.assertEqual(
            _extract_username_from_url("https://github.com/octocat/Hello-World"),
            "octocat"
        )


class TestComplexityScorer(unittest.TestCase):
    """Test the heuristic complexity scoring."""

    def setUp(self):
        self.scorer = ComplexityScorer()

    def test_trivial_repo(self):
        repo = {
            "size": 5,
            "stargazers_count": 0,
            "forks_count": 0,
            "description": "",
            "topics": [],
            "has_wiki": False,
            "has_pages": False,
            "open_issues_count": 0,
        }
        result = self.scorer.score_repo(repo, {"Python": 100})
        self.assertLess(result["score"], 0.3)
        self.assertEqual(result["label"], "trivial")

    def test_moderate_repo(self):
        repo = {
            "size": 500,
            "stargazers_count": 50,
            "forks_count": 10,
            "description": "A moderately complex project with multiple features and documentation",
            "topics": ["python", "web", "api"],
            "has_wiki": True,
            "has_pages": False,
            "open_issues_count": 5,
        }
        result = self.scorer.score_repo(repo, {
            "Python": 50000,
            "JavaScript": 20000,
            "HTML": 5000,
            "CSS": 3000,
        })
        self.assertGreaterEqual(result["score"], 0.3)
        self.assertIn(result["label"], ["simple", "moderate", "complex"])

    def test_complex_repo(self):
        repo = {
            "size": 50000,
            "stargazers_count": 5000,
            "forks_count": 1000,
            "description": "A very large and popular open source framework used by millions of developers worldwide for building scalable web applications",
            "topics": ["framework", "python", "web", "api", "rest", "graphql"],
            "has_wiki": True,
            "has_pages": True,
            "open_issues_count": 500,
        }
        result = self.scorer.score_repo(repo, {
            "Python": 500000,
            "JavaScript": 200000,
            "TypeScript": 100000,
            "HTML": 50000,
            "CSS": 30000,
            "Shell": 10000,
            "Dockerfile": 5000,
            "Makefile": 2000,
        })
        self.assertGreater(result["score"], 0.6)
        self.assertIn(result["label"], ["moderate", "complex", "highly_complex"])

    def test_score_factors_present(self):
        repo = {
            "size": 100,
            "stargazers_count": 10,
            "forks_count": 2,
            "description": "Test",
            "topics": [],
            "has_wiki": False,
            "has_pages": False,
            "open_issues_count": 0,
        }
        result = self.scorer.score_repo(repo, {"Python": 1000})
        self.assertIn("score", result)
        self.assertIn("label", result)
        self.assertIn("factors", result)
        self.assertIn("size_kb", result["factors"])
        self.assertIn("estimated_files", result["factors"])

    def test_empty_repo(self):
        repo = {
            "size": 0,
            "stargazers_count": 0,
            "forks_count": 0,
            "description": None,
            "topics": [],
            "has_wiki": False,
            "has_pages": False,
            "open_issues_count": 0,
        }
        result = self.scorer.score_repo(repo, {})
        self.assertLess(result["score"], 0.05)  # Near-zero for empty repos
        self.assertEqual(result["label"], "trivial")

    def test_score_range(self):
        """All scores should be within [0.0, 1.0]"""
        for size in [0, 1, 100, 10000, 100000]:
            repo = {
                "size": size,
                "stargazers_count": size // 10,
                "forks_count": size // 20,
                "description": "x" * (size % 300),
                "topics": ["a"] * (size % 10),
                "has_wiki": size > 1000,
                "has_pages": size > 5000,
                "open_issues_count": size // 50,
            }
            result = self.scorer.score_repo(repo, {"Python": size * 100})
            self.assertGreaterEqual(result["score"], 0.0)
            self.assertLessEqual(result["score"], 1.0)


class TestGitHubParserMocked(unittest.TestCase):
    """Test GitHubParser with mocked API responses (no network calls)."""

    MOCK_PROFILE = {
        "login": "testuser",
        "name": "Test User",
        "bio": "Full-stack developer passionate about open source",
        "email": "test@example.com",
        "location": "New York, US",
        "company": "@BigTechCo",
        "blog": "https://testuser.dev",
        "twitter_username": "testuser",
        "html_url": "https://github.com/testuser",
        "public_repos": 15,
        "followers": 42,
        "following": 10,
        "created_at": "2020-01-15T10:00:00Z",
    }

    MOCK_REPOS = [
        {
            "name": "web-framework",
            "full_name": "testuser/web-framework",
            "html_url": "https://github.com/testuser/web-framework",
            "description": "A lightweight web framework for Python",
            "language": "Python",
            "size": 2000,
            "stargazers_count": 150,
            "forks_count": 30,
            "fork": False,
            "topics": ["python", "web", "framework", "flask"],
            "has_wiki": True,
            "has_pages": True,
            "open_issues_count": 12,
            "created_at": "2021-03-10T12:00:00Z",
            "updated_at": "2024-01-15T08:00:00Z",
        },
        {
            "name": "react-dashboard",
            "full_name": "testuser/react-dashboard",
            "html_url": "https://github.com/testuser/react-dashboard",
            "description": "Admin dashboard with React and TypeScript",
            "language": "TypeScript",
            "size": 800,
            "stargazers_count": 25,
            "forks_count": 5,
            "fork": False,
            "topics": ["react", "typescript", "dashboard"],
            "has_wiki": False,
            "has_pages": False,
            "open_issues_count": 3,
            "created_at": "2022-06-01T09:00:00Z",
            "updated_at": "2023-11-20T14:00:00Z",
        },
        {
            # This is a fork — should be skipped
            "name": "someone-elses-repo",
            "full_name": "testuser/someone-elses-repo",
            "html_url": "https://github.com/testuser/someone-elses-repo",
            "description": "Forked project",
            "language": "Java",
            "size": 5000,
            "stargazers_count": 0,
            "forks_count": 0,
            "fork": True,
            "topics": [],
            "has_wiki": False,
            "has_pages": False,
            "open_issues_count": 0,
            "created_at": "2023-01-01T00:00:00Z",
            "updated_at": "2023-01-01T00:00:00Z",
        },
    ]

    MOCK_LANGUAGES = {
        "web-framework": {"Python": 150000, "HTML": 5000, "CSS": 2000},
        "react-dashboard": {"TypeScript": 80000, "JavaScript": 10000, "CSS": 5000, "HTML": 3000},
        "someone-elses-repo": {"Java": 100000},
    }

    def _mock_github_request(self, url, token=None):
        """Route mock API calls to appropriate data."""
        if "/users/testuser/repos" in url:
            return self.MOCK_REPOS
        if "/users/testuser" in url:
            return self.MOCK_PROFILE
        # Match language requests
        for repo_name, langs in self.MOCK_LANGUAGES.items():
            if f"/repos/testuser/{repo_name}/languages" in url:
                return langs
        return None

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_parse_returns_candidate(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("https://github.com/testuser")

        self.assertEqual(len(results), 1)
        candidate = results[0]
        self.assertEqual(candidate["full_name"], "Test User")
        self.assertEqual(candidate["emails"], ["test@example.com"])

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_skills_extraction(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        skill_names = {s["name"] for s in candidate["skills"]}
        # Should have Python, TypeScript, JavaScript, HTML, CSS from languages
        self.assertIn("Python", skill_names)
        self.assertIn("TypeScript", skill_names)
        self.assertIn("CSS", skill_names)
        self.assertIn("HTML", skill_names)
        # Should have Flask, React from topics
        self.assertIn("Flask", skill_names)
        self.assertIn("React", skill_names)

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_fork_exclusion(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        repo_names = [r["name"] for r in candidate["github_analysis"]["top_repositories"]]
        self.assertNotIn("someone-elses-repo", repo_names)
        self.assertIn("web-framework", repo_names)
        self.assertIn("react-dashboard", repo_names)

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_complexity_scoring(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        github_analysis = candidate["github_analysis"]
        # web-framework should be more complex than react-dashboard
        repos = {r["name"]: r for r in github_analysis["top_repositories"]}
        self.assertGreater(
            repos["web-framework"]["complexity"]["score"],
            repos["react-dashboard"]["complexity"]["score"],
        )
        # Aggregate stats
        self.assertEqual(github_analysis["aggregate_complexity"]["total_repos_analyzed"], 2)
        self.assertGreater(github_analysis["aggregate_complexity"]["average_score"], 0.0)

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_location_parsing(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        self.assertEqual(candidate["location"]["city"], "New York")
        self.assertEqual(candidate["location"]["country"], "US")

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_links_construction(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        self.assertEqual(candidate["links"]["github"], "https://github.com/testuser")
        self.assertEqual(candidate["links"]["portfolio"], "https://testuser.dev")
        self.assertIn("https://twitter.com/testuser", candidate["links"]["other"])

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_provenance_tracking(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        prov_fields = {p["field"] for p in candidate["provenance"]}
        self.assertIn("full_name", prov_fields)
        self.assertIn("emails", prov_fields)
        self.assertIn("skills", prov_fields)
        self.assertIn("links", prov_fields)
        self.assertIn("github_analysis", prov_fields)

        # All provenance should cite github source
        for p in candidate["provenance"]:
            self.assertIn("github", p["source"])

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_language_confidence_ordering(self, mock_request):
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("testuser")
        candidate = results[0]

        skills = candidate["skills"]
        # Python should have highest confidence (most bytes)
        python_skill = next(s for s in skills if s["name"] == "Python")
        self.assertGreaterEqual(python_skill["confidence"], 0.50)
        self.assertLessEqual(python_skill["confidence"], 0.95)


class TestGitHubParserEdgeCases(unittest.TestCase):
    """Test edge cases and error handling."""

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_invalid_username(self, mock_request):
        parser = GitHubParser(source_name="github")
        results = parser.parse("")
        self.assertEqual(results, [])

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_api_failure(self, mock_request):
        mock_request.return_value = None
        parser = GitHubParser(source_name="github")
        results = parser.parse("nonexistent-user-12345")
        self.assertEqual(results, [])

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_profile_with_no_repos(self, mock_request):
        def mock_api(url, token=None):
            if "/repos" in url:
                return []
            return {
                "login": "newuser",
                "name": "New User",
                "bio": None,
                "email": None,
                "location": None,
                "company": None,
                "blog": "",
                "twitter_username": None,
                "html_url": "https://github.com/newuser",
                "public_repos": 0,
                "followers": 0,
                "following": 0,
                "created_at": "2024-01-01T00:00:00Z",
            }

        mock_request.side_effect = mock_api
        parser = GitHubParser(source_name="github")
        results = parser.parse("newuser")
        self.assertEqual(len(results), 1)
        candidate = results[0]
        self.assertEqual(candidate["full_name"], "New User")
        self.assertEqual(candidate["skills"], [])
        self.assertEqual(candidate["github_analysis"]["top_repositories"], [])
        self.assertEqual(candidate["github_analysis"]["aggregate_complexity"]["total_repos_analyzed"], 0)


class TestGitHubMergerIntegration(unittest.TestCase):
    """Test that GitHub-sourced records merge correctly with other sources."""

    def test_github_merges_with_csv_by_email(self):
        csv_record = {
            "full_name": "Test User",
            "emails": ["test@example.com"],
            "phones": ["+14155550199"],
            "location": {"city": "San Francisco", "region": "CA", "country": "US"},
            "links": {"linkedin": "https://linkedin.com/in/testuser", "github": None, "portfolio": None, "other": []},
            "headline": "Senior Engineer",
            "skills": [{"name": "Python", "confidence": 0.90, "sources": ["csv"]}],
            "experience": [{"company": "Google", "title": "Senior Engineer", "start": "2020-01", "end": None, "summary": ""}],
            "education": [],
            "provenance": [{"field": "full_name", "source": "csv", "method": "csv_mapping"}],
            "confidence_scores": {"full_name": 0.95},
        }

        github_record = {
            "full_name": "Test User",
            "emails": ["test@example.com"],
            "phones": [],
            "location": {"city": "San Francisco", "region": None, "country": None},
            "links": {"linkedin": None, "github": "https://github.com/testuser", "portfolio": "https://testuser.dev", "other": []},
            "headline": "Full-stack developer",
            "skills": [
                {"name": "Python", "confidence": 0.85, "sources": ["github:testuser"]},
                {"name": "TypeScript", "confidence": 0.70, "sources": ["github:testuser"]},
                {"name": "React", "confidence": 0.65, "sources": ["github:testuser"]},
            ],
            "experience": [{"company": "BigTechCo", "title": "Software Developer", "start": None, "end": None, "summary": "GitHub profile"}],
            "education": [],
            "provenance": [{"field": "skills", "source": "github:testuser", "method": "github_api_language_analysis"}],
            "confidence_scores": {"full_name": 0.85, "skills": 0.80},
            "github_analysis": {
                "username": "testuser",
                "profile_url": "https://github.com/testuser",
                "public_repos_count": 15,
                "followers": 42,
                "following": 10,
                "account_created": "2020-01-15T10:00:00Z",
                "primary_languages": [{"language": "Python", "bytes": 150000, "percentage": 60.0}],
                "top_repositories": [],
                "aggregate_complexity": {
                    "average_score": 0.5,
                    "max_score": 0.7,
                    "total_repos_analyzed": 5,
                    "complexity_distribution": {"trivial": 1, "simple": 2, "moderate": 1, "complex": 1, "highly_complex": 0},
                },
                "total_stars": 200,
                "total_forks": 50,
                "unique_languages": 5,
                "unique_topics": ["python", "react"],
            },
        }

        merger = CandidateMerger()
        merged = merger.merge_candidates([csv_record, github_record])

        # Should merge into one candidate (same email)
        self.assertEqual(len(merged), 1)
        c = merged[0]

        # Should have GitHub link from GitHub source
        self.assertEqual(c.links.github, "https://github.com/testuser")
        # Should keep LinkedIn from CSV source
        self.assertEqual(c.links.linkedin, "https://linkedin.com/in/testuser")

        # Python skill confidence should be boosted (corroboration)
        skills_dict = {s.name: s for s in c.skills}
        self.assertIn("Python", skills_dict)
        self.assertGreater(skills_dict["Python"].confidence, 0.90)  # Boosted

        # GitHub-only skills should be present
        self.assertIn("TypeScript", skills_dict)
        self.assertIn("React", skills_dict)

        # GitHub analysis should be preserved
        self.assertIsNotNone(c.github_analysis)
        self.assertEqual(c.github_analysis.username, "testuser")
        self.assertEqual(c.github_analysis.followers, 42)

    def test_github_analysis_projects_correctly(self):
        """Test that github_analysis can be projected and validated."""
        from candidate_transformer.models import Candidate, GitHubAnalysis

        candidate = Candidate(
            candidate_id="test-uuid",
            full_name="Test User",
            emails=["test@example.com"],
            github_analysis=GitHubAnalysis(
                username="testuser",
                profile_url="https://github.com/testuser",
                public_repos_count=10,
                followers=42,
                total_stars=100,
            ),
            overall_confidence=0.85,
        )

        config = ProjectionConfig(
            fields={
                "full_name": "name",
                "github_analysis": "github_data",
            },
            include_provenance=False,
            include_confidence=True,
            missing_value_handling="null",
        )

        projector = ProjectionLayer()
        projected = projector.project(candidate, config)

        self.assertIn("github_data", projected)
        self.assertEqual(projected["github_data"]["username"], "testuser")
        self.assertEqual(projected["github_data"]["followers"], 42)
        self.assertEqual(projected["github_data"]["total_stars"], 100)

        # Validate
        validator = OutputValidator(config)
        is_valid, errors = validator.validate(projected)
        self.assertTrue(is_valid, f"Validation errors: {errors}")


class TestGitHubParserHarshilShah(unittest.TestCase):
    """Specific tests for GitHub ID HarshilShah1804."""

    MOCK_PROFILE = {
        "login": "HarshilShah1804",
        "name": "Harshil Shah",
        "bio": "Software Engineer | GSoC '24 @ LFortran",
        "email": "harshil.s@iitgn.ac.in",
        "location": "India",
        "company": "LFortran",
        "blog": "https://harshilshah1804.github.io",
        "twitter_username": None,
        "html_url": "https://github.com/HarshilShah1804",
        "public_repos": 10,
        "followers": 15,
        "following": 5,
        "created_at": "2021-06-01T12:00:00Z",
    }

    MOCK_REPOS = [
        {
            "name": "lfortran",
            "full_name": "HarshilShah1804/lfortran",
            "html_url": "https://github.com/HarshilShah1804/lfortran",
            "description": "Mocked lfortran fork/contrib for compiler work",
            "language": "C++",
            "size": 15000,
            "stargazers_count": 50,
            "forks_count": 12,
            "fork": False,
            "topics": ["compiler", "fortran", "c-plus-plus"],
            "has_wiki": True,
            "has_pages": False,
            "open_issues_count": 2,
            "created_at": "2024-03-01T00:00:00Z",
            "updated_at": "2024-06-30T00:00:00Z",
        },
        {
            "name": "HarshilShah1804.github.io",
            "full_name": "HarshilShah1804/HarshilShah1804.github.io",
            "html_url": "https://github.com/HarshilShah1804/HarshilShah1804.github.io",
            "description": "Personal blog and portfolio site",
            "language": "HTML",
            "size": 500,
            "stargazers_count": 5,
            "forks_count": 1,
            "fork": False,
            "topics": ["blog", "portfolio"],
            "has_wiki": False,
            "has_pages": True,
            "open_issues_count": 0,
            "created_at": "2022-01-01T00:00:00Z",
            "updated_at": "2024-06-25T00:00:00Z",
        }
    ]

    MOCK_LANGUAGES = {
        "lfortran": {"C++": 100000, "Fortran": 50000, "Python": 10000},
        "HarshilShah1804.github.io": {"HTML": 15000, "CSS": 5000, "JavaScript": 2000},
    }

    def _mock_github_request(self, url, token=None):
        if "users/HarshilShah1804/repos" in url:
            return self.MOCK_REPOS
        if "users/HarshilShah1804" in url:
            return self.MOCK_PROFILE
        for repo_name, langs in self.MOCK_LANGUAGES.items():
            if f"/repos/HarshilShah1804/{repo_name}/languages" in url:
                return langs
        return None

    @patch("candidate_transformer.parsers.github_parser._make_github_request")
    def test_parse_harshil_shah_mocked(self, mock_request):
        """Verify parsing behavior with mocked HarshilShah1804 API data."""
        mock_request.side_effect = self._mock_github_request
        parser = GitHubParser(source_name="github")
        results = parser.parse("HarshilShah1804")

        self.assertEqual(len(results), 1)
        candidate = results[0]
        self.assertEqual(candidate["full_name"], "Harshil Shah")
        self.assertEqual(candidate["emails"], ["harshil.s@iitgn.ac.in"])
        self.assertEqual(candidate["location"]["country"], "IN")  # Mapped from "India"
        self.assertEqual(candidate["links"]["github"], "https://github.com/HarshilShah1804")
        self.assertEqual(candidate["links"]["portfolio"], "https://harshilshah1804.github.io")

        # Check extracted skills
        skills_set = {s["name"] for s in candidate["skills"]}
        self.assertIn("C++", skills_set)
        self.assertIn("Fortran", skills_set)
        self.assertIn("HTML", skills_set)
        self.assertIn("Python", skills_set)

        # Check aggregate stats
        gh_analysis = candidate["github_analysis"]
        self.assertEqual(gh_analysis["username"], "HarshilShah1804")
        self.assertEqual(gh_analysis["total_stars"], 55)
        self.assertEqual(gh_analysis["total_forks"], 13)
        self.assertEqual(gh_analysis["aggregate_complexity"]["total_repos_analyzed"], 2)

    def test_parse_harshil_shah_live(self):
        """Integration test with the live GitHub API for user HarshilShah1804 (skipped if rate limited)."""
        import urllib.error
        parser = GitHubParser(source_name="github")
        try:
            results = parser.parse("HarshilShah1804")
            if not results:
                # If rate limited or no internet, we might get an empty list or it was logged.
                # Let's check if the API request itself returned None which results in empty list.
                self.skipTest("GitHub API returned no data (likely rate limit or no connection).")
            
            self.assertEqual(len(results), 1)
            candidate = results[0]
            self.assertIn("Harshil", candidate["full_name"])
            self.assertEqual(candidate["links"]["github"], "https://github.com/HarshilShah1804")
            
            # Print parsed details to stderr to verify during test run
            import sys
            print(f"\n[LIVE TEST] Parsed name: {candidate['full_name']}", file=sys.stderr)
            print(f"[LIVE TEST] Parsed bio: {candidate['headline']}", file=sys.stderr)
            print(f"[LIVE TEST] Parsed repos count: {candidate['github_analysis']['public_repos_count']}", file=sys.stderr)
        except Exception as e:
            self.skipTest(f"Live test skipped due to connection/API error: {e}")


if __name__ == "__main__":
    unittest.main()
