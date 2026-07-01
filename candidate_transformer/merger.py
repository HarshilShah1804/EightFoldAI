import uuid
import math
from typing import List, Dict, Any, Tuple
from candidate_transformer.models import Candidate, Location, Links, Skill, Experience, Education, Provenance, GitHubAnalysis
from candidate_transformer.utils import calculate_years_experience

class CandidateMerger:
    def __init__(self):
        # Priority order of sources (highest to lowest)
        self.source_priority = {
            "ats": 3,
            "csv": 2,
            "github": 1.5,
            "scrape": 1,
            "notes": 0,
            "txt": 0
        }

    def _get_source_type_priority(self, source_name: str) -> int:
        name_lower = source_name.lower()
        if "ats" in name_lower or "json" in name_lower:
            return self.source_priority["ats"]
        if "csv" in name_lower or "recruiter" in name_lower:
            return self.source_priority["csv"]
        if "github" in name_lower:
            return self.source_priority["github"]
        if "linkedin" in name_lower:
            return self.source_priority["scrape"]
        return self.source_priority["notes"]

    def merge_candidates(self, raw_candidates: List[Dict[str, Any]]) -> List[Candidate]:
        """
        Group and merge raw candidate records into unique, canonical candidate profiles.
        """
        if not raw_candidates:
            return []
            
        merged_groups = []  # list of lists of raw candidates
        
        # Simple entity resolution
        for rc in raw_candidates:
            match_found = False
            for group in merged_groups:
                # Check if rc matches any candidate in the current group
                if self._are_same_candidate(rc, group[0]):
                    group.append(rc)
                    match_found = True
                    break
            if not match_found:
                merged_groups.append([rc])
                
        canonical_candidates = []
        for group in merged_groups:
            canonical_candidates.append(self._merge_group(group))
            
        return canonical_candidates

    def _are_same_candidate(self, c1: Dict[str, Any], c2: Dict[str, Any]) -> bool:
        """
        Entity Resolution Rule:
        1. Match if they share any email.
        2. Match if they share any normalized phone number (if email is empty in either).
        3. Match if their full names match exactly and they share a LinkedIn URL or GitHub URL.
        """
        # 1. Email check
        emails1 = set(c1.get("emails", []))
        emails2 = set(c2.get("emails", []))
        shared_emails = emails1.intersection(emails2)
        if shared_emails:
            return True
            
        # 2. Phone check
        phones1 = set(c1.get("phones", []))
        phones2 = set(c2.get("phones", []))
        shared_phones = phones1.intersection(phones2)
        if shared_phones and (not emails1 or not emails2):
            return True
            
        # 3. Name + link check
        name1 = c1.get("full_name", "").strip().lower()
        name2 = c2.get("full_name", "").strip().lower()
        
        if name1 == name2 and name1 and name1 != "unknown candidate":
            li1 = c1.get("links", {}).get("linkedin")
            li2 = c2.get("links", {}).get("linkedin")
            gh1 = c1.get("links", {}).get("github")
            gh2 = c2.get("links", {}).get("github")
            
            if (li1 and li2 and li1 == li2) or (gh1 and gh2 and gh1 == gh2):
                return True
                
        return False

    def _merge_group(self, group: List[Dict[str, Any]]) -> Candidate:
        """
        Merge a group of raw candidate records belonging to the same entity.
        """
        # Determine candidate ID based on email or name
        primary_email = ""
        for c in group:
            if c.get("emails"):
                primary_email = c["emails"][0]
                break
                
        primary_name = "Unknown Candidate"
        for c in group:
            if c.get("full_name") and c["full_name"] != "Unknown Candidate":
                primary_name = c["full_name"]
                break
                
        seed_str = primary_email or primary_name
        candidate_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, seed_str))

        # Merge Lists: Emails, Phones
        merged_emails = list(set(email for c in group for email in c.get("emails", [])))
        merged_phones = list(set(phone for c in group for phone in c.get("phones", [])))

        # Resolve Single-Value Fields based on Confidence and Source Priority
        def resolve_single_field(field_name: str, default_val: Any = None) -> Tuple[Any, float]:
            best_val = default_val
            best_conf = 0.0
            best_priority = -1
            
            for c in group:
                val = c.get(field_name)
                if val is None or val == "":
                    continue
                conf = c.get("confidence_scores", {}).get(field_name, 0.5)
                # Find source priority
                src = ""
                for prov in c.get("provenance", []):
                    if prov.get("field") == field_name:
                        src = prov.get("source", "")
                        break
                priority = self._get_source_type_priority(src)
                
                # Update if higher confidence, or same confidence but higher source priority
                if conf > best_conf:
                    best_val = val
                    best_conf = conf
                    best_priority = priority
                elif conf == best_conf and priority > best_priority:
                    best_val = val
                    best_priority = priority
                    
            return best_val, best_conf

        full_name, name_conf = resolve_single_field("full_name", primary_name)
        headline, headline_conf = resolve_single_field("headline", None)
        years_exp, years_exp_conf = resolve_single_field("years_experience", None)

        # Merge Links
        merged_links = {"linkedin": None, "github": None, "portfolio": None, "other": []}
        best_li_conf = -1.0
        best_gh_conf = -1.0
        best_pf_conf = -1.0
        
        for c in group:
            c_links = c.get("links", {})
            conf = c.get("confidence_scores", {}).get("links", 0.5)
            
            li = c_links.get("linkedin")
            gh = c_links.get("github")
            pf = c_links.get("portfolio")
            
            if li and conf > best_li_conf:
                merged_links["linkedin"] = li
                best_li_conf = conf
            if gh and conf > best_gh_conf:
                merged_links["github"] = gh
                best_gh_conf = conf
            if pf and conf > best_pf_conf:
                merged_links["portfolio"] = pf
                best_pf_conf = conf
                
            for other_link in c_links.get("other", []):
                if other_link not in merged_links["other"]:
                    merged_links["other"].append(other_link)
                    
        links_obj = Links(
            linkedin=merged_links["linkedin"],
            github=merged_links["github"],
            portfolio=merged_links["portfolio"],
            other=merged_links["other"]
        )

        # Merge Locations
        merged_location = {"city": None, "region": None, "country": None}
        best_loc_conf = -1.0
        for c in group:
            loc = c.get("location", {})
            if not any(loc.values()):
                continue
            conf = c.get("confidence_scores", {}).get("location", 0.5)
            if conf > best_loc_conf:
                merged_location = loc
                best_loc_conf = conf
                
        location_obj = Location(
            city=merged_location.get("city"),
            region=merged_location.get("region"),
            country=merged_location.get("country")
        )

        # Merge Skills (corroboration increases confidence)
        # Group skills by canonical name
        skills_map = {}  # name -> {confidence_scores: [], sources: []}
        for c in group:
            for skill in c.get("skills", []):
                name = skill.get("name")
                conf = skill.get("confidence", 0.5)
                srcs = skill.get("sources", [])
                
                if name not in skills_map:
                    skills_map[name] = {"confidences": [], "sources": []}
                skills_map[name]["confidences"].append(conf)
                skills_map[name]["sources"].extend(srcs)
                
        merged_skills = []
        for name, data in skills_map.items():
            # Boost confidence: C = 1 - prod(1 - C_i)
            # Limit maximum confidence to 0.99
            prod = 1.0
            for c in data["confidences"]:
                prod *= (1.0 - c)
            boosted_conf = round(min(0.99, 1.0 - prod), 2)
            
            merged_skills.append(Skill(
                name=name,
                confidence=boosted_conf,
                sources=list(set(data["sources"]))
            ))
            
        # Merge Experience
        raw_exp = []
        for c in group:
            raw_exp.extend(c.get("experience", []))
            
        # Deduplicate & consolidate experience
        merged_exp = self._merge_experience_items(raw_exp)

        # Calculate years_experience if not provided directly
        if years_exp is None or years_exp == 0.0:
            years_exp = calculate_years_experience(merged_exp)

        # Merge Education
        raw_edu = []
        for c in group:
            raw_edu.extend(c.get("education", []))
        merged_edu = self._merge_education_items(raw_edu)

        # Merge Provenance
        merged_provenance = []
        seen_prov = set()
        for c in group:
            for prov in c.get("provenance", []):
                prov_key = (prov.get("field"), prov.get("source"), prov.get("method"))
                if prov_key not in seen_prov:
                    seen_prov.add(prov_key)
                    merged_provenance.append(Provenance(
                        field=prov["field"],
                        source=prov["source"],
                        method=prov["method"]
                    ))

        # Merge GitHub Analysis (take the most complete one)
        merged_github_analysis = None
        for c in group:
            gh_data = c.get("github_analysis")
            if gh_data:
                if isinstance(gh_data, dict):
                    merged_github_analysis = GitHubAnalysis(**gh_data)
                elif isinstance(gh_data, GitHubAnalysis):
                    merged_github_analysis = gh_data
                break  # Take the first (should only be one GitHub source per candidate)

        # Compute Overall Confidence
        # Formula: 30% name, 30% emails, 20% experience, 20% skills
        c_name = name_conf
        c_email = 0.95 if merged_emails else 0.0
        c_exp = 0.95 if merged_exp else 0.0
        
        # Skills confidence is average of top 5 skills
        if merged_skills:
            sorted_skills = sorted(merged_skills, key=lambda x: x.confidence, reverse=True)
            top_skills = sorted_skills[:5]
            c_skills = sum(s.confidence for s in top_skills) / len(top_skills)
        else:
            c_skills = 0.0
            
        overall_conf = 0.3 * c_name + 0.3 * c_email + 0.2 * c_exp + 0.2 * c_skills
        overall_conf = round(min(1.0, max(0.0, overall_conf)), 2)

        return Candidate(
            candidate_id=candidate_id,
            full_name=full_name,
            emails=merged_emails,
            phones=merged_phones,
            location=location_obj,
            links=links_obj,
            headline=headline,
            years_experience=years_exp,
            skills=merged_skills,
            experience=merged_exp,
            education=merged_edu,
            provenance=merged_provenance,
            github_analysis=merged_github_analysis,
            overall_confidence=overall_conf
        )

    def _merge_experience_items(self, raw_exp: List[Dict[str, Any]]) -> List[Experience]:
        """
        Deduplicate and consolidate experience items.
        If items share same company and title (or highly similar), merge them.
        """
        if not raw_exp:
            return []
            
        merged = []
        for item in raw_exp:
            # Convert dict to model if needed
            exp_item = Experience(
                company=item.get("company", "Unknown"),
                title=item.get("title", "Unknown Title"),
                start=item.get("start"),
                end=item.get("end"),
                summary=item.get("summary")
            )
            
            # Look for existing matching item
            match_found = False
            for existing in merged:
                # Rule: same company and very similar title (case-insensitive)
                same_co = existing.company.lower().strip() == exp_item.company.lower().strip()
                same_ti = existing.title.lower().strip() == exp_item.title.lower().strip() or \
                          existing.title.lower().strip() in exp_item.title.lower().strip() or \
                          exp_item.title.lower().strip() in existing.title.lower().strip()
                          
                if same_co and same_ti:
                    # Merge dates: earlier start, later end
                    if exp_item.start:
                        if not existing.start or exp_item.start < existing.start:
                            existing.start = exp_item.start
                    if existing.end and exp_item.end:
                        if exp_item.end > existing.end:
                            existing.end = exp_item.end
                    elif not exp_item.end:
                        # Present is later than any specific date
                        existing.end = None
                        
                    # Merge summary
                    summaries = filter(None, [existing.summary, exp_item.summary])
                    existing.summary = ". ".join(summaries) if summaries else None
                    match_found = True
                    break
            if not match_found:
                merged.append(exp_item)
                
        # Sort by start date (descending, with None/Present at top)
        def get_sort_key(exp):
            if not exp.start:
                return "0000-00"
            return exp.start
            
        merged.sort(key=get_sort_key, reverse=True)
        return merged

    def _merge_education_items(self, raw_edu: List[Dict[str, Any]]) -> List[Education]:
        """
        Deduplicate education items.
        """
        if not raw_edu:
            return []
            
        merged = []
        for item in raw_edu:
            edu_item = Education(
                institution=item.get("institution", "Unknown Institution"),
                degree=item.get("degree"),
                field=item.get("field"),
                end_year=item.get("end_year")
            )
            
            # Check if duplicate exists
            duplicate = False
            for existing in merged:
                same_inst = existing.institution.lower().strip() == edu_item.institution.lower().strip()
                same_deg = (existing.degree or "").lower().strip() == (edu_item.degree or "").lower().strip()
                same_field = (existing.field or "").lower().strip() == (edu_item.field or "").lower().strip()
                
                if same_inst and same_deg and same_field:
                    if not existing.end_year and edu_item.end_year:
                        existing.end_year = edu_item.end_year
                    duplicate = True
                    break
            if not duplicate:
                merged.append(edu_item)
                
        # Sort by end year descending
        merged.sort(key=lambda x: x.end_year or 0, reverse=True)
        return merged
