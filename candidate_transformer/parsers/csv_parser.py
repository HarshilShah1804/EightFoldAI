import csv
import os
from typing import List, Dict, Any
from candidate_transformer.parsers.base import BaseParser
from candidate_transformer.utils import normalize_phone, canonicalize_skill, normalize_country

class CsvParser(BaseParser):
    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        if not os.path.exists(file_path):
            return []
            
        candidates = []
        source_file = os.path.basename(file_path)
        
        with open(file_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            # Helper to find column name regardless of case/spacing
            def find_col(possible_names: List[str], row_keys: List[str]) -> str:
                for name in possible_names:
                    name_clean = name.lower().replace('_', '').replace(' ', '')
                    for key in row_keys:
                        key_clean = key.lower().strip().replace('_', '').replace(' ', '')
                        if name_clean in key_clean or key_clean in name_clean:
                            return key
                return ""

            field_mappings = {
                "name": ["name", "fullname", "candidate_name", "candidate"],
                "email": ["email", "emailaddress", "mail"],
                "phone": ["phone", "phonenumber", "telephone", "mobile"],
                "company": ["current_company", "company", "employer", "organization"],
                "title": ["title", "current_title", "job_title", "role"],
                "location": ["location", "city", "address"],
                "skills": ["skills", "keywords", "technologies", "tags"],
                "linkedin": ["linkedin", "linkedin_url", "linkedin_profile"],
                "github": ["github", "github_url", "github_profile"],
            }
            
            headers = reader.fieldnames or []
            
            for row_idx, row in enumerate(reader):
                # Resolve keys
                name_key = find_col(field_mappings["name"], headers)
                email_key = find_col(field_mappings["email"], headers)
                phone_key = find_col(field_mappings["phone"], headers)
                company_key = find_col(field_mappings["company"], headers)
                title_key = find_col(field_mappings["title"], headers)
                loc_key = find_col(field_mappings["location"], headers)
                skills_key = find_col(field_mappings["skills"], headers)
                li_key = find_col(field_mappings["linkedin"], headers)
                gh_key = find_col(field_mappings["github"], headers)
                
                name = row.get(name_key, "").strip() if name_key else ""
                email = row.get(email_key, "").strip() if email_key else ""
                phone = row.get(phone_key, "").strip() if phone_key else ""
                company = row.get(company_key, "").strip() if company_key else ""
                title = row.get(title_key, "").strip() if title_key else ""
                loc_val = row.get(loc_key, "").strip() if loc_key else ""
                skills_val = row.get(skills_key, "").strip() if skills_key else ""
                li_val = row.get(li_key, "").strip() if li_key else ""
                gh_val = row.get(gh_key, "").strip() if gh_key else ""
                
                # If both name and email are empty, skip this row
                if not name and not email:
                    continue
                    
                candidate_data = {
                    "full_name": name,
                    "emails": [email.lower()] if email else [],
                    "phones": [normalize_phone(phone)] if phone else [],
                    "headline": f"{title} at {company}" if title and company else (title or company or None),
                    "location": {"city": None, "region": None, "country": None},
                    "links": {"linkedin": li_val or None, "github": gh_val or None, "portfolio": None, "other": []},
                    "skills": [],
                    "experience": [],
                    "education": [],
                    "provenance": [],
                    "confidence_scores": {}
                }
                
                # Parse location
                if loc_val:
                    # Simple location parsing "City, Country" or "City, Region, Country"
                    parts = [p.strip() for p in loc_val.split(',')]
                    if len(parts) == 1:
                        # Assume country or city
                        cntry = normalize_country(parts[0])
                        if cntry:
                            candidate_data["location"]["country"] = cntry
                        else:
                            candidate_data["location"]["city"] = parts[0]
                    elif len(parts) == 2:
                        candidate_data["location"]["city"] = parts[0]
                        cntry = normalize_country(parts[1])
                        if cntry:
                            candidate_data["location"]["country"] = cntry
                        else:
                            candidate_data["location"]["region"] = parts[1]
                    elif len(parts) >= 3:
                        candidate_data["location"]["city"] = parts[0]
                        candidate_data["location"]["region"] = parts[1]
                        candidate_data["location"]["country"] = normalize_country(parts[-1])
                        
                    candidate_data["provenance"].append({
                        "field": "location",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["location"] = 0.95

                # Provenance & Confidence assignments
                if name:
                    candidate_data["provenance"].append({
                        "field": "full_name",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["full_name"] = 0.95
                    
                if email:
                    candidate_data["provenance"].append({
                        "field": "emails",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["emails"] = 0.95
                    
                if phone:
                    candidate_data["provenance"].append({
                        "field": "phones",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["phones"] = 0.95
                    
                if title or company:
                    candidate_data["provenance"].append({
                        "field": "headline",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["headline"] = 0.95
                    
                if li_val or gh_val:
                    candidate_data["provenance"].append({
                        "field": "links",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["links"] = 0.95

                # Parse experience
                if title or company:
                    exp_item = {
                        "company": company or "Unknown",
                        "title": title or "Unknown Title",
                        "start": None,
                        "end": None,
                        "summary": f"Recorded as current role in Recruiter export."
                    }
                    candidate_data["experience"].append(exp_item)
                    candidate_data["provenance"].append({
                        "field": "experience",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["experience"] = 0.95

                # Parse skills (e.g. "python, react, javascript")
                if skills_val:
                    raw_skills = [s.strip() for s in skills_val.split(',')]
                    for skill in raw_skills:
                        if skill:
                            canon = canonicalize_skill(skill)
                            candidate_data["skills"].append({
                                "name": canon,
                                "confidence": 0.95,
                                "sources": [source_file]
                            })
                    candidate_data["provenance"].append({
                        "field": "skills",
                        "source": source_file,
                        "method": "csv_column_mapping"
                    })
                    candidate_data["confidence_scores"]["skills"] = 0.95

                candidates.append(candidate_data)
                
        return candidates
