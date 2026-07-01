import jsonschema
from typing import Dict, Any, Tuple, List
from candidate_transformer.models import ProjectionConfig

class OutputValidator:
    def __init__(self, config: ProjectionConfig):
        self.config = config
        self.schema = self._generate_dynamic_schema()

    def _generate_dynamic_schema(self) -> Dict[str, Any]:
        """
        Dynamically generate a JSON Schema based on the projection configuration.
        """
        # Base schemas for canonical fields
        field_schemas = {
            "candidate_id": {"type": "string"},
            "full_name": {"type": "string"},
            "emails": {
                "type": "array",
                "items": {"type": "string"}
            },
            "phones": {
                "type": "array",
                "items": {
                    "type": "string",
                    "pattern": "^\\+[1-9]\\d{1,14}$"  # E.164 pattern
                }
            },
            "location": {
                "type": "object",
                "properties": {
                    "city": {"type": ["string", "null"]},
                    "region": {"type": ["string", "null"]},
                    "country": {
                        "type": ["string", "null"],
                        "pattern": "^[A-Z]{2}$"  # ISO-3166-1 alpha-2
                    }
                },
                "additionalProperties": False
            },
            "links": {
                "type": "object",
                "properties": {
                    "linkedin": {"type": ["string", "null"]},
                    "github": {"type": ["string", "null"]},
                    "portfolio": {"type": ["string", "null"]},
                    "other": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "additionalProperties": False
            },
            "headline": {"type": ["string", "null"]},
            "years_experience": {"type": ["number", "null"]},
            "skills": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "sources": {
                            "type": "array",
                            "items": {"type": "string"}
                        }
                    },
                    "required": ["name", "sources"],
                    "additionalProperties": False
                }
            },
            "experience": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "company": {"type": "string"},
                        "title": {"type": "string"},
                        "start": {
                            "type": ["string", "null"],
                            "pattern": "^\\d{4}-\\d{2}$"  # YYYY-MM
                        },
                        "end": {
                            "type": ["string", "null"],
                            "pattern": "^\\d{4}-\\d{2}$"  # YYYY-MM
                        },
                        "summary": {"type": ["string", "null"]}
                    },
                    "required": ["company", "title"],
                    "additionalProperties": False
                }
            },
            "education": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "institution": {"type": "string"},
                        "degree": {"type": ["string", "null"]},
                        "field": {"type": ["string", "null"]},
                        "end_year": {"type": ["integer", "null"]}
                    },
                    "required": ["institution"],
                    "additionalProperties": False
                }
            },
            "provenance": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "field": {"type": "string"},
                        "source": {"type": "string"},
                        "method": {"type": "string"}
                    },
                    "required": ["field", "source", "method"],
                    "additionalProperties": False
                }
            },
            "overall_confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "github_analysis": {
                "type": ["object", "null"],
                "properties": {
                    "username": {"type": ["string", "null"]},
                    "profile_url": {"type": ["string", "null"]},
                    "public_repos_count": {"type": "integer"},
                    "followers": {"type": "integer"},
                    "following": {"type": "integer"},
                    "account_created": {"type": ["string", "null"]},
                    "primary_languages": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "language": {"type": "string"},
                                "bytes": {"type": "integer"},
                                "percentage": {"type": "number"}
                            }
                        }
                    },
                    "top_repositories": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "url": {"type": "string"},
                                "description": {"type": ["string", "null"]},
                                "primary_language": {"type": ["string", "null"]},
                                "stars": {"type": "integer"},
                                "forks": {"type": "integer"},
                                "complexity": {
                                    "type": "object",
                                    "properties": {
                                        "score": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                        "label": {"type": "string"}
                                    }
                                },
                                "llm_assessment": {"type": ["string", "null"]}
                            }
                        }
                    },
                    "aggregate_complexity": {
                        "type": "object",
                        "properties": {
                            "average_score": {"type": "number"},
                            "max_score": {"type": "number"},
                            "total_repos_analyzed": {"type": "integer"},
                            "complexity_distribution": {"type": "object"}
                        }
                    },
                    "total_stars": {"type": "integer"},
                    "total_forks": {"type": "integer"},
                    "unique_languages": {"type": "integer"},
                    "unique_topics": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                }
            }
        }

        # Modify skill schema if confidence is included
        if self.config.include_confidence:
            field_schemas["skills"]["items"]["properties"]["confidence"] = {
                "type": "number",
                "minimum": 0.0,
                "maximum": 1.0
            }

        properties = {}
        required = []

        # We map canonical names to projected names
        fields_to_validate = self.config.fields.copy()
        if "candidate_id" not in fields_to_validate:
            fields_to_validate["candidate_id"] = "candidate_id"
            
        if self.config.include_provenance and "provenance" not in fields_to_validate:
            fields_to_validate["provenance"] = "provenance"
            
        if self.config.include_confidence and "overall_confidence" not in fields_to_validate:
            fields_to_validate["overall_confidence"] = "overall_confidence"

        for canonical_name, projected_name in fields_to_validate.items():
            if canonical_name == "provenance" and not self.config.include_provenance:
                continue
            if canonical_name == "overall_confidence" and not self.config.include_confidence:
                continue

            if canonical_name in field_schemas:
                properties[projected_name] = field_schemas[canonical_name]
                
                # If error policy is enabled for missing value, then these fields are required
                if self.config.missing_value_handling == "error":
                    required.append(projected_name)

        return {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "title": "ProjectedCandidateSchema",
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False
        }

    def validate(self, projected_json: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate the projected JSON against the dynamic schema.
        Returns a tuple of (is_valid, list_of_errors).
        """
        errors = []
        try:
            jsonschema.validate(instance=projected_json, schema=self.schema)
            return True, []
        except jsonschema.exceptions.ValidationError as e:
            # Gather all errors
            validator = jsonschema.Draft7Validator(self.schema)
            for err in validator.iter_errors(projected_json):
                errors.append(f"Field: {'/'.join(map(str, err.path)) or 'Root'} | Error: {err.message}")
            return False, errors
