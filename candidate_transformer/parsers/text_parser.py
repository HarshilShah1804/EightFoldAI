import re
import os
from typing import List, Dict, Any, Optional
from candidate_transformer.parsers.base import BaseParser
from candidate_transformer.utils import normalize_phone, canonicalize_skill, normalize_country, parse_date, CANONICAL_SKILLS

class TextParser(BaseParser):
    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        if not os.path.exists(file_path):
            return []
            
        source_file = os.path.basename(file_path)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()
        except Exception:
            return []
            
        # Split text into candidate blocks
        blocks = []
        
        # 1. Try splitting by visual dividers (dashes/equals lines of length >= 5)
        divider_pattern = r'\n[-=*#]{5,}\n'
        raw_blocks = re.split(divider_pattern, text)
        
        # If splitting by dividers yields multiple blocks, use them
        if len(raw_blocks) > 1:
            blocks = [b.strip() for b in raw_blocks if b.strip()]
        else:
            # 2. Try splitting by Candidate Name: headers
            # Split before each occurrence of 'Candidate Name:' or 'Candidate:'
            pattern = r'(?=Candidate\s+Name:|\bName:)'
            raw_blocks = re.split(pattern, text, flags=re.IGNORECASE)
            blocks = [b.strip() for b in raw_blocks if b.strip()]
            
        # If no split occurred, process the whole text as one block
        if not blocks:
            blocks = [text.strip()]
            
        candidates = []
        for block in blocks:
            if block:
                parsed = self._parse_text_content(block, source_file)
                if parsed and parsed.get("full_name") != "Unknown Candidate":
                    candidates.append(parsed)
                elif parsed:
                    # Keep even if unknown, if we found some emails/phones
                    if parsed.get("emails") or parsed.get("phones"):
                        candidates.append(parsed)
            
        return candidates

    def _parse_text_content(self, text: str, source_file: str) -> Optional[Dict[str, Any]]:
        lines = [line.strip() for line in text.split('\n')]
        non_empty_lines = [line for line in lines if line]
        
        if not non_empty_lines:
            return None
            
        # 1. Extract Emails
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        emails = re.findall(email_pattern, text)
        emails = list(set([e.lower().strip() for e in emails]))
        
        # 2. Extract Phones
        # Match standard phone formats
        phone_pattern = r'\+?\d{0,3}[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
        raw_phones = re.findall(phone_pattern, text)
        phones = []
        for p in raw_phones:
            normalized = normalize_phone(p)
            if normalized and len(normalized) >= 8:  # avoid short false matches
                phones.append(normalized)
        phones = list(set(phones))

        # 3. Extract Links
        links = {"linkedin": None, "github": None, "portfolio": None, "other": []}
        urls = re.findall(r'https?://[^\s()<>]+', text)
        for url in urls:
            url = url.rstrip('.,;:')
            if "linkedin.com" in url:
                links["linkedin"] = url
            elif "github.com" in url:
                links["github"] = url
            elif any(x in url for x in ["portfolio", "personal-website", "myweb"]):
                links["portfolio"] = url
            else:
                links["other"].append(url)
        links["other"] = list(set(links["other"]))

        # 4. Extract Name
        full_name = ""
        name_method = "first_line_heuristic"
        name_confidence = 0.60
        
        # Look for labels like "Name:", "Candidate Name:", "Name - "
        for line in non_empty_lines[:15]:
            match = re.match(r'^(?:candidate\s+name|candidate|full\s+name|name)\s*[:\-]\s*(.*)$', line, re.IGNORECASE)
            if match:
                full_name = match.group(1).strip()
                name_method = "label_matching"
                name_confidence = 0.85
                break
                
        # If not found by label, use the first non-empty line if it doesn't look like a title or header
        if not full_name:
            for line in non_empty_lines[:3]:
                # Heuristic: Name usually has 2-3 capitalized words, not starting with headings
                if (not any(heading in line.lower() for heading in ["resume", "cv", "experience", "profile", "notes", "contact", "email", "phone"])) and len(line.split()) <= 4:
                    # Check if at least first character is uppercase
                    words = line.split()
                    if all(w[0].isupper() for w in words if w and w[0].isalpha()):
                        full_name = line
                        name_method = "first_line_capitalization_heuristic"
                        name_confidence = 0.70
                        break
                        
        if not full_name:
            # Fallback
            full_name = "Unknown Candidate"
            name_method = "fallback"
            name_confidence = 0.10

        # 5. Headline
        headline = None
        headline_key = ""
        for line in non_empty_lines[:10]:
            match = re.match(r'^(?:headline|title|current\s*role|role)\s*[:\-]\s*(.*)$', line, re.IGNORECASE)
            if match:
                headline = match.group(1).strip()
                headline_key = line
                break
        # Heuristic headline: second line of notes if name is first line
        if not headline and len(non_empty_lines) > 1 and full_name == non_empty_lines[0]:
            second_line = non_empty_lines[1]
            if len(second_line.split()) < 8 and not any(x in second_line.lower() for x in ["email", "phone", "linkedin", "github"]):
                headline = second_line
                headline_key = "second_line_heuristic"

        # 6. Extract Skills (Keyword Matching)
        skills = []
        skills_matched = set()
        
        # We search word by word or using regex for each canonical skill
        for skill_key, canon_name in CANONICAL_SKILLS.items():
            # Escape regex characters
            escaped = re.escape(skill_key)
            # Match word boundary for alpha skills (e.g. py, js) but allow special characters for c++, c#, etc.
            if re.search(r'\b' + escaped + r'\b', text, re.IGNORECASE) or (skill_key in ['c++', 'c#'] and skill_key in text.lower()):
                if canon_name not in skills_matched:
                    skills_matched.add(canon_name)
                    skills.append({
                        "name": canon_name,
                        "confidence": 0.65, # Heuristic keyword match has moderate confidence
                        "sources": [source_file]
                    })

        # 7. Extract Location
        location = {"city": None, "region": None, "country": None}
        loc_val = None
        for line in non_empty_lines[:15]:
            match = re.match(r'^(?:location|address|city)\s*[:\-]\s*(.*)$', line, re.IGNORECASE)
            if match:
                loc_val = match.group(1).strip()
                break
                
        if loc_val:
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

        # 8. Experience & Education Section Parsing
        experience = []
        education = []
        
        # Helper to split text by section headers
        sections = {}
        current_section = "general"
        sections[current_section] = []
        
        section_headers = {
            "experience": ["experience", "work history", "employment", "professional experience", "jobs"],
            "education": ["education", "academic", "studies", "university", "college", "schooling"],
            "skills": ["skills", "technologies", "expertise", "competencies"]
        }
        
        for line in lines:
            # Check if this line is a section header
            is_header = False
            for sec_name, keywords in section_headers.items():
                # Matches "### Experience" or "EXPERIENCE" or "Experience:"
                clean_line = re.sub(r'^[#\-\*\s]+', '', line).strip().lower().rstrip(':')
                if clean_line in keywords:
                    current_section = sec_name
                    sections[current_section] = []
                    is_header = True
                    break
            if not is_header:
                sections[current_section].append(line)
                
        # Parse Experience items
        if "experience" in sections:
            exp_lines = [l.strip() for l in sections["experience"] if l.strip()]
            current_job = None
            
            for line in exp_lines:
                # Check for bullet points indicating a new job, or line containing dates
                # E.g. "* Senior Software Engineer, Google (2020-01 to Present)"
                # E.g. "Software Engineer | Meta | 2018 - 2020"
                # Look for date patterns in the line
                date_range_pattern = r'\b(20\d{2}|19\d{2})[-/\s]*(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|present|current)?\b'
                # Find occurrences of years
                years = re.findall(r'\b(20\d{2}|19\d{2})\b', line)
                is_new_job = False
                
                # If the line has bullet formatting and a company/title pattern
                if (line.startswith('-') or line.startswith('*') or '|' in line) and len(years) >= 1:
                    is_new_job = True
                elif len(years) >= 2 or "present" in line.lower() or "current" in line.lower():
                    # If it has years and looks like a header (short)
                    if len(line.split()) < 12:
                        is_new_job = True
                        
                if is_new_job:
                    if current_job:
                        experience.append(current_job)
                    
                    # Try parsing company, title, dates
                    company = "Unknown Company"
                    title = "Software Engineer"  # Default
                    start_date = None
                    end_date = None
                    
                    # Look for dates in line
                    dates = re.findall(r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b|\b\d{4}-\d{2}\b|\b\d{4}\b|\bPresent\b|\bCurrent\b', line, re.IGNORECASE)
                    
                    # Clean the entire date range from the line
                    date_pat = r'\b(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}|\d{4}-\d{2}|\d{4}|Present|Current)\b'
                    range_pat = r'\(\s*' + date_pat + r'\s*(?:to|through|-|–|/)\s*' + date_pat + r'\s*\)|\b' + date_pat + r'\s*(?:to|through|-|–|/)\s*' + date_pat + r'\b'
                    
                    cleaned_line = re.sub(range_pat, '', line, flags=re.IGNORECASE)
                    # Fallback cleanup for remaining isolated dates/parentheses
                    for d in dates:
                        cleaned_line = re.sub(re.escape(d), '', cleaned_line, flags=re.IGNORECASE)
                    cleaned_line = re.sub(r'[\(\)]', '', cleaned_line)
                    cleaned_line = re.sub(r'\s+', ' ', cleaned_line).strip()
                    
                    # Split by delimiters like |, -, at, @
                    parts = [p.strip() for p in re.split(r'\s*\|\s*|,\s*|\s+-\s+|\s+(?:at|@)\s+', cleaned_line) if p.strip()]
                    
                    # Remove bullet markers
                    clean_parts = []
                    for part in parts:
                        cleaned_part = re.sub(r'^[#\-\*\s]+', '', part).strip()
                        if cleaned_part:
                            clean_parts.append(cleaned_part)
                            
                    if len(clean_parts) >= 2:
                        title = clean_parts[0]
                        company = clean_parts[1]
                    elif len(clean_parts) == 1:
                        # Heuristic: does the single part look like a title?
                        p_lower = clean_parts[0].lower()
                        if any(kw in p_lower for kw in ["engineer", "developer", "manager", "scientist", "designer", "architect", "lead"]):
                            title = clean_parts[0]
                        else:
                            company = clean_parts[0]
                            
                    # Extract start and end
                    if len(dates) >= 2:
                        start_date = parse_date(dates[0])
                        end_date = parse_date(dates[1])
                    elif len(dates) == 1:
                        start_date = parse_date(dates[0])
                        if "present" in line.lower() or "current" in line.lower():
                            end_date = None
                            
                    current_job = {
                        "company": company,
                        "title": title,
                        "start": start_date,
                        "end": end_date,
                        "summary": ""
                    }
                else:
                    # Append as summary details to current job
                    if current_job:
                        clean_desc = re.sub(r'^[#\-\*\s]+', '', line).strip()
                        if current_job["summary"]:
                            current_job["summary"] += " " + clean_desc
                        else:
                            current_job["summary"] = clean_desc
                            
            if current_job:
                experience.append(current_job)

        # Parse Education items
        if "education" in sections:
            edu_lines = [l.strip() for l in sections["education"] if l.strip()]
            for line in edu_lines:
                if len(line.split()) > 15:
                    continue  # skip long descriptive paragraphs
                # Look for degree/major and institution
                # E.g. "B.S. in Computer Science - Stanford University, 2020"
                inst = "Unknown Institution"
                degree = None
                field = None
                end_year = None
                
                # Check for degree keywords
                degrees_map = {
                    "b.s.": "B.S.", "bs": "B.S.", "bachelor": "Bachelor", "b.a.": "B.A.", "ba": "B.A.",
                    "m.s.": "M.S.", "ms": "M.S.", "master": "Master", "m.b.a.": "M.B.A.", "mba": "M.B.A.",
                    "ph.d.": "Ph.D.", "phd": "Ph.D.", "doctor": "Doctorate"
                }
                
                for k, v in degrees_map.items():
                    if re.search(r'\b' + re.escape(k) + r'\b', line, re.IGNORECASE):
                        degree = v
                        break
                        
                # Extract year
                yr_match = re.search(r'\b(20\d{2}|19\d{2})\b', line)
                if yr_match:
                    end_year = int(yr_match.group(0))
                    
                # Split and find institution
                parts = [p.strip() for p in re.split(r'\s+(?:at|@)\s+|[|,\-]', line) if p.strip()]
                clean_parts = []
                for p in parts:
                    if not re.search(r'\b(20\d{2}|19\d{2})\b', p) and not any(dk in p.lower() for dk in degrees_map.keys()):
                        clean_parts.append(p)
                        
                if clean_parts:
                    inst = clean_parts[0]
                    # Clean bullet marker
                    inst = re.sub(r'^[#\-\*\s]+', '', inst).strip()
                    
                # Infert field of study
                field_match = re.search(r'(?:in|major\s+in)\s+([a-zA-Z\s]+)', line, re.IGNORECASE)
                if field_match:
                    field = field_match.group(1).strip()
                    
                education.append({
                    "institution": inst,
                    "degree": degree,
                    "field": field,
                    "end_year": end_year
                })

        # Assemble Candidate profile
        provenance = []
        confidence_scores = {}
        
        # Helper to assign score
        def add_provenance(field: str, method: str, confidence: float):
            provenance.append({
                "field": field,
                "source": source_file,
                "method": method
            })
            confidence_scores[field] = confidence

        add_provenance("full_name", f"text_extraction ({name_method})", name_confidence)
        if emails: add_provenance("emails", "regex_extraction", 0.75)
        if phones: add_provenance("phones", "regex_extraction", 0.75)
        if headline: add_provenance("headline", "text_extraction (headline_heuristic)", 0.60)
        if any(location.values()): add_provenance("location", "text_extraction (location_heuristic)", 0.60)
        if any(links.values()): add_provenance("links", "regex_extraction", 0.75)
        if skills: add_provenance("skills", "keyword_matching_heuristics", 0.60)
        if experience: add_provenance("experience", "section_parsing_heuristics", 0.60)
        if education: add_provenance("education", "section_parsing_heuristics", 0.60)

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
            "years_experience": None # calculated during merging
        }
