import unittest
import os
import tempfile
import json
from candidate_transformer.utils import normalize_phone, parse_date, canonicalize_skill, calculate_years_experience
from candidate_transformer.parsers.csv_parser import CsvParser
from candidate_transformer.parsers.json_parser import JsonParser
from candidate_transformer.parsers.text_parser import TextParser
from candidate_transformer.merger import CandidateMerger
from candidate_transformer.projection import ProjectionLayer
from candidate_transformer.validator import OutputValidator
from candidate_transformer.models import ProjectionConfig, Candidate

class TestNormalizationUtils(unittest.TestCase):
    def test_normalize_phone(self):
        self.assertEqual(normalize_phone("415-555-0199"), "+14155550199")
        self.assertEqual(normalize_phone("+1 (212) 555-0144"), "+12125550144")
        self.assertEqual(normalize_phone("00447911123456"), "+447911123456")
        self.assertEqual(normalize_phone("invalid-phone"), "invalid-phone")

    def test_parse_date(self):
        self.assertEqual(parse_date("2021-05"), "2021-05")
        self.assertEqual(parse_date("2020"), "2020-01")
        self.assertEqual(parse_date("06/2019"), "2019-06")
        self.assertEqual(parse_date("January 2018"), "2018-01")
        self.assertEqual(parse_date("Jan 21"), "2021-01")
        self.assertIsNone(parse_date("Present"))
        self.assertIsNone(parse_date("current"))

    def test_canonicalize_skill(self):
        self.assertEqual(canonicalize_skill("reactjs"), "React")
        self.assertEqual(canonicalize_skill("python3"), "Python")
        self.assertEqual(canonicalize_skill("kubernetes"), "Kubernetes")
        self.assertEqual(canonicalize_skill("k8s"), "Kubernetes")
        self.assertEqual(canonicalize_skill("Custom Skill"), "Custom Skill")

    def test_calculate_years_experience(self):
        # 1 year (12 months)
        exp_list = [{"start": "2020-01", "end": "2020-12"}]
        self.assertEqual(calculate_years_experience(exp_list), 0.9)  # 11 months difference = 0.9
        
        # Overlapping: Job 1 (Jan 2020 - Dec 2020), Job 2 (Jun 2020 - Jun 2021)
        # Merged range: Jan 2020 - Jun 2021 (18 months -> 1.5 years)
        exp_list_overlap = [
            {"start": "2020-01", "end": "2020-12"},
            {"start": "2020-06", "end": "2021-06"}
        ]
        self.assertEqual(calculate_years_experience(exp_list_overlap), 1.4)  # 17 months diff = 1.4 years

class TestParsers(unittest.TestCase):
    def test_csv_parser(self):
        csv_content = """Candidate Name,Email Address,Mobile Number,Current Company,Job Title,Location,Skills,LinkedIn Profile
Alice Smith,alice.smith@example.com,415-555-0199,Google,Senior Software Engineer,"San Francisco, California, US","Python, React",https://linkedin.com/in/alicesmith"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(csv_content)
            temp_name = f.name

        try:
            parser = CsvParser(source_name="test.csv")
            records = parser.parse(temp_name)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["full_name"], "Alice Smith")
            self.assertEqual(records[0]["emails"], ["alice.smith@example.com"])
            self.assertEqual(records[0]["phones"], ["+14155550199"])
            self.assertEqual(records[0]["location"]["city"], "San Francisco")
            self.assertEqual(records[0]["location"]["country"], "US")
            self.assertEqual(len(records[0]["skills"]), 2)
            self.assertEqual(records[0]["skills"][0]["name"], "Python")
        finally:
            os.remove(temp_name)

    def test_json_parser(self):
        json_content = [
            {
                "first_name": "Bob",
                "last_name": "Jones",
                "email_address": "bob.jones@example.com",
                "skills_list": ["Go", "Docker"],
                "work_history": [
                    {
                        "employer": "Meta",
                        "role": "Engineering Manager",
                        "start_date": "2022-03",
                        "end_date": "Present"
                    }
                ]
            }
        ]
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(json_content, f)
            temp_name = f.name

        try:
            parser = JsonParser(source_name="test.json")
            records = parser.parse(temp_name)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["full_name"], "Bob Jones")
            self.assertEqual(records[0]["emails"], ["bob.jones@example.com"])
            self.assertEqual(records[0]["experience"][0]["company"], "Meta")
            self.assertEqual(records[0]["experience"][0]["title"], "Engineering Manager")
        finally:
            os.remove(temp_name)

    def test_text_parser(self):
        text_content = """Candidate Name: Alice Smith
Email: alice.smith@example.com
Phone: +1 (415) 555-0199

Recruiter Notes:
Alice is a very strong backend developer. She currently works at Google.
She uses Python and React.
--------------------------------------------------
Candidate Name: John Doe
Email: john.doe@example.com
Phone: 206-555-8833

Professional Experience:
* Software Engineer at Microsoft (2022-05 to Present)"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write(text_content)
            temp_name = f.name

        try:
            parser = TextParser(source_name="test.txt")
            records = parser.parse(temp_name)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["full_name"], "Alice Smith")
            self.assertEqual(records[1]["full_name"], "John Doe")
            self.assertEqual(records[1]["emails"], ["john.doe@example.com"])
            self.assertEqual(records[1]["phones"], ["+12065558833"])
            self.assertEqual(records[1]["experience"][0]["company"], "Microsoft")
            self.assertEqual(records[1]["experience"][0]["title"], "Software Engineer")
        finally:
            os.remove(temp_name)

class TestMerger(unittest.TestCase):
    def test_merge_candidates(self):
        # Two records for Alice Smith, matching by email
        r1 = {
            "full_name": "Alice Smith",
            "emails": ["alice.smith@example.com"],
            "phones": ["+14155550199"],
            "location": {"city": "San Francisco", "region": "California", "country": "US"},
            "links": {"linkedin": "https://linkedin.com/in/alicesmith", "github": None, "portfolio": None, "other": []},
            "headline": "Senior Software Engineer",
            "skills": [{"name": "Python", "confidence": 0.95, "sources": ["test.csv"]}],
            "experience": [{"company": "Google", "title": "Senior Software Engineer", "start": None, "end": None, "summary": "Current role"}],
            "education": [],
            "provenance": [{"field": "full_name", "source": "test.csv", "method": "csv_mapping"}],
            "confidence_scores": {"full_name": 0.95}
        }
        r2 = {
            "full_name": "Alice Smith",
            "emails": ["alice.smith@example.com"],
            "phones": ["+14155550199"],
            "location": {"city": "SF", "region": "CA", "country": "US"},
            "links": {"linkedin": "https://linkedin.com/in/alicesmith", "github": "https://github.com/alicesmith", "portfolio": None, "other": []},
            "headline": "Backend Engineer",
            "skills": [{"name": "Python", "confidence": 0.65, "sources": ["test.txt"]}, {"name": "React", "confidence": 0.65, "sources": ["test.txt"]}],
            "experience": [],
            "education": [{"institution": "Stanford University", "degree": "B.S.", "field": "EE", "end_year": 2019}],
            "provenance": [{"field": "full_name", "source": "test.txt", "method": "text_parsing"}],
            "confidence_scores": {"full_name": 0.70}
        }

        merger = CandidateMerger()
        merged = merger.merge_candidates([r1, r2])
        self.assertEqual(len(merged), 1)
        c = merged[0]
        
        # Verify single value resolution (r1 name has 0.95 conf, r2 has 0.70 conf -> keeps r1 name & headline)
        self.assertEqual(c.full_name, "Alice Smith")
        self.assertEqual(c.headline, "Senior Software Engineer")
        
        # Verify merged lists
        self.assertEqual(c.emails, ["alice.smith@example.com"])
        self.assertEqual(c.phones, ["+14155550199"])
        
        # Verify links merge (keeps linkedin and adds github)
        self.assertEqual(c.links.linkedin, "https://linkedin.com/in/alicesmith")
        self.assertEqual(c.links.github, "https://github.com/alicesmith")
        
        # Verify skills merge & confidence boosting
        # Python is in both: 1 - (1 - 0.95) * (1 - 0.65) = 1 - 0.05 * 0.35 = 1 - 0.0175 = 0.98
        skills_dict = {s.name: s for s in c.skills}
        self.assertIn("Python", skills_dict)
        self.assertIn("React", skills_dict)
        self.assertEqual(skills_dict["Python"].confidence, 0.98)
        self.assertEqual(skills_dict["React"].confidence, 0.65)
        
        # Verify experience and education merge
        self.assertEqual(len(c.experience), 1)
        self.assertEqual(c.experience[0].company, "Google")
        self.assertEqual(len(c.education), 1)
        self.assertEqual(c.education[0].institution, "Stanford University")

class TestProjectionAndValidation(unittest.TestCase):
    def setUp(self):
        self.candidate = Candidate(
            candidate_id="test-uuid",
            full_name="Alice Smith",
            emails=["alice.smith@example.com"],
            phones=["+14155550199"],
            location={"city": "San Francisco", "region": "CA", "country": "US"},
            links={"linkedin": "https://linkedin.com/in/alicesmith", "github": None, "portfolio": None, "other": []},
            headline="Engineer",
            years_experience=5.0,
            skills=[{"name": "Python", "confidence": 0.95, "sources": ["csv"]}],
            experience=[],
            education=[],
            provenance=[{"field": "full_name", "source": "csv", "method": "csv_mapping"}],
            overall_confidence=0.95
        )

    def test_projection_rename_and_omit(self):
        config_dict = {
            "fields": {
                "full_name": "name",
                "emails": "contact_emails",
                "headline": "tagline"
            },
            "include_provenance": False,
            "include_confidence": False,
            "missing_value_handling": "omit"
        }
        config = ProjectionConfig(**config_dict)
        projector = ProjectionLayer()
        proj = projector.project(self.candidate, config)

        # Should contain candidate_id (by default), name (renamed), contact_emails (renamed), tagline (renamed)
        self.assertIn("candidate_id", proj)
        self.assertIn("name", proj)
        self.assertEqual(proj["name"], "Alice Smith")
        self.assertIn("contact_emails", proj)
        self.assertEqual(proj["contact_emails"], ["alice.smith@example.com"])
        self.assertIn("tagline", proj)
        self.assertEqual(proj["tagline"], "Engineer")
        
        # Should NOT contain provenance or overall_confidence (toggled off)
        self.assertNotIn("provenance", proj)
        self.assertNotIn("overall_confidence", proj)

    def test_missing_value_policy_null(self):
        config_dict = {
            "fields": {
                "full_name": "name",
                "experience": "work_history",
                "education": "education_history"
            },
            "include_provenance": False,
            "include_confidence": False,
            "missing_value_handling": "null"
        }
        config = ProjectionConfig(**config_dict)
        projector = ProjectionLayer()
        proj = projector.project(self.candidate, config)

        # Empty fields should be returned as empty arrays/objects rather than omitted
        self.assertEqual(proj["work_history"], [])
        self.assertEqual(proj["education_history"], [])

    def test_missing_value_policy_error(self):
        config_dict = {
            "fields": {
                "full_name": "name",
                "experience": "work_history"  # this is empty/missing
            },
            "include_provenance": False,
            "include_confidence": False,
            "missing_value_handling": "error"
        }
        config = ProjectionConfig(**config_dict)
        projector = ProjectionLayer()
        with self.assertRaises(ValueError):
            projector.project(self.candidate, config)

    def test_validator(self):
        config_dict = {
            "fields": {
                "full_name": "name",
                "emails": "contact_emails"
            },
            "include_provenance": True,
            "include_confidence": True,
            "missing_value_handling": "null"
        }
        config = ProjectionConfig(**config_dict)
        projector = ProjectionLayer()
        proj = projector.project(self.candidate, config)

        validator = OutputValidator(config)
        is_valid, errors = validator.validate(proj)
        self.assertTrue(is_valid)
        self.assertEqual(len(errors), 0)

if __name__ == "__main__":
    unittest.main()
