import json
import os
import re
from typing import List, Dict, Any, Union, Optional, Tuple
from candidate_transformer.parsers.base import BaseParser
from candidate_transformer.utils import normalize_phone, canonicalize_skill, normalize_country, parse_date

class JsonParser(BaseParser):
    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        if not os.path.exists(file_path):
            return []
            
        source_file = os.path.basename(file_path)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            return []  # malformed JSON
            
        candidates = []
        
        # If it's a list, process each element
        if isinstance(data, list):
            for idx, item in enumerate(data):
                parsed = self._parse_candidate_obj(item, source_file, f"[{idx}]")
                if parsed:
                    candidates.append(parsed)
        # If it's a dict and has a candidates/profiles list, parse that
        elif isinstance(data, dict):
            # Check for candidate list fields
            candidate_list_keys = ["candidates", "profiles", "results", "data", "records"]
            found_list = False
            for key in candidate_list_keys:
                if key in data and isinstance(data[key], list):
                    found_list = True
                    for idx, item in enumerate(data[key]):
                        parsed = self._parse_candidate_obj(item, source_file, f"{key}[{idx}]")
                        if parsed:
                            candidates.append(parsed)
                    break
            # If not found, try parsing the dict as a single candidate
            if not found_list:
                parsed = self._parse_candidate_obj(data, source_file, "")
                if parsed:
                    candidates.append(parsed)
                    
        return candidates

    def _parse_candidate_obj(self, obj: Dict[str, Any], source_file: str, path_prefix: str) -> Optional[Dict[str, Any]]:
        if not isinstance(obj, dict):
            return None
            
        # Helper to get value matching key variants
        def get_variant(keys: List[str], default: Any = None, src: Dict[str, Any] = obj) -> Tuple[Any, str]:
            for k in keys:
                # Direct match
                if k in src:
                    return src[k], k
                # Case/underscore insensitive match
                for actual_key in src.keys():
                    if actual_key.lower().replace('_', '').replace(' ', '') == k.lower().replace('_', '').replace(' ', ''):
                        return src[actual_key], actual_key
            return default, ""

        # Extract name
        full_name, name_key = get_variant(["full_name", "fullname", "name", "candidate_name", "candidate"])
        if not full_name:
            fname, fn_key = get_variant(["first_name", "firstname", "first"])
            lname, ln_key = get_variant(["last_name", "lastname", "last"])
            if fname or lname:
                full_name = f"{fname or ''} {lname or ''}".strip()
                name_key = f"{fn_key}+{ln_key}"
                
        # Extract email
        email_val, email_key = get_variant(["email", "emails", "email_address", "emailaddress", "mail"])
        emails = []
        if isinstance(email_val, list):
            emails = [str(e).lower().strip() for e in email_val if e]
        elif isinstance(email_val, str) and email_val:
            emails = [email_val.lower().strip()]
            
        # If neither name nor email is found, this is not a valid candidate object
        if not full_name and not emails:
            return None
            
        # Extract phone
        phone_val, phone_key = get_variant(["phone", "phones", "phone_number", "phonenumber", "telephone", "tel", "mobile"])
        phones = []
        if isinstance(phone_val, list):
            phones = [normalize_phone(str(p)) for p in phone_val if p]
        elif isinstance(phone_val, str) and phone_val:
            phones = [normalize_phone(phone_val)]
        elif isinstance(phone_val, (int, float)):
            phones = [normalize_phone(str(phone_val))]

        # Extract location
        location = {"city": None, "region": None, "country": None}
        loc_val, loc_key = get_variant(["location", "address", "geo"])
        loc_method = "json_key_mapping"
        
        if isinstance(loc_val, dict):
            city, _ = get_variant(["city", "town"], None)
            region, _ = get_variant(["region", "state", "province"], None)
            country, _ = get_variant(["country", "nation", "country_code"], None)
            location["city"] = str(city).strip() if city else None
            location["region"] = str(region).strip() if region else None
            location["country"] = normalize_country(str(country)) if country else None
        elif isinstance(loc_val, str) and loc_val:
            parts = [p.strip() for p in loc_val.split(',')]
            if len(parts) == 1:
                cntry = normalize_country(parts[0])
                if cntry:
                    location["country"] = cntry
                else:
                    location["city"] = parts[0]
            elif len(parts) == 2:
                location["city"] = parts[0]
                cntry = normalize_country(parts[1])
                if cntry:
                    location["country"] = cntry
                else:
                    location["region"] = parts[1]
            elif len(parts) >= 3:
                location["city"] = parts[0]
                location["region"] = parts[1]
                location["country"] = normalize_country(parts[-1])
        else:
            # Try to fetch directly from root level
            city, city_k = get_variant(["city"])
            region, region_k = get_variant(["region", "state"])
            country, country_k = get_variant(["country"])
            if city or region or country:
                location["city"] = str(city).strip() if city else None
                location["region"] = str(region).strip() if region else None
                location["country"] = normalize_country(str(country)) if country else None
                loc_key = f"{city_k or ''},{region_k or ''},{country_k or ''}".strip(',')
                loc_method = "root_json_fields"

        # Extract links
        links = {"linkedin": None, "github": None, "portfolio": None, "other": []}
        links_val, links_key = get_variant(["links", "urls", "socials", "social_profiles", "profiles"])
        if isinstance(links_val, dict):
            li, _ = get_variant(["linkedin", "linkedin_url"], None)
            gh, _ = get_variant(["github", "github_url"], None)
            pf, _ = get_variant(["portfolio", "website", "personal_website"], None)
            links["linkedin"] = str(li).strip() if li else None
            links["github"] = str(gh).strip() if gh else None
            links["portfolio"] = str(pf).strip() if pf else None
            
            # Put other links in other
            for k, v in links_val.items():
                if k.lower() not in ["linkedin", "github", "portfolio", "linkedin_url", "github_url", "website"] and isinstance(v, str):
                    links["other"].append(v.strip())
        elif isinstance(links_val, list):
            for link in links_val:
                if not isinstance(link, str):
                    continue
                link = link.strip()
                if "linkedin.com" in link:
                    links["linkedin"] = link
                elif "github.com" in link:
                    links["github"] = link
                elif any(x in link for x in ["portfolio", "personal", "website", "homepage"]):
                    links["portfolio"] = link
                else:
                    links["other"].append(link)
        else:
            # Look for direct keys in root
            li, li_k = get_variant(["linkedin", "linkedin_url"])
            gh, gh_k = get_variant(["github", "github_url"])
            portfolio, pf_k = get_variant(["portfolio", "website", "homepage"])
            if li: links["linkedin"] = str(li).strip()
            if gh: links["github"] = str(gh).strip()
            if portfolio: links["portfolio"] = str(portfolio).strip()
            links_key = f"{li_k or ''},{gh_k or ''},{pf_k or ''}".strip(',')

        # Headline
        headline, headline_key = get_variant(["headline", "summary", "tagline", "bio", "title"])
        if isinstance(headline, str):
            headline = headline.strip()
        else:
            headline = None
            
        # Years Experience
        years_exp_val, years_exp_key = get_variant(["years_experience", "years_exp", "total_experience", "experience_years"])
        years_exp = None
        if years_exp_val is not None:
            try:
                years_exp = float(years_exp_val)
            except ValueError:
                pass

        # Provenance and Confidence score builders
        provenance = []
        confidence_scores = {}
        
        def add_provenance(field: str, key_used: str, method: str = "json_key_mapping", confidence: float = 0.95):
            if key_used:
                full_path = f"{path_prefix}.{key_used}" if path_prefix else key_used
                provenance.append({
                    "field": field,
                    "source": source_file,
                    "method": f"{method} (key: {full_path})"
                })
                confidence_scores[field] = confidence

        add_provenance("full_name", name_key)
        if emails: add_provenance("emails", email_key)
        if phones: add_provenance("phones", phone_key)
        if any(location.values()): add_provenance("location", loc_key, loc_method)
        if headline: add_provenance("headline", headline_key)
        if years_exp is not None: add_provenance("years_experience", years_exp_key)
        if any(links.values()): add_provenance("links", links_key)

        # Parse skills
        skills = []
        skills_val, skills_key = get_variant(["skills", "technologies", "key_skills", "specialties"])
        if isinstance(skills_val, list):
            for skill in skills_val:
                if isinstance(skill, str) and skill:
                    skills.append({
                        "name": canonicalize_skill(skill),
                        "confidence": 0.95,
                        "sources": [source_file]
                    })
                elif isinstance(skill, dict):
                    name, _ = get_variant(["name", "skill", "title"], None)
                    conf_val, _ = get_variant(["confidence", "level", "score"], 0.95)
                    try:
                        conf = float(conf_val)
                    except ValueError:
                        conf = 0.95
                    if name:
                        skills.append({
                            "name": canonicalize_skill(str(name)),
                            "confidence": conf,
                            "sources": [source_file]
                        })
            add_provenance("skills", skills_key)
        elif isinstance(skills_val, str) and skills_val:
            raw_skills = [s.strip() for s in skills_val.split(',')]
            for skill in raw_skills:
                if skill:
                    skills.append({
                        "name": canonicalize_skill(skill),
                        "confidence": 0.95,
                        "sources": [source_file]
                    })
            add_provenance("skills", skills_key)

        # Parse experience
        experience = []
        exp_val, exp_key = get_variant(["experience", "work", "work_history", "history", "jobs"])
        if isinstance(exp_val, list):
            for job in exp_val:
                if not isinstance(job, dict):
                    continue
                co, _ = get_variant(["company", "employer", "organization"], "Unknown", src=job)
                ti, _ = get_variant(["title", "role", "position"], "Unknown Title", src=job)
                start, _ = get_variant(["start", "start_date", "from"], None, src=job)
                end, _ = get_variant(["end", "end_date", "to"], None, src=job)
                desc, _ = get_variant(["summary", "description", "details"], None, src=job)
                
                experience.append({
                    "company": str(co).strip(),
                    "title": str(ti).strip(),
                    "start": parse_date(str(start)) if start else None,
                    "end": parse_date(str(end)) if end else None,
                    "summary": str(desc).strip() if desc else None
                })
            add_provenance("experience", exp_key)

        # Parse education
        education = []
        edu_val, edu_key = get_variant(["education", "edu", "studies", "schools", "education_history", "academic_history"])
        if isinstance(edu_val, list):
            for school in edu_val:
                if not isinstance(school, dict):
                    continue
                inst, _ = get_variant(["institution", "school", "university", "college"], "Unknown Institution", src=school)
                deg, _ = get_variant(["degree", "certification"], None, src=school)
                fld, _ = get_variant(["field", "major", "field_of_study"], None, src=school)
                ey, _ = get_variant(["end_year", "year", "grad_year", "graduation_year"], None, src=school)
                
                end_yr = None
                if ey:
                    try:
                        # Extract 4 digit year
                        yr_match = re.search(r'\b\d{4}\b', str(ey))
                        if yr_match:
                            end_yr = int(yr_match.group(0))
                        else:
                            end_yr = int(float(ey))
                    except ValueError:
                        pass
                        
                education.append({
                    "institution": str(inst).strip(),
                    "degree": str(deg).strip() if deg else None,
                    "field": str(fld).strip() if fld else None,
                    "end_year": end_yr
                })
            add_provenance("education", edu_key)

        return {
            "full_name": full_name,
            "emails": emails,
            "phones": phones,
            "headline": headline,
            "location": location,
            "links": links,
            "skills": skills,
            "experience": experience,
            "education": education,
            "provenance": provenance,
            "confidence_scores": confidence_scores,
            "years_experience": years_exp
        }
