from typing import Dict, Any, Optional
from candidate_transformer.models import Candidate, ProjectionConfig

class ProjectionLayer:
    def project(self, candidate: Candidate, config: ProjectionConfig) -> Dict[str, Any]:
        """
        Project the internal canonical Candidate record to the requested output structure.
        """
        output = {}
        
        # We always keep candidate_id unless it is explicitly renamed/omitted
        # Let's check if candidate_id is in config.fields, if not, we can include it by default as "candidate_id"
        fields_to_project = config.fields.copy()
        if "candidate_id" not in fields_to_project:
            fields_to_project["candidate_id"] = "candidate_id"

        # If include_provenance is True and not in fields, add it
        if config.include_provenance and "provenance" not in fields_to_project:
            fields_to_project["provenance"] = "provenance"
            
        # If include_confidence is True and not in fields, add it
        if config.include_confidence and "overall_confidence" not in fields_to_project:
            fields_to_project["overall_confidence"] = "overall_confidence"

        for canonical_name, projected_name in fields_to_project.items():
            # Skip metadata fields if they are toggled off
            if canonical_name == "provenance" and not config.include_provenance:
                continue
            if canonical_name == "overall_confidence" and not config.include_confidence:
                continue

            # Fetch value from Candidate model
            if hasattr(candidate, canonical_name):
                val = getattr(candidate, canonical_name)
            else:
                val = None

            # Check if value is empty/missing
            is_missing = self._is_value_empty(val)

            if is_missing:
                if config.missing_value_handling == "error":
                    raise ValueError(f"Required field '{canonical_name}' is missing or empty for candidate '{candidate.full_name}'")
                elif config.missing_value_handling == "omit":
                    # Completely omit the field
                    continue
                else:  # "null" policy
                    output[projected_name] = self._get_empty_value_for_field(canonical_name)
            else:
                # If not missing, serialize and transform the value if necessary
                serialized_val = self._serialize_value(canonical_name, val, config)
                output[projected_name] = serialized_val

        return output

    def _to_dict(self, val: Any) -> Any:
        if hasattr(val, "model_dump"):
            return val.model_dump()
        if hasattr(val, "dict"):
            return val.dict()
        return val

    def _is_value_empty(self, val: Any) -> bool:
        if val is None:
            return True
        if isinstance(val, str) and val.strip() == "":
            return True
        if isinstance(val, list) and len(val) == 0:
            return True
        if isinstance(val, dict) and len(val) == 0:
            return True
        # Pydantic models
        if hasattr(val, "__dict__"):
            # Check if all fields are empty
            fields = self._to_dict(val) if (hasattr(val, "model_dump") or hasattr(val, "dict")) else val.__dict__
            return all(self._is_value_empty(v) for v in fields.values())
        return False

    def _get_empty_value_for_field(self, field_name: str) -> Any:
        # Return appropriate empty value types
        list_fields = ["emails", "phones", "skills", "experience", "education", "provenance"]
        dict_fields = ["location", "links", "github_analysis"]
        if field_name in list_fields:
            return []
        if field_name in dict_fields:
            return {}
        return None

    def _serialize_value(self, field_name: str, val: Any, config: ProjectionConfig) -> Any:
        # Convert Pydantic models to dicts and handle confidence toggle
        if field_name == "location" and val:
            return self._to_dict(val)
            
        if field_name == "links" and val:
            return self._to_dict(val)
            
        if field_name == "skills" and val:
            skills_list = []
            for skill in val:
                skill_dict = self._to_dict(skill)
                if not config.include_confidence:
                    skill_dict.pop("confidence", None)
                skills_list.append(skill_dict)
            return skills_list
            
        if field_name == "experience" and val:
            return [self._to_dict(j) for j in val]
            
        if field_name == "education" and val:
            return [self._to_dict(e) for e in val]
            
        if field_name == "provenance" and val:
            return [self._to_dict(p) for p in val]
        
        if field_name == "github_analysis" and val:
            return self._to_dict(val)
        
        # For primitive types or list of strings
        return val
